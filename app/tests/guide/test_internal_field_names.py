"""카드 문장에 나온 LLM 입력의 영어 키(usage 등)를 우리말로 바꾸기 — service.fix_internal_field_names

5차 세트 bag5_11 먹이는 법에 'usage에 적힌 복용 시간표대로'가 그대로 나왔다. 문장은 빼지 않고 낱말만 바꾼다.
"""

import json
from typing import Any

from app.services.guide import service
from app.services.guide.generator import build_context, context_field_names
from app.services.guide.service import (
    INTERNAL_FIELD_WORDS,
    UNKNOWN_FIELD_NAME_REASON,
    fix_internal_field_names,
    generate_guide,
)


def _guide(**card):
    return {"summary": "", "medications": [{"medication_id": 1, **card}]}


def test_field_name_is_replaced():
    guide = fix_internal_field_names(_guide(how_to_give=["usage에 적힌 복용 시간표대로 먹여요."]))

    assert guide["medications"][0]["how_to_give"] == ["용법에 적힌 복용 시간표대로 먹여요."]


def test_longer_key_first():
    guide = fix_internal_field_names(_guide(cautions=["max_daily_count를 넘기지 마세요"]))

    assert guide["medications"][0]["cautions"] == ["하루 최대 횟수를 넘기지 마세요"]


def test_other_english_untouched():
    texts = ["콘서타OROS서방정은 씹지 마세요", "콘서타 OROS 서방정", "5mL씩 먹여요", "routes"]

    guide = fix_internal_field_names(_guide(cautions=list(texts)))

    assert guide["medications"][0]["cautions"] == texts


def test_reason_and_summary_are_replaced():
    guide = _guide(pharmacist_check={"needed": True, "reason": "as_needed 약인데 daily_count가 없어요"})
    guide["summary"] = "reference를 확인했어요"

    guide = fix_internal_field_names(guide)

    assert guide["medications"][0]["pharmacist_check"]["reason"] == "필요시 약인데 하루 횟수가 없어요"
    assert guide["summary"] == "참고 자료를 확인했어요"


def test_particle_follows_korean_word():
    """'usage를'을 '용법를'로 만들지 않는다. 뒤에 한글이 더 붙은 '이'(이에요)는 조사로 보지 않는다."""
    guide = fix_internal_field_names(
        _guide(how_to_give=["usage를 따라요", "route는 입으로 먹는 거예요", "usage로 먹여요", "usage이에요"])
    )

    assert guide["medications"][0]["how_to_give"] == [
        "용법을 따라요",
        "사용 경로는 입으로 먹는 거예요",
        "용법으로 먹여요",
        "용법이에요",
    ]


def test_missing_fields_are_not_added():
    guide = fix_internal_field_names({"medications": [{"medication_id": 1}]})

    assert guide == {"medications": [{"medication_id": 1}]}


def test_upper_case_field_name_is_replaced():
    guide = fix_internal_field_names(_guide(how_to_give=["Usage에 적힌 대로 먹여요.", "USAGE를 따라요"]))

    assert guide["medications"][0]["how_to_give"] == ["용법에 적힌 대로 먹여요.", "용법을 따라요"]


def test_field_names_come_from_llm_input():
    """찾는 칸 이름은 build_context가 실제로 보내는 키다. 우리말 표의 키도 모두 그 안에 있어야 한다."""
    names = context_field_names()

    assert {"usage", "dose", "weight_kg", "reference"} <= names
    assert set(INTERNAL_FIELD_WORDS) <= names


def test_unlabeled_snake_case_field_name_is_kept_and_turns_on_pharmacist_check():
    """우리말 표에 없고 '_'가 든 입력 칸 이름(weight_kg)은 말을 지어내지 않고 그대로 두고, 약사 확인을 켠다. 있던 이유는 앞에 둔다."""
    guide = _guide(
        how_to_give=["weight_kg에 맞춰 먹여요."], pharmacist_check={"needed": True, "reason": "알레르기 확인"}
    )

    card = fix_internal_field_names(guide)["medications"][0]

    assert card["how_to_give"] == ["weight_kg에 맞춰 먹여요."]
    assert card["pharmacist_check"] == {"needed": True, "reason": f"알레르기 확인; {UNKNOWN_FIELD_NAME_REASON}"}


