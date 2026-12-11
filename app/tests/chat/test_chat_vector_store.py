"""챗봇 벡터 DB (app/services/chat/vector_store.py): 진짜 Chroma에 가짜 임베딩을 붙여 저장·재사용·범위 제한을 본다.

Chroma(rag 의존성 그룹)가 없으면 건너뛴다. 임베딩 모델은 받지 않는다(글자 바이그램을 해시한 벡터).
OpenAI 임베딩은 가짜 클라이언트로 보낸 순서·묶음만 본다 (네트워크·키 없음).
"""

import hashlib
import math
from collections.abc import Sequence
from types import SimpleNamespace

import pytest

pytest.importorskip("chromadb")

import chromadb  # noqa: E402
from chromadb.config import Settings  # noqa: E402

from app.services.chat import vector_store  # noqa: E402
from app.services.chat.rag import Passage  # noqa: E402
from app.services.chat.vector_store import (  # noqa: E402
    OpenAIEmbedder,
    VectorStore,
    make_embedder,
    open_store,
    passage_key,
)

DIM = 64


class GramEmbedder:
    """글자 두 개 묶음을 해시해 세는 가짜 임베딩. 같은 말이 많을수록 가깝다. 몇 번 계산했는지 센다."""

    name = "test-grams"

    def __init__(self) -> None:
        self.embedded: list[str] = []

    def _vec(self, text: str) -> list[float]:
        v = [0.0] * DIM
        s = "".join(text.split())
        for i in range(len(s) - 1):
            v[int(hashlib.md5(s[i : i + 2].encode()).hexdigest(), 16) % DIM] += 1.0
        n = math.sqrt(sum(x * x for x in v)) or 1.0
        return [x / n for x in v]

    def embed_passages(self, texts: Sequence[str]) -> list[list[float]]:
        self.embedded += list(texts)
        return [self._vec(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._vec(text)


NOSE = Passage("K1101-1", "kdca", "비부비동염", "치료", "생리식염수 코 세척은 비부비동염 치료에 중요합니다.")
FEVER = Passage("K6951-1", "kdca", "발열", "가정 관리", "열이 나면 옷을 가볍게 입히고 물을 자주 마시게 합니다.")
STORE = Passage("M1-1", "mfds", "타이레놀", "보관", "밀폐용기, 실온 보관.")


def memory_store(embedder: GramEmbedder) -> VectorStore:
    client = chromadb.EphemeralClient(settings=Settings(anonymized_telemetry=False, allow_reset=True))
    client.reset()
    return VectorStore(client, embedder)


def test_search_ranks_by_meaning_and_returns_similarity():
    store = memory_store(GramEmbedder())
    ranked = store.search("코 세척은 어떻게 해요", [FEVER, NOSE, STORE])
    assert ranked[0][1] == NOSE
    sims = [s for s, _ in ranked]
    assert sims == sorted(sims, reverse=True) and all(-1.0 <= s <= 1.0 for s in sims)


def test_same_passage_is_embedded_once():
    emb = GramEmbedder()
    store = memory_store(emb)
    assert store.ensure([NOSE, FEVER]) == 2
    assert store.ensure([NOSE, FEVER, STORE]) == 1  # 새로 본 STORE만
    store.search("열", [NOSE, FEVER, STORE])
    assert len(emb.embedded) == 3 and store.count() == 3


def test_search_only_within_given_passages():
    store = memory_store(GramEmbedder())
    store.ensure([NOSE, FEVER, STORE])  # 다른 처방의 문단이 이미 DB에 있어도
    ranked = store.search("코 세척", [FEVER, STORE])
    assert {p.id for _, p in ranked} == {"K6951-1", "M1-1"}


def test_min_similarity_drops_far_passages():
    store = memory_store(GramEmbedder())
    all_ranked = store.search("코 세척", [NOSE, FEVER, STORE])
    top = all_ranked[0][0]
    kept = store.search("코 세척", [NOSE, FEVER, STORE], min_similarity=top - 1e-6)
    assert [p for _, p in kept] == [NOSE]


def test_key_is_document_section_and_text():
    # 같은 원문의 같은 문단이면 문단 순번(-1, -3)이 달라도 같은 열쇠 (나이 거르기로 순번이 밀려도 다시 계산하지 않게)
    assert passage_key(NOSE) == passage_key(Passage("K1101-3", "kdca", NOSE.title, NOSE.section, NOSE.text))
    assert passage_key(NOSE) != passage_key(Passage(NOSE.id, "kdca", NOSE.title, "다른 단락", NOSE.text))
    assert passage_key(NOSE) != passage_key(Passage("K6951-1", "kdca", NOSE.title, NOSE.section, NOSE.text))


def test_key_ignores_drug_name_written_on_prescription():
    """식약처 문단 제목에는 처방전의 약 이름이 들어간다. 표기가 달라도 같은 품목 문단이면 한 번만 저장한다."""
    text = "밀폐용기, 실온 보관."
    a = Passage("M199800766-3", "mfds", "코미시럽", "보관", text)
    b = Passage("M199800766-3", "mfds", "코미 시럽 100mL", "보관", text)
    c = Passage("M199800766-3", "mfds", "코미시럽 — 같은 성분 다른 제품(코미시럽) 정보", "보관", text)
    other_item = Passage("M200100163-3", "mfds", "코미시럽", "보관", text)
    assert passage_key(a) == passage_key(b) == passage_key(c)
    assert passage_key(a) != passage_key(other_item)

    emb = GramEmbedder()
    store = memory_store(emb)
    assert store.ensure([a]) == 1
    assert store.ensure([b, c]) == 0 and len(emb.embedded) == 1
    ranked = store.search("보관", [b])
    assert ranked[0][1] == b  # 돌려주는 문단은 지금 처방의 것(지금 이름)


def test_persists_on_disk(tmp_path):
    first = open_store(GramEmbedder(), str(tmp_path))
    first.ensure([NOSE, FEVER])
    emb = GramEmbedder()
    again = open_store(emb, str(tmp_path))  # 서버를 다시 켠 것처럼
    assert again.count() == 2
    assert again.ensure([NOSE, FEVER]) == 0 and emb.embedded == []


# ---------------------------------------------------------------- OpenAI 임베딩 (가짜 클라이언트, 네트워크 없음)
class FakeOpenAI:
    """embeddings.create만 흉내 낸다. 받은 묶음을 기록하고, 순서를 뒤집어 돌려줘서 index로 다시 맞추는지 본다."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, list[str]]] = []
        self.embeddings = self

    def create(self, model: str, input: list[str]):  # noqa: A002 — OpenAI SDK 인자 이름
        self.calls.append((model, list(input)))
        data = [SimpleNamespace(index=i, embedding=[float(len(t)), float(i)]) for i, t in enumerate(input)]
        return SimpleNamespace(data=list(reversed(data)))


def test_openai_embedder_keeps_order_and_batches(monkeypatch):
    monkeypatch.setattr(vector_store, "OPENAI_BATCH", 2)
    fake = FakeOpenAI()
    emb = OpenAIEmbedder("text-embedding-3-small", "", client=fake)
    vectors = emb.embed_passages(["가", "가나", "가나다"])
    assert vectors == [[1.0, 0.0], [2.0, 1.0], [3.0, 0.0]]  # 보낸 순서대로, 2개씩 나눠 보냄
    assert [len(batch) for _, batch in fake.calls] == [2, 1]
    assert emb.embed_query("코 세척") == [4.0, 0.0]
    assert fake.calls[-1] == ("text-embedding-3-small", ["코 세척"])  # e5와 달리 접두어 없음


def test_make_embedder_picks_openai_by_model_name(monkeypatch):
    monkeypatch.setattr(vector_store.config, "OPENAI_API_KEY", "")
    with pytest.raises(RuntimeError, match="OPENAI_API_KEY"):
        make_embedder("text-embedding-3-small")  # 키가 없으면 열지 않는다 → get_store()가 None
    monkeypatch.setattr(vector_store, "FastEmbedder", lambda name, cache: SimpleNamespace(name=name))
    assert make_embedder("intfloat/multilingual-e5-small").name == "intfloat/multilingual-e5-small"


def test_each_model_has_its_own_collection():
    client = chromadb.EphemeralClient(settings=Settings(anonymized_telemetry=False, allow_reset=True))
    client.reset()
    a = VectorStore(client, GramEmbedder())
    b = VectorStore(client, SimpleNamespace(name="text-embedding-3-small"))  # type: ignore[arg-type]
    assert a.collection.name != b.collection.name


# ---------------------------------------------------------------- #158 리뷰: 락·다시 열기
def test_embedding_runs_outside_the_write_lock():
    """처음 보는 문단을 계산하는 동안 저장 락을 잡고 있지 않다 (다른 질문이 이 계산을 기다리지 않게)."""
    store = memory_store(GramEmbedder())
    seen_locked: list[bool] = []
    inner = store.embedder.embed_passages

    def embed_and_check(texts):
        seen_locked.append(store._write_lock.locked())
        return inner(texts)

    store.embedder.embed_passages = embed_and_check  # type: ignore[method-assign]
    assert store.ensure([NOSE, FEVER]) == 2
    assert seen_locked == [False]
    assert store.ensure([NOSE, FEVER]) == 0  # 이미 있으면 계산하지 않는다
    assert seen_locked == [False]


def test_same_passage_saved_twice_keeps_one_row():
    """두 요청이 같은 문단을 동시에 계산해도(락 밖) upsert라 한 줄만 남는다."""
    store = memory_store(GramEmbedder())
    store.ensure([NOSE])
    key = passage_key(NOSE)
    store.collection.upsert(ids=[key], embeddings=store.embedder.embed_passages(["x"]), documents=["x"])
    assert store.count() == 1


@pytest.fixture
def fresh_get_store(monkeypatch):
    vector_store.reset_store()
    yield
    vector_store.reset_store()


def test_get_store_retries_after_failure(fresh_get_store, monkeypatch):
    calls: list[int] = []
    now = [1000.0]
    monkeypatch.setattr(vector_store.time, "monotonic", lambda: now[0])

    def failing_open():
        calls.append(1)
        raise OSError("모델 다운로드 중 네트워크 끊김")

    monkeypatch.setattr(vector_store, "open_store", failing_open)
    assert vector_store.get_store() is None
    now[0] += vector_store.STORE_RETRY_SECONDS - 1
    assert vector_store.get_store() is None  # 아직은 다시 열어 보지 않는다
    assert len(calls) == 1

    ok = object()
    monkeypatch.setattr(vector_store, "open_store", lambda: ok)
    now[0] += 2  # 기다린 뒤 질문이 오면 다시 열어 본다
    assert vector_store.get_store() is ok
    assert vector_store.get_store() is ok  # 열린 뒤에는 그대로 쓴다


def test_get_store_does_not_wait_while_another_request_is_opening(fresh_get_store, monkeypatch):
    monkeypatch.setattr(vector_store, "open_store", lambda: pytest.fail("여는 중이면 다시 열지 않아요"))
    vector_store._open_lock.acquire()
    try:
        assert vector_store.get_store() is None  # 기다리지 않고 None → 그 질문은 BM25로
    finally:
        vector_store._open_lock.release()


def test_get_store_refuses_openai_until_consent_text_is_updated(fresh_get_store, monkeypatch):
    """동의 화면 국외 이전에 OpenAI가 없으면, OpenAI 모델을 골라도 보호자 질문을 보내지 않는다 (#158 리뷰)."""
    monkeypatch.setattr(vector_store.config, "CHAT_EMBEDDING_MODEL", "text-embedding-3-small")
    monkeypatch.setattr(vector_store.config, "CHAT_OPENAI_QUESTIONS_CONSENTED", False)
    monkeypatch.setattr(vector_store, "open_store", lambda: pytest.fail("동의 전에는 OpenAI 벡터 DB를 열지 않아요"))
    assert vector_store.get_store() is None

    vector_store.reset_store()
    ok = object()
    monkeypatch.setattr(vector_store.config, "CHAT_OPENAI_QUESTIONS_CONSENTED", True)
    monkeypatch.setattr(vector_store, "open_store", lambda: ok)
    assert vector_store.get_store() is ok


def test_local_model_does_not_need_openai_consent(fresh_get_store, monkeypatch):
    monkeypatch.setattr(vector_store.config, "CHAT_EMBEDDING_MODEL", "intfloat/multilingual-e5-small")
    monkeypatch.setattr(vector_store.config, "CHAT_OPENAI_QUESTIONS_CONSENTED", False)
    ok = object()
    monkeypatch.setattr(vector_store, "open_store", lambda: ok)
    assert vector_store.get_store() is ok
