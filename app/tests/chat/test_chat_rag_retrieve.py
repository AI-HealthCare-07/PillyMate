"""챗봇 문단 찾기 방법 고르기 (rag.retrieve: bm25 / vector / hybrid)와 벡터 DB 미리 채우기 범위 (rag.all_passages).

벡터 DB는 가짜(정해 둔 순위를 돌려줌)로 바꿔 끼운다. 진짜 Chroma·임베딩은 test_chat_vector_store.py에서 본다.
"""

from typing import Any

import pytest
from pydantic import ValidationError

from app.core import config
from app.core.config import Config
from app.services.chat import bot, rag, vector_store
from app.services.chat.rag import Passage, all_passages, collect_passages, retrieve, rrf, search
from app.services.chat.vector_store import passage_key
from app.services.guide import unreviewed_drug_reference as udr
from app.services.guide.kdca_doc_map import DIAGNOSIS_WORDS, load_map
from app.tests.chat.test_chat_bot import GUIDE, RX

NOSE = Passage("K1101-1", "kdca", "비부비동염", "치료", "생리식염수 코 세척은 비부비동염 치료에 중요합니다.")
FEVER = Passage("K6951-1", "kdca", "발열", "가정 관리", "열이 나면 옷을 가볍게 입히고 물을 자주 마시게 합니다.")
BEDDING = Passage(
    "K1101-2", "kdca", "비부비동염", "예방", "집먼지진드기를 줄이려면 이불과 베개를 자주 빨아 햇볕에 말립니다."
)
STORE = Passage("M1-1", "mfds", "타이레놀", "보관", "밀폐용기, 실온 보관.")
ALL = [NOSE, FEVER, BEDDING, STORE]


class FakeStore:
    """정해 둔 순서로 (유사도, 문단)을 돌려주는 가짜 벡터 DB. 받은 min_similarity를 적어 둔다."""

    def __init__(self, order: list[Passage], fail: bool = False) -> None:
        self.order = order
        self.fail = fail
        self.min_similarity: float | None = None

    def search(self, query: str, passages: list[Passage], min_similarity: float = 0.0) -> list[tuple[float, Any]]:
        if self.fail:
            raise TimeoutError("임베딩 API 시간 초과")
        self.min_similarity = min_similarity
        return [(0.9 - i * 0.1, p) for i, p in enumerate(self.order) if p in passages]


@pytest.fixture
def fake_store(monkeypatch: pytest.MonkeyPatch):
    def use(store: FakeStore | None) -> None:
        monkeypatch.setattr(vector_store, "get_store", lambda: store)

    return use


# ---------------------------------------------------------------- 방법 고르기
def test_default_mode_is_bm25_and_does_not_open_vector_db(monkeypatch):
    assert config.CHAT_RAG_MODE == "bm25"  # 비교 실험 전까지 지금과 같게

    def boom() -> None:
        raise AssertionError("bm25에서는 벡터 DB를 열지 않아요")

    monkeypatch.setattr(vector_store, "get_store", boom)
    assert retrieve("코 세척은 어떻게 해요", ALL) == search("코 세척은 어떻게 해요", ALL)
    # 코드가 모르는 mode를 넘기면 벡터 DB를 열지 않고 bm25로 (.env 오타는 아래 테스트처럼 켤 때 막힌다)
    assert retrieve("코 세척은 어떻게 해요", ALL, mode="Hybrid") == search("코 세척은 어떻게 해요", ALL)


def test_typo_in_env_stops_the_server_at_startup():
    """.env의 CHAT_RAG_MODE 오타는 서버를 켤 때 바로 알 수 있게 설정 검사에서 멈춘다 (#158 리뷰)."""
    with pytest.raises(ValidationError, match="bm25"):
        Config(CHAT_RAG_MODE="Hybrid")


def test_vector_mode_uses_meaning_order_and_min_similarity(fake_store, monkeypatch):
    store = FakeStore([BEDDING, NOSE, FEVER, STORE])
    fake_store(store)
    monkeypatch.setattr(config, "CHAT_VECTOR_MIN_SIMILARITY", 0.35)
    # 글자가 거의 안 겹치는 질문: BM25는 못 찾지만 벡터 DB가 뜻으로 찾은 순서를 쓴다
    assert search("잠자리 청결", ALL) == []
    assert retrieve("잠자리 청결", ALL, mode="vector") == [BEDDING, NOSE, FEVER]
    assert store.min_similarity == 0.35


def test_hybrid_merges_bm25_and_vector_with_rrf(fake_store):
    fake_store(FakeStore([BEDDING, FEVER, NOSE, STORE]))
    question = "코 세척은 어떻게 해요"
    assert search(question, ALL)[0] == NOSE  # BM25 1등
    got = retrieve(question, ALL, k=2, mode="hybrid")
    # BM25 1등(NOSE, 벡터 3등)과 벡터 1등(BEDDING, BM25에는 없음)이 함께 올라온다
    assert set(got) == {NOSE, BEDDING}


