"""처방 질병분류기호 → 쉬운 병명·공식 병명 (app/services/diagnosis_code_names.py)."""

import json
import re
from pathlib import Path

import pytest

from app.services import diagnosis_code_names as names_module
from app.services.diagnosis_code_names import (
    diagnosis_code_names,
    easy_name_of,
    load_easy_names,
    load_no_inherit_codes,
)
from app.services.kcd_master import load_master, parent_codes

JS_PATH = Path(__file__).resolve().parents[3] / "frontend" / "src" / "data" / "diseaseCodes.js"
# 검수표(docs/references/쉬운병명_상속_검수표_2026-12-11.md)의 제외 22 + 보류 39
NO_INHERIT_COUNT = 61


@pytest.fixture(autouse=True)
def fresh_cache():
    load_easy_names.cache_clear()
    load_no_inherit_codes.cache_clear()
    yield
    load_easy_names.cache_clear()
    load_no_inherit_codes.cache_clear()


def names_from_js() -> dict[str, str]:
    """프론트 쉬운 병명 표. Task 5에서 JS 표를 지우면 이 도우미와 아래 테스트를 지운다."""
    names = dict(re.findall(r"^\s*([A-Z]\d{2,3}):\s*'([^']+)'", JS_PATH.read_text(encoding="utf-8"), re.M))
    assert len(names) == 45  # 정규식이 아무것도 못 찾아 빈 dict로 통과하지 않게
    return names


def no_inherit_from_js() -> set[str]:
    """프론트 NO_INHERIT_CODES 목록."""
    text = JS_PATH.read_text(encoding="utf-8")
    block = re.search(r"NO_INHERIT_CODES = new Set\(\[(.*?)\]\)", text, re.S)
    assert block, "diseaseCodes.js에서 NO_INHERIT_CODES를 못 찾음"
    return set(re.findall(r"'([A-Z][0-9]{2,5})'", block[1]))


def test_easy_names_match_frontend_table():
    # 옮길 때 빠지거나 바뀐 글자가 없는지 (프론트 표와 두 벌인 동안 어긋나지 않게)
    assert list(load_easy_names().items()) == list(names_from_js().items())  # 순서까지


def test_easy_name_keys_are_normalized_codes():
    # 손으로 'J06.9' 같은 키를 넣으면 조용히 안 맞는다
    assert all(re.fullmatch(r"[A-Z][0-9]{2,3}", code) for code in load_easy_names())


def test_easy_name_of_falls_back_only_for_code_shape():
    assert easy_name_of("J06") == "감기(급성 상기도 감염)"
    assert easy_name_of("J069") == easy_name_of("J0690") == "감기(급성 상기도 감염)"  # 표에는 J06만 있음
    assert easy_name_of("J00R509") is None  # 두 코드가 붙은 것에 '감기'를 붙이지 않는다
    assert easy_name_of("") is None


def test_normalizes_case_dots_and_spaces():
    assert [n.code for n in diagnosis_code_names("j06.9, H66 ,J069")] == ["J069", "H66"]


def test_easy_name_and_official_name():
    j00 = diagnosis_code_names("J00")[0]
    assert (j00.easy_name, j00.official_name, j00.known) == ("감기(급성 비인두염)", "급성 비인두염[감기]", True)
    assert j00.official_name_code == "J00"  # 코드표에 그대로 있으면 자기 코드


def test_official_name_when_no_easy_name():
    n = diagnosis_code_names("N390")[0]
    assert (n.easy_name, n.official_name, n.known) == (None, "부위가 명시되지 않은 요로감염", True)


def test_parent_fallback_gives_parent_official_name_known_false():
    n = diagnosis_code_names("S8000")[0]  # 실제 OCR 샘플. 코드표에 없고 위 코드 S800이 있다
    assert (n.official_name, n.known) == ("무릎의 타박상", False)
    # 위 코드의 이름이라는 걸 화면이 알 수 있게 이름을 가져온 코드를 준다 (#157 리뷰)
    assert n.official_name_code == "S800"


def test_unknown_code_is_flagged_not_rejected():
    n = diagnosis_code_names("J0G9")[0]
    assert (n.code, n.easy_name, n.official_name, n.known) == ("J0G9", None, None, False)
    assert n.official_name_code is None


def test_empty_input_gives_empty_list():
    assert diagnosis_code_names(None) == []
    assert diagnosis_code_names(" , ") == []


def test_master_missing_gives_known_none(monkeypatch):
    monkeypatch.setattr("app.services.diagnosis_code_names.load_master", lambda: {})
    n = diagnosis_code_names("J00")[0]
    assert (n.easy_name, n.official_name, n.known) == ("감기(급성 비인두염)", None, None)
    assert n.official_name_code is None


def test_easy_names_missing_keeps_known(monkeypatch):
    monkeypatch.setattr("app.services.diagnosis_code_names.load_easy_names", lambda: {})
    n = diagnosis_code_names("J00")[0]
    assert (n.easy_name, n.known) == (None, True)


