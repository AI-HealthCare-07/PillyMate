"""인사·맞장구·감사에는 문단 검색·LLM 없이 고정 답 (평가 j58~j60, "고마워요")."""

from typing import Any

import pytest

from app.dtos.chat import ChatTurn
from app.services.chat.bot import (
    MAYBE_EMERGENCY_NOTE,
    SMALL_TALK_ACK_REPLY,
    SMALL_TALK_HELLO_REPLY,
    answer_chat,
    small_talk_reply,
)
from app.services.chat.rag import Passage
from app.tests.chat.test_chat_bot import GUIDE, RX, FakeLLM

PASSAGES = [Passage("K1101-16", "kdca", "축농증", "치료", "코 세척은 생리식염수로 하루 1~2번 해요.")]


def no_llm(system: Any, messages: Any) -> dict:
    raise AssertionError("인사·맞장구에는 LLM을 부르지 않아야 한다")


@pytest.mark.parametrize(
    "text",
    [
        "ㅇㅋ",
        "넵 수고하세요",
        "네 감사해요~",
        "고마워요",
        "감사합니다!!",
        "네네 ㅎㅎ",
        "감사해요ㅠㅠ",
        "알겠어요.",
        "OK",
        "안녕히 계세요",
    ],
)
def test_ack_gets_fixed_reply_without_llm_or_passages(text: str) -> None:
    out = answer_chat(GUIDE, RX, text, passages=PASSAGES, call_llm=no_llm)
    assert out == {
        "reply": SMALL_TALK_ACK_REPLY,
        "category": "small_talk",
        "needs_professional": False,
    }  # 인용 문단도 없음


@pytest.mark.parametrize("text", ["안녕하세요", "안녕하세요~ ㅎㅎ", "하이"])
def test_hello_gets_fixed_reply(text: str) -> None:
    assert answer_chat(GUIDE, RX, text, call_llm=no_llm)["reply"] == SMALL_TALK_HELLO_REPLY


def test_ack_after_previous_question_still_skips_search() -> None:
    """검색은 바로 앞 질문을 붙여 찾는다 ("코세척 어케해요 ㅇㅋ") → 맞장구에도 문단이 붙던 문제."""
    history = [ChatTurn(role="user", text="코세척 어케해요"), ChatTurn(role="assistant", text="생리식염수로 해요.")]
    out = answer_chat(GUIDE, RX, "ㅇㅋ", history, passages=PASSAGES, call_llm=no_llm)
    assert out["reply"] == SMALL_TALK_ACK_REPLY and "sources" not in out


@pytest.mark.parametrize(
    "text",
    [
        "네 근데 열이 안 내려요",  # 다른 말이 섞임
        "좋아요?",  # 물음표
        "네 그럼 시럽은 냉장고에 넣어요",
        "감사한데 아직 기침을 해요",
        "",
    ],
)
def test_not_small_talk(text: str) -> None:
    assert small_talk_reply(text) is None


def test_long_text_is_not_small_talk() -> None:
    assert small_talk_reply("네 " * 20) is None


def test_mixed_message_goes_to_llm() -> None:
    llm = FakeLLM("38도가 넘으면 해열제를 먹여요.", "home_care")
    out = answer_chat(GUIDE, RX, "네 근데 열이 안 내려요", call_llm=llm)
    assert len(llm.calls) == 1 and out["category"] == "home_care"


def test_yes_after_bot_question_goes_to_llm() -> None:
    """챗봇이 방금 물어봤으면 "네"는 그 질문의 대답이라 고정 답으로 넘기지 않는다."""
    history = [ChatTurn(role="user", text="열이 나요"), ChatTurn(role="assistant", text="지금 38도가 넘나요?")]
    llm = FakeLLM("그럼 처방된 해열제를 먹여요.", "home_care")
    answer_chat(GUIDE, RX, "네", history, call_llm=llm)
    assert len(llm.calls) == 1


def test_ack_during_overdose_talk_goes_to_llm() -> None:
    history = [
        ChatTurn(role="user", text="실수로 해열제를 두 번 먹였어요"),
        ChatTurn(role="assistant", text="119에 전화해요."),
    ]
    llm = FakeLLM("네, 지금 바로 119나 응급실에 연락해 주세요.", "emergency")
    answer_chat(GUIDE, RX, "네 알겠어요", history, call_llm=llm)
    assert len(llm.calls) == 1


def test_emergency_words_are_never_small_talk() -> None:
    out = answer_chat(GUIDE, RX, "네 근데 숨을 못 쉬어요", call_llm=no_llm)
    assert out["category"] == "emergency"


@pytest.mark.parametrize(
    "last_bot",
    [
        "숨 쉴 때 갈비뼈 사이가 쑥 들어가나요?",
        # 코드가 확인 질문 뒤에 응급 안내를 붙인 경우 (#167 리뷰: 끝만 보면 놓쳐서 "또 물어봐 주세요"로 끝났다)
        f"숨 쉴 때 갈비뼈 사이가 쑥 들어가나요?\n\n{MAYBE_EMERGENCY_NOTE}",
        "열이 38.5도 넘나요? 넘으면 해열제를 먹여도 돼요.",  # 물은 뒤 이어 쓴 문장
        "혹시 귀를 자꾸 만지나요?\n\n챗봇은 진단을 할 수 없어요. 증상이 걱정되면 진료를 받아 주세요.",  # 안전 문구
        "열이 38.5도 넘나요？",  # 전각 물음표
    ],
)
@pytest.mark.parametrize("text", ["네", "응", "예"])
def test_yes_after_bot_question_anywhere_goes_to_llm(last_bot: str, text: str) -> None:
    history = [ChatTurn(role="user", text="아이가 숨이 좀 가빠요"), ChatTurn(role="assistant", text=last_bot)]
    llm = FakeLLM("갈비뼈 사이가 들어가면 숨쉬기 힘든 신호라 바로 진료를 받아 주세요.", "home_care")
    out = answer_chat(GUIDE, RX, text, history, call_llm=llm)
    assert len(llm.calls) == 1 and out["reply"] != SMALL_TALK_ACK_REPLY
