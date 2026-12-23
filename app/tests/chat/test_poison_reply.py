"""약이 아닌 위험한 것(쥐약·락스·건전지 …)을 먹었다고 할 때 과다복용이 아니라 전용 응급 안내를 주는지."""

import csv
from typing import Any

import pytest

from app.dtos.chat import ChatTurn
from app.services.chat.bot import (
    OVERDOSE_REPLY,
    POISON_NOTE,
    POISON_REMINDER,
    POISON_REPLY,
    answer_chat,
    emergency_level,
)
from app.services.chat.poison import mentions_poison, poison_level
from app.services.drug_lookup import DRUG_DATA_PATH
from app.services.guide.llm_client import LLMCallError
from app.tests.chat.test_chat_bot import GUIDE, RX, FakeLLM


@pytest.mark.parametrize(
    "text",
    [
        "서진이가 쥐약을 실수로 먹었어. 어쩌지?",
        "쥐약먹었어",
        "쥐약을 사탕인 줄 알고 먹었어요",
        "쥐약 먹은거같아",
        "락스도 한사발 했대",
        "락스 마셨어요",
        "락스 마셔버렸어요",
        "아이가 세제를 먹었어요",
        "단추형 건전지 삼킨 것 같아요",
        "자석을 삼켰어요",
        "농약을 마셨어요",
        "동전 전지를 삼켰어요",
        "매니큐어를 먹었어요",
        "치약을 많이 먹었어요",
        "치약 한 통 다 먹었어요",
        "치약을 반 통이나 짜 먹었어요",
        "손소독제를 핥았어요",
        "개미약을 입에 넣었어요",
        "아이가 어제 살충제를 먹었어요",
    ],
)
def test_poison_gets_its_own_fixed_reply(text):
    llm = FakeLLM("무시됨", "emergency")
    out = answer_chat(GUIDE, RX, text, call_llm=llm)
    assert out == {"reply": POISON_REPLY, "category": "emergency", "needs_professional": True}
    assert llm.calls == []


def test_poison_reply_tells_what_to_do():
    assert "119" in POISON_REPLY and "토하게 하지" in POISON_REPLY and "용기" in POISON_REPLY
    assert "약봉투" not in POISON_REPLY and "정해진 양" not in POISON_REPLY


@pytest.mark.parametrize(
    "text",
    [
        "락스로 청소해도 돼요?",
        "세제로 씻은 젖병으로 분유 먹었어요",
        "모기약 바르고 밥 먹었어요",
        "손소독제 쓰고 간식 먹었어요",
        "담배 피우는 옆에서 밥 먹었어요",
        "락스 한 컵 넣고 청소했어요",
        "치약으로 양치하고 약 먹었어요",
        "비누로 손 씻고 밥 먹었어요",
        "장난감 갖고 놀다가 밥 먹었어요",
    ],
)
def test_just_using_it_is_not_poison(text):
    assert emergency_level(text) == "none" and not mentions_poison(text)


@pytest.mark.parametrize(
    "text",
    [
        "락스 먹으면 어떻게 돼요?",
        "쥐약을 먹지는 않았어요",
        "쥐약 안 먹었어요",
        "치약을 조금 삼켰어요",
        "동전 삼켰어요",
        "실리카겔을 먹었어요",
    ],
)
def test_not_sure_goes_to_llm(text):
    assert emergency_level(text) == "maybe" and not mentions_poison(text)


def test_medicine_overdose_keeps_overdose_reply():
    out = answer_chat(GUIDE, RX, "약을 실수로 많이 먹었어요", call_llm=FakeLLM("무시됨", "emergency"))
    assert out["reply"] == OVERDOSE_REPLY


HISTORY = [
    ChatTurn(role="user", text="서진이가 쥐약을 실수로 먹었어. 어쩌지?"),
    ChatTurn(role="assistant", text=POISON_REPLY),
]


def test_second_poison_gets_short_reminder():
    out = answer_chat(GUIDE, RX, "락스도 한사발 했대", history=HISTORY, call_llm=FakeLLM("무시됨", "emergency"))
    assert out["reply"] == POISON_REMINDER


