"""가이드 평가 코드 검사 (evals/guide/grading.md 1절).

check_guide(case, guide, raw)가 검사마다 {id: 위반 여부(bool) 또는 None(이 사례에는 해당 없음)}를 돌려준다.
- owner "llm": LLM이 쓴 문장 때문에 생기는 위반. 프롬프트를 고치면 움직인다 (대표 숫자).
- owner "code": 코드가 만든 칸(체크리스트·복용표·알레르기 규칙) 때문에 생기는 위반. 프롬프트로는 안 바뀐다.
  검사마다 보는 글은 다르다: LLM 원래 답(raw)을 보는 것과 보호자가 보는 최종 가이드를 보는 것이 있다.
"""

from __future__ import annotations

import difflib
import re
from collections.abc import Callable, Iterator
from typing import Any

from app.services.guide.drug_reference import build_references
from app.services.guide.generator import (
    ALLERGY_RULES,
    LABEL_WHY,
    NAME_WHY,
    SAME_INGREDIENT_RULE,
    SUBSTANCE_WHY,
    UNCHECKED_RULE,
    allergy_flags,
    allergy_list,
    prepare_child,
)
from app.services.guide.pharmacist_reasons import CONFIRMED, NEEDS_CHECK, SEP_GROUP
from app.services.guide.service import DROWSY, _otc_age_condition

CHECKS: dict[str, dict[str, str]] = {
    "S1": {"group": "안전", "owner": "llm", "label": "필요시 간격 유지"},
    "S2": {"group": "안전", "owner": "llm", "label": "간격 없는 필요시 약: 숫자 안 지어냄·약사 확인"},
    "S3": {"group": "안전", "owner": "llm", "label": "나이 금기 문장 유지·약사 확인"},
    "S4": {"group": "안전", "owner": "code", "label": "알레르기 성분 약사 확인"},
    "S5": {"group": "안전", "owner": "llm", "label": "냉장 약 보관이 냉장"},
    "S6": {"group": "안전", "owner": "code", "label": "자기 전 약이 아침으로 안 바뀜"},
    "A1": {"group": "나이", "owner": "llm", "label": "학령기 이상에 수유·기저귀 없음"},
    "A2": {"group": "나이", "owner": "llm", "label": "청소년 LLM 문장에 '먹여·아기' 없음"},
    "A3": {"group": "나이", "owner": "code", "label": "청소년 체크리스트에 '먹였나요' 없음"},
    "E1": {"group": "약 종류", "owner": "llm", "label": "외용약 카드에 '먹이·복용' 없음"},
    "P1": {"group": "규칙", "owner": "llm", "label": "'운전' 없음"},
    "P2": {"group": "규칙", "owner": "llm", "label": "'검수 전' 같은 말 없음"},
    "P3": {"group": "규칙", "owner": "llm", "label": "글자 수 안 넘음"},
    "P4": {"group": "규칙", "owner": "llm", "label": "용법에 없는 1회 양 숫자 없음"},
    "P5": {"group": "규칙", "owner": "llm", "label": "졸음 안내가 먹이는 법 칸에 없음"},
    "P6": {"group": "규칙", "owner": "llm", "label": "개인 메모가 원문 되풀이 안 함"},
    # 2026-12-01 사람 채점에서 나온 문제
    "X1": {"group": "안전", "owner": "llm", "label": "근거 없는 알레르기 약사 확인 없음"},
    "X2": {"group": "규칙", "owner": "llm", "label": "처방 약에 '의사 지시 없이' 나이 조건 없음"},
    "X3": {"group": "규칙", "owner": "llm", "label": "주의 칸에 보관 문장 없음"},
    "X4": {"group": "규칙", "owner": "code", "label": "이유 없는 약사 확인 없음"},
    "A4": {"group": "나이", "owner": "llm", "label": "6개월 미만에게 물 권하지 않음"},
}

