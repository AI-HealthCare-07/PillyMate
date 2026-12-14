"""검색 방법 비교 스크립트 (evals/chat/compare_methods.py). 진짜 임베딩 대신 가짜(글자 묶음)로 돌려 본다."""

import pytest

pytest.importorskip("chromadb")
pytest.importorskip("kiwipiepy")

from app.services.chat import vector_store  # noqa: E402
from app.tests.chat.test_chat_vector_store import GramEmbedder, memory_store  # noqa: E402
from evals.chat import compare_methods as cm  # noqa: E402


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
    bigram = out["methods"][0]["best"]
    assert (bigram["hit1"], bigram["hit3"], bigram["mrr3"]) == (13, 18, 0.5769)  # 지금 서비스 기준 숫자 그대로
    vec = out["methods"][2]
    assert vec["sweep"][0]["threshold"] == 0.0 and vec["best"]["hit3"] >= vec["at_zero"]["hit3"]
    assert out["timing"]["e5"]["passages"] > 0