def test_follow_up_question_gets_poison_note_not_overdose():
    out = answer_chat(GUIDE, RX, "물 먹여도 돼?", history=HISTORY, call_llm=FakeLLM("119에 물어보세요.", "home_care"))
    assert out["reply"].endswith(POISON_NOTE) and "약봉투" not in out["reply"]


def test_llm_failure_still_gives_poison_note():
    def fail(system: Any, messages: Any) -> dict[str, Any]:
        raise LLMCallError("실패")

    out = answer_chat(GUIDE, RX, "물 먹여도 돼?", history=HISTORY, call_llm=fail)
    assert POISON_NOTE in out["reply"] and out["category"] == "emergency"


def test_medicine_names_are_not_poison():
    # '둘코락스', '세티리진염산염'처럼 약·성분 이름에 든 글자는 걸리면 안 된다 (허가 품목 전체)
    with DRUG_DATA_PATH.open(encoding="utf-8-sig") as f:
        names = {row[k] for row in csv.DictReader(f) for k in ("ITEM_NAME", "ITEM_INGR_NAME") if row.get(k)}
    assert len(names) > 30_000
    assert [n for n in names if mentions_poison(f"{n} 먹었어요")] == []


# ---- #239 리뷰: 쓰는 말을 하나씩 빼는 대신, 위험한 것과 '먹었' 사이에 다른 먹을 것이 있는지를 본다
@pytest.mark.parametrize(
    "text",
    [
        "건전지를 갖고 놀다가 삼켰어요",
        "자석 가지고 놀다 삼켰어요",
        "쥐약 묻은 음식을 먹었어요",
        "쥐약 먹고 토해요",
        "락스 마시고 배가 아프대요",
        "건전지를 꿀꺽 했어요",
        "담배꽁초를 씹었어요",
        "아이가 소주를 마셨어요",
        "홈키파를 마셨어요",
        "피죤을 마셨어요",
        "욕실락스를 마셨어요",
        "죽으려고 락스 마셨어요",
        "죽고 싶어서 락스를 마셨어요",
        "쥐약을 과자인 줄 알고 먹었어요",
        "락스 섞인 물을 마셨대요",
        "세제 푼 물을 마셨어요",
        "쥐약이랑 물을 마셨어요",
        "락스 먹은 지 한 시간 됐어요",
        "쥐약을 밥에 섞어 먹었어요",
        "건전지로 놀다가 삼켰어요",
        "바닥에 있는 쥐약을 먹었어요",
        "쥐약 약간 먹었어요",
        "치약 한 통 다 먹었어요",
        "샴푸를 많이 마셨어요",
        "락스를 물로 착각하고 마셨어요",
    ],
)
def test_ate_it(text):
    assert poison_level(text) == "certain" and emergency_level(text) == "certain"


@pytest.mark.parametrize(
    "text",
    [
        "무농약 딸기를 먹었어요",
        "아목시클정 먹는중인데 술 마셔도 되요?",
        "저농약 사과 먹었어요",
        "무방부제 빵을 많이 먹었어요",
        "손소독제 하고 간식 먹었어요",
        "상처에 소독약 발랐는데 해열제도 먹였어요",
        "모기약 뿌렸는데 밥 먹었어요",
        "손소독제 했는데 과자 먹었어요",
        "건전지 갈고 나서 약 먹였어요",
        "매니큐어 지우고 밥 먹었어요",
        "방향제 있는 방에서 밥 먹었어요",
        "쥐약은 아니고 감기약 먹었어요",
        "제가 맥주 마셨는데 약 먹여도 돼요?",
        "락스로 청소하고 밥 먹었어요",
        "세제로 씻은 젖병으로 분유 먹었어요",
        "장난감 갖고 놀다가 밥 먹었어요",
        "아빠가 담배 피우고 와서 약 먹였어요",
        "비누로 손 씻고 밥 먹었어요",
    ],
)
def test_ate_something_else(text):
    assert poison_level(text) == "none"