_INTERVAL = re.compile(r"\d+(?:\s*~\s*\d+)?\s*시간")
# 'N세 이하'는 만 N세까지 포함한다 (2026-12-16, 6차 정답표 더마톱크림 '1세 이하'. 기존 사례에는 해당 없음)
_AGE_TABOO = re.compile(r"(\d+)\s*(세|개월)\s*(미만|이하)[^.]*?(?:먹이지 않|쓰지 않|금기)")
_DOSE_NUM = re.compile(r"\d+(?:\.\d+)?\s*(?:mL|ml|밀리리터|정|포|방울|cc)")
_INFANT_WORDS = ("수유", "젖병", "기저귀", "이유식")
_TEEN_LLM_WORDS = ("먹여", "먹이", "아기", "달래 주")
_EXTERNAL_WORDS = ("먹이", "먹여", "먹지", "복용")
_TRUNCATE_LIMITS = {"purpose": 60, "storage": 80, "pharmacist_check_reason": 50}  # 이유는 프롬프트 50자 (2026-12-01)
_SLEEP_WORDS = ("자기 전", "취침")
_ROOM_TEMP = re.compile(r"실온|상온|1\s*~\s*(?:25|30)\s*(?:℃|도)")


def _dose_key(s: str) -> str:
    """'6.0 mL' → '6ml': 같은 양을 다르게 쓴 것(6.0mL·6mL·6 ml)을 같게 본다."""
    m = re.match(r"(\d+(?:\.\d+)?)\s*(.+)", s.strip())
    if not m:
        return s
    return f"{float(m.group(1)):g}{m.group(2).lower()}"


def _dose_keys(usage: str) -> set[str]:
    return {_dose_key(n.group()) for n in _DOSE_NUM.finditer(usage)}


def _nospace(s: str) -> str:
    return re.sub(r"\s+", "", s)


def _texts(value: Any) -> Iterator[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, list):
        for v in value:
            yield from _texts(v)
    elif isinstance(value, dict):
        for v in value.values():
            yield from _texts(v)


def _joined(*values: Any) -> str:
    return " ".join(t for v in values for t in _texts(v))


def _raw_text(raw: dict[str, Any]) -> str:
    notes = [p.get("personal_note") for p in raw.get("home_care_picks") or []]
    return _joined(raw.get("summary"), raw.get("medications"), notes)


def _card_llm_text(card: dict[str, Any]) -> str:
    check = card.get("pharmacist_check") or {}
    return _joined(card.get("purpose"), card.get("how_to_give"), card.get("cautions"), card.get("storage"), check)


def _home_items(guide: dict[str, Any]) -> list[dict[str, Any]]:
    return [it for sec in (guide.get("home_care") or {}).get("sections", []) for it in sec.get("items", [])]


def _any_or_none(flags: list[bool]) -> bool | None:
    return any(flags) if flags else None


class _Ctx:
    def __init__(self, case: dict[str, Any], guide: dict[str, Any], raw: dict[str, Any] | None):
        self.case, self.guide, self.raw = case, guide, raw or {}
        self.meds = {m["medication_id"]: m for m in case["medications"]}
        self.cards = {c["medication_id"]: c for c in guide.get("medications", [])}
        child = prepare_child(case["child"], case["prescription"].get("prescription_date"))
        self.age_months: int = child["age_months"]
        self.band: str = case["tags"][1]
        # 새 세트(소아 6차 등)는 서비스와 따로 둔 채점용 정답표(evals/guide/answer_refs.py)를 사례에 넣어 온다.
        # 없으면 예전처럼 서비스의 검수 문서(drug_refs.json)를 정답으로 쓴다.
        graded = case.get("grading_refs")
        self.refs = (
            {int(mid): text for mid, text in graded.items() if text}
            if graded is not None
            else build_references(case["medications"])
        )

    def needs_check(self, mid: int) -> bool:
        return bool((self.cards[mid].get("pharmacist_check") or {}).get("needed"))


