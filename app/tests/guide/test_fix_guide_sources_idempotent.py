"""fix_guide_sources를 다시 돌려도 템플릿이 바뀌지 않는지 (템플릿이 기록, 점검한 문장은 덮지 않는다)."""

from __future__ import annotations

import json
import sys

import pytest

from app.scripts import fix_guide_sources as f

FILES = sorted(f.DEFAULT_DIR.glob("DATA-REF-00[67]_*.json"))


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.stem)
def test_rerun_changes_nothing(path):
    assert f.process(path, []) == json.loads(path.read_text(encoding="utf-8"))


def test_main_check_passes(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["fix_guide_sources"])
    assert f.main() == 0, capsys.readouterr().err


def test_checked_item_is_kept_but_new_item_gets_the_decision():
    checked = {"id": "ent.daycare", "text": "손으로 고친 문장", "source": "MOE_MANUAL_K", "source_check": "revised"}
    assert f.apply_fix(dict(checked), [], "x.json")
    kept = dict(checked)
    f.apply_fix(kept, [], "x.json")
    assert kept == checked

    new = {"id": "unknown.new", "text": "출처 없는 새 문장", "source": "SOME_BLOG"}
    assert not f.apply_fix(new, [], "x.json")
    assert new["source"] == "TODO_SOURCE"
