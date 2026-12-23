"""생활 안내 후보의 적절성 (2026-12-21 개인 실험실 생활 안내 실험 B·C·D). DB·LLM 없이 돈다.

- 질병관리청 원문 중 의료기관의 전문 치료(산소·중환자실·에크모 등)는 생활 안내 후보에서 뺀다. 진료가 필요한 때를 말하는 문장은 남긴다.
- 진료·관찰 문장은 문서당 상한·LLM 선택·화면 8칸에 밀려 빠지지 않는다.
- 증상만 고른 처방은 증상마다 공식 자료가 있는지 나누어 보여 주고, 증상으로 병을 정하는 문장(기능성 변비입니다)은 쓰지 않는다.
"""

import pytest

from app.services.guide.kdca_doc_map import doc_for_sn
from app.services.guide.kdca_home_care import category_of, doc_items, kdca_symptom_template, load_prefetched
from app.services.guide.service import generate_guide
from app.services.guide.view import to_view
from app.tests.guide.test_guide_view import CHILD, MEDS, PRESCRIPTION

HOSPITAL = ("산소", "중환자실", "에크모", "인공호흡기", "기계장비")
UNKNOWN = {**PRESCRIPTION, "diagnosis_user_input": None, "symptom_notes": None}


def texts(sn: int, age_months: int = 44) -> list[str]:
    return [i["text"] for _, _, i in doc_items(doc_for_sn(sn), load_prefetched()[str(sn)], age_months)]


def pick_all(system: str, user: str) -> dict:
    import json

    ctx = json.loads(user)
    return {
        "summary": "요약",
        "medications": [
            {
                "medication_id": m["medication_id"],
                "purpose": "처방받은 약",
                "how_to_give": ["처방대로 먹여 주세요."],
                "cautions": [],
                "common_side_effects": [],
                "storage": None,
                "pharmacist_check_needed": False,
                "pharmacist_check_reason": None,
            }
            for m in ctx["medications"]
        ],
        # 실서비스 상한(10개)만큼 앞에서부터 고른다: 진료 문장이 뒤에 있어도 코드가 넣는지 본다
        "home_care_picks": [{"template_item_id": c["template_item_id"]} for c in ctx["home_care_candidates"][:10]],
    }


def test_pneumonia_drops_hospital_treatment_keeps_home_and_see_doctor():
    got = texts(5474)
    assert not [t for t in got if any(w in t for w in HOSPITAL)]
    assert any("물을 많이 마시고" in t for t in got)  # 집에서 할 일
    assert any("전문의의 진료" in t for t in got)  # 진료가 필요한 때 (안전 문장)


def test_see_doctor_wins_over_hospital_words():
    s = "20 퍼센트 정도의 환자는 입원 치료가 필요하고, 매우 드물지만 중증 호흡곤란증으로 중환자실 치료가 필요합니다."
    assert category_of(s, "course") == "see_doctor"
    assert (
        category_of("크루프의 치료에서 제일 중요한 것은 호흡곤란 및 저산소증이 생기지 않게 하는 것입니다.", "home")
        != "hospital"
    )


def test_fever_keeps_dehydration_check_within_cap():
    got = texts(6951)
    assert any(t.startswith("소변량이 현저히 줄거나") for t in got)
    assert not any(t.endswith("목적입니다.") for t in got)  # 앞 문단에 기대는 문장
    assert not any("생후 3개월 미만" in t for t in got)  # 만 3세 아이에게 맞지 않는 아기 이야기


def test_symptom_constipation_does_not_name_a_disease():
    tpl = kdca_symptom_template(["변비"], 44)
    assert tpl is not None
    assert not [i for s in tpl["sections"] for i in s["items"] if "기능성 변비입니다" in i["text"]]


def test_fever_symptom_guide_shows_dehydration_see_doctor_even_if_llm_skips_it():
    v = to_view(generate_guide(CHILD, {**UNKNOWN, "symptoms": ["열"]}, MEDS, call_llm=pick_all))
    assert v["lifeScope"] == "symptom"
    # 진료 문장은 생활 안내 8칸과 따로 (lifeSafety, ⑧S)
    assert any(t.startswith("소변량이 현저히 줄거나") for t in v["lifeSafety"])
    assert not any(t.startswith("소변량이 현저히 줄거나") for t in v["life"])
    assert len(v["life"]) <= 8


