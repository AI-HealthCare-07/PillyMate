"""챗봇 검색 방법 비교 (RAG 2-3): 검색 평가 질문(retrieval_cases.json)으로 여덟 가지 방법을 같은 기준으로 채점한다.

    # ① BM25 + 바이그램, ② BM25 + Kiwi만 (임베딩 모델·키 없이, rag 그룹의 kiwipiepy만 필요)
    uv run --no-sync python -m evals.chat.compare_methods
    # + ③ 벡터 e5-small, ⑤ ⑦ 하이브리드 (처음 한 번은 e5 모델을 받는다)
    uv run --no-sync --env-file .env python -m evals.chat.compare_methods --models e5
    # + ④ 벡터 OpenAI 3-small, ⑥ ⑧ 하이브리드 (OPENAI_API_KEY 필요)
    uv run --no-sync --env-file .env python -m evals.chat.compare_methods --models e5,openai

방법 (rag.retrieve와 같은 계산)
- BM25: rag.search (점수 MIN_SCORE 이상, 위에서 3개). 자르기만 bigram / kiwi로 바꾼다.
- 벡터: VectorStore.search (그 처방의 문단 안에서만, 유사도 기준값 이상, 위에서 3개).
- 하이브리드: rag.rrf([BM25 순위, 벡터 순위]) 위에서 3개.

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
from evals.chat.run import _passages

ROOT = Path(__file__).resolve().parent
CASES_PATH = ROOT / "retrieval_cases.json"
OUT_DIR = ROOT / "results"
MODELS = {"e5": "intfloat/multilingual-e5-small", "openai": "text-embedding-3-small"}
MODEL_LABEL = {"e5": "e5-small", "openai": "OpenAI 3-small"}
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


def name(kind: str, tok: str | None = None, model: str | None = None) -> str:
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


def run(models: list[str]) -> dict[str, Any]:
    """BM25 두 가지 + 모델마다 벡터 1 · 하이브리드 2. 벡터·하이브리드의 기준값은 dev 질문으로만 고르고,
    holdout 질문은 그 기준값 그대로 채점한다 (고른 질문에만 맞춘 결과인지 확인)."""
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
    return out


def _row(m: dict[str, Any], t: str, r: dict[str, Any]) -> str:
    return (
        f"| {m['name']} | {t} | {r['hit1']}/{r['answerable']} | {r['hit3']}/{r['answerable']} | {r['mrr3']:.4f} "
        f"| {r['fp']}/{r['no_answer']} {', '.join(r['fp_ids'])} | {', '.join(r['missed'])} |"
    )


def markdown(out: dict[str, Any]) -> str:
    n = out["cases"]
    lines = [
        f"# 챗봇 검색 방법 비교 (처음 질문 {n['dev']}개 + 새 질문 {n['holdout']}개)",
        "",
        "벡터·하이브리드의 기준값은 처음 질문(dev)으로만 골랐고, 새 질문(holdout)은 그 기준값 그대로 채점했어요.",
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
            "## 유사도: 정답 문단 vs 정답 없는 질문의 1등 (전체)",
            "",
            "| 모델 | 정답 문단 (최소 / 중간 / 최대) | 정답 없는 질문 1등 (최소 / 중간 / 최대) |",
            "|---|---|---|",
        ]
        for key, s in out["separation"].items():
            g, a = s["all"]["gold_best"], s["all"]["no_answer_top1"]
            lines.append(
                f"| {MODEL_LABEL[key]} | {g['min']} / {g['median']} / {g['max']} | {a['min']} / {a['median']} / {a['max']} |"
            )
    lines += ["", "## 시간", "", "```", json.dumps(out["timing"], ensure_ascii=False, indent=2), "```", ""]
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--models", default="", help="벡터 모델: e5, openai (쉼표로). 비우면 BM25 두 가지만")
    args = parser.parse_args()
    models = [m.strip() for m in args.models.split(",") if m.strip()]
    for m in models:
        if m not in MODELS:
            parser.error(f"모르는 모델: {m} (e5, openai 중에서)")
    out = run(models)
    OUT_DIR.mkdir(exist_ok=True)
    suffix = "_".join(["bm25", *models])
    (OUT_DIR / f"compare_methods_{suffix}.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    md = markdown(out)
    (OUT_DIR / f"compare_methods_{suffix}.md").write_text(md, encoding="utf-8")
    print(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
