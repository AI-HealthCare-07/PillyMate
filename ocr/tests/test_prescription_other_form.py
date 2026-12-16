"""머리글과 질병분류기호 칸의 배치가 다른 처방전을 읽는다."""

import json
import math
from copy import deepcopy
from pathlib import Path

import pytest

from ocr import prescription_parser
from ocr.personal_info_masking import DUMMY_PATIENT_NAME, DUMMY_RESIDENT_NUMBER, RESIDENT_NUMBER
from ocr.text_layout_utils import build_rows, to_boxes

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


@pytest.mark.parametrize("name", CODES)
def test_split_total_header_keeps_total_out_of_usage(name):
    fields = load_fields(name)
    index = next(i for i, f in enumerate(fields) if f["inferText"] == "총량")
    left, right = fields[index], deepcopy(fields[index])
    left["inferText"], right["inferText"] = "총", "량"
    left["lineBreak"] = False
    left_points = left["boundingPoly"]["vertices"]
    right_points = right["boundingPoly"]["vertices"]
    for a, b in ((0, 1), (3, 2)):
        left_points[b]["x"] = right_points[a]["x"] = (left_points[a]["x"] + right_points[b]["x"]) / 2
    fields.insert(index + 1, right)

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
