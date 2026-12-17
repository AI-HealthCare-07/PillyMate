"""다른 양식 약봉투 b (좌 영수증 2줄 헤더 + 우 줄무늬 표형 복약안내) 실응답 검증 테스트."""

import json
from pathlib import Path

import pytest

from ocr import OK, RETAKE, judge_ocr_confidence
from ocr.ocr_pipeline import build_result_from_fields
from ocr.personal_info_masking import DUMMY_PATIENT_NAME, PHONE_NUMBER, RESIDENT_NUMBER
from ocr.tools.check_parser_accuracy import classify_wrong

TESTS_DIR = Path(__file__).resolve().parent
RESP_DIR = TESTS_DIR / "clova_responses_bag_form_b"
EXP_DIR = TESTS_DIR / "expected_results_bag_form_b"
DEV_STEMS = ("bag6_01_photo", "bag6_04_scan", "bag6_16_scan", "bag6_19_photo")


def _load(stem: str):
    saved = json.loads((RESP_DIR / f"{stem}.json").read_text(encoding="utf-8"))
    expected = json.loads((EXP_DIR / f"{stem}.json").read_text(encoding="utf-8"))
    return saved["fields"], expected


@pytest.mark.parametrize("stem", DEV_STEMS)
def test_form_b_dev_images_match_expected_without_silent_errors(stem: str):
    fields, expected = _load(stem)
    result = build_result_from_fields(fields, "PILL_BAG")

    assert judge_ocr_confidence(result)["level"] == OK
    assert result["prescription_date"] == expected["prescription_date"]
    assert result["hospital_name"] == expected["hospital_name"]
    assert len(result["medications"]) == len(expected["medications"])
    assert [w for w in classify_wrong(result, expected) if w.kind == "silent"] == []

    for actual_med, exp_med in zip(result["medications"], expected["medications"], strict=True):
        assert actual_med["name"] == exp_med["name"]
        assert actual_med["dose_per_time"] == exp_med["dose_per_time"]
        assert actual_med["daily_count"] == exp_med["daily_count"]
        assert actual_med["total_days"] == exp_med["total_days"]
        assert actual_med["max_daily_count"] == exp_med["max_daily_count"]
        assert actual_med["as_needed"] == exp_med["as_needed"]
        assert actual_med["dosage_form"] == exp_med["dosage_form"]
        assert actual_med["pharmacy_info"] and actual_med["pharmacy_info"].get("category")


def test_form_b_as_needed_and_powder_confidence_rules():
    """bag6_16 필요시 2약의 max_daily_count=3·신뢰도, bag6_04 세립(POWDER)의 dose_per_time 0.79 하향 확인."""
    fields_16, _ = _load("bag6_16_scan")
    res_16 = build_result_from_fields(fields_16, "PILL_BAG")
    for med in res_16["medications"]:
        assert (med["as_needed"], med["daily_count"], med["max_daily_count"]) == (True, None, 3)
        assert med["field_confidence"]["max_daily_count"] > 0.8
        assert med["field_confidence"]["usage"] > 0.8

    fields_04, _ = _load("bag6_04_scan")
    res_04 = build_result_from_fields(fields_04, "PILL_BAG")
    powder = res_04["medications"][0]
    assert powder["dosage_form"] == "POWDER"
    assert powder["unit_source"] == "inferred"
    assert powder["field_confidence"]["dose_per_time"] <= 0.79


def test_form_b_all_7_images_have_zero_stored_silent_errors_and_no_dropped_ok():
    """개발용 4장 + 확인용 3장 전체에서 저장되는 조용한 오류 0건, 빠진 약이 있는데 OK/REVIEW인 장 0건."""
    paths = sorted(RESP_DIR.glob("*.json"))
    assert len(paths) == 7
    ok_count = 0
    for path in paths:
        fields, expected = _load(path.stem)
        result = build_result_from_fields(fields, "PILL_BAG")
        verdict = judge_ocr_confidence(result)["level"]
        if verdict != RETAKE:
            ok_count += 1
            assert len(result["medications"]) == len(expected["medications"]), path.stem
            assert [w for w in classify_wrong(result, expected) if w.kind == "silent"] == [], path.stem
    assert ok_count >= 6


def test_form_b_saved_responses_are_masked():
    for path in sorted(RESP_DIR.glob("*.json")):
        fields = json.loads(path.read_text(encoding="utf-8"))["fields"]
        joined = " ".join(f["inferText"] for f in fields)
        assert DUMMY_PATIENT_NAME in joined, path.stem
        assert RESIDENT_NUMBER.findall(joined) == [], path.stem
        assert PHONE_NUMBER.findall(joined) == [], path.stem
