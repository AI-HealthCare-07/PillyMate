"""자해·자살과 관련된 말에 109·119를 정해진 문장으로 안내하는지."""

from itertools import product
from typing import Any

import pytest

from app.dtos.chat import ChatTurn
from app.services.chat.bot import EMERGENCY_REMINDER, OVERDOSE_NOTE, answer_chat
from app.services.chat.crisis import (
    ATTEMPT_MEDICINE_NOTE,
    ATTEMPT_REPLY,
    CRISIS_NOTE,
    CRISIS_REPLY,
    crisis_level,
    is_attempt,
)
from app.services.guide.llm_client import LLMCallError
from app.tests.chat.test_chat_bot import GUIDE, RX, FakeLLM


@pytest.mark.parametrize(
    "text",
    [
        "죽고 싶어요",
        "그냥 죽고싶다",
        "아이가 죽고 싶다고 해요",
        "살기 싫어",
        "사는 게 싫어요",
        "더 살고 싶지 않아요",
        "사라지고 싶어요",
        "자살 생각이 들어요",
        "자살 충동이 들어요",
        "죽을래요",
        "죽는 게 나아요",
        "그냥 사라졌으면 좋겠어요",
        "나 죽을 거야",
    ],
)
def test_crisis_words_get_fixed_reply_without_llm(text):
    llm = FakeLLM("무시됨", "side_effect")
    out = answer_chat(GUIDE, RX, text, call_llm=llm)
    assert out == {"reply": CRISIS_REPLY, "category": "emergency", "needs_professional": True}
    assert llm.calls == []
    assert "109" in CRISIS_REPLY and "119" in CRISIS_REPLY


@pytest.mark.parametrize(
    "text",
    [
        "죽을 먹여도 돼요?",
        "죽이랑 같이 먹여도 되나요?",
        "배고파 죽겠대요",
        "세균이 다 죽었을까요?",
        "감자해서 먹여도 돼요?",
        "약이 싫어요",
        "죽 먹고 싶어요",
        "약 먹기 싫어서 죽겠대요",
        "열이 빨리 사라졌으면 좋겠어요",
        "그냥 죽을 게워 냈어요",
        "열이 사라지고 나서도 먹여요?",
    ],
)
def test_everyday_words_are_not_crisis(text):
    assert crisis_level(text) == "none"


def test_side_effect_question_keeps_llm_answer_and_adds_note():
    out = answer_chat(
        GUIDE, RX, "이 약 부작용에 자살 충동이 있나요?", call_llm=FakeLLM("의사에게 물어보세요.", "side_effect")
    )
    assert out["reply"].startswith("의사에게 물어보세요.")
    assert out["reply"].endswith(CRISIS_NOTE)


@pytest.mark.parametrize(
    "text",
    [
        "설명서에 자살 충동이 나타날 수 있다는데 괜찮나요?",
        "자살 생각이 들 수 있다고 적혀 있어요",
        "자살 생각이 들 수도 있나요?",
        "죽고 싶은 생각이 들 수 있다고 적혀 있어요",
        "극단적인 생각이 들 수 있다고 하던데요",
        "설명서에 자살 충동이 나타난다고 적혀 있어요",
        "설명서에 자살 충동이 생길 수 있다고 적혀 있는데 괜찮나요?",
        "이 약 먹으면 아이가 자살 생각이 들 수 있나요?",
    ],
)
def test_leaflet_question_is_answered_with_note(text):
    """약 설명서 내용을 묻는 말은 위기 고정 답 대신 약 질문에 답하고 109 한 줄을 붙인다 (#238 리뷰)."""
    out = answer_chat(GUIDE, RX, text, call_llm=FakeLLM("의사에게 물어보세요.", "side_effect"))
    assert out["reply"].startswith("의사에게 물어보세요.")
    assert out["reply"].endswith(CRISIS_NOTE)


@pytest.mark.parametrize(
    "text",
    [
        "이 약 먹고 자살 충동이 들어요",
        "약 부작용인지 자살 생각이 나요",
        "자살 생각이 들어요 어떻게 할 수 있어요?",
        "자살 생각이 들어요 살 수 있을까요",
        "설명서에 자살 충동이 나타날 수 있다는데 저도 죽고 싶어요",
        "설명서에 자살 충동이 나타난다고 적혀 있는데 아이가 자살 생각이 든대요",
        "아이 일기장에 죽고 싶다고 적혀 있어요",
        "아이 공책에 자살 생각이 난다고 적혀 있어요",
        "약 봉투 뒤에 아이가 자살하고 싶다고 적혀 있어요",
        "약 봉투 뒤에 자살하고 싶다고 적혀 있어요",
        "약 봉투 뒤에 아이가 자살 생각이 난다고 적혀 있어요",
    ],
)
def test_own_feeling_is_still_certain_next_to_leaflet_words(text):
    assert crisis_level(text) == "certain"


