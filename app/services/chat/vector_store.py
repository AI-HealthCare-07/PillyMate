"""챗봇 RAG 벡터 DB: 공공 원문 문단의 임베딩을 Chroma에 저장하고, 질문과 뜻이 가까운 문단을 찾는다 (12/8 멘토링).

무엇을 저장하나
- rag가 거른 문단(용량 숫자·성인·나이 안 맞는 문장을 뺀 것)만 넣는다 (collect_passages, 미리 채우기는 all_passages).
  거르기는 BM25와 같은 곳에서 한 번만 하므로, 벡터 검색이 안전하지 않은 문장을 꺼내 오는 일은 없다.
- 키는 '원문 번호·단락·본문'의 해시다(passage_key). 같은 문단은 처방이 달라도 한 번만 임베딩하고 디스크(CHROMA_DIR)에 남겨,
  서버를 다시 켜도 다시 계산하지 않는다. 처음 보는 문단만 그때 계산해서 넣는다.

어떻게 찾나
- 질문을 임베딩해서 '지금 처방의 문단 키'(ids)로 범위를 좁혀 코사인 유사도로 찾는다 (팀 결정 12/3: 지금 처방 관련만).
- 임베딩 모델은 둘 중 하나를 CHAT_EMBEDDING_MODEL로 고른다 (make_embedder).
  - OpenAI text-embedding-3-small: 표준 하이브리드 RAG 구조(과정 가이드)의 모델. API라 OPENAI_API_KEY가 필요하고,
    문단(공공 원문)과 보호자 질문이 OpenAI로 나간다 → 서비스에 켜기 전에 개인정보 처리방침 위탁 업체에 넣어야 한다.
  - 로컬 모델(기본 intfloat/multilingual-e5-small, #131 실험과 같은 모델): fastembed(ONNX)로 내 컴퓨터에서 계산한다.
    키·비용이 없고 질문이 밖으로 나가지 않는다. torch가 없어도 돼서 인텔 맥·작은 서버에서도 돈다.
    e5는 'query: '·'passage: ' 접두어를 붙인다.
  모델마다 Chroma 컬렉션을 따로 써서, 모델을 바꿔도 섞이지 않는다.

설치 (uv sync --group rag)가 없거나 모델을 못 받으면 get_store()가 None을 돌려준다 (rag.retrieve가 BM25로 답한다).
실패는 몇 분만 기억하고 다시 열어 본다 (STORE_RETRY_SECONDS).

챗봇에서는 rag.retrieve가 CHAT_RAG_MODE(vector·hybrid)일 때 부른다.
미리 채우기: scripts/rag/build_chat_vector_index.py가 모든 문단(rag.all_passages)을 한 번에 넣는다.
"""

from __future__ import annotations

import hashlib
import logging
import threading
import time
from collections.abc import Sequence
from typing import TYPE_CHECKING, Any, Protocol

from app.core import config

if TYPE_CHECKING:
    from app.services.chat.rag import Passage

logger = logging.getLogger(__name__)

COLLECTION_PREFIX = "chat-passages"
EMBED_BATCH = 32
E5_SMALL = "intfloat/multilingual-e5-small"
OPENAI_PREFIX = "text-embedding-"
OPENAI_BATCH = 256  # 한 번에 보낼 문단 수 (API 한도 2,048보다 작게)
OPENAI_TIMEOUT_SECONDS = 20


class Embedder(Protocol):
    name: str

    def embed_passages(self, texts: Sequence[str]) -> list[list[float]]: ...

    def embed_query(self, text: str) -> list[float]: ...


class FastEmbedder:
    """fastembed(ONNX) 임베딩. e5 계열이면 'query: '·'passage: ' 접두어를 붙인다 (모델 학습 방식)."""

    def __init__(self, model_name: str, cache_dir: str | None = None):
        from fastembed import TextEmbedding

        if model_name == E5_SMALL and model_name not in {m["model"] for m in TextEmbedding.list_supported_models()}:
            # fastembed 기본 목록에 없는 모델: Hugging Face 원본 저장소의 ONNX 파일을 그대로 쓴다
            from fastembed.common.model_description import ModelSource, PoolingType

            TextEmbedding.add_custom_model(
                model=E5_SMALL,
                pooling=PoolingType.MEAN,
                normalization=True,
                sources=ModelSource(hf=E5_SMALL),
                dim=384,
                model_file="onnx/model.onnx",
            )
        self.name = model_name
        self._e5 = "e5" in model_name.lower()
        self._model = TextEmbedding(model_name=model_name, cache_dir=cache_dir, threads=1)

    def embed_passages(self, texts: Sequence[str]) -> list[list[float]]:
        docs = [f"passage: {t}" if self._e5 else t for t in texts]
        return [v.tolist() for v in self._model.embed(docs, batch_size=EMBED_BATCH)]

    def embed_query(self, text: str) -> list[float]:
        q = f"query: {text}" if self._e5 else text
        return next(iter(self._model.embed([q]))).tolist()


