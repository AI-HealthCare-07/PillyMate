"""상병마스터 줄이기 스크립트 (app/scripts/build_kcd_master.py).

값은 2026-12-11에 받은 건강보험심사평가원_상병마스터_20260331.csv에서 확인한 것이다
(계획 문서 Task 0 결과: 한 코드의 첫 행이 대표 병명, 한방 행은 U 코드).
"""

from pathlib import Path

import pytest

from app.scripts.build_kcd_master import check_known_values, data_date_from_name, to_master_rows
from app.services.kcd_master import normalize_code

HEADER = (
    "상병기호",
    "한글명",
    "영문명",
    "완전코드구분",
    "주상병사용구분",
    "법정감염병구분",
    "성별구분",
    "상한연령",
    "하한연령",
    "양한방구분",
)


def row(code: str, **fields: str) -> dict[str, str]:
    """상병마스터 한 줄. 바꿀 칸은 머리글 이름 그대로 넘긴다."""
    out = dict.fromkeys(HEADER, "")
    out.update({"상병기호": code, "한글명": "이름", "양한방구분": "양·한방 공통"})
    out.update(fields)
    return out


def test_drops_herbal_only_and_renames_columns():
    out = to_master_rows([row("J00", 양한방구분="양·한방 공통"), row("U610", 양한방구분="한방")])
    assert [r["code"] for r in out] == ["J00"]
    assert list(out[0]) == ["code", "name_ko", "complete", "main_dx_ok", "sex", "age_min", "age_max"]


def test_code_is_normalized():
    assert to_master_rows([row("j06.9")])[0]["code"] == "J069"


def test_normalize_code():
    assert normalize_code(" j06.9 ") == "J069"


def test_cells_are_stripped():
    # 실제 파일에서 F84의 다른 이름 행('자폐스펙트럼장애 ') 끝에 공백이 있다
    assert to_master_rows([row("F84", 한글명="자폐스펙트럼장애 ")])[0]["name_ko"] == "자폐스펙트럼장애"


def test_first_row_is_the_name_others_are_aliases():
    out = to_master_rows([row("J00", 한글명="급성 비인두염[감기]"), row("J00", 한글명="코감기(급성)")])
    assert [(r["code"], r["name_ko"]) for r in out] == [("J00", "급성 비인두염[감기]")]


def test_flags_and_ages():
    r = to_master_rows([row("O80", 완전코드구분="N", 주상병사용구분="N", 성별구분="X", 하한연령="8", 상한연령="60")])[0]
    assert (r["complete"], r["main_dx_ok"], r["sex"], r["age_min"], r["age_max"]) == ("N", "N", "F", "8", "60")
    assert to_master_rows([row("N40", 성별구분="Y")])[0]["sex"] == "M"
    j00 = to_master_rows([row("J00")])[0]  # 빈칸이면 Y, 성별 빈칸
    assert (j00["complete"], j00["main_dx_ok"], j00["sex"]) == ("Y", "Y", "")


def test_known_values_pass():
    check_known_values(
        [
            row("J00"),
            row("U610", 양한방구분="한방"),
            row("O80", 완전코드구분="N", 주상병사용구분="N", 성별구분="X", 하한연령="8", 상한연령="60"),
            row("N40", 성별구분="Y"),
        ]
    )


@pytest.mark.parametrize(
    "field,value",
    [("양한방구분", "양방"), ("완전코드구분", "Y"), ("주상병사용구분", "Y"), ("성별구분", "M"), ("하한연령", "8세")],
)
def test_unknown_values_fail_loudly(field, value):
    with pytest.raises(ValueError, match=field):
        check_known_values([row("J00", **{field: value})])


def test_missing_header_fails_loudly():
    with pytest.raises(ValueError, match="양한방구분"):
        check_known_values([{k: v for k, v in row("J00").items() if k != "양한방구분"}])


def test_empty_file_fails_loudly():
    with pytest.raises(ValueError, match="행이 하나도 없어요"):
        check_known_values([])


@pytest.mark.parametrize("age", ["²", "①", "8.5"])
def test_age_must_be_ascii_digits(age):
    with pytest.raises(ValueError, match="하한연령"):
        check_known_values([row("J00", 하한연령=age)])


@pytest.mark.parametrize("code", ["J06.9", "j069", "", "-"])
def test_code_must_already_be_normalized(code):
    # 'J06.9'와 'J069'가 함께 있으면 하나가 다른 이름 행처럼 조용히 버려진다
    with pytest.raises(ValueError, match="상병기호"):
        check_known_values([row("J069"), row(code)])


def test_empty_name_fails_loudly():
    with pytest.raises(ValueError, match="한글명"):
        check_known_values([row("J00", 한글명="")])


def test_rows_of_a_code_must_be_together():
    with pytest.raises(ValueError, match="J00의 행이 떨어져"):
        check_known_values([row("J00"), row("J01"), row("J00")])


def test_flags_must_match_within_a_code():
    with pytest.raises(ValueError, match="J00의 행마다"):
        check_known_values([row("J00"), row("J00", 성별구분="X")])
    with pytest.raises(ValueError, match="J00의 행마다"):  # 한방·공통이 섞인 코드도 멈춘다
        check_known_values([row("J00"), row("J00", 양한방구분="한방")])


def test_alias_rows_with_same_flags_pass():
    check_known_values([row("J00", 한글명="급성 비인두염[감기]"), row("J00", 한글명="코감기(급성)"), row("J01")])


def test_data_date_from_name():
    assert data_date_from_name(Path("건강보험심사평가원_상병마스터_20260331.csv")) == "2026-03-31"
    assert data_date_from_name(Path("상병마스터.csv")) is None
