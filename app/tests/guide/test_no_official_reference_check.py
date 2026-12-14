"""공식 정보(검수 문서·검수 전 요약)가 없는 약은 코드가 약사 확인을 켠다 (M3 2절 2번).

약봉투에 일반명만 인쇄된 '휴니즈레보세티리진정'은 검수 문서를 못 찾아 참고자료가 약국 안내뿐이었다.
DUR 칸이 없어 연령 금기 약사 확인이 안 켜지고, LLM도 켜지 않았다. 같은 약을 처방전으로 올리면 DUR 약사 확인이 켜진다.
"""

from __future__ import annotations

from typing import Any
from unittest.mock import patch

import pytest

from app.services.guide import service
from app.services.guide.pharmacy_bag import PHARMACY_PREFIX, SEPARATOR, pharmacy_fields
from app.services.guide.service import (
    NO_OFFICIAL_REFERENCE_REASON,
    NO_OFFICIAL_REFERENCE_REASON_SHORT,
    REASON_MAX,
    has_official_reference,
    require_check_without_official_reference,
)
from app.services.guide.unreviewed_drug_reference import UNREVIEWED_HEADER

BAG_ONLY = (
    f"{PHARMACY_PREFIX}[항히스타민제] 콧물·재채기·가려움을 줄여 주는 약입니다. / 주의: 졸음 주의 / 보관: 실온보관"
)
DOC = "[출처: 식약처 허가 사용상의 주의사항, 품목기준코드 201502926] 효능: 알레르기 비염"


@pytest.mark.parametrize(
    ("reference", "official"),
    [
        (None, False),  # 참고자료 없음 → 가이드에 '참조 정보 없음'
        ("", False),
        ("  ", False),
        (BAG_ONLY, False),  # 약국 안내뿐
        (f"{BAG_ONLY}{SEPARATOR}{DOC}", True),  # 약국 안내 + 검수 문서
        (f"{BAG_ONLY}{SEPARATOR}{UNREVIEWED_HEADER} — 시험]", True),  # 약국 안내 + 검수 전 요약
        (DOC, True),
        (f"{UNREVIEWED_HEADER} — 시험] 효능: 기침", True),
    ],
    ids=["none", "empty", "blank", "bag_only", "bag_and_doc", "bag_and_unreviewed", "doc", "unreviewed"],
)
def test_has_official_reference(reference: str | None, official: bool) -> None:
    assert has_official_reference(reference) is official


def test_reason_fits_schema_length() -> None:
    assert len(NO_OFFICIAL_REFERENCE_REASON) <= REASON_MAX


def _guide(*checks: dict[str, Any]) -> dict[str, Any]:
    return {"medications": [{"medication_id": i, "pharmacist_check": c} for i, c in enumerate(checks, start=1)]}


def test_require_check_turns_on_and_joins_other_reasons() -> None:
    guide = _guide(
        {"needed": False, "reason": None},
        {"needed": True, "reason": "알레르기 확인"},
        {"needed": True, "reason": None},
        {"needed": False, "reason": None},  # 공식 정보가 있는 약
        {"needed": True, "reason": NO_OFFICIAL_REFERENCE_REASON},  # 이미 같은 이유 → 한 번만
    )
    out = require_check_without_official_reference(guide, {1, 2, 3, 5})
    checks = {c["medication_id"]: c["pharmacist_check"] for c in out["medications"]}
    assert checks[1] == {"needed": True, "reason": NO_OFFICIAL_REFERENCE_REASON}  # 다른 이유가 없으면 긴 문구
    assert checks[2] == {"needed": True, "reason": f"{NO_OFFICIAL_REFERENCE_REASON_SHORT}; 알레르기 확인"}
    assert checks[3] == {"needed": True, "reason": NO_OFFICIAL_REFERENCE_REASON}
    assert checks[4] == {"needed": False, "reason": None}
    assert checks[5] == {"needed": True, "reason": NO_OFFICIAL_REFERENCE_REASON}  # 같은 이유는 다른 이유로 치지 않는다


def test_short_reason_fits_schema_length() -> None:
    assert len(NO_OFFICIAL_REFERENCE_REASON_SHORT) <= 25
    assert len(NO_OFFICIAL_REFERENCE_REASON_SHORT) < len(NO_OFFICIAL_REFERENCE_REASON)


def test_other_reason_longer_than_25_chars_is_kept_with_short_reason() -> None:
    """긴 문구(53자) 뒤에는 25자까지만 들어가 알레르기 이유(약 37자)가 빠지던 문제."""
    other = "가" * 40
    out = require_check_without_official_reference(_guide({"needed": True, "reason": other}), {1})
    reason = out["medications"][0]["pharmacist_check"]["reason"]
    assert reason == f"{NO_OFFICIAL_REFERENCE_REASON_SHORT}; {other}"
    assert len(reason) <= REASON_MAX


def test_other_reason_that_never_fits_falls_back_to_long_reason() -> None:
    """짧은 문구 뒤에도 못 들어가는 이유만 있으면 짧은 문구 혼자 남기지 않고 긴 문구로 둔다."""
    from app.services.guide.service import finalize_pharmacist_reasons

    out = require_check_without_official_reference(_guide({"needed": True, "reason": "가" * 70}), {1})
    out = finalize_pharmacist_reasons(out)  # S11 후속 3차: 80자는 generate_guide 끝에서 맞춘다
    assert out["medications"][0]["pharmacist_check"]["reason"] == NO_OFFICIAL_REFERENCE_REASON


