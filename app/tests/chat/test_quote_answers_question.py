"""관계없는 원문 인용 빼기, '옮아요?' 질문에서 전염·손씻기 문단 찾기 (확인 10의 41번)"""

import pytest

from app.services.chat.bot import answer_chat
from app.services.chat.rag import (
    Passage,
    check_quote_ids,
    collect_passages,
    search,
    with_source_words,
    without_unconfirmed_cause,
)

TITLE = "급성 바이러스 위장관염"
WASH = Passage("K6756-2", "kdca", TITLE, "예방 및 예방접종", "1) 손씻기 물과 비누로 흐르는 물에 30초 이상 씻습니다.")
NORO = Passage(
    "K6756-4", "kdca", TITLE, "예방 및 예방접종", "노로바이러스 감염증이 의심되는 사람의 구토가 묻은 곳은 닦습니다."
)
NOSE = Passage("K1101-16", "kdca", "비부비동염", "치료", "생리식염수 코 세척은 만성 비부비동염 치료에 중요합니다.")


def _text(passages: list[Passage]) -> str:
    return "\n".join(p.text for p in passages)


@pytest.mark.parametrize(
    ("question", "answer", "passage", "kept"),
    [
        (
            "장염인데 다음 주 예방접종 맞아도 돼요?",
            "예방접종 일정은 처방 내용에 없어서 제가 판단해 드릴 수 없어요. 흐르는 물에 비누로 30초 이상 손을 씻어 주세요.",
            WASH,
            False,
        ),
        ("코 세척은 어떻게 해요?", "코 세척은 처방 내용에 없어서 약사에게 확인해 주세요.", NOSE, True),
        ("이거 노로바이러스예요?", "무슨 병인지는 제가 판단해 드릴 수 없어요. 묻은 곳은 닦아 주세요.", NORO, True),
        (
            "장염은 다른 아이한테 옮아요?",
            "처방 내용에는 없지만 장염은 다른 아이에게 옮을 수 있어요. 비누로 30초 이상 손을 씻어 주세요.",
            WASH,
            True,
        ),
        ("손은 얼마나 씻겨요?", "비누로 30초 이상 씻겨 주세요.", WASH, True),
    ],
)
def test_quote_must_answer_the_question(question, answer, passage, kept):
    assert check_quote_ids([passage.id], answer, question, [passage]) == ([passage.id] if kept else [])


@pytest.mark.parametrize(
    "question",
    [
        "장염은 다른 아이한테 옮아요?",
        "동생한테 감기 안 옮기려면 어떻게 해요?",
        "결막염 가족한테도 옮나요",
        "눈병 옮아요?",
    ],
)
def test_contagion_question_uses_source_words(question):
    assert "전염" in with_source_words(question)


@pytest.mark.parametrize(
    "question",
    [
        "약통에 옮겨 담아도 돼요?",
        "코 세척은 어떻게 해요?",
        "약을 작은 병에 옮겨도 돼요?",
        "젖병에 옮겨 먹여도 돼요?",
        "병원을 옮기면 약도 바뀌어요?",
    ],
)
def test_other_question_is_unchanged(question):
    assert with_source_words(question) == question


def test_contagion_finds_hand_washing():
    found = search("장염은 다른 아이한테 옮아요?", collect_passages(["A09"], 40, "장염", []))
    assert "K6756-2" in [p.id for p in found]


@pytest.mark.parametrize(
    ("diagnosis", "question", "shown"),
    [
        ("장염", "장염은 다른 아이한테 옮아요?", False),
        (None, "언제까지 옮아요?", False),
        ("노로바이러스 장염", "언제까지 옮아요?", True),
        ("장염", "노로바이러스면 언제까지 옮아요?", True),
    ],
)
def test_norovirus_only_passage_needs_norovirus(diagnosis, question, shown):
    """원인을 모르는 장염에 노로바이러스 기준(증상 뒤 2일)을 주지 않는다. 손 씻기 문단은 늘 남는다."""
    text = _text(without_unconfirmed_cause(collect_passages(["A09"], 40, "장염", []), diagnosis, question))
    assert ("최소 2일까지" in text) is shown
    assert "손씻기" in text


@pytest.mark.parametrize("months", [2, 12, 23, 24, 40, 60, 150, None])
def test_norovirus_rule_is_cut_at_every_age(months):
    """나이에 따라 문단이 나뉘는 자리가 달라도 노로바이러스 구간만 빠진다 (#303 리뷰: 24개월 미만에서 거꾸로 됨)."""
    raw = collect_passages(["A09"], months, "장염", [])
    kept = without_unconfirmed_cause(raw, "장염", "언제까지 옮아요?")
    assert "최소 2일까지" in _text(raw)
    text = _text(kept)
    assert "최소 2일까지" not in text
    assert "노로바이러스에 감염된 경우" not in text
    for other in ("손씻기", "안전한 음식 준비", "가열 후 섭취", "매개물의 세척과 소독"):
        assert other in text
    # 남은 글은 원문에서 이어진 구간 그대로다
    assert all(any(p.text in q.text for q in raw) for p in kept)


def test_answer_does_not_get_norovirus_rule():
    seen = []

    def call_llm(system, messages):
        seen.append(messages[-1]["content"])
        return {"answer": "비누로 30초 이상 손을 씻어 주세요.", "category": "home_care", "danger_signs": [],
                "other_child": False, "quote_ids": ["K6756-2"]}  # fmt: skip

    out = answer_chat(
        {"title": "장염", "detail": {"medications": []}},
        {},
        "장염은 다른 아이한테 옮아요?",
        call_llm=call_llm,
        passages=collect_passages(["A09"], 40, "장염", []),
    )
    assert "노로바이러스에 감염된 경우" not in seen[0]
    assert "손씻기" in out["reply"]


@pytest.mark.parametrize(("codes", "shown"), [(["A08.1"], True), (["A081"], True), (["A09"], False), ([], False)])
def test_norovirus_code_allows_the_passage(codes, shown):
    """쉬운 병명 '장염'으로 저장됐어도 처방 코드가 노로바이러스(A08.1)면 문단을 쓴다 (#303 리뷰)."""
    passages = collect_passages(["A09"], 40, "장염", [])
    kept = without_unconfirmed_cause(passages, "장염", "언제까지 옮아요?", codes=codes)
    assert ("최소 2일까지" in _text(kept)) is shown
