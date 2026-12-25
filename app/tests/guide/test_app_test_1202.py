"""앱 테스트(2026-12-02)에서 찾은 가이드 문제.

- 페니실린 알레르기 아이의 페니실린계 항생제: 먹어도 된다는 전제의 주의·메모 → 코드 고정 경고
- 만성 부비동염인데 중이염 생활 안내('귀 안에 물')가 나옴, 비슷한 문장 중복
- 코 스프레이 1회량 '2'에 단위가 없음
"""

from typing import Any

from app.services.guide import generator, service
from app.services.guide.view import build_life

PENICILLIN_LLM_CAUTION = "페니실린 알레르기가 있으니, 두드러기나 숨쉬기 힘듦이 생기면 바로 먹는 것을 멈추고 진료받아요."


def _crammax() -> dict[str, Any]:
    return {"medication_id": 146, "name": "크라맥스정625밀리그램", "ingredient": "amoxicillin/clavulanate"}


def test_allergy_caution_goes_first_and_drops_llm_allergy_sentences():
    cautions = generator.allergy_cautions(["페니실린"], [_crammax(), {"medication_id": 148, "name": "슈다페드정"}])
    assert list(cautions) == [146]
    assert "먹으면 안 되는 약" in cautions[146] and "페니실린 알레르기" in cautions[146]

    guide = {
        "medications": [
            {"medication_id": 146, "cautions": [PENICILLIN_LLM_CAUTION, "설사가 심하면 진료받아요."]},
            {"medication_id": 148, "cautions": ["두근거림이 있으면 진료받아요."]},
        ],
        "home_care": {
            "sections": [
                {
                    "items": [
                        {
                            "text": "항생제는 끝까지 먹여야 해요.",
                            "personal_note": "페니실린 알레르기가 있어 14일 동안 챙겨 주세요.",
                        },
                        {"text": "담배 연기를 피해요.", "personal_note": "16세라 스스로 챙겨요."},
                    ]
                }
            ]
        },
    }
    out = service.apply_allergy_cautions(guide, cautions, ["페니실린"])
    assert out["medications"][0]["cautions"] == [cautions[146], "설사가 심하면 진료받아요."]
    assert out["medications"][1]["cautions"] == ["두근거림이 있으면 진료받아요."]  # 규칙에 안 걸린 약은 그대로
    notes = [i["personal_note"] for i in out["home_care"]["sections"][0]["items"]]
    assert notes == [None, "16세라 스스로 챙겨요."]


def test_allergy_notes_kept_when_no_drug_conflicts():
    """PR #69 리뷰: 규칙에 걸린 약이 없으면 알레르기 메모를 지우지 않는다."""
    meds = [{"medication_id": 148, "name": "슈다페드정"}]
    allergies = ["우유", "집먼지진드기"]
    guide = {
        "medications": [{"medication_id": 148, "cautions": ["두근거림이 있으면 진료받아요."]}],
        "home_care": {"sections": [{"items": [{"text": "먼지를 닦아요.", "personal_note": "집먼지진드기 알레르기"}]}]},
    }
    out = service.apply_allergy_cautions(
        guide, generator.allergy_cautions(allergies, meds), generator.allergy_hit_words(allergies, meds)
    )
    assert out["home_care"]["sections"][0]["items"][0]["personal_note"] == "집먼지진드기 알레르기"
    assert out["medications"][0]["cautions"] == ["두근거림이 있으면 진료받아요."]


def test_only_conflicting_allergy_notes_are_dropped():
    """PR #69 리뷰: 페니실린만 약과 걸리면 '우유' 메모는 그대로 둔다."""
    meds = [_crammax()]
    allergies = ["페니실린", "우유"]
    assert generator.allergy_hit_words(allergies, meds) == ["페니실린"]
    guide = {
        "medications": [{"medication_id": 146, "cautions": []}],
        "home_care": {
            "sections": [
                {
                    "items": [
                        {
                            "text": "항생제는 끝까지 먹여야 해요.",
                            "personal_note": "페니실린 알레르기가 있어 챙겨 주세요.",
                        },
                        {"text": "골고루 먹여요.", "personal_note": "우유 알레르기라 두유로 바꿔요."},
                    ]
                }
            ]
        },
    }
    out = service.apply_allergy_cautions(
        guide, generator.allergy_cautions(allergies, meds), generator.allergy_hit_words(allergies, meds)
    )
    notes = [i["personal_note"] for i in out["home_care"]["sections"][0]["items"]]
    assert notes == [None, "우유 알레르기라 두유로 바꿔요."]


