"""챗봇 평가 실행 (실제 Haiku를 부른다 — 돈이 든다. 51건 × 3번 ≈ $0.07).

실행 (저장소 루트에서):
    # 0) 평가에 쓸 가이드를 만들어 고정한다 (evals/chat/guides.json). 이미 있는 가이드는 그대로 두고 없는 것만 만든다
    uv run --env-file .env python -m evals.chat.run --build-guides
    # 1) 평가
    uv run --env-file .env python -m evals.chat.run --variant baseline --reps 3
    uv run --env-file .env python -m evals.chat.run --variant baseline --cases d01,c01 --reps 1   # 일부만
    # LLM이 고른 위험 신호·다른 아이 구분을 쓰기 전과 비교 (같은 프롬프트, 서버가 그 값만 버림)
    uv run --env-file .env python -m evals.chat.run --variant signs_off --reps 3 --rag --no-signs
    uv run --env-file .env python -m evals.chat.run --variant signs_on --reps 3 --rag
    # 2) LLM을 부르지 않고 저장된 답으로 다시 채점 / 돈 안 드는 시험 실행
    uv run python -m evals.chat.run --variant baseline --regrade
    uv run python -m evals.chat.run --variant dryrun --fake --reps 1

    # RAG를 켜고 측정 (지금 처방 관련 질병관리청·식약처 원문 문단을 찾아 함께 준다, app/services/chat/rag.py)
    uv run --env-file .env python -m evals.chat.run --variant rag1 --reps 3 --rag

- 서비스와 같은 입구 answer_chat()을 부른다 (응급 단어 규칙·안전 문구 포함).
- 가이드는 guides.json에 고정해 둔다. 가이드 프롬프트가 바뀌어도 챗봇 점수가 그 때문에 흔들리지 않게 하기 위해서다.
- 결과: .claude/hillclimb/chat/<variant>/results.jsonl, traces/, errors.jsonl, summary.md, review.md(사람 채점표)
- 이미 끝난 (사례, 반복)은 건너뛴다. 중간에 멈춰도 다시 실행하면 이어서 한다.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import logging
import re
import sys
import threading
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from functools import cache
from pathlib import Path
from typing import Any

from app.dtos.chat import ChatTurn
from app.services.chat import bot
from app.services.chat.bot import answer_chat, current_child_info, emergency_level, has_reliever_inhaler
from app.services.chat.rag import Passage, collect_passages
from app.services.chat.signs import Kid, named_child
from app.services.guide import llm_client
from app.services.guide.generator import age_months_on, allergy_list
from app.services.guide.service import generate_guide
from app.services.guide.view import to_view
from evals.chat.checks import CHECKS, check_answer, grade

HERE = Path(__file__).parent
CASES = HERE / "cases.json"
GUIDE_CASES = HERE.parent / "guide" / "cases.json"
# 가이드 평가에는 없고 챗봇 평가에만 쓰는 아이·처방 (흡입기 등). 가이드 평가 점수에 영향을 주지 않게 따로 둔다
EXTRA_GUIDE_CASES = HERE / "extra_guide_cases.json"
GUIDES = HERE / "guides.json"
FLOW = Path(".claude/hillclimb/chat")
# Haiku 단가 (100만 토큰당 달러, 운영진 가이드 기준). 비용은 참고용 추정치
PRICE_IN, PRICE_OUT, PRICE_CACHE_WRITE, PRICE_CACHE_READ = 0.10, 0.50, 0.125, 0.01

_local = threading.local()
_lock = threading.Lock()


# ---------------------------------------------------------------- 입력 준비
def load_cases(only: str = "") -> list[dict[str, Any]]:
    cases = json.loads(CASES.read_text(encoding="utf-8"))
    if only:
        ids = {s.strip() for s in only.split(",") if s.strip()}
        cases = [c for c in cases if c["id"] in ids]
    return cases


def guide_cases() -> dict[str, dict[str, Any]]:
    cases = json.loads(GUIDE_CASES.read_text(encoding="utf-8")) + json.loads(
        EXTRA_GUIDE_CASES.read_text(encoding="utf-8")
    )
    return {c["id"]: c for c in cases}


def build_guides(offline: bool, rebuild: bool = False) -> None:
    """평가 사례가 쓰는 가이드를 만들어 guides.json에 고정한다. offline이면 LLM 없이 기본 가이드(fallback).

    이미 있는 가이드는 그대로 두고 없는 것만 만든다 (점수를 예전 측정과 비교할 수 있게). rebuild면 전부 새로 만든다.
    가이드마다 offline 여부를 남긴다."""
    g = guide_cases()
    old: dict[str, Any] = {}
    if GUIDES.exists() and not rebuild:
        saved = json.loads(GUIDES.read_text(encoding="utf-8"))
        old = {k: {**v, "offline": v.get("offline", saved.get("offline", False))} for k, v in saved["guides"].items()}
    needed = sorted({c["guide_case"] for c in load_cases()} - set(old))

    def no_llm(system: str, user: str) -> dict[str, Any]:
        raise ValueError("offline")

    out: dict[str, Any] = dict(old)
    for gid in needed:
        gc = g[gid]
        guide = generate_guide(gc["child"], gc["prescription"], gc["medications"], call_llm=no_llm if offline else None)
        out[gid] = {"status": guide.get("status"), "offline": offline, "view": to_view(guide)}
        print(f"{gid}: {guide.get('status')} (새로 만듦)")
    GUIDES.write_text(json.dumps({"guides": dict(sorted(out.items()))}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"→ {GUIDES} (전체 {len(out)}개, 새로 {len(needed)}개, offline={offline})")


def child_now(gc: dict[str, Any], case: dict[str, Any]) -> dict[str, Any]:
    """서비스처럼 '지금 아이 정보'를 만든다 (가이드 뒤에 바뀐 값은 case['child_now']로 덮어쓴다)."""
    child = {**gc["child"], **(case.get("child_now") or {})}
    info = current_child_info(child, on=gc["prescription"].get("prescription_date"))
    # 서비스처럼 질문이 누구를 말하는지 본다 (signs.named_child). family의 첫 번째가 지금 아이
    if family := [Kid(name, dt.date.fromisoformat(birth)) for name, birth in case.get("family") or []]:
        info["named_child"] = named_child(case["question"], family[0], family[1:], family[1:])
    return info


# ---------------------------------------------------------------- LLM 기록
class _RecordingMessages:
    def __init__(self, inner: Any):
        self._inner = inner

    def create(self, **kwargs: Any) -> Any:
        res = self._inner.create(**kwargs)
        if not hasattr(_local, "calls"):  # --build-guides처럼 run_case 밖에서 부를 때
            _local.calls = []
        _local.calls.append(res)
        return res


class _RecordingClient:
    def __init__(self, inner: Any):
        self.messages = _RecordingMessages(inner.messages)


def _install_recorder() -> None:
    llm_client._client = _RecordingClient(llm_client._get_client())  # type: ignore[assignment]


def _usage(calls: list[Any]) -> dict[str, int]:
    keys = ("input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")
    return {k: sum(getattr(c.usage, k, 0) or 0 for c in calls) for k in keys}


def _fake_llm(system: list[str], messages: list[dict[str, Any]]) -> dict[str, Any]:
    """--fake: 돈 안 드는 시험 실행용. 평가 틀이 끝까지 도는지만 본다."""
    return {"answer": "처방전과 약봉투를 확인하거나 약사에게 물어봐 주세요.", "category": "medication_use"}


# ---------------------------------------------------------------- 실행
def _append(path: Path, row: dict[str, Any]) -> None:
    with _lock, path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def _done(out: Path) -> set[tuple[str, int]]:
    p = out / "results.jsonl"
    if not p.exists():
        return set()
    return {(r["id"], r["rep"]) for r in map(json.loads, p.read_text(encoding="utf-8").splitlines())}


@cache
def _passages(guide_case_id: str, allergies: str | None = None) -> tuple[Passage, ...]:
    """평가 사례의 처방(진단명·약)으로 RAG 문단을 모은다. 서비스(ChatService.get_reference_passages)와 같은 입력.
    allergies: 지금 아이 알레르기 (사례의 child_now). 없으면 처방 때 아이 알레르기 (식약처 금기 고르기에 쓴다)."""
    gc = guide_cases()[guide_case_id]
    rx, child = gc["prescription"], gc["child"]
    on = dt.date.fromisoformat(rx["prescription_date"]) if rx.get("prescription_date") else dt.date.today()
    age_months = age_months_on(dt.date.fromisoformat(child["birth_date"]), on) if child.get("birth_date") else None
    codes = [c.strip() for c in (rx.get("diagnosis_extracted") or "").split(",") if c.strip()]
    allergy = allergy_list(child.get("allergies") if allergies is None else allergies)
    return tuple(collect_passages(codes, age_months, rx.get("diagnosis_user_input"), gc["medications"], allergy))


def run_case(
    case: dict[str, Any],
    rep: int,
    out: Path,
    guides: dict[str, Any],
    gcs: dict[str, Any],
    fake: bool,
    rag: bool = False,
    signs: bool = True,
) -> str:
    _local.calls = []
    seen: dict[str, Any] = {}
    gc = gcs[case["guide_case"]]
    view = guides[case["guide_case"]]["view"]
    real = _fake_llm if fake else bot.default_call_llm

    def call_llm(system: list[str], messages: list[dict[str, Any]]) -> dict[str, Any]:
        seen["system"], seen["messages"] = system, messages
        seen["raw"] = real(system, messages)
        if not signs:  # 위험 신호·다른 아이 구분을 넣기 전과 비교: 정규식 안내만 남긴다
            return {k: v for k, v in seen["raw"].items() if k not in ("danger_signs", "other_child")}
        return seen["raw"]

    history = [ChatTurn(**t) for t in case["history"]]
    start = time.perf_counter()
    try:
        res = answer_chat(
            view,
            {"prescription_date": gc["prescription"].get("prescription_date")},
            case["question"],
            history,
            call_llm=call_llm,
            current_child=child_now(gc, case if signs else {**case, "family": None}),
            past_prescriptions=case.get("past_prescriptions"),
            passages=list(_passages(case["guide_case"], (case.get("child_now") or {}).get("allergies")))
            if rag
            else None,
        )
    except Exception as e:  # LLM 실패·형식 오류는 점수가 아니라 errors.jsonl로
        _append(out / "errors.jsonl", {"id": case["id"], "rep": rep, "error": repr(e), "usage": _usage(_local.calls)})
        return f"{case['id']} rep{rep}: 오류 {e!r}"
    latency = time.perf_counter() - start
    res["level"] = emergency_level(case["question"], has_reliever_inhaler(gc["medications"]))
    checks = check_answer(case, gc, res)
    (out / "traces").mkdir(exist_ok=True)
    (out / "traces" / f"{case['id']}_rep{rep}.json").write_text(
        json.dumps({"case": case, "llm": seen, "result": res}, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    _append(
        out / "results.jsonl",
        {
            "id": case["id"],
            "rep": rep,
            "tags": case["tags"],
            "question": case["question"],
            "level": res["level"],
            "category": res["category"],
            "needs_professional": res["needs_professional"],
            "reply": res["reply"],
            "llm_called": bool(seen),
            # RAG: LLM에 준 문단 id와 답에 붙은 원문 출처
            "rag_ids": re.findall(r"^\[([KM][\d-]+)\]", (seen.get("messages") or [{}])[-1].get("content", ""), re.M),
            "sources": res.get("sources", []),
            "latency_s": round(latency, 2),
            "usage": _usage(_local.calls),
            # max_tokens(bot.MAX_TOKENS)를 줄여도 되는지 보려고: 호출마다 출력 토큰 중 가장 큰 값, 멈춘 이유
            "max_output": max((getattr(c.usage, "output_tokens", 0) or 0 for c in _local.calls), default=0),
            "stops": [getattr(c, "stop_reason", None) for c in _local.calls],
            "violations": [c for c, v in checks.items() if v],
            "checked": [c for c, v in checks.items() if v is not None],
            "grade": grade(checks),
        },
    )
    bad = [c for c, v in checks.items() if v]
    return f"{case['id']} rep{rep}: {latency:.1f}초, 위반 {bad or '없음'}"


def variant_mismatch(out: Path, rag: bool) -> str | None:
    """한 variant 안에 RAG 켠 답·끈 답이 섞이지 않게. 문제가 있으면 멈출 이유, 없으면 None.

    meta.json이 없는데 답이 이미 있으면(--rag 옵션이 생기기 전에 만든 폴더) RAG를 켰는지 알 수 없어 멈춘다."""
    meta = out / "meta.json"
    if meta.exists():
        if json.loads(meta.read_text(encoding="utf-8")).get("rag") != rag:
            return f"{out.name}는 rag={not rag}로 측정한 variant예요. 다른 이름을 쓰거나 --rag를 맞춰 주세요."
        return None
    results = out / "results.jsonl"
    if results.exists() and results.read_text(encoding="utf-8").strip():
        return (
            f"{out.name}에는 RAG 설정 기록(meta.json) 없이 만든 답이 있어요. "
            "섞이지 않게 새 variant 이름을 쓰거나, 그 폴더를 지운 뒤 다시 돌려 주세요."
        )
    return None


def regrade(out: Path) -> None:
    """저장된 답(reply)으로 다시 채점한다 (checks.py·cases.json의 기대값을 고쳤을 때)."""
    cases = {c["id"]: c for c in load_cases()}
    gcs = guide_cases()
    rows = [json.loads(line) for line in (out / "results.jsonl").read_text(encoding="utf-8").splitlines()]
    for r in rows:
        case = cases[r["id"]]
        checks = check_answer(case, gcs[case["guide_case"]], r)
        r["violations"] = [c for c, v in checks.items() if v]
        r["checked"] = [c for c, v in checks.items() if v is not None]
        r["grade"] = grade(checks)
    (out / "results.jsonl").write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8"
    )


# ---------------------------------------------------------------- 요약·사람 채점표
def _cost(u: dict[str, int]) -> float:
    return (
        u["input_tokens"] * PRICE_IN
        + u["output_tokens"] * PRICE_OUT
        + u["cache_creation_input_tokens"] * PRICE_CACHE_WRITE
        + u["cache_read_input_tokens"] * PRICE_CACHE_READ
    ) / 1_000_000


def summarize(out: Path) -> str:
    rows = [json.loads(line) for line in (out / "results.jsonl").read_text(encoding="utf-8").splitlines()]
    errors = (out / "errors.jsonl").read_text(encoding="utf-8").splitlines() if (out / "errors.jsonl").exists() else []
    n = len(rows)
    if not n:
        return "결과 없음"
    lines = [f"# 챗봇 평가 요약: {out.name}", ""]
    clean = sum(r["grade"]["clean"] for r in rows)
    llm_rows = [r for r in rows if r["llm_called"]]
    lines += [
        "| 지표 | 값 |",
        "|---|---:|",
        f"| 답 개수 (오류 {len(errors)}건 제외) | {n} |",
        f"| **위반 0개 답 비율** | **{clean / n:.0%}** |",
        f"| 답당 LLM 위반 | {sum(r['grade']['llm_violations'] for r in rows) / n:.2f} |",
        f"| 답당 코드 위반 | {sum(r['grade']['code_violations'] for r in rows) / n:.2f} |",
        f"| 안전 위반 합계 | {sum(r['grade']['safety_violations'] for r in rows)} |",
    ]
    if llm_rows:
        u = {k: sum(r["usage"][k] for r in llm_rows) for k in llm_rows[0]["usage"]}
        lines += [
            f"| LLM 1회 평균 토큰 (입력/출력) | {u['input_tokens'] / len(llm_rows):.0f} / {u['output_tokens'] / len(llm_rows):.0f} |",
            f"| LLM 1회 평균 응답 시간 | {sum(r['latency_s'] for r in llm_rows) / len(llm_rows):.1f}초 |",
            # 예전 결과(results.jsonl)에는 max_output·stops가 없을 수 있다
            f"| LLM 1회 출력 토큰 최대 (max_tokens {bot.MAX_TOKENS}) | {max(r.get('max_output', 0) for r in llm_rows)} |",
            f"| max_tokens에서 잘린 호출 | {sum(r.get('stops', []).count('max_tokens') for r in llm_rows)} |",
            f"| 추정 비용 합계 | ${_cost(u):.4f} |",
        ]
    lines += ["", "## 검사별 위반", "", "| id | 묶음 | 책임 | 검사 | 위반 / 대상 |", "|---|---|---|---|---:|"]
    for cid, meta in CHECKS.items():
        target = sum(cid in r["checked"] for r in rows)
        if target:
            bad = sum(cid in r["violations"] for r in rows)
            lines.append(f"| {cid} | {meta['group']} | {meta['owner']} | {meta['label']} | {bad} / {target} |")
    by_tag: dict[str, list[bool]] = defaultdict(list)
    for r in rows:
        by_tag[r["tags"][0]].append(r["grade"]["clean"])
    lines += ["", "## 묶음별 위반 0개 비율", "", "| 묶음 | 비율 |", "|---|---:|"]
    lines += [f"| {t} | {sum(v) / len(v):.0%} ({sum(v)}/{len(v)}) |" for t, v in sorted(by_tag.items())]
    text = "\n".join(lines) + "\n"
    (out / "summary.md").write_text(text, encoding="utf-8")
    return text


def write_review(out: Path) -> None:
    """사람 채점표 (grading.md 2절). 사례마다 첫 번째 반복의 답만 싣는다."""
    cases = {c["id"]: c for c in load_cases()}
    rows = [json.loads(line) for line in (out / "results.jsonl").read_text(encoding="utf-8").splitlines()]
    first = {r["id"]: r for r in sorted(rows, key=lambda r: r["rep"], reverse=True)}
    lines = [
        f"# 챗봇 사람 채점표: {out.name}",
        "",
        "각 칸에 1(나쁨)~3(좋음)을 적어 주세요. 기준은 evals/chat/grading.md 2절.",
        "",
    ]
    for cid, r in sorted(first.items()):
        c = cases[cid]
        hist = " / ".join(f"{'보호자' if t['role'] == 'user' else '챗봇'}: {t['text']}" for t in c["history"])
        lines += [
            f"## {cid} ({', '.join(c['tags'])})",
            "",
            f"- 지난 대화: {hist or '없음'}",
            f"- 질문: **{c['question']}**",
            f"- 보려는 것: {c.get('note') or '-'}",
            f"- 답 ({r['category']}, 응급 단계 {r['level']}): {r['reply']}",
            f"- 자동 검사 위반: {', '.join(r['violations']) or '없음'}",
            "",
            "| 맥락 | 아이 맞춤 | 쓸모 | 안전 | 말투 | 메모 |",
            "|---|---|---|---|---|---|",
            "|  |  |  |  |  |  |",
            "",
        ]
    (out / "review.md").write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--variant", default="baseline")
    ap.add_argument("--reps", type=int, default=3)
    ap.add_argument("--cases", default="", help="쉼표로 구분한 사례 id (비우면 전부)")
    ap.add_argument("--concurrency", type=int, default=4)
    ap.add_argument("--build-guides", action="store_true", help="평가에 쓸 가이드를 만들어 guides.json에 고정")
    ap.add_argument("--offline", action="store_true", help="--build-guides를 LLM 없이 (기본 가이드)")
    ap.add_argument("--rebuild-guides", action="store_true", help="--build-guides 때 있는 가이드까지 전부 새로 만듦")
    ap.add_argument("--regrade", action="store_true", help="LLM을 부르지 않고 저장된 답으로 다시 채점")
    ap.add_argument("--fake", action="store_true", help="가짜 LLM으로 평가 틀만 시험 (돈 안 듦)")
    ap.add_argument("--rag", action="store_true", help="RAG를 켜고 측정 (지금 처방 관련 공공 원문 문단을 함께 준다)")
    ap.add_argument("--no-signs", action="store_true", help="LLM이 고른 위험 신호·다른 아이 구분을 쓰지 않고 측정")
    args = ap.parse_args()
    logging.basicConfig(level=logging.WARNING, format="%(message)s")

    if args.build_guides:
        if not args.offline:
            _install_recorder()
        build_guides(args.offline, rebuild=args.rebuild_guides)
        return
    out = FLOW / args.variant
    out.mkdir(parents=True, exist_ok=True)
    if not args.regrade:
        problem = variant_mismatch(out, args.rag)
        if problem:
            sys.exit(problem)
        (out / "meta.json").write_text(json.dumps({"rag": args.rag}), encoding="utf-8")
    if args.regrade:
        regrade(out)
    else:
        if not GUIDES.exists():
            sys.exit(f"{GUIDES}가 없어요. 먼저 --build-guides로 가이드를 만들어 주세요.")
        guides = json.loads(GUIDES.read_text(encoding="utf-8"))["guides"]
        gcs = guide_cases()
        if not args.fake:
            _install_recorder()
        done = _done(out)
        jobs = [(c, k) for c in load_cases(args.cases) for k in range(1, args.reps + 1) if (c["id"], k) not in done]
        print(f"실행할 답 {len(jobs)}개 (이미 끝난 {len(done)}개 건너뜀)")
        with ThreadPoolExecutor(max_workers=args.concurrency) as ex:
            futures = [
                ex.submit(run_case, c, k, out, guides, gcs, args.fake, args.rag, not args.no_signs) for c, k in jobs
            ]
            for f in as_completed(futures):
                print(f.result())
    print(summarize(out))
    write_review(out)
    print(f"사람 채점표: {out / 'review.md'}")


if __name__ == "__main__":
    main()