class OpenAIEmbedder:
    """OpenAI 임베딩 API (text-embedding-3-small 등). 접두어는 붙이지 않는다. 한 번에 여러 문단을 보낸다."""

    def __init__(self, model_name: str, api_key: str, client: Any = None):
        if client is None:
            if not api_key:
                raise RuntimeError("OPENAI_API_KEY가 비어 있어요")
            from openai import OpenAI

            client = OpenAI(api_key=api_key, timeout=OPENAI_TIMEOUT_SECONDS, max_retries=2)
        self.name = model_name
        self._client = client

    def _embed(self, texts: Sequence[str]) -> list[list[float]]:
        out: list[list[float]] = []
        for i in range(0, len(texts), OPENAI_BATCH):
            batch = list(texts[i : i + OPENAI_BATCH])
            response = self._client.embeddings.create(model=self.name, input=batch)
            out += [d.embedding for d in sorted(response.data, key=lambda d: d.index)]  # 보낸 순서대로
        return out

    def embed_passages(self, texts: Sequence[str]) -> list[list[float]]:
        return self._embed(texts)

    def embed_query(self, text: str) -> list[float]:
        return self._embed([text])[0]


def make_embedder(model_name: str) -> Embedder:
    """'text-embedding-'으로 시작하면 OpenAI, 아니면 로컬(fastembed) 모델."""
    if model_name.startswith(OPENAI_PREFIX):
        return OpenAIEmbedder(model_name, config.OPENAI_API_KEY)
    return FastEmbedder(model_name, config.FASTEMBED_CACHE_DIR)


def passage_text(p: Passage) -> str:
    """임베딩할 글. BM25와 같은 입력(제목·단락·본문)."""
    return f"{p.title} {p.section} {p.text}"


def passage_key(p: Passage) -> str:
    """문단 열쇠 = 원문 번호(id 앞부분: 질병관리청 'K6756', 식약처 'M199800766') + 단락 + 본문.

    제목은 넣지 않는다. 식약처 문단 제목에는 처방전에 적힌 약 이름('○○시럽', '… — 같은 성분 다른 제품(△△) 정보')이
    들어가서, 제목을 넣으면 같은 문단이 이름 표기마다 따로 저장된다. 원문 번호는 표기와 상관없이 같다.
    임베딩할 글(passage_text)에는 제목이 들어가므로, 같은 열쇠면 처음 저장한 제목으로 계산한 벡터를 함께 쓴다.
    """
    doc = p.id.rsplit("-", 1)[0]
    return hashlib.sha1(f"{doc} {p.section} {p.text}".encode()).hexdigest()


class VectorStore:
    """Chroma 컬렉션 하나 = 임베딩 모델 하나 (모델을 바꾸면 다른 컬렉션을 쓴다)."""

    def __init__(self, client: Any, embedder: Embedder):
        self.embedder = embedder
        slug = "".join(c if c.isalnum() else "-" for c in embedder.name.lower()).strip("-")
        self.collection = client.get_or_create_collection(
            f"{COLLECTION_PREFIX}-{slug}"[:60], metadata={"hnsw:space": "cosine"}, embedding_function=None
        )
        self._write_lock = threading.Lock()  # 저장(upsert)만 한 번에 하나씩. 임베딩 계산은 락 밖에서 한다

    def count(self) -> int:
        return int(self.collection.count())

    def ensure(self, passages: Sequence[Passage]) -> int:
        """아직 저장되지 않은 문단만 임베딩해서 넣는다. 새로 넣은 수를 돌려준다.

        임베딩 계산은 락 없이 한다. 한 사람이 새 처방으로 처음 물어보는 동안(문단 계산이 오래 걸려도)
        다른 사람의 질문이 이 계산을 기다리지 않게 하기 위해서다. 두 요청이 같은 문단을 동시에 계산할 수는 있지만,
        같은 모델·같은 글이면 좌표가 같고 upsert는 같은 열쇠를 덮어쓰므로 결과는 같다 (계산을 한 번 더 할 뿐)."""
        by_key = {passage_key(p): p for p in passages}
        if not by_key:
            return 0
        have = set(self.collection.get(ids=list(by_key), include=[])["ids"])
        missing = [k for k in by_key if k not in have]
        for i in range(0, len(missing), EMBED_BATCH):
            keys = missing[i : i + EMBED_BATCH]
            texts = [passage_text(by_key[k]) for k in keys]
            embeddings = self.embedder.embed_passages(texts)  # 오래 걸리는 부분 (락 밖)
            with self._write_lock:
                self.collection.upsert(
                    ids=keys,
                    embeddings=embeddings,
                    documents=texts,
                    metadatas=[{"source": by_key[k].source, "passage_id": by_key[k].id} for k in keys],
                )
        return len(missing)

    def search(
        self, query: str, passages: Sequence[Passage], min_similarity: float = 0.0
    ) -> list[tuple[float, Passage]]:
        """passages 안에서 query와 뜻이 가까운 순서로 (코사인 유사도, 문단). min_similarity보다 낮은 것은 뺀다."""
        if not query.strip() or not passages:
            return []
        self.ensure(passages)
        by_key: dict[str, Passage] = {}
        for p in passages:
            by_key.setdefault(passage_key(p), p)
        result = self.collection.query(
            query_embeddings=[self.embedder.embed_query(query)],
            ids=list(by_key),
            n_results=len(by_key),
            include=["distances"],
        )
        ranked = []
        for key, distance in zip(result["ids"][0], result["distances"][0], strict=True):
            similarity = 1.0 - float(distance)  # cosine 거리 → 유사도
            if similarity >= min_similarity:
                ranked.append((similarity, by_key[key]))
        return ranked