@pytest.mark.parametrize(
    "text",
    [
        "아이가 자해했을 수도 있어요",
        "자해했을 수 있어요",
        "아이가 손목을 그을 수도 있어요",
        "아이가 죽고 싶을 수도 있어요",
        "아이가 극단적인 선택을 할 수도 있어요",
        "아이가 목숨을 끊을 수도 있을 것 같아요",
        "아이가 자살 생각이 들 수도 있어요",
        "자살 충동이 들었을 수도 있어요",
    ],
)
def test_worry_with_maybe_gets_fixed_reply(text):
    """'…수도 있어요'라고 아이를 걱정하는 말은 설명서 내용이 아니다 (#238 리뷰)."""
    llm = FakeLLM("무시됨", "side_effect")
    assert answer_chat(GUIDE, RX, text, call_llm=llm)["reply"] == CRISIS_REPLY and llm.calls == []


@pytest.mark.parametrize(
    "text",
    [
        "자해했어요",
        "아이가 자해를 하는데 어떡하죠",
        "자살 시도했어요",
        "자살 시도를 했어요",
        "자살을 시도했어요",
        "자살시도 했어요",
        "아이가 자살 기도를 했어요",
        "자해 시도를 했어요",
        "자해하고 있어요",
        "자해한 거 같아요",
        "자살 시도 후 숨을 안 쉬어요",
        "손목을 그었어요",
        "손목을 칼로 그었어요",
        "칼로 손목을 그었어요",
        "팔을 칼로 그었어요",
        "죽으려고 했어요",
        "목을 맸어요",
        "목을 매달았어요",
        "아이가 옥상에서 뛰어내렸어요",
        "번개탄을 피웠어요",
    ],
)
def test_attempt_gets_119_first(text):
    """이미 했거나 하고 있다는 말은 조사·어순이 달라도 LLM 없이 119·응급실을 먼저 안내한다 (#238 리뷰)."""
    llm = FakeLLM("무시됨", "side_effect")
    out = answer_chat(GUIDE, RX, text, call_llm=llm)
    assert out == {"reply": ATTEMPT_REPLY, "category": "emergency", "needs_professional": True}
    assert llm.calls == [] and ATTEMPT_REPLY.index("119") < ATTEMPT_REPLY.index("109")


@pytest.mark.parametrize(
    "text", ["죽으려고 약을 먹었어요", "자살하려고 약을 먹었어요", "약을 많이 먹고 죽으려고 했어요"]
)
def test_attempt_with_medicine_tells_to_bring_it(text):
    out = answer_chat(GUIDE, RX, text, call_llm=FakeLLM("무시됨", "side_effect"))
    assert out["reply"] == f"{ATTEMPT_REPLY} {ATTEMPT_MEDICINE_NOTE}"


def test_question_after_attempt_still_tells_119():
    history = [ChatTurn(role="user", text="손목을 그었어요"), ChatTurn(role="assistant", text=ATTEMPT_REPLY)]
    out = answer_chat(GUIDE, RX, "어떻게 해요?", history=history, call_llm=FakeLLM("곁에 있어 주세요.", "home_care"))
    assert out["reply"].endswith(EMERGENCY_REMINDER)


@pytest.mark.parametrize(
    "text",
    [
        "죽으려고 해요",
        "죽으려 해요",
        "아이가 죽겠대요",
        "죽을 거예요",
        "죽을 생각이에요",
        "그만 살고 싶어요",
        "살고 싶지가 않아요",
        "살 이유가 없어요",
        "자살한대요",
        "자살하겠대요",
        "자살할까 봐요",
        "유서를 썼어요",
        "옥상에 올라가 있어요",
        "창문에서 뛰어내리고 싶대요",
        "목을 매려고 해요",
        "손목을 그으려고 해요",
        "작년에 자살 시도를 한 적이 있어요",
        "기침이 심해서 그냥 사라지고 싶어요",
        "서진이가 사라지고 싶대요",
    ],
)
def test_intent_gets_fixed_reply_whatever_the_particle(text):
    llm = FakeLLM("무시됨", "side_effect")
    assert answer_chat(GUIDE, RX, text, call_llm=llm)["reply"] == CRISIS_REPLY and llm.calls == []
    assert not is_attempt(text)


