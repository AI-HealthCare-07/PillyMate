"""처방 기록을 묻는 질문: 기간 찾기, 목록으로 답할 질문 고르기, 목록 만들기 (rx_history). DB·LLM 없이 돈다."""

import time
from datetime import date

import pytest

from app.dtos.chat import ChatTurn
from app.services.chat.bot import CRISIS_NOTE, answer_chat, chat_context
from app.services.chat.rx_history import RxRecord, asked_records, find_period, mentions_records, records_reply

TODAY = date(2026, 12, 28)
CURRENT = RxRecord(3, date(2026, 12, 20), True, "급성 인두염", ("암브로콜시럽", "어린이부루펜시럽"))
RECORDS = [
    RxRecord(1, date(2026, 10, 5), True, "장염", ("스멕타현탁액",)),
    RxRecord(2, date(2026, 12, 3), False, None, ("세토펜현탁액",)),
    CURRENT,
]


@pytest.mark.parametrize(
    ("question", "spans"),
    [
        ("12월에 받은 약", [("2026-12-01", "2026-12-31")]),
        ("지난 한 달 동안 받은 약", [("2026-11-28", "2026-12-28")]),
        ("지난달에 받은 약", [("2026-11-01", "2026-11-30")]),
        ("10월부터 12월까지 받은 약", [("2026-10-01", "2026-12-31")]),
        ("10~12월 처방", [("2026-10-01", "2026-12-31")]),
        ("11월부터 2월까지 받은 약", [("2025-11-01", "2026-02-28")]),
        ("작년 10월부터 12월까지 받은 약", [("2025-10-01", "2025-12-31")]),
        ("12월 3일부터 10일까지 받은 약", [("2026-12-03", "2026-12-10")]),
        ("11월부터 지금까지 받은 약", [("2026-11-01", "2026-12-28")]),
        ("작년 10월, 11월 처방", [("2025-10-01", "2025-10-31"), ("2025-11-01", "2025-11-30")]),
        ("최근 2주 처방", [("2026-12-14", "2026-12-28")]),
        ("2026.12.01~2026.12.20 처방", [("2026-12-01", "2026-12-20")]),
        ("작년 처방", [("2025-01-01", "2025-12-31")]),
        ("지난주 처방", [("2026-12-21", "2026-12-27")]),
    ],
)
def test_find_period(question, spans):
    period = find_period(question, TODAY)
    assert period is not None
    assert [(a.isoformat(), b.isoformat()) for a, b in period.spans] == spans


@pytest.mark.parametrize(
    "question",
    ["13월에 받은 약", "12월 32일 처방", "3일치 약", "12개월 아기 약", "하루 3번 먹는 약", "한 달에 한 번 받은 약", ""],
)
def test_no_period(question):
    assert find_period(question, TODAY) is None


def test_month_back_from_the_31st_and_new_year():
    period = find_period("지난 한 달 처방", date(2027, 3, 31))
    assert period and period.spans == ((date(2027, 2, 28), date(2027, 3, 31)),)
    # 1월에 물은 12월은 지난해 12월이다
    period = find_period("12월 처방", date(2027, 1, 2))
    assert period and period.spans == ((date(2026, 12, 1), date(2026, 12, 31)),)


@pytest.mark.parametrize(
    ("question", "ids"),
    [
        ("하윤이가 12월에 진료받은 병에 대해 설명해줘.", [2, 3]),
        ("김하윤이 지난 한 달 처방받은 약 알려줘", [2, 3]),
        ("10월부터 12월까지 처방받은 약에 대해 알려주세요", [1, 2, 3]),
        ("처방 이력 알려줘", [1, 2, 3]),
        ("지난 처방 병명이 뭐였어요?", [1, 2]),
        ("9월에 받은 약 있어요?", []),
        ("하윤이가 그동안 아팠던 병 다 알려줘", [1, 2, 3]),
        ("하윤이가 저번에 무슨 병이었는지 쉽게 설명해줘", [1, 2]),
        ("지난번에 받은 약이 뭐였더라?", [1, 2]),
        ("하윤이 지금 처방 병명이 뭐야?", [3]),
    ],
)
def test_asked_records(question, ids):
    asked = asked_records(question, RECORDS, CURRENT.id, "김하윤", TODAY)
    assert asked is not None
    assert [r.id for r in asked[0]] == ids