def test_falls_back_to_bm25_when_vector_db_cannot_open(fake_store):
    fake_store(None)
    question = "코 세척은 어떻게 해요"
    for mode in ("vector", "hybrid"):
        assert retrieve(question, ALL, mode=mode) == search(question, ALL)


def test_falls_back_to_bm25_when_vector_search_fails(fake_store, monkeypatch):
    fake_store(FakeStore(ALL, fail=True))
    logged: list[str] = []
    monkeypatch.setattr(rag.logger, "exception", lambda msg, *a, **k: logged.append(msg))
    question = "코 세척은 어떻게 해요"
    assert retrieve(question, ALL, mode="hybrid") == search(question, ALL)
    assert logged and "BM25로 답해요" in logged[0]


def test_empty_question_or_passages_skip_vector_db(fake_store):
    fake_store(FakeStore(ALL, fail=True))  # 불리면 실패하는 가짜
    assert retrieve("  ", ALL, mode="vector") == []
    assert retrieve("코 세척", [], mode="vector") == []


def test_rrf_adds_reciprocal_ranks_and_keeps_first_seen_order_on_ties():
    a, b, c = NOSE, FEVER, BEDDING
    # a: 1등+2등, b: 2등+1등 → 같은 점수 → 첫 순위표에서 먼저 나온 a
    assert rrf([[a, b], [b, a]]) == [a, b]
    # 양쪽 2등(b)이 한쪽 1등(a, c)보다 앞: 2/62 > 1/61
    assert rrf([[a, b], [c, b]])[0] == b
    # 한쪽 1등 + 다른 쪽 3등이 양쪽 2등보다 살짝 앞: 1/61 + 1/63 > 2/62
    assert rrf([[a, b, c], [c, b, a]]) == [a, c, b]


def test_answer_chat_uses_retrieve(monkeypatch):
    called: list[str] = []

    def fake_retrieve(query: str, passages: list[Passage], *args: Any, **kwargs: Any) -> list[Passage]:
        called.append(query)
        return [NOSE]

    monkeypatch.setattr(bot, "retrieve", fake_retrieve)
    seen: dict[str, Any] = {}

    def llm(system: list[str], messages: list[dict[str, Any]]) -> dict[str, Any]:
        seen["last"] = messages[-1]["content"]
        return {"answer": "코 세척 방법이에요.", "category": "home_care", "quote_ids": []}

    bot.answer_chat(GUIDE, RX, "코 세척은 어떻게 해요?", call_llm=llm, passages=ALL)
    assert called == ["코 세척은 어떻게 해요?"]
    assert "K1101-1" in seen["last"]


# ---------------------------------------------------------------- 미리 채우기 범위
def real_prefetched():
    """conftest가 미리 받은 식약처 파일을 비워 두므로, 미리 채우기 범위를 볼 때는 실제 파일을 쓴다."""
    return udr.load_prefetched(udr.PREFETCHED_PATH)


@pytest.fixture(scope="module")
def indexed_keys() -> set[str]:
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(udr, "default_prefetched", real_prefetched)
        return {passage_key(p) for p in all_passages()}


AGES = [None, 5, 23, 24, 40, 155, 156, 200]  # 나이 거르기가 갈리는 24·156개월 앞뒤


def test_all_passages_cover_every_kdca_passage_the_chatbot_makes(indexed_keys):
    codes = [code for code, e in load_map().items() if e["match"] != "none"]
    missing = []
    for code in codes:
        for age in AGES:
            for diagnosis in (None, "알레르기"):
                for p in collect_passages([code], age, diagnosis, []):
                    if passage_key(p) not in indexed_keys:
                        missing.append((code, age, p.id))
    for diagnosis in [
        *DIAGNOSIS_WORDS,
        "중이염",
        "천식",
        "목 염좌",
        "어깨 염좌",
    ]:  # 질병분류기호 없이 진단명 글자로 찾을 때
        for age in AGES:
            for p in collect_passages([], age, diagnosis, []):
                if passage_key(p) not in indexed_keys:
                    missing.append((diagnosis, age, p.id))
    assert missing == []


def test_all_passages_cover_mfds_passages_whatever_the_prescription_name(indexed_keys, monkeypatch):
    monkeypatch.setattr(udr, "default_prefetched", real_prefetched)
    seqs = list(real_prefetched().items)[:300]
    # 처방전에 적힌 이름은 품목 이름과 다를 수 있다 (열쇠에 제목이 없어 같은 문단으로 본다)
    # 맨 앞: 같은 성분 다른 제품 문서 (보관 문단을 뺀 쪽). 같은 품목은 한 번만 쓰므로 먼저 둔다
    meds: list[dict[str, Any]] = [{"name": "페니라민", "route": "내복"}]
    meds += [{"name": f"처방전 이름 {i}", "item_seq": seq} for i, seq in enumerate(seqs)]
    passages = collect_passages([], None, None, meds)
    assert any("같은 성분 다른 제품" in p.title for p in passages)
    assert len([p for p in passages if p.source == "mfds"]) > 1000
    assert [p.id for p in passages if passage_key(p) not in indexed_keys] == []
