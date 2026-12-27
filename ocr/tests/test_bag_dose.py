"""약봉투 복용법 글자('6mL씩3회7일분', '적당량씩3회7일분') 읽기. ocr/tests/ 에 둔다."""

import pytest

from ocr.medicine_bag_parser import needs_dose_check, parse_dose


@pytest.mark.parametrize(
    ("text", "times", "days"),
    [
        ("적당량씩3회7일분", 3, 7),  # 박트로반연고 (bag_23_photo)
        ("적당량씩 2회 7일분", 2, 7),  # 락티케어HC로션 — 띄어 읽힌 경우
        ("적당량 3회7일분", 3, 7),  # '씩'이 없는 경우도 그대로
    ],
)
def test_topical_amount_reads_times_and_days(text, times, days):
    dose = parse_dose(text)
    assert dose["1회용량"] == "적당량" and dose["단위"] is None
    assert (dose["1일횟수"], dose["일수"], dose["필요시"]) == (times, days, False)


def test_topical_as_needed():
    dose = parse_dose("적당량씩필요시")
    assert dose["1회용량"] == "적당량" and dose["필요시"] is True


def test_liquid_dose_unchanged():
    dose = parse_dose("6.25mL씩1회7일분")
    assert (dose["단위"], dose["1일횟수"], dose["일수"]) == ("mL", 1, 7)
    assert float(dose["1회용량"]) == 6.25


@pytest.mark.parametrize(
    ("text", "amount", "needs_check"),
    [
        ("1/2정씩", 0.5, True),
        ("3/4포씩", 0.75, True),
        ("0,25정씩", 0.25, True),
        ("½정씩", 0.5, True),
        ("¼정씩", 0.25, True),
        ("¾정씩", 0.75, True),
        ("필요시 1/2정씩 3일분", 0.5, True),
        ("필요시 0,25정씩 3일분", 0.25, True),
        ("필요시 1과 1/2정씩 3일분", None, True),
        ("4.mL씩", 4, True),
        ("1. 2정씩", 1.2, True),
        # 양이 불확실해도 뒤쪽 숫자만 읽거나 횟수와 일수를 버리지 않는다.
        ("1,5정씩", None, True),
        ("1,000mg씩", None, True),
        ("0 25정씩", None, True),
        ("1/3정씩", None, True),
        ("I/2정씩", None, True),
        ("l/2정씩", None, True),
        ("1／2정씩", None, True),
        ("1과 1/2정씩", None, True),
        ("1½정씩", None, True),
        ("1~2정씩", None, True),
        ("1-2정씩", None, True),
        ("2~3mL씩", None, True),
        ("10,5mL씩", None, True),
        ("11/2정씩", None, True),
        ("1 1/2정씩", None, True),
        ("1 ½정씩", None, True),
        ("1/20정씩", None, True),
        ("1 ~ 2정씩", None, True),
        ("1～2정씩", None, True),
        ("1〜2정씩", None, True),
        ("1∼2정씩", None, True),
        ("1–2정씩", None, True),
        ("1—2정씩", None, True),
        ("1−2정씩", None, True),
        ("1－2정씩", None, True),
        ("1‐2정씩", None, True),
        ("1⁄2정씩", None, True),
        ("1∕2정씩", None, True),
        (r"1\2정씩", None, True),
        ("０，２５정씩", None, True),
        ("１／２정씩", None, True),
        ("1¼정씩", None, True),
        ("1¾정씩", None, True),
        ("1⅓정씩", None, True),
        ("⅓정씩", None, True),
        ("1·5정씩", None, True),
        ("0。5정씩", None, True),
        ("0:5정씩", None, True),
        ("1+1/2정씩", None, True),
        ("0.5x2정씩", None, True),
        ("3/2정씩", None, True),
        ("0/2정씩", None, True),
        ("0정씩", None, True),
        ("1정반씩", None, True),
        ("/2정씩", None, True),
        (",5정씩", None, True),
        # 단위를 양쪽에 적은 범위. 뒤쪽 숫자만 남기면 안 된다.
        ("1정~2정씩", None, True),
        ("1정 ~ 2정씩", None, True),
        ("1정-2정씩", None, True),
        ("1정 내지 2정씩", None, True),
        ("1정 또는 2정씩", None, True),
        ("1정과 1/2정씩", None, True),
        ("I과 1/2정씩", None, True),
        ("필요시 I과 1/2정씩 3일분", None, True),
        # 소수점이 빠진 꼴. 앞의 0을 버리고 25로 읽지 않는다.
        ("025정씩", None, True),
        ("05정씩", None, True),
        ("O5정씩", None, True),
        ("식후.5mL씩", None, True),
        ("No.2정씩", None, True),
        (". 5정씩", None, True),
        (", 25정씩", None, True),
        (".25정씩", 0.25, True),
        ("1 .2정씩", 1.2, True),
        # 괄호 안 함량, 앞에 다른 양이 남은 범위, 전각 숫자
        ("1정(500mg)씩", None, True),
        ("½정 - 1정씩", None, True),
        ("½정 또는 1정씩", None, True),
        ("1µg - 2µg씩", None, True),
        ("1정, 2정씩", None, True),
        ("２정씩", None, True),
        ("400IU씩", 400, False),
        ("50μg씩", 50, False),
        ("6세부터 5mL씩", 5, False),
        ("1번 - 1정씩", 1, False),
        ("식후 30분 - 1정씩", 1, False),
        ("5ML-10ML씩", None, True),
        ("5CC ~ 10CC씩", None, True),
        ("500IU-1000IU씩", None, True),
        ("1적-2적씩", None, True),
        ("1팩 또는 2팩씩", None, True),
        ("반포 ~ 1포씩", None, True),
        ("~ 5mL씩", None, True),
        ("1OmL씩", None, True),
        ("10Omg씩", None, True),
        ("00.5mL씩", 0.5, False),
        # 복용 시점 뒤의 쉼표는 양과 상관없다.
        ("식후, 1정씩", 1, False),
        ("취침전, 1정씩", 1, False),
        ("식후 30분, 5mL씩", 5, False),
        ("1정씩", 1, False),
        ("2.5mL씩", 2.5, False),
        ("0.67포씩", 0.67, False),
        ("0. 25정씩", 0.25, False),
        ("O. 67포씩", 0.67, False),
        ("(1.5정씩", 1.5, False),
        ("필요시2.5mL씩 3일분", 2.5, False),
        ("식후1정씩", 1, False),
        ("1) 2정씩", 2, False),
        ("5㎖씩", 5, False),
        ("No. 2정씩", 2, False),
        ("식후. 2.5mL씩", 2.5, False),
        # 양 바로 앞에 점이 있으면 값은 두고 묻는다. '식후 0.5mL'의 0이 빠진 것과 구분할 수 없다.
        ("식후. 5mL씩", 5, True),
        ("식후 . 5mL씩", 5, True),
    ],
)
def test_bag_dose_amount_and_check(text, amount, needs_check):
    as_needed = text.startswith("필요시")
    if not as_needed:
        text += " 3회 3일분"
    dose = parse_dose(text)

    assert dose["1회용량"] == amount
    # 정수 양은 지금처럼 int로 남긴다 (응답에 '1.0정'이 나가지 않게).
    assert type(dose["1회용량"]) is type(amount)
    assert needs_dose_check(text) is needs_check
    assert dose["필요시"] is as_needed
    assert (dose["1일횟수"], dose["일수"]) == (None if as_needed else 3, 3)
    if "㎖" in text:
        assert dose["단위"] == "㎖"
