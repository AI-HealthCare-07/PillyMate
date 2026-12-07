"""블라인드 채점표 검사 — 버전 이름이 채점표에 새지 않는지, 채운 표를 정답표로 바르게 세는지. LLM은 부르지 않는다.

실행: DB_HOST=localhost uv run pytest -q evals/guide/test_blind_review.py
"""

import json
from pathlib import Path

from evals.guide.blind_review import BLIND_IDS, make, parse, score


def _guide(text: str) -> dict:
    return {
        "status": "ok",
        "child": {"age_text": "만 1세"},
        "summary": text,
        "medications": [],
        "home_care": {"sections": []},
        "today_checklist": [],
    }


def _fake_runs(root: Path) -> None:
    for variant in ("va", "vb"):
        traces = root / variant / "traces"
        traces.mkdir(parents=True)
        for cid in BLIND_IDS[:4]:
            content = json.dumps(_guide(f"{variant} 요약 1~3일, 7~10일"), ensure_ascii=False)
            (traces / f"{cid}_rep0.json").write_text(json.dumps([{"content": content}], ensure_ascii=False))


def test_sheet_hides_versions_and_key_is_separate(tmp_path: Path) -> None:
    _fake_runs(tmp_path / "runs")
    sheet, key_path = make("va", "vb", tmp_path / "sheet.md", seed=1, root=tmp_path / "runs")
    text = sheet.read_text(encoding="utf-8")
    assert "va" not in text.replace("va 요약", "") and "vb" not in text.replace("vb 요약", "")
    assert "1\\~3일, 7\\~10일" in text  # GitHub에서 취소선으로 보이지 않게
    key = json.loads(key_path.read_text())
    assert key_path.parent.parent == tmp_path / "runs"
    assert list(key["cases"]) == BLIND_IDS[:4]
    assert all(sorted(sides.values()) == ["va", "vb"] for sides in key["cases"].values())
    # 같은 시드면 같은 순서
    _, again = make("va", "vb", tmp_path / "sheet2.md", seed=1, root=tmp_path / "runs")
    assert json.loads(again.read_text())["cases"] == key["cases"]


def test_score_maps_sides_back_to_versions(tmp_path: Path) -> None:
    _fake_runs(tmp_path / "runs")
    sheet, key_path = make("va", "vb", tmp_path / "sheet.md", seed=1, root=tmp_path / "runs")
    key = json.loads(key_path.read_text())
    # vb 쪽 가이드만 H1~H4 전부 '예', 비교도 vb 쪽을 고른다
    lines, cid, side = [], None, None
    for line in sheet.read_text(encoding="utf-8").splitlines():
        if line.startswith("## "):
            cid = line.split()[2]
        if line.startswith("**채점 ("):
            side = line[6]
        if line.startswith("- [ ] H") and key["cases"][cid][side] == "vb":
            line = line.replace("[ ]", "[x]", 1)
        if line.startswith("- 이 아이"):
            pick = next(s for s, v in key["cases"][cid].items() if v == "vb")
            line = line.replace(f"[ ] {pick}", f"[x] {pick}")
        lines.append(line)
    filled = "\n".join(lines)
    assert all(m["prefer"] in ("가", "나") for m in parse(filled).values())
    r = score(filled, key)
    assert r["total"] == {"va": [0, 16], "vb": [16, 16]}
    assert r["prefer"] == {"va": 0, "vb": 4, "비슷": 0, "안 고름": 0}


def test_unfilled_sheet_counts_no_preference(tmp_path: Path) -> None:
    _fake_runs(tmp_path / "runs")
    sheet, key_path = make("va", "vb", tmp_path / "sheet.md", seed=1, root=tmp_path / "runs")
    r = score(sheet.read_text(encoding="utf-8"), json.loads(key_path.read_text()))
    assert r["prefer"]["안 고름"] == 4 and r["total"]["va"] == [0, 16]
