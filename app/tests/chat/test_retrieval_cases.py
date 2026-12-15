"""검색 평가 질문(evals/chat/retrieval_cases.json)이 지금 문단 목록과 맞는지.

정답 문단 id는 문단 나누기·거르기(rag.collect_passages)가 바뀌면 달라질 수 있다.
그때 비교 숫자가 조용히 틀어지지 않도록, 정답 문단이 실제로 있는지 CI에서 확인한다.
"""

import json
from pathlib import Path

import pytest

from app.services.guide import unreviewed_drug_reference as udr
from evals.chat.run import _passages

CASES = json.loads((Path(__file__).parents[3] / "evals" / "chat" / "retrieval_cases.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def real_mfds_sources(monkeypatch):
    """새 질문(mfds01)은 식약처 문단이 정답이라, conftest가 비워 둔 미리 받은 식약처 원문을 실제 파일로 돌려놓는다."""
    monkeypatch.setattr(udr, "default_prefetched", lambda: udr.load_prefetched(udr.PREFETCHED_PATH))
    _passages.cache_clear()
    yield
    _passages.cache_clear()


def test_ids_unique_and_kinds_known():
    ids = [c["id"] for c in CASES]
    assert len(ids) == len(set(ids))
    assert {c.get("kind", "direct") for c in CASES} <= {"direct", "paraphrase", "no_answer"}
    for c in CASES:
        # 정답 없는 질문은 no_answer로 표시하고, no_answer면 정답 문단이 없어야 한다 (양방향)
        assert (c.get("kind") == "no_answer") == (not c["expected_passage_ids"]), c["id"]
        assert (c.get("kind") == "paraphrase") <= bool(c["expected_passage_ids"]), c["id"]
        # dev: 방법·기준값을 고를 때 본 질문 / holdout: 고를 때 안 본 확인용 질문 (compare_methods.py)
        assert c.get("set", "dev") in {"dev", "holdout"}, c["id"]


def test_expected_passages_exist_for_their_prescription():
    for c in CASES:
        have = {p.id for p in _passages(c["guide_case"])}
        missing = set(c["expected_passage_ids"]) - have
        assert not missing, f"{c['id']}: 정답 문단 {missing}가 {c['guide_case']} 문단 목록에 없어요"


def test_enough_no_answer_questions():
    """정답 없는 질문이 너무 적으면 '관련 없는 문단을 주는지'를 잴 수 없다."""
    assert sum(1 for c in CASES if not c["expected_passage_ids"]) >= 5


def test_holdout_covers_mfds_and_mixed_prescriptions():
    """확인용 질문은 처음 질문에 없던 경우(식약처 문단, 여러 병 처방)를 담는다."""
    holdout = [c for c in CASES if c.get("set") == "holdout"]
    assert any(i.startswith("M") for c in holdout for i in c["expected_passage_ids"])  # 식약처 문단이 정답
    mixed = {p.id.split("-")[0] for p in _passages("multi01")}
    assert {"K6679", "K5727"} <= mixed  # 수두 + 크루프 문서가 함께 있는 처방
