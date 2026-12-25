"""병명을 모를 때·자료가 없을 때 가이드의 생활 안내 범위 (2026-12-21). DB·LLM 없이 돈다.

- 병명도 확인한 기호도 없으면 unknown, 병명은 있는데 맞는 자료가 없으면 no_data, 증상 문서(열·설사·변비)만 있으면 symptom.
- 증상 버튼으로 질환 템플릿(장염·감기 등)을 고르지 않는다.
- 예전 가이드(life_scope 없음)도 저장된 내용으로 범위를 정한다.
"""

import pytest

from app.services.diagnosis_input import clean_diagnosis, clean_symptoms
from app.services.guide.kdca_home_care import kdca_symptom_template
from app.services.guide.service import generate_guide
from app.services.guide.view import life_scope_of, to_view
from app.tests.guide.test_guide_view import CHILD, MEDS, PRESCRIPTION, no_llm

UNKNOWN = {**PRESCRIPTION, "diagnosis_user_input": None, "symptom_notes": None}


def guide(prescription: dict) -> dict:
    return generate_guide(CHILD, prescription, MEDS, call_llm=no_llm)


@pytest.mark.parametrize("said", ["모름", " 잘 모르겠어요 ", "없음", "병명 모름", "-", "?", "", None])
def test_unknown_words_are_not_diagnosis(said):
    assert clean_diagnosis(said) is None


@pytest.mark.parametrize("said", ["감기", "장염 의심", "모세기관지염", "없음증후군"])
def test_real_diagnosis_kept(said):
    assert clean_diagnosis(said) == said


def test_symptoms_keep_only_button_values_in_order():
    assert clean_symptoms(["구토", "장염", "열", "구토", 3, None]) == ["열", "구토"]
    assert clean_symptoms(None) == []


def test_unknown_diagnosis_scope_and_title():
    g = guide(UNKNOWN)
    assert g["life_scope"] == "unknown" and g["disease_group"] == "other"
    v = to_view(g)
    assert v["title"] is None and v["lifeScope"] == "unknown"
    # 복약 안내·공통 위험 신호·나이 안내는 그대로 (병명이 없어도 안전 정보는 줄지 않는다)
    assert len(v["howTo"]) == len(MEDS) and v["danger"]
    assert v["detail"]["home_care"]["sections"] == []


def test_symptoms_do_not_pick_disease_template():
    """설사·구토만 골라도 장염 템플릿을 쓰지 않는다 (증상으로 병을 짐작하지 않음)."""
    g = guide({**UNKNOWN, "symptoms": ["설사", "구토"]})
    assert g["disease_group"] == "other"
    # 설사는 질병관리청 증상 문서(6967)만 쓰고, 구토는 증상 문서가 없어 안내를 늘리지 않는다
    assert g["life_scope"] == "symptom" and g["home_care"]["template_id"] == "KDCA-6967"
    assert guide({**UNKNOWN, "symptoms": ["구토"]})["life_scope"] == "unknown"
    assert g["symptoms"] == ["설사", "구토"]
    assert "장염" not in str(g["home_care"]) and "enteritis" not in str(g)


def test_symptom_template_uses_only_symptom_docs():
    fever = kdca_symptom_template(["열", "기침"], 36)
    assert fever is not None
    assert list(fever["sources"]) == ["KDCA-6951"]
    assert "증상" in fever["review_status"]
    assert kdca_symptom_template(["기침", "콧물·코막힘", "구토", "발진", "귀 아픔"], 36) is None
    assert kdca_symptom_template([], 36) is None


def test_symptom_scope_with_fever_button():
    g = guide({**UNKNOWN, "symptoms": ["열"]})
    assert g["life_scope"] == "symptom" and g["disease_group"] == "other"


def test_symptoms_do_not_override_diagnosis():
    g = guide({**PRESCRIPTION, "symptoms": ["설사"]})
    assert g["disease_group"] == "cold_bronchitis" and g["life_scope"] == "disease"


def test_diagnosis_without_data_is_no_data():
    g = guide({**PRESCRIPTION, "diagnosis_user_input": "가나다라증후군", "symptom_notes": None})
    assert g["disease_group"] == "other" and g["life_scope"] == "no_data"
    assert to_view(g)["title"] == "가나다라증후군"


def test_unchecked_codes_alone_are_unknown():
    """확인하지 않은 기호는 가이드 입력에 오지 않는다(services.prescriptions.codes_for_guide). 병명도 없으면 unknown."""
    g = guide({**UNKNOWN, "diagnosis_extracted": None, "diagnosis_extracted_unchecked": "J00"})
    assert g["life_scope"] == "unknown" and g["disease_group"] == "other"


def test_checked_codes_without_name_are_disease():
    g = guide({**UNKNOWN, "diagnosis_extracted": "H650"})
    assert g["life_scope"] == "disease" and g["disease_group"] == "otitis_sinusitis"


@pytest.mark.parametrize(
    ("stored", "expected"),
    [
        ({"diagnosis_label": "감기", "home_care": {"sections": [{"items": []}]}}, "disease"),
        ({"diagnosis_label": "가나다", "home_care": {"sections": []}}, "no_data"),
        # 예전 기본 가이드(폐렴)는 질병관리청 원문을 빼고 저장해 칸이 비어 있다 → '자료 없음'이라 하지 않는다
        ({"diagnosis_label": "폐렴", "status": "fallback", "home_care": {"sections": []}}, "disease"),
        ({"diagnosis_label": "모름", "home_care": {"sections": [{"items": []}]}}, "unknown"),
        ({"diagnosis_label": None}, "unknown"),
        ({"diagnosis_label": "감기", "life_scope": "symptom"}, "symptom"),
    ],
)
def test_old_guides_get_scope_from_stored_content(stored, expected):
    assert life_scope_of(stored) == expected


def test_old_guide_saved_with_unknown_word_shows_no_title():
    g = guide(PRESCRIPTION)
    g.pop("life_scope")
    g["diagnosis_label"] = "모름"
    v = to_view(g)
    assert v["title"] is None and v["lifeScope"] == "unknown"


def test_life_does_not_repeat_danger_signs():
    v = to_view(guide({**PRESCRIPTION, "symptom_notes": "열이 나요"}))
    danger = " ".join(v["danger"])
    assert "축 늘어질 때" in danger
    assert not any("축 늘어지는지" in t for t in v["life"])
