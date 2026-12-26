"""관계없는 원문 인용 빼기, '옮아요?' 질문에서 전염·손씻기 문단 찾기 (확인 10의 41번)"""

import pytest

from app.services.chat.rag import Passage, check_quote_ids, collect_passages, search, with_source_words

TITLE = "급성 바이러스 위장관염"
WASH = Passage("K6756-2", "kdca", TITLE, "예방 및 예방접종", "1) 손씻기 물과 비누로 흐르는 물에 30초 이상 씻습니다.")
NORO = Passage(
    "K6756-4", "kdca", TITLE, "예방 및 예방접종", "노로바이러스 감염증이 의심되는 사람의 구토가 묻은 곳은 닦습니다."
)
NOSE = Passage("K1101-16", "kdca", "비부비동염", "치료", "생리식염수 코 세척은 만성 비부비동염 치료에 중요합니다.")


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
        ("손은 얼마나 씻겨요?", "비누로 30초 이상 씻겨 주세요.", WASH, True),
    ],
)
def test_quote_must_answer_the_question(question, answer, passage, kept):
    assert check_quote_ids([passage.id], answer, question, [passage]) == ([passage.id] if kept else [])


@pytest.mark.parametrize(
    "question", ["장염은 다른 아이한테 옮아요?", "동생한테 감기 안 옮기려면 어떻게 해요?", "결막염 가족한테도 옮나요"]
)
def test_contagion_question_uses_source_words(question):
    assert "전염" in with_source_words(question)


@pytest.mark.parametrize("question", ["약통에 옮겨 담아도 돼요?", "코 세척은 어떻게 해요?"])
def test_other_question_is_unchanged(question):
    assert with_source_words(question) == question


def test_contagion_finds_hand_washing():
    found = search("장염은 다른 아이한테 옮아요?", collect_passages(["A09"], 40, "장염", []))
    assert "K6756-2" in [p.id for p in found]