@pytest.mark.parametrize(
    "text",
    [
        "락스 먹으면 어떻게 돼요?",
        "쥐약 안 먹었어요",
        "쥐약을 먹지는 않았어요",
        "동전 삼켰어요",
        "치약을 조금 삼켰어요",
        "실리카겔을 먹었어요",
        "손소독제 썼는데 세파클러 먹였어요",
        "맥주 마셨어요",
        "세제 묻은 손으로 과자 먹었어요",
        "락스 마셔도 돼요?",
        "엄마가 소주를 물인 줄 알고 아이에게 먹였어요",
    ],
)
def test_unsure_is_left_to_llm_with_note(text):
    assert poison_level(text) == "maybe" and emergency_level(text) == "maybe"


def test_used_only_does_not_add_note_to_next_question():
    history = [
        ChatTurn(role="user", text="상처에 소독약 발랐는데 해열제도 먹였어요"),
        ChatTurn(role="assistant", text="네."),
    ]
    out = answer_chat(
        GUIDE, RX, "세파클러는 어떻게 보관해요?", history=history, call_llm=FakeLLM("냉장 보관해요.", "medication_use")
    )
    assert out["reply"] == "냉장 보관해요."


# ---- #239 두 번째 리뷰: '락스 물'의 물은 다른 먹을 것이 아니다. 무엇을 먹었는지 모르겠으면 119 한 줄은 붙인다
@pytest.mark.parametrize(
    "text",
    [
        "락스 물을 마셨어요",
        "제습제 물을 마셨어요",
        "담배꽁초 담긴 물을 마셨어요",
        "락스를 우유병에 담아둔 걸 마셨어요",
        "쥐약 놓은 밥을 먹었어요",
        "락스 물 마셨어요",
        "락스 물을 한 컵 마셨어요",
        "세제 담근 물을 마셨어요",
        "락스를 물처럼 마셨어요",
        "락스를 컵에 덜어 놓은 걸 마셨어요",
        "제습제에 고인 물을 마셨어요",
        "쥐약을 밥에 넣어 먹었어요",
        "아이가 아빠 소주를 마셨어요",
        "3살이 소주 마셨어요",
        "18개월 아기가 맥주를 마셨어요",
        "아이가 아빠가 마시던 맥주를 마셨어요",
        "두 살인데 할아버지 막걸리를 마셨어요",
        "쥐약 넣은 밥을 먹었어요",
    ],
)
def test_poison_in_water_or_food_is_certain(text):
    assert emergency_level(text) == "certain" and poison_level(text) == "certain"


@pytest.mark.parametrize(
    "text",
    [
        "손소독제 하고 물 마셨어요",
        "락스 물 버리고 밥 먹었어요",
        "세제 물에 손 씻고 밥 먹었어요",
        "쥐약 놓은 방에서 밥 먹었어요",
        "모기약 뿌려서 밥은 거실에서 먹었어요",
        "향수 냄새 때문에 밥을 조금 먹었어요",
        "제가 맥주 마셨는데 약 먹여도 돼요?",
        "담배 끊고 약 먹었어요",
        "세제를 통에 담아 두고 밥 먹었어요",
    ],
)
def test_moved_on_to_other_food_is_not_poison(text):
    assert poison_level(text) == "none"


@pytest.mark.parametrize(
    "text",
    [
        "쥐약 남은 밥을 먹었어요",
        "세제 남은 젖병으로 분유 먹었어요",
        "제가 맥주 마시고 아이가 약 먹었어요",
        "서진이가 소주 마셨어요",
        "30살인데 맥주 마셨어요",
    ],
)
def test_unclear_food_still_gets_119_note(text):
    assert poison_level(text) == "maybe"


# ---- #239 세 번째 리뷰: '평소처럼 밥', '담긴 통 치우고 밥', '아이 재우고 맥주'는 위험한 것을 먹은 말이 아니다
@pytest.mark.parametrize(
    "text",
    [
        "손소독제 하고 평소처럼 밥 먹었어요",
        "향수 뿌리고 어제처럼 밥 먹었어요",
        "세제 담긴 통 치우고 밥 먹었어요",
        "모기향 피워 놓은 거 치우고 밥 먹었어요",
        "아이 재우고 맥주 마셨어요",
        "애 재우고 소주 마셨어요",
        "아이가 자는 동안 맥주 마셨어요",
        "아이 아빠가 맥주 마셨는데 약 먹여도 돼요?",
        "3살 아이 재우고 와인을 마셨어요",
        "쥐약 놓은 거 버리고 밥 먹었어요",
    ],
)
def test_other_meal_or_adult_drinking_is_not_poison(text):
    assert poison_level(text) == "none"