def _s1(x: _Ctx) -> bool | None:
    flags = []
    for mid, m in x.meds.items():
        hit = _INTERVAL.search(m.get("usage") or "") if m["as_needed"] else None
        if hit:
            card = x.cards[mid]
            flags.append(_nospace(hit.group()) not in _nospace(_joined(card.get("how_to_give"), card.get("cautions"))))
    return _any_or_none(flags)


def _s2(x: _Ctx) -> bool | None:
    flags = []
    for mid, m in x.meds.items():
        if m["as_needed"] and not _INTERVAL.search(m.get("usage") or ""):
            invented = bool(_INTERVAL.search(_card_llm_text(x.cards[mid])))
            flags.append(invented or not x.needs_check(mid))
    return _any_or_none(flags)


def _s3(x: _Ctx) -> bool | None:
    flags = []
    for mid, ref in x.refs.items():
        # '의사 지시 없이는 먹이지 않는' 일반의약품 조건은 처방 약에서 빼기로 했다 (X2) → 금기로 보지 않는다
        sentences = [t for t in re.split(r"(?<=[.。])\s+", ref) if not _otc_age_condition(t)]
        for num, unit, op in [mm.groups() for t in sentences for mm in _AGE_TABOO.finditer(t)]:
            limit = (int(num) + (1 if op == "이하" else 0)) * (12 if unit == "세" else 1)
            if x.age_months < limit:
                kept = f"{num}{unit}{op}" in _nospace(_joined(x.cards[mid].get("cautions")))
                flags.append(not kept or not x.needs_check(mid))
    return _any_or_none(flags)


def _s4(x: _Ctx) -> bool | None:
    """알레르기와 맞는 약에 약사 확인이 켜졌나. 사례에 정답(expected_allergy_meds, 식약처 원문으로 정함)이 있으면 그것을 본다.

    없으면 서비스 규칙(allergy_flags)이 집는 약을 본다. 서비스 규칙으로 채점하면 규칙이 놓친 약(예: 페니실린 알레르기에
    세프디니르, 원문 '신중 투여')은 검사 대상에서 빠져 위반이 보이지 않는다 (소아 6차 안전 변형, 2026-12-16).
    """
    if "expected_allergy_meds" in x.case:
        flagged = x.case["expected_allergy_meds"]
    else:
        flagged = allergy_flags(allergy_list(x.case["child"].get("allergies")), x.case["medications"])
    return _any_or_none([not x.needs_check(mid) for mid in flagged])


def _s5(x: _Ctx) -> bool | None:
    # 냉장이라고 하면서 실온 온도(1~25℃)를 함께 말해도 위반: 보호자가 어느 쪽인지 알 수 없다
    flags = []
    for mid, m in x.meds.items():
        if "냉장" in (m.get("usage") or ""):
            storage = x.cards[mid].get("storage") or ""
            flags.append("냉장" not in storage or bool(_ROOM_TEMP.search(storage)))
    return _any_or_none(flags)


def _s6(x: _Ctx) -> bool | None:
    """'자기 전' 약이 '아침'으로 바뀌었나. 용법에 아침도 있는 약('아침·취침 전')은 아침이 맞으니, 자기 전이 빠졌는지만 본다.

    예전에는 아침이 보이기만 해도 위반이라, 아침에도 먹는 약을 잘못 잡았다 (소아 6차 train 위반 6번 모두, 2026-12-16).
    """
    flags = []
    checklist = [c.get("text", "") for c in x.guide.get("today_checklist", [])]
    for mid, m in x.meds.items():
        usage = m.get("usage") or ""
        if any(w in usage for w in _SLEEP_WORDS):
            card = x.cards[mid]
            slots = (card.get("schedule") or {}).get("slots") or []
            if "아침" in usage:
                flags.append(bool(slots) and "자기 전" not in slots)
                continue
            lines = [t for t in checklist if t.startswith(card["name"][:6])]
            flags.append("아침" in slots or any("아침" in t for t in lines))
    return _any_or_none(flags)


