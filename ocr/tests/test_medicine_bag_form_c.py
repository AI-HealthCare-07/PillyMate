"""다른 양식 약봉투 c (좌 2열 카드형 복약안내 + 우 노란 세로 영수증) 실응답 검증 테스트.

참고: bag6_08_scan.json의 첫 약 이름은 실제 사진(카드·영수증 모두 '리스로마이신건조시럽125mg/5mL')과
처방전 정답(rx6_08_photo.json)에 맞춰 '리스로마이신건조시럽125mg'으로 기록했다.
"""

import json
from pathlib import Path

import pytest

from ocr import OK, RETAKE, judge_ocr_confidence
from ocr.ocr_pipeline import build_result_from_fields
from ocr.personal_info_masking import DUMMY_PATIENT_NAME, PHONE_NUMBER, RESIDENT_NUMBER
from ocr.tools.check_parser_accuracy import classify_wrong

TESTS_DIR = Path(__file__).resolve().parent
RESP_DIR = TESTS_DIR / "clova_responses_bag_form_c"
EXP_DIR = TESTS_DIR / "expected_results_bag_form_c"
DEV_STEMS = ("bag6_02_scan", "bag6_05_photo", "bag6_08_scan", "bag6_17_photo")
# 일수 칸이 비어 나오는 것을 알고 있는 (사진, 약 순서): bag6_02_scan 첫 약은 영수증 일수 숫자가 인식되지 않았다
BLANK_TOTAL_DAYS = {("bag6_02_scan", 0)}


def _load(stem: str):
    saved = json.loads((RESP_DIR / f"{stem}.json").read_text(encoding="utf-8"))
    expected = json.loads((EXP_DIR / f"{stem}.json").read_text(encoding="utf-8"))
    return saved["fields"], expected


@pytest.mark.parametrize("stem", DEV_STEMS)
def test_form_c_dev_images_match_expected_without_silent_errors(stem: str):
    fields, expected = _load(stem)
    result = build_result_from_fields(fields, "PILL_BAG")

    assert judge_ocr_confidence(result)["level"] == OK
    assert result["prescription_date"] == expected["prescription_date"]
    assert result["hospital_name"] == expected["hospital_name"]
    assert len(result["medications"]) == len(expected["medications"])
    assert [w for w in classify_wrong(result, expected) if w.kind == "silent"] == []

    for idx, (actual_med, exp_med) in enumerate(zip(result["medications"], expected["medications"], strict=True)):
        assert actual_med["name"] == exp_med["name"]
        assert actual_med["dose_per_time"] == exp_med["dose_per_time"]
        assert actual_med["daily_count"] == exp_med["daily_count"]
        if (stem, idx) in BLANK_TOTAL_DAYS:
            assert actual_med["total_days"] is None  # 영수증 일수 칸을 CLOVA가 못 읽음 → 비워 둔다 (지어내지 않는다)
        else:
            assert actual_med["total_days"] == exp_med["total_days"]
        assert actual_med["max_daily_count"] == exp_med["max_daily_count"]
        assert actual_med["as_needed"] == exp_med["as_needed"]
        assert actual_med["dosage_form"] == exp_med["dosage_form"]
        # 각주 문구가 효능에 섞이지 않았는지 확인
        efficacy = (actual_med.get("pharmacy_info") or {}).get("efficacy") or ""
        assert "가상" not in efficacy and "실제 인물" not in efficacy


def test_form_c_previously_misaligned_and_as_needed_cases():
    """bag6_05·08 오매칭 해결, bag6_02·17 필요시·최대 3회, bag6_08 주의/보관 분리 & DRY_SYRUP 0.79 하향."""
    fields_05, _ = _load("bag6_05_photo")
    res_05 = build_result_from_fields(fields_05, "PILL_BAG")
    assert [(m["name"], m["dose_per_time"], m["daily_count"], m["total_days"]) for m in res_05["medications"]] == [
        ("아지탑스건조시럽", 4.0, 1, 3),
        ("씨잘액", 2.5, 2, 5),
    ]

    fields_08, _ = _load("bag6_08_scan")
    res_08 = build_result_from_fields(fields_08, "PILL_BAG")
    assert [(m["name"], m["dose_per_time"], m["daily_count"], m["total_days"]) for m in res_08["medications"]] == [
        ("리스로마이신건조시럽125mg", 5.5, 2, 7),
        ("삼아아토크건조시럽", 0.9, 2, 7),
        ("광동푸로스판시럽", 2.5, 3, 7),
    ]
    assert res_08["medications"][0]["pharmacy_info"]["caution"] == "냉장 금지"
    assert res_08["medications"][0]["pharmacy_info"]["storage"] == "실온보관"
    assert res_08["medications"][1]["field_confidence"]["dose_per_time"] <= 0.79

    for stem in ("bag6_02_scan", "bag6_17_photo"):
        fields, _ = _load(stem)
        med = build_result_from_fields(fields, "PILL_BAG")["medications"][1]
        assert (med["as_needed"], med["daily_count"], med["max_daily_count"]) == (True, None, 3)
        assert med["field_confidence"]["max_daily_count"] > 0.8


def test_form_c_all_7_images_have_zero_stored_silent_errors_and_no_dropped_ok():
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


def test_form_c_saved_responses_are_masked():
    for path in sorted(RESP_DIR.glob("*.json")):
        fields = json.loads(path.read_text(encoding="utf-8"))["fields"]
        joined = " ".join(f["inferText"] for f in fields)
        assert DUMMY_PATIENT_NAME in joined, path.stem
        assert RESIDENT_NUMBER.findall(joined) == [], path.stem
        assert PHONE_NUMBER.findall(joined) == [], path.stem
