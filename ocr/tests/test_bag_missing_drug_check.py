import json
from pathlib import Path

import pytest

from ocr import RETAKE, judge_ocr_confidence
from ocr.bag_missing_drug_check import missing_drug_names, printed_drug_names
from ocr.medicine_bag_parser import parse, parse_bag_date
from ocr.ocr_pipeline import build_result_from_fields
from ocr.tests.fake_clova_fields import fake_field, fake_medicine_bag_fields

TESTS_DIR = Path(__file__).resolve().parent
BAG_DIRS = (
    "clova_responses",
    "clova_responses_pediatric_3rd",
    "clova_responses_pediatric_5th",
    "clova_responses_bag_2nd",
)


def _consistent_bag_fields():
    """영수증과 복약안내의 약 목록이 일치하는 가짜 약봉투 (원본은 OK)."""
    return [f for f in fake_medicine_bag_fields() if f["boundingPoly"]["vertices"][0]["y"] != 650]


def test_dropped_category_bracket_is_not_ok():
    """[해열진통제] 대괄호가 빠지면 세토펜현탁액이 탈락하지만, 사전 누락 감지로 OK 대신 RETAKE가 된다."""
    base = _consistent_bag_fields()
    before = build_result_from_fields(base, "PILL_BAG")
    assert len(before["medications"]) == 3
    assert judge_ocr_confidence(before)["level"] == "OK"

    broken = [{**f, "inferText": "해열진통제"} if f["inferText"] == "[해열진통제]" else f for f in base]
    after = build_result_from_fields(broken, "PILL_BAG")
    assert len(after["medications"]) == 2
    assert judge_ocr_confidence(after)["level"] == RETAKE
    assert all(m["confidence"] <= 0.59 and m["confidence_before_correction"] <= 0.59 for m in after["medications"])


def test_printed_drug_names_handles_parentheses_and_underscore_suffix():
    """b·c 양식의 미닫힘 괄호·_(성상)·함량 접미사가 붙은 상자에서도 사전 상표를 잡는다."""
    found = printed_drug_names(
        [
            "애니펜시럽(덱시부프로펜",
            "광동푸로스판시럽_(맑은 갈색 현탁시럽)",
            "리스로마이신건조시럽125mg/5mL(클래리트…",
        ]
    )
    assert {"애니펜시럽", "광동푸로스판시럽", "리스로마이신건조시럽"} <= found


def test_saved_bags_have_no_missing_drug():
    """저장된 기존 약봉투 85장에서 누락 감지의 헛경고(false positive)는 0장이다."""
    checked = 0
    for folder in BAG_DIRS:
        for path in sorted((TESTS_DIR / folder).glob("bag*.json")):
            saved = json.loads(path.read_text(encoding="utf-8"))
            parsed = parse(saved["fields"])
            result = build_result_from_fields(saved["fields"], "PILL_BAG")
            assert missing_drug_names(parsed["인쇄된약이름"], result["medications"]) == set(), path.name
            checked += 1
    assert checked == 85


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("2026-11-12", "2026-11-12"),
        ("2026.12.13", "2026-12-13"),
        ("2026. 12. 13", "2026-12-13"),
        ("20261112", "2026-11-12"),
        ("조제일 2026.12.13", "2026-12-13"),
        ("2026111200231", None),
        ("20261399", None),
        ("19980105", None),
    ],
)
def test_parse_bag_date_formats_and_guards(raw, expected):
    assert parse_bag_date(raw) == expected


def test_date_without_separator_and_dot_separator_in_both_panels():
    """영수증의 8자리 무구분자(20261112)와 복약안내의 점 구분자(2026.12.13, '조제일' 라벨)를 모두 읽는다."""
    # 영수증만 8자리 무구분자
    fields_8digit = [
        {**f, "inferText": "20261112"} if f["inferText"] == "2026-11-12" else f for f in _consistent_bag_fields()
    ]
    assert build_result_from_fields(fields_8digit, "PILL_BAG")["prescription_date"] == "2026-11-12"

    # 복약안내 '조제일' 라벨 + 점 구분자 (CLOVA가 점으로 쪼갠 상자 포함) + 비조제일(최근내방일·복약만료일) 무시
    fields_dot = [f for f in _consistent_bag_fields() if f["inferText"] not in ("조제일자", "2026-11-12")] + [
        fake_field("최근내방일", 40, 540),
        fake_field("2026-11-01", 160, 540),
        fake_field("복약만료일", 650, 140),
        fake_field("2026.12.17", 760, 140),
        fake_field("조제일", 1000, 120),
        fake_field("2026", 1080, 120),
        fake_field(".", 1125, 120),
        fake_field("12", 1135, 120),
        fake_field(".", 1160, 120),
        fake_field("13", 1170, 120),
    ]
    assert build_result_from_fields(fields_dot, "PILL_BAG")["prescription_date"] == "2026-12-13"


def test_long_number_is_not_date():
    fields = [
        {**f, "inferText": "2026111200231"} if f["inferText"] == "2026-11-12" else f for f in _consistent_bag_fields()
    ]
    assert build_result_from_fields(fields, "PILL_BAG")["prescription_date"] is None
