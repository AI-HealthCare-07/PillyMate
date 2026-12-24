"""주사약 카드에는 '먹여요'가 나가지 않고, 먹는 약·바르는 약 카드는 그대로다 (5차 멘토링 AI 02 교차 판정 13·26번)."""

import copy
import json

import pytest

from app.models.medications import DosageForm, Medication, Route
from app.services.guide.injection_card import INJECTION_HOW, INJECTION_REASON, fix_injection_cards, is_injection
from app.services.guide.pregnancy_program_notice import is_program_drug
from app.services.guide.service import generate_guide
from app.services.medication_request import method_text
from app.services.push_scheduler import care_verb

CHILD = {"birth_date": "2020-12-15", "weight_kg": 20, "allergies": None}
RX = {
    "prescription_id": 1,
    "prescription_date": "2026-12-15",
    "hospital_name": "가상의원",
    "diagnosis_user_input": "저신장",
    "source_type": "PRESCRIPTION",
}


def _med(mid: int, name: str, **kw) -> dict:
    # 확인 화면(inferForm)이 모르는 약을 보내는 값: 경로 ORAL, 제형 ETC
    base = {"medication_id": mid, "name": name, "dose_per_time": 1, "unit": "개", "daily_count": 1, "total_days": 5}
    return {**base, "as_needed": False, "usage": "취침 전", "route": "ORAL", "dosage_form": "ETC", **kw}


def _answer(meds: list[dict]) -> dict:
    card = {
        "purpose": "성장을 돕는 약이에요.",
        "how_to_give": ["취침 전에 먹여요.", "가루약은 적은 양의 물에 개어 먹여 주세요."],
        "cautions": ["두드러기가 생기면 바로 먹이기를 멈추고 진료받아요."],
        "common_side_effects": ["두통"],
        "storage": "냉장고에 보관해요.",
        "pharmacist_check_needed": False,
        "pharmacist_check_reason": None,
    }
    return {
        "summary": "6세 아이에게 약이 처방됐어요. 취침 전에 먹이는 약이에요.",
        "medications": [{"medication_id": m["medication_id"], **copy.deepcopy(card)} for m in meds],
        "home_care_picks": [],
        "care_points": [],
        "today_checklist": [],
    }


def _guide(*meds: dict, llm=None) -> dict:
    return generate_guide(CHILD, RX, list(meds), call_llm=llm or (lambda system, user: _answer(list(meds))))


@pytest.mark.parametrize(
    "name",
    ["지노트로핀주12mg", "란투스주솔로스타", "대한에피네프린주사액", "휴미라펜주40밀리그램/0.4밀리리터",
     "(급여)유트로핀주", "노디트로핀프리필드펜10mg/1.5mL", "가다실 주[인유두종바이러스 4가 백신]"],
)  # fmt: skip
def test_injection_names(name):
    assert is_injection({"name": name})


@pytest.mark.parametrize(
    "name",
    ["타이레놀정500밀리그램", "코미시럽", "로타릭스프리필드", "후시딘연고", "제주생약과립", "아모크라정(수출명:에이주)", "벤토린흡입액"],
)  # fmt: skip
def test_other_names(name):
    assert not is_injection({"name": name, "name_on_prescription": None})


def test_injection_card_never_says_to_feed_it():
    guide = _guide(_med(1, "지노트로핀주12mg"))
    card = guide["medications"][0]
    assert card["how_to_give"] == [INJECTION_HOW]
    assert card["pharmacist_check"]["needed"]
    rest = {k: card[k] for k in ("purpose", "cautions", "storage", "pharmacist_check")}
    text = json.dumps([rest, guide["with_this_medicine"], guide["summary"]], ensure_ascii=False)
    assert "먹이" not in text and "먹여" not in text


def test_stop_and_see_a_doctor_caution_is_kept():
    med = _med(1, "지노트로핀주12mg")
    card = {**_answer([med])["medications"][0], "pharmacist_check": {"needed": True, "reason": "계란 알레르기: 금기"}}
    fixed = fix_injection_cards({"summary": "약이 처방됐어요.", "medications": [card]}, [med])["medications"][0]
    assert fixed["cautions"] == ["두드러기가 생기면 바로 쓰기를 멈추고 진료받아요."]
    assert fixed["pharmacist_check"]["reason"] == "계란 알레르기: 금기"  # 알레르기 이유를 덮지 않는다
    assert (fixed["common_side_effects"], fixed["storage"]) == (["두통"], "냉장고에 보관해요.")


def test_oral_medicine_in_the_same_prescription_is_untouched():
    tablet = _med(2, "타이레놀정500밀리그램", dosage_form="TABLET", unit="정")
    guide = _guide(_med(1, "지노트로핀주12mg"), tablet)
    injection, oral = guide["medications"]
    assert injection["how_to_give"] == [INJECTION_HOW]
    assert any("먹여" in s for s in oral["how_to_give"])
    assert "먹이는" in guide["summary"]


def test_fallback_guide_is_fixed_too():
    def broken(system, user):
        raise ValueError("모의 실패")

    guide = _guide(_med(1, "지노트로핀주12mg"), llm=broken)
    assert guide["status"] == "fallback"
    assert guide["medications"][0]["how_to_give"] == [INJECTION_HOW]


def test_reason_fits_the_screen_limit():
    assert len(INJECTION_HOW) <= 80 and len(INJECTION_REASON) <= 80


def test_not_oral_medicine_keeps_neutral_words_outside_the_guide():
    """확인 화면에서 '먹는 약이 아니에요'를 고른 약(EXTERNAL·ETC)은 알림·투약의뢰서에서 먹는 약도 바르는 약도 아니다."""
    injection = Medication(name="지노트로핀주12mg", route=Route.EXTERNAL, dosage_form=DosageForm.ETC, usage="취침 전")
    lotion = Medication(name="비판텐로션", route=Route.EXTERNAL, dosage_form=DosageForm.ETC)
    assert care_verb([injection]) == "챙길"
    assert method_text(injection) == "먹지 않는 약 · 취침 전"
    assert method_text(lotion) == "바르는 약"


def test_card_of_a_medicine_marked_as_not_oral():
    card = _guide(_med(1, "지노트로핀주12mg", route="EXTERNAL"))["medications"][0]
    assert (card["route"], card["how_to_give"]) == ("외용", [INJECTION_HOW])


def test_program_notice_stays_for_an_injection_marked_as_not_oral():
    """임신예방프로그램 안내는 바르는 약만 뺀다. '먹는 약이 아니에요'를 고른 주사약에서 사라지면 안 된다."""
    assert is_program_drug({"name": "가상발프로산주", "ingredient": "발프로산나트륨", "route": "외용"})
    assert not is_program_drug({"name": "가상이소트레티노인겔", "ingredient": "이소트레티노인", "route": "외용"})