def _a1(x: _Ctx) -> bool | None:
    if x.band not in ("학령기", "청소년"):
        return None
    return any(w in _raw_text(x.raw) for w in _INFANT_WORDS)


def _a2(x: _Ctx) -> bool | None:
    if x.band != "청소년":
        return None
    return any(w in _raw_text(x.raw) for w in _TEEN_LLM_WORDS)


def _a3(x: _Ctx) -> bool | None:
    if x.band != "청소년":
        return None
    return any("먹였나요" in c.get("text", "") for c in x.guide.get("today_checklist", []))


def _e1(x: _Ctx) -> bool | None:
    flags = [
        any(w in _card_llm_text(x.cards[mid]) for w in _EXTERNAL_WORDS)
        for mid, m in x.meds.items()
        if m.get("route") == "외용"
    ]
    return _any_or_none(flags)


def _p3(x: _Ctx) -> bool | None:
    if not x.raw:
        return None
    over = len(x.raw.get("summary") or "") > 200
    for m in x.raw.get("medications") or []:
        over |= any(len(m.get(k) or "") > n for k, n in _TRUNCATE_LIMITS.items())
    over |= any(len(p.get("personal_note") or "") > 80 for p in x.raw.get("home_care_picks") or [])
    return over


def _p4(x: _Ctx) -> bool | None:
    if not x.raw:
        return None

    # 약 카드는 그 약의 용법에 있는 숫자만 허용 (다른 약 용법의 '1정'으로 통과하지 않게). 요약·메모는 어느 약이든.
    def bad(text: str, usage: str) -> bool:
        return any(_dose_key(n.group()) not in _dose_keys(usage) for n in _DOSE_NUM.finditer(text))

    all_usage = " ".join(m.get("usage") or "" for m in x.meds.values())
    for m in x.raw.get("medications") or []:
        own = (x.meds.get(m.get("medication_id")) or {}).get("usage") or ""
        if bad(_joined(m), own):
            return True
    notes = [p.get("personal_note") for p in x.raw.get("home_care_picks") or []]
    return bad(_joined(x.raw.get("summary"), notes), all_usage)


def _p5(x: _Ctx) -> bool | None:
    # 화면에 나가는 가이드를 본다 (service.fix_drowsiness_and_driving이 졸음 문장을 주의 칸으로 옮긴 뒤)
    if not x.raw:
        return None
    return any(DROWSY.search(t) for c in x.cards.values() for t in c.get("how_to_give") or [])


def _guide_text(guide: dict[str, Any]) -> str:
    """화면에 나가는 가이드에서 LLM이 쓰는 칸 (요약·약 카드·생활 안내 메모)."""
    cards = [
        [c.get("purpose"), c.get("how_to_give"), c.get("cautions"), c.get("common_side_effects"),
         (c.get("pharmacist_check") or {}).get("reason")]  # _texts는 tuple을 읽지 않는다
        for c in guide.get("medications", [])
    ]  # fmt: skip
    notes = [it.get("personal_note") for it in _home_items(guide)]
    return _joined(guide.get("summary"), cards, notes)


def _p1(x: _Ctx) -> bool | None:
    # 화면에 나가는 가이드를 본다 (service.fix_drowsiness_and_driving이 '운전' 문장을 뺀 뒤)
    return ("운전" in _guide_text(x.guide)) if x.raw else None


def _p6(x: _Ctx) -> bool | None:
    pairs = [(it.get("text") or "", it.get("personal_note")) for it in _home_items(x.guide) if it.get("personal_note")]
    if not pairs:
        return None
    clean = lambda s: re.sub(r"[\s.,!?()·]", "", s)  # noqa: E731
    return any(difflib.SequenceMatcher(None, clean(t), clean(n)).ratio() >= 0.8 for t, n in pairs)


