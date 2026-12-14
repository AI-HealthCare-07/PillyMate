"""식약처 원문에서 중요한 문장을 먼저 고르는지 (important_info_selection). 가짜 원문만 쓴다."""

import re

from app.services.guide.important_info_selection import ChildInfo, display_name, select
from app.services.guide.permit_document_sections import PermitDocument
from app.services.guide.unreviewed_drug_reference import UnreviewedSources

LONG = " ".join(f"{i}) 가상질환{i} 환자" for i in range(2, 60))
BASE = {
    "contraindication": "1. 다음 환자에는 투여하지 말 것.: 1) 이 약 성분에 과민증 환자 " + LONG,
    "side_effects": "3. 이상반응: 1) 쇼크 : 쇼크가 나타날 수 있으므로 호흡곤란, 두드러기 등이 나타나면 투여를 중지하고 적절한 처치를 한다. "
    "2) 소화기계 : 때때로 구역, 설사, 복통이 나타날 수 있다.",
    "general": "4. 일반적 주의: 1) 조제 후에는 냉장 보관하고 14일 이내에 사용한다. 2) 사용 전에 잘 흔들어 사용한다.",
}


def _src(sections, name="가상시럽", efficacy="가상 감염증"):
    doc = PermitDocument("1", name, efficacy, sections, "기밀용기, 실온보관")
    return UnreviewedSources(doc)


def _pick(sections, child=None, limit=800, same=True, **kw):
    return select(_src(sections, **kw), same, "[식약처 원문 발췌, 품목 가상]", limit, child).text


def test_long_taboo_list_does_not_push_out_stop_conditions_and_storage():
    text = _pick(BASE)
    assert len(text) <= 800
    assert "호흡곤란, 두드러기 등이 나타나면 투여를 중지" in text
    assert "냉장 보관하고 14일 이내" in text and "흔들어" in text
    assert "과민증 환자" in text


def test_other_product_document_gives_no_storage():
    text = _pick(BASE, same=False)
    assert "보관:" not in text and "냉장" not in text


def test_sentence_that_needs_the_previous_one_is_not_used_alone():
    text = _pick({"warning": "1. 경고: 1) 드물게 간염이 보고되었다. 이러한 증상이 나타나면 즉시 투여를 중지한다."})
    assert "이러한 증상" not in text or "간염이 보고되었다. 이러한 증상" in text


def test_conditions_are_never_cut_in_the_middle():
    long = "1) 발진이 나타나면 투여를 중지하되 " + "가상 조건을 확인하고 " * 60 + "다시 투여하지 않는다."
    text = _pick({**BASE, "warning": "1. 경고: " + long})
    assert "투여를 중지하되" not in text
    assert "…" not in re.sub(r"(?:효능|이상반응): .*?(?= \S+: |$)", "", text)


def test_other_dosage_form_sentences_are_left_out():
    text = _pick(
        {"general": "4. 일반적 주의: 1) 씹어서 복용한다(정제에 한함.). 2) 잘 흔들어 사용한다(시럽제에 한함.)."}
    )
    assert "씹어서" not in text and "흔들어" in text


def test_age_condition_for_this_child_comes_first():
    child = "6. 소아에 대한 투여: 1) 2세 미만의 영아에는 투여하지 않는다. 2) 12세 미만의 소아에는 투여하지 않는다."
    old = _pick({**BASE, "child": child}, ChildInfo(66), limit=420)
    assert "12세 미만" in old and "2세 미만의 영아" not in old
    assert "2세 미만의 영아" in _pick({"child": child}, ChildInfo(10))
    assert "2세 미만의 영아" in _pick({"child": child})  # 나이를 모르면 빼지 않는다


def test_allergy_of_this_child_is_kept_when_room_is_short():
    sections = {"contraindication": BASE["contraindication"] + " 60) 땅콩 또는 콩에 과민증 환자"}
    assert "땅콩" in _pick(sections, ChildInfo(66, ("땅콩",)), limit=180)


