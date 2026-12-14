"""챗봇 검색 방법 비교 (RAG 2-3): 검색 평가 질문(retrieval_cases.json)으로 여덟 가지 방법(+ 리랭커)을 같은 기준으로 채점한다.

    # ① BM25 + 바이그램, ② BM25 + Kiwi만 (임베딩 모델·키 없이, rag 그룹의 kiwipiepy만 필요)
    uv run --no-sync python -m evals.chat.compare_methods
    # + ③ 벡터 e5-small, ⑤ ⑦ 하이브리드 (처음 한 번은 e5 모델을 받는다)
    uv run --no-sync --env-file .env python -m evals.chat.compare_methods --models e5
    # + ④ 벡터 OpenAI 3-small, ⑥ ⑧ 하이브리드 (OPENAI_API_KEY 필요)
    uv run --no-sync --env-file .env python -m evals.chat.compare_methods --models e5,openai
    # + ⑨ Kiwi + e5 → 리랭커 (e5 필요. 처음 한 번은 리랭커 모델을 받는다: bge 약 2.3GB, bge-int8 약 0.6GB)
    uv run --no-sync --env-file .env python -m evals.chat.compare_methods --models e5 --rerank bge,bge-int8
    # 리랭커가 느리면 CPU 스레드를 늘린다 (기본 1)
    uv run --no-sync --env-file .env python -m evals.chat.compare_methods --models e5 --rerank bge-int8 --threads 4

방법 (rag.retrieve와 같은 계산)
- BM25: rag.search (점수 MIN_SCORE 이상, 위에서 3개). 자르기만 bigram / kiwi로 바꾼다.
- 벡터: VectorStore.search (그 처방의 문단 안에서만, 유사도 기준값 이상, 위에서 3개).
- 하이브리드: rag.rrf([BM25 순위, 벡터 순위]) 위에서 3개.
- 섞기 셋(⑩ BM25 Kiwi + e5 + OpenAI)·벡터 둘(⑪ e5 + OpenAI): --models e5,openai일 때. rag.rrf로 순위 목록을 합친다.
  새 기준값을 고르지 않고, 모델마다 이미 처음 질문으로 고른 기준값을 그대로 쓴다
  (⑩: Kiwi 하이브리드 ⑦·⑧의 기준값, ⑪: 벡터만 ③·④의 기준값). 기준값 둘을 한꺼번에 훑으면 질문이 적어 처음 질문에만 맞추기 쉽다.
- 리랭커: Kiwi + e5 하이브리드(기준값 0)의 위에서 RERANK_CANDIDATES개를 리랭커(크로스 인코더)가 질문과 함께 읽고
  다시 채점한다. 점수(0~1, 시그모이드)가 기준값 이상인 것만 위에서 3개. 벡터와 달리 질문과 문단을 따로가 아니라
  같이 읽어서 "주제만 같은 문단"(수두 예방접종 → 수두 문단)을 낮게 줄 수 있는지 본다. 서비스에는 아직 없다 (비교만).
  모델은 fastembed(rag 그룹, torch 없이 ONNX)로 돌린다.

채점
- 정답 있는 질문: Hit@1, Hit@3, MRR@3 (정답 문단이 몇 등에 나왔나. 3등 밖이면 0점)
- 정답 없는 질문: 문단을 하나라도 붙였으면 '엉뚱한 문단' (FP)
- 벡터·하이브리드는 유사도 기준값을 0부터 올려 가며 다시 채점한다 (기준값 훑기).
  추천 기준값: 기준값 0일 때의 Hit@3를 잃지 않는 값 중 FP가 가장 적은 것 (같으면 낮은 값).
  기준값은 처음 질문(set: dev)으로만 고르고, 새 질문(set: holdout)은 그 값 그대로 채점한다.
  holdout은 방법·기준값을 고를 때 보지 않은 질문이라, 고른 결과가 처음 질문에만 맞춘 것인지 확인할 수 있다.
  함께 적는 값: 정답 문단 유사도(질문마다 가장 높은 정답)와 정답 없는 질문의 1등 유사도 → 둘이 얼마나 갈리는지.

- 평가 질문은 지어낸 질문이라 OpenAI로 보내도 보호자 정보가 아니다 (서비스의 CHAT_OPENAI_QUESTIONS_CONSENTED와 별개).
- 벡터 DB는 CHROMA_DIR(기본 .chroma)에 모델별 컬렉션으로 넣는다. 평가 처방 문단(약 90개)만 넣으면 된다.
- 결과: evals/chat/results/compare_methods.json (기준값별 전체), compare_methods.md (표)
"""

