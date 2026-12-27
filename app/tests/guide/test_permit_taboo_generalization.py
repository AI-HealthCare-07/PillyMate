"""허가 원문 금기 항목이 가이드에서 조용히 빠지던 문제 회귀 테스트. DB·외부 API 없음.

기존 약에 맞춘 규칙이 아니라, 새 성분 약(실험 세트)과 허가 원문 전체에서 빠지던 항목의 꼴을 일반 규칙으로 고쳤다.
1 병 이름 끝말(…감염·…염)  2 나이 + 소아 집단 항목  3 괄호 안 성인 한정어  4 소아 집단만 적힌 항목
5 _condition이 못 바꾼 명사구·금지 문장(원문 그대로)  6 코드 금기 목록을 두 배·건너뛰기 규칙이 지움
7 같은 나이 금기 판단(금지 강도)  8 참고자료에 근거한 LLM 약사 확인 이유
"""

from __future__ import annotations

import re

import pytest

from app.services.guide import combination_notice as cn
from app.services.guide import final_guards as fg
from app.services.guide import llm_answer_fixes as lf
from app.services.guide import service
from app.services.guide import taboo_notice as tn

SIX_YEARS = 72


def _classify(text: str, months: int | None = SIX_YEARS) -> dict:
    return tn.classify(tn.split_items(text)[0], months, [], "정제")


# ------------------------------------------------------------ 1. 병 이름 끝말
@pytest.mark.parametrize(
    ("text", "condition"),
    [
        ("5) 치료되지 않은 기생충 안과 감염", "치료되지 않은 기생충 안과 감염이 있는 경우"),
        ("3) 표재성 단순포진 각막염", "표재성 단순포진 각막염이 있는 경우"),
        ("협착성 심낭염", "협착성 심낭염이 있는 경우"),
    ],
)
def test_disease_name_ending_with_infection_or_itis_is_listed(text, condition):
    assert _classify(text) == {"class": "unknown", "condition": condition, "combination": False}


# ------------------------------------------------------------ 2. 나이 + 소아 집단 항목
@pytest.mark.parametrize(
    ("text", "months", "cls"),
    [
        ("18세 미만의 소아 및 청소년", SIX_YEARS, "applies"),
        ("18세 미만의 소아 및 청소년", 18 * 12, "not_applicable"),
        ("1)6세 이하의 유아", SIX_YEARS, "applies"),
        ("1)6세 이하의 유아", 150, "not_applicable"),
        ("만 6세 미만의 영·유아", 8, "applies"),
        ("만 6세 미만의 영·유아", SIX_YEARS, "not_applicable"),
        ("신생아 및 2세 미만의 영아", SIX_YEARS, "not_applicable"),
    ],
)
def test_age_item_with_child_group_words_uses_child_age(text, months, cls):
    assert _classify(text, months)["class"] == cls


# ------------------------------------------------------------ 3. 괄호 안 성인 한정어
def test_adult_word_inside_parentheses_does_not_drop_item():
    text = "기질적 유문협착 또는 마비성 장폐색증 환자, 위장관폐색증(유문협착, 무이완증) 환자, 장관이완증 환자(고령자나 허약한 환자의)"
    c = _classify(text)
    assert c["class"] == "unknown" and "장관이완증" in c["condition"]
    assert _classify("고령자")["class"] == "out_of_scope"  # 성인 대상 항목은 그대로 뺀다


# ------------------------------------------------------------ 4. 소아 집단만 적힌 항목
@pytest.mark.parametrize(
    ("text", "condition"),
    [
        ("어린이 및 유ㆍ소아(어린이 및 유ㆍ소아에 대한 안전성이 확립되어 있지 않다.)", "어린이 및 유ㆍ소아인 경우"),
        ("영ㆍ유아", "영ㆍ유아인 경우"),
    ],
)
def test_child_group_only_item_is_listed_as_written(text, condition):
    assert _classify(text)["condition"] == condition