@pytest.mark.parametrize(
    "question",
    [
        "지난 한 달 처방약 부작용 알려줘",
        "12월에 받은 약 또 먹여도 돼요?",
        "지난번 기침약 남은 거 또 먹여도 돼요?",
        "처방받은 약 뭐야?",
        "지금 처방 약 알려줘",
        "형이 지난달에 받은 약 알려줘",
        "12월에 열이 났는데 약 먹여요?",
        "이번 주 약 다 먹었어요",
        "지난 처방 용량 알려줘",
        "12월에 진료받은 병이 옮는지 알려줘",
        "서준이 지난달 처방 알려줘",  # 지금 고른 아이의 이름이 아니다
    ],
)
def test_other_questions_go_to_llm(question):
    assert asked_records(question, RECORDS, CURRENT.id, "김하윤", TODAY) is None


@pytest.mark.parametrize("word", ["이", "지금까지", "받은거", "12월", "지난"])
def test_long_repeated_question_is_checked_quickly(word):
    """아는 말이 되풀이되고 끝에 모르는 말이 붙어도 서버를 멈추지 않는다 (#333 리뷰)."""
    question = ("약 " + word * 500)[:499] + "쿵"
    start = time.perf_counter()
    assert asked_records(question, RECORDS, CURRENT.id, "김하윤", TODAY) is None
    assert time.perf_counter() - start < 1


def test_records_reply():
    reply = records_reply(RECORDS, "2026년")
    assert "(2026년, 3건)" in reply
    assert reply.index("2026년 12월 20일") < reply.index("2026년 12월 3일") < reply.index("2026년 10월 5일")
    assert "- 병명: 급성 인두염\n- 약: 암브로콜시럽, 어린이부루펜시럽" in reply
    assert "12월 3일 (처방일이 없어 올린 날)\n- 병명: 적힌 병명 없음" in reply
    assert "그 기간(2026년 9월)에 등록된 처방이 없어요." in records_reply([], "2026년 9월")


def _llm(system, messages):
    return {"answer": "처방 내용을 확인해 주세요.", "category": "medication_use"}


def test_urgent_talk_is_not_replaced_by_the_list():
    rx = {"history_reply": "목록"}
    assert answer_chat({}, rx, "12월에 받은 약 알려줘", call_llm=_llm)["reply"] == "목록"
    # 약을 많이 먹었거나 자해를 말하던 중이면 목록으로 끝내지 않고 LLM과 안내에 맡긴다
    for said in ("약을 실수로 두 번 먹였어요", "죽고 싶어요"):
        out = answer_chat({}, rx, "12월에 받은 약 알려줘", [ChatTurn(role="user", text=said)], call_llm=_llm)
        assert "목록" not in out["reply"]
    assert CRISIS_NOTE in out["reply"]


def test_llm_is_told_when_prescriptions_are_left_out():
    note = "다른 처방은 모두 7건"
    assert chat_context({}, {"past_prescriptions_note": note})["past_prescriptions_note"] == note
    assert "past_prescriptions_note" not in chat_context({}, {})


def test_name_note_only_for_this_child():
    def child(named):
        return chat_context({}, {}, {"age_text": "5살", "named_child": named})["child"]

    assert "이름을 모른다거나" in child("this")["name_note"]
    assert all("name_note" not in child(x) for x in ("other", "maybe_other", "likely_this", None))


def test_history_rule_only_when_records_are_mentioned():
    for question in (
        "저번에 받은 약 중에 졸린 약 있어요?",
        "12월에 받은 약 졸려요?",
        "지금 처방 병명이 옮는 병이에요?",
        "12월에 병원 갔을 때 뭐래요?",
        "지난달에 무슨 약 먹었는데 졸렸어요?",
    ):
        assert mentions_records(question, find_period(question, TODAY))
    for question in (
        "누나 해열제는 몇 mL예요?",
        "약은 언제 먹여요?",
        # 기간만 있고 지난 처방을 묻지 않는다 (#333 리뷰)
        "3일 동안 약을 먹였는데 열이 안 떨어져요",
        "3일 동안 열이 나는데 병원 가야 해요?",
        "12월 30일에 예방접종해도 돼요?",
    ):
        assert not mentions_records(question, find_period(question, TODAY))
    assert "history_rule" not in chat_context({}, {})
