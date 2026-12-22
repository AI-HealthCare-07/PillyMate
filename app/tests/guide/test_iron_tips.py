"""철분제 약 팁 (DATA-REF-007, 12/21 추가).

- 처방 약 이름의 철 성분(황산제일철·수산화제이철·철아세틸트랜스페린 등)을 철분제 계열로 보고 팁 3개를 붙인다.
- 근거: 질병관리청 국가건강정보포털 「빈혈」(대변 색), 의약품안전나라 「빈혈약(철분제)」(차·우유, 어린이 과량 복용).
- 식전·비타민 C, 6개월 복용은 처방 용법·기간과 부딪힐 수 있어 넣지 않았다.
"""

from __future__ import annotations

from typing import Any

import pytest

from app.services import drug_efficacy as de
from app.services.guide import merge, service

IRON_TIPS = {"iron.stool", "iron.milk_tea", "iron.reach"}


def _fail(_s: str, _u: str) -> str:
    raise ValueError("LLM 없이 기본 가이드")


def _tip_ids(name: str) -> set[str]:
    med = {"medication_id": 1, "name": name, "dose_per_time": 2, "unit": "mL", "daily_count": 1,
           "total_days": 30, "route": "ORAL", "dosage_form": "시럽", "usage": "식후 30분"}  # fmt: skip
    rx = {"prescription_id": 1, "prescription_date": "2026-12-21", "diagnosis_user_input": "철결핍빈혈"}
    guide: dict[str, Any] = service.generate_guide(
        {"birth_date": "2022-06-01"}, rx, [med], references={}, call_llm=_fail
    )
    return {t["template_item_id"] for t in guide["with_this_medicine"]}


@pytest.mark.parametrize(
    "name",
    [
        "볼그레액(철아세틸트랜스페린)",
        "철분시럽(수산화제이철폴리말토오스복합체)",
        "황산제일철서방정",
        "페라틴과립(황산콘드로이틴철)",
        "헤모니아에프시럽(폴리사카리드철착염)",
        "헤모니아에프시럽",
        "아크루퍼캡슐30밀리그램(제이철말톨)",
    ],
)
def test_iron_names_get_iron_tips(name: str) -> None:
    assert merge.ingredient_of(name) == "iron"
    assert IRON_TIPS <= _tip_ids(name)


@pytest.mark.parametrize(
    "name",
    # 투석 환자의 인 결합제(ATC V03AE). 이름에 '제이철'이 있지만 철분제가 아니다 (식약처 허가정보)
    ["벨포로츄어블정(수크로제이철옥시수산화물)", "네폭실캡슐500mg(구연산제이철수화물)"],
)
def test_phosphate_binders_are_not_iron(name: str) -> None:
    assert merge.ingredient_of(name) is None
    assert not IRON_TIPS & _tip_ids(name)


def test_other_medicine_does_not_get_iron_tips() -> None:
    assert not IRON_TIPS & _tip_ids("세토펜현탁액")


def test_iron_badge_word_is_the_same_by_atc_and_by_ingredient() -> None:
    by_atc = de.efficacy_of_item({"ATC_CODE": "B03AB05", "MAIN_INGR_ENG": ""})
    assert by_atc is not None and by_atc.label == "철분제"
    assert de.INGREDIENT_LABELS["iron"] == "철분제"
