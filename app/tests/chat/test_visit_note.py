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


# ---- #251 두 번째 리뷰: '3개월 미만', 물 온도 질문, 지워지던 안전 문구, '피자'·'피로', 마침표로 끝난 체온
@pytest.mark.parametrize(
    "text",
    [
        "아직 3개월도 안 된 아기인데 열이 38도예요",
        "3개월 미만인데 열이 38.2도예요",
        "3개월이 안 됐는데 38.5도예요",
        "백일도 안 된 아기가 열이 38도예요",
        "100일도 안 된 아기 열이 38.3도예요",
        "3개월 안 된 애가 체온이 38.4예요",
        "열이 38.5.",
        "체온 38.4.",
        "언니가 감기인데 아기도 열이 38도예요",
        "찬물로 닦았는데 38.5도예요",
        "분유 먹였는데 38.5도예요",
        "물 먹이고 재니까 38.4도예요",
        "열이 38도인데 물도 안 마셔요",
        "열이 38도인데 분유도 안 먹어요",
        "열이 38도 물수건으로 닦아줘도 돼요?",
        "방이 더운지 아기가 38.2도예요",
    ],
)
def test_under_three_months_and_body_temperature(text):
    assert is_young_infant_fever(text, 2)


@pytest.mark.parametrize(
    "text",
    [
        "목욕물이 38도면 뜨거워요?",
        "분유물 40도면 너무 뜨거운가요?",
        "목욕물 온도는 38도가 좋아요?",
        "분유를 40도로 타면 뜨거워요?",
        "방이 38도예요",
        "욕조 물 재보니 39도예요",
        "물이 지금 40도예요 뜨거워요?",
        "40도 물에 분유 타도 돼요?",
        "이유식이 40도면 뜨거워요?",
        "분유물은 몇 도예요? 40도예요?",
    ],
)
def test_water_or_room_temperature_is_not_fever(text):
    assert not is_young_infant_fever(text, 2)


@pytest.mark.parametrize(
    "text",
    [
        "5개월 미만인데 열이 38도예요",
        "열난 지 3일도 안 됐는데 38.5도예요",
    ],
)
def test_under_other_period_is_not_young_infant(text):
    assert not is_young_infant_fever(text, 60)


@pytest.mark.parametrize(
    "text",
    [
        "설사하는데 피자 먹여도 돼요?",
        "기저귀 발진에 피지오겔 발라도 돼요?",
        "설사해서 피로해 보여요",
        "변이 까맣지는 않아요",
        "변에 피가 섞이진 않았어요",
        "변에 피가 보이지는 않아요",
        "변이 까맣지 않아요",
        "설사하는데 피망 먹여도 돼요?",
        "변에 피는 안 나와요",
    ],
)
def test_words_with_pi_and_denied_stool(text):
    assert visit_note(text) is None


@pytest.mark.parametrize(
    "text",
    [
        "변이 검붉어요",
        "똥이 시꺼매요",
        "변에 피가 멈추지 않아요",
        "변에 피 나요",
        "변에 피.",
        "변이 까매서 걱정이에요",
        "응가에 피 같은 게 보여요",
        "설사에 피가 나요 없어지지 않아요",
    ],
)
def test_more_stool_words(text):
    assert visit_note(text) == STOOL_NOTE


@pytest.mark.parametrize("text", ["열이 39.5.", "체온 39.5.", "열이 39."])
def test_temperature_ending_with_period(text):
    assert emergency_level(text) == "maybe"


def test_overdose_note_stays_when_reassurance_is_replaced():
    out = ask("해열제를 두 번 먹였는데 소변을 안 봐요", FakeLLM("한 번 더 먹인 건 괜찮아요.", "medication_use"))
    assert "괜찮아요" not in out["reply"] and URINE_NOTE in out["reply"] and bot.OVERDOSE_NOTE in out["reply"]
    failed = ask("해열제를 두 번 먹였는데 소변을 안 봐요", FakeLLM(fail=True))
    assert URINE_NOTE in failed["reply"] and bot.OVERDOSE_NOTE in failed["reply"]


def test_dose_change_note_stays_when_reassurance_is_replaced():
    out = ask("변이 까만데 이 약 계속 먹여도 돼요?", FakeLLM("계속 먹여도 괜찮아요.", "dose_change"))
    assert out["reply"] == f"{STOOL_NOTE}\n\n{bot.SAFETY_NOTES['dose_change']}"


