"""평가용 식약처 응답 저장본 (mfds_cache.py)."""

import gzip
import json

import pytest

from app.core import config
from app.services.guide import allergy_permit_facts
from app.services.guide import unreviewed_drug_reference as ur
from evals.guide import mfds_cache
from evals.guide.run import CASE_SETS


def test_patched_turns_api_off_and_restores(monkeypatch):
    monkeypatch.setattr(config, "MFDS_API_KEY", "real-key")
    before = (ur.default_prefetched, ur.fetch_sources, allergy_permit_facts.fetch_facts)
    fake = ur.PrefetchedSources(missing=frozenset({"1"}))
    with mfds_cache._Swap(fake):
        assert not ur.lookup_enabled()  # 식약처 API를 부르지 않는다
        assert ur.default_prefetched() is fake
    assert config.MFDS_API_KEY == "real-key"
    assert (ur.default_prefetched, ur.fetch_sources, allergy_permit_facts.fetch_facts) == before


def _write(path, **extra):
    data = {"format_version": ur.PREFETCHED_FORMAT_VERSION, "items": {}, "missing": [], "failed": [], **extra}
    with gzip.open(path, "wt", encoding="utf-8") as f:
        json.dump(data, f)


def test_use_cache_refuses_missing_or_incomplete(tmp_path, monkeypatch):
    monkeypatch.setattr(mfds_cache, "CACHE_DIR", tmp_path)
    with pytest.raises(SystemExit, match="저장본이 없어요"):
        mfds_cache.use_cache("none")
    _write(tmp_path / "half.json.gz", failed=[{"item_seq": "1", "error": "timeout"}])
    with pytest.raises(SystemExit, match="받지 못한 품목"):
        mfds_cache.use_cache("half")
    _write(tmp_path / "ok.json.gz", missing=["1"])
    swap, sha = mfds_cache.use_cache("ok")
    assert len(sha) == 16 and swap.prefetched.lookup("1") == (True, None)


def test_saved_6th_train_covers_every_lookup():
    """사례나 약 찾기 규칙이 바뀌어 저장본에 없는 품목을 찾게 되면, 평가에서 조용히 '원문 없음'이 된다. 그러면 record를 다시."""
    cases = json.loads(CASE_SETS["6th_train"].read_text(encoding="utf-8"))
    data = json.loads(gzip.open(mfds_cache.cache_path("6th_train"), "rt", encoding="utf-8").read())
    known = set(data["items"]) | set(data["missing"])
    assert not data["failed"]
    assert set(mfds_cache.wanted_item_seqs(cases)) <= known
