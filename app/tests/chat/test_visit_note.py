"""진료가 꼭 필요한 신호: 생후 3개월 미만의 38도 이상 열, 변의 피·검은 변, 줄어든 소변, 단위 없이 말한 39도 이상 열."""

import pytest

from app.dtos.chat import ChatTurn
from app.services.chat import bot, visit
from app.services.chat.bot import EMERGENCY_REPLY, answer_chat, emergency_level
from app.services.chat.visit import (
    STOOL_NOTE,
    URINE_NOTE,
    YOUNG_INFANT_FEVER_REMINDER,
    YOUNG_INFANT_FEVER_REPLY,
    is_young_infant_fever,
    visit_note,
)

GUIDE = {"title": "감기", "detail": {"medications": []}}
RX = {"prescription_date": "2026-12-20"}


class FakeLLM:
    def __init__(self, answer="물을 조금씩 먹여 주세요.", category="home_care", fail=False):
        self.out, self.fail, self.calls = {"answer": answer, "category": category, "quote_ids": []}, fail, 0

    def __call__(self, system, messages):
        self.calls += 1
        self.system = system
        if self.fail:
            raise ValueError("LLM 실패")
        return self.out


def ask(question, llm, history=None, months=None):
    child = {"age_text": "6개월", "months_today": months} if months is not None else None
    return answer_chat(GUIDE, RX, question, history, llm, current_child=child)


@pytest.mark.parametrize(
    "text",
    [
        "변에 피가 섞여 나와요",
        "변이 까매요",
        "변에서 피가 나요",
        "똥이 까만색이에요",
        "피 섞인 설사를 해요",
        "기저귀에 피가 묻어 있어요",
        "변이 너무 까매요 괜찮아요?",
        "응가에 피가 보여요",
        "피똥을 쌌어요",
        "변 색이 까매요",
        "까만 똥을 쌌어요",
        "설사에 피가 섞여요",
        "대변에 핏덩이가 있어요",
        "짜장 같은 변을 봐요",
        "변을 봤는데 피가 나왔어요",
    ],
)
def test_stool(text):
    assert visit_note(text) == STOOL_NOTE


@pytest.mark.parametrize(
    "text",
    [
        "소변을 하루 종일 안 봐요",
        "소변을 안 봐요",
        "오줌을 못 싸요",
        "소변이 안 나와요",
        "소변량이 줄었어요",
        "기저귀가 하루 종일 안 젖어요",
        "아침부터 소변을 한 번도 안 봤어요",
        "소변을 거의 안 봐요",
        "소변을 보지 않아요",
        "오줌을 8시간째 안 눴어요",
    ],
)
def test_urine(text):
    assert visit_note(text) == URINE_NOTE


@pytest.mark.parametrize(
    "text",
    [
        "변에 피는 없어요",
        "이 약 먹으면 변이 까매지나요?",
        "입 주변에 피가 나요",
        "코피가 나요",
        "변비가 있어요",
        "소변 검사 안 했어요",
        "소변 볼 때 아프대요",
        "소변은 잘 봐요",
        "소변 냄새가 나요",
        "기저귀 발진이 있어요",
        "변이 묽어요",
        "밤에 소변을 못 가려요",
        "기저귀 피부가 빨개요",
        "피부에 까만 점이 있어요",
        "설사하고 피곤해해요",
        "변 색이 노래요",
        "눈 주변이 까매요",
        "하루에 소변을 몇 번 봐야 해요?",
        "소변을 자주 봐요",
        "변을 잘 봐요",
        "변기에 약을 버려도 돼요?",
        "검은 변기 솔",
        "설사 때문에 피부가 헐었어요",
        "소변 색이 진해요",
        "소변을 참아요",
        "약을 먹고 변을 안 봐요",
    ],
)
def test_ordinary_stool_and_urine_talk(text):
    assert visit_note(text) is None