# ------------------------------------------------------------ 5. 명사구·금지 문장 (원문 그대로)
@pytest.mark.parametrize(
    ("text", "condition"),
    [
        ("협우각성 녹내장", "협우각성 녹내장"),
        ("최근의 위장관 궤양 병력", "최근의 위장관 궤양 병력"),
        (
            "손상피부 및 점막 (에탄올을 함유하므로 손상피부 및 점막에의 사용에 의해 자극작용을 갖는다.)",
            "손상피부 및 점막",
        ),
        ("장기간 치료가 필요한 소아", "장기간 치료가 필요한 소아"),
        (
            "이 약을 중증 간장애가 있는 환자에게 투여해서는 안된다. 중증 간장애가 있는 환자에서의 연구는 수행되지 않았다.",
            "중증 간장애가 있는 환자인 경우",
        ),
    ],
)
def test_plain_item_is_listed_with_original_words(text, condition):
    c = _classify(text)
    assert (c["class"], c["condition"], c["verbatim"]) == ("unknown", condition, True)


@pytest.mark.parametrize(
    ("text", "condition"),
    [
        ("근래의 장폐색 병력 (직장투여에 한함)", "근래의 장폐색 병력 (직장투여에 한함)"),  # 적용 조건은 남긴다
        ("혼수상태의 환자[혼수상태가 악화될 우려가 있다]", "혼수상태인 경우"),  # 이유 설명은 뺀다
    ],
)
def test_scope_parenthesis_is_kept_and_explanation_is_dropped(text, condition):
    assert _classify(text)["condition"] == condition


@pytest.mark.parametrize(
    ("text", "months", "cls"),
    [
        ("수술이나 약물 투여로 소화관 운동이 저하된 신생아 (직장투여에 한함)", SIX_YEARS, "not_applicable"),
        ("수술이나 약물 투여로 소화관 운동이 저하된 신생아 (직장투여에 한함)", 0, "unknown"),
        ("소아 및 신생아", SIX_YEARS, "unknown"),  # 다른 소아 집단이 함께 있으면 뺀 것으로 보지 않는다
    ],
)
def test_newborn_only_item_is_not_listed_for_older_child(text, months, cls):
    assert _classify(text, months)["class"] == cls


def _taboo_card(monkeypatch, contraindication: str, cautions: list[str]) -> list[str]:
    monkeypatch.setattr(tn, "full_contraindication", lambda med: contraindication)
    out = {"medications": [{"medication_id": 1, "cautions": cautions, "how_to_give": []}]}
    med = {"medication_id": 1, "route": "내복", "dosage_form": "정제"}
    ref = f"{service.UNREVIEWED_HEADER} 투여 금기: {contraindication}"
    lf._fix_taboo(out, {"allergies": []}, SIX_YEARS, {1: med}, [med], {1: ref})
    return out["medications"][0]["cautions"]


def test_llm_child_taboo_sentence_is_kept_next_to_child_group_item(monkeypatch):
    llm = "이 약은 소아·청소년에게 임상 경험이 없어 소아에게 쓰지 않도록 되어 있어요."
    out = _taboo_card(monkeypatch, "1) 이 약에 과민반응의 병력이 있는 환자 2) 소아 및 청소년(임상경험이 없다.)", [llm])
    assert "소아 및 청소년인 경우" in out[0]
    assert any(llm in c for c in out[1:])


def test_same_taboo_repeated_in_permit_is_listed_once(monkeypatch):
    out = _taboo_card(monkeypatch, "1) 악성종양 환자 2) 중증 간장애 환자 3) 악성종양", [])
    assert " ".join(out).count("악성종양") == 1


@pytest.mark.parametrize(
    "text",
    [
        "임부 또는 임신하고 있을 가능성이 있는 여성",  # 성인 대상
        "이 약은 신장으로 배설되므로 신기능이 저하된 환자에게는 신중히 투여한다",  # 서술 문장
    ],
)
def test_unclear_item_is_not_rewritten(text):
    assert _classify(text)["class"] in ("unparsed", "out_of_scope", "co_medication")