def test_allergy_caution_is_limited_to_max_cautions():
    many = [f"주의 {i}" for i in range(4)]
    guide = {"medications": [{"medication_id": 1, "cautions": many}]}
    out = service.apply_allergy_cautions(guide, {1: "고정 경고"}, ["페니실린"])
    # 4칸은 그대로, 넘친 끝 문장은 버리지 않고 이어 붙인다 (예전에는 '주의 3'이 사라졌다)
    assert out["medications"][0]["cautions"] == ["고정 경고", *many[:2], f"{many[2]} {many[3]}"]


def test_conditions_from_diagnosis_words_and_codes():
    assert generator.conditions_of({"diagnosis_user_input": "만성 부비동염"}) == {"sinusitis", "sinusitis_chronic"}
    assert generator.conditions_of({"diagnosis_user_input": "축농증", "diagnosis_extracted": "J329"}) == {
        "sinusitis",
        "sinusitis_chronic",
    }
    assert generator.conditions_of({"diagnosis_user_input": "중이염"}) == {"otitis"}
    assert generator.conditions_of({"diagnosis_user_input": "코감기", "diagnosis_extracted": "H669, J019"}) == {
        "otitis",
        "sinusitis",
    }
    assert generator.conditions_of({"diagnosis_user_input": None}) == set()


def _ids(tpl: dict) -> set[str]:
    return {i["id"] for s in tpl["sections"] for i in s["items"]} | {
        w["id"] for ws in tpl["extra_warning_signs"].values() for w in ws
    }


def test_sinusitis_template_has_no_otitis_only_items():
    tpl = generator.load("DATA-REF-006_otitis_sinusitis.json")
    sinus = _ids(generator.narrow_template(tpl, {"sinusitis"}))
    otitis = _ids(generator.narrow_template(tpl, {"otitis"}))
    unknown = _ids(generator.narrow_template(tpl, set()))
    assert not any(i.startswith("om.") for i in sinus - {"om.course.abx"})
    assert "om.course.abx" in sinus and "sinus.smoke" in sinus
    assert not any(i.startswith("sinus.") for i in otitis)
    assert unknown == _ids(tpl)  # 어느 병인지 모르면 모든 문장
    # only_for 문장은 모두 출처가 템플릿에 있다
    for s in tpl["sections"]:
        for i in s["items"]:
            if i.get("only_for") and not i.get("disabled"):
                assert i["source"] in tpl["sources"]


def test_sinusitis_guide_uses_sinus_focus_and_life_items():
    child = {"birth_date": "2010-09-25", "allergies": "페니실린"}
    rx = {
        "prescription_id": 39,
        "prescription_date": "2026-12-02",
        "diagnosis_user_input": "만성 부비동염",
        "diagnosis_extracted": "J329",
    }
    meds = [
        {"medication_id": 146, "name": "크라맥스정625밀리그램", "dose_per_time": 1, "unit": "정", "daily_count": 2,
         "total_days": 14, "route": "ORAL", "dosage_form": "TABLET", "usage": "아침·저녁 식후 30분",
         "name_on_prescription": "크라맥스정625밀리그램(아목시실린-클라불란산칼륨(4:1)/1정"},
        {"medication_id": 147, "name": "나조넥스나잘스프레이", "dose_per_time": 2, "unit": None, "daily_count": 1,
         "total_days": 14, "route": "EXTERNAL", "dosage_form": "ETC", "usage": "양쪽 콧구멍에 각 2회 분무"},
    ]  # fmt: skip

    def fail(_s: str, _u: str) -> str:
        raise ValueError("LLM 없이 기본 가이드")

    guide = service.generate_guide(child, rx, meds, references={}, call_llm=fail)
    life_ids = {i["template_item_id"] for s in guide["home_care"]["sections"] for i in s["items"]}
    assert not any(i.startswith("om.") and i != "om.course.abx" for i in life_ids)
    assert {f["id"] for f in guide["focus_points"]} >= {"sinus.focus.smoke"}
    assert not any(f["id"].startswith("om.") for f in guide["focus_points"])
    assert not any("귀" in w for w in guide["warning_signs"]["see_doctor"])
    cards = {c["medication_id"]: c for c in guide["medications"]}
    assert cards[146]["cautions"][0].startswith("페니실린 계열 항생제예요.")
    assert cards[147]["dose_text"] == "1회 콧구멍마다 2번 뿌리기"  # 용법 '양쪽 콧구멍에 각 2회 분무'


