"""형제는 배경이고 우리 아이 약을 물은 질문의 답을 버리지 않는다 (평가 사례 oc6)."""

from datetime import date

import pytest

from app.services.chat.bot import answer_chat
from app.services.chat.signs import BASIS_NOTE, OTHER_CHILD_REPLY, Kid, asks_own_medicine, named_child

MINE, OTHER = Kid("김시우", date(2021, 1, 1)), Kid("김하윤", date(2019, 1, 1))
ANSWER = "하루 3번, 8시간 간격으로 먹여요."


def ask(question: str) -> str:
    out = {"answer": ANSWER, "category": "medication_use", "other_child": True}
    child = {"age_text": "5살", "months_today": 60, "named_child": named_child(question, MINE, [OTHER], [OTHER])}
    guide = {"title": "감기", "detail": {"medications": []}}
    rx = {"prescription_date": "2026-12-20"}
    return answer_chat(guide, rx, question, None, lambda *_: out, current_child=child)["reply"]


@pytest.mark.parametrize(
    "question",
    [
        "형이 감기였는데 우리 아이 약은 언제 먹여요?",
        "누나가 장염이었는데 이 아이 약은 하루 몇 번이에요?",
        "누나가 독감이었다가 다 나았는데 우리 애 시럽은 며칠 먹여요?",
        "형한테 옮아서 우리 아이 약은 언제 먹여요?",
        "형이 지난주에 감기였는데 다 나았어요. 우리 아이 약은 언제 먹여요?",
        "형이 감기였는데 우리 아이 약은 언제 주면 돼요?",  # 먹이는 방법을 묻는 말 (#297 리뷰)
        "형이 감기였는데 우리 아이 약은 하루에 몇 번 주면 돼요?",
    ],
)
def test_own_medicine_is_answered_even_if_llm_says_other_child(question: str) -> None:
    reply = ask(question)
    assert ANSWER in reply and BASIS_NOTE in reply
    assert OTHER_CHILD_REPLY not in reply


@pytest.mark.parametrize(
    "question",
    [
        "우리 아이 약을 동생한테 먹여도 돼요?",
        "형 약을 우리 아이한테 먹여도 돼요?",
        "형이 먹던 약인데 우리 아이 약은 언제 먹여요?",  # 누구 약인지 섞였다
        "형 약은 몇 번이고 우리 아이 약은 몇 번이에요?",
        "우리 아이 약은 언제 먹이고 형은 언제 먹여요?",
        "형이 감기인데 우리 아이도 열이 나요. 형은 얼마나 먹여요?",
        "동생은 얼마나 먹여야 해요?",
        "하윤이가 감기였는데 약은 언제 먹여요?",
        # 형이 우리 아이 약을 먹었거나 형에게 주려는 말일 수 있다 (#297 리뷰)
        "형이 아파서 우리 아이 약을 먹였는데 괜찮아요?",
        "형이 기침해서 우리 아이 시럽을 먹였어요",
        "형이 열이 났는데 우리 아이 약을 줬어요",
        "누나가 가려워해요 우리 아이 연고를 발랐는데 괜찮아요?",
        "형이 감기인데 우리 아이 약을 먹은 것 같아요",
        "형이 감기인데 우리 아이 약을 먹고 있어요",
        "형이 열나서 우리 아이 해열제를 먹이려고요",
        # 형제가 지금 아프면 형제에게 먹일 양을 묻는 말일 수 있다 (#297 리뷰)
        "동생이 열나는데 우리 아이 해열제 몇 mL 먹여요?",
        "동생이 열이 났는데 우리 아이 해열제 몇 mL 먹여요?",
        "동생이 어제부터 기침해요. 우리 애 시럽은 며칠 먹여요?",
        "동생이 감기인데 우리 아이 시럽 얼마나 먹여요?",
        "동생이 감기였는데 또 열이 나요. 우리 아이 해열제 몇 mL 먹여요?",
        "형이 독감에 걸렸는데 우리 아이 약은 언제 먹여요?",
        "동생한테 옮겨서 우리 아이 해열제 몇 mL 먹여요?",
        "동생이 옮았는데 우리 아이 해열제 몇 mL 먹여요?",
        "형이 우리 아이 약을 먹었어요",
        # 병은 지난 일로 적었지만 아직 아프다
        "동생이 감기였는데 열이 안 떨어져요. 우리 아이 해열제 몇 mL 먹여요?",
        "동생이 감기였는데 기침이 안 멈춰요. 우리 아이 시럽 얼마나 먹여요?",
        "동생이 감기였는데 열이 38도예요. 우리 아이 해열제 몇 mL 먹여요?",
        "동생이 감기였는데 축 처져요. 우리 아이 약은 언제 먹여요?",
        "형이 감기였는데 우리 아이 약을 주면 괜찮아요?",
        # 이미 준 이야기가 있으면 '주면 돼요?'가 뒤에 와도 막는다
        "동생이 감기였는데 우리 아이 해열제를 몇 번 줬는데 또 주면 돼요?",
        "동생이 감기였는데 우리 아이 해열제를 몇 번 먹였는데 더 주면 돼요?",
        "형이 감기였는데 우리 아이 약을 얼마 전에 먹였는데 또 주면 돼요?",
        "동생이 감기였는데 우리 아이 해열제를 언제 또 주면 돼요?",
        "형이 감기였는데 우리 아이 약은 걔한테 얼마나 먹여요?",
        "동생이 열이 나서 우리 아이 해열제를 주려고요. 몇 mL예요?",
        "동생이 감기였는데 우리 아이 해열제를 주려고요. 몇 mL예요?",
    ],
)
def test_mixed_or_other_child_question_keeps_the_guard(question: str) -> None:
    assert not asks_own_medicine(question)
    assert ANSWER not in ask(question)


def test_urgent_note_about_sibling_is_kept() -> None:
    assert "변에 피가 섞이거나" in ask("형이 변에 피가 섞였는데 우리 아이 약은 언제 먹여요?")
