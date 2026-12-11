"""처방 질병분류기호 → 쉬운 병명·공식 병명 (app/services/diagnosis_code_names.py)."""

import json
import re
from pathlib import Path

import pytest

from app.services import diagnosis_code_names as names_module
from app.services.diagnosis_code_names import diagnosis_code_names, easy_name_of, load_easy_names

JS_PATH = Path(__file__).resolve().parents[3] / "frontend" / "src" / "data" / "diseaseCodes.js"


@pytest.fixture(autouse=True)
def fresh_cache():
    load_easy_names.cache_clear()
    yield
    load_easy_names.cache_clear()


def names_from_js() -> dict[str, str]:
    """프론트 쉬운 병명 표. Task 5에서 JS 표를 지우면 이 도우미와 아래 테스트를 지운다."""
    names = dict(re.findall(r"^\s*([A-Z]\d{2,3}):\s*'([^']+)'", JS_PATH.read_text(encoding="utf-8"), re.M))
    assert len(names) == 45  # 정규식이 아무것도 못 찾아 빈 dict로 통과하지 않게
    return names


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


def test_official_name_when_no_easy_name():
    n = diagnosis_code_names("N390")[0]
    assert (n.easy_name, n.official_name, n.known) == (None, "부위가 명시되지 않은 요로감염", True)


def test_parent_fallback_gives_parent_official_name_known_false():
    n = diagnosis_code_names("S8000")[0]  # 실제 OCR 샘플. 코드표에 없고 위 코드 S800이 있다
    assert (n.official_name, n.known) == ("무릎의 타박상", False)


def test_unknown_code_is_flagged_not_rejected():
    n = diagnosis_code_names("J0G9")[0]
    assert (n.code, n.easy_name, n.official_name, n.known) == ("J0G9", None, None, False)


def test_empty_input_gives_empty_list():
    assert diagnosis_code_names(None) == []
    assert diagnosis_code_names(" , ") == []


def test_master_missing_gives_known_none(monkeypatch):
    monkeypatch.setattr("app.services.diagnosis_code_names.load_master", lambda: {})
    n = diagnosis_code_names("J00")[0]
    assert (n.easy_name, n.official_name, n.known) == ("감기(급성 비인두염)", None, None)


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
