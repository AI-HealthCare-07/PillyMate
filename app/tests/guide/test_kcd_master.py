"""질병분류기호 코드표 읽기 (app/services/kcd_master.py: load_master, find_name)."""

import pytest

from app.services import kcd_master
from app.services.diagnosis_code_names import load_easy_names
from app.services.guide.kdca_doc_map import load_map
from app.services.kcd_master import KcdEntry, find_name, load_master, normalize_code

HEADER = "code,name_ko,complete,main_dx_ok,sex,age_min,age_max\n"
# 9차 코드표에 없는 지금의 쉬운 병명·연결표 코드. Task 0(2026-12-11)에서 45개 모두 있음을 확인했다.
EXPECTED_MISSING: set[str] = set()


@pytest.fixture(autouse=True)
def fresh_cache():
    load_master.cache_clear()
    yield
    load_master.cache_clear()


@pytest.fixture
def table(tmp_path) -> dict[str, KcdEntry]:
    path = tmp_path / "kcd_master.csv"
    path.write_text(
        HEADER
        + "J00,급성 비인두염[감기],Y,Y,,,\n"
        + "J069,상세불명의 급성 상기도감염,Y,Y,,,\n"
        + "O80,단일자연분만,N,N,F,8,60\n",
        encoding="utf-8",
    )
    return load_master(path)


def test_row_becomes_entry(table):
    assert table["O80"] == KcdEntry(
        "O80", "단일자연분만", complete=False, main_dx_ok=False, sex="F", age_min=8, age_max=60
    )
    j00 = table["J00"]
    assert (j00.complete, j00.main_dx_ok, j00.sex, j00.age_min, j00.age_max) == (True, True, None, None, None)


@pytest.mark.parametrize(
    ("text", "code"),
    [
        (" j06.9 ", "J069"),
        ("J0５1", "J051"),  # 전각 숫자를 지우면 J01(부비동염)이 된다
        ("Ｊ０５．１", "J051"),
        ("ｊ069", "J069"),
        ("", ""),
    ],
)
def test_normalize_code(text, code):
    assert normalize_code(text) == code


def test_normalize_code_keeps_every_code_in_the_table():
    assert [c for c in load_master() if normalize_code(c) != c] == []


def test_exact_code_found(table):
    entry, name_from = find_name("J069", table)
    assert entry is not None and entry.code == "J069" and name_from == "J069"


def test_parent_fallback_keeps_known_false(table):  # 표에 J069만 있음
    assert find_name("J0690", table) == (None, "J069")
    assert find_name("J0012", table) == (None, "J00")


@pytest.mark.parametrize("code", ["Q999", "J00R509", "J0G9", "J0", ""])
def test_unknown_or_odd_code_gives_nothing(table, code):
    # J00R509처럼 두 코드가 붙은 것이 앞 코드(J00) 이름을 받지 않게
    assert find_name(code, table) == (None, None)


def test_missing_file_gives_empty_table(tmp_path):
    assert load_master(tmp_path / "없음.csv") == {}


@pytest.mark.parametrize(
    "text",
    [
        "코드,병명\nJ00,감기\n",  # 머리글이 다름
        HEADER + "J00,감기,Y,Y,,여덟,\n",  # 나이가 숫자가 아님
        HEADER + "J00\n",  # 잘린 줄 (병명 None이 되지 않게)
        HEADER + "J00,,Y,Y,,,\n",  # 병명이 빔
    ],
)
def test_broken_file_gives_empty_table(tmp_path, text):
    (tmp_path / "broken.csv").write_text(text, encoding="utf-8")
    assert load_master(tmp_path / "broken.csv") == {}


def test_header_only_gives_empty_table_with_warning(tmp_path, monkeypatch):
    # app 로거는 propagate=False라(app/core/logger.py) caplog 대신 warning을 직접 받아 본다
    warnings: list[str] = []
    monkeypatch.setattr(kcd_master.logger, "warning", lambda msg, *args: warnings.append(msg % args))
    (tmp_path / "empty.csv").write_text(HEADER, encoding="utf-8")
    assert load_master(tmp_path / "empty.csv") == {}
    assert any("비어 있어요" in w for w in warnings)


def test_not_utf8_gives_empty_table(tmp_path):
    (tmp_path / "cp949.csv").write_bytes((HEADER + "J00,급성 비인두염[감기],Y,Y,,,\n").encode("cp949"))
    assert load_master(tmp_path / "cp949.csv") == {}


def test_real_file_has_current_easy_and_map_codes():
    table = load_master()
    assert len(load_easy_names()) == 103  # 45 + 소아 다빈도 1묶음 30 + 2묶음 26 + 허리 염좌·지루 피부염 2
    assert len(load_map()) >= 45  # 표를 못 읽어 빈 집합으로 통과하지 않게 (연결표는 검수 묶음마다 늘어난다)
    codes = set(load_easy_names()) | set(load_map())
    missing = {c for c in codes if find_name(c, table)[0] is None}
    assert missing == EXPECTED_MISSING
    assert table["J00"].name_ko == "급성 비인두염[감기]"