def open_store(embedder: Embedder | None = None, path: str | None = None) -> VectorStore:
    """Chroma를 디스크(path, 기본 CHROMA_DIR)에 열고 임베딩 모델을 붙인다. 설치가 없으면 ImportError."""
    import chromadb
    from chromadb.config import Settings

    client = chromadb.PersistentClient(path=path or config.CHROMA_DIR, settings=Settings(anonymized_telemetry=False))
    return VectorStore(client, embedder or make_embedder(config.CHAT_EMBEDDING_MODEL))


# get_store: 열기에 실패하면 이만큼 지난 뒤 다시 열어 본다 (모델 다운로드 중 네트워크가 잠깐 끊긴 경우 등)
STORE_RETRY_SECONDS = 300
_store: VectorStore | None = None
_failed_at: float | None = None
_open_lock = threading.Lock()


def get_store() -> VectorStore | None:
    """서비스에서 쓰는 벡터 DB 하나. 열지 못하면 None (부르는 쪽이 BM25로 답한다).

    - 한 번 열면 계속 같은 것을 쓴다.
    - 실패는 STORE_RETRY_SECONDS 동안만 기억하고, 그 뒤 질문이 오면 다시 열어 본다 (실패할 때마다 로그를 남긴다).
    - 누가 여는 중(처음 모델 다운로드 등)이면 기다리지 않고 None → 그 질문은 BM25로 답한다."""
    global _store, _failed_at
    if _store is not None:
        return _store
    if not _open_lock.acquire(blocking=False):
        return None
    try:
        if _store is not None:
            return _store
        if _failed_at is not None and time.monotonic() - _failed_at < STORE_RETRY_SECONDS:
            return None
        if config.CHAT_EMBEDDING_MODEL.startswith(OPENAI_PREFIX) and not config.CHAT_OPENAI_QUESTIONS_CONSENTED:
            # 질문 임베딩(embed_query)은 보호자 질문 글을 OpenAI로 보낸다. 동의 문구에 OpenAI가 없으면 열지 않는다
            _failed_at = time.monotonic()
            logger.error(
                "CHAT_EMBEDDING_MODEL이 OpenAI인데 CHAT_OPENAI_QUESTIONS_CONSENTED가 false라 벡터 검색을 쓰지 않아요 "
                "(BM25로 답해요). 동의 화면 국외 이전 안내에 OpenAI를 넣은 뒤 true로 바꾸세요"
            )
            return None
        try:
            _store = open_store()
            _failed_at = None
        except Exception:  # noqa: BLE001 — 벡터 DB가 없어도 챗봇은 BM25로 답한다
            _failed_at = time.monotonic()
            logger.exception(
                "챗봇 벡터 DB를 열지 못했어요 (BM25로 답하고 %d분 뒤 다시 열어 봐요). "
                "uv sync --group rag, 모델 다운로드·OPENAI_API_KEY를 확인하세요",
                STORE_RETRY_SECONDS // 60,
            )
        return _store
    finally:
        _open_lock.release()


def reset_store() -> None:
    """get_store가 기억한 벡터 DB·실패 시각을 지운다 (테스트, 설정을 바꾼 뒤)."""
    global _store, _failed_at
    with _open_lock:
        _store, _failed_at = None, None