def test_young_infant_fever_keeps_overdose_note():
    out = ask("생후 2개월인데 해열제를 두 번 먹였고 열이 38도예요", FakeLLM())
    assert out["reply"].startswith(YOUNG_INFANT_FEVER_REPLY) and bot.OVERDOSE_NOTE in out["reply"]


# ---- #251 세 번째 리뷰: 붙여 쓴 '피나요', '잘 안 봐요', '봤는데 그 뒤로 안 봐요'를 다시 잡는다
@pytest.mark.parametrize(
    "text",
    [
        "변에서 피나요",
        "변에 피섞여 나와요",
        "응가에 피묻었어요",
        "변에 피나와요",
        "변볼 때 피났어요",
        "똥에 피같은 게 있어요",
        "기저귀에 피비쳐요",
    ],
)
def test_blood_written_without_space(text):
    assert visit_note(text) == STOOL_NOTE


@pytest.mark.parametrize(
    "text",
    [
        "설사하는데 피자 먹여도 돼요?",
        "기저귀 발진에 피지오겔 발라도 돼요?",
        "설사해서 피로해 보여요",
        "설사하는데 피망 먹여도 돼요?",
        "설사 때문에 피부가 빨개요",
        "설사하고 피곤해해요",
        "변을 보고 피아노를 쳐요",
        "설사할 때 피해야 할 음식 있어요?",
        "설사할 땐 우유를 피하는 게 좋아요?",
        "기저귀 갈고 담배 피우면 안 돼요?",
    ],
)
def test_other_words_starting_with_pi(text):
    assert visit_note(text) is None


@pytest.mark.parametrize(
    "text",
    [
        "소변을 잘 안 봐요",
        "소변을 아침에 봤는데 그 뒤로 안 봐요",
        "소변을 잘 못 봐요",
        "쉬를 잘 안 해요",
        "아까 소변은 조금 봤는데 지금까지 안 봐요",
        "소변을 봐야 하는데 안 봐요",
        "소변을 어제는 잘 봤는데 오늘은 안 봐요",
        "기저귀가 잘 안 젖어요",
        "소변이 잘 안 나와요",
        "소변량이 줄었는데 괜찮아요?",
    ],
)
def test_urine_decrease_in_longer_sentences(text):
    assert visit_note(text) == URINE_NOTE


@pytest.mark.parametrize(
    "text",
    [
        "소변은 정상인데 밥을 적게 먹어요",
        "소변은 괜찮은데 변을 안 봐요",
        "소변은 보는데 변을 안 봐요",
        "소변은 잘 보는데 변을 안 봐요",
        "소변은 보는데 목욕을 안 해요",
        "소변은 안 줄었어요. 약은 언제 먹여요?",
        "소변은 잘 보고 밥은 안 먹어요",
        "소변 냄새가 나는데 목욕을 안 했어요",
    ],
)
def test_urine_is_fine_but_something_else_is_not(text):
    assert visit_note(text) is None


# ---- #251 네 번째 리뷰: 빨간 변, 소변을 안 본 시간·'-습니다', 큰아이 이야기 뒤의 열, 기간을 나이로 읽던 말
@pytest.mark.parametrize(
    "text",
    [
        "변이 빨개요",
        "변에 빨간 게 섞여 있어요",
        "똥이 빨간색이에요",
        "응가가 붉은색이에요",
        "변 색이 빨개요",
        "빨간 똥을 쌌어요",
        "기저귀에 빨간 게 묻었어요",
        "변이 좀 붉어요",
        "변이 새빨개요",
    ],
)
def test_red_stool(text):
    assert visit_note(text) == STOOL_NOTE


@pytest.mark.parametrize(
    "text",
    [
        "설사해서 엉덩이가 빨개요",
        "기저귀 발진이 빨개요",
        "기저귀에 빨간 발진이 있어요",
        "변이 빨갛지는 않아요",
        "변을 보고 나면 항문이 빨개요",
        "빨간 설사약 먹어도 돼요?",
        "볼이 빨개요",
        "기저귀 찬 곳이 빨개요",
    ],
)
def test_red_but_not_stool(text):
    assert visit_note(text) is None


