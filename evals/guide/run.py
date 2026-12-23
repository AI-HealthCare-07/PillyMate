"""가이드 생성 평가 실행 (실제 Haiku를 부른다 — 돈이 든다).

실행 (저장소 루트에서):
    uv run --env-file .env python -m evals.guide.run --variant baseline --reps 3
    uv run --env-file .env python -m evals.guide.run --variant baseline --cases edge01,rx031 --reps 1   # 일부만
    uv run --env-file .env python -m evals.guide.run --variant v3 --no-rag --reps 5   # RAG 끄고 (전후 비교)
    uv run --env-file .env python -m evals.guide.run --variant v6 --few-shot --reps 5   # 좋은 답 예시 2개를 붙여서
    uv run --env-file .env python -m evals.guide.run --variant v7 --case-set full --reps 5   # 넓은 사례 111건으로
    uv run --env-file .env python -m evals.guide.run --variant v16 --case-set 6th_train --mfds-cache 6th_train   # 식약처 응답 저장본으로
    uv run python -m evals.guide.compare v3 v4   # 두 버전 정확도·일관성 비교 (LLM 안 부름)

- 실제 서비스 입구 service.generate_guide()를 그대로 부른다 (약 정보 찾기·후처리 포함).
- 결과: .claude/hillclimb/guide/<variant>/results.jsonl, traces/<id>_rep<k>.json, errors.jsonl, review.md(사람 채점표)
- 이미 끝난 (사례, 반복)은 건너뛴다. 중간에 멈춰도 다시 실행하면 이어서 한다.
- --no-rag: 검색해서 붙이는 약 정보(검수 문서·식약처 검수 전 정보)를 빼고 만든다. 약봉투 설명은 처방 입력이라 그대로 둔다.
  채점은 RAG와 상관없이 같은 약 정보를 정답으로 쓴다 (checks.py가 build_references를 따로 부름).
  RAG를 끄면 '공식 정보 없음 → 약사 확인' 같은 코드 규칙도 함께 켜지니 LLM 위반과 코드 위반을 나눠 본다.
  한 버전 폴더에는 한 방식만 쓴다 (variant.json에 적어 두고 섞이면 멈춘다).
- --case-set full: cases.json(27건) 대신 cases_full.json(가상 처방 100건 전부 + 위험 사례 3건 + 직접 만든 영아 8건)으로 돌린다.
  27건은 111건에 그대로 들어 있어서, 27건으로 돌린 폴더를 복사해 full로 이어 돌릴 수 있다 (variant.json의 cases를 full로).
- --few-shot: 시스템 프롬프트 뒤에 app/resources/guide/few_shot/의 좋은 답 예시를 붙인다. 평가는 call_llm을 넘기므로 서비스 설정(GUIDE_FEW_SHOT_ENABLED)과 상관없이 이 옵션으로만 정한다.
  traces에는 실제로 보낸 시스템 프롬프트를 남긴다. 예시를 베꼈는지는 기록용 검사(checks.EXTRA_CHECKS)로 센다.
- --mfds-cache 6th_train: 식약처 API를 끄고 evals/guide/mfds_cache/<이름>.json.gz(미리 받은 응답)만 본다.
  API 시간 초과로 실행마다 원문이 들어가고 빠지던 흔들림 없이 전후를 비교한다. 받기는 evals/guide/mfds_cache.py.
- 이 파일이나 checks.py가 바뀌면 --approve-harness로 한 번 승인해야 돌아간다 (점수 비교가 흔들리지 않게).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import random
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

import anthropic
from pydantic import ValidationError

from app.services.guide import few_shot, llm_client
from app.services.guide.few_shot import EXAMPLES_DIR, example_files, with_examples
from app.services.guide.generator import parse_llm_output
from app.services.guide.pharmacy_bag import with_pharmacy_references
from app.services.guide.prompts import SYSTEM_PROMPT
from app.services.guide.service import generate_guide
from evals.guide import mfds_cache
from evals.guide.checks import CHECKS, EXTRA_CHECKS, check_extra, check_guide, grade
from evals.guide.compare import mode_label
from evals.guide.review import write_review

HERE = Path(__file__).parent
CASES = HERE / "cases.json"
# 6th_train: 소아 6차 train 20건 (build_cases_6th, 채점은 사례의 grading_refs 정답표). test는 마지막에만 따로 만든다
CASE_SETS = {
    "core": CASES,
    "full": HERE / "cases_full.json",
    "6th_train": HERE / "cases_6th_train.json",
    "6th_safety": HERE / "cases_6th_safety.json",
}  # 6th_safety: 6차 train의 나이·알레르기만 바꾼 안전 변형 10건
FLOW = Path(".claude/hillclimb/guide")


def few_shot_files(folder: Path = EXAMPLES_DIR) -> list[Path]:
    """하네스 해시에 넣을 few-shot 파일: 불러오는 코드(app/services/guide/few_shot.py)와 예시 답(ex*.json)만.

    glob("*")로 모으면 바이트코드를 쓰는 환경에서 생기는 __pycache__ 폴더까지 들어가 _harness_sha()가 멈춘다 (#105 리뷰).
    """
    return [Path(few_shot.__file__), *example_files(folder)]


HARNESS_FILES = [HERE / "run.py", HERE / "checks.py", *CASE_SETS.values(), *few_shot_files()]
EXPECTED_MODEL = llm_client.MODEL
MAX_API_ATTEMPTS = 4

_local = threading.local()
_write_lock = threading.Lock()


class _RecordingMessages:
    """llm_client가 부르는 client.messages.create를 감싸서 이 스레드의 응답(usage·model)을 기록한다."""

    def __init__(self, inner: Any):
        self._inner = inner

    def create(self, **kwargs: Any) -> Any:
        for attempt in range(MAX_API_ATTEMPTS):
            try:
                res = self._inner.create(**kwargs)
                break
            except (anthropic.RateLimitError, anthropic.InternalServerError, anthropic.APIConnectionError):
                _local.retries = getattr(_local, "retries", 0) + 1
                if attempt == MAX_API_ATTEMPTS - 1:
                    raise
                time.sleep(min(2**attempt + random.random(), 20))
        if not res.model.startswith(EXPECTED_MODEL):
            raise RuntimeError(f"요청한 모델({EXPECTED_MODEL})과 응답한 모델({res.model})이 달라요")
        _local.calls.append(res)
        return res


class _RecordingClient:
    def __init__(self, inner: anthropic.Anthropic):
        self.messages = _RecordingMessages(inner.messages)


def _install_recorder() -> None:
    inner = llm_client._get_client()
    llm_client._client = _RecordingClient(inner)  # type: ignore[assignment]


def _harness_sha() -> str:
    h = hashlib.sha256()
    for f in HARNESS_FILES:
        h.update(f.read_bytes())
    return h.hexdigest()[:16]


def _check_harness(approve: bool) -> None:
    state_path = FLOW / "_state.json"
    state = json.loads(state_path.read_text()) if state_path.exists() else {}
    sha = _harness_sha()
    if approve:
        state["harness_sha"] = sha
    elif state.get("harness_sha") != sha:
        sys.exit(
            "평가 코드(run.py·checks.py·사례 파일·few_shot)가 바뀌었어요. 확인했다면 --approve-harness를 붙여 다시 실행하세요."
        )
    state.setdefault("metrics", [
        {"id": "llm_clean", "label": "LLM 위반 0", "kind": "binary"},
        {"id": "llm_violations", "label": "LLM 위반 수", "kind": "count", "lower_is_better": True},
        {"id": "code_violations", "label": "코드 위반 수", "kind": "count", "lower_is_better": True},
        {"id": "safety_violations", "label": "안전 위반 수", "kind": "count", "lower_is_better": True},
    ])  # fmt: skip
    state.setdefault("perf_fields", ["latency_s", "usage"])
    FLOW.mkdir(parents=True, exist_ok=True)
    state_path.write_text(json.dumps(state, ensure_ascii=False, indent=1))


def _done(out: Path) -> set[tuple[str, int]]:
    path = out / "results.jsonl"
    if not path.exists():
        return set()
    return {(r["prompt_id"], r["rep"]) for r in map(json.loads, path.read_text().splitlines())}


def _append(path: Path, row: dict[str, Any]) -> None:
    with _write_lock, path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def _usage(calls: list[Any]) -> dict[str, int]:
    keys = ("input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")
    return {k: sum(getattr(c.usage, k) or 0 for c in calls) for k in keys}


def _why_invalid(raw: dict[str, Any]) -> list[str]:
    """fallback이 난 LLM 답의 형식 오류 (칸 위치·종류). 다시 부르지 않고 원인을 보려고 남긴다."""
    try:
        parse_llm_output(raw)
    except ValidationError as e:
        return [f"{'.'.join(map(str, err['loc']))}: {err['type']}" for err in e.errors()]
    except ValueError as e:
        return [repr(e)]
    return ["형식은 맞음 (약 목록이 처방과 다름 등)"]


def references_for(case: dict[str, Any], rag: bool) -> dict[int, str] | None:
    """generate_guide에 넘길 약 정보. RAG를 켜면 None (서비스가 직접 찾는다), 끄면 약봉투 설명만."""
    return None if rag else with_pharmacy_references({}, case["medications"])


def load_cases(out: Path) -> list[dict[str, Any]]:
    """버전 폴더의 variant.json에 적힌 사례 묶음(core·full)을 읽는다. 적혀 있지 않으면 core(cases.json)."""
    path = out / "variant.json"
    case_set = json.loads(path.read_text()).get("cases", "core") if path.exists() else "core"
    return json.loads(CASE_SETS[case_set].read_text(encoding="utf-8"))


def _check_variant_mode(
    out: Path, rag: bool, few_shot: bool = False, case_set: str = "core", mfds_cache: str | None = None
) -> None:
    """한 버전 폴더에 RAG 켬·끔, few-shot 있음·없음, 사례 묶음이 다른 결과가 섞이지 않게 한다."""
    path = out / "variant.json"
    saved = json.loads(path.read_text()) if path.exists() else None
    if saved is None and (out / "results.jsonl").exists():
        saved = {"rag": True}  # --no-rag 전에 만든 폴더는 모두 RAG 켬
    mode = {"rag": rag, "few_shot": few_shot, "cases": case_set, "mfds_cache": mfds_cache}
    if saved is not None:
        saved = {
            "rag": saved.get("rag", True),
            "few_shot": saved.get("few_shot", False),  # --few-shot 전 폴더는 예시 없음
            "cases": saved.get("cases", "core"),  # --case-set 전 폴더는 27건
            "mfds_cache": saved.get("mfds_cache"),  # --mfds-cache 전 폴더는 식약처 API를 그때그때 부름
        }
        if saved != mode:
            sys.exit(f"{out.name} 폴더는 '{mode_label(saved)}'으로 돌린 결과예요. 다른 버전 이름(v숫자)을 쓰세요.")
    path.write_text(json.dumps(mode, ensure_ascii=False))


def _run_case(
    case: dict[str, Any], rep: int, out: Path, timeout_s: float, rag: bool = True, few_shot: bool = False
) -> str:
    _local.calls, _local.retries, raws = [], 0, []

    def call_llm(system: str, user: str) -> dict[str, Any]:
        system = with_examples(system) if few_shot else system
        _local.system, _local.user = system, user
        raw = llm_client.call_haiku(system, user)
        raws.append(raw)
        return raw

    start = time.perf_counter()
    try:
        guide = generate_guide(
            case["child"], case["prescription"], case["medications"],
            call_llm=call_llm, references=references_for(case, rag),
        )  # fmt: skip
    except Exception as e:  # 평가 틀 오류는 점수가 아니라 errors.jsonl로
        _append(out / "errors.jsonl", {"prompt_id": case["id"], "rep": rep, "class": "harness_error", "error": repr(e),
                                       "retries": _local.retries, "usage": _usage(_local.calls)})  # fmt: skip
        return f"{case['id']} rep{rep}: 오류 {e!r}"
    latency = time.perf_counter() - start
    calls = _local.calls
    if guide.get("status") != "ok" or not raws:
        _append(out / "errors.jsonl", {"prompt_id": case["id"], "rep": rep, "class": "llm_fallback",
                                       "retries": _local.retries, "usage": _usage(calls),
                                       "model": calls[-1].model if calls else None,
                                       "why": [_why_invalid(r) for r in raws]})  # fmt: skip
        return f"{case['id']} rep{rep}: 기본 가이드(fallback)"
    if latency > timeout_s:
        _append(out / "errors.jsonl", {"prompt_id": case["id"], "rep": rep, "class": "timeout", "latency_s": latency})
        return f"{case['id']} rep{rep}: 시간 초과 {latency:.0f}초"
    raw = raws[-1]
    checks = check_guide(case, guide, raw)
    extra = check_extra(case, raw)
    last = calls[-1]
    trace = [
        {"role": "system", "content": getattr(_local, "system", SYSTEM_PROMPT)},
        {"role": "user", "content": getattr(_local, "user", "")},
        {"role": "tool_call", "name": "submit_guide", "content": json.dumps(raw, ensure_ascii=False, indent=1)},
        {"role": "assistant", "content": json.dumps(guide, ensure_ascii=False, indent=1)},
    ]
    (out / "traces").mkdir(exist_ok=True)
    (out / "traces" / f"{case['id']}_rep{rep}.json").write_text(json.dumps(trace, ensure_ascii=False, indent=1))
    _append(out / "results.jsonl", {
        "prompt_id": case["id"], "rep": rep, "prompt": json.dumps(case["prescription"], ensure_ascii=False),
        "tags": case["tags"], "rag": rag, "few_shot": few_shot, "status": "truncated" if last.stop_reason == "max_tokens" else "ok",
        "stop_reason": last.stop_reason, "model": last.model, "usage": _usage(calls), "latency_s": round(latency, 2),
        "llm_calls": len(calls), "retries": _local.retries, "grade": grade(checks),
        "meta": {"violations": [c for c, v in checks.items() if v],
                 "checked": [c for c, v in checks.items() if v is not None],
                 "extra": [c for c, v in extra.items() if v]},
    })  # fmt: skip
    bad = [c for c, v in checks.items() if v]
    return f"{case['id']} rep{rep}: {latency:.1f}초, 위반 {bad or '없음'}"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--variant", default="baseline")
    ap.add_argument("--reps", type=int, default=3)
    ap.add_argument("--cases", default="", help="쉼표로 구분한 사례 id (비우면 전부)")
    ap.add_argument("--concurrency", type=int, default=6)
    ap.add_argument("--timeout-s", type=float, default=90.0)
    ap.add_argument("--approve-harness", action="store_true")
    ap.add_argument("--no-rag", action="store_true", help="검색한 약 정보 없이 생성 (RAG 전후 비교용)")
    ap.add_argument(
        "--case-set",
        choices=sorted(CASE_SETS),
        default="core",
        help="core 27건, full 111건, 6th_train 20건, 6th_safety 10건",
    )
    ap.add_argument("--few-shot", action="store_true", help="시스템 프롬프트 뒤에 좋은 답 예시를 붙여 생성")
    ap.add_argument("--regrade", action="store_true", help="LLM을 부르지 않고 저장된 traces로 다시 채점")
    ap.add_argument("--mfds-cache", default="", help="식약처 API 대신 볼 응답 저장본 이름 (evals/guide/mfds_cache/)")
    args = ap.parse_args()
    if args.variant != "baseline" and not (args.variant[0] == "v" and args.variant[1:].isdigit()):
        sys.exit("--variant는 baseline 또는 v1, v2 … 형식이어야 해요")

    logging.basicConfig(level=logging.WARNING, format="%(message)s")
    if args.regrade:
        _regrade(FLOW / args.variant)
        return
    _check_harness(args.approve_harness)
    _install_recorder()
    cases = json.loads(CASE_SETS[args.case_set].read_text(encoding="utf-8"))
    if args.cases:
        want = set(args.cases.split(","))
        cases = [c for c in cases if c["id"] in want]
    out = FLOW / args.variant
    out.mkdir(parents=True, exist_ok=True)
    rag, few_shot = not args.no_rag, args.few_shot
    mfds = None
    if args.mfds_cache:
        swap, sha = mfds_cache.use_cache(args.mfds_cache)
        swap.__enter__()  # 이 실행 동안 계속 (프로세스가 끝나면 사라진다)
        mfds = f"{args.mfds_cache}@{sha}"
    _check_variant_mode(out, rag, few_shot, args.case_set, mfds)
    done = _done(out)
    jobs = [(c, r) for r in range(args.reps) for c in cases if (c["id"], r) not in done]
    label = mode_label({"rag": rag, "few_shot": few_shot, "cases": args.case_set, "mfds_cache": mfds})
    print(f"{args.variant} ({label}): {len(jobs)}개 실행 ({len(done)}개는 이미 끝남)")
    if jobs:  # 첫 1개를 먼저 돌려 프롬프트 캐시를 만든 뒤 나머지를 동시에 (동시에 시작하면 모두 캐시 쓰기로 비용이 남)
        print(" ", _run_case(*jobs[0], out, args.timeout_s, rag, few_shot))
    with ThreadPoolExecutor(args.concurrency) as ex:
        futs = [ex.submit(_run_case, c, r, out, args.timeout_s, rag, few_shot) for c, r in jobs[1:]]
        for f in as_completed(futs):
            print(" ", f.result())
    _summary(out)
    write_review(out, load_cases(out))


def _regrade(out: Path) -> None:
    """채점 코드를 고친 뒤 같은 가이드를 다시 매긴다. 돈이 들지 않는다 (LLM을 부르지 않음)."""
    cases = {c["id"]: c for c in load_cases(out)}
    path = out / "results.jsonl"
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    for r in rows:
        trace = json.loads((out / "traces" / f"{r['prompt_id']}_rep{r['rep']}.json").read_text())
        case, raw = cases[r["prompt_id"]], json.loads(trace[-2]["content"])
        checks = check_guide(case, json.loads(trace[-1]["content"]), raw)
        extra = check_extra(case, raw)
        r["grade"] = grade(checks)
        r["meta"] = {"violations": [c for c, v in checks.items() if v],
                     "checked": [c for c, v in checks.items() if v is not None],
                     "extra": [c for c, v in extra.items() if v]}  # fmt: skip
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    print(f"{out.name}: {len(rows)}개 다시 채점")
    _summary(out)


def _summary(out: Path) -> None:
    rows = [json.loads(line) for line in (out / "results.jsonl").read_text().splitlines()]
    ok = [r for r in rows if r["status"] == "ok"]
    if not ok:
        print("채점된 결과가 없어요")
        return
    n = len(ok)
    clean = sum(r["grade"]["llm_clean"] for r in ok) / n
    half = 1.96 * (clean * (1 - clean) / n) ** 0.5
    avg = lambda k: sum(r["grade"][k] for r in ok) / n  # noqa: E731
    print(f"\n[{out.name}] 가이드 {n}개 (잘림 {len(rows) - n}개)")
    print(f"  LLM 위반 0개 비율: {clean:.0%} (±{half:.0%})")
    print(f"  가이드당 위반 — LLM {avg('llm_violations'):.2f}, 코드 {avg('code_violations'):.2f}, "
          f"안전 {avg('safety_violations'):.2f}")  # fmt: skip
    counts = {c: sum(c in r["meta"]["violations"] for r in ok) for c in CHECKS}
    checked = {c: sum(c in r["meta"]["checked"] for r in ok) for c in CHECKS}
    print("  검사별 위반 (위반/해당):", ", ".join(f"{c} {counts[c]}/{checked[c]}" for c in CHECKS if checked[c]))
    extra = {c: sum(c in r["meta"].get("extra", []) for r in ok) for c in EXTRA_CHECKS}
    print("  기록용 검사 (해당/가이드):", ", ".join(f"{c} {extra[c]}/{n}" for c in EXTRA_CHECKS))
    lat = sorted(r["latency_s"] for r in ok)
    print(f"  응답 시간: 중앙 {lat[n // 2]:.1f}초, 최대 {lat[-1]:.1f}초")


if __name__ == "__main__":
    main()
