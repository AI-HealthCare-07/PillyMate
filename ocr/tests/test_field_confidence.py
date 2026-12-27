"""칸별 신뢰도(field_confidence): 칸을 만든 상자들의 최솟값이 맞는 칸에 들어가는지.

가짜 CLOVA 상자(fake_clova_fields)는 모두 신뢰도 0.95라서, 상자 하나의 신뢰도만 낮춰 그 값이 어느 칸으로 가는지 본다.
"""

import pytest

from ocr import medicine_bag_parser, prescription_parser
from ocr.ocr_confidence_policy import OK, judge_ocr_confidence
from ocr.ocr_result_formatter import (
    FIELD_CONFIDENCE_KEYS,
    format_bag_guide_medication,
    format_medicine_bag_result,
    format_prescription_medication,
    format_prescription_result,
)
from ocr.tests.fake_clova_fields import fake_field, fake_medicine_bag_fields, fake_prescription_fields
from ocr.text_layout_utils import min_confidence, pieces_in_span, text_confidence

READ = 0.95  # 가짜 상자의 기본 신뢰도


def top_of(field):
    return field["boundingPoly"]["vertices"][0]["y"]


def set_confidence(fields, text, y, confidence):
    """y 줄의 text 상자 신뢰도를 바꾼다."""
    matched = [f for f in fields if f["inferText"] == text and top_of(f) == y]
    assert len(matched) == 1, f"{text!r} @ {y}"
    matched[0]["inferConfidence"] = confidence
    return fields


def replace_fields(fields, y, texts, new_fields):
    """y 줄에서 texts 상자들을 빼고 new_fields를 넣는다."""
    kept = [f for f in fields if not (top_of(f) == y and f["inferText"] in texts)]
    return kept + new_fields


def prescription_medications(fields):
    return format_prescription_result(prescription_parser.parse(fields))["medications"]


def bag_medications(fields):
    return format_medicine_bag_result(medicine_bag_parser.parse(fields))["medications"]


# ------------------------------------------------------------------ 공통 함수


def test_min_confidence_takes_lowest_and_can_skip_symbol_only_pieces():
    pieces = [("->", 0.3), ("식후", 0.9), ("30분", 0.85)]

    assert min_confidence(pieces) == 0.3
    assert min_confidence(pieces, skip_symbols=True) == 0.85


@pytest.mark.parametrize("pieces", [[], [("식후", None)], [("·", 0.5)]])
def test_min_confidence_without_usable_value_is_none(pieces):
    assert min_confidence(pieces, skip_symbols=True) is None


def test_text_confidence_uses_only_pieces_under_the_text():
    pieces = [("세토펜현탁액", 0.97), ("(아세트아미노펜)/100(1)mL/병", 0.5)]

    assert text_confidence(pieces, "세토펜현탁액", skip_symbols=False) == 0.97
    assert text_confidence(pieces, "없는글자") is None


def test_pieces_in_span_with_text_joined_without_spaces():
    pieces = [("1일", 0.9), ("☑식후", 0.7), ("30분", 0.8)]

    # '1일☑식후30분'에서 '☑식후30분' (2~7번째 글자)
    assert pieces_in_span(pieces, 2, 8, sep="") == [("☑식후", 0.7), ("30분", 0.8)]


# ------------------------------------------------------------------ 처방전


def test_prescription_number_fields_use_their_own_box():
    fields = set_confidence(fake_prescription_fields(), "4.2", 510, 0.61)

    first = prescription_medications(fields)[0]["field_confidence"]

    assert first["dose_per_time"] == 0.61
    assert first["daily_count"] == first["total_days"] == first["insurance_code"] == READ


def test_prescription_name_ignores_ingredient_and_package_boxes():
    fields = replace_fields(
        fake_prescription_fields(),
        550,
        {"세토펜현탁액(아세트아미노펜)/100(1)mL/병"},
        [
            fake_field("세토펜현탁액", 140, 550, width=100, confidence=0.97),
            fake_field("(아세트아미노펜)/100(1)mL/병", 250, 550, width=230, confidence=0.4),
        ],
    )

    second = prescription_medications(fields)[1]

    assert second["name"] == "세토펜현탁액"
    assert second["field_confidence"]["name"] == 0.97


