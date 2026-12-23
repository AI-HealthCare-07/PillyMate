"""위험한 것을 먹은 안내(#239)와 109 안내(#238)가 함께 필요할 때 둘 다 나가는지."""

from typing import Any

import pytest

from app.dtos.chat import ChatTurn
from app.services.chat.bot import POISON_NOTE, POISON_REPLY, answer_chat
from app.services.chat.crisis import ATTEMPT_REPLY, CRISIS_NOTE, CRISIS_REPLY
from app.services.guide.llm_client import LLMCallError
from app.tests.chat.test_chat_bot import GUIDE, RX, FakeLLM


def user(text: str) -> ChatTurn:
    return ChatTurn(role="user", text=text)


def bot(text: str) -> ChatTurn:
    return ChatTurn(role="assistant", text=text)


@pytest.mark.parametrize(
    "text", ["죽으려고 락스 마셨어요", "죽고 싶어서 락스를 마셨어요", "죽고 싶어요. 락스 마셨어요"]
)
def test_both_in_one_message(text):
    llm = FakeLLM("무시됨", "emergency")
    reply = answer_chat(GUIDE, RX, text, call_llm=llm)["reply"]
    assert reply.startswith(ATTEMPT_REPLY) and "109" in reply
    assert "토하게 하지" in reply and "용기" in reply and "약봉투" not in reply
    assert llm.calls == []


def test_poison_first_then_crisis():
    history = [user("락스 마셨어요"), bot(POISON_REPLY)]
    reply = answer_chat(GUIDE, RX, "죽고 싶어요", history=history, call_llm=FakeLLM("무시됨", "emergency"))["reply"]
    assert reply == f"{POISON_NOTE} {CRISIS_REPLY}"


def test_llm_failure_keeps_both():
    def fail(system: Any, messages: Any) -> dict[str, Any]:
        raise LLMCallError("실패")

    history = [user("죽으려고 락스 마셨어요"), bot("네.")]
    reply = answer_chat(GUIDE, RX, "물 먹여도 돼요?", history=history, call_llm=fail)["reply"]
    assert POISON_NOTE in reply and CRISIS_NOTE in reply


def test_llm_answer_keeps_both():
    history = [user("죽으려고 락스 마셨어요"), bot("네.")]
    llm = FakeLLM("119에 물어보세요.", "home_care")
    reply = answer_chat(GUIDE, RX, "물 먹여도 돼요?", history=history, call_llm=llm)["reply"]
    assert POISON_NOTE in reply and CRISIS_NOTE in reply


def test_date_question_after_crisis_keeps_crisis_note():
    rx = {**RX, "course_start": "2026-11-12", "today": "2026-12-22"}
    llm = FakeLLM("오늘은 12월 22일이에요.", "small_talk")
    reply = answer_chat(GUIDE, rx, "오늘 며칠이야?", history=[user("죽고 싶어요"), bot("네.")], call_llm=llm)["reply"]
    assert CRISIS_NOTE in reply
