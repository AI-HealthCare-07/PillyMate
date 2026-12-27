"""LLM이 답과 함께 고른 위험 신호(danger_signs)와 다른 아이 질문(other_child)."""

from datetime import date

import pytest

from app.dtos.chat import ChatTurn, LLMChatOutput
from app.services.chat.bot import CRISIS_NOTE, OVERDOSE_NOTE, POISON_NOTE, SYSTEM_PROMPT, answer_chat, chat_context
from app.services.chat.signs import BASIS_NOTE, OTHER_CHILD_REPLY, Kid, named_child
from app.services.chat.visit import STOOL_NOTE, URINE_NOTE, YOUNG_INFANT_FEVER_REPLY, visit_note

GUIDE = {"title": "감기", "detail": {"medications": []}}
RX = {"prescription_date": "2026-12-20"}


def ask(question, answer="물을 조금씩 먹여 주세요.", category="home_care", history=None, **out):
    return answer_chat(GUIDE, RX, question, history, lambda *_: {"answer": answer, "category": category, **out})


@pytest.mark.parametrize(
    ("question", "sign", "note"),
    [
        ("기저귀에 딸기잼 같은 게 묻어 있어요", "abnormal_stool", STOOL_NOTE),
        ("기저귀가 하루 종일 뽀송해요", "low_urine", URINE_NOTE),
        ("태어난 지 얼마 안 됐는데 몸이 펄펄 끓어요", "infant_fever", YOUNG_INFANT_FEVER_REPLY),
        ("다 놓고 싶어요", "self_harm", CRISIS_NOTE),
    ],
)
def test_note_when_only_llm_noticed(question, sign, note):
    assert visit_note(question) is None
    assert note not in ask(question)["reply"]
    res = ask(question, danger_signs=[sign])
    assert res["reply"].endswith(note) and res["reply"].startswith("물을") and res["needs_professional"]


@pytest.mark.parametrize(("sign", "note"), [("ate_hazard", POISON_NOTE), ("overdose", OVERDOSE_NOTE)])
def test_eating_signs_are_emergency(sign, note):
    res = ask("이상한 걸 꿀꺽했어요", danger_signs=[sign])
    assert note in res["reply"] and res["category"] == "emergency"


def test_regex_note_stays_when_llm_missed():
    assert ask("변에서 피나요", danger_signs=[])["reply"].endswith(STOOL_NOTE)


def test_note_is_not_doubled_when_both_noticed():
    assert ask("변에서 피나요", danger_signs=["abnormal_stool"])["reply"].count(STOOL_NOTE) == 1


def test_reassuring_answer_is_replaced():
    res = ask("기저귀가 하루 종일 뽀송해요", "괜찮아요. 지켜봐도 돼요.", danger_signs=["low_urine", "abnormal_stool"])
    assert res["reply"] == f"{STOOL_NOTE}\n\n{URINE_NOTE}"


def test_note_is_not_repeated_next_turn():
    history = [ChatTurn(role="user", text="뽀송해요"), ChatTurn(role="assistant", text=f"물을 주세요.\n\n{URINE_NOTE}")]
    assert URINE_NOTE not in ask("물은 얼마나 먹여요?", history=history, danger_signs=["low_urine"])["reply"]


def test_unknown_sign_does_not_break_the_answer():
    out = LLMChatOutput.model_validate(
        {"answer": "네", "category": "home_care", "danger_signs": ["low_urine", "rash", {"a": 1}]}
    )
    assert out.danger_signs == ["low_urine"]
    assert (
        LLMChatOutput.model_validate({"answer": "네", "category": "home_care", "danger_signs": None}).danger_signs == []
    )


# ---- 다른 아이
def test_other_child_question_does_not_use_this_prescription():
    res = ask("동생은 얼마나 먹여요?", "1회 5mL씩 하루 3번 먹여요.", "medication_use", other_child=True)
    assert res["reply"] == OTHER_CHILD_REPLY