# ------------------------------------------------------------------ generate_guide (M3 쌍 10·17·24)

CHILD = {"birth_date": "2023-06-01", "weight_kg": 15.0, "allergies": []}  # M3 가상 입력 (처방일 기준 3세 5~6개월)
RX = {"prescription_id": 1, "prescription_date": "2026-11-23", "diagnosis_user_input": "소아과 진료"}
LEVO_BASE = {
    "medication_id": 1,
    "route": "ORAL",
    "dosage_form": "TABLET",
    "dose_per_time": 0.5,
    "unit": "정",
    "daily_count": 1,
    "total_days": 5,
    "as_needed": False,
    "max_daily_count": None,
    "usage": None,
}
BAG_LEVO = {
    **LEVO_BASE,
    "name": "휴니즈알레르기정",  # 약봉투 이름만 있고 공식 문서를 찾을 수 없는 약 (염 낱말만 빠진 이름은 salt_name으로 찾으므로 다른 이름)
    **pharmacy_fields({"category": "항히스타민제", "caution": "졸음 주의", "storage": "실온보관"}),
}
RX_LEVO = {**LEVO_BASE, "name": "휴니즈레보세티리진염산염정", "insurance_code": "670400880", "usage": "취침 전"}


def _llm_leaves_check_off(system: str, user: str) -> dict[str, Any]:
    return {
        "summary": "오늘 처방은 약 1가지예요.",
        "medications": [
            {"medication_id": 1, "purpose": "알레르기 약이에요.", "how_to_give": ["정해진 양을 먹여요."],
             "cautions": [], "common_side_effects": [], "storage": None, "pharmacist_check_needed": False,
             "pharmacist_check_reason": None}
        ],
        "home_care_picks": [],
    }  # fmt: skip


def _card(med: dict[str, Any]) -> dict[str, Any]:
    with patch.object(service, "unreviewed_references", lambda meds, **_: {}):  # 식약처 API를 부르지 않는다
        guide = service.generate_guide(CHILD, RX, [med], call_llm=_llm_leaves_check_off)
    return guide["medications"][0]


def test_bag_name_without_salt_word_finds_official_reference() -> None:
    """'휴니즈레보세티리진정'(염산염이 빠진 약봉투 이름) → salt_name으로 허가 문서를 찾아 공식 근거(DUR 연령 금기)로 확인을 켠다."""
    card = _card({**BAG_LEVO, "name": "휴니즈레보세티리진정"})
    assert card["pharmacist_check"]["needed"] is True
    assert card["pharmacist_check"]["reason"] != NO_OFFICIAL_REFERENCE_REASON


def test_bag_medication_with_only_pharmacy_info_turns_on_check() -> None:
    card = _card(BAG_LEVO)
    assert card["pharmacist_check"] == {"needed": True, "reason": NO_OFFICIAL_REFERENCE_REASON}


def test_prescription_side_keeps_dur_alert() -> None:
    """처방전 쪽은 보험코드로 검수 문서를 찾아 DUR 약사 확인·주의 맨 앞 문장이 그대로 나온다."""
    card = _card(RX_LEVO)
    assert card["pharmacist_check"]["needed"] is True
    assert card["pharmacist_check"]["reason"].startswith("식약처 DUR에 6세 미만 연령 금기가 있어요.")
    assert NO_OFFICIAL_REFERENCE_REASON not in card["pharmacist_check"]["reason"]
    assert card["cautions"][0].startswith("식약처 연령 금기(DUR):")


def test_medication_without_any_reference_turns_on_check() -> None:
    card = _card({**LEVO_BASE, "name": "어디에도없는약정"})
    assert card["pharmacist_check"] == {"needed": True, "reason": NO_OFFICIAL_REFERENCE_REASON}


def test_external_medication_reason_says_use() -> None:
    med = {**BAG_LEVO, "name": "어디에도없는크림", "route": "EXTERNAL", "dosage_form": "CREAM"}
    reason = _card(med)["pharmacist_check"]["reason"]
    assert "사용하기 전에" in reason and "복용" not in reason


# 검수한 알레르기 규칙(generator.ALLERGY_RULES): 계란 알레르기 ↔ 리소짐. 검수 문서·검수 전 요약에 없는 약 이름
ALLERGY_MED = {**LEVO_BASE, "name": "리소짐시럽", "dosage_form": "SYRUP", "unit": "mL", "dose_per_time": 3}


@pytest.mark.parametrize("references", [{}, {1: BAG_ONLY}], ids=["no_reference", "bag_only"])
def test_allergy_reason_survives_short_reason(references: dict[int, str]) -> None:
    child = {**CHILD, "allergies": ["계란"]}
    with patch.object(service, "unreviewed_references", lambda meds, **_: {}):
        guide = service.generate_guide(child, RX, [ALLERGY_MED], references=references, call_llm=_llm_leaves_check_off)
    check = guide["medications"][0]["pharmacist_check"]
    assert check["needed"] is True
    assert (
        NO_OFFICIAL_REFERENCE_REASON_SHORT
    )  # S11 후속 3차: 이유가 둘 이상이면 상태별 묶음('관련 금기·주의 정보: … / 확인 필요: …')
    assert "공식 정보 없음" in check["reason"].split("확인 필요: ")[1]
    assert "계란" in check["reason"]
    assert len(check["reason"]) <= REASON_MAX
