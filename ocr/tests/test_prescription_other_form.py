"""머리글과 질병분류기호 칸의 배치가 다른 처방전을 읽는다."""

import json
import math
from copy import deepcopy
from pathlib import Path

import pytest

from ocr import prescription_parser
from ocr.ocr_confidence_policy import judge_ocr_confidence
from ocr.ocr_pipeline import build_result_from_fields
from ocr.ocr_result_formatter import format_prescription_medication, total_amount_mismatched
from ocr.personal_info_masking import DUMMY_PATIENT_NAME, DUMMY_RESIDENT_NUMBER, RESIDENT_NUMBER
from ocr.text_layout_utils import build_rows, to_boxes
from ocr.tools.check_parser_accuracy import compare_result

TESTS_DIR = Path(__file__).resolve().parent
RESPONSES = TESTS_DIR / "clova_responses_other_form"
CODES = {
    "rx6_01_photo": ["670502541", "653700240"],
    "rx6_02_scan": ["642507540", "641600030", "653402670"],
}
USAGES = {
    "rx6_01_photo": ["아침·저녁 식후", "아침·저녁 식후, 물 충분히"],
    "rx6_02_scan": ["아침 식후·취침 전", "식전 30분", "식후 1시간, 씹어서"],
}
VALUES = {
    "rx6_01_photo": [(10.0, "mL", 2, 14), (1.0, "정", 2, 14)],
    "rx6_02_scan": [(1.0, "정", 2, 14), (1.0, "정", 3, 14), (1.0, "정", 3, 14)],
}


def load_fields(name: str) -> list[dict]:
    return json.loads((RESPONSES / f"{name}.json").read_text(encoding="utf-8"))["fields"]


def replace_text(fields, old, new) -> list[dict]:
    copied = deepcopy(fields)
    next(f for f in copied if f["inferText"] == old)["inferText"] = new
    return copied


def shift_y(field, dy):
    for point in field["boundingPoly"]["vertices"]:
        point["y"] += dy


@pytest.mark.parametrize("name", CODES)
def test_finds_every_drug_and_full_usage(name):
    drugs = prescription_parser.parse(load_fields(name))["처방의약품"]
    assert [d["코드"] for d in drugs] == CODES[name]
    assert [d["용법"] for d in drugs] == USAGES[name]


@pytest.mark.parametrize("name", CODES)
@pytest.mark.parametrize(("old", "new"), [("투여량", "1회투여량"), ("투여횟수", "횟수"), ("일수", "총투약일수")])
def test_header_name_variants(name, old, new):
    fields = replace_text(load_fields(name), old, new)
    drugs = prescription_parser.parse(fields)["처방의약품"]
    assert [d["코드"] for d in drugs] == CODES[name]


def split_box(fields, old, first, second):
    index = next(i for i, f in enumerate(fields) if f["inferText"] == old)
    left, right = fields[index], deepcopy(fields[index])
    left["inferText"], right["inferText"] = first, second
    left["lineBreak"] = False
    left_points = left["boundingPoly"]["vertices"]
    right_points = right["boundingPoly"]["vertices"]
    for a, b in ((0, 1), (3, 2)):
        left_points[b]["x"] = right_points[a]["x"] = (left_points[a]["x"] + right_points[b]["x"]) / 2
    fields.insert(index + 1, right)
    return index


@pytest.mark.parametrize("name", CODES)
def test_split_total_header_keeps_total_out_of_usage(name):
    fields = load_fields(name)
    index = split_box(fields, "총량", "총", "량")

    drugs = prescription_parser.parse(fields)["처방의약품"]
    assert [d["용법"] for d in drugs] == USAGES[name]
    boxes = to_boxes(fields)
    assert prescription_parser.drug_table_headers(build_rows(boxes))["총량"].x1 == boxes[index + 1].x1


@pytest.mark.parametrize(("name", "date"), [("rx6_01_photo", "2026년12월14일"), ("rx6_02_scan", "2026년12월13일")])
def test_long_issue_number_is_not_a_drug(name, date):
    fields = replace_text(load_fields(name), date, "2026121400118")
    drugs = prescription_parser.parse(fields)["처방의약품"]
    assert [d["코드"] for d in drugs] == CODES[name]


