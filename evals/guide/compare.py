"""가이드 평가 두 버전 비교 — 정확도와 일관성 (RAG 전후 비교 등). LLM을 부르지 않는다 (저장된 결과만 읽음).

실행 (저장소 루트에서):
    uv run python -m evals.guide.compare v3 v4          # v3 = 기준(예: RAG 끔), v4 = 비교 대상(예: RAG 켬)
    uv run python -m evals.guide.compare v3 v4 --md out.md   # 표를 마크다운 파일로도 저장

정확도 (results.jsonl의 채점 결과)
- LLM 위반 0개 비율 (±95% 범위), 가이드당 위반 수(LLM·코드·안전), 검사별 위반 비율
- 같은 사례끼리 짝지어: 좋아진 사례 / 나빠진 사례 수와 부호 검정 p값 (사례마다 'LLM 위반 0' 비율로 비교)

일관성 (traces의 최종 가이드, 같은 사례를 여러 번 돌린 결과끼리)
- 위반 결과가 같은 사례 비율: 반복마다 위반한 검사 목록이 모두 같은 사례
- 약사 확인이 같은 약 비율: 약 카드마다 '약사 확인 켜짐'이 반복끼리 모두 같은가
- 주의 문장 겹침: 같은 약 카드의 주의 칸 문장 집합이 반복끼리 얼마나 같은가 (두 개씩 짝지은 Jaccard 평균)
반복이 2번 이상인 사례만 센다.

기록용 검사(checks.EXTRA_CHECKS: 후처리 전 졸음·운전, few-shot 예시 베낌)와 응답 시간·토큰도 함께 보여 준다 (점수에는 넣지 않음).
"""

from __future__ import annotations

import argparse
import json
import math
from collections import defaultdict
from itertools import combinations
from pathlib import Path
from typing import Any

from evals.guide.checks import CHECKS, EXTRA_CHECKS

FLOW = Path(".claude/hillclimb/guide")


def load_rows(out: Path) -> list[dict[str, Any]]:
    """채점된 결과 (잘린 답 제외)."""
    rows = [json.loads(line) for line in (out / "results.jsonl").read_text(encoding="utf-8").splitlines() if line]
    return [r for r in rows if r.get("status") == "ok"]


def load_guide(out: Path, case_id: str, rep: int) -> dict[str, Any] | None:
    path = out / "traces" / f"{case_id}_rep{rep}.json"
    if not path.exists():
        return None
    return json.loads(json.loads(path.read_text(encoding="utf-8"))[-1]["content"])


def mode_label(mode: dict[str, Any]) -> str:
    """variant.json 내용 → 'RAG 켬', 'RAG 켬 · few-shot' 같은 이름."""
    label = ("RAG 켬" if mode.get("rag", True) else "RAG 끔") + (" · few-shot" if mode.get("few_shot") else "")
    cases = {"full": " · 넓은 사례", "6th_train": " · 6차 train", "6th_safety": " · 6차 안전 변형"}.get(
        mode.get("cases") or "core", ""
    )
    return label + cases + (" · 식약처 저장본" if mode.get("mfds_cache") else "")


def rag_label(out: Path) -> str:
    path = out / "variant.json"
    return mode_label(json.loads(path.read_text()) if path.exists() else {})


# ------------------------------------------------------------------ 정확도


def accuracy(rows: list[dict[str, Any]]) -> dict[str, Any]:
    n = len(rows)
    clean = sum(r["grade"]["llm_clean"] for r in rows) / n
    per_check = {}
    for c in CHECKS:
        checked = sum(c in r["meta"]["checked"] for r in rows)
        if checked:
            per_check[c] = (sum(c in r["meta"]["violations"] for r in rows), checked)
    return {
        "n": n,
        "clean": clean,
        "clean_half": 1.96 * math.sqrt(clean * (1 - clean) / n),
        "llm": sum(r["grade"]["llm_violations"] for r in rows) / n,
        "code": sum(r["grade"]["code_violations"] for r in rows) / n,
        "safety": sum(r["grade"]["safety_violations"] for r in rows) / n,
        "per_check": per_check,
        "extra": {c: sum(c in r["meta"].get("extra", []) for r in rows) for c in EXTRA_CHECKS},
        **_perf(rows),
    }