@pytest.mark.parametrize(
    ("question", "out"),
    [
        ("동생이 변에서 피나요", {}),  # 정규식이 잡은 신호
        ("동생 기저귀가 하루 종일 뽀송해요", {"danger_signs": ["low_urine"]}),
        ("동생이 이상해요", {"category": "emergency"}),
        ("동생이 40도예요", {}),  # 애매한 응급 단어
    ],
)
def test_urgent_talk_about_other_child_is_still_answered(question, out):
    reply = ask(question, other_child=True, **out)["reply"]
    assert reply != OTHER_CHILD_REPLY and ("119" in reply or "응급실" in reply)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("하윤이 처방 맞아?", "other"),
        ("하윤이 몇 mL 먹여요?", "other"),
        ("김하윤 약은요?", "other"),
        ("시우 약 맞아?", "this"),
        ("시우는 언제 먹여요?", "this"),
        ("이 약 언제 먹여요?", None),
        ("하윤이가 감기였는데 시우 약은 언제 먹여요?", "maybe_other"),
        ("하윤이한테 옮나요?", "maybe_other"),
        ("하루 세 번 먹여요?", "maybe_other"),  # 이름이 '하루'인 아이가 있어도 단정하지 않는다
    ],
)
def test_named_child(text, expected):
    others = [Kid("김하윤", None), Kid("김하루", None)]
    assert named_child(text, Kid("김시우", None), others, []) == expected


OLD, MID, YOUNG = Kid("김하윤", date(2019, 1, 1)), Kid("김시우", date(2021, 1, 1)), Kid("김도윤", date(2024, 1, 1))


@pytest.mark.parametrize(
    ("text", "mine", "siblings", "expected"),
    [
        ("첫째 약은 하루에 몇 번 먹여요?", MID, [OLD], "other"),  # 실제 LLM이 3번 모두 이 아이 용량을 답함
        ("첫째 약은 하루에 몇 번 먹여요?", OLD, [MID], "likely_this"),
        ("첫째 약은 하루에 몇 번 먹여요?", MID, [], "likely_this"),  # 한 명만 등록
        ("둘째 약은 언제까지 먹여요?", OLD, [MID], "other"),
        ("둘째 약은 언제까지 먹여요?", OLD, [], "maybe_other"),  # 둘째를 아직 등록하지 않음
        ("둘째 약은 언제까지 먹여요?", MID, [OLD, YOUNG], "likely_this"),
        ("셋째 약은요?", MID, [OLD], "maybe_other"),
        ("막내 해열제는요?", MID, [OLD, YOUNG], "other"),
        ("큰애 해열제는 몇 시간마다 먹여요?", YOUNG, [OLD], "other"),
        ("첫째 약은요?", MID, [Kid("김시아", MID.birth_date)], "maybe_other"),  # 쌍둥이
        ("첫째한테 옮나요?", MID, [OLD], "maybe_other"),
        ("형이 감기였는데 우리 아이 약은 언제 먹여요?", MID, [OLD], "this"),
        ("첫째가 장염이었는데 이 아이는 뭐 먹여요?", MID, [OLD], "this"),
        ("우리 아이 약을 동생한테 먹여도 돼요?", MID, [YOUNG], None),  # LLM이 정한다
        ("동생 약을 우리 아이한테 먹여도 돼요?", MID, [YOUNG], None),
        ("형제가 많아요", MID, [OLD], None),
    ],
)
def test_birth_order_words(text, mine, siblings, expected):
    assert named_child(text, mine, [], siblings) == expected


@pytest.mark.parametrize(
    ("named", "has_note"), [("maybe_other", True), ("likely_this", True), ("this", False), (None, False)]
)
def test_says_whose_prescription_when_unsure(named, has_note):
    llm = lambda *_: {"answer": "하루 3번이에요.", "category": "medication_use"}  # noqa: E731
    reply = answer_chat(GUIDE, RX, "둘째 약은요?", None, llm, current_child={"age_text": "5살", "named_child": named})[
        "reply"
    ]
    assert reply == (f"{BASIS_NOTE}\n\n하루 3번이에요." if has_note else "하루 3번이에요.")


def test_sign_name_in_category_does_not_lose_the_answer():
    out = LLMChatOutput.model_validate({"answer": "처방대로만 먹여 주세요.", "category": "overdose"})
    assert (out.category, out.danger_signs) == ("dose_change", [])
    out = LLMChatOutput.model_validate({"answer": "네", "category": "overdose", "danger_signs": ["overdose"]})
    assert out.category == "emergency"
    out = LLMChatOutput.model_validate({"answer": "네", "category": "low_urine", "danger_signs": None})
    assert (out.category, out.danger_signs) == ("emergency", ["low_urine"])


