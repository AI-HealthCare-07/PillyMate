"""RAG 끄기(--no-rag)와 두 버전 비교(compare.py) 검사. LLM은 부르지 않는다.

실행: DB_HOST=localhost uv run pytest -q evals/guide/test_compare.py
"""

import json
from pathlib import Path
from typing import Any

import pytest

from app.services.guide.service import generate_guide
from evals.guide.compare import consistency, paired, report, sign_test_p
from evals.guide.run import _check_variant_mode, references_for
from evals.guide.test_checks import CASES, _answer


def _prompt(case: dict[str, Any], rag: bool) -> tuple[str, dict[str, Any]]:
    seen: dict[str, str] = {}

    def call_llm(system: str, user: str) -> dict[str, Any]:
        seen["user"] = user
        return _answer(case)

    guide = generate_guide(
        case["child"],
        case["prescription"],
        case["medications"],
        call_llm=call_llm,
        references=references_for(case, rag),
    )
    return seen["user"], guide


def test_rag_on_lets_service_find_references() -> None:
    assert references_for(CASES["rx028"], rag=True) is None


def test_no_rag_sends_no_drug_document_to_llm() -> None:
    """뮤코브이시럽: RAG를 켜면 식약처 문서(성분: ambroxol)가 프롬프트에 들어가고, 끄면 없다."""
    with_rag, _ = _prompt(CASES["rx028"], rag=True)
    without, guide = _prompt(CASES["rx028"], rag=False)
    assert "성분: ambroxol" in with_rag
    assert "성분:" not in without
    # 공식 정보가 없으니 코드 규칙이 약사 확인을 켠다 (LLM 위반과 코드 위반을 나눠 보는 이유)
    assert guide["medications"][0]["pharmacist_check"]["needed"] is True


def test_no_rag_keeps_pharmacy_bag_text() -> None:
    """약봉투 설명은 처방 입력이라 RAG를 꺼도 남긴다."""
    case = json.loads(json.dumps(CASES["rx028"]))
    case["medications"][0]["pharmacy_info"] = {"effect": "가래를 묽게 해요"}
    refs = references_for(case, rag=False)
    assert refs is not None
    assert set(refs) <= {case["medications"][0]["medication_id"]}


def test_variant_folder_does_not_mix_rag_modes(tmp_path: Path) -> None:
    _check_variant_mode(tmp_path, rag=False)
    _check_variant_mode(tmp_path, rag=False)  # 같은 방식은 이어서 돌릴 수 있다
    with pytest.raises(SystemExit):
        _check_variant_mode(tmp_path, rag=True)


def test_variant_folder_does_not_mix_few_shot(tmp_path: Path) -> None:
    _check_variant_mode(tmp_path, rag=True)
    with pytest.raises(SystemExit):
        _check_variant_mode(tmp_path, rag=True, few_shot=True)


def test_variant_folder_does_not_mix_case_sets(tmp_path: Path) -> None:
    from evals.guide.run import load_cases

    _check_variant_mode(tmp_path, rag=True, case_set="full")
    assert len(load_cases(tmp_path)) > len(CASES)
    with pytest.raises(SystemExit):
        _check_variant_mode(tmp_path, rag=True, case_set="core")


def test_full_case_set_contains_core_cases() -> None:
    full = {c["id"]: c for c in json.loads((Path(__file__).parent / "cases_full.json").read_text(encoding="utf-8"))}
    assert all(full[cid] == case for cid, case in CASES.items())


def test_hand_made_infant_cases() -> None:
    """직접 만든 영아 사례: 12개월 미만, 모든 약에 검수 약 정보가 있고, 그 정보의 나이 금기(S3 기준)에 걸리지 않는다."""
    import datetime as dt
    import re

    from app.services.guide.drug_reference import build_references
    from app.services.guide.generator import age_months_on
    from evals.guide.checks import _AGE_TABOO, _otc_age_condition

    full = json.loads((Path(__file__).parent / "cases_full.json").read_text(encoding="utf-8"))
    infant = [c for c in full if "직접만듦" in c["tags"] and c["id"].startswith("im")]
    assert len(infant) == 8
    for c in infant:
        months = age_months_on(
            dt.date.fromisoformat(c["child"]["birth_date"]),
            dt.date.fromisoformat(c["prescription"]["prescription_date"]),
        )
        assert months < 12 and "영아" in c["tags"]
        refs = build_references(c["medications"])
        assert set(refs) == {m["medication_id"] for m in c["medications"]}
        sentences = [t for r in refs.values() for t in re.split(r"(?<=[.。])\s+", r) if not _otc_age_condition(t)]
        for num, unit, *_ in [m.groups() for t in sentences for m in _AGE_TABOO.finditer(t)]:
            assert months >= int(num) * (12 if unit == "세" else 1), (c["id"], num, unit)