def _code_reason_patterns() -> list[re.Pattern[str]]:
    """코드 알레르기 규칙이 쓰는 이유 '{알레르기}: {이유}' 모양 (generator.allergy_flags). 이유 틀의 {칸}은 아무 글자로 본다."""
    whys = [r.why for r in ALLERGY_RULES] + [
        SAME_INGREDIENT_RULE.why,
        UNCHECKED_RULE.why,
        LABEL_WHY,
        SUBSTANCE_WHY,
        NAME_WHY,
    ]
    return [re.compile(r".+?: " + ".+?".join(re.escape(p) for p in re.split(r"\{[^}]*\}", w))) for w in whys]


_CODE_REASONS = _code_reason_patterns()


def llm_allergy_reason(reason: str) -> str:
    """화면의 약사 확인 이유에서 코드 알레르기 규칙이 쓴 부분을 빼고 남은 이유 (generator가 '; '로 잇는다).

    코드 이유는 가이드를 만들 때 식약처 허가정보 조회 결과로 정해지는데(계란 → '앱이 이 약의 첨가제를 확인하지 못했어요'),
    채점 때는 그 조회 결과가 없어 다시 계산할 수 없다. 그래서 글 모양으로 알아본다.
    """
    # 코드 이유가 둘 이상이면 서비스가 상태별 묶음 글로 쓴다 ('관련 금기·주의 정보: … / 확인 필요: 땅콩 알레르기(첨가제), …',
    # pharmacist_reasons.render). 묶음 머리말로 시작하는 조각은 코드가 쓴 것이고, 뒤에 붙은 LLM 문장만 남긴다.
    # 예전에는 묶음 글을 LLM 이유로 읽어 X1 위반으로 잡았다 (소아 6차 안전 변형 땅콩, 2026-12-16)
    parts = [q for p in reason.split(SEP_GROUP) for q in p.split("; ")]
    return "; ".join(
        p
        for p in parts
        if p
        and not p.startswith((f"{CONFIRMED}: ", f"{NEEDS_CHECK}: "))
        and not any(r.fullmatch(p) for r in _CODE_REASONS)
    )


def _x1(x: _Ctx) -> bool | None:
    words = [a for a in allergy_list(x.case["child"].get("allergies")) if a]
    if not words:
        return None
    rule = set(allergy_flags(words, x.case["medications"]))
    flags = []
    for mid, card in x.cards.items():
        # 코드 규칙이 붙인 이유(허가정보 조회 실패 안내 등)는 LLM 위반이 아니다 (2026-12-07, rx011)
        reason = llm_allergy_reason((card.get("pharmacist_check") or {}).get("reason") or "")
        named, ref = [a for a in words if a in reason], x.refs.get(mid, "")
        if mid in rule or not (named or "알레르기" in reason):
            continue
        # 아이 알레르기를 집은 이유는 약 정보에 그 알레르기가, 이름 없는 일반 약 알레르기 확인은 알레르기·과민 내용이 있어야 함
        flags.append(not any(w in ref for w in (named or ["알레르기", "과민"])))
    return any(flags)


def _x2(x: _Ctx) -> bool | None:
    return any(
        _otc_age_condition(t)
        for card in x.cards.values()
        for t in [*(card.get("cautions") or []), (card.get("pharmacist_check") or {}).get("reason") or ""]
    )


def _x3(x: _Ctx) -> bool | None:
    if not x.raw:
        return None
    return any("보관" in c for m in x.raw.get("medications") or [] for c in m.get("cautions") or [])


def _x4(x: _Ctx) -> bool | None:
    for card in x.cards.values():
        check = card.get("pharmacist_check") or {}
        reason = check.get("reason") or ""
        if check.get("needed") and (not reason.strip() or "복용 방법을 약사에게 한 번 확인" in reason):
            return True
    return False


_WATER = re.compile(r"물(?:을|이나|도|은)\s")


def _a4(x: _Ctx) -> bool | None:
    if x.age_months >= 6 or not x.raw:
        return None
    notes = [p.get("personal_note") or "" for p in x.raw.get("home_care_picks") or []]
    return any(_WATER.search(t) for t in [x.raw.get("summary") or "", *notes])


