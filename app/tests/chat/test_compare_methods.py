"""검색 방법 비교 스크립트 (evals/chat/compare_methods.py). 진짜 임베딩 대신 가짜(글자 묶음)로 돌려 본다."""

import pytest

pytest.importorskip("chromadb")
pytest.importorskip("kiwipiepy")

from app.services.chat import vector_store  # noqa: E402
from app.services.guide import unreviewed_drug_reference as udr  # noqa: E402
from app.tests.chat.test_chat_vector_store import GramEmbedder, memory_store  # noqa: E402
from evals.chat import compare_methods as cm  # noqa: E402
from evals.chat.run import _passages  # noqa: E402


@pytest.fixture(autouse=True)
def real_mfds_sources(monkeypatch):
    """새 질문(mfds01)의 정답이 식약처 문단이라 실제 미리 받은 원문을 쓴다 (conftest는 비워 둔다)."""
    monkeypatch.setattr(udr, "default_prefetched", lambda: udr.load_prefetched(udr.PREFETCHED_PATH))
    _passages.cache_clear()
    yield
    _passages.cache_clear()


def test_score_counts_hits_mrr_and_false_positives():
    cases = cm.load_cases()
    picks = {c.id: c.passages[:0] for c in cases}  # 아무것도 안 고름
    r = cm.score(cases, picks)
    assert (r["hit1"], r["hit3"], r["fp"]) == (0, 0, 0)
    assert r["answerable"] + r["no_answer"] == len(cases)


def test_recommend_keeps_hit3_and_then_minimizes_fp():
    rows = [
        {"threshold": 0.0, "hit3": 20, "fp": 9},
        {"threshold": 0.5, "hit3": 20, "fp": 3},
        {"threshold": 0.6, "hit3": 20, "fp": 3},
        {"threshold": 0.8, "hit3": 15, "fp": 0},  # Hit@3를 잃으면 고르지 않는다
    ]
    assert cm.recommend(rows)["threshold"] == 0.5


def test_run_with_fake_embedding_produces_all_methods(monkeypatch):
    store = memory_store(GramEmbedder())
    monkeypatch.setattr(vector_store, "open_store", lambda embedder=None, path=None: store)
    monkeypatch.setattr(vector_store, "make_embedder", lambda name: None)
    out = cm.run(["e5"])
    names = [m["name"] for m in out["methods"]]
    assert names == [
        "BM25 + 바이그램",
        "BM25 + Kiwi",
        "벡터 e5-small",
        "하이브리드 (BM25 + 바이그램) + e5-small",
        "하이브리드 (BM25 + Kiwi) + e5-small",
    ]
    bigram = out["methods"][0]["scores"]["dev"]
    assert (bigram["hit1"], bigram["hit3"], bigram["mrr3"]) == (
        13,
        18,
        0.5769,
    )  # 처음 질문 37개, 지금 서비스 숫자 그대로
    assert out["cases"] == {"dev": 37, "holdout": 24}
    vec = out["methods"][2]
    # 기준값은 처음 질문(dev)으로만 고르고, 그 값을 holdout에 그대로 쓴다
    assert vec["sweep_dev"][0]["threshold"] == 0.0
    assert vec["scores"]["dev"]["hit3"] >= vec["scores_at_zero"]["dev"]["hit3"]
    assert set(vec["scores"]) == {"dev", "holdout", "all"}
    assert out["timing"]["e5"]["passages"] > 0