def test_sudden_stop_warning_is_not_turned_into_a_stop_condition():
    text = _pick({"general": "4. 일반적 주의: 1) 갑자기 투여를 중단하면 발작이 악화될 수 있으므로 천천히 감량한다."})
    assert "경고: 1) 갑자기 투여를 중단하면" in text and "중단 조건:" not in text


def test_dose_changes_are_not_passed_on():
    text = _pick({"general": "4. 일반적 주의: 1) 중증 신장애 환자는 초기 용량을 1/2로 감량하여야 한다."})
    assert "1/2" not in text


def test_taboos_that_differ_by_one_word_are_both_kept():
    taboo = "1. 다음 환자에는 투여하지 말 것.: 1) 이 약이나 다른 가상계 약물에 과민반응이 있는 환자 2) 가상졸에 과민반응이 있는 환자"
    assert "2) 가상졸에 과민반응이 있는 환자" in _pick({"contraindication": taboo})


def test_long_taboo_is_not_skipped_for_shorter_ones_behind_it():
    long = "2) 가나다정, 라마바정, 사아자정, 차카타정을 투여 받고 있는 환자" + ", 파하가정" * 8
    taboo = f"1. 다음 환자에는 투여하지 말 것.: 1) 이 약에 과민증 환자 {long} {LONG.replace('2) ', '3) ', 1)}"
    assert "가나다정, 라마바정" in _pick({**BASE, "contraindication": taboo})


def test_rash_stop_condition_is_not_dropped_as_the_same_thing_as_shock():
    rash = "3) 과민반응 : 발진, 가려움이 나타난 경우에는 투여를 중지한다."
    text = _pick({**BASE, "side_effects": f"{BASE['side_effects']} {rash}"})
    assert "쇼크가 나타날 수 있으므로" in text and "발진, 가려움이 나타난 경우" in text


def test_side_effect_table_without_sentences_gives_symptom_names():
    table = "3. 이상반응: 발현부위 이상반응 발현빈도(%) 소화기계 변비 0.2% 설사 0.08% 구토 0 2(1.1) 신경계 두통 0.08%"
    text = _pick({"side_effects": table})
    assert "이상반응: 변비, 설사, 두통" in text


def test_life_threatening_reaction_in_children_is_kept_even_if_told_as_a_study():
    child = "6. 소아에 대한 투여: 1) 소아를 대상으로 한 단기간 연구에서 이 약이 위약에 비해 자살 성향의 위험도를 증가시켰다."
    assert "자살 성향의 위험도" in _pick({**BASE, "child": child})


def test_safety_sentences_of_the_old_rule_are_still_there():
    few = {**BASE, "contraindication": BASE["contraindication"].split(" 16) ")[0]}
    src = _src(few)
    from app.services.guide import unreviewed_summary as us

    old = us.summarize_trace(src, True).text
    new = _pick(few)
    for part in re.findall(r"\d+\) 가상질환\d+ 환자", old):
        assert part in new


def test_export_name_does_not_use_up_the_room():
    assert display_name("가상건조시럽(가상성분)(수출명 : Virtual Dry syrup)") == "가상건조시럽(가상성분)"


def test_concession_sentence_brings_the_sentence_it_depends_on():
    warning = "1. 경고: 소아에서 가상당에 대한 과민반응이 보고되었다. 물론 과민반응을 일으키기에는 적은 양이지만 설사가 나타날 경우에는 의사와 상의한다."
    assert "가상당에 대한 과민반응이 보고되었다. 물론 과민반응을" in _pick({**BASE, "warning": warning})


def test_life_threatening_warning_of_the_old_rule_is_kept():
    warning = "1. 경고: 1) 마약류와 가상계 약물의 병용투여는 진정, 호흡억제, 혼수상태 및 사망을 초래할 수 있다."
    assert "호흡억제, 혼수상태 및 사망을 초래할 수 있다" in _pick({**BASE, "warning": warning})


