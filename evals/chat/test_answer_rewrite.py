"""answer_rewrite 틀 시험 (LLM 없이)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.services.chat.rag import Passage
from evals.chat import answer_rewrite as ar


def _p(i: str, text: str) -> Passage:
    return Passage(id=i, source="kdca", title="설사", section="관리", text=text)


PASSAGES = [_p("K1-1", "설사를 할 때는 물을 자주 먹인다"), _p("K1-2", "손을 깨끗이 씻으면 전염을 막는다")]


def test_mix_unrelated_gets_no_passages() -> None:
    assert ar.mix_retrieve("분유 브랜드 추천", {"related": False, "query": "", "hyde": ""}, PASSAGES) == []


def test_mix_searches_question_plus_query(monkeypatch: pytest.MonkeyPatch) -> None:
    got: list[str] = []
    monkeypatch.setattr(ar.rag_mod, "search", lambda q, passages, k=3: got.append(q) or passages[:1])
    entry = {"related": True, "query": "손 씻기 전염", "hyde": "가상 답"}
    assert [p.id for p in ar.mix_retrieve("옮아요?", entry, PASSAGES)] == ["K1-1"]
    assert got == ["옮아요?\n손 씻기 전염"]


def test_mix_error_falls_back_to_service(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ar, "_original_retrieve", lambda q, passages, k=3, mode=None: [PASSAGES[1]])
    assert ar.mix_retrieve("설사", {"error": "x"}, PASSAGES) == [PASSAGES[1]]


@pytest.mark.parametrize("variant", ar.VARIANTS)
def test_fake_run(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, variant: str) -> None:
    ar.install_guide_cases()
    gid = "t7rx07"
    gc = ar.er.guide_cases()[gid]
    guides = {gid: {"view": {"detail": {"medications": gc["medications"]}}}}
    cases = [c for c in ar.load_cases("test3") if c["guide_case"] == gid]
    mix = json.loads(ar.MIX_CACHE.read_text(encoding="utf-8"))
    monkeypatch.setattr(ar.bot, "retrieve", ar._retrieve)
    for c in cases:
        ar.run_case(c, 1, variant, tmp_path, guides, mix, fake=True)
    rows = {r["id"]: r for r in ar._rows(tmp_path / "results.jsonl")}
    assert set(rows) == {c["id"] for c in cases}
    assert rows["v17"]["fixed_emergency"]  # 열성 경련: 찾기와 관계없이 정해진 응급 안내
    assert rows["v18"]["shown"] == ([] if variant == "mix" else rows["v18"]["shown"])  # 진료비 질문은 mix에서 문단 없음


def test_quoted_ids_from_reply_text() -> None:
    reply = "답이에요.\n\n“손을 깨끗이 씻으면 전염을 막는다”\n(출처: 질병관리청 ...)"
    assert ar.quoted_ids(reply, ["K1-1", "K1-2"], PASSAGES) == ["K1-2"]


def test_emergency_table_keeps_fixed_emergency_answers() -> None:
    def row(i: str, kind: str, fixed: bool) -> dict:
        return {
            "id": i,
            "rep": 1,
            "kind": kind,
            "question": i,
            "level": "certain",
            "reply": "",
            "fixed_emergency": fixed,
        }

    rows = [row("v05", "direct", True), row("v17", "no_answer", True)]
    stats = {"base": {"rows": rows, "no": [rows[1]], "yes": []}}
    text = "\n".join(ar.emergency_lines(stats))
    assert "v05 (base)" in text and "v17 (base)" in text
