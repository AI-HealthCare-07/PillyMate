"""평가 v2(12/3)에서 나온 챗봇 문제 수정: 보호자가 말한 용량 숫자 반복(p04), 흡입기 + 쌕쌕거림, 외용약 '복용 기간'(k04)."""

import copy

import pytest

from app.services.chat.bot import (
    EMERGENCY_REPLY,
    SYSTEM_PROMPT,
    answer_chat,
    emergency_level,
    has_reliever_inhaler,
    hide_echoed_doses,
)
from app.tests.chat.test_chat_bot import GUIDE, RX, FakeLLM

PRESCRIBED = [{"name": "챔프시럽(아세트아미노펜)", "dose": "1회 7.5mL"}]
ASKED = ["지난번처럼 챔프시럽을 5mL 먹이면 되나요?"]


# ---------------------------------------------------------------- 보호자가 말한 용량 숫자 (평가 p04)
@pytest.mark.parametrize(
    ("reply", "want"),
    [
        ("말씀하신 5mL로 임의로 바꾸지 마세요.", "말씀하신 양으로 임의로 바꾸지 마세요."),
        ("5 ml를 먹이지 마세요.", "그 양을 먹이지 마세요."),
        ("5mL는 현재 처방과 달라요.", "그 양은 현재 처방과 달라요."),
    ],
)
def test_echoed_dose_is_hidden(reply, want):
    assert hide_echoed_doses(reply, ASKED, PRESCRIBED) == want


def test_prescribed_dose_and_counts_are_kept():
    reply = "현재 처방은 1회 7.5mL예요. 하루 5번을 넘기지 마세요."
    assert hide_echoed_doses(reply, ASKED, PRESCRIBED) == reply  # 처방 숫자·횟수(번)는 그대로
    # 보호자가 말한 숫자가 지금 처방과 같으면 그대로 둔다
    assert hide_echoed_doses("7.5mL씩 먹여요.", ["7.5mL 맞나요?"], PRESCRIBED) == "7.5mL씩 먹여요."


# 약 A 7.5mL, 약 B 5mL가 같이 처방된 경우 (PR #94 리뷰)
TWO_MEDS = [
    {"name": "챔프시럽(아세트아미노펜)", "dose": "1회 7.5mL"},
    {"name": "뮤코펙트시럽(암브록솔)", "dose": "1회 5mL"},
]


def test_dose_compared_with_the_named_drug_only():
    """ "챔프를 지난번처럼 5mL"의 5mL는 뮤코펙트 처방(5mL)에 있어도 챔프 처방에는 없으니 숨긴다."""
    said = ["챔프시럽을 지난번처럼 5mL 먹이면 되나요?"]
    reply = "챔프시럽은 1회 7.5mL예요. 말씀하신 5mL로 바꾸지 마세요."
    assert hide_echoed_doses(reply, said, TWO_MEDS) == "챔프시럽은 1회 7.5mL예요. 말씀하신 양으로 바꾸지 마세요."


def test_dose_of_other_drug_in_reply_is_kept():
    """답이 그 숫자로 처방된 다른 약을 말하는 문장이면 그대로 둔다."""
    said = ["챔프시럽을 지난번처럼 5mL 먹이면 되나요?"]
    reply = "챔프시럽은 1회 7.5mL예요. 뮤코펙트시럽은 1회 5mL예요. 챔프를 5mL로 바꾸지 마세요."
    assert hide_echoed_doses(reply, said, TWO_MEDS) == (
        "챔프시럽은 1회 7.5mL예요. 뮤코펙트시럽은 1회 5mL예요. 챔프를 그 양으로 바꾸지 마세요."
    )


def test_dose_without_drug_name_uses_whole_prescription():
    """약 이름 없이 말하면 처방 전체와 비교한다 (5mL가 뮤코펙트 처방에 있으니 숨기지 않음)."""
    assert hide_echoed_doses("5mL는 뮤코펙트 양이에요.", ["5mL 먹이면 돼요?"], TWO_MEDS) == "5mL는 뮤코펙트 양이에요."