@pytest.mark.parametrize(
    ("text", "want"),
    [
        (
            "출혈성 대장염 환자 [장관출혈성대장균(O-157)이나 이질균, 살모넬라, 시겔라, 캄필로박터 등의 위독한 세균성 설사환자의 "
            "증상악화, 치료기간 연장을 초래할 우려가 있다]",
            "출혈성 대장염",
        ),
        (": 이 약 또는 이 약 성분에 과민증 있는 환자", "과민증"),
        (
            "이 약은 천식의 치료로 사용되는 코르티코스테로이드(흡입 또는 전신 치료)의 대체 치료제로 사용되어서는 안된다.",
            "대체 치료제로 사용하는 경우",
        ),
    ],
)
def test_items_that_used_to_be_unreadable_become_conditions(text, want):
    c = _classify(text)
    assert c["class"] == "unknown" and want in c["condition"]


def test_plain_age_item_not_for_this_child_is_not_listed():
    assert _classify("소아 및 12세 미만의 성장 중인 어린이(안전성 미확립)", 150)["class"] == "not_applicable"


# ------------------------------------------------------------ 6. 코드 금기 목록과 두 배·건너뛰기 규칙
def test_code_taboo_list_is_not_removed_by_double_dose_rule():
    taboo = (
        "다음 경우에는 이 약을 먹이지 마세요: 혈청 크레아티닌 수치가 연령에 따른 적절한 정상범위 상한치의 2배를 초과하는 경우, "
        "진행성 악성종양. 아이가 해당하는지 모르면 먹이기 전에 약사에게 확인해 주세요."
    )
    guide = {"medications": [{"medication_id": 1, "cautions": [taboo], "how_to_give": ["물과 함께 먹여요."]}]}
    fg.skip_guard(guide, {1: {"medication_id": 1}})
    assert guide["medications"][0]["cautions"] == [taboo]


def test_llm_double_dose_advice_is_still_removed():
    guide = {
        "medications": [{"medication_id": 1, "cautions": ["잊었으면 다음번에 두 배로 먹여요."], "how_to_give": []}]
    }
    fg.skip_guard(guide, {1: {"medication_id": 1}})
    assert guide["medications"][0]["cautions"] == []


def test_llm_sentence_shaped_like_taboo_list_is_still_checked():
    """코드 금기 목록과 앞머리가 비슷해도 LLM이 쓴 두 배 안내는 지운다 (코드 문장 판별은 taboo_notice.code_taboo_sentences)."""
    llm = "깜빡한 경우에는 이 약을 먹이지 마세요: 다음 시간에 두 배로 먹여요."
    guide = {"medications": [{"medication_id": 1, "cautions": [llm], "how_to_give": []}]}
    fg.skip_guard(guide, {1: {"medication_id": 1}})
    assert guide["medications"][0]["cautions"] == []


# ------------------------------------------------------------ 7. 같은 나이 금기 판단
@pytest.mark.parametrize(
    ("text", "same"),
    [
        ("12세 이하 소아에게는 먹이지 마세요.", True),
        ("12세 이하 소아는 안전성이 확립되지 않아 쓰지 않도록 정해져 있어요.", True),
        ("12세 이하 소아에 대한 안전성이 확립되지 않았어요.", False),  # 약한 말: 금지를 대신하지 못한다
        ("12세 이하 소아는 수술 뒤 숨이 느려지면 바로 진료받으세요.", False),  # 다른 조건·내용
    ],
)
def test_states_same_age_taboo_needs_prohibition_strength(text, same):
    assert service.states_same_age_taboo(text, "12세이하") is same


def _card(**kw):
    return {"medication_id": 1, "cautions": [], "pharmacist_check": {"needed": False, "reason": None}, **kw}


def test_weak_llm_caution_does_not_replace_label_age_taboo():
    taboo = {1: service.LabelAgeTaboo("12세", "허가정보상 12세 이하에게는 먹이지 않는 약이에요.", op="이하")}
    card = _card(cautions=["12세 이하 소아에 대한 안전성이 확립되지 않았어요."])
    out = service.apply_reference_age_taboos({"medications": [card]}, taboo)["medications"][0]
    assert out["cautions"][0] == "허가정보상 12세 이하에게는 먹이지 않는 약이에요."
    assert "허가사항상 12세 이하" in out["pharmacist_check"]["reason"]


