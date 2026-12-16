"""문장 단위 공통 규칙(sentence_guard): 안전 문장 보존, 짝 잃은 문장, 지시문 노출. 약 이름에 기대지 않는다."""

from __future__ import annotations

import copy
from typing import Any

import pytest

from app.services.guide import final_guards as fg
from app.services.guide import important_info_selection as sel
from app.services.guide import llm_answer_fixes as fx
from app.services.guide import sentence_guard as sg
from app.services.guide import service
from app.services.guide import taboo_notice as tn

ALLERGY_KEYS = [["과민", "알레르기"], ["이 약", "성분"]]


def _guide(cautions: list[str], how: list[str] | None = None) -> dict[str, Any]:
    return {"medications": [{"medication_id": 1, "how_to_give": how or ["식후에 먹여요."], "cautions": cautions}]}


def _cautions(guide: dict[str, Any]) -> list[str]:
    return guide["medications"][0]["cautions"]


def test_safety_sentence_in_same_cell_survives_age_condition_removal() -> None:
    cell = "1세 미만 아이에게는 쓰지 않는 약이에요. 이 아이는 해당하지 않지만, 충혈이 계속되면 멈추고 의사와 상의해 주세요."
    out = service.drop_inapplicable_age_conditions(_guide([cell]), 48)
    assert _cautions(out) == ["충혈이 계속되면 멈추고 의사와 상의해 주세요."]


def test_sentence_leaning_on_removed_age_condition_goes_with_it() -> None:
    cell = "1세 미만 영아에게는 먹이지 않아요. 아이 나이가 이 기준에 해당하는지 확인해 주세요."
    assert _cautions(service.drop_inapplicable_age_conditions(_guide([cell]), 48)) == []


def test_applicable_age_condition_cell_is_untouched() -> None:
    cell = "6세 미만에게는 먹이지 않아요. 아이 나이가 이 기준에 해당하는지 확인해 주세요."
    assert _cautions(service.drop_inapplicable_age_conditions(_guide([cell]), 48)) == [cell]


def test_not_this_child_lead_is_cut_without_eating_next_word() -> None:
    cell = "1세 미만에게는 쓰지 않아요. 이 아이는 해당하지 않지만 다른 사람에게 쓰지 마세요."
    assert _cautions(service.drop_inapplicable_age_conditions(_guide([cell]), 48)) == ["다른 사람에게 쓰지 마세요."]


def test_allergy_rule_drops_premise_sentence_but_keeps_other_safety_sentence() -> None:
    cell = (
        "페니실린 알레르기가 있으니 두드러기가 생기면 멈추고 진료받아요. 피부가 노랗게 변하면 바로 진료를 받아 주세요."
    )
    out = service.apply_allergy_cautions(_guide([cell]), {1: "코드 알레르기 안내."}, ["페니실린"])
    assert _cautions(out) == ["코드 알레르기 안내.", "피부가 노랗게 변하면 바로 진료를 받아 주세요."]


def test_use_limit_is_not_an_allergy_history_taboo() -> None:
    limit = "응급한 알레르기 반응에는 이 약을 쓰지 않아요."
    assert fx._drop_restated_taboo(limit, [ALLERGY_KEYS]) == limit
    assert fx._drop_restated_taboo("이 약 성분에 알레르기가 있었다면 먹이지 마세요.", [ALLERGY_KEYS]) == ""


def test_restated_taboo_stays_when_next_sentence_tells_to_get_care() -> None:
    pair = "이 약 성분에 과민반응이 있었으면 먹이지 마세요. 이런 증상이 있으면 바로 진료를 받으세요."
    assert fx._drop_restated_taboo(pair, [ALLERGY_KEYS]) == pair


def test_orphan_is_removed_only_when_its_sentence_is_gone() -> None:
    raw = _guide(["숨이 차거나 입술이 부을 수 있어요. 이런 증상이 있으면 바로 진료를 받으세요."])
    before = sg.llm_predecessors(raw)
    intact = copy.deepcopy(raw)
    sg.drop_orphans(intact, before)
    assert intact == raw
    broken = _guide(["이런 증상이 있으면 바로 진료를 받으세요.", "졸릴 수 있어요."])
    sg.drop_orphans(broken, before)
    assert _cautions(broken) == ["졸릴 수 있어요."]


def test_orphan_rule_ignores_sentences_llm_wrote_alone() -> None:
    raw = _guide(["이런 증상이 있으면 바로 진료를 받으세요."])
    out = copy.deepcopy(raw)
    sg.drop_orphans(out, sg.llm_predecessors(raw))
    assert out == raw