from __future__ import annotations

import argparse
import json
import statistics
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app.services.chat.rag import TOP_K, Passage, kiwi_available, rrf, search, tokenize
from app.services.chat.vector_store import passage_text  # chromadb는 열 때만 불러온다
from evals.chat.run import _passages

ROOT = Path(__file__).resolve().parent
CASES_PATH = ROOT / "retrieval_cases.json"
OUT_DIR = ROOT / "results"
MODELS = {"e5": "intfloat/multilingual-e5-small", "openai": "text-embedding-3-small"}
MODEL_LABEL = {"e5": "e5-small", "openai": "OpenAI 3-small"}
# 리랭커 (fastembed TextCrossEncoder가 지원하는 다국어 모델). int8은 같은 모델을 가볍게 줄인 것 (약 0.6GB, 조금 덜 정확할 수 있음)
RERANKERS = {"bge": "BAAI/bge-reranker-v2-m3", "bge-int8": "BAAI/bge-reranker-v2-m3-int8"}
RERANK_LABEL = {"bge": "bge-reranker-v2-m3", "bge-int8": "bge-reranker-v2-m3 int8"}
RERANK_CANDIDATES = 10  # 리랭커가 다시 읽는 후보 수 (질문마다 이만큼 모델을 돌린다)
RERANK_BASE = ("kiwi", "e5")  # 후보를 뽑는 하이브리드: BM25 + Kiwi, e5-small
TOKENIZERS = {"bigram": "바이그램", "kiwi": "Kiwi"}
SWEEP_STEP = 0.005


@dataclass
class Case:
    id: str
    kind: str
    question: str
    gold: set[str]
    passages: list[Passage]
    set: str = "dev"  # dev: 방법·기준값을 고를 때 본 질문 / holdout: 고를 때 안 본 확인용 질문
    bm25: dict[str, list[Passage]] = field(default_factory=dict)  # 자르기 → BM25 순위 (MIN_SCORE 이상 전부)
    vector: dict[str, list[tuple[float, Passage]]] = field(default_factory=dict)  # 모델 → (유사도, 문단) 순위 (전부)
    # 리랭커 점수도 같은 모양으로 "rerank-bge" 같은 키에 넣는다 (후보 RERANK_CANDIDATES개만, 점수 순)


def load_cases() -> list[Case]:
    raw = json.loads(CASES_PATH.read_text(encoding="utf-8"))
    return [
        Case(
            c["id"],
            c.get("kind", "direct"),
            c["question"],
            set(c["expected_passage_ids"]),
            list(_passages(c["guide_case"])),
            c.get("set", "dev"),
        )
        for c in raw
    ]


def score(cases: list[Case], picks: dict[str, list[Passage]]) -> dict[str, Any]:
    """picks: 질문 id → 고른 문단(위에서 3개). Hit@1·Hit@3·MRR@3(정답 있는 질문), FP(정답 없는 질문)."""
    answerable = [c for c in cases if c.gold]
    no_answer = [c for c in cases if not c.gold]
    h1 = h3 = 0
    mrr = 0.0
    missed: list[str] = []
    for c in answerable:
        rank = next((i for i, p in enumerate(picks[c.id][:TOP_K], 1) if p.id in c.gold), None)
        h1 += rank == 1
        h3 += rank is not None
        mrr += 1 / rank if rank else 0
        if rank is None:
            missed.append(c.id)
    fp = [c.id for c in no_answer if picks[c.id]]
    return {
        "hit1": h1,
        "hit3": h3,
        "answerable": len(answerable),
        "mrr3": round(mrr / len(answerable), 4) if answerable else 0.0,
        "fp": len(fp),
        "no_answer": len(no_answer),
        "missed": missed,
        "fp_ids": fp,
    }


