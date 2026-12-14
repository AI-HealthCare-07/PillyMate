"""약사 확인 이유를 80자 안에서 이을 때 코드 규칙 이유(알레르기 등)가 통째로 빠지지 않는지 (2026-12-03, PR #88과 합쳐 본 점검).

DUR·공식 정보 없음·나이 금기 처리는 짧은 문구(약 22자)를 앞에 두고 다른 이유를 80자 안에서 잇는다.
PR #88의 첨가제 이유('과당불내성: 식약처 허가정보 첨가제에 D-소르비톨액이 있어요. 먹이기 전에 …', 57자)는
뒤에 들어가지 못해 빠졌다. 이제 머리말이 있는 이유는 머리말 + 첫 문장 → 머리말만으로 줄여서 남긴다.
"""

from __future__ import annotations

from typing import Any

import pytest

from app.services.guide import service
from app.services.guide.service import (
    NO_OFFICIAL_REFERENCE_REASON,
    REASON_MAX,
    DurAgeAlert,
    _join_reasons,
    _shorter_forms,
    apply_dur_age_alerts,
    require_check_without_official_reference,
)

# PR #88의 첨가제 이유와 같은 모양 (generator.allergy_flags: '{머리말}: {이유}')
EXCIPIENT_REASON = "과당불내성: 식약처 허가정보 첨가제에 D-소르비톨액이 있어요. 먹이기 전에 약사에게 꼭 확인해 주세요."
EXCIPIENT_SHORT = "과당불내성: 식약처 허가정보 첨가제에 D-소르비톨액이 있어요."
SAME_INGREDIENT_REASON = "이부프로펜 알레르기: 같은 성분이 들어 있는 약이에요"
DUR_12 = DurAgeAlert("12세", "12세 미만 소아에게 투여하지 않는다.")


def _card(reason: str) -> dict[str, Any]:
    return {
        "medications": [{"medication_id": 1, "cautions": [], "pharmacist_check": {"needed": True, "reason": reason}}]
    }


def _reason(guide: dict[str, Any]) -> str:
    reason = guide["medications"][0]["pharmacist_check"]["reason"]
    assert len(reason) <= REASON_MAX
    return reason


def test_shorter_forms_of_reason_with_head():
    assert _shorter_forms(EXCIPIENT_REASON) == [EXCIPIENT_REASON, EXCIPIENT_SHORT, "과당불내성"]


def test_shorter_forms_of_one_sentence_reason_skips_same_form():
    # 이름만 남기기 전에 뜻이 남는 짧은 모양 ('… 알레르기: 같은 성분')
    assert _shorter_forms(SAME_INGREDIENT_REASON) == [
        SAME_INGREDIENT_REASON,
        "이부프로펜 알레르기: 같은 성분",
        "이부프로펜 알레르기",
    ]


def test_reason_without_head_is_not_shortened():
    """LLM 이유처럼 머리말이 없으면 줄이지 않는다 (들어가지 않으면 전처럼 뺀다)."""
    llm = "이 약은 졸음이 올 수 있어요. 운전이나 위험한 놀이는 피하세요. 다른 감기약과 함께 먹지 마세요."
    assert _shorter_forms(llm) == [llm]
    assert _join_reasons(["가" * 30, llm]) == "가" * 30


def test_dur_keeps_excipient_reason_as_first_sentence():
    # S11 후속 3차: 단계 중간에는 잇기만 하고, 끝(finalize_pharmacist_reasons)에서 상태별로 묶는다
    reason = _reason(service.finalize_pharmacist_reasons(apply_dur_age_alerts(_card(EXCIPIENT_REASON), {1: DUR_12})))
    assert (
        reason == "관련 금기·주의 정보: 12세 미만 연령 금기(DUR), 과당불내성(D-소르비톨액 들어 있음)"
    )  # 전: DUR만 남기도 했다
    assert EXCIPIENT_SHORT


def test_no_official_reference_keeps_excipient_reason():
    guide = require_check_without_official_reference(_card(EXCIPIENT_REASON), {1})
    reason = _reason(service.finalize_pharmacist_reasons(guide))
    assert reason == "관련 금기·주의 정보: 과당불내성(D-소르비톨액 들어 있음) / 확인 필요: 공식 정보 없음"
    assert reason != NO_OFFICIAL_REFERENCE_REASON  # 전: 긴 문구만 남고 과당불내성이 사라졌다


def test_head_only_when_first_sentence_does_not_fit():
    long_first = f"갈락토오스 불내성, 포도당-갈락토오스 흡수장애: {'가' * 40}요. 약사에게 확인해 주세요."
    assert _join_reasons([DUR_12.short_reason, long_first]) == (
        f"{DUR_12.short_reason}; 갈락토오스 불내성, 포도당-갈락토오스 흡수장애"
    )


@pytest.mark.parametrize("reason", [EXCIPIENT_REASON, SAME_INGREDIENT_REASON])
def test_full_reason_is_kept_when_it_fits(reason):
    assert _join_reasons(["짧은 이유", reason]) == f"짧은 이유; {reason}"


def test_llm_reason_after_shortened_rule_reason_still_fits_if_room():
    """줄인 코드 이유 뒤에 자리가 남으면 다음 이유도 넣는다."""
    joined = service._join_reasons(["가" * 30, EXCIPIENT_REASON, "약사 확인"])
    assert joined == f"{'가' * 30}; {EXCIPIENT_SHORT}; 약사 확인"