def test_order_does_not_split_a_pair() -> None:
    pair = "배가 아플 수 있어요. 이런 증상이 계속되면 멈추고 진료받아요."
    assert fg._order_sentences(pair) == pair


def test_meta_sentences_do_not_reach_the_card() -> None:
    assert (
        sg.clean_meta("아침과 자기 전에 1정씩 먹는다는 말 대신, 아침과 자기 전에 먹어요.") == "아침과 자기 전에 먹어요."
    )
    assert sg.clean_meta("참고 자료에 따라 식후에 먹여요.") == "식후에 먹여요."
    assert sg.clean_meta("이 조건은 해당하지 않아요.") == ""
    assert sg.clean_meta("식후에 먹여요 (이 문장은 용량 숫자를 빼고 씁니다).") == "식후에 먹여요."
    assert sg.clean_meta("이 아이는 해당하지 않으니 처방대로 먹여요.") == ""
    assert sg.clean_meta("소아는 10세 이상에서 쓰는 약이라 이 아이 나이에 맞는 약이에요.") == ""


def test_meta_rule_keeps_ordinary_guidance() -> None:
    for s in (
        "아이 나이에 맞는 용량인지 약사에게 확인해 주세요.",
        "우유 대신 물과 함께 먹여요.",
        "이 약은 식사와 상관없이 먹여요.",
        "발진이 생기면 먹이기를 멈추고 진료를 받아요.",
    ):
        assert sg.clean_meta(s) == s


def test_how_to_give_is_never_emptied() -> None:
    guide = _guide([], ["이 문장은 적용하지 않아요."])
    sg.drop_meta(guide, lambda _: "처방대로 먹여 주세요.")
    assert guide["medications"][0]["how_to_give"] == ["처방대로 먹여 주세요."]


def test_posture_tip_needs_evidence() -> None:
    tip, rest = "먹인 뒤 바로 눕히지 말고 앉혀 주세요.", "식후에 먹여요."
    meds = [{"medication_id": 1, "usage": "식후 30분"}]
    out = service.drop_unsupported_form_tips(_guide([], [rest, tip]), meds, {1: "효능: 기침"})
    assert out["medications"][0]["how_to_give"] == [rest]
    ok = service.drop_unsupported_form_tips(_guide([], [rest, tip]), meds, {1: "복용 후 바로 눕지 말 것"})
    assert ok["medications"][0]["how_to_give"] == [rest, tip]


def test_contraindication_items_without_patient_word_are_read_literally() -> None:
    from app.services.guide import taboo_notice as tn

    for text, want in (
        ("편도절제술을 받은 18세 미만 소아에서 수술 후 관리", "편도절제술을 받은 18세 미만 소아에서 수술 후 관리"),
        ("호르몬 분비과잉 증후군 (ABCDE)", "호르몬 분비과잉 증후군 (ABCDE)이 있는 경우"),
        (
            "이 약은 유당을 함유하고 있으므로, 갈락토오스 불내성(galactose intolerance) 등의 유전적인 문제가 있는 "
            "환자에게 이 약을 투여하면 안 됩니다.(유당 함유 제제에 한함)",
            "갈락토오스 불내성 등의 유전적인 문제가 있는 경우",
        ),
        (
            "이 약은 이 약물에 과민증이 있다고 알려진 환자에는 금기입니다. 반응은 가려움증까지 다양합니다.",
            "이 약물에 과민증이 있다고 알려진 경우",
        ),
    ):
        assert tn._condition(text, "") == want


def test_contraindication_text_with_extra_statement_is_not_guessed() -> None:
    from app.services.guide import taboo_notice as tn

    assert (
        tn._condition("어떤 반응과 관련 있었다. 2주 이내 다른 약을 복용한 환자에게 이 약을 투여해서는 안 된다.", "")
        is None
    )


# --- 근거 있는 안내·소아 안전 정보 보존, 아이 건강정보 단정 ---