@pytest.mark.parametrize(
    "text",
    ["{깨진 JSON", json.dumps({"names": ["J00"]}), json.dumps({"이름": {}}), json.dumps(["J00"])],
)
def test_broken_easy_names_file_gives_empty(tmp_path, monkeypatch, text):
    path = tmp_path / "kcd_easy_names.json"
    path.write_text(text, encoding="utf-8")
    monkeypatch.setattr(names_module, "EASY_NAMES_PATH", path)
    assert load_easy_names() == {}


def test_missing_easy_names_file_gives_empty(tmp_path, monkeypatch):
    monkeypatch.setattr(names_module, "EASY_NAMES_PATH", tmp_path / "없음.json")
    assert load_easy_names() == {}


def test_blank_or_non_text_easy_name_is_dropped(tmp_path, monkeypatch):
    path = tmp_path / "kcd_easy_names.json"
    path.write_text(json.dumps({"names": {"J00": "감기", "J01": "", "J02": 3, "J03": "  "}}), encoding="utf-8")
    monkeypatch.setattr(names_module, "EASY_NAMES_PATH", path)
    assert load_easy_names() == {"J00": "감기"}


# ── 위 코드의 쉬운 병명을 물려받지 않는 코드 (검수표 제외·보류) ─────────────


def test_no_inherit_matches_frontend_set():
    assert load_no_inherit_codes() == no_inherit_from_js()
    assert len(load_no_inherit_codes()) == NO_INHERIT_COUNT


def test_no_inherit_codes_are_real_inheriting_codes():
    # 쉬운 병명 표에 그대로 있는 코드가 아니고, 코드표에 있고, 지금 규칙이면 위 코드 이름을 물려받는 코드여야 한다
    names, master = load_easy_names(), load_master()
    for code in load_no_inherit_codes():
        assert code not in names and code in master, code
        assert any(parent in names for parent in parent_codes(code)), code


@pytest.mark.parametrize("code", ["J051", "J0510", "J0511", "H669", "R111", "J4581", "J451", "J038", "B3420"])
def test_no_inherit_code_gets_no_easy_name(code):
    assert easy_name_of(code) is None


def test_children_of_no_inherit_code_get_no_easy_name():
    # 코드표에 아직 없는 더 긴 코드도 막힌 코드 아래면 물려받지 않는다
    assert easy_name_of("J05100") is None
    assert easy_name_of("H66900") is None


@pytest.mark.parametrize(
    "code,name",
    [
        ("J050", "크룹(급성 폐쇄성 후두염)"),
        ("H660", "중이염(화농성)"),
        ("J069", "감기(급성 상기도 감염)"),
        ("R112", "구토"),
        ("J450", "천식"),
        ("J039", "급성 편도염"),
    ],
)
def test_kept_codes_still_inherit(code, name):
    assert easy_name_of(code) == name


def test_no_inherit_code_shows_official_name_only():
    n = diagnosis_code_names("J051")[0]
    assert (n.easy_name, n.official_name, n.known) == (None, "급성 후두개염", True)


def test_unreadable_no_inherit_list_stops_all_inheriting(tmp_path, monkeypatch):
    # 목록을 못 읽으면 막아야 할 코드를 모르니, 위 코드에서 물려받기를 아예 하지 않는다 (그대로 있는 이름은 그대로)
    path = tmp_path / "kcd_easy_names.json"
    path.write_text(json.dumps({"names": {"J06": "감기"}, "no_inherit": "J051"}), encoding="utf-8")
    monkeypatch.setattr(names_module, "EASY_NAMES_PATH", path)
    assert load_no_inherit_codes() is None
    assert easy_name_of("J06") == "감기"
    assert easy_name_of("J069") is None


def test_missing_no_inherit_key_stops_all_inheriting(tmp_path, monkeypatch):
    path = tmp_path / "kcd_easy_names.json"
    path.write_text(json.dumps({"names": {"J06": "감기"}}), encoding="utf-8")
    monkeypatch.setattr(names_module, "EASY_NAMES_PATH", path)
    assert load_no_inherit_codes() is None
    assert easy_name_of("J069") is None


# ---- 상속을 막은 코드인지 (질병관리청 문서 연결·챗봇이 함께 씀)


@pytest.mark.parametrize("code", ["J051", "J0510", "b01.0", " H669 "])
def test_inherit_blocked_for_no_inherit_code_and_children(code):
    assert names_module.inherit_blocked(code)


@pytest.mark.parametrize("code", ["J05", "J069", "B01", "K219", "", "J00R509"])
def test_inherit_not_blocked(code):
    assert not names_module.inherit_blocked(code)


def test_inherit_blocked_false_when_list_unreadable(monkeypatch):
    monkeypatch.setattr(names_module, "load_no_inherit_codes", lambda: None)
    assert not names_module.inherit_blocked("J051")


def test_inherited_key_same_rule_as_easy_names():
    table = {"J05": 1, "J06": 2, "J051": 3}
    blocked = frozenset({"J051", "J069"})
    assert names_module.inherited_key("J0690", table, blocked) is None
    assert names_module.inherited_key("J0680", table, blocked) == "J06"
    assert names_module.inherited_key("J0510", table, blocked) == "J051"  # 자기 줄이 있는 코드가 먼저
    assert names_module.inherited_key("J052", table, blocked) == "J05"
    assert names_module.inherited_key("J05", table, blocked) == "J05"
    assert names_module.inherited_key("J00R509", {"J00": 1}, frozenset()) is None
