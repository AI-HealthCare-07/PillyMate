"""증상 버튼 '설사'만 고른 처방의 생활 안내: 질병관리청 「설사」(6967)에서 팀이 고른 원문만 나간다. DB·LLM 없이 돈다."""

import json

import pytest

from app.services.guide.kdca_home_care import (
    SYMPTOM_QUOTES_PATH,
    allergy_hint_from,
    docs_by_name,
    fallback_template,
    kdca_home_care_template,
    kdca_symptom_template,
    load_prefetched,
)
from app.services.guide.service import generate_guide
from app.services.guide.view import to_view
from app.tests.guide.test_guide_view import CHILD, MEDS, PRESCRIPTION, no_llm
from app.tests.guide.test_life_guide_quality import pick_all

UNKNOWN = {**PRESCRIPTION, "diagnosis_user_input": None, "symptom_notes": None}
QUOTES = load_prefetched(SYMPTOM_QUOTES_PATH)
DOC = QUOTES["6967"]
SEE_DOCTOR = [i["text"] for i in DOC["items"] if i["key"] == "see_doctor"]


def view_of(symptoms: list[str], llm=pick_all, **more) -> dict:
    return to_view(generate_guide(CHILD, {**UNKNOWN, "symptoms": symptoms, **more}, MEDS, call_llm=llm))


def test_every_quote_is_copied_from_the_saved_kdca_text():
    text = {s["name"]: s["text"] for s in DOC["sections"]}
    assert len(DOC["items"]) == 10
    for item in DOC["items"]:
        assert item["text"] in text[item["section"]]


def test_no_drink_drug_or_adult_sentence():
    """이온음료는 대한소아청소년과학회 「소아의 설사」가 설사를 악화시킬 수 있다고 해 넣지 않는다. 약·어른 이야기도 넣지 않는다."""
    joined = " ".join(i["text"] for i in DOC["items"])
    for word in ("이온음료", "지사제", "항생제", "알코올", "카페인", "고령자", "임신부", "장염", "식중독"):
        assert word not in joined


@pytest.mark.parametrize(
    ("age_months", "fluid", "diaper"),
    [(0, False, True), (5, False, True), (6, True, True), (23, True, True), (24, True, False), (200, True, False)],
)
def test_age_rules_of_other_guides_are_kept(age_months, fluid, diaper):
    """생후 6개월 미만에게는 물을 더 먹이라고 읽힐 문장을, 만 2세부터는 기저귀 문장을 빼는 기존 규칙과 같다. 진료 문장은 늘 나온다."""
    tpl = kdca_symptom_template(["설사"], age_months)
    assert tpl is not None and list(tpl["sources"]) == ["KDCA-6967"]
    got = [i["text"] for s in tpl["sections"] for i in s["items"]]
    assert ("가벼운 설사에서는 수분을 자주 섭취합니다." in got) is fluid
    assert any("기저귀" in t for t in got) is diaper
    assert [t for t in got if t in SEE_DOCTOR] == SEE_DOCTOR
    assert len(got) == 8 + fluid + diaper


@pytest.mark.parametrize("llm", [pick_all, no_llm])
def test_see_doctor_lines_are_on_screen_with_and_without_llm(llm):
    v = view_of(["설사"], llm)
    assert v["lifeScope"] == "symptom" and v["title"] is None
    assert [t for t in v["lifeSafety"] if t in SEE_DOCTOR] == SEE_DOCTOR
    assert "가벼운 설사에서는 수분을 자주 섭취합니다." in v["life"]
    assert v["lifeContext"]["symptoms"] == [{"symptom": "설사", "hasGuide": True, "hasDoc": True}]


def test_diarrhea_with_fever_keeps_both_documents():
    v = view_of(["열", "설사"])
    assert set(SEE_DOCTOR) <= set(v["lifeSafety"])
    assert any(t.startswith("소변량이 현저히 줄거나") for t in v["lifeSafety"])


def test_diagnosis_does_not_use_the_symptom_quotes():
    """병명을 적은 처방은 예전과 같다: 장염은 질환 템플릿, 병명 글자 '설사'로는 이 문서를 찾지 않는다."""
    for name in ("장염", "감기", "가나다라증후군"):
        assert "6967" not in json.dumps(view_of(["설사"], diagnosis_user_input=name), ensure_ascii=False)
    assert kdca_home_care_template({"diagnosis_user_input": "설사"}, 36) is None
    assert [d.sn for d in docs_by_name("설사, 열", 3, allergy_hint_from("설사, 열"), load_prefetched())] == [6951]
    assert "6967" not in load_prefetched()


def test_fallback_keeps_every_see_doctor_line():
    tpl = fallback_template(kdca_symptom_template(["설사"], 36))
    assert tpl is not None
    assert [i["text"] for s in tpl["sections"] if s["key"] == "see_doctor" for i in s["items"]] == SEE_DOCTOR
