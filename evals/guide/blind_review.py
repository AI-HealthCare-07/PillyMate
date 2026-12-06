"""블라인드 사람 채점표: 두 버전(예: v7 few-shot 없음 / v8 few-shot)의 같은 사례 가이드를 이름을 가리고 나란히 놓는다.

실행 (저장소 루트에서):
    uv run python -m evals.guide.blind_review make --a v7 --b v8 --sheet docs/experiments/블라인드_채점표.md
    uv run python -m evals.guide.blind_review score --sheet <채운 채점표.md>

- 사례마다 어느 버전이 '가'·'나'인지 시드로 섞는다. 채점표에는 버전 이름을 쓰지 않는다.
- 정답표(key.json)는 .claude/hillclimb/guide/blind_<a>_<b>/에만 둔다 (.gitignore). 채점이 끝날 때까지 채점자에게 보여 주지 않는다.
- 질문은 review.py의 H1~H4를 가이드마다 묻고, 사례마다 "이 아이에게 더 맞춘 쪽"을 하나 고르게 한다.
  few-shot 뒤 문장이 비슷해졌다는 걱정(아이에게 맞춘 느낌이 줄었나)을 이 비교 질문으로 본다.
- 가이드는 각 버전의 반복 0번(rep0)을 쓴다.
"""

from __future__ import annotations

import argparse
import json
import random
import re
import sys
from pathlib import Path
from typing import Any

from evals.guide.compare import load_guide
from evals.guide.review import QUESTIONS, REVIEW_IDS, _guide_md, md_safe

HILLCLIMB = Path(".claude/hillclimb/guide")
FULL_CASES = Path(__file__).parent / "cases_full.json"
# review.py의 9건 + 직접 만든 영아 3건 (증상 메모가 긴 것, 졸음 약·취침 전, 6개월 미만 필요시 해열제)
BLIND_IDS = [*REVIEW_IDS, "im01", "im05", "im07"]
SIDES = ("가", "나")
PREFER = "이 아이(나이·증상 메모)에게 더 맞춘 쪽:"
SEED = 20261207


def make(a: str, b: str, sheet: Path, seed: int = SEED, root: Path = HILLCLIMB) -> tuple[Path, Path]:
    cases = {c["id"]: c for c in json.loads(FULL_CASES.read_text(encoding="utf-8"))}
    rng = random.Random(seed)
    key: dict[str, dict[str, str]] = {}
    lines = [
        "# 블라인드 채점표 — 가이드 두 개 비교",
        "",
        "사례마다 같은 처방으로 만든 가이드 두 개(가·나)가 있어요. 어느 쪽이 어떤 버전인지는 채점이 끝난 뒤에 열어요.",
        "질문마다 맞으면 `[ ]`를 `[x]`로 바꿔 주세요. 비교 질문은 하나만 `[x]`로 표시해요.",
        "",
    ]
    n = 0
    for cid in BLIND_IDS:
        guides = {v: load_guide(root / v, cid, 0) for v in (a, b)}
        if cid not in cases or not all(g and g.get("status") == "ok" for g in guides.values()):
            continue
        n += 1
        order = [a, b]
        rng.shuffle(order)
        key[cid] = dict(zip(SIDES, order, strict=True))
        case, rx = cases[cid], cases[cid]["prescription"]
        band = case["tags"][1]
        lines += [
            f"## {n}. {cid} — {band} · {rx['diagnosis_user_input']}",
            f"나이 {guides[a]['child']['age_text']} / 증상 메모: {rx.get('symptom_notes') or '없음'} / "
            f"알레르기: {case['child'].get('allergies') or '없음'}",
            "",
        ]
        for side, variant in zip(SIDES, order, strict=True):
            lines += [f"### 가이드 {side}", ""] + _guide_md(guides[variant], band)
            lines += ["", f"**채점 ({side})**"] + [f"- [ ] {q}" for q in QUESTIONS] + [""]
        lines += ["**비교**", f"- {PREFER} [ ] 가 [ ] 나 [ ] 비슷", "- 메모:", "", "---", ""]
    if not n:
        sys.exit(f"{a}·{b} 둘 다 rep0 가이드가 있는 사례가 없어요")
    sheet.parent.mkdir(parents=True, exist_ok=True)
    sheet.write_text(md_safe("\n".join(lines)), encoding="utf-8")
    key_path = root / f"blind_{a}_{b}" / "key.json"
    key_path.parent.mkdir(parents=True, exist_ok=True)
    key_path.write_text(json.dumps({"a": a, "b": b, "seed": seed, "cases": key}, ensure_ascii=False, indent=1))
    return sheet, key_path