@pytest.mark.parametrize(
    "text",
    [
        "소변을 안 본 지 8시간 됐어요",
        "오줌 안 싼 지 10시간 됐어요",
        "소변을 안 봅니다",
        "소변이 안 나옵니다",
        "쉬가 줄었어요",
        "쉬가 안 나와요",
        "소변을 못 본 지 반나절이에요",
        "오줌을 안 눕니다",
        "쉬를 안 한 지 9시간이에요",
        "소변이 점점 줄고 있어요",
    ],
)
def test_urine_hours_and_formal_endings(text):
    assert visit_note(text) == URINE_NOTE


@pytest.mark.parametrize(
    "text",
    [
        "소변 검사 안 했어요",
        "소변 검사 안 한 지 오래됐어요",
        "소변은 보는데 변을 안 본 지 3일 됐어요",
        "소변은 잘 보고 약은 안 한 번 먹었어요",
        "소변은 안 줄었습니다",
    ],
)
def test_urine_not_decreased(text):
    assert visit_note(text) is None


@pytest.mark.parametrize(
    "text",
    [
        "형이 독감인데 38.5도예요",
        "첫째가 감기였는데 지금 열이 38도예요",
        "오빠는 괜찮은데 38.5도예요",
        "언니가 열이 났는데 지금 열이 38도예요",
        "큰애가 아팠는데 열이 39도까지 올라요",
        "누나가 장염인데 열이 38.2도예요",
    ],
)
def test_fever_after_older_sibling_clause(text):
    assert is_young_infant_fever(text, 2)


@pytest.mark.parametrize(
    "text",
    [
        "첫째가 열이 38도예요",
        "첫째가 5살인데 열이 38도예요",
        "첫째가 열이 나는데 38도예요",
        "형이 열이 38.5도인데 약 먹여도 돼요?",
        "언니가 지금 39도예요",
        "5살인데 열이 38도예요",
    ],
)
def test_older_sibling_fever(text):
    assert not is_young_infant_fever(text, 2)


@pytest.mark.parametrize(
    "text",
    [
        "약을 2개월 먹였는데 열이 38도예요",
        "2개월 처방 받았는데 열이 38도예요",
        "기침이 2개월 됐는데 열이 38도예요",
        "비염약을 2개월 먹는데 열이 38도예요",
        "콧물이 벌써 1개월 됐는데 열이 39도예요",
        "1개월 치료 받았는데 열이 38도예요",
    ],
)
def test_medicine_or_symptom_period_is_not_age(text):
    assert not is_young_infant_fever(text, 60)


@pytest.mark.parametrize(
    "text",
    [
        "2개월 아기가 열이 38도예요",
        "둘째가 2개월 됐는데 열이 38도예요",
        "동생이 2개월인데 열이 38도예요",
        "생후 2개월 먹는 약 있는데 열이 38도예요",
        "2개월 됐는데 열이 38도예요",
        "아기 약 때문에요. 2개월이고 열이 38도예요",
    ],
)
def test_age_is_still_age(text):
    assert is_young_infant_fever(text, 60)


