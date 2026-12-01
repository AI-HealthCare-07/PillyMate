"""약봉투 복용법 글자('6mL씩3회7일분', '적당량씩3회7일분') 읽기. ocr/tests/ 에 둔다."""

import pytest

from ocr.medicine_bag_parser import parse_dose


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