def vector_picks(c: Case, model: str, t: float) -> list[Passage]:
    return [p for s, p in c.vector[model] if s >= t][:TOP_K]


def hybrid_picks(c: Case, tok: str, model: str, t: float) -> list[Passage]:
    by_meaning = [p for s, p in c.vector[model] if s >= t]
    return rrf([c.bm25[tok], by_meaning])[:TOP_K]


def sweep(cases: list[Case], pick: Any, values: list[float]) -> list[dict[str, Any]]:
    rows = []
    for t in values:
        r = score(cases, {c.id: pick(c, t) for c in cases})
        r["threshold"] = round(t, 4)
        rows.append(r)
    return rows


def recommend(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """기준값 0의 Hit@3를 잃지 않는 값 중 FP가 가장 적은 것 (같으면 낮은 기준값)."""
    base = rows[0]["hit3"]
    keep = [r for r in rows if r["hit3"] >= base]
    return min(keep, key=lambda r: (r["fp"], r["threshold"]))


def rerank_picks(c: Case, key: str, t: float) -> list[Passage]:
    return [p for s, p in c.vector[f"rerank-{key}"] if s >= t][:TOP_K]


def make_reranker(model_name: str, threads: int = 1) -> Any:
    """(질문, 문단 글 목록) → 0~1 점수 목록. fastembed는 날 점수(logit)를 주므로 시그모이드로 바꾼다.
    threads: CPU 스레드 수. 기본 1은 벡터 모델과 같다 (#131 Bus Error는 torch로 돌릴 때였고, 이건 ONNX라 늘려 볼 수 있다).
    인텔 맥북 에어에서 1스레드로 bge 원본(2.3GB)은 610쌍에 수십 분 이상 걸렸다 (2026-12-14)."""
    import math

    from fastembed.rerank.cross_encoder import TextCrossEncoder  # rag 그룹이 있을 때만 (torch 없이 ONNX)

    model = TextCrossEncoder(model_name=model_name, threads=threads)

    def score_texts(question: str, texts: list[str]) -> list[float]:
        return [1 / (1 + math.exp(-x)) for x in model.rerank(question, texts)]

    return score_texts


def separation(cases: list[Case], model: str) -> dict[str, Any]:
    """정답 문단 유사도(질문마다 가장 높은 정답)와 정답 없는 질문의 1등 유사도."""
    gold = []
    for c in cases:
        if c.gold:
            sims = [s for s, p in c.vector[model] if p.id in c.gold]
            if sims:
                gold.append(max(sims))
    top1 = [c.vector[model][0][0] for c in cases if not c.gold and c.vector[model]]

    def summary(xs: list[float]) -> dict[str, float | None]:
        if not xs:
            return {"min": None, "median": None, "max": None}
        return {"min": round(min(xs), 4), "median": round(statistics.median(xs), 4), "max": round(max(xs), 4)}

    return {"gold_best": summary(gold), "no_answer_top1": summary(top1)}


def mix_picks(c: Case, lists: list[str], thresholds: dict[str, float], tok: str | None) -> list[Passage]:
    """BM25(tok가 있으면) + 모델마다 기준값 이상인 벡터 순위를 rrf로 합친 위에서 3개."""
    ranked = [c.bm25[tok]] if tok else []
    ranked += [[p for s, p in c.vector[m] if s >= thresholds[m]] for m in lists]
    return rrf(ranked)[:TOP_K]


def mix_methods(cases: list[Case], done: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """⑩ 섞기 셋·⑪ 벡터 둘. done: 이미 채점한 방법들 (거기서 고른 기준값을 그대로 쓴다)."""
    methods: list[dict[str, Any]] = []
    chosen = {(m["kind"], m.get("tokenizer"), m.get("model")): m["threshold"] for m in done}
    mixes = [
        ("mix3", "kiwi", {k: chosen[("hybrid", "kiwi", k)] for k in ("e5", "openai")}),  # ⑦·⑧에서 고른 값
        ("mix2", None, {k: chosen[("vector", None, k)] for k in ("e5", "openai")}),  # ③·④에서 고른 값
    ]
    for kind, tok, ts in mixes:
        zero = dict.fromkeys(ts, 0.0)
        methods.append(
            {
                "name": name(kind),
                "kind": kind,
                "tokenizer": tok,
                "model": "e5+openai",
                "threshold": " · ".join(f"{MODEL_LABEL[k]} {v}" for k, v in ts.items()),
                "thresholds": ts,
                "scores_at_zero": by_set(cases, lambda c, tk=tok, z=zero: mix_picks(c, list(z), z, tk)),
                "scores": by_set(cases, lambda c, tk=tok, t=ts: mix_picks(c, list(t), t, tk)),
            }
        )
    return methods


def name(kind: str, tok: str | None = None, model: str | None = None) -> str:
    if kind == "mix3":
        return "섞기 셋 (BM25 + Kiwi) + e5-small + OpenAI 3-small"
    if kind == "mix2":
        return "벡터 둘 e5-small + OpenAI 3-small"
    if kind == "rerank":
        return f"하이브리드 (BM25 + Kiwi) + e5-small → 리랭커 {RERANK_LABEL[model or 'bge']}"
    if kind == "bm25":
        return f"BM25 + {TOKENIZERS[tok or 'bigram']}"
    if kind == "vector":
        return f"벡터 {MODEL_LABEL[model or 'e5']}"
    return f"하이브리드 (BM25 + {TOKENIZERS[tok or 'bigram']}) + {MODEL_LABEL[model or 'e5']}"


SETS = {"dev": "처음 질문 (방법·기준값을 고를 때 본 질문)", "holdout": "새 질문 (고를 때 안 본 확인용)", "all": "전체"}


def by_set(cases: list[Case], pick: Any) -> dict[str, dict[str, Any]]:
    """세트별 점수. pick: 질문 → 고른 문단."""
    groups = {
        "dev": [c for c in cases if c.set == "dev"],
        "holdout": [c for c in cases if c.set == "holdout"],
        "all": cases,
    }
    return {k: score(g, {c.id: pick(c) for c in g}) for k, g in groups.items() if g}


def run(
    models: list[str], rerankers: list[str] | None = None, reranker_factory: Any = None, threads: int = 1
) -> dict[str, Any]:
    """BM25 두 가지 + 모델마다 벡터 1 · 하이브리드 2 (+ 리랭커마다 1). 벡터·하이브리드·리랭커의 기준값은 dev 질문으로만 고르고,
    holdout 질문은 그 기준값 그대로 채점한다 (고른 질문에만 맞춘 결과인지 확인).
    reranker_factory: 모델 이름 → 점수 함수 (테스트에서 가짜를 넣는다. 기본 make_reranker)."""
    cases = load_cases()
    dev = [c for c in cases if c.set == "dev"]
    out: dict[str, Any] = {
        "cases": {k: sum(1 for c in cases if c.set == k) for k in ("dev", "holdout")},
        "methods": [],
        "separation": {},
        "timing": {},
    }

    for tok in TOKENIZERS:
        if tok == "kiwi" and not kiwi_available():
            # 서비스는 Kiwi가 없으면 바이그램으로 자르지만, 비교에서는 바이그램 결과에 Kiwi 이름이 붙으면 안 된다
            raise SystemExit("Kiwi(kiwipiepy)가 없어요. uv sync --group rag로 설치한 뒤 다시 돌려 주세요.")
        tokenize("준비", tok)  # Kiwi는 처음 한 번 사전을 불러온다. 질문당 시간에 넣지 않으려고 먼저 부른다
        started = time.perf_counter()
        for c in cases:
            c.bm25[tok] = search(c.question, c.passages, k=len(c.passages), tokenizer=tok)
        ms = (time.perf_counter() - started) * 1000 / len(cases)
        out["methods"].append(
            {
                "name": name("bm25", tok),
                "kind": "bm25",
                "tokenizer": tok,
                "threshold": None,
                "scores": by_set(cases, lambda c, tk=tok: c.bm25[tk][:TOP_K]),
            }
        )
        out["timing"][f"bm25-{tok}"] = {"ms_per_question": round(ms, 2)}

    for key in models:
        from app.services.chat.vector_store import make_embedder, open_store  # rag 그룹이 있을 때만

        store = open_store(make_embedder(MODELS[key]))
        unique = {p.id: p for c in cases for p in c.passages}  # 처방이 달라도 같은 문단 번호면 같은 문단
        started = time.perf_counter()
        added = store.ensure(list(unique.values()))
        embed_s = time.perf_counter() - started
        started = time.perf_counter()
        for c in cases:
            c.vector[key] = store.search(c.question, c.passages, 0.0)
        ms = (time.perf_counter() - started) * 1000 / len(cases)
        out["timing"][key] = {
            "passages": len(unique),
            "newly_embedded": added,
            "embed_seconds": round(embed_s, 1),
            "ms_per_question": round(ms, 1),
        }
        out["separation"][key] = {k: separation(g, key) for k, g in (("dev", dev), ("all", cases))}
        values = [i * SWEEP_STEP for i in range(int(1 / SWEEP_STEP) + 1)]

        methods: list[tuple[str, str | None, Any]] = [("vector", None, lambda c, t, k=key: vector_picks(c, k, t))]
        methods += [("hybrid", tok, lambda c, t, k=key, tk=tok: hybrid_picks(c, tk, k, t)) for tok in TOKENIZERS]
        for kind, tok, pick in methods:
            rows = sweep(dev, pick, values)
            t = recommend(rows)["threshold"]
            out["methods"].append(
                {
                    "name": name(kind, tok, key),
                    "kind": kind,
                    "tokenizer": tok,
                    "model": key,
                    "threshold": t,
                    "scores_at_zero": by_set(cases, lambda c, p=pick: p(c, 0.0)),
                    "scores": by_set(cases, lambda c, p=pick, tt=t: p(c, tt)),
                    "sweep_dev": rows,
                }
            )

    if {"e5", "openai"} <= set(models):
        out["methods"] += mix_methods(cases, out["methods"])

    for key in rerankers or []:
        tok, base = RERANK_BASE
        scorer = (reranker_factory or make_reranker)(RERANKERS[key], threads)
        scorer("준비", ["준비"])  # 처음 한 번 모델을 불러온다. 질문당 시간에 넣지 않으려고 먼저 부른다
        started = time.perf_counter()
        for c in cases:
            # Kiwi + e5 하이브리드(기준값 0) 순위의 위쪽. hybrid_picks는 3개로 자르므로 직접 rrf로 만든다
            candidates = rrf([c.bm25[tok], [p for _, p in c.vector[base]]])[:RERANK_CANDIDATES]
            # 벡터·BM25와 같은 입력(제목·단락·본문): 식약처 문단은 제목이 약 이름이라 "뮤테란은 …?"에 필요하다
            scores = scorer(c.question, [passage_text(p) for p in candidates]) if candidates else []
            c.vector[f"rerank-{key}"] = sorted(zip(scores, candidates, strict=True), key=lambda x: -x[0])
        ms = (time.perf_counter() - started) * 1000 / len(cases)
        out["timing"][f"rerank-{key}"] = {
            "candidates": RERANK_CANDIDATES,
            "threads": threads,
            "ms_per_question": round(ms, 1),
        }
        out["separation"][f"rerank-{key}"] = {
            k: separation(g, f"rerank-{key}") for k, g in (("dev", dev), ("all", cases))
        }
        values = [i * SWEEP_STEP for i in range(int(1 / SWEEP_STEP) + 1)]
        pick = lambda c, t, k=key: rerank_picks(c, k, t)  # noqa: E731
        rows = sweep(dev, pick, values)
        t = recommend(rows)["threshold"]
        out["methods"].append(
            {
                "name": name("rerank", model=key),
                "kind": "rerank",
                "tokenizer": tok,
                "model": key,
                "threshold": t,
                "scores_at_zero": by_set(cases, lambda c, p=pick: p(c, 0.0)),
                "scores": by_set(cases, lambda c, p=pick, tt=t: p(c, tt)),
                "sweep_dev": rows,
            }
        )
    return out


def _row(m: dict[str, Any], t: str, r: dict[str, Any]) -> str:
    return (
        f"| {m['name']} | {t} | {r['hit1']}/{r['answerable']} | {r['hit3']}/{r['answerable']} | {r['mrr3']:.4f} "
        f"| {r['fp']}/{r['no_answer']} {', '.join(r['fp_ids'])} | {', '.join(r['missed'])} |"
    )


def _label(key: str) -> str:
    if key.startswith("rerank-"):
        return f"리랭커 {RERANK_LABEL[key.removeprefix('rerank-')]}"
    return MODEL_LABEL[key]


def markdown(out: dict[str, Any]) -> str:
    n = out["cases"]
    lines = [
        f"# 챗봇 검색 방법 비교 (처음 질문 {n['dev']}개 + 새 질문 {n['holdout']}개)",
        "",
        "벡터·하이브리드·리랭커의 기준값은 처음 질문(dev)으로만 골랐고, 새 질문(holdout)은 그 기준값 그대로 채점했어요.",
    ]
    for key, title in SETS.items():
        if not any(key in m["scores"] for m in out["methods"]):
            continue
        lines += [
            "",
            f"## {title}",
            "",
            "| 방법 | 기준값 | Hit@1 | Hit@3 | MRR@3 | 엉뚱한 문단 | 놓친 질문 |",
            "|---|---|---|---|---|---|---|",
        ]
        for m in out["methods"]:
            if key not in m["scores"]:
                continue
            if m["kind"] == "bm25":
                lines.append(_row(m, "—", m["scores"][key]))
            else:
                lines.append(_row(m, "0", m["scores_at_zero"][key]))
                lines.append(_row(m, str(m["threshold"]), m["scores"][key]))
    if out["separation"]:
        lines += [
            "",
            "## 유사도(리랭커는 점수): 정답 문단 vs 정답 없는 질문의 1등 (전체)",
            "",
            "| 모델 | 정답 문단 (최소 / 중간 / 최대) | 정답 없는 질문 1등 (최소 / 중간 / 최대) |",
            "|---|---|---|",
        ]
        for key, s in out["separation"].items():
            g, a = s["all"]["gold_best"], s["all"]["no_answer_top1"]
            lines.append(
                f"| {_label(key)} | {g['min']} / {g['median']} / {g['max']} | {a['min']} / {a['median']} / {a['max']} |"
            )
    lines += ["", "## 시간", "", "```", json.dumps(out["timing"], ensure_ascii=False, indent=2), "```", ""]
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--models", default="", help="벡터 모델: e5, openai (쉼표로). 비우면 BM25 두 가지만")
    parser.add_argument("--rerank", default="", help="리랭커: bge, bge-int8 (쉼표로). --models에 e5가 있어야 한다")
    parser.add_argument(
        "--threads", type=int, default=1, help="리랭커 CPU 스레드 수 (기본 1). 맥 코어 수까지 늘리면 빨라진다"
    )
    args = parser.parse_args()
    models = [m.strip() for m in args.models.split(",") if m.strip()]
    rerankers = [m.strip() for m in args.rerank.split(",") if m.strip()]
    for m in models:
        if m not in MODELS:
            parser.error(f"모르는 모델: {m} (e5, openai 중에서)")
    for m in rerankers:
        if m not in RERANKERS:
            parser.error(f"모르는 리랭커: {m} (bge, bge-int8 중에서)")
    if rerankers and RERANK_BASE[1] not in models:
        parser.error("리랭커는 Kiwi + e5 하이브리드 후보를 다시 채점해요. --models에 e5를 넣어 주세요")
    if args.threads < 1:
        parser.error("--threads는 1 이상이어야 해요")
    out = run(models, rerankers, threads=args.threads)
    OUT_DIR.mkdir(exist_ok=True)
    suffix = "_".join(["bm25", *models, *(f"rerank-{r}" for r in rerankers)])
    (OUT_DIR / f"compare_methods_{suffix}.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    md = markdown(out)
    (OUT_DIR / f"compare_methods_{suffix}.md").write_text(md, encoding="utf-8")
    print(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