def test_prescription_code_and_name_in_one_box_share_its_confidence():
    fields = replace_fields(
        fake_prescription_fields(),
        510,
        {"643901230", "세파클러건조시럽(내복)/60(1)mL/병"},
        [fake_field("643901230 세파클러건조시럽(내복)/60(1)mL/병", 40, 510, width=440, confidence=0.72)],
    )

    first = prescription_medications(fields)[0]

    assert (first["insurance_code"], first["name"]) == ("643901230", "세파클러건조시럽")
    assert first["field_confidence"]["insurance_code"] == first["field_confidence"]["name"] == 0.72


def test_prescription_usage_skips_symbol_only_boxes():
    fields = replace_fields(
        fake_prescription_fields(),
        510,
        {"->식후", "30분"},
        [
            fake_field("->", 860, 510, confidence=0.3),
            fake_field("식후", 890, 510, confidence=0.9),
            fake_field("30분", 930, 510, confidence=0.85),
        ],
    )

    first = prescription_medications(fields)[0]

    assert first["usage"] == "식후 30분"
    assert first["field_confidence"]["usage"] == 0.85


def test_prescription_max_daily_count_uses_boxes_of_its_words():
    fields = set_confidence(fake_prescription_fields(), "최대", 550, 0.7)

    second = prescription_medications(fields)[1]

    assert second["max_daily_count"] == 4
    assert second["field_confidence"]["max_daily_count"] == 0.7
    assert second["field_confidence"]["daily_count"] is None  # 필요시 약은 하루 횟수가 비어 있다


# ------------------------------------------------------------------ 약봉투 복약안내 표


def test_bag_guide_dose_fields_use_boxes_where_values_were_read():
    fields = set_confidence(fake_medicine_bag_fields(), "5일분", 250, 0.6)

    first = bag_medications(fields)[0]

    assert (first["dose_per_time"], first["unit"], first["unit_source"]) == (4.2, "mL", "read")
    assert first["field_confidence"]["total_days"] == 0.6
    assert first["field_confidence"]["dose_per_time"] == first["field_confidence"]["unit"] == READ
    assert first["field_confidence"]["daily_count"] == READ  # '3회'
    assert first["field_confidence"]["insurance_code"] is None  # 약봉투에는 보험코드가 없다


def bag_with_dose(text, confidence=READ):
    """영수증 대조 없이 복약안내 글자만으로 확인이 필요한지 본다."""
    return [
        fake_field("약품사진", 650, 200),
        fake_field("주의사항", 1250, 200),
        fake_field("세토펜정", 760, 250),
        fake_field("[해열진통제]", 900, 250),
        fake_field(text, 1040, 250, width=170, confidence=confidence),
    ]


@pytest.mark.parametrize(
    ("text", "amount", "unit", "as_needed"),
    [
        ("1/2정씩 3회 5일분", 0.5, "정", False),
        ("0,25정씩 3회 5일분", 0.25, "정", False),
        ("0 25정씩 3회 5일분", None, "정", False),
        ("4.mL씩 3회 5일분", 4, "mL", False),
        ("1. 2정씩 3회 5일분", 1.2, "정", False),
        ("필요시 4.mL씩 5일분", 4, "mL", True),
        ("필요시 2. 5mL씩 5일분", 2.5, "mL", True),
    ],
)
def test_ambiguous_bag_dose_lowers_only_the_amount_confidence(text, amount, unit, as_needed):
    medication = bag_medications(bag_with_dose(text))[0]

    assert (medication["dose_per_time"], medication["unit"]) == (amount, unit)
    assert medication["as_needed"] is as_needed
    assert (medication["daily_count"], medication["total_days"]) == (None if as_needed else 3, 5)
    assert medication["field_confidence"] == {
        "name": READ,
        "insurance_code": None,
        "dose_per_time": 0.79 if amount is not None else None,
        "unit": READ,
        "daily_count": None if as_needed else READ,
        "max_daily_count": None,
        "total_days": READ,
        "usage": READ if as_needed else None,
    }
    assert medication["confidence"] == READ
    assert judge_ocr_confidence({"medications": [medication]})["level"] == OK


def test_ambiguous_bag_dose_never_raises_low_confidence():
    medication = bag_medications(bag_with_dose("1/2정씩 3회 5일분", confidence=0.61))[0]

    assert medication["field_confidence"]["dose_per_time"] == 0.61