def test_weak_llm_reason_gets_label_age_taboo_reason_even_if_caution_forbids():
    taboo = {1: service.LabelAgeTaboo("12세", "허가정보상 12세 이하에게는 먹이지 않는 약이에요.", op="이하")}
    card = _card(
        cautions=["12세 이하 소아에게는 먹이지 않는 약이에요."],
        pharmacist_check={"needed": True, "reason": "12세 이하 소아 안전성이 확립되지 않아 약사에게 확인해 주세요."},
    )
    out = service.apply_reference_age_taboos({"medications": [card]}, taboo)["medications"][0]
    assert "허가사항상 12세 이하 금기예요" in out["pharmacist_check"]["reason"]  # 금기 → 미확립으로 약해지지 않는다


# ------------------------------------------------------------ 8. 참고자료에 근거한 LLM 약사 확인 이유
REF = "[식약처 원문 요약] 투여 금기: 장기간 치료가 필요한 소아. 망막 또는 시각 장애가 우려되는 환자."


def test_llm_reason_grounded_in_reference_is_specific():
    assert lf._reason_in_reference("장기간 치료가 필요한 소아라 처방 기간을 약사에게 확인해 주세요.", REF)
    assert not lf._reason_in_reference("6세 아이에게 먹여도 되는지 약사에게 확인해 주세요.", REF)  # 일반 질문


def test_short_unreviewed_reason_alone_becomes_full_sentence():
    from app.services.guide.unreviewed_drug_reference import UNREVIEWED_REASON

    assert service._long_reason(service.UNREVIEWED_REASON_SHORT) == UNREVIEWED_REASON


def test_two_year_limit_is_not_read_from_twelve_year_sentence():
    assert not service.states_same_age_taboo("12세 미만에게는 먹이지 마세요.", "2세미만")
    assert service.states_same_age_taboo("만 2세 미만에게는 먹이지 마세요.", "2세미만")


def test_indication_heading_is_not_listed_as_taboo():
    """'뇌전증의 치료 시'는 아래 금기가 어느 적응증의 것인지 알리는 제목이다. 금기로 옮기면 치료할 병에 쓰지 말라는 뜻이 된다."""
    reference = "투여 금기: • 뇌전증의 치료 시 1) 임신한 여성은 투여해서는 안 된다. • 모든 적응증 1) 포르피린증 환자"
    items = tn.plan([], reference, 72, [], "정제", True)["items"]
    conditions = [r["condition"] for r in items if r["class"] == "unknown"]
    assert not any("뇌전증" in c for c in conditions)
    assert "포르피린증이 있는 경우" in conditions


# ------------------------------------------------------------ 9. 병용 머리말 아래 번호 항목 (#197 리뷰)
def _classified(text, months=30):
    items = tn.plan([], f"투여 금기: {text}", months, [], "캡슐", True)["items"]
    return [(r["text"], r["class"], r.get("condition"), r.get("combination")) for r in items]


# 플루코나졸 허가 원문(200511060)의 투여 금기: 같은 글이 다른 품목(199700389)에는 '(1)' 대신 '- '로 적혀 있다
NUMBERED_DRUG_LIST = (
    "1. 다음 환자에는 투여하지 말 것: 1) 이 약에 과민반응의 병력이 있는 환자 2) 임부 "
    "3) 다음의 약을 투여받고 있는 환자{colon} (1) 이 약을 1일 당 400 mg 또는 그 이상 용량을 반복 투여 받고 있는 환자에게 "
    "테르페나딘과의 병용 (2) 피모짓, 퀴니딘과의 병용 (3) 에르고타민, 디히드로에르고타민 4) 갈락토오스 불내성 환자"
)