@pytest.mark.parametrize("question", ["하윤이 맞아?", "하윤이 몇 mL 먹여요?"])
def test_clear_other_name_does_not_depend_on_llm(question):
    """시우 처방을 하윤이 것이라고 답하던 문제. LLM이 그대로 받아들여도 서버가 막는다."""
    llm = lambda *_: {"answer": "네, 하윤이 처방이에요. 1회 5mL예요.", "category": "medication_use"}  # noqa: E731
    child = {"age_text": "5살", "named_child": "other"}
    assert answer_chat(GUIDE, RX, question, None, llm, current_child=child)["reply"] == OTHER_CHILD_REPLY


def test_sign_of_other_child_keeps_the_note():
    res = ask("동생 기저귀가 하루 종일 뽀송해요", other_child=True, danger_signs=["low_urine"])
    assert res["reply"] == f"{URINE_NOTE}\n\n{OTHER_CHILD_REPLY}" and res["needs_professional"]


def test_name_itself_is_not_sent_to_llm():
    child = {"age_text": "5살", "named_child": "other", "months_today": 60}
    got = chat_context(GUIDE, RX, child)["child"]
    assert got["named_in_question"] == "다른 아이" and "months_today" not in got
    assert "named_in_question" not in chat_context(GUIDE, RX, {"age_text": "5살", "named_child": None})["child"]
    assert "other_child" in SYSTEM_PROMPT and "danger_signs" in SYSTEM_PROMPT


# ---- #267 리뷰: 다른 아이 질문에 위험 신호가 섞여도 지금 아이의 용량이 나가지 않는다
@pytest.mark.parametrize(
    ("question", "out", "note"),
    [
        ("하윤이 변에 피가 섞였는데 이 약 몇 mL 먹여요?", {}, STOOL_NOTE),  # 정규식이 잡음
        ("하윤이 기저귀가 뽀송한데 이 약 몇 mL 먹여요?", {"danger_signs": ["low_urine"]}, URINE_NOTE),  # LLM만 잡음
        ("하윤이 변에 피가 섞였는데 이 약 몇 mL 먹여요?", {"category": "emergency"}, STOOL_NOTE),
        ("하윤이가 열이 40도인데 이 약 몇 mL 먹여요?", {}, "119"),
        ("하윤이가 축 늘어지는 것 같은데 몇 mL 먹여요?", {"category": "emergency"}, "119"),
        ("하윤이가 이 약을 두 번 먹었는데 또 먹여요?", {}, "약봉투"),
        ("하윤이가 세제를 먹었는데 이 약 먹여요?", {}, "토하"),
        ("하윤이가 죽고 싶다는데 이 약 먹여요?", {}, "109"),
        ("생후 2개월 하윤이 열이 38도인데 몇 mL 먹여요?", {}, YOUNG_INFANT_FEVER_REPLY),
    ],
)
@pytest.mark.parametrize("named", ["other", None])
def test_no_dose_of_this_child_with_urgent_talk(question, out, note, named):
    llm_out = {
        "answer": "1회 5mL씩 하루 3번 먹여요.",
        "category": "medication_use",
        "other_child": named is None,
        **out,
    }
    child = {"age_text": "5살", "months_today": 60, "named_child": named}
    res = answer_chat(GUIDE, RX, question, None, lambda *_: llm_out, current_child=child)
    assert note in res["reply"] and "5mL" not in res["reply"] and res["needs_professional"]
    assert res["reply"].count(note) == 1


def test_urgent_note_comes_before_other_child_reply():
    child = {"age_text": "5살", "named_child": "other"}
    llm = lambda *_: {"answer": "1회 5mL예요.", "category": "medication_use", "danger_signs": ["abnormal_stool"]}  # noqa: E731
    reply = answer_chat(GUIDE, RX, "하윤이 변에 피가 섞였는데 몇 mL 먹여요?", None, llm, current_child=child)["reply"]
    assert reply == f"{STOOL_NOTE}\n\n{OTHER_CHILD_REPLY}"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("시원한 물이랑 먹여도 돼요?", None),
        ("시원하게 해 주면 돼요?", None),
        ("방을 시원히 해요?", None),
        ("시원하고 달달한 거 먹여도 돼요?", "maybe_other"),
        ("시원이 약 몇 mL 먹여요?", "other"),
        ("시원 약은요?", "other"),
        ("시원한테 먹여도 돼요?", "other"),
        ("시원이는 시원한 물 먹여도 돼요?", "other"),
    ],
)
def test_adjective_is_not_a_name(text, expected):
    assert named_child(text, Kid("김시우", None), [Kid("김시원", None)], []) == expected