def test_plain_word_field_name_does_not_turn_on_pharmacist_check():
    """낱말 하나짜리 키(child·dose)는 보통 영어와 가릴 수 없어 기록만 남기고 약사 확인을 켜지 않는다."""
    texts = ["Child-Pugh 점수가 낮으면 상담해요.", "dose만큼 먹여요."]

    card = fix_internal_field_names(_guide(cautions=list(texts)))["medications"][0]

    assert card["cautions"] == texts
    assert "pharmacist_check" not in card


def test_every_input_key_is_a_field_name():
    """선택 칸을 모두 채운 입력의 키가 전부 context_field_names()에 있다.
    build_context에 값이 있을 때만 붙는 키를 더하고 그 함수의 예시 입력을 고치지 않으면 여기서 실패한다."""
    child = {"age_months": 50, "weight_kg": 16.9, "allergies": ["계란"]}
    prescription = {"diagnosis_user_input": "기침감기", "symptom_notes": "기침"}
    med = {
        "medication_id": 1,
        "name": "세토펜현탁액",
        "dosage_form": "현탁액",
        "route": "내복",
        "dose_per_time": 5.0,
        "unit": "mL",
        "daily_count": 3,
        "as_needed": True,
        "max_daily_count": 5,
        "min_interval_h": 4,
        "total_days": 3,
        "usage": "필요시 4시간 간격",
    }
    template = {
        "sections": [{"key": "fever", "title": "열", "items": [{"id": "a", "text": "물을 자주 줘요.", "quote": True}]}]
    }

    context = json.loads(build_context(child, prescription, [med], {1: "효능: 해열."}, template))

    assert _all_keys(context) <= context_field_names()


def _all_keys(value: Any) -> set[str]:
    if isinstance(value, dict):
        return set(value) | {k for v in value.values() for k in _all_keys(v)}
    if isinstance(value, list):
        return {k for v in value for k in _all_keys(v)}
    return set()


def test_labeled_field_name_does_not_turn_on_pharmacist_check():
    card = fix_internal_field_names(_guide(how_to_give=["usage대로 먹여요."]))["medications"][0]

    assert "pharmacist_check" not in card


def test_card_slot_names_and_input_names_do_not_overlap():
    """주의 칸에서 문장을 빼는 칸 이름(LLM 답의 칸)과 우리말로 바꾸는 칸 이름(LLM 입력)이 겹치지 않는다.
    겹치면 앞 단계(drop_storage_from_cautions)가 문장을 먼저 빼 fix_internal_field_names가 보지 못한다."""
    assert service._LEAKED_FIELD_NAME.search("보관 이야기는 storage에 있어요.")
    assert not service._LEAKED_FIELD_NAME.search("reference를 확인해요.")


def _llm_writes_usage(system: str, user: str) -> dict[str, Any]:
    return {
        "summary": "오늘 처방은 약 1가지예요.",
        "medications": [
            {
                "medication_id": 41,
                "purpose": "처방받은 약",
                "how_to_give": ["usage에 적힌 복용 시간표대로 먹여요."],
                "cautions": ["reference에 있는 대로 설사가 심하면 상담해요."],
                "common_side_effects": [],
                "storage": None,
                "pharmacist_check_needed": False,
                "pharmacist_check_reason": None,
            }
        ],
        "home_care_picks": [],
    }


def test_generate_guide_replaces_field_names():
    """가이드 생성 흐름 전체(가짜 LLM만)에서 바뀌는지. 주의 칸의 reference 문장이 앞 단계에서 빠지지 않는다."""
    med = {
        "medication_id": 41,
        "name": "세파클러건조시럽(내복)/60(1)mL/병",
        "dose_per_time": 4.2,
        "unit": "mL",
        "daily_count": 3,
        "total_days": 5,
        "as_needed": False,
        "usage": "식후 30분",
        "route": "ORAL",
        "dosage_form": "DRY_SYRUP",
    }
    guide = generate_guide(
        {"birth_date": "2023-04-02", "weight_kg": 16.9, "allergies": ""},
        {"prescription_id": 1, "prescription_date": "2026-11-12", "diagnosis_user_input": "기침감기"},
        [med],
        references={41: "효능: 세균 감염 치료."},
        call_llm=_llm_writes_usage,
    )

    card = guide["medications"][0]
    assert card["how_to_give"] == ["용법에 적힌 복용 시간표대로 먹여요."]
    assert card["cautions"] == ["참고 자료에 있는 대로 설사가 심하면 상담해요."]