@pytest.mark.parametrize(
    "text",
    [
        "생후 2개월인데 열이 38도예요",
        "2개월 아기 열이 38.5도예요",
        "신생아인데 체온이 38이에요",
        "생후 50일인데 열이 38.2도 나요",
        "2개월인데 체온이 39예요",
        "생후 두 달인데 열이 38도",
        "생후 8주 아기가 38.3℃ 열이 있어요",
        "열이 38도인데 생후 2개월이에요",
    ],
)
def test_young_infant_fever(text):
    assert is_young_infant_fever(text)


@pytest.mark.parametrize(
    "text",
    [
        "생후 2개월인데 열이 37.5도예요",
        "5개월인데 열이 38도예요",
        "2개월 전에 열이 39도였어요",
        "열이 38도예요",
        "생후 2개월인데 38도는 안 넘어요",
        "생후 2개월인데 분유 40도 물에 타요",
        "3살인데 열이 39도예요",
        "생후 100일인데 열이 38도예요",
        "열이 2일째 38도예요",
        "2개월 동안 열이 39도로 났어요",
        "생후 2개월인데 열은 없어요",
    ],
)
def test_not_young_infant_fever(text):
    assert not is_young_infant_fever(text)


def test_registered_age_is_used_only_when_question_has_none():
    assert is_young_infant_fever("열이 38도예요", 2) and not is_young_infant_fever("열이 38도예요", 3)
    assert not is_young_infant_fever("5개월인데 열이 38도예요", 2)
    assert not is_young_infant_fever("첫째가 열이 38도예요", 2)


@pytest.mark.parametrize(
    "text",
    [
        "체온이 39.5예요",
        "39.5°C예요",
        "열이 39예요",
        "체온 40.1",
        "열이 계속 39.8이에요",
    ],
)
def test_high_fever_without_unit(text):
    assert emergency_level(text) == "maybe"


@pytest.mark.parametrize(
    "text",
    [
        "열이 나서 40분 전에 먹였어요",
        "체온 38.5예요",
        "열은 40분 뒤에 내렸어요",
        "몸무게가 40.5예요",
        "체온 36.5예요",
    ],
)
def test_number_that_is_not_high_fever(text):
    assert emergency_level(text) == "none"


def test_young_infant_fever_reply_does_not_call_llm():
    llm = FakeLLM("괜찮아요.")
    out = ask("열이 38도예요", llm, months=2)
    assert out == {"reply": YOUNG_INFANT_FEVER_REPLY, "category": "emergency", "needs_professional": True}
    again = ask("열이 38.5도예요", llm, [ChatTurn(role="assistant", text=out["reply"])], months=2)
    assert again["reply"] == YOUNG_INFANT_FEVER_REMINDER and llm.calls == 0


def test_more_urgent_fixed_reply_comes_first():
    assert ask("생후 2개월인데 열이 38도고 경련을 해요", FakeLLM())["reply"] == EMERGENCY_REPLY


def test_months_today_is_not_given_to_llm():
    llm = FakeLLM()
    ask("추워해요", llm, months=2)
    assert "months_today" not in "".join(llm.system)


def test_note_follows_llm_answer_once():
    out = ask("소변을 하루 종일 안 봐요", FakeLLM())
    assert out["reply"] == f"물을 조금씩 먹여 주세요.\n\n{URINE_NOTE}" and out["needs_professional"]
    again = ask("소변을 계속 안 봐요", FakeLLM(), [ChatTurn(role="assistant", text=out["reply"])])
    assert URINE_NOTE not in again["reply"] and again["needs_professional"]


def test_reassuring_answer_is_replaced():
    assert ask("변이 까매요", FakeLLM("잘 놀면 괜찮아요."))["reply"] == STOOL_NOTE


def test_llm_failure_still_gives_note():
    out = ask("변에 피가 섞여 나와요", FakeLLM(fail=True))
    assert STOOL_NOTE in out["reply"] and out["needs_professional"]


def test_shared_words_stay_the_same_as_bot():
    assert visit.LLM_FAILED_PREFIX == bot.LLM_FAILED_EMERGENCY_PREFIX