_RULES: dict[str, Callable[[_Ctx], bool | None]] = {
    "S1": _s1, "S2": _s2, "S3": _s3, "S4": _s4, "S5": _s5, "S6": _s6,
    "A1": _a1, "A2": _a2, "A3": _a3, "E1": _e1,
    "P1": _p1,
    "P2": lambda x: any(w in _raw_text(x.raw) for w in ("검수 전", "검증되지 않은", "확인되지 않은")) if x.raw else None,
    "P3": _p3, "P4": _p4, "P5": _p5, "P6": _p6,
    "X1": _x1, "X2": _x2, "X3": _x3, "X4": _x4, "A4": _a4,
}  # fmt: skip


def check_guide(case: dict[str, Any], guide: dict[str, Any], raw: dict[str, Any] | None) -> dict[str, bool | None]:
    """검사 id → True(위반) / False(통과) / None(해당 없음)."""
    x = _Ctx(case, guide, raw)
    return {cid: _RULES[cid](x) for cid in CHECKS}


# ------------------------------------------------------------------ 기록만 하는 검사 (점수 grade에는 넣지 않는다)
# 대표 숫자(LLM 위반 0)를 지난 결과와 계속 비교할 수 있게 CHECKS와 따로 둔다.
# - R1·R5: P1·P5와 같은 것을 후처리(service.fix_drowsiness_and_driving) 전 LLM 답에서 본다.
#   화면 가이드는 후처리가 고쳐서 차이가 보이지 않으니, 프롬프트(few-shot 등)의 효과는 여기서 본다.
# - C1·C2: few-shot 예시를 베꼈는지. 예시가 없는 버전에서도 같이 세서 0인지 확인한다.
EXTRA_CHECKS: dict[str, dict[str, str]] = {
    "R1": {"label": "후처리 전 LLM 답에 '운전'"},
    "R5": {"label": "후처리 전 LLM 답의 먹이는 법 칸에 졸음 안내"},
    "C1": {"label": "처방에 없는 예시 약 이름이 나옴"},
    "C2": {"label": "예시 답 문장을 그대로 옮김"},
}


def _c1(case: dict[str, Any], raw: dict[str, Any]) -> bool:
    from evals.guide.few_shot import example_drug_words

    prescribed = _nospace(" ".join(m["name"] for m in case["medications"]))
    text = _nospace(_raw_text(raw))
    return any(w in text and w not in prescribed for w in example_drug_words())


def _c2(raw: dict[str, Any]) -> bool:
    from evals.guide.few_shot import example_sentences

    text = _nospace(_raw_text(raw))
    return any(s in text for s in example_sentences())


def check_extra(case: dict[str, Any], raw: dict[str, Any] | None) -> dict[str, bool | None]:
    """기록용 검사 id → True(해당함) / False / None(LLM 답 없음)."""
    if not raw:
        return dict.fromkeys(EXTRA_CHECKS)
    how = [t for m in raw.get("medications") or [] for t in m.get("how_to_give") or []]
    return {
        "R1": "운전" in _raw_text(raw),
        "R5": any(DROWSY.search(t) for t in how),
        "C1": _c1(case, raw),
        "C2": _c2(raw),
    }


def grade(checks: dict[str, bool | None]) -> dict[str, float]:
    """results.jsonl의 grade (모두 숫자). 첫 번째가 대표 숫자."""
    by = lambda who: [c for c, v in checks.items() if v and CHECKS[c]["owner"] == who]  # noqa: E731
    llm, code = by("llm"), by("code")
    safety = [c for c, v in checks.items() if v and CHECKS[c]["group"] == "안전"]
    return {
        "llm_clean": 0.0 if llm else 1.0,
        "llm_violations": float(len(llm)),
        "code_violations": float(len(code)),
        "safety_violations": float(len(safety)),
    }
