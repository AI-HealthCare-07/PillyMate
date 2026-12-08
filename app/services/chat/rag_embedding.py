"""비교 실험용 임베딩 기반 RAG 검색."""
from __future__ import annotations

from functools import lru_cache
from typing import TYPE_CHECKING

from sentence_transformers import SentenceTransformer

if TYPE_CHECKING:
    from app.services.chat.rag import Passage

MODEL_NAME = "intfloat/multilingual-e5-small"


@lru_cache(maxsize=1)
def get_model():
    return SentenceTransformer(MODEL_NAME, device="cpu")


@lru_cache(maxsize=128)
def encode_documents(documents: tuple[str, ...]):
    return get_model().encode(
        list(documents),
        normalize_embeddings=True,
    )


def search(
    query: str,
    passages: list[Passage],
    k: int = 3,
    min_score: float | None = None,
) -> list[Passage]:

    if not query.strip() or not passages or k <= 0:
        return []

    model = get_model()

    documents = tuple(
        f"passage: {p.title} {p.section} {p.text}"
        for p in passages
    )

    document_vectors = encode_documents(documents)

    query_vector = model.encode(
        [f"query: {query}"],
        normalize_embeddings=True,
    )

    scores = (query_vector @ document_vectors.T)[0]

    ranked = sorted(
        range(len(passages)),
        key=lambda i: -float(scores[i]),
    )

    return [
        passages[i]
        for i in ranked
        if min_score is None or scores[i] >= min_score
    ][:k]