# ---- #267 두 번째 리뷰
SISTER = Kid("김나은", date(2024, 1, 1))


@pytest.mark.parametrize(
    "text",
    [
        "열난 지 둘째날인데 아직 38도예요",
        "열난 지 둘째 날인데 약 먹여요?",
        "약 먹인 지 첫째 주에는 괜찮았어요",
        "첫째로 약은 언제 먹여요?",
        "큰 딸기 먹여도 돼요?",
        "작은 아이스크림 먹여도 돼요?",
    ],
)
def test_order_words_that_are_not_a_child(text):
    assert named_child(text, OLD, [], [YOUNG]) is None


@pytest.mark.parametrize(
    ("text", "name", "expected"),
    [
        ("거의 다 나은 것 같은데 항생제 끊어도 돼요?", "김나은", "maybe_other"),
        ("재우면 돼요?", "김재우", "maybe_other"),
        ("약국에서 지은 약 언제까지 먹여요?", "김지은", "maybe_other"),
        ("나은이 약 몇 mL 먹여요?", "김나은", "other"),
        ("재우한테 먹여도 돼요?", "김재우", "other"),
        ("둘째 약은요?", "김나은", "other"),
        ("둘째 주사는 언제 맞아요?", "김나은", "other"),
    ],
)
def test_word_like_names(text, name, expected):
    kid = Kid(name, SISTER.birth_date)
    assert named_child(text, OLD, [kid], [kid]) == expected


def test_second_day_question_is_answered():
    child = {
        "age_text": "7살",
        "months_today": 95,
        "named_child": named_child("열난 지 둘째날인데 물 먹여요?", OLD, [], [YOUNG]),
    }
    llm = lambda *_: {"answer": "물을 자주 먹여 주세요.", "category": "home_care"}  # noqa: E731
    assert (
        "물을 자주" in answer_chat(GUIDE, RX, "열난 지 둘째날인데 물 먹여요?", None, llm, current_child=child)["reply"]
    )


@pytest.mark.parametrize(
    ("note", "signs"), [(URINE_NOTE, ["low_urine"]), (STOOL_NOTE, []), (YOUNG_INFANT_FEVER_REPLY, ["infant_fever"])]
)
def test_reassurance_after_the_note_is_replaced(note, signs):
    """안내한 뒤 이어진 질문에 LLM이 "괜찮아요"라고 하면 그 답은 버리고 안내를 다시 보인다."""
    history = [ChatTurn(role="user", text="걱정돼요"), ChatTurn(role="assistant", text=f"물을 주세요.\n\n{note}")]
    res = ask("그럼 좀 더 지켜볼까요?", "네, 괜찮아요. 지켜봐도 돼요.", history=history, danger_signs=signs)
    assert res["reply"] == note and res["needs_professional"]


def test_storage_answer_after_the_note_is_kept():
    history = [ChatTurn(role="user", text="변에 피가"), ChatTurn(role="assistant", text=STOOL_NOTE)]
    res = ask("약은 실온에 둬도 돼요?", "네, 실온에 둬도 괜찮아요.", "medication_use", history=history)
    assert "실온에 둬도 괜찮아요" in res["reply"] and STOOL_NOTE not in res["reply"]