_CASE = re.compile(r"^## \d+\. (\S+) ")
_SIDE = re.compile(r"^\*\*채점 \((가|나)\)\*\*")
_BOX = re.compile(r"^- \[([ xX])\] (H\d)")
_PREF = re.compile(r"\[([ xX])\] (가|나|비슷)")


def parse(text: str) -> dict[str, dict[str, Any]]:
    """채운 채점표 → {사례: {"가": {"H1": True, ...}, "나": {...}, "prefer": "가"|"나"|"비슷"|None}}"""
    out: dict[str, dict[str, Any]] = {}
    cid = side = None
    for line in text.splitlines():
        if m := _CASE.match(line):
            cid, side = m.group(1), None
            out[cid] = {"가": {}, "나": {}, "prefer": None}
        elif cid and (m := _SIDE.match(line)):
            side = m.group(1)
        elif cid and side and (m := _BOX.match(line)):
            out[cid][side][m.group(2)] = m.group(1) != " "
        elif cid and line.startswith(f"- {PREFER}"):
            picked = [w for mark, w in _PREF.findall(line) if mark != " "]
            out[cid]["prefer"] = picked[0] if len(picked) == 1 else None
            side = None
    return out


def score(sheet_text: str, key: dict[str, Any]) -> dict[str, Any]:
    """버전별 '예' 비율(문항별·전체)과 '더 맞춘 쪽' 개수. 정답표로 가·나를 버전 이름으로 바꾼다."""
    marks = parse(sheet_text)
    variants = [key["a"], key["b"]]
    yes = {v: {q.split()[0]: [0, 0] for q in QUESTIONS} for v in variants}
    prefer = {**{v: 0 for v in variants}, "비슷": 0, "안 고름": 0}
    for cid, sides in key["cases"].items():
        m = marks.get(cid)
        if not m:
            continue
        for side, variant in sides.items():
            for q in yes[variant]:
                yes[variant][q][0] += bool(m[side].get(q))
                yes[variant][q][1] += 1
        p = m["prefer"]
        prefer[sides[p] if p in SIDES else (p or "안 고름")] += 1
    total = {v: [sum(x[0] for x in yes[v].values()), sum(x[1] for x in yes[v].values())] for v in variants}
    return {"yes": yes, "total": total, "prefer": prefer, "cases": len(key["cases"])}


def _pct(n: int, d: int) -> str:
    return f"{n}/{d} ({n / d:.0%})" if d else "—"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    mk = sub.add_parser("make", help="채점표와 정답표 만들기")
    mk.add_argument("--a", required=True)
    mk.add_argument("--b", required=True)
    mk.add_argument("--sheet", type=Path, required=True)
    mk.add_argument("--seed", type=int, default=SEED)
    sc = sub.add_parser("score", help="채운 채점표 점수 내기")
    sc.add_argument("--sheet", type=Path, required=True)
    sc.add_argument(
        "--key", type=Path, help="정답표 (기본: .claude/hillclimb/guide/blind_<a>_<b>/key.json 하나뿐일 때)"
    )
    args = ap.parse_args()
    if args.cmd == "make":
        sheet, key = make(args.a, args.b, args.sheet, args.seed)
        print(f"채점표: {sheet}\n정답표: {key} (채점이 끝날 때까지 열지 마세요)")
        return
    keys = [args.key] if args.key else sorted(HILLCLIMB.glob("blind_*/key.json"))
    if len(keys) != 1:
        sys.exit(f"정답표를 --key로 골라 주세요: {[str(k) for k in keys]}")
    key = json.loads(keys[0].read_text(encoding="utf-8"))
    r = score(args.sheet.read_text(encoding="utf-8"), key)
    print(f"| 문항 | {key['a']} | {key['b']} |\n|---|---|---|")
    for q in r["yes"][key["a"]]:
        print(f"| {q} | {_pct(*r['yes'][key['a']][q])} | {_pct(*r['yes'][key['b']][q])} |")
    print(f"| 전체 | {_pct(*r['total'][key['a']])} | {_pct(*r['total'][key['b']])} |")
    print(f"\n더 맞춘 쪽 ({r['cases']}건): " + ", ".join(f"{k} {v}" for k, v in r["prefer"].items()))


if __name__ == "__main__":
    main()
