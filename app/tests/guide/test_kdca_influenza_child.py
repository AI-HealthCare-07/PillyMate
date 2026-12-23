"""질병관리청 「인플루엔자」(5232) 원문이 독감(J10·J11) 아이에게 나갈 때 맞지 않는 문장을 뺀다.

- 기침이 심하면 코데인 약을 쓸 수 있다는 문장: 식약처 허가사항에서 디히드로코데인 복합제(코데날정 등)는 12세 미만 소아 금기다.
  약 안내는 약 카드 몫이라 DROP_WORDS('코데인'·'기침 억제제')로 문장째 뺀다.
- 백신 이상반응·길랑-바레 문장: 생활 안내가 아니라 접종 안내라 J10·J11 줄의 focus.exclude로 뺀다.
가이드(doc_items)와 챗봇(kdca_doc_passages)을 같이 본다.
"""

import pytest

from app.services.chat.rag import kdca_doc_passages
from app.services.guide.kdca_doc_map import docs_for
from app.services.guide.kdca_home_care import doc_items, load_prefetched, unsuitable_for_child

AGES = (1, 5, 12)
CODES = ("J10", "J11")  # J100·J108·J110·J118(폐렴 등 동반)은 연결표에서 문서를 붙이지 않는다

NEVER_SHOWN = (
    "기침은 대부분 자연스럽게 좋아지기 때문에 기침 억제제는 필요하지 않지만, 기침이 너무 심하다면 코데인이 들어있는 약을 사용할 수 있습니다.",
    "가장 흔한 이상반응은 접종부위의 국소반응입니다.",
    "길랑-바레 증후군은 1977년 이후에서는 발생 빈도가 매우 낮습니다.",
)
NEVER_WORDS = ("코데인", "기침 억제제", "이상반응", "길랑")


def _docs(code: str, age: int):
    docs = docs_for([code], age)
    assert [d.sn for d in docs] == [5232], (code, age)
    return docs


def test_prefetched_influenza_still_has_the_sentences():
    # 원문에 문장이 그대로 있어야 아래 테스트가 의미가 있다 (원문이 바뀌면 이 테스트부터 깨진다)
    text = " ".join(s["text"] for s in load_prefetched()["5232"]["sections"])
    assert all(s in text for s in NEVER_SHOWN)


@pytest.mark.parametrize("code", CODES)
@pytest.mark.parametrize("age", AGES)
def test_guide_candidates_drop_codeine_and_vaccine_reaction(code, age):
    pre = load_prefetched()
    for d in _docs(code, age):
        texts = [item["text"] for _, _, item in doc_items(d, pre[str(d.sn)], age * 12)]
        assert texts, (code, age)  # 휴식·수분 같은 집에서 돌보기 문장은 남는다
        assert "급성기 동안에는 충분한 휴식을 취하고 물을 많이 마십니다." in texts
        assert [w for t in texts for w in NEVER_WORDS if w in t] == [], (code, age)


@pytest.mark.parametrize("code", CODES)
@pytest.mark.parametrize("age", AGES)
def test_chat_passages_drop_codeine_and_vaccine_reaction(code, age):
    pre = load_prefetched()
    for d in _docs(code, age):
        texts = [p.text for p in kdca_doc_passages(d.sn, pre[str(d.sn)], d, age * 12)]
        assert texts, (code, age)
        assert [s for t in texts for s in NEVER_SHOWN if s in t] == [], (code, age)


def test_codeine_sentence_dropped_for_any_document():
    # 연결표 줄과 상관없이 (J09 등 같은 문서를 받는 다른 코드도) 코데인 문장은 빠진다
    assert unsuitable_for_child(NEVER_SHOWN[0], 60)
    assert unsuitable_for_child(NEVER_SHOWN[0], None)
