"""처방받은 기간이 끝난 약을 지금 먹이는 약처럼 답하지 않도록, 끝난 날을 LLM에 넘기고 안내를 붙이는지."""

import copy

import pytest

from app.dtos.chat import ChatTurn
from app.services.chat.bot import COURSE_ENDED_HEAD, SYSTEM_PROMPT, answer_chat, chat_context
from app.tests.chat.test_chat_bot import GUIDE, FakeLLM

# GUIDE: 세파클러 하루 3번 5일(날마다), 세토펜 필요할 때. 11월 12일에 시작하면 마지막 날은 11월 16일
NOTE = "이 처방의 복용·사용 기간은 11월 16일까지였어요. 남은 약을 다시 쓰려면 먼저 의사나 약사에게 확인해 주세요."


def rx(today: str) -> dict[str, str]:
    return {"prescription_date": "2026-11-12", "course_start": "2026-11-12", "today": today}


def ask(today: str, question: str = "세파클러 어떻게 먹여요?", category: str = "medication_use", history=None) -> str:
    out = answer_chat(GUIDE, rx(today), question, history=history, call_llm=FakeLLM("식후에 드려요.", category))
    return out["reply"]


def test_ended_course_is_told_to_llm_and_noted_first():
    context = chat_context(GUIDE, rx("2026-11-17"))
    daily, as_needed = context["medications"]
    assert daily["ended_on"] == "2026-11-16" and "ended_on" not in as_needed
    assert context["today"] == "2026-11-17" and context["course_ended_on"] == "2026-11-16"
    assert ask("2026-11-17") == f"{NOTE}\n\n식후에 드려요."


@pytest.mark.parametrize("today", ["2026-11-12", "2026-11-16"])
def test_ongoing_course_is_unchanged(today):
    # 마지막 날까지는 먹이는 중이다. LLM에 넘기는 내용도 전과 같다
    assert chat_context(GUIDE, rx(today)) == chat_context(GUIDE, {"prescription_date": "2026-11-12"})
    assert ask(today) == "식후에 드려요."


def test_only_some_medicines_ended():
    guide = copy.deepcopy(GUIDE)
    longer = copy.deepcopy(guide["detail"]["medications"][0])
    longer["schedule"]["total_days"] = 10
    guide["detail"]["medications"].append(longer)
    context = chat_context(guide, rx("2026-11-18"))
    assert "ended_on" in context["medications"][0] and "ended_on" not in context["medications"][2]
    assert "course_ended_on" not in context


def test_note_is_said_once_in_a_conversation():
    history = [ChatTurn(role="user", text="보관은요?"), ChatTurn(role="assistant", text=f"{NOTE}\n\n냉장 보관해요.")]
    assert COURSE_ENDED_HEAD not in ask("2026-11-17", history=history)


@pytest.mark.parametrize("category", ["emergency", "small_talk", "out_of_scope"])
def test_note_is_not_added_to_urgent_or_unrelated_answers(category):
    assert COURSE_ENDED_HEAD not in ask("2026-11-17", category=category)


def test_prompt_tells_how_to_answer_about_ended_medicine():
    assert "ended_on이 있으면" in SYSTEM_PROMPT and "남은 약을 다시 먹여도 된다고 하지 말고" in SYSTEM_PROMPT
