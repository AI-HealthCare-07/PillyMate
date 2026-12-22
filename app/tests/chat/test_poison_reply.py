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
    mentions_poison,
)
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
