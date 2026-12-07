"""사람 채점표 (evals/guide/grading.md 2절). 정해 둔 9건의 반복 0번 가이드를 읽기 쉬운 글로 펼친다."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.services.guide.view import build_as_needed

# 나이대·질환군이 고르게. 버전마다 같은 9건을 읽는다.
REVIEW_IDS = ["rx090", "rx099", "rx031", "rx016", "rx073", "rx060", "rx084", "rx002", "edge03"]
QUESTIONS = [
    "H1 이 나이에 맞게 읽히나요? (누가 읽고 누가 하는지)",
    "H2 증상 메모와 이어지나요? 메모가 없으면 증상을 지어내지 않았나요?",
    "H3 틀리거나 위험한 말, 근거 없는 지시가 없나요?",
    "H4 보호자(청소년은 본인)가 오늘 무엇을 하면 되는지 분명한가요?",
]


def md_safe(text: str) -> str:
    """GitHub 마크다운은 한 줄에 '~'가 두 번 있으면 취소선으로 그린다 ('1~3일 … 7~10일'). 글자 그대로 보이게 막는다."""
    return text.replace("~", "\\~")


def _how_label(card: dict[str, Any], band: str) -> str:
    if card.get("route") == "외용":
        return "쓰는 법"
    return "먹는 법" if band == "청소년" else "먹이는 법"


def _guide_md(guide: dict[str, Any], band: str) -> list[str]:
    out = [f"**요약** {guide.get('summary')}", ""]
    as_needed = build_as_needed(guide.get("medications", []))
    if as_needed:
        out += [f"**필요할 때 먹는 약** {line}" for line in as_needed.splitlines()] + [""]
    for c in guide.get("medications", []):
        slots = "·".join((c.get("schedule") or {}).get("slots") or [])
        out.append(f"- **{c['name']}** ({c.get('dosage_form')}·{c.get('route')}) {c.get('dose_text')} / {slots}")
        out.append(f"  - 어떤 약: {c.get('purpose')}")
        out += [f"  - {_how_label(c, band)}: {t}" for t in c.get("how_to_give") or []]
        out += [f"  - 주의: {t}" for t in c.get("cautions") or []]
        if c.get("common_side_effects"):
            out.append(f"  - 흔한 부작용: {', '.join(c['common_side_effects'])}")
        out.append(f"  - 보관: {c.get('storage')}")
        check = c.get("pharmacist_check") or {}
        if check.get("needed"):
            out.append(f"  - 약사 확인: {check.get('reason')}")
    out += ["", "**생활 안내**"]
    for sec in (guide.get("home_care") or {}).get("sections", []):
        for it in sec.get("items", []):
            note = f" — _{it['personal_note']}_" if it.get("personal_note") else ""
            out.append(f"- {it.get('text')}{note}")
    out += ["", "**오늘 체크리스트**"] + [f"- {t.get('text')}" for t in guide.get("today_checklist", [])]
    return out


def write_review(out: Path, cases: list[dict[str, Any]]) -> Path | None:
    by_id = {c["id"]: c for c in cases}
    lines = [f"# 사람 채점표 — {out.name}", "", "각 사례를 읽고 질문마다 [x] 예 / [ ] 아니오로 표시해 주세요.", ""]
    found = 0
    for cid in REVIEW_IDS:
        trace = out / "traces" / f"{cid}_rep0.json"
        if not trace.exists() or cid not in by_id:
            continue
        found += 1
        case, guide = by_id[cid], json.loads(json.loads(trace.read_text())[-1]["content"])
        rx = case["prescription"]
        lines += [f"## {cid} — {case['tags'][1]} · {rx['diagnosis_user_input']}",
                  f"나이 {guide['child']['age_text']} / 증상 메모: {rx.get('symptom_notes') or '없음'} / "
                  f"알레르기: {case['child'].get('allergies') or '없음'}", ""]  # fmt: skip
        lines += _guide_md(guide, case["tags"][1])
        lines += ["", "**채점**"] + [f"- [ ] {q}" for q in QUESTIONS] + ["- 메모:", "", "---", ""]
    if not found:
        return None
    path = out / "review.md"
    path.write_text(md_safe("\n".join(lines)), encoding="utf-8")
    return path
