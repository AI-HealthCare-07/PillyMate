"""정제에만 해당하는 DUR 연령 금기가 같은 성분 액제에 붙지 않는지 (씨잘액, 2026-12-22).

'(정제) 6세 미만의 유아에게는 정제가 아닌 액제를 투여할 것'은 액제를 먹이라는 뜻이라 액제인 약의 금기가 아니다.
"""

import pytest

from app.services.guide import service
from app.services.guide.drug_reference import dur_age_taboo_for
from app.services.guide.llm_client import LLMCallError

TABLET_ONLY = "(정제) 6세 미만의 유아에게는 정제가 아닌 액제를 투여할 것"
AGE_MONTHS = 40


def _alerts(name: str, dosage_form: str, age_months: int = AGE_MONTHS):
    med = service.normalize_medication({"medication_id": 1, "name": name, "dosage_form": dosage_form, "route": "ORAL"})
    refs = service.references_for([med])
    assert refs, "참고자료를 찾아야 하는 약이에요"
    return refs, service.dur_age_alerts(refs, age_months)


def test_liquid_does_not_get_tablet_only_taboo():
    refs, alerts = _alerts("씨잘액(레보세티리진염산염)", "SYRUP")
    assert "연령 금기(DUR)" not in refs[1]
    assert alerts == {}


def test_tablet_keeps_taboo():
    refs, alerts = _alerts("휴니즈레보세티리진염산염정", "TABLET")
    assert "연령 금기(DUR)" in refs[1]
    assert set(alerts) == {1}


def test_liquid_keeps_real_age_taboo():
    """액제라도 제형과 상관없는 연령 금기(코푸시럽 12세 미만)는 그대로 알린다."""
    _, alerts = _alerts("코푸시럽", "SYRUP")
    assert set(alerts) == {1} and alerts[1].limit == "12세"


@pytest.mark.parametrize(
    ("text", "form", "expected"),
    [
        (TABLET_ONLY, "시럽", ""),
        (TABLET_ONLY, "정제", TABLET_ONLY),
        (TABLET_ONLY, None, TABLET_ONLY),  # 제형을 모르면 그대로 둔다
        (f"{TABLET_ONLY}. 1세 미만 금기", "시럽", f"{TABLET_ONLY}. 1세 미만 금기"),  # 다른 금기가 함께 있으면 둔다
    ],
)
def test_dur_age_taboo_for(text, form, expected):
    assert dur_age_taboo_for({"dur_age_taboo": text}, form) == expected


def _guide_text(med_name: str, form: str) -> str:
    def failing(system, user):
        raise LLMCallError("LLM 없음")

    guide = service.generate_guide(
        {"birth_date": "2023-08-01", "weight_kg": 14, "allergies": None},
        {"prescription_id": 1, "prescription_date": "2026-12-20", "diagnosis_user_input": "감기"},
        [{"medication_id": 1, "name": med_name, "dosage_form": form, "route": "ORAL", "dose_per_time": 2.5,
          "unit": "mL", "daily_count": 2, "total_days": 5}],
        call_llm=failing,
    )  # fmt: skip
    return str(guide["medications"])


def test_guide_card_of_liquid_has_no_false_taboo():
    text = _guide_text("씨잘액(레보세티리진염산염)", "SYRUP")
    assert "연령 금기" not in text
    assert "연령 금기" in _guide_text("휴니즈레보세티리진염산염정", "TABLET")