def test_long_issue_number_is_not_a_drug_in_original_form():
    path = TESTS_DIR / "clova_responses_pediatric_5th" / "rx5_07_photo.json"
    fields = json.loads(path.read_text(encoding="utf-8"))["fields"]
    index = next(i for i, f in enumerate(fields) if f["inferText"] == "교부번호")
    fields[index + 1]["inferText"] = "2026121400118"
    drugs = prescription_parser.parse(fields)["처방의약품"]
    assert [d["코드"] for d in drugs] == ["655604981", "694002011"]


@pytest.mark.parametrize("name", CODES)
@pytest.mark.parametrize("label", ["투약량", "투여량"])
@pytest.mark.parametrize("dy", [-12, 12])
def test_total_dose_header_is_not_dose(name, dy, label):
    fields = load_fields(name)
    total = next(f for f in fields if f["inferText"] == "총량")
    total["inferText"] = label
    shift_y(total, dy)
    headers = prescription_parser.drug_table_headers(build_rows(to_boxes(fields)))
    assert headers["총량"].cx > headers["총투약일수"].cx > headers["1회투약량"].cx
    drugs = prescription_parser.parse(fields)["처방의약품"]
    assert [d["코드"] for d in drugs] == CODES[name]
    assert [d["용법"] for d in drugs] == USAGES[name]


@pytest.mark.parametrize(
    ("name", "code", "expected"), [("rx6_01_photo", "K59.0", ["K590"]), ("rx6_02_scan", "K21.9", ["K219"])]
)
@pytest.mark.parametrize("dy", [-30, -15, 0, 15, 30])
def test_disease_code_survives_vertical_shift(name, code, expected, dy):
    fields = load_fields(name)
    shift_y(next(f for f in fields if f["inferText"] == code), dy)
    assert prescription_parser.parse(fields)["질병분류기호"] == expected


@pytest.mark.parametrize("name", CODES)
def test_lower_label_is_not_disease_code_boundary(name):
    fields = replace_text(load_fields(name), "처방의", "처방익")
    rows = build_rows(to_boxes(fields))
    assert prescription_parser.disease_code_area(rows)[1] == math.inf


@pytest.mark.parametrize("name", CODES)
def test_no_patient_info_in_saved_responses(name):
    text = (RESPONSES / f"{name}.json").read_text(encoding="utf-8")
    assert set(RESIDENT_NUMBER.findall(text)) <= {DUMMY_RESIDENT_NUMBER}
    assert DUMMY_PATIENT_NAME in text


@pytest.mark.parametrize(
    ("text", "column", "expected"),
    [
        ("10mL", "1회투약량", ("10", "mL")),
        ("0.5T", "1회투약량", ("0.5", "T")),
        ("2회", "1일투여횟수", ("2", "회")),
        ("14일", "총투약일수", ("14", "일")),
        ("5", "1회투약량", ("5", None)),
        ("1P", "1회투약량", ("1P", None)),
        ("500mg", "1회투약량", ("500mg", None)),
        ("2회", "총투약일수", ("2회", None)),
    ],
)
def test_split_unit(text, column, expected):
    assert prescription_parser.split_unit(text, column) == expected


@pytest.mark.parametrize("name", VALUES)
def test_reads_amounts_and_units(name):
    result = build_result_from_fields(load_fields(name), "PRESCRIPTION")
    meds = result["medications"]
    assert [(m["dose_per_time"], m["unit"], m["daily_count"], m["total_days"]) for m in meds] == VALUES[name]
    assert {m["unit_source"] for m in meds} == {"read"}
    assert all(m["field_confidence"]["unit"] == m["field_confidence"]["dose_per_time"] for m in meds)
    assert judge_ocr_confidence(result)["level"] == "OK"


@pytest.mark.parametrize("name", VALUES)
def test_other_form_matches_expected_result_exactly(name):
    expected = json.loads((TESTS_DIR / "expected_results_other_form" / f"{name}.json").read_text(encoding="utf-8"))
    result = build_result_from_fields(load_fields(name), "PRESCRIPTION")
    assert not [(field, a, e) for field, ok, a, e in compare_result(result, expected) if not ok]


def test_separate_unit_box_falls_back_to_inferred():
    fields = load_fields("rx6_01_photo")
    split_box(fields, "10mL", "10", "mL")
    med = build_result_from_fields(fields, "PRESCRIPTION")["medications"][0]
    assert (med["dose_per_time"], med["unit"], med["unit_source"]) == (10.0, "mL", "inferred")
    assert med["field_confidence"]["unit"] is None


