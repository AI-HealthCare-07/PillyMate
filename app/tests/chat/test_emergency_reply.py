"""응급 안내 중복 줄이기·과다복용 안내·LLM 실패 시 응급 안내 (12/2 로컬 테스트: 같은 119 문구만 반복되던 문제)."""

from typing import Any

import pytest

from app.dtos.chat import ChatTurn
from app.services.chat.bot import (
    EMERGENCY_REMINDER,
    EMERGENCY_REPLY,
    LLM_FAILED_EMERGENCY_PREFIX,
    MAYBE_EMERGENCY_NOTE,
    OVERDOSE_NOTE,
    OVERDOSE_REMINDER,
    OVERDOSE_REPLY,
    SHORT_EMERGENCY_NOTE,
    answer_chat,
    mentions_overdose,
)
from app.services.guide.llm_client import LLMCallError
from app.tests.chat.test_chat_bot import GUIDE, RX, FakeLLM


def _turns(*pairs: tuple[str, str]) -> list[ChatTurn]:
    return [ChatTurn(role=r, text=t) for r, t in pairs]  # type: ignore[arg-type]


def _failing_llm(system: Any, messages: list[dict[str, Any]]) -> dict[str, Any]:
    raise LLMCallError("LLM 호출 실패: APITimeoutError")


# ---------------------------------------------------------------- 코드가 확실한 응급으로 잡은 경우
def test_certain_overdose_gets_overdose_reply():
    llm = FakeLLM("무시됨", "general")
    out = answer_chat(GUIDE, RX, "약을 실수로 두 번 먹였어요", call_llm=llm)
    assert out == {"reply": OVERDOSE_REPLY, "category": "emergency", "needs_professional": True}
    assert llm.calls == []
    assert OVERDOSE_REPLY.startswith("약을 정해진 양보다") and "약봉투" in OVERDOSE_REPLY and "119" in OVERDOSE_REPLY


def test_certain_non_overdose_gets_general_reply_without_overdose_sentence():
    out = answer_chat(GUIDE, RX, "아이가 숨을 잘 못 쉬어요", call_llm=FakeLLM("무시됨", "general"))
    assert out["reply"] == EMERGENCY_REPLY
    assert "약봉투" not in EMERGENCY_REPLY


def test_certain_again_right_after_same_reply_is_short():
    history = _turns(("user", "아이가 숨을 잘 못 쉬어요"), ("assistant", EMERGENCY_REPLY))
    out = answer_chat(GUIDE, RX, "숨쉬기 힘들어해요", history, call_llm=FakeLLM("무시됨", "general"))
    assert out["reply"] == EMERGENCY_REMINDER and out["category"] == "emergency"


def test_certain_overdose_again_is_short():
    history = _turns(("user", "약을 실수로 두 번 먹였어요"), ("assistant", OVERDOSE_REPLY))
    out = answer_chat(GUIDE, RX, "약을 2배로 먹였어요", history, call_llm=FakeLLM("무시됨", "general"))
    assert out["reply"] == OVERDOSE_REMINDER


def test_different_emergency_after_overdose_gets_full_reply():
    """앞 답이 과다복용 안내였어도, 새로 숨쉬기 응급이면 그 안내를 다 보낸다."""
    history = _turns(("user", "약을 실수로 두 번 먹였어요"), ("assistant", OVERDOSE_REPLY))
    out = answer_chat(GUIDE, RX, "아이가 숨을 잘 못 쉬어요", history, call_llm=FakeLLM("무시됨", "general"))
    assert out["reply"] == EMERGENCY_REPLY


