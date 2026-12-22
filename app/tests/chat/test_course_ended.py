"""처방받은 기간이 끝난 약을 지금 먹이는 약처럼 답하지 않도록, 끝난 날을 LLM에 넘기고 안내를 붙이는지. 오늘 날짜 질문에 답하는지."""

import copy

import pytest

from app.dtos.chat import ChatTurn
from app.services.chat.bot import COURSE_ENDED_HEAD, SYSTEM_PROMPT, answer_chat, chat_context, date_reply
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
    assert context["today"] == "2026년 11월 17일 화요일" and context["course_ended_on"] == "2026-11-16"
    assert ask("2026-11-17") == f"{NOTE}\n\n식후에 드려요."


@pytest.mark.parametrize(("today", "nth"), [("2026-11-12", 1), ("2026-11-14", 3), ("2026-11-16", 5)])
def test_ongoing_course_tells_period_without_note(today, nth):
    context = chat_context(GUIDE, rx(today))
    daily, as_needed = context["medications"]
    want = {"first_day": "2026-11-12", "last_day": "2026-11-16", "day_today": f"5일 중 {nth}일째"}
    assert daily["period"] == want and "ended_on" not in daily and "period" not in as_needed
    assert ask(today) == "식후에 드려요."  # 마지막 날까지는 먹이는 중이다


@pytest.mark.parametrize(
    "question",
    [
        "오늘 며칠이야?",
        "오늘 몇월 며칠이에요?",
        "지금 날짜 알려줘",
        "오늘 날짜가 뭐야",
        "오늘 무슨 요일이에요?",
        "오늘 몇일이지",
    ],
)
def test_date_question_is_answered_without_llm(question):
    llm = FakeLLM("무시됨", "out_of_scope")
    out = answer_chat(GUIDE, rx("2026-12-22"), question, call_llm=llm)
    assert out["reply"] == "오늘은 2026년 12월 22일 화요일이에요." and llm.calls == []


@pytest.mark.parametrize(
    "question", ["오늘 며칠째야?", "며칠 먹여요?", "오늘 며칠째 먹이는 거예요?", "며칠이에요?", "오늘 약 먹여야 해요?"]
)
def test_other_day_questions_go_to_llm(question):
    assert date_reply(question, "2026-12-22") is None


def test_llm_gets_today_even_when_course_is_ongoing():
    llm = FakeLLM("3일째예요.", "medication_use")
    answer_chat(GUIDE, rx("2026-11-14"), "오늘 며칠째야?", call_llm=llm)
    assert "2026년 11월 14일 토요일" in llm.calls[0][0][1] and "5일 중 3일째" in llm.calls[0][0][1]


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


@pytest.mark.parametrize("question", ["동전 삼켰어요", "아이가 열이 39도예요"])
def test_note_does_not_come_before_urgent_answer(question):
    # LLM이 응급으로 고르지 않아도, 급할 수 있는 말이면 119 안내보다 앞에 기간 안내가 오지 않는다 (#239 리뷰)
    llm = FakeLLM("지켜봐 주세요.", "home_care")
    out = answer_chat(GUIDE, rx("2026-11-17"), question, call_llm=llm)
    assert COURSE_ENDED_HEAD not in out["reply"] and "119" in out["reply"]
    assert '"server_note"' not in llm.calls[0][0][1]


def test_llm_is_told_that_server_adds_the_note():
    llm = FakeLLM("처방받은 기간에는 식후에 먹이는 약이었어요.", "medication_use")
    answer_chat(GUIDE, rx("2026-11-17"), "세파클러 어떻게 먹여요?", call_llm=llm)
    assert NOTE in llm.calls[0][0][1] and '"server_note"' in llm.calls[0][0][1]
