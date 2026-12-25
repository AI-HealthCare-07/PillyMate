"""소아 다빈도 2묶음(25개) 질병관리청 문서 연결 — 검수 근거: docs/drug-data/references/2026-12-13_질병관리청_소아다빈도_검수_thgPwls98.md

가이드(doc_items)와 챗봇(kdca_doc_passages)에 실제로 나가는 문장을 만 1·3·5·8·15세로 확인한다.
"""

import pytest

from app.services.chat.rag import kdca_doc_passages
from app.services.guide.kdca_doc_map import docs_for, load_map
from app.services.guide.kdca_home_care import doc_items, load_prefetched

AGES = (1, 3, 5, 8, 15)

BATCH2 = "J39 J36 H04 H01 P59 M79 B07 K03 L85 J35 L02 N39 S60 N48 K30 S53 L04 S03 Q21 S90 L29 R21 L28 Q38 A04".split()

LINKED = {
    "B07": 6537,  # 사마귀 (초안은 후보 없음)
    "S534": 5441,  # 팔꿈치는 염좌 4자리만
    "S5340": 5441,
    "S032": 6704,  # 치아 탈구만 치아외상
    "S0320": 6704,
    "L02": 5779,  # 연조직염과 종기 (6493 종기는 나이 근거 없음)
    "L021": 5779,
    "L0280": 5779,
}

# 위 코드 문서를 받으면 오안내가 되는 세부 코드 (응급도·병이 다름)
BLOCKED = (
    "A63 A630 "  # 항문생식기 사마귀: 병명 글자로 6537을 받지 않게
    "S53 S530 S531 S532 S533 "  # 요골머리 탈구(아이 팔꿈치 빠짐)·탈구·인대 파열
    "S03 S030 S031 S033 S035 "  # 턱 탈구·코 중격. 턱 염좌 S034는 12-25에 염좌 문서를 연결
    "L020 L0200"  # 얼굴 농양
).split()

# 제외 18개 + 보류였다가 제외로 정한 3개(Q21, R21, N39)와 응급도가 다른 세부 코드
EXCLUDED = (
    "J39 J390 J36 H04 H01 P59 M79 K03 L85 J35 J350 N39 N390 S60 N48 K30 L04 Q21 Q210 S90 L29 R21 L28 Q38 A04 A043 A047"
).split()

# 어느 나이에도 나가면 안 되는 말: 생식기·성 접촉·시술·약
NEVER_SHOWN = (
    "항문생식기", "콘딜로마", "성적", "냉동", "액화", "이미퀴모드", "디페닐", "콘돔", "생식기",
    "양성자펌프", "제산제", "술, 담배",
)  # fmt: skip


def sns(code, age):
    return [d.sn for d in docs_for([code], age)]


def guide_sentences(code, age):
    pre = load_prefetched()
    return [item["text"] for d in docs_for([code], age) for _, _, item in doc_items(d, pre[str(d.sn)], age * 12)]


def test_batch2_rows_are_all_reviewed():
    entries = load_map()
    assert [c for c in BATCH2 if c not in entries] == []


@pytest.mark.parametrize("age", AGES)
@pytest.mark.parametrize(("code", "sn"), LINKED.items())
def test_confirmed_codes_link_their_document(code, sn, age):
    assert sns(code, age) == [sn]


@pytest.mark.parametrize("code", BLOCKED + EXCLUDED)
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


@pytest.mark.parametrize("sn", sorted(set(LINKED.values())))
def test_chatbot_name_lookup_uses_the_same_filter(sn, monkeypatch):
    # 처방에 코드가 없으면 챗봇은 병명 글자로 문서를 찾는다. 그때도 연결표의 넣을 말·뺄 말이 걸려야 한다
    from app.services.chat import rag
    from app.services.guide import kdca_home_care

    # 챗봇은 병명 찾기를 가이드(kdca_home_care.docs_by_name)와 같이 쓴다 (#181)
    monkeypatch.setattr(kdca_home_care, "docs_from_text", lambda *_a, **_k: [sn])
    for age in AGES:
        texts = [p.text for p in rag.kdca_passages([], age * 12, False, "진단")]
        assert texts, (sn, age)
        assert [w for t in texts for w in NEVER_SHOWN if w in t] == [], (sn, age)


def test_warts_tell_parents_children_often_clear_on_their_own():
    texts = guide_sentences("B07", 5)
    assert any("어린이에서 자연스럽게 없어지는" in t for t in texts)
    assert any("직접 접촉하지 않도록" in t for t in texts)


def test_knocked_out_tooth_goes_to_dentist_in_milk_or_saline():
    texts = guide_sentences("S032", 8)
    assert any("우유" in t and "식염수" in t and "치과" in t for t in texts)