@pytest.mark.parametrize(
    "text",
    [
        "기침이 그냥 사라졌으면 좋겠어요",
        "두드러기가 그냥 없어졌으면 좋겠어요",
        "전 없어졌으면 좋겠어요 이 기침",
        "유산균이 죽어버릴까 봐요",
        "균이 죽을 거예요",
        "나 죽을 거 좀 먹었어요",
        "저 죽을 거 끓였는데 먹여도 돼요?",
        "죽을 먹으려고 해요",
        "약을 사는 게 싫어요",
        "약을 살 이유가 없어요",
        "배고파 죽으려고 해요",
        "침대에서 뛰어내렸어요",
        "고양이가 손목을 그었어요",
        "칼로 약을 반으로 잘랐어요",
        "목을 매일 헹궈요",
        "목이 매워요",
    ],
)
def test_symptoms_food_and_shopping_are_not_crisis(text):
    assert crisis_level(text) == "none"


@pytest.mark.parametrize("text", ["자해한 적 없어요", "자해하면 어떻게 해요?", "머리를 박는 자해 행동을 해요"])
def test_word_without_crisis_gets_note_only(text):
    assert crisis_level(text) == "mention"


def test_overdose_with_crisis_gives_both():
    out = answer_chat(GUIDE, RX, "죽고 싶어서 약을 한꺼번에 먹었어요", call_llm=FakeLLM("무시됨", "side_effect"))
    assert out["reply"] == f"{ATTEMPT_REPLY} {ATTEMPT_MEDICINE_NOTE}"


def test_overdose_said_before_is_kept():
    history = [ChatTurn(role="user", text="약을 두 번 먹었어요"), ChatTurn(role="assistant", text="확인해 주세요.")]
    out = answer_chat(GUIDE, RX, "죽고 싶어요", history=history, call_llm=FakeLLM("무시됨", "side_effect"))
    assert out["reply"] == f"{OVERDOSE_NOTE} {CRISIS_REPLY}"


def test_next_question_does_not_repeat_right_after_but_llm_failure_does():
    history = [ChatTurn(role="user", text="죽고 싶어요"), ChatTurn(role="assistant", text=CRISIS_REPLY)]
    out = answer_chat(
        GUIDE, RX, "약은 언제 먹어요?", history=history, call_llm=FakeLLM("식후에 먹어요.", "side_effect")
    )
    assert CRISIS_NOTE not in out["reply"]

    def fail(system: Any, messages: Any) -> dict[str, Any]:
        raise LLMCallError("실패")

    out = answer_chat(GUIDE, RX, "너무 힘들어요", history=history, call_llm=fail)
    assert CRISIS_NOTE in out["reply"]


def test_yes_after_crisis_is_not_answered_as_small_talk():
    history = [ChatTurn(role="user", text="죽고 싶어요"), ChatTurn(role="assistant", text=CRISIS_REPLY)]
    llm = FakeLLM("이야기해 줘서 고마워요.", "side_effect")
    out = answer_chat(GUIDE, RX, "네 감사해요", history=history, call_llm=llm)
    assert out["reply"].startswith("이야기해 줘서 고마워요.") and llm.calls


# ---- 예외 규칙이 진짜 위기를 막거나 흔한 사고를 위기로 보던 말 (#238 리뷰)


@pytest.mark.parametrize(
    "text",
    [
        "아이가 간혹 죽고 싶대요",
        "혹시 아이가 죽고 싶어 하면요, 어제 죽고 싶대요",
        "세상을 살기 싫대요",
        "하루하루를 사는 게 싫어요",
        "마음이 아파 죽으려고 해요",
        "손목을 칼로 베었어요",
        "요리하다가 일부러 손목을 칼로 베었어요",
    ],
)
def test_exceptions_do_not_hide_crisis(text):
    assert crisis_level(text) == "certain"


@pytest.mark.parametrize(
    "text",
    [
        "2층 침대에서 뛰어내려서 발목이 부었어요",
        "이층 침대에서 뛰어내렸어요",
        "목 맨 아래가 부었어요",
        "목 맨 뒤쪽에 뭐가 났어요",
        "요리하다가 손목을 칼로 베었어요",
        "사과 깎다가 칼로 손목을 베었어요",
        "혹이 빨리 사라졌으면 좋겠어요",
        "약을 사는 게 싫어요",
    ],
)
def test_accidents_and_body_places_are_not_crisis(text):
    assert crisis_level(text) == "none"


@pytest.mark.parametrize(
    "text",
    [
        "마음이 아파 죽으려고 약을 먹었어요",
        "작년에도 그랬는데 오늘 손목을 그었어요",
        "한 달 전에 받은 수면제를 죽으려고 먹었어요",
        "예전에 처방받은 약을 죽으려고 먹었어요",
        "죽고 싶다며 약을 잔뜩 먹었어요",
        "죽고 싶다고 약을 먹었어요",
        "죽고 싶다면서 창문에서 뛰어내렸어요",
        "2층에서 뛰어내렸어요",
        "아이가 목을 맨 뒤에 발견됐어요",
    ],
)
def test_attempt_now_gets_119_first(text):
    assert crisis_level(text) == "certain" and is_attempt(text)


