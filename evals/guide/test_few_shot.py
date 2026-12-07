"""few-shot 예시 검사 — 예시 답이 규칙을 지키는지, 평가 사례와 겹치지 않는지. LLM은 부르지 않는다.

실행: DB_HOST=localhost uv run pytest -q evals/guide/test_few_shot.py
"""

import json
from pathlib import Path

import pytest

from app.dtos.guide import LLMGuideOutput
from evals.guide.checks import check_extra, check_guide
from evals.guide.few_shot import examples_block, load_examples, render, with_examples
from evals.guide.test_checks import CASES

EXAMPLES = load_examples()


def test_there_are_two_examples() -> None:
    assert [ex["id"] for ex in EXAMPLES] == ["fs01", "fs02"]


@pytest.mark.parametrize("ex", EXAMPLES, ids=lambda ex: ex["id"])
def test_example_answer_passes_every_check(ex) -> None:
    LLMGuideOutput.model_validate(ex["answer"])
    _, guide = render(ex)
    assert guide["status"] == "ok"
    case = {"id": ex["id"], **ex["case"]}
    checks = check_guide(case, guide, ex["answer"])
    assert [c for c, v in checks.items() if v] == []
    extra = check_extra(case, ex["answer"])
    assert extra["R1"] is False and extra["R5"] is False


def test_examples_do_not_use_eval_drugs() -> None:
    full = json.loads((Path(__file__).parent / "cases_full.json").read_text(encoding="utf-8"))
    all_cases = [*CASES.values(), *full]
    eval_names = {m["name"] for c in all_cases for m in c["medications"]}
    eval_ids = {m["medication_id"] for c in all_cases for m in c["medications"]}
    for ex in EXAMPLES:
        for m in ex["case"]["medications"]:
            assert m["name"] not in eval_names
            assert m["medication_id"] not in eval_ids


def test_examples_block_is_stable_and_appended() -> None:
    block = examples_block()
    assert block == examples_block()  # 요청마다 같아야 프롬프트 캐시가 맞는다
    assert "<예시 1:" in block and "<예시 2:" in block
    assert with_examples("규칙").startswith("규칙\n\n[좋은 답 예시]")


def test_harness_files_skip_pycache(tmp_path: Path) -> None:
    """바이트코드 폴더(__pycache__)가 있어도 하네스 해시는 파일만 읽는다 (#105 리뷰)."""
    from evals.guide.run import HARNESS_FILES, few_shot_files

    (tmp_path / "__init__.py").write_text("")
    (tmp_path / "ex1.json").write_text("{}")
    (tmp_path / "__pycache__").mkdir()
    (tmp_path / "__pycache__" / "__init__.cpython-313.pyc").write_bytes(b"x")
    assert [p.name for p in few_shot_files(tmp_path)] == ["__init__.py", "ex1.json"]
    assert all(p.is_file() for p in HARNESS_FILES)