@pytest.mark.parametrize(
    ("text", "amount"),
    [
        ("0.25정씩 3회 5일분", 0.25),
        ("0. 25정씩 3회 5일분", 0.25),
        ("O. 67포씩 3회 5일분", 0.67),
        ("6.25mL씩 3회 5일분", 6.25),
        ("No. 2정씩 3회 5일분", 2),
        ("(1.5정씩 3회 5일분", 1.5),
        ("1회1.5정씩 3회 5일분", 1.5),
        ("(0. 25정씩 3회 5일분", 0.25),
        ("필요시2.5mL씩 3일분", 2.5),
    ],
)
def test_complete_bag_dose_keeps_amount_and_confidence(text, amount):
    medication = bag_medications(bag_with_dose(text))[0]

    assert medication["dose_per_time"] == amount
    assert medication["field_confidence"]["dose_per_time"] == READ


def test_topical_bag_dose_keeps_usage_without_numeric_amount():
    medication = bag_medications(bag_with_dose("적당량씩 3회 5일분"))[0]

    assert medication["usage"] == "적당량"
    assert medication["field_confidence"]["usage"] == READ
    assert medication["dose_per_time"] is medication["field_confidence"]["dose_per_time"] is None


def test_bag_guide_usage_from_taking_time_check_box_has_no_confidence():
    # 맨 아래 체크 칸은 이 약 카드의 글자가 아니라서 용법 신뢰도에 넣지 않는다 (2026-12-03 결정)
    fields = set_confidence(fake_medicine_bag_fields(), "☑식후", 490, 0.5)

    first = bag_medications(fields)[0]

    assert first["usage"] == "식후 30분"
    assert first["field_confidence"]["usage"] is None


def test_bag_guide_as_needed_usage_and_max_daily_count():
    fields = set_confidence(fake_medicine_bag_fields(), "필요시", 330, 0.75)
    fields = set_confidence(fields, "4회", 330, 0.65)

    second = bag_medications(fields)[1]

    assert second["usage"] == "필요시"
    assert second["field_confidence"]["usage"] == 0.75
    assert (second["max_daily_count"], second["field_confidence"]["max_daily_count"]) == (4, 0.65)


def test_bag_guide_guessed_unit_has_no_unit_confidence():
    drug = {"명칭": "세파클러건조시럽", "1회용량": 4.2, "단위": None, "1일횟수": 3, "일수": 5, "신뢰도": 0.95,
            "칸신뢰도": {"1회용량": 0.9, "단위": 0.9, "1일횟수": 0.9, "일수": 0.9}}  # fmt: skip

    medication = format_bag_guide_medication(drug, None)

    assert (medication["unit"], medication["unit_source"]) == ("mL", "inferred")
    assert medication["field_confidence"]["unit"] is None


# ------------------------------------------------------------------ 약봉투 영수증 표


def test_bag_receipt_fields_use_their_own_box():
    fields = [f for f in fake_medicine_bag_fields() if f["boundingPoly"]["vertices"][0]["x"] < 600]  # 복약안내 없음
    fields = set_confidence(fields, "4.2", 610, 0.66)

    first = bag_medications(fields)[0]

    assert first["field_confidence"] == {
        "name": READ,
        "insurance_code": None,
        "dose_per_time": 0.66,
        "unit": None,  # 영수증 표에는 단위 칸이 없어 짐작한다
        "daily_count": READ,
        "max_daily_count": None,
        "total_days": READ,
        "usage": None,
    }


# ------------------------------------------------------------------ 결과 구조


def test_every_path_has_all_eight_keys_including_insurance_code():
    prescription = prescription_medications(fake_prescription_fields())
    guide = bag_medications(fake_medicine_bag_fields())
    receipt = format_medicine_bag_result({"영수증": {"약품내역": [{"명칭": "세파클러건조시럽", "투약량": 4.2}]}})

    for medication in [*prescription, *guide, *receipt["medications"]]:
        assert tuple(medication["field_confidence"]) == FIELD_CONFIDENCE_KEYS
        assert "insurance_code" in medication["field_confidence"]


def test_prescription_unit_is_guessed_so_has_no_confidence():
    medication = format_prescription_medication({"코드": "643901230", "명칭": "세파클러건조시럽/1mL", "1회투약량": 4})

    assert medication["unit_source"] == "inferred"
    assert medication["field_confidence"]["unit"] is None


def test_line_confidence_is_still_the_average():
    fields = set_confidence(fake_prescription_fields(), "4.2", 510, 0.15)

    first = prescription_medications(fields)[0]

    assert first["field_confidence"]["dose_per_time"] == 0.15
    assert first["confidence"] > 0.8  # 약 한 줄 평균은 바꾸지 않는다