def _perf(rows: list[dict[str, Any]]) -> dict[str, float | None]:
    """응답 시간 중앙값, 가이드당 입력(캐시 포함)·출력 토큰 평균. 기록이 없으면 None."""
    lat = sorted(r["latency_s"] for r in rows if r.get("latency_s") is not None)
    used = [r["usage"] for r in rows if r.get("usage")]
    keys = ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")
    return {
        "latency_median": lat[len(lat) // 2] if lat else None,
        "input_tokens": sum(sum(u.get(k, 0) for k in keys) for u in used) / len(used) if used else None,
        "output_tokens": sum(u.get("output_tokens", 0) for u in used) / len(used) if used else None,
    }


def sign_test_p(better: int, worse: int) -> float:
    """양쪽 부호 검정 p값 (같은 사례는 뺀다). 좋아진 쪽·나빠진 쪽이 반반이라는 가정에서 이만큼 치우칠 확률."""
    n = better + worse
    if n == 0:
        return 1.0
    k = min(better, worse)
    return min(1.0, 2 * sum(math.comb(n, i) for i in range(k + 1)) / 2**n)


def paired(base: list[dict[str, Any]], new: list[dict[str, Any]]) -> dict[str, Any]:
    """사례마다 'LLM 위반 0' 비율을 짝지어 비교한다. 두 버전에 모두 있는 사례만."""

    def by_case(rows: list[dict[str, Any]]) -> dict[str, float]:
        acc: dict[str, list[int]] = defaultdict(list)
        for r in rows:
            acc[r["prompt_id"]].append(r["grade"]["llm_clean"])
        return {k: sum(v) / len(v) for k, v in acc.items()}

    a, b = by_case(base), by_case(new)
    common = sorted(a.keys() & b.keys())
    better = [c for c in common if b[c] > a[c]]
    worse = [c for c in common if b[c] < a[c]]
    return {
        "cases": len(common),
        "better": better,
        "worse": worse,
        "same": len(common) - len(better) - len(worse),
        "p": sign_test_p(len(better), len(worse)),
    }


# ------------------------------------------------------------------ 일관성


def _jaccard(x: set[str], y: set[str]) -> float:
    return 1.0 if not x and not y else len(x & y) / len(x | y)


def consistency(out: Path, rows: list[dict[str, Any]]) -> dict[str, Any]:
    reps: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in rows:
        reps[r["prompt_id"]].append(r)
    multi = {k: v for k, v in reps.items() if len(v) >= 2}

    same_violations = sum(len({tuple(sorted(r["meta"]["violations"])) for r in v}) == 1 for v in multi.values())

    check_same = check_total = 0
    jaccards: list[float] = []
    for case_id, v in multi.items():
        cards: dict[Any, list[dict[str, Any]]] = defaultdict(list)
        for r in v:
            guide = load_guide(out, case_id, r["rep"])
            for card in (guide or {}).get("medications", []):
                cards[card.get("medication_id")].append(card)
        for same_med in cards.values():
            if len(same_med) < 2:
                continue
            check_total += 1
            check_same += len({bool((c.get("pharmacist_check") or {}).get("needed")) for c in same_med}) == 1
            sets = [set(c.get("cautions") or []) for c in same_med]
            jaccards.extend(_jaccard(x, y) for x, y in combinations(sets, 2))

    return {
        "cases": len(multi),
        "same_violations": same_violations / len(multi) if multi else None,
        "cards": check_total,
        "same_check": check_same / check_total if check_total else None,
        "caution_overlap": sum(jaccards) / len(jaccards) if jaccards else None,
    }


# ------------------------------------------------------------------ 표


def _pct(x: float | None) -> str:
    return "—" if x is None else f"{x:.0%}"


def _num(x: float | None, fmt: str) -> str:
    return "—" if x is None else format(x, fmt)


def _arrow(a: float | None, b: float | None, lower_is_better: bool = False) -> str:
    if a is None or b is None or abs(b - a) < 1e-9:
        return ""
    good = (b < a) if lower_is_better else (b > a)
    return " ▲" if good else " ▼"


def report(base_name: str, new_name: str, flow: Path = FLOW) -> str:
    base_out, new_out = flow / base_name, flow / new_name
    base_rows, new_rows = load_rows(base_out), load_rows(new_out)
    if not base_rows or not new_rows:
        raise SystemExit("채점된 결과가 없는 버전이 있어요")
    a, b = accuracy(base_rows), accuracy(new_rows)
    ca, cb = consistency(base_out, base_rows), consistency(new_out, new_rows)
    pr = paired(base_rows, new_rows)
    ha = f"{base_name} ({rag_label(base_out)})"
    hb = f"{new_name} ({rag_label(new_out)})"

    lines = [
        f"# 가이드 평가 비교: {ha} → {hb}",
        "",
        "▲ 좋아짐, ▼ 나빠짐 (오른쪽 버전 기준)",
        "",
        "## 정확도",
        "",
        f"| 숫자 | {ha} | {hb} |",
        "|---|---|---|",
        f"| 가이드 수 | {a['n']} | {b['n']} |",
        f"| LLM 위반 0개 비율 | {_pct(a['clean'])} (±{_pct(a['clean_half'])}) "
        f"| {_pct(b['clean'])} (±{_pct(b['clean_half'])}){_arrow(a['clean'], b['clean'])} |",
        f"| 가이드당 LLM 위반 | {a['llm']:.2f} | {b['llm']:.2f}{_arrow(a['llm'], b['llm'], True)} |",
        f"| 가이드당 코드 위반 | {a['code']:.2f} | {b['code']:.2f}{_arrow(a['code'], b['code'], True)} |",
        f"| 가이드당 안전 위반 | {a['safety']:.2f} | {b['safety']:.2f}{_arrow(a['safety'], b['safety'], True)} |",
        "",
        "### 검사별 위반 (위반/해당)",
        "",
        f"| 검사 | {ha} | {hb} |",
        "|---|---|---|",
    ]
    for c in CHECKS:
        x, y = a["per_check"].get(c), b["per_check"].get(c)
        if not x and not y:
            continue
        rx = x[0] / x[1] if x else None
        ry = y[0] / y[1] if y else None
        sx = f"{x[0]}/{x[1]}" if x else "—"
        sy = f"{y[0]}/{y[1]}" if y else "—"
        lines.append(f"| {c} | {sx} | {sy}{_arrow(rx, ry, True)} |")
    lines += [
        "",
        "### 기록용 검사 (점수에 넣지 않음, 해당 가이드 수)",
        "",
        f"| 검사 | {ha} | {hb} |",
        "|---|---|---|",
    ]
    for c, meta in EXTRA_CHECKS.items():
        x, y = a["extra"][c], b["extra"][c]
        lines.append(f"| {c} {meta['label']} | {x}/{a['n']} | {y}/{b['n']}{_arrow(x / a['n'], y / b['n'], True)} |")
    lines += [
        "",
        "### 같은 사례끼리 비교 (사례마다 'LLM 위반 0' 비율)",
        "",
        f"- 사례 {pr['cases']}개: 좋아짐 {len(pr['better'])}, 나빠짐 {len(pr['worse'])}, 같음 {pr['same']}",
        f"- 부호 검정 p = {pr['p']:.3f} (0.05보다 작으면 우연으로 보기 어려운 차이)",
        f"- 좋아진 사례: {', '.join(pr['better']) or '없음'}",
        f"- 나빠진 사례: {', '.join(pr['worse']) or '없음'}",
        "",
        "## 일관성 (같은 사례를 여러 번 돌린 결과끼리)",
        "",
        f"| 숫자 | {ha} | {hb} |",
        "|---|---|---|",
        f"| 반복 2번 이상인 사례 | {ca['cases']} | {cb['cases']} |",
        f"| 위반 결과가 같은 사례 | {_pct(ca['same_violations'])} "
        f"| {_pct(cb['same_violations'])}{_arrow(ca['same_violations'], cb['same_violations'])} |",
        f"| 약사 확인이 같은 약 카드 | {_pct(ca['same_check'])} ({ca['cards']}장) "
        f"| {_pct(cb['same_check'])} ({cb['cards']}장){_arrow(ca['same_check'], cb['same_check'])} |",
        f"| 주의 문장 겹침 (Jaccard) | {_pct(ca['caution_overlap'])} "
        f"| {_pct(cb['caution_overlap'])}{_arrow(ca['caution_overlap'], cb['caution_overlap'])} |",
        "",
        "## 속도·토큰 (가이드 1개 기준)",
        "",
        f"| 숫자 | {ha} | {hb} |",
        "|---|---|---|",
        f"| 응답 시간 중앙값(초) | {_num(a['latency_median'], '.1f')} "
        f"| {_num(b['latency_median'], '.1f')}{_arrow(a['latency_median'], b['latency_median'], True)} |",
        f"| 입력 토큰 평균(캐시 포함) | {_num(a['input_tokens'], ',.0f')} | {_num(b['input_tokens'], ',.0f')} |",
        f"| 출력 토큰 평균 | {_num(a['output_tokens'], ',.0f')} | {_num(b['output_tokens'], ',.0f')} |",
        "",
    ]
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("base", help="기준 버전 (예: RAG 끔 v3)")
    ap.add_argument("new", help="비교할 버전 (예: RAG 켬 v4)")
    ap.add_argument("--md", help="표를 저장할 마크다운 파일 경로")
    args = ap.parse_args()
    text = report(args.base, args.new)
    print(text)
    if args.md:
        Path(args.md).write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()
