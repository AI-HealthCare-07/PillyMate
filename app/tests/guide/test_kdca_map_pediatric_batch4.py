"""소아 다빈도 4묶음(8개) 질병관리청 문서 연결 — 검수 근거: docs/references/질병관리청 문서 연결표 검수_소아다빈도.md

가이드(doc_items)와 챗봇(kdca_doc_passages)에 실제로 나가는 문장을 만 1·3·5·8·15세로 확인한다.
이 묶음으로 소아 다빈도 83개 검수가 끝나서, 연결표에 `todo` 줄이 남지 않았는지도 본다.
"""

import json

import pytest

from app.services.chat.rag import kdca_doc_passages
from app.services.guide.kdca_doc_map import MAP_PATH, docs_for, load_map
from app.services.guide.kdca_home_care import doc_items, load_prefetched

AGES = (1, 3, 5, 8, 15)

BATCH4 = "M76 L60 R42 S43 L73 F32 G43 N94".split()

LINKED = {
    "G43": 6557,  # 편두통
    "G430": 6557,
    "G431": 6557,
    "G438": 6557,
}

# 편두통지속상태·합병된 편두통은 응급 진료 대상
BLOCKED = ("G432", "G433")

# 제외 5개 + 보류였다가 제외로 정한 L60·F32
EXCLUDED = "M76 L60 R42 S43 S430 L73 F32 N94".split()

# 어느 나이에도 나가면 안 되는 말: 약 이름·피임·시술
NEVER_SHOWN = ("트립탄", "mg", "경구피임", "자궁내", "페놀", "전기소작", "콘돔", "생식기")


def sns(code, age):
    return [d.sn for d in docs_for([code], age)]


def guide_sentences(code, age):
    pre = load_prefetched()
    return [item["text"] for d in docs_for([code], age) for _, _, item in doc_items(d, pre[str(d.sn)], age * 12)]


def test_batch4_rows_are_all_reviewed():
    entries = load_map()
    assert [c for c in BATCH4 if c not in entries] == []


def test_no_todo_rows_left_in_the_map():
    rows = json.loads(MAP_PATH.read_text(encoding="utf-8"))["entries"]
    assert [e["code"] for e in rows if e["status"] != "done"] == []


@pytest.mark.parametrize("age", AGES)
@pytest.mark.parametrize(("code", "sn"), LINKED.items())
def test_confirmed_codes_link_their_document(code, sn, age):
    assert sns(code, age) == [sn]


@pytest.mark.parametrize("code", BLOCKED + tuple(EXCLUDED))
def test_blocked_and_excluded_codes_get_no_document(code):
    for age in AGES:
        assert sns(code, age) == [], (code, age)


@pytest.mark.parametrize("code", LINKED)
def test_outgoing_guide_sentences_have_no_unsafe_words(code):
    for age in AGES:
        texts = guide_sentences(code, age)
        assert texts, (code, age)
        assert [(w, t) for t in texts for w in NEVER_SHOWN if w in t] == [], (code, age)


@pytest.mark.parametrize("code", LINKED)
def test_chatbot_passages_have_no_unsafe_words(code):
    pre = load_prefetched()
    for age in AGES:
        for d in docs_for([code], age):
            texts = [p.text for p in kdca_doc_passages(d.sn, pre[str(d.sn)], d, age * 12)]
            assert [w for t in texts for w in NEVER_SHOWN if w in t] == [], (code, age, d.sn)


def test_migraine_sends_headache_diary_and_sleep():
    texts = guide_sentences("G43", 15)
    assert any("두통 일기" in t for t in texts)
    assert any("충분한 수면" in t for t in texts)