def test_unknown_unit_leaves_dose_empty():
    fields = replace_text(load_fields("rx6_02_scan"), "1T", "1P")
    med = build_result_from_fields(fields, "PRESCRIPTION")["medications"][0]
    assert med["dose_per_time"] is None


@pytest.mark.parametrize(("suffix", "unit"), [("Tab", "정"), ("C", "캡슐"), ("CAP", "캡슐"), ("G", "g")])
def test_dose_unit_ignores_case(suffix, unit):
    fields = replace_text(load_fields("rx6_02_scan"), "1T", f"1{suffix}")
    med = build_result_from_fields(fields, "PRESCRIPTION")["medications"][0]
    assert (med["dose_per_time"], med["unit"], med["unit_source"]) == (1.0, unit, "read")


@pytest.mark.parametrize(
    ("dose", "count", "days", "total", "expected"),
    [
        (10, 2, 14, 280, False),
        (17, 2, 14, 28, True),
        (3.3, 3, 3, 29.7, False),
        (0.3, 3, 5, 5, False),
        (0.3, 3, 5, 6, True),
        (10, 2, 14, 282, False),
        (1, 2, 14, None, False),
        (None, 2, 14, 28, False),
        (1, None, 14, 28, False),
        (1, 2, None, 28, False),
    ],
)
def test_total_amount_mismatched(dose, count, days, total, expected):
    drug = {"1회투약량": dose, "1일투여횟수": count, "총투약일수": days, "총량": total}
    assert total_amount_mismatched(drug) is expected


def test_misread_dose_is_flagged_but_not_changed():
    fields = load_fields("rx6_02_scan")
    original = build_result_from_fields(fields, "PRESCRIPTION")
    result = build_result_from_fields(replace_text(fields, "1T", "17"), "PRESCRIPTION")
    first, second, _ = result["medications"]
    assert first["dose_per_time"] == 17.0
    assert [first["field_confidence"][k] for k in ("dose_per_time", "daily_count", "total_days")] == [0.79] * 3
    assert second["field_confidence"]["dose_per_time"] > 0.8
    assert first["confidence"] == original["medications"][0]["confidence"]
    assert judge_ocr_confidence(result)["level"] == judge_ocr_confidence(original)["level"]


def test_total_only_used_to_cap_and_mark_three_fields():
    drug = prescription_parser.parse(load_fields("rx6_01_photo"))["처방의약품"][0]
    assert drug["총량"] == 280
    drug["칸신뢰도"]["1일투여횟수"] = 0.61
    original = format_prescription_medication(drug)
    assert "총량" not in original and "total_amount" not in original
    original["field_confidence"].update(dose_per_time=0.79, total_days=0.79)
    original["number_mismatch_fields"] = ["daily_count", "dose_per_time", "total_days"]
    assert format_prescription_medication({**drug, "총량": 28}) == original


def test_as_needed_uses_count_on_prescription_for_total():
    drug = prescription_parser.parse(load_fields("rx6_02_scan"))["처방의약품"][0]
    med = format_prescription_medication({**drug, "용법": "필요시", "총량": 17})
    assert med["daily_count"] is None
    assert med["field_confidence"]["daily_count"] is None
    assert med["field_confidence"]["dose_per_time"] == med["field_confidence"]["total_days"] == 0.79


@pytest.mark.parametrize(("days", "total"), [(14, 28), (None, 28), (14, None)])
def test_close_days_and_total_columns_do_not_share_numbers(days, total):
    fields = load_fields("rx6_02_scan")
    for text, value, dx in (("총량", "총량", -50), ("14일", days, 0), ("28T", total, -70)):
        field = next(f for f in fields if f["inferText"] == text)
        field["inferText"] = str(value) if value is not None else ""
        for point in field["boundingPoly"]["vertices"]:
            point["x"] += dx
    drug = prescription_parser.parse(fields)["처방의약품"][0]
    assert (drug["총투약일수"], drug["총량"]) == (days, total)


def test_total_is_empty_without_header():
    fields = replace_text(load_fields("rx6_02_scan"), "총량", "")
    assert prescription_parser.parse(fields)["처방의약품"][0]["총량"] is None