def test_what_clinicians_do_after_an_overdose_is_not_told_to_the_family():
    care = "9. 과량투여시의 처치: 1) 환자가 스스로 토하지 않더라도 구토를 유발시켜야 한다. 2) 즉시 위세척을 실시하고 의사의 처치를 받는다."
    text = _pick({**BASE, "general": care})
    assert "구토를 유발" not in text and "위세척" not in text


def _safety_lost_by_length():
    """허가 금기와 조치가 길어서 예전 규칙이 담던 금기가 800자에 다 들어가지 않는 자료."""
    taboo = "1. 다음 환자에는 투여하지 말 것.: 1) 이 약에 과민증 환자 " + " ".join(
        f"{i}) 가상질환{i}로 치료를 받고 있거나 그 병력이 있는 환자" for i in range(2, 20)
    )
    return {**BASE, "contraindication": taboo}


def test_length_grows_only_when_safety_sentences_do_not_fit():
    from app.services.guide import unreviewed_summary as us

    assert len(_pick(BASE)) <= 800
    sections = _safety_lost_by_length()
    old = us.summarize_trace(_src(sections), True).text
    told = re.findall(r"\d+\) 가상질환\d+로 치료를 받고 있거나 그 병력이 있는 환자", old)
    new = _pick(sections, limit=500)
    assert len(new) > 500 and told and all(t in new for t in told)


def test_growing_does_not_take_anything_away():
    from app.services.guide import important_info_selection as iis

    sections = _safety_lost_by_length()
    grown = _pick(sections, limit=500)
    original = iis._extend_for_safety
    iis._extend_for_safety = lambda *a: None
    try:
        short = _pick(sections, limit=500)
    finally:
        iis._extend_for_safety = original
    assert len(short) <= 500
    for part in re.split(r"\s(?=\d+\)\s)", short):
        assert part.split(" 중단 조건:")[0].split(" 보관:")[0] in grown


def _old_told(se, **more):
    """예전 요약문이 알리던 위험이 '중지' 지시 없이 이상반응에만 있는 자료."""
    return {
        **BASE,
        "contraindication": "1. 다음 환자에는 투여하지 말 것.: 1) 이 약 성분에 과민증 환자",
        "side_effects": se,
        **more,
    }


def test_reaction_told_without_a_stop_instruction_is_kept():
    se = "3. 이상반응: 1) 소화기계 : 때때로 구역, 설사가 나타날 수 있다. 2) 과민증 : 발진, 부종이 나타날 수 있다. 3) 보고된 부작용은 다음과 같다: 아나필락시스"
    text = _pick(_old_told(se))
    assert "과민증 : 발진, 부종이 나타날 수 있다" in text and "아나필락시스" in text


def test_risk_of_long_use_is_kept_with_its_condition():
    se = "3. 이상반응: 1) 피부 : 때때로 가려움, 자극감이 나타날 수 있다. 2) 장기 연용 : 3주 이상 투여 시 피부 위축이 나타날 수 있다."
    care = "7. 소아에 대한 투여: 1) 장기투여 시 발육장애가 나타날 수 있다. 2) 기저귀는 밀봉붕대법과 같은 작용을 나타낼 수 있으므로 주의한다."
    text = _pick(_old_told(se, child=care))
    assert "3주 이상 투여 시 피부 위축이 나타날 수 있다" in text
    assert "기저귀는 밀봉붕대법과 같은 작용을" in text


def test_everyday_symptoms_and_study_results_do_not_make_it_longer():
    from app.services.guide import important_info_selection as iis

    assert not iis._reactions("근육통, 요통, 다리경련, 두통, 설사가 나타날 수 있다")
    assert not iis._reactions("호흡기계 : 감기, 콧물")
    assert len(_pick(BASE)) <= 800


def test_risk_already_told_is_not_added_twice():
    text = _pick(BASE)
    assert text.count("쇼크가 나타날 수 있으므로") == 1