def test_symptom_coverage_marks_cough_without_data():
    v = to_view(generate_guide(CHILD, {**UNKNOWN, "symptoms": ["열", "기침"]}, MEDS, call_llm=pick_all))
    assert v["lifeContext"]["symptoms"] == [
        {"symptom": "열", "hasGuide": True, "hasDoc": True},
        {"symptom": "기침", "hasGuide": False, "hasDoc": False},
    ]
    assert v["lifeContext"]["unknown"] == ["병명"]


@pytest.mark.parametrize(("code", "symptom", "source"), [("R50", "열", "KDCA-6951"), ("K590", "변비", "KDCA-5722")])
def test_code_only_disease_guide_does_not_deny_the_kdca_text_it_shows(code, symptom, source):
    """병명 없이 기호만 확인하면 질환 안내다. 질병관리청 원문이 보이는데 '이번 가이드에는 안내가 들어가지 않았어요'라고 하지 않는다 (#243 리뷰)."""
    rx = {
        **UNKNOWN,
        "diagnosis_extracted": code,
        "diagnosis_codes_checked": True,
        "symptoms": [symptom],
        "symptom_notes": "어제부터 힘들어해요",
    }
    v = to_view(generate_guide(CHILD, rx, MEDS, call_llm=pick_all))
    ctx = v["lifeContext"]
    assert v["lifeScope"] == "disease" and v["life"] and source in [s["id"] for s in v["sources"]]
    assert ctx["symptoms"] == []
    # 확인된 정보(기호·고른 증상)와 적은 특이사항은 그대로 보인다
    known = {k["label"]: k["value"] for k in ctx["known"]}
    assert known["질병분류기호"].startswith(code) and known["고른 증상"] == symptom
    assert ctx["written"] == "어제부터 힘들어해요" and ctx["unknown"] == ["병명"]


def test_unknown_scope_shows_observe_card_not_orphan_line():
    v = to_view(generate_guide(CHILD, UNKNOWN, MEDS, call_llm=pick_all))
    assert v["lifeScope"] == "unknown"
    assert v["lifeObserve"]["title"] == "아이 상태 살펴보기"
    assert v["life"] == []  # 관찰 행동은 카드로만 (위험 신호와 같은 행동은 빠짐)
    assert v["danger"]  # 공통 위험 신호는 그대로


def test_disease_template_guide_has_no_context_and_keeps_items():
    v = to_view(generate_guide(CHILD, {**PRESCRIPTION, "diagnosis_user_input": "중이염"}, MEDS, call_llm=pick_all))
    assert v["lifeScope"] == "disease" and v["lifeContext"] is None and v["lifeObserve"] is None
    assert any("담배 연기" in t for t in v["life"])


def test_fallback_guide_does_not_say_symptom_has_no_source():
    """기본 가이드는 질병관리청 원문을 넣지 않고 저장된다. 그때 '열'을 '검토된 자료 없음'으로 보이면 안 된다(hasDoc로 나눈다)."""
    from app.services.guide.view import build_life_context

    base = {"child": {"age_text": "3세"}, "medications": [{}], "symptoms": ["열", "기침"]}
    fb = build_life_context({**base, "status": "fallback", "life_symptoms": []}, "symptom", None)
    assert fb["symptoms"] == [
        {"symptom": "열", "hasGuide": False, "hasDoc": True},
        {"symptom": "기침", "hasGuide": False, "hasDoc": False},
    ]
    ok = build_life_context(
        {
            **base,
            "status": "ok",
            "life_symptoms": [{"symptom": "열", "source": "KDCA-1"}, {"symptom": "기침", "source": None}],
        },
        "symptom",
        None,
    )
    assert [s["hasGuide"] for s in ok["symptoms"]] == [True, False]
    # life_symptoms가 없던 예전(#227) 정상 가이드: 증상 범위면 증상 문서가 들어갔다
    old = build_life_context({**base, "status": "ok"}, "symptom", None)
    assert [s["hasGuide"] for s in old["symptoms"]] == [True, False]


def test_aerobic_exercise_is_not_hospital_treatment():
    """'유산소 운동'의 '산소'를 산소 치료로 보고 편두통 문서의 운동 안내를 빼던 문제."""
    s = "특별한 의학적 문제가 없다면, 주치의와 상담 후 걷기, 수영, 자전거 타기와 같은 유산소 운동을 시작하는 것이 좋습니다."
    assert category_of(s, "home") != "hospital"
    assert category_of("산소를 공급하는 방법은 필요한 산소의 양에 따라 다릅니다.", "home") == "hospital"
    assert category_of("저산소증이 있으면 진료를 받으세요.", "home") == "see_doctor"