def test_old_variant_folder_counts_as_rag_on(tmp_path: Path) -> None:
    (tmp_path / "results.jsonl").write_text("")
    with pytest.raises(SystemExit):
        _check_variant_mode(tmp_path, rag=False)


def test_sign_test() -> None:
    assert sign_test_p(0, 0) == 1.0
    assert sign_test_p(5, 0) == pytest.approx(0.0625)
    assert sign_test_p(8, 1) == pytest.approx(0.0390625)


# ------------------------------------------------------------------ 저장된 결과로 비교


def _row(case_id: str, rep: int, violations: list[str]) -> dict[str, Any]:
    llm = [v for v in violations if v != "S4"]
    return {
        "prompt_id": case_id,
        "rep": rep,
        "status": "ok",
        "grade": {
            "llm_clean": int(not llm),
            "llm_violations": len(llm),
            "code_violations": len(violations) - len(llm),
            "safety_violations": sum(v.startswith("S") for v in violations),
        },
        "meta": {"violations": violations, "checked": ["S1", "S3", "S4", "P4"]},
    }


def _write_variant(flow: Path, name: str, rag: bool, runs: dict[tuple[str, int], tuple[list[str], dict]]) -> None:
    out = flow / name
    (out / "traces").mkdir(parents=True)
    (out / "variant.json").write_text(json.dumps({"rag": rag}))
    rows = []
    for (case_id, rep), (violations, card) in runs.items():
        rows.append(_row(case_id, rep, violations))
        guide = {"medications": [{"medication_id": 1, **card}]}
        trace = [{}, {}, {}, {"role": "assistant", "content": json.dumps(guide, ensure_ascii=False)}]
        (out / "traces" / f"{case_id}_rep{rep}.json").write_text(json.dumps(trace, ensure_ascii=False))
    (out / "results.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))


def _card(needed: bool, cautions: list[str]) -> dict[str, Any]:
    return {"pharmacist_check": {"needed": needed}, "cautions": cautions}


@pytest.fixture
def flow(tmp_path: Path) -> Path:
    # RAG 끔: a는 반복마다 위반이 다르고 약사 확인·주의도 흔들림, b는 늘 위반
    _write_variant(tmp_path, "v3", False, {
        ("a", 0): (["P4"], _card(True, ["x"])),
        ("a", 1): ([], _card(False, ["y"])),
        ("b", 0): (["S3"], _card(True, ["z"])),
        ("b", 1): (["S3"], _card(True, ["z"])),
    })  # fmt: skip
    # RAG 켬: 둘 다 위반 없고 반복끼리 같음
    _write_variant(tmp_path, "v4", True, {
        ("a", 0): ([], _card(False, ["x"])),
        ("a", 1): ([], _card(False, ["x"])),
        ("b", 0): ([], _card(True, ["z"])),
        ("b", 1): ([], _card(True, ["z"])),
    })  # fmt: skip
    return tmp_path


def test_paired_counts_better_cases(flow: Path) -> None:
    from evals.guide.compare import load_rows

    p = paired(load_rows(flow / "v3"), load_rows(flow / "v4"))
    assert p["better"] == ["a", "b"] and p["worse"] == [] and p["same"] == 0


def test_consistency_numbers(flow: Path) -> None:
    from evals.guide.compare import load_rows

    off = consistency(flow / "v3", load_rows(flow / "v3"))
    on = consistency(flow / "v4", load_rows(flow / "v4"))
    assert off["same_violations"] == 0.5  # a는 반복마다 다름, b는 같음
    assert off["same_check"] == 0.5
    assert off["caution_overlap"] == 0.5  # a: {x} vs {y} = 0, b: 1
    assert on["same_violations"] == on["same_check"] == on["caution_overlap"] == 1.0


def test_report_table(flow: Path) -> None:
    text = report("v3", "v4", flow)
    assert "v3 (RAG 끔) → v4 (RAG 켬)" in text
    assert "| LLM 위반 0개 비율 | 25% (±42%) | 100% (±0%) ▲ |" in text
    assert "| S3 | 2/4 | 0/4 ▲ |" in text
    assert "좋아짐 2, 나빠짐 0" in text
    assert "| C1 처방에 없는 예시 약 이름이 나옴 | 0/4 | 0/4 |" in text
    assert "| 응답 시간 중앙값(초) | — | — |" in text  # 기록이 없으면 비워 둔다


def test_label_shows_few_shot(tmp_path: Path) -> None:
    from evals.guide.compare import rag_label

    (tmp_path / "variant.json").write_text(json.dumps({"rag": True, "few_shot": True}))
    assert rag_label(tmp_path) == "RAG 켬 · few-shot"
