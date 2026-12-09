"""검색 평가 질문(evals/chat/retrieval_cases.json)이 지금 문단 목록과 맞는지.

정답 문단 id는 문단 나누기·거르기(rag.collect_passages)가 바뀌면 달라질 수 있다.
그때 비교 숫자가 조용히 틀어지지 않도록, 정답 문단이 실제로 있는지 CI에서 확인한다.
"""

import json
from pathlib import Path

from evals.chat.run import _passages

CASES = json.loads((Path(__file__).parents[3] / "evals" / "chat" / "retrieval_cases.json").read_text(encoding="utf-8"))


def test_ids_unique_and_kinds_known():
    ids = [c["id"] for c in CASES]
    assert len(ids) == len(set(ids))
    assert {c.get("kind", "direct") for c in CASES} <= {"direct", "paraphrase", "no_answer"}
    for c in CASES:
        # 정답 없는 질문은 no_answer로 표시하고, no_answer면 정답 문단이 없어야 한다 (양방향)
        assert (c.get("kind") == "no_answer") == (not c["expected_passage_ids"]), c["id"]
        assert (c.get("kind") == "paraphrase") <= bool(c["expected_passage_ids"]), c["id"]


def test_expected_passages_exist_for_their_prescription():
    for c in CASES:
        have = {p.id for p in _passages(c["guide_case"])}
        missing = set(c["expected_passage_ids"]) - have
        assert not missing, f"{c['id']}: 정답 문단 {missing}가 {c['guide_case']} 문단 목록에 없어요"


def test_enough_no_answer_questions():
    """정답 없는 질문이 너무 적으면 '관련 없는 문단을 주는지'를 잴 수 없다."""
    assert sum(1 for c in CASES if not c["expected_passage_ids"]) >= 5
