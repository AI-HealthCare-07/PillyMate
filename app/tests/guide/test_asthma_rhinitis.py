"""천식·알레르기비염 생활 안내 (앱 테스트 12-02, 처방 40: '알레르기 비염, 천식' J303·J459).

템플릿이 없어 생활 습관에 열(발열) 자료의 관찰 문장 2개만 나오던 문제.
근거: 질병관리청 국가건강정보포털 「알레르기 예방관리수칙(천식, 알레르기비염, 아토피피부염)」.
"""

from typing import Any

from app.services.guide import generator, service
from app.services.guide.view import build_life

TEMPLATE = "DATA-REF-006_asthma_rhinitis.json"


def _ids(tpl: dict) -> set[str]:
    return {i["id"] for s in tpl["sections"] for i in s["items"]}


def test_diagnosis_words_pick_asthma_rhinitis_group():
    assert service.disease_groups_of("알레르기 비염, 천식") == ["asthma_rhinitis"]
    assert service.disease_groups_of("기관지 천식") == ["asthma_rhinitis"]
    assert service.disease_groups_of("감기, 알레르기비염") == ["cold_bronchitis", "asthma_rhinitis"]
    assert service.disease_groups_of("부비동염") == ["otitis_sinusitis"]  # '부비동염'은 '비염'이 아니다


def test_conditions_of_asthma_and_rhinitis():
    assert generator.conditions_of({"diagnosis_user_input": "천식"}) == {"asthma"}
    assert generator.conditions_of({"diagnosis_user_input": "알레르기 비염"}) == {"rhinitis"}
    assert generator.conditions_of({"diagnosis_user_input": "알레르기성 비염"}) == {"rhinitis"}
    assert generator.conditions_of({"diagnosis_user_input": "비염", "diagnosis_extracted": "J303,J459"}) == {
        "asthma",
        "rhinitis",
    }
    assert generator.conditions_of({"diagnosis_user_input": "만성 부비동염"}) == {"sinusitis", "sinusitis_chronic"}


def test_template_items_follow_condition_and_have_official_source():
    tpl = generator.load(TEMPLATE)
    asthma = _ids(generator.narrow_template(tpl, {"asthma"}))
    rhinitis = _ids(generator.narrow_template(tpl, {"rhinitis"}))
    assert not any(i.startswith("rhinitis.") for i in asthma)
    assert not any(i.startswith("asthma.") for i in rhinitis)
    assert {"ar.clean", "ar.smoke", "ar.handwash"} <= asthma & rhinitis
    assert _ids(generator.narrow_template(tpl, set())) == _ids(tpl)
    for s in tpl["sections"]:
        for i in s["items"]:
            assert i["source"] == "KDCA_ALLERGY" and i["source_check"] == "verified"
    focus = generator.load("DATA-REF-006_focus.json")
    for f in focus["groups"]["asthma_rhinitis"]:
        assert f["source"] in focus["sources"]


def _rx40() -> tuple[dict, dict, list[dict[str, Any]]]:
    child = {"birth_date": "2015-04-12", "allergies": "계란"}
    rx = {
        "prescription_id": 40,
        "prescription_date": "2026-11-03",
        "diagnosis_user_input": "알레르기 비염, 천식",
        "diagnosis_extracted": "J303,J459",
    }
    meds = [
        {"medication_id": 1, "name": "오논캡슐", "dose_per_time": 1, "unit": "캡슐", "daily_count": 2, "total_days": 14,
         "route": "ORAL", "dosage_form": "CAPSULE", "usage": "아침·저녁 식후 30분"},
        {"medication_id": 2, "name": "휴니즈레보세티리진염산염정", "dose_per_time": 1, "unit": "정", "daily_count": 1,
         "total_days": 14, "route": "ORAL", "dosage_form": "TABLET", "usage": "취침 전"},
        {"medication_id": 3, "name": "벤토린에보할러", "dose_per_time": 2, "unit": None, "daily_count": 4,
         "total_days": 14, "route": "EXTERNAL", "dosage_form": "ETC", "as_needed": True, "max_daily_count": 4,
         "usage": "숨찰 때 2회 흡입, 1일 최대 4회"},
        {"medication_id": 4, "name": "나조넥스나잘스프레이", "dose_per_time": 1, "unit": None, "daily_count": 1,
         "total_days": 14, "route": "EXTERNAL", "dosage_form": "ETC", "usage": "양쪽 콧구멍에 각 1회 분무"},
    ]  # fmt: skip
    return child, rx, meds


def test_rx40_guide_gets_asthma_rhinitis_life_tips():
    def fail(_s: str, _u: str) -> str:
        raise ValueError("LLM 없이 기본 가이드")

    child, rx, meds = _rx40()
    guide = service.generate_guide(child, rx, meds, references={}, call_llm=fail)
    assert guide["home_care"]["template_id"] == "DATA-REF-006/asthma_rhinitis@0.1"
    focus_ids = [f["id"] for f in guide["focus_points"]]
    assert "common.focus.observe" not in focus_ids  # 열 자료의 관찰 문장이 자리를 차지하지 않는다
    assert any(i.startswith(("ar.", "asthma.")) for i in focus_ids)
    life = build_life(guide)
    assert len(life) >= 4
    assert not any("끙끙" in t for t in life)


def test_rhinitis_without_allergy_evidence_uses_common_sentences_only():
    """PR #72 리뷰: '급성 비염'·'비염'만 입력하면 알레르기 전용 문장(오래 관리, 원인 물질 피하기)이 나오던 문제."""
    tpl = generator.load(TEMPLATE)
    for diagnosis, codes in (("급성 비염", ""), ("비염", ""), ("만성 비염", ""), ("급성 비염", "J303")):
        rx = {"diagnosis_user_input": diagnosis, "diagnosis_extracted": codes}
        conditions = generator.conditions_of(rx)
        assert conditions == {generator.OTHER_RHINITIS}, diagnosis
        ids = _ids(generator.narrow_template(tpl, conditions))
        assert ids == {"ar.clean", "ar.smoke", "ar.handwash", "ar.air"}, diagnosis
    # '비염'이어도 질병분류기호 J30이면 알레르기비염
    assert generator.conditions_of({"diagnosis_user_input": "비염", "diagnosis_extracted": "J303"}) == {"rhinitis"}
    # '비염, 천식'은 천식 문장과 알레르기 공통 문장은 쓰고, 알레르기비염 전용 문장은 뺀다
    both = _ids(generator.narrow_template(tpl, generator.conditions_of({"diagnosis_user_input": "비염, 천식"})))
    assert {"ar.course.chronic", "ar.trigger", "asthma.course.plan"} <= both
    assert not any(i.startswith("rhinitis.") for i in both)


def test_acute_rhinitis_focus_points_have_no_allergy_only_item():
    def fail(_s: str, _u: str) -> str:
        raise ValueError("LLM 없이 기본 가이드")

    child, rx, meds = _rx40()
    rx = {**rx, "diagnosis_user_input": "급성 비염", "diagnosis_extracted": ""}
    guide = service.generate_guide(child, rx, meds[3:], references={}, call_llm=fail)
    focus_ids = {f["id"] for f in guide["focus_points"]}
    assert "ar.focus.trigger" not in focus_ids and "asthma.focus.plan" not in focus_ids
    life = " ".join(build_life(guide))
    assert "알레르기 질환" not in life and "원인으로 확인된" not in life