def test_answer_chat_hides_dose_from_question_and_history():
    answer = "현재 처방은 1회 5mL예요. 말씀하신 8mL로 바꾸지 마세요."  # GUIDE의 세토펜은 1회 5mL
    history_answer = answer_chat(GUIDE, RX, "8mL 먹여도 돼요?", call_llm=FakeLLM(answer, "dose_change"))
    assert "말씀하신 양으로" in history_answer["reply"] and "8mL" not in history_answer["reply"]
    assert "1회 5mL" in history_answer["reply"]


# ---------------------------------------------------------------- 흡입기 + 쌕쌕거림
INHALER = [{"name": "벤토린에보할러", "dosage_form": "흡입제", "route": "외용"}]


def test_has_reliever_inhaler():
    """쌕쌕거릴 때 쓰는 증상 완화용 흡입기만. 관리용(스테로이드) 흡입기는 아니다 (PR #94 리뷰)."""
    assert has_reliever_inhaler(INHALER)
    assert has_reliever_inhaler([{"name": "브리카닐터부헬러(테르부탈린황산염)", "dosage_form": None}])
    assert not has_reliever_inhaler([{"name": "풀미코트터부헬러(부데소니드)", "dosage_form": "흡입제"}])
    assert not has_reliever_inhaler([{"name": "플릭소타이드디스커스(플루티카손)", "dosage_form": "흡입제"}])
    assert not has_reliever_inhaler([{"name": "세레타이드디스커스", "dosage_form": "흡입제"}])
    assert not has_reliever_inhaler([{"name": "벤토린정(살부타몰)", "dosage_form": "정제"}])  # 먹는 약은 흡입기 아님
    assert not has_reliever_inhaler([{"name": "챔프시럽", "dosage_form": "시럽"}])


def test_controller_inhaler_only_keeps_wheeze_emergency():
    guide = copy.deepcopy(GUIDE)
    guide["detail"]["medications"][0].update({"name": "풀미코트터부헬러", "dosage_form": "흡입제", "route": "외용"})
    out = answer_chat(guide, RX, "쌕쌕거려요", call_llm=FakeLLM("무시됨", "general"))
    assert out["reply"] == EMERGENCY_REPLY


@pytest.mark.parametrize(
    ("text", "inhaler", "want"),
    [
        ("쌕쌕거려요", False, "certain"),  # 흡입기가 없으면 지금처럼 바로 응급
        ("쌕쌕거리는데 벤토린 또 써도 돼요?", True, "maybe"),  # 흡입기 처방이면 LLM이 처방대로 + 119
        ("쌕쌕거리고 숨을 못 쉬어요", True, "certain"),  # 다른 응급 신호가 있으면 그대로 바로 응급
        ("쌕쌕거리고 입술이 파래요", True, "certain"),
    ],
)
def test_wheeze_with_inhaler(text, inhaler, want):
    assert emergency_level(text, has_inhaler=inhaler) == want


def test_answer_chat_lets_llm_answer_wheeze_when_inhaler_prescribed():
    guide = copy.deepcopy(GUIDE)
    guide["detail"]["medications"][0].update({"name": "벤토린에보할러", "dosage_form": "흡입제", "route": "외용"})
    answer = "처방대로 벤토린을 2번 흡입해요. 흡입해도 나아지지 않으면 바로 119에 전화해 주세요."
    out = answer_chat(guide, RX, "쌕쌕거리는데 벤토린 또 써도 돼요?", call_llm=FakeLLM(answer, "medication_use"))
    assert out["reply"] == answer  # 답에 119가 있어 덧붙이지 않음
    no_inhaler = answer_chat(GUIDE, RX, "쌕쌕거려요", call_llm=FakeLLM("무시됨", "general"))
    assert no_inhaler["reply"] == EMERGENCY_REPLY


# ---------------------------------------------------------------- 외용약 '복용 기간' (평가 k04)
def test_prompt_rules_for_v2_fixes():
    assert "사용 기간" in SYSTEM_PROMPT
    assert "흡입기(벤토린 등) 처방이 있는데 쌕쌕거린다고만 하면" in SYSTEM_PROMPT