# ---- '개월'이 아니라 '달'·'주'·'일'로 말한 아기 나이
@pytest.mark.parametrize("months", [None, 60])
@pytest.mark.parametrize(
    "text",
    [
        "두 달 된 아기인데 열이 38도예요",
        "한 달 된 아기 38.5도예요",
        "2달 된 아기가 열이 38.2도예요",
        "두달된 애기 열이 38도예요",
        "8주 된 아기인데 열이 38도예요",
        "50일 된 아기 열이 38.3도예요",
        "한두 달 된 아기인데 열이 38도예요",
        "두세 달 된 아기인데 열이 38도예요",
        "두 달짜리 아기가 열이 38도예요",
        "약 두 달 된 아기인데 열이 38도예요",
        "두 달밖에 안 된 아기인데 열이 38도예요",
        "석 달 안 된 아기인데 열이 38도예요",
        "세 달 조금 안 된 아기인데 열이 38도예요",
        "아기가 두 달 됐는데 열이 38도예요",
        "둘째가 이제 두 달인데 체온이 38.6도예요",
        "열이 38도예요. 두 달 된 아들이에요",
        # 성별을 넣은 말 (#329 리뷰)
        "두 달 된 여자아기인데 열이 38도예요",
        "두 달 된 남자 아기인데 열이 38도예요",
        "두 달 된 여아인데 열이 38도예요",
        "두 달 된 남아가 열이 38도예요",
        "두 달 된 남아 열이 38도예요",
        "세 달도 안 된 여자아기인데 열이 38도예요",
        "딸아이가 두 달 됐는데 열이 38도예요",
        "두 달 된 쌍둥이 열이 38도예요",
        "두 달 된 아기가 있는데 열이 38도예요",
        "감기 걸린 두 달 된 아기 열이 38도예요",
        "독감 걸린 두 달 된 아이 열이 38도예요",
        "독감 두 달 된 아기 열이 38도예요",
        "두 달 된 아기가 있는데 첫째가 독감이에요. 아기 열이 38도예요",
        # 큰아이는 옮긴 사람이거나 앞 문장에만 나온다 (#329 리뷰)
        "생후 2개월 아기가 있는데 첫째한테 옮았는지 열이 38.5도예요",
        "2개월 아기가 있는데 형이 독감이에요. 38도 열이 나요",
        "생후 50일 아기가 있는데 누나가 감기였고 지금 열이 38도예요",
        "신생아가 있는데 첫째한테 옮아서 열이 38도예요",
        "두 달 된 아기가 있는데 형이 열이 38도였고 아기도 열이 나요",
        "두 달 된 아기가 있는데 첫째도 열이 38도예요",
        "2개월 쌍둥이가 있는데 첫째가 열이 38도예요",
        "두 달 반 된 아기 열이 38도예요",
        "한 달 반 된 아기 38도예요",
        "아기가 두 달 반 됐는데 열이 38도예요",
        "퇴원한 두 달 된 아이가 열이 38도예요",
        "수술한 두 달 된 아이가 열이 38도예요",
        "입원한 두 달 된 아이가 열이 38도예요",
    ],
)
def test_spoken_infant_age(text, months):
    assert is_young_infant_fever(text, months)


@pytest.mark.parametrize("months", [None, 60])
@pytest.mark.parametrize(
    "text",
    [
        "석 달 된 아기인데 열이 38도예요",
        "세 달 반 된 아기인데 열이 38도예요",
        "다섯 달 된 아기인데 열이 38도예요",
        "열한 달 된 아기인데 열이 38도예요",
        "열두 달 된 아기가 열이 38도예요",
        "열두 개월 아기가 열이 38도예요",  # '두 개월'로 읽혀 응급실 안내가 나가던 말
        "스물두 달 된 아기 열이 38도예요",
        "100일 된 아기인데 열이 38도예요",
        "두 달 된 아기인데 열이 37.4도예요",
        "두 달 된 아기 때 열이 39도였어요",
        "두 달 전에 열이 39도였어요",
        "어린이집 다닌 지 한 달 된 아이가 열이 38도예요",
        "열난 지 3일 된 아기가 38.5도예요",
        "아기가 3일 됐는데 열이 38도예요 안 떨어져요",
        "아기가 두 달째 기침하고 열이 38도예요",
        "두 달 된 약을 먹였는데 열이 38도예요",
        "일주일 된 감기인데 열이 38도예요",
        # #329 리뷰
        "두 달 된 동생이 있는 5살 아이 열이 38도예요",
        "중이염 두 달 된 아이인데 열이 38도예요",
        "감기가 두 달 된 아이 열이 38도예요",
        "수족구 3일 된 아이 열이 38도예요",
        "독감 3일 된 아이 열이 38도예요",
        "장염 2주 된 아이인데 열이 38도예요",
        "항생제 3일 된 아이 열이 38도예요",
        "어린이집 한 달 된 아이 열이 38도예요",
        "두 달 된 동생이 있는데 5살 형이 열이 38도예요",
        "약이 3일 남아 있는데 열이 38도예요",
        "열두 달 된 남아가 열이 38도예요",
    ],
)
def test_other_spoken_period_is_not_young_infant(text, months):
    assert not is_young_infant_fever(text, months)


def test_spoken_infant_age_reply_does_not_call_llm():
    llm = FakeLLM()
    assert YOUNG_INFANT_FEVER_REPLY in ask("두 달 된 아기인데 열이 38도예요", llm, months=60)["reply"]
    assert llm.calls == 0