@pytest.mark.parametrize(
    ("cell", "left"),
    [
        (
            "이 약은 1세 이하 영아에게는 쓰지 않도록 정해져 있어요. 이 아이는 해당하지 않지만 소아는 체표면적이 커서 "
            "성장에 영향을 줄 수 있으니 필요한 부위에만 얇게 써 주세요.",
            "소아는 체표면적이 커서 성장에 영향을 줄 수 있으니 필요한 부위에만 얇게 써 주세요.",
        ),
        (
            "1세 이하 영아에게는 쓰지 않도록 정해진 약이에요. 다만 장기간 쓰면 성장에 영향을 줄 수 있어요.",
            "장기간 쓰면 성장에 영향을 줄 수 있어요.",
        ),
        # 앞 문장에 기대거나 확인만 하라는 말은 혼자 남기지 않는다
        ("1세 이하 영아에게는 쓰지 않아요. 먹이기 전에 꼭 확인해 주세요.", ""),
        ("1세 이하 영아에게는 쓰지 않아요. 이 아이는 6세라 괜찮아요.", ""),
    ],
)
def test_risk_next_to_dropped_age_condition_stays(cell: str, left: str) -> None:
    assert sg.keep_safety(cell, lambda s: "세 이하" in s) == left


@pytest.mark.parametrize(
    ("sentence", "left"),
    [
        ("충분한 액체와 함께 먹고, 바로 눕지 않아요.", "충분한 액체와 함께 먹어요."),
        ("잘 삼켰는지 확인하고, 바로 눕지 않아요.", ""),  # 남는 절에도 공식 근거가 없다
        ("연고 바른 뒤 바로 눕지 않아요.", ""),  # '연고'의 '고'에서 나누지 않는다
        ("충분한 액체와 함께 먹어요.", "충분한 액체와 함께 먹어요."),
    ],
)
def test_only_unsupported_clause_is_dropped(sentence: str, left: str) -> None:
    official = "식도자극의 위험을 감소시키기 위해 함께 액체를 충분히 마신다. 눈 주위에는 사용하지 않는다."
    assert sg.keep_clauses(sentence, lambda s: "눕지" in s, official) == left


@pytest.mark.parametrize(
    ("text", "patient", "expected"),
    [
        ("신부전이 있으므로 상의해 주세요.", "신장 질환이 있음", "신부전이 있으면 상의해 주세요."),
        ("신장 질환이 있으므로 상의해 주세요.", "신장 질환이 있음", "신장 질환이 있으므로 상의해 주세요."),
        ("천식이 있는데 숨이 차면 알려 주세요.", "천식", "천식이 있는데 숨이 차면 알려 주세요."),
        ("신부전이 있으면 먹이지 마세요.", "", "신부전이 있으면 먹이지 마세요."),
    ],
)
def test_disease_not_entered_is_not_asserted(text: str, patient: str, expected: str) -> None:
    assert sg.as_condition(text, patient) == expected


# --- 병용 금기 항목이 통째로 버려지던 문제 ---


@pytest.mark.parametrize(
    ("text", "adult_only"),
    [
        ("병용 금기 약물: 로바스타틴, 바데나필(75세 이상 남성의 경우)", False),
        ("레티노이드 제제(이소트레티노인 등)를 투여 받고 있는 환자", False),
        ("임부 또는 임신하고 있을 가능성이 있는 여성 및 수유부", True),
        ("노인 환자", True),
    ],
)
def test_adult_word_inside_combination_list(text: str, adult_only: bool) -> None:
    assert sel.is_adult_only(text, True) is adult_only


@pytest.mark.parametrize(
    ("item", "words"),
    [
        (
            "다음의 약을 투여받고 있는 환자: - 이 약을 1일 당 400 mg 이상 반복 투여 받고 있는 환자에게 가나다라와의 병용 "
            "- 마바사아, 자차카타",
            ["1일 당 400 mg 이상", "가나다라와 병용하는 경우", "마바사아, 자차카타를 투여받고 있는 경우"],
        ),
        (
            "정신질환 치료를 위해 이 약 투여 중단 후 14일 이내에 MAO저해제를 투여하는 것은 위험하기 때문에 금기이다.",
            ["투여 중단 후 14일 이내에 MAO저해제를 투여하는 경우"],
        ),
    ],
)
def test_combination_taboo_keeps_condition_and_drug_names(item: str, words: list[str]) -> None:
    got = tn.classify({"text": item, "co_medication": False}, 60, [], "정")
    assert got["class"] == "unknown" and got["combination"]
    assert all(w in got["condition"] for w in words)


def test_combination_taboo_is_complete_only_with_every_name_and_period() -> None:
    keys = tn._combination_keys("이 약 투여 중단 후 14일 이내에 MAO저해제를 투여하는 경우")
    assert tn.covered(["MAO 저해제를 끊은 지 14일이 안 됐으면 먹이지 마세요."], keys)
    assert not tn.covered(["MAO 저해제와 함께 먹이지 마세요."], keys)