# ---------------------------------------------------------------- LLM이 응급으로 고른 경우 (12/2 스크린샷)
def test_llm_emergency_keeps_answer_and_adds_overdose_note_from_history():
    """'약을 실수로 2번 먹여서 그런가?'처럼 앞 대화와 이어지는 질문에도 답이 나가야 한다."""
    history = _turns(("user", "두드러기가 나는 거 같아"), ("assistant", "다음 약 전에 약사에게 확인해 주세요."))
    answer = "두드러기가 많이 먹은 것 때문인지는 챗봇이 판단할 수 없어요."
    out = answer_chat(GUIDE, RX, "약을 실수로 2번 먹여서 그런가?", history, call_llm=FakeLLM(answer, "emergency"))
    assert out["reply"] == f"{answer}\n\n{OVERDOSE_NOTE}"
    assert out["category"] == "emergency" and out["needs_professional"] is True


def test_followup_after_overdose_reply_is_answered_with_short_reminder():
    """'2번 먹으면 안 되는 약이야?' → 같은 긴 안내 대신 답 + 짧은 한 줄."""
    history = _turns(("user", "약을 실수로 두 번 먹였어요"), ("assistant", OVERDOSE_REPLY))
    answer = "세토펜은 4시간 넘게 띄워야 하는 해열제예요."
    out = answer_chat(GUIDE, RX, "2번 먹으면 안되는 약이야?", history, call_llm=FakeLLM(answer, "emergency"))
    assert out["reply"] == f"{answer}\n\n{OVERDOSE_REMINDER}"
    assert OVERDOSE_REPLY not in out["reply"]


def test_llm_emergency_answer_with_119_gets_no_extra_note():
    answer = "지금 바로 119에 전화해 주세요. 두드러기와 숨쉬기 힘듦은 알레르기 반응일 수 있어요."
    out = answer_chat(GUIDE, RX, "두드러기가 나는 거 같아", call_llm=FakeLLM(answer, "emergency"))
    assert out["reply"] == answer


def test_maybe_after_119_already_told_gets_short_note():
    history = _turns(("user", "아이가 숨을 잘 못 쉬어요"), ("assistant", EMERGENCY_REPLY))
    answer = "열이 날 때는 해열제를 4시간 넘게 띄워 먹여요."
    out = answer_chat(GUIDE, RX, "열이 39도예요", history, call_llm=FakeLLM(answer, "home_care"))
    assert out["reply"] == f"{answer}\n\n{SHORT_EMERGENCY_NOTE}"
    assert MAYBE_EMERGENCY_NOTE not in out["reply"]


def test_normal_followup_after_emergency_gets_no_note():
    history = _turns(("user", "아이가 숨을 잘 못 쉬어요"), ("assistant", EMERGENCY_REPLY))
    out = answer_chat(
        GUIDE, RX, "시럽은 어떻게 보관해요?", history, call_llm=FakeLLM("실온에 보관해요.", "medication_use")
    )
    assert out["reply"] == "실온에 보관해요."


# ---------------------------------------------------------------- LLM이 실패한 경우
def test_llm_failure_on_maybe_question_still_gives_119():
    out = answer_chat(GUIDE, RX, "온몸에 두드러기가 났어요", call_llm=_failing_llm)
    assert out == {
        "reply": f"{LLM_FAILED_EMERGENCY_PREFIX} {MAYBE_EMERGENCY_NOTE}",
        "category": "emergency",
        "needs_professional": True,
    }


def test_llm_failure_on_overdose_question_gives_overdose_note():
    out = answer_chat(GUIDE, RX, "해열제를 두 번 먹였어요", call_llm=_failing_llm)
    assert out["reply"] == f"{LLM_FAILED_EMERGENCY_PREFIX} {OVERDOSE_NOTE}"


def test_llm_failure_on_normal_question_still_raises():
    with pytest.raises(ValueError):
        answer_chat(GUIDE, RX, "시럽은 어떻게 보관해요?", call_llm=_failing_llm)


@pytest.mark.parametrize(
    ("text", "want"),
    [
        ("약을 실수로 두 번 먹였어요", True),
        ("해열제를 두 번 먹였어요", True),
        ("2번 먹여서 그런가?", True),
        ("하루 두 번 먹였는데 열이 안 내려요", False),
        ("시럽은 어떻게 보관해요?", False),
    ],
)
def test_mentions_overdose(text, want):
    assert mentions_overdose(text) is want