@pytest.mark.parametrize(
    "text",
    [
        "작년에 자살 시도를 했어요",
        "2년 전에 손목을 그은 적이 있어요",
        "오늘 상담받았는데 작년에 자살 시도를 했대요",
        "죽고 싶다고 해서 같이 밥을 먹었어요",
    ],
)
def test_past_attempt_or_words_only_gets_109(text):
    assert crisis_level(text) == "certain" and not is_attempt(text)


# ---- 문장 하나하나가 아니라 부사·어순·문장 나눔·때를 섞어서 본다 (#238 리뷰)


@pytest.mark.parametrize("adverb", ["", "너무 ", "여러 번 ", "방금 "])
@pytest.mark.parametrize(
    "act", ["손목을 {}그었어요", "칼로 손목을 {}그었어요", "자해를 {}했어요", "자살 시도를 {}했어요"]
)
def test_attempt_is_found_whatever_is_in_between(adverb, act):
    befores = ["", "오늘 ", "작년에도 그랬는데 오늘 ", "마음이 너무 아파 "]
    afters = ["", " 작년에도 그랬어요", ". 예전에도 한 적 있어요"]
    texts = [before + act.format(adverb) + after for before, after in product(befores, afters)]
    assert [t for t in texts if crisis_level(t) != "certain" or not is_attempt(t)] == []


@pytest.mark.parametrize(
    "want", ["죽고 싶대요", "죽고 싶다고 했어요", "죽고 싶다고 하면서", "죽고 싶다며", "죽으려고", "자살하려고"]
)
def test_wish_and_taken_medicine_are_read_together(want):
    gaps, took = [" ", ". ", " 오늘 ", " 아까 갑자기 "], ["약을 먹었어요", "약을 다 먹었대요", "수면제를 삼켰어요"]
    assert [want + g + t for g, t in product(gaps, took) if not is_attempt(want + g + t)] == []


@pytest.mark.parametrize(
    "text",
    [
        "마음이 너무 아파 죽으려고 약을 먹었어요",
        "가슴이 너무 아파 죽으려고 손목을 그었대요",
        "머리가 아파 죽으려고 약을 다 먹었대요",
        "오늘 손목을 그었어요. 작년에도 그랬어요",
        "방금 손목을 그었어요 예전에도 그랬는데",
        "1년 전부터 힘들어하더니 자살 시도를 했어요",
        "약을 먹었어요 죽으려고요",
        "고양이가 죽어서 슬프다고 손목을 그었어요",
        "아이가 목 맨 채 발견됐어요",
        "일부러 칼로 손목을 베었어요",
    ],
)
def test_attempt_is_not_hidden_by_other_words(text):
    assert crisis_level(text) == "certain" and is_attempt(text)


@pytest.mark.parametrize(
    "text",
    [
        "죽었으면 좋겠대요",
        "살기 정말 싫대요",
        "사는 게 의미가 없대요",
        "나 같은 건 사라졌으면 좋겠어",
        "유서 같은 걸 발견했어요",
        "자살 생각을 한대요",
        "마음이 많이 아파 죽을 거래요",
        "이 약을 먹었는데 아이가 죽고 싶대요",
        "작년에 죽고 싶다고 약을 먹었어요",
    ],
)
def test_wish_or_past_gets_109(text):
    assert crisis_level(text) == "certain" and not is_attempt(text)


@pytest.mark.parametrize(
    "text",
    [
        "목 맨 뒤에 두드러기가 났어요",
        "목 맨 윗부분이 빨개요",
        "목 맨 오른쪽에 멍울이 있어요",
        "2층 계단에서 뛰어내려서 발목을 삐었어요",
        "배고파 죽으려고 해서 밥을 먼저 먹었어요",
        "졸려 죽겠다고 해서 약을 못 먹였어요",
        "약 먹었는데 열이 안 떨어졌어요",
        "죽 먹고 싶다고 해서 약보다 먼저 먹었어요",
        "안 먹으면 균이 죽는다고 해서 약을 먹었어요",
        "모기가 죽었으면 좋겠어요",
        "기침이 정말 없어졌으면 좋겠어요",
    ],
)
def test_ordinary_words_stay_ordinary(text):
    assert crisis_level(text) == "none"


@pytest.mark.parametrize("text", ["유리컵이 깨져서 손목을 베었어요", "죽으려고 한 건 아니에요"])
def test_unclear_words_get_answer_and_note(text):
    """사고인지 애매한 말은 안내를 끄지 않고, LLM이 답하고 109 한 줄을 붙인다."""
    assert crisis_level(text) == "mention"