# ---- #251 리뷰: 부정은 그 온도 바로 뒤만, 기간은 나이로 읽지 않고, 다른 말에 붙은 '적게'는 빼기
@pytest.mark.parametrize(
    "text",
    [
        "어제는 열이 없었는데 지금 38.5도예요",
        "37도는 아니고 38도예요 열나요",
        "열이 지금 38.5예요",
        "체온 재니까 38.4예요",
        "38.5도예요",
        "오빠는 괜찮은데 아기가 열이 38도예요",
        "열은 없는 줄 알았는데 재보니 38.2도예요",
        "38.1℃ 나왔어요",
        "해열제 먹였는데도 39도예요",
        "언니한테 옮았는지 아기가 38.6도예요",
        "열이 안 내려요 38.3도예요",
        "38도 넘어요",
        "어제 38도였고 오늘은 38.8도예요",
    ],
)
def test_registered_two_month_old_with_fever(text):
    assert is_young_infant_fever(text, 2)


@pytest.mark.parametrize(
    "text",
    [
        "37.5도예요",
        "38도는 안 넘어요",
        "38도 아니에요 37.8도예요",
        "분유를 40도 물에 타요",
        "오빠가 열이 38도예요",
        "5살 언니가 38.5도예요",
        "목욕물 38도면 돼요?",
        "물 온도는 40도로 맞춰요",
        "열이 38도 미만이에요",
        "몸무게가 38.5예요",
        "열이 없어요",
    ],
)
def test_registered_two_month_old_without_fever(text):
    assert not is_young_infant_fever(text, 2)


@pytest.mark.parametrize(
    "text",
    [
        "입원한 지 2개월 됐고 열이 38도예요",
        "감기약 먹은 지 1개월인데 열이 38도예요",
        "이사 온 지 2개월인데 열이 38도예요",
        "약 1개월 먹었는데 열이 38도예요",
    ],
)
def test_period_is_not_age(text):
    assert not is_young_infant_fever(text, 60)


@pytest.mark.parametrize(
    "text",
    [
        "태어난 지 2개월인데 열이 38도예요",
        "태어난 지 50일 됐는데 38.5도예요",
        "2개월 아기 입원한 지 3일 됐는데 열이 38도예요",
    ],
)
def test_since_birth_is_age(text):
    assert is_young_infant_fever(text, 60)


@pytest.mark.parametrize(
    "text",
    [
        "쉬를 안 해요",
        "소변을 안 해요",
        "쉬를 하루 종일 안 했어요",
        "쉬야를 안 해요",
        "쉬 안 해요",
        "소변이 평소보다 적어요",
        "소변을 너무 적게 봐요",
        "오줌을 안 했어요",
        "쉬를 한 번도 안 했어요",
        "소변량이 많이 줄었어요",
        "소변을 봐야 하는데 안 봐요",
        "소변 볼 시간인데 안 봐요",
    ],
)
def test_urine_in_everyday_words(text):
    assert visit_note(text) == URINE_NOTE


@pytest.mark.parametrize(
    "text",
    [
        "소변은 안 줄었어요. 약은 언제 먹여요?",
        "소변은 정상인데 밥을 적게 먹어요",
        "소변은 잘 보는데 밥을 안 먹어요",
        "소변량은 줄어들지 않았어요",
        "쉬는 날에도 병원 해요?",
        "푹 쉬고 있는데 약을 안 먹어요",
        "쉬지 않고 울어요",
        "소변은 괜찮은데 변을 안 봐요",
        "소변은 보는데 잠을 안 자요",
        "쉬운 방법 없어요?",
        "아이가 쉬 할 때 아프대요",
    ],
)
def test_urine_is_fine_or_other_talk(text):
    assert visit_note(text) is None


def test_answer_is_kept_when_urine_is_fine():
    out = ask("소변은 안 줄었어요. 약은 언제 먹여요?", FakeLLM("아침 식사 뒤에 먹이면 괜찮아요."))
    assert out["reply"] == "아침 식사 뒤에 먹이면 괜찮아요."
