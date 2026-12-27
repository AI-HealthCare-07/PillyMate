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
    assert (
        (bigram["hit1"], bigram["hit3"], bigram["mrr3"])
        == (
            14,
            18,
            0.62,
        )
    )  # 처음 질문 37개, 지금 서비스 숫자 그대로 (#181: j09가 정답 없는 질문이 되어 정답 있는 질문 25개, #303: '옮기려면' 질문에서 전염 문단을 찾음)
    assert out["cases"] == {"dev": 37, "holdout": 24}
    vec = out["methods"][2]
    # 기준값은 처음 질문(dev)으로만 고르고, 그 값을 holdout에 그대로 쓴다
    assert vec["sweep_dev"][0]["threshold"] == 0.0
    assert vec["scores"]["dev"]["hit3"] >= vec["scores_at_zero"]["dev"]["hit3"]
    assert set(vec["scores"]) == {"dev", "holdout", "all"}
    assert out["timing"]["e5"]["passages"] > 0


def fake_reranker(model_name, threads=1):
    """질문과 겹치는 글자 묶음 비율을 0~1 점수로 (진짜 리랭커 대신)."""
    from app.services.chat.rag import _grams

    def score_texts(question, texts):
        q = set(_grams(question))
        return [len(q & set(_grams(t))) / len(q) if q else 0.0 for t in texts]

    return score_texts


def test_run_with_fake_reranker_rescores_kiwi_e5_candidates(monkeypatch):
    store = memory_store(GramEmbedder())
    monkeypatch.setattr(vector_store, "open_store", lambda embedder=None, path=None: store)
    monkeypatch.setattr(vector_store, "make_embedder", lambda name: None)
    seen = []

    def factory(model_name, threads):
        seen.append(threads)
        return fake_reranker(model_name, threads)

    out = cm.run(["e5"], ["bge"], reranker_factory=factory, threads=4)
    assert seen == [4] and out["timing"]["rerank-bge"]["threads"] == 4
    rr = out["methods"][-1]
    assert rr["name"] == "하이브리드 (BM25 + Kiwi) + e5-small → 리랭커 bge-reranker-v2-m3"
    assert rr["kind"] == "rerank" and 0.0 <= rr["threshold"] <= 1.0
    assert set(rr["scores"]) == {"dev", "holdout", "all"}
    assert rr["scores"]["dev"]["hit3"] >= rr["scores_at_zero"]["dev"]["hit3"]
    assert out["timing"]["rerank-bge"]["candidates"] == cm.RERANK_CANDIDATES
    assert "rerank-bge" in out["separation"]
    md = cm.markdown(out)
    assert "리랭커 bge-reranker-v2-m3" in md


def test_rerank_needs_e5(monkeypatch, capsys):
    monkeypatch.setattr("sys.argv", ["compare_methods", "--rerank", "bge"])
    with pytest.raises(SystemExit):
        cm.main()
    assert "e5" in capsys.readouterr().err


def test_threads_must_be_positive(monkeypatch, capsys):
    monkeypatch.setattr("sys.argv", ["compare_methods", "--models", "e5", "--rerank", "bge", "--threads", "0"])
    with pytest.raises(SystemExit):
        cm.main()
    assert "--threads" in capsys.readouterr().err


def test_mix_of_kiwi_e5_openai_reuses_chosen_thresholds(monkeypatch):
    """⑩ 섞기 셋·⑪ 벡터 둘은 새 기준값을 고르지 않고 ⑦·⑧, ③·④에서 고른 값을 그대로 쓴다."""
    store = memory_store(GramEmbedder())
    monkeypatch.setattr(vector_store, "open_store", lambda embedder=None, path=None: store)
    monkeypatch.setattr(vector_store, "make_embedder", lambda name: None)
    out = cm.run(["e5", "openai"])
    by = {(m["kind"], m.get("tokenizer"), m.get("model")): m for m in out["methods"]}
    mix3, mix2 = by[("mix3", "kiwi", "e5+openai")], by[("mix2", None, "e5+openai")]
    assert mix3["thresholds"] == {k: by[("hybrid", "kiwi", k)]["threshold"] for k in ("e5", "openai")}
    assert mix2["thresholds"] == {k: by[("vector", None, k)]["threshold"] for k in ("e5", "openai")}
    assert set(mix3["scores"]) == {"dev", "holdout", "all"}
    assert "섞기 셋 (BM25 + Kiwi) + e5-small + OpenAI 3-small" in cm.markdown(out)


def test_mix_needs_both_models(monkeypatch):
    store = memory_store(GramEmbedder())
    monkeypatch.setattr(vector_store, "open_store", lambda embedder=None, path=None: store)
    monkeypatch.setattr(vector_store, "make_embedder", lambda name: None)
    assert not any(m["kind"].startswith("mix") for m in cm.run(["e5"])["methods"])