@pytest.mark.parametrize("colon", [":", ""])
def test_drug_names_under_comedication_header_are_listed_as_comedication(colon):
    rows = _classified(NUMBERED_DRUG_LIST.format(colon=colon))
    conditions = [c for _, cls, c, _ in rows if cls == "unknown"]
    assert (
        conditions
        == [
            "이 약에 과민반응의 병력이 있는 경우",
            "이 약을 1일 당 400 mg 또는 그 이상 용량을 반복 투여 받고 있는 환자에게 테르페나딘과 병용하는 경우",  # 조건부 병용 금기 유지
            "피모짓, 퀴니딘과 병용하는 경우",
            "에르고타민, 디히드로에르고타민을 투여받고 있는 경우",  # 예전: '에르고타민, 디히드로에르고타민'만 남아 일반 금기로 보임
            "갈락토오스 불내성이 있는 경우",  # 4)는 3)의 하위가 아니다
        ]
    )
    assert [comb for _, cls, _, comb in rows if cls == "unknown"] == [False, True, True, True, False]


def test_numbered_and_dashed_drug_lists_read_the_same():
    numbered = NUMBERED_DRUG_LIST.format(colon=":")
    dashed = re.sub(r"\(\d\) ", "- ", numbered)
    joined = [", ".join(c for _, cls, c, _ in _classified(t) if cls == "unknown") for t in (numbered, dashed)]
    assert joined[0] == joined[1]


def test_item_without_drug_use_under_comedication_header_is_not_a_disease_taboo():
    """'리튬염'은 '…염'으로 끝나도 병 이름이 아니다. 스스로 병용 조건을 말하는 항목은 그대로 읽는다."""
    text = "1) 다음의 약을 투여받고 있는 환자: (1) 리튬염 (2) MAO 억제제를 투여 중인 환자 (3) 아스피린(고용량) 2) 단순포진 각막염"
    rows = {t.removeprefix("다음의 약을 투여받고 있는 환자: "): (cls, c) for t, cls, c, _ in _classified(text)}
    assert rows["리튬염"] == ("unknown", "리튬염을 투여받고 있는 경우")
    assert rows["MAO 억제제를 투여 중인 환자"] == ("unknown", "MAO 억제제를 투여 중인 경우")
    assert rows["아스피린(고용량)"][0] == "unparsed"
    assert rows["단순포진 각막염"][1] == "단순포진 각막염이 있는 경우"


@pytest.mark.parametrize(
    "text",
    [
        "1) 다음 부위: (1) 눈 및 점막 (2) 무좀, 백선 등 2) 협우각성 녹내장",
        "1) 다음의 약을 투여받고 있는 환자 2) 눈 및 점막 3) 무좀, 백선 등 4) 협우각성 녹내장",  # 하위 항목이 없는 머리말
        "1) 다음의 약을 투여받고 있는 환자: (1) 피모짓 2) 눈 및 점막 3) 무좀, 백선 등 4) 협우각성 녹내장",
    ],
)
def test_plain_items_outside_comedication_list_are_still_listed(text):
    conditions = [c for _, cls, c, _ in _classified(text) if cls == "unknown"]
    assert {"눈 및 점막", "무좀, 백선 등", "협우각성 녹내장"} <= set(conditions)


def test_comedication_notice_still_finds_numbered_items():
    text = NUMBERED_DRUG_LIST.format(colon=":")
    quote, ask, hit = cn.find(text, {"테르페나딘"}, "ORAL")
    assert "400 mg" in quote and ask == cn.ASK_CONDITION and hit == ("테르페나딘",)
    quote, ask, _ = cn.find(text, {"퀴니딘"}, "ORAL")
    assert quote == "피모짓, 퀴니딘과의 병용" and ask == cn.ASK
    quote, ask, _ = cn.find(
        text, {"에르고타민"}, "ORAL"
    )  # 예전: 머리말이 없어 못 찾음. '- '로 적힌 품목(#166)과 같은 안내
    assert quote == "다음의 약을 투여받고 있는 환자: 에르고타민, 디히드로에르고타민" and ask == cn.ASK
    assert cn.find(text, {"갈락토오스"}, "ORAL") is None