def test_nasal_spray_dose_without_unit():
    m = {"route": "외용", "dosage_form": "비강분무제", "unit": None, "dose_per_time": 2}
    assert generator.dose_text(m) == "1회 2번 뿌리기"
    assert generator.dose_text({**m, "unit": "분무"}) == "1회 2분무"


def test_life_drops_similar_sentences():
    guide = {
        "home_care": {
            "sections": [
                {
                    "items": [
                        {
                            "text": "열이 나아져도 귀 안에 물이 남을 수 있어요. 다시 오라고 한 날짜에는 꼭 진료를 받으세요."
                        },
                        {
                            "text": "집 안과 차 안에서 담배 연기에 노출되지 않게 해 주세요.",
                            "personal_note": "가족 흡연",
                        },
                    ]
                }
            ]
        },
        "focus_points": [
            {"actions": ["다시 오라고 한 날짜에 꼭 진료를 받으세요."]},
            {"actions": ["집 안과 차 안에서 담배 연기에 노출되지 않게 해 주세요."]},
            {"actions": ["외출 뒤 손을 씻게 해 주세요."]},
        ],
    }
    life = build_life(guide)
    assert len(life) == 3
    assert life[-1] == "외출 뒤 손을 씻게 해 주세요."


def test_life_keeps_sentences_with_different_numbers():
    """PR #69 리뷰: 짧은 문장이 숫자만 다르면 다른 안내다."""
    guide = {"focus_points": [{"actions": ["3일 뒤 진료받아요.", "5일 뒤 진료받아요.", "3일 뒤 진료받아요"]}]}
    assert build_life(guide) == ["3일 뒤 진료받아요.", "5일 뒤 진료받아요."]


def test_dose_unit_for_inhaler_and_each_nostril():
    """처방 40: 벤토린에보할러 '1회 2', 나조넥스 '1번 뿌리기'(실제로는 콧구멍마다 1번)."""
    ventolin = {"name": "벤토린에보할러", "route": "외용", "dosage_form": "흡입제", "unit": None, "dose_per_time": 2}
    assert generator.dose_text(ventolin) == "1회 2번 흡입"
    assert generator.dose_text({**ventolin, "name": "풀미코트터부헬러200㎍"}) == "1회 2번 흡입"
    # 네뷸라이저용 흡입액·레스퓰은 숫자가 앰플일 수 있어 그대로
    assert generator.dose_text({**ventolin, "name": "풀미코트레스퓰", "dose_per_time": 1}) == "1회 1"
    nasonex = {"route": "외용", "dosage_form": "비강분무제", "unit": None, "dose_per_time": 1,
               "usage": "양쪽 콧구멍에 각 1회 분무"}  # fmt: skip
    assert generator.dose_text(nasonex) == "1회 콧구멍마다 1번 뿌리기"
    assert generator.dose_text({**nasonex, "usage": "1일 1회 분무"}) == "1회 1번 뿌리기"


def test_each_nostril_needs_nostril_word_in_usage():
    """PR #72 리뷰: '각 N회'만 보면 '아침·저녁 각 1회'(하루 두 번)를 콧구멍마다로 잘못 읽고, '각 콧구멍에 2회'는 놓쳤다."""
    m = {"route": "외용", "dosage_form": "비강분무제", "unit": None, "dose_per_time": 1}
    cases = {
        "아침·저녁 각 1회 분무": "1회 1번 뿌리기",
        "1일 1회 각 콧구멍에 2회 분무": "1회 콧구멍마다 2번 뿌리기",
        "양쪽 콧구멍에 각 1회 분무": "1회 콧구멍마다 1번 뿌리기",
        "양쪽 코에 각 2번 뿌림": "1회 콧구멍마다 2번 뿌리기",
        "1일 1회 분무": "1회 1번 뿌리기",
    }
    for usage, want in cases.items():
        assert generator.dose_text({**m, "usage": usage}) == want, usage
    # 처방 1회량 2가 양쪽 합이어도 용법의 콧구멍마다 횟수를 쓴다
    assert (
        generator.dose_text({**m, "dose_per_time": 2, "usage": "양쪽 콧구멍에 각 1회"}) == "1회 콧구멍마다 1번 뿌리기"
    )