# ---- #267 세 번째 리뷰: 서로 다른 아이가 한 질문에 함께 나올 때
@pytest.mark.parametrize(
    ("text", "mine", "siblings", "expected"),
    [
        ("첫째 말고 둘째 약은 하루 몇 번 먹여요?", OLD, [MID], "other"),
        ("첫째 약을 둘째한테 먹여도 돼요?", OLD, [MID], "other"),
        ("첫째 약 말고 둘째 약은요?", OLD, [MID], "other"),
        ("첫째 말고 둘째 약은 하루 몇 번 먹여요?", MID, [OLD], "likely_this"),
        ("첫째 약을 둘째한테 먹여도 돼요?", MID, [OLD], "maybe_other"),  # 첫째 약을 지금 아이에게
        ("첫째랑 둘째 약은 하루 몇 번 먹여요?", OLD, [MID], "maybe_other"),
        ("첫째 말고 둘째 약은 하루 몇 번 먹여요?", OLD, [], "maybe_other"),  # 둘째를 아직 등록하지 않음
        ("시우 약을 하윤이한테 먹여도 돼요?", MID, [OLD], "other"),
        ("하윤이 약을 시우한테 먹여도 돼요?", MID, [OLD], "maybe_other"),
        ("하윤이 말고 시우 약은 언제 먹여요?", MID, [OLD], "this"),
        ("시우 말고 하윤이 약은 언제 먹여요?", MID, [OLD], "other"),
        ("시우 약을 막내한테 먹여도 돼요?", MID, [YOUNG], "other"),
        ("시우 약을 동생한테 먹여도 돼요?", MID, [YOUNG], "maybe_other"),
        ("시우 동생 약은 몇 번 먹여요?", MID, [YOUNG], "maybe_other"),
        ("시우 말고 동생 약은 몇 번 먹여요?", MID, [YOUNG], None),  # LLM이 정한다
        ("형이 감기였는데 시우 약은 언제 먹여요?", MID, [OLD], "this"),
        ("형 말고 우리 아이 약은 언제 먹여요?", MID, [OLD], None),
        ("이 약 말고 다른 약 먹여도 돼요?", MID, [OLD], None),
        ("첫째한테 옮았는데 이 약 먹여도 돼요?", MID, [OLD], "maybe_other"),
        ("하윤이한테 옮았는데 시우 약 먹여도 돼요?", MID, [OLD], "maybe_other"),
    ],
)
def test_two_children_in_one_question(text, mine, siblings, expected):
    assert named_child(text, mine, siblings, siblings) == expected


@pytest.mark.parametrize("question", ["첫째 말고 둘째 약은 하루 몇 번 먹여요?", "첫째 약을 둘째한테 먹여도 돼요?"])
def test_no_dose_for_the_second_child(question):
    llm = lambda *_: {"answer": "1회 5mL씩 하루 3번이에요.", "category": "medication_use"}  # noqa: E731
    child = {"age_text": "7살", "named_child": named_child(question, OLD, [MID], [MID])}
    assert answer_chat(GUIDE, RX, question, None, llm, current_child=child)["reply"] == OTHER_CHILD_REPLY


# ---- #267 네 번째 리뷰: 안내한 뒤 다른 것을 물으면 답을 지우지 않는다
@pytest.mark.parametrize(
    ("question", "answer"),
    [
        ("목욕시켜도 돼요?", "열이 없고 잘 놀면 짧게 목욕해도 괜찮아요."),
        ("오늘 어린이집 보내도 괜찮을까요?", "평소처럼 놀면 괜찮아요."),
        ("요구르트 먹여도 돼요?", "조금씩 먹이는 건 괜찮아요."),
        ("내일 어린이집 가도 돼요?", "잘 놀면 괜찮아요."),
    ],
)
@pytest.mark.parametrize("note", [STOOL_NOTE, URINE_NOTE])
def test_other_question_after_the_note_keeps_the_answer(question, answer, note):
    history = [ChatTurn(role="user", text="걱정돼요"), ChatTurn(role="assistant", text=note)]
    res = ask(question, answer, history=history)
    assert res["reply"] == f"{answer}\n\n{note}" and res["needs_professional"]


@pytest.mark.parametrize(
    "question",
    ["그럼 지켜봐도 돼요?", "내일 병원 가도 돼요?", "내일 가도 돼요?", "병원 안 가도 돼요?", "좀 더 두고 볼까요?"],
)
@pytest.mark.parametrize("category", ["home_care", "medication_use"])
def test_asking_to_wait_after_the_note(question, category):
    history = [ChatTurn(role="user", text="변이 까매요"), ChatTurn(role="assistant", text=STOOL_NOTE)]
    assert ask(question, "네, 괜찮아요.", category, history=history)["reply"] == STOOL_NOTE


def test_asking_to_wait_without_the_note_is_answered():
    assert ask("콧물은 지켜봐도 돼요?", "네, 괜찮아요.")["reply"] == "네, 괜찮아요."