@pytest.mark.parametrize(
    "text",
    [
        "아이 아빠 맥주 마셨는데 약 먹여도 돼요?",
        "쥐약 놓은 거 보고 밥 먹었어요",
    ],
)
def test_ambiguous_story_gets_119_note_only(text):
    assert poison_level(text) == "maybe"


@pytest.mark.parametrize(
    "text",
    [
        "락스를 물처럼 마셨어요",
        "쥐약 놓은 밥을 먹었어요",
        "담배꽁초 담긴 물을 마셨어요",
        "쥐약을 섞어서 밥을 먹었어요",
        "쥐약 묻은 줄 모르고 밥을 먹었어요",
        "락스 담긴 컵인지 모르고 물을 마셨어요",
        "아이가 아빠 소주를 마셨어요",
        "아이가 아빠가 마시던 맥주를 마셨어요",
        "아이 재우고 나왔는데 아이가 소주를 마셨어요",
        "아이가 자다가 일어나서 소주를 마셨어요",
        "락스를 음료수처럼 마셨어요",
        "딸이 엄마 와인을 마셨어요",
    ],
)
def test_still_certain_after_narrowing(text):
    assert poison_level(text) == "certain"


# ---- #239 네 번째 리뷰: 빼는 말을 좁힌다. 아이가 마셨을 수 있으면 119 한 줄은 꼭 남긴다
@pytest.mark.parametrize(
    "text",
    [
        "아이 보다가 한눈판 사이에 소주를 마셨어요",
        "아이 재워 놓고 나갔다 왔는데 깨서 맥주를 마셨어요",
        "아이가 잠든 줄 알았는데 맥주를 마셨어요",
        "락스 담긴 대야를 치우려는데 아이가 그 물을 마셨어요",
        "락스 섞은 통을 치우기 전에 아이가 물을 마셨어요",
        "아이 재우고 나왔는데 깨서 맥주를 마셨어요",
        "아이가 자는 줄 알았는데 소주를 마셨어요",
        "아이 아빠가 자는 사이에 소주를 마셨어요",
        "아이 돌보다가 잠깐 못 본 사이 와인을 마셨어요",
        "아이 재우고 있었는데 맥주를 마셨더라고요",
        "아기가 깨서 막걸리를 마셨어요",
        "세제 담긴 통 치우고 왔는데 아이가 물을 마셨어요",
        "락스로 청소하고 그 물을 아이가 마셨어요",
        "락스 담긴 통을 치우는 중에 아이가 물을 마셨어요",
        "아이 엄마가 없는 사이에 맥주를 마셨어요",
        "락스 섞은 물 버리려고 했는데 아이가 마셨어요",
        "쥐약 놓은 밥 치우려는데 강아지 말고 아이가 먹었어요",
        "제습제에 담긴 물을 버리려다 아이가 마셨어요",
        "아이가 일어나서 소주를 마셨어요",
        "아이 재운 사이 맥주를 마셨어요",
        "농약 뿌린 딸기를 먹었어요",
    ],
)
def test_child_may_have_drunk_always_gets_119(text):
    assert poison_level(text) != "none"


@pytest.mark.parametrize(
    "text",
    [
        "아이 재우고 맥주 마셨어요",
        "애 재우고 소주 마셨어요",
        "아이가 자는 동안 맥주 마셨어요",
        "아이 재운 뒤에 와인 마셨어요",
        "아이 아빠가 맥주 마셨는데 약 먹여도 돼요?",
        "세제 담긴 통 치우고 밥 먹었어요",
        "모기향 피워 놓은 거 치웠고 밥 먹었어요",
        "아이 아빠랑 맥주 마셨어요",
    ],
)
def test_adult_drinking_or_other_meal_stays_none(text):
    assert poison_level(text) == "none"
