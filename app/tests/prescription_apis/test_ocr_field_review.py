"""S-04 확인 단계 — 약 이름 확인(name_review)과 항목별 신뢰도(field_checks)를 서로 따로 정하는지.

OCR이 남기는 스냅샷 칸(협의안): field_confidence = {name, dose_per_time, unit, daily_count, max_daily_count, total_days,
usage} → 0~1, unit_source = read | inferred. 0.8 미만인 칸만 확인 필요, 정확히 0.8은 정상.
"""

import json
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from app.services.guide import permit_ingredient_index as permit
from app.services.guide.permit_ingredient_index import PermitIngredientIndex, PermitItem
from app.services.ocr_snapshot import (
    FIELD_KEYS,
    field_checks,
    insurance_code_for_lookup,
    name_review,
    same_product_without_code,
)
from app.services.pill_bag_attach import _updated_snapshot
from app.services.prescription_query import to_registered_medication
from ocr.ocr_pipeline import build_result_from_fields

OCR_TESTS = Path(__file__).resolve().parents[3] / "ocr" / "tests"

TOBREX, TOBRADEX, MAXI = "653603021", "653603001", "643500802"
FAKE_INDEX = PermitIngredientIndex(
    [
        PermitItem("1", "토브렉스0.3%점안액(토브라마이신)", frozenset({"토브라마이신"}), (TOBREX,)),
        PermitItem("2", "토브라덱스점안액", frozenset({"토브라마이신", "덱사메타손"}), (TOBRADEX,)),
        PermitItem("3", "맥시부펜시럽(덱시부프로펜)", frozenset({"덱시부프로펜"}), (MAXI,)),
        PermitItem("4", "풀미코트레스퓰분무용현탁액0.5mg/2ml(부데소니드)", frozenset({"부데소니드"}), ("650700571",)),
        PermitItem("5", "풀미코트터부헬러200㎍/dose(부데소니드(미분화))", frozenset({"부데소니드"}), ("650700611",)),
        # 같은 상표·같은 함량인데 성분이 다른 품목이 둘 — 제품 하나로 정해지지 않는다
        PermitItem("6", "가나다라정5mg(가)", frozenset({"가"}), ()),
        PermitItem("7", "가나다라정5mg(나)", frozenset({"나"}), ()),
    ]
)


@pytest.fixture(autouse=True)
def fake_permit_index():
    with patch.object(permit, "default_permit_index", return_value=FAKE_INDEX):
        yield


OCR_VALUES = {
    "name": "맥시부펜시럽",
    "dose_per_time": 4.0,
    "unit": "mL",
    "daily_count": 3,
    "max_daily_count": None,
    "total_days": 3,
    "usage": "식후 30분",
}
ALL_GOOD = dict.fromkeys(OCR_VALUES, 0.95)


def medication(snapshot_extra=None, code=None, **current):
    snapshot = {**OCR_VALUES, **(snapshot_extra or {})}
    values = {k: snapshot.get(k) for k in OCR_VALUES}
    values["dose_per_time"] = Decimal("4.00") if values["dose_per_time"] is not None else None  # DB 칸은 Decimal
    values.update(current)
    return SimpleNamespace(
        id=1, insurance_code=code, as_needed=False, route=None, dosage_form=None, confidence=Decimal("0.79"),
        is_user_edited=False, ocr_value_snapshot=snapshot, **values,
    )  # fmt: skip


def confidences(**low):
    return {"field_confidence": {**ALL_GOOD, **low}, "unit_source": "read"}


# ------------------------------------------------------------------ 항목별 신뢰도


@pytest.mark.parametrize(
    ("low", "expected"),
    [
        ({}, []),  # 모두 정상
        ({"dose_per_time": 0.62}, ["dose_per_time"]),  # 복용량만 낮음
        ({"daily_count": 0.7}, ["daily_count"]),  # 횟수만 낮음
        ({"dose_per_time": 0.5, "total_days": 0.79, "usage": 0.6}, ["dose_per_time", "total_days", "usage"]),  # 여러 칸
        ({"dose_per_time": 0.8, "daily_count": 0.8}, []),  # 정확히 80%는 정상
        ({"dose_per_time": 0.7999}, ["dose_per_time"]),
        ({"unit": 0.4}, ["unit"]),  # 읽은 단위가 흐릿함
        ({"name": 0.55}, ["name"]),  # 보정하지 않은 이름이 흐릿함
    ],
)
def test_only_fields_below_80_percent_need_check(low, expected):
    assert field_checks(medication(confidences(**low))) == (expected, False)


def test_row_confidence_is_not_used_for_fields():
    """약 한 줄 신뢰도(0.79, 이름 보정으로 낮춘 값)가 낮아도 칸별 신뢰도가 높으면 확인 필요가 아니다."""
    med = medication(
        {**confidences(), "confidence": 0.79, "name": "맥시부펜시럽", "name_before_correction": "멕시부펜시럽"}
    )
    assert field_checks(med) == ([], False)


def test_corrected_name_is_checked_by_name_review_not_by_field_confidence():
    extra = {**confidences(name=0.4), "name_before_correction": "멕시부펜시럽"}
    assert field_checks(medication(extra))[0] == []


def test_read_value_without_confidence_is_not_treated_as_normal():
    extra = {"field_confidence": {**ALL_GOOD, "dose_per_time": None}, "unit_source": "read"}
    assert field_checks(medication(extra))[0] == ["dose_per_time"]
    extra = {"field_confidence": {k: v for k, v in ALL_GOOD.items() if k != "total_days"}, "unit_source": "read"}
    assert field_checks(medication(extra))[0] == ["total_days"]


def test_unsure_as_needed_from_ocr_is_asked():
    """소아 5차 rx5_21 알마겔: '속쓰릴 때 1포, 1일 최대 3회'를 OCR이 필요시로 알아보지 못하면
    하루 횟수·용법 신뢰도를 0.8 아래로 남긴다 → S-04가 두 칸을 묻는다 (OCR 실제 출력으로 확인)."""
    from ocr.ocr_result_formatter import format_prescription_medication

    usage = "속쓰릴 때 1포, 1일 최대 3회"
    ocr_med = format_prescription_medication(
        {
            "코드": "641100470", "명칭": "알마겔현탁액/1포", "1회투약량": 1, "1일투여횟수": 3, "총투약일수": 3,
            "용법": usage, "신뢰도": 0.98, "칸신뢰도": {"1일투여횟수": 0.98, "1회투약량": 0.98, "총투약일수": 0.98},
            "글자상자": {"명칭": [("알마겔현탁액/1포", 0.98)], "용법": [(usage, 0.98)]},
        }
    )  # fmt: skip
    med = SimpleNamespace(ocr_value_snapshot=ocr_med, **{k: ocr_med[k] for k in OCR_VALUES})

    low, _ = field_checks(med)

    assert ocr_med["daily_count"] == 3 and ocr_med["as_needed"] is False  # 값은 짐작해 바꾸지 않는다
    assert set(low) == {"daily_count", "usage"}


def test_prescription_total_mismatch_asks_for_three_fields():
    path = OCR_TESTS / "clova_responses_other_form" / "rx6_02_scan.json"
    fields = json.loads(path.read_text(encoding="utf-8"))["fields"]
    next(f for f in fields if f["inferText"] == "1T")["inferText"] = "17"
    read = build_result_from_fields(fields, "PRESCRIPTION")["medications"][0]
    med = SimpleNamespace(ocr_value_snapshot=read, **{key: read[key] for key in FIELD_KEYS})

    assert field_checks(med)[0] == ["dose_per_time", "daily_count", "total_days"]


def test_usage_without_confidence_is_not_asked():
    """약봉투 체크 칸 글자('식후 30분')로만 만든 용법은 OCR이 신뢰도를 주지 않는다 — 경고하지 않는다."""
    extra = {"field_confidence": {**ALL_GOOD, "usage": None}, "unit_source": "read"}
    assert field_checks(medication(extra))[0] == []
    # 다른 칸은 지금처럼: 값이 있는데 신뢰도가 없으면 확인 필요
    extra = {"field_confidence": {**ALL_GOOD, "usage": None, "dose_per_time": None}, "unit_source": "read"}
    assert field_checks(medication(extra))[0] == ["dose_per_time"]


def test_unread_value_is_left_to_missing_warning():
    """OCR이 읽지 못한 칸(값 없음)은 '비어 있음' 경고가 맡는다 — 신뢰도로 다시 묻지 않는다."""
    extra = {**confidences(dose_per_time=None), "dose_per_time": None}
    assert field_checks(medication(extra, dose_per_time=None))[0] == []


def test_guardian_edited_field_is_not_asked_again():
    med = medication(confidences(dose_per_time=0.5, daily_count=0.5), dose_per_time=Decimal("5.00"))
    assert field_checks(med)[0] == ["daily_count"]


def test_inferred_unit_is_reported_separately_not_as_low():
    extra = {"field_confidence": {**ALL_GOOD, "unit": None}, "unit_source": "inferred"}
    assert field_checks(medication(extra)) == ([], True)


def test_old_snapshot_without_field_confidence_is_unknown_not_normal():
    assert field_checks(medication()) == (None, None)
    assert field_checks(SimpleNamespace(ocr_value_snapshot=None)) == (None, None)


# ------------------------------------------------------------------ 약 이름 확인 단계 (서버 OCR 값 기준)


@pytest.mark.parametrize(
    ("snapshot", "code", "expected"),
    [
        # 보정 + 코드가 보정된 이름과 같은 제품 → 안내만
        (
            {"name": "토브렉스0.3%점안액", "name_before_correction": "토브렉스0.3%점인액"},
            TOBREX,
            ("notice", "code_confirmed"),
        ),
        ({"name": "맥시부펜시럽", "name_before_correction": "멕시부펜시럽"}, MAXI, ("notice", "code_confirmed")),
        # 보정 + 코드가 다른 제품 → 확인 필수
        (
            {"name": "토브렉스0.3%점안액", "name_before_correction": "토브렉스0.3%점인액"},
            TOBRADEX,
            ("required", "code_conflict"),
        ),
        # 코드 없음(약봉투): 상표 그대로·함량 뒤만 → 안내 / 상표를 글자 비교로만 고침 → 확인 필수
        (
            {"name": "토브렉스0.3%점안액", "name_before_correction": "토브렉스0.3%점인액"},
            None,
            ("notice", "product_confirmed"),
        ),
        (
            {"name": "풀미코트터부헬러200㎍", "name_before_correction": "풀미코트터부헬러200yg"},
            None,
            ("notice", "product_confirmed"),
        ),
        ({"name": "맥시부펜시럽", "name_before_correction": "멕시부펜시럽"}, None, ("required", "name_only")),
        # 코드가 허가정보에 없음(확인 못 함) → 코드 없는 것과 같게
        ({"name": "맥시부펜시럽", "name_before_correction": "멕시부펜시럽"}, "999999999", ("required", "name_only")),
        # 보정 없음: 코드와 이름이 다른 제품 → 확인 필수 / 이름이 허가정보에 없으면 판단하지 않음
        ({"name": "토브렉스점안액"}, TOBRADEX, ("required", "code_conflict")),
        ({"name": "토브렉스0.3%점안액"}, TOBREX, ("none", None)),
        ({"name": "코푸시럽"}, TOBRADEX, ("none", None)),
        ({"name": "코푸시럽"}, None, ("none", None)),
    ],
)
def test_name_review_levels(snapshot, code, expected):
    med = SimpleNamespace(insurance_code=code, ocr_value_snapshot=snapshot, name=snapshot["name"])
    assert name_review(med) == expected


def test_same_brand_alone_is_not_enough_without_code():
    """상표가 같아도 공식 제품 하나로 정해지지 않거나, OCR 보정이 재현되지 않거나, 함량 숫자가 다르면 notice가 아니다."""
    # 허가정보에 없는 이름으로 '보정'된 경우(공식 제품 없음)
    assert not same_product_without_code("토브렉스0.3%점인액", "토브렉스0.3%점연액", None)
    # 함량 숫자가 바뀐 경우
    assert not same_product_without_code("토브렉스0.5%점인액", "토브렉스0.3%점안액", None)
    # OCR 보정 로직으로 다시 고치면 다른 결과가 나오는 경우(보정 근거가 유효하지 않음)
    with patch("app.services.ocr_snapshot.correct_drug_name", return_value=SimpleNamespace(name="토브렉스0.3%점인액")):
        assert not same_product_without_code("토브렉스0.3%점인액", "토브렉스0.3%점안액", None)
    # 같은 상표·함량의 품목이 성분이 둘로 갈리면 제품 하나로 정해지지 않는다
    with patch("app.services.ocr_snapshot.correct_drug_name", return_value=SimpleNamespace(name="가나다라정5mg")):
        assert not same_product_without_code("가나다라정5mq", "가나다라정5mg", None)


@pytest.mark.parametrize(
    ("code_confidence", "expected"),
    [
        (0.95, ("notice", "code_confirmed")),
        (0.8, ("notice", "code_confirmed")),  # 정확히 80%는 믿는다
        (0.6, ("notice", "product_confirmed")),  # 코드를 믿지 않고 코드 없는 약처럼 본다
        (None, ("notice", "product_confirmed")),  # 항목별 신뢰도는 있는데 코드 신뢰도가 없으면 믿지 않는다
    ],
)
def test_low_confidence_insurance_code_is_not_trusted(code_confidence, expected):
    snapshot = {
        "name": "토브렉스0.3%점안액",
        "name_before_correction": "토브렉스0.3%점인액",
        "field_confidence": {**ALL_GOOD, "insurance_code": code_confidence},
    }
    med = SimpleNamespace(insurance_code=TOBREX, ocr_value_snapshot=snapshot, name="토브렉스0.3%점안액")
    assert name_review(med) == expected
    assert insurance_code_for_lookup(med) == (TOBREX if code_confidence and code_confidence >= 0.8 else None)


def test_guardian_confirming_conflicting_name_does_not_trust_code():
    """보험코드(토브라덱스)와 이름(토브렉스)이 충돌한 약은 보호자가 '이름이 맞아요'로 확인해도 코드를 쓰지 않는다."""
    med = SimpleNamespace(insurance_code=TOBRADEX, ocr_value_snapshot={"name": "토브렉스점안액"}, name="토브렉스점안액")
    assert name_review(med) == ("required", "code_conflict")
    assert insurance_code_for_lookup(med) is None
    # 직접 고친 이름이 코드 품목과 같은 제품이면 그때만 쓴다
    renamed = SimpleNamespace(
        insurance_code=TOBRADEX, ocr_value_snapshot={"name": "토브렉스점안액"}, name="토브라덱스점안액"
    )
    assert insurance_code_for_lookup(renamed) == TOBRADEX


def test_name_review_ignores_what_client_renamed():
    """확인 단계는 서버에 저장된 OCR 값으로 정한다. 지금 이름을 다른 것으로 바꿔도 단계는 그대로."""
    snapshot = {"name": "맥시부펜시럽", "name_before_correction": "멕시부펜시럽"}
    med = SimpleNamespace(insurance_code=None, ocr_value_snapshot=snapshot, name="아무이름")
    assert name_review(med) == ("required", "name_only")


def test_api_medication_carries_both_reviews_separately():
    snapshot = {**OCR_VALUES, **confidences(dose_per_time=0.6), "name_before_correction": "멕시부펜시럽"}
    med = medication(snapshot)
    med.id, med.efficacy = 9, None
    body = to_registered_medication(med).model_dump()
    assert (body["name_review"], body["name_review_reason"]) == ("required", "name_only")
    assert (body["low_fields"], body["unit_inferred"]) == (["dose_per_time"], False)
    assert body["low_confidence"] is True  # 예전 칸(약 한 줄 0.79)은 그대로 두지만 화면은 low_fields를 먼저 쓴다


# ------------------------------------------------------------------ 약봉투 복약안내 ↔ 영수증 숫자 대조


def bag_medication_different_from_receipt():
    """2차 bag2_16: 복약안내는 1.5포, 영수증은 15로 읽은 약 (OCR 결과 그대로)."""
    path = OCR_TESTS / "clova_responses_bag_2nd" / "bag2_16_photo.json"
    result = build_result_from_fields(json.loads(path.read_text(encoding="utf-8"))["fields"], "PILL_BAG")
    return next(m for m in result["medications"] if m["name"] == "비오플250산")


def test_dose_different_from_receipt_is_asked():
    read = bag_medication_different_from_receipt()

    low, _ = field_checks(SimpleNamespace(ocr_value_snapshot=read, **{key: read[key] for key in FIELD_KEYS}))

    assert low == ["dose_per_time"]


def test_dose_filled_from_bag_different_from_receipt_is_asked():
    """처방전의 빈 용량을 약봉투로 채운 경우에도 표시가 옮겨진다."""
    read = bag_medication_different_from_receipt()
    stored = {
        **OCR_VALUES,
        "dose_per_time": None,
        "field_confidence": {**ALL_GOOD, "dose_per_time": None},
        "unit_source": "read",
    }
    med = SimpleNamespace(name=stored["name"], ocr_value_snapshot=stored)

    snapshot = _updated_snapshot(med, read, {"dose_per_time": read["dose_per_time"]}, None)

    assert snapshot["field_confidence"]["dose_per_time"] == 0.79
    low, _ = field_checks(SimpleNamespace(ocr_value_snapshot=snapshot, **{key: snapshot[key] for key in FIELD_KEYS}))
    assert low == ["dose_per_time"]


@pytest.mark.parametrize(
    ("flag", "as_needed", "edited", "expected"),
    [(True, False, False, True), (True, True, False, False), (True, False, True, False), (False, False, False, False)],
)
def test_api_as_needed_check(flag, as_needed, edited, expected):
    med = medication(
        {
            **confidences(daily_count=0.79, usage=0.6),
            "as_needed_check": flag,
            "as_needed_low_fields": ["daily_count", "total_days"],
            "pill_bag": {"max_daily_count": 4},
        }
    )
    med.as_needed, med.is_user_edited = as_needed, edited
    result = to_registered_medication(med)
    assert result.as_needed_check is expected
    assert result.as_needed_low_fields == (["daily_count"] if expected else [])
    assert result.max_daily_count == (4 if expected else None)


@pytest.mark.parametrize("count", [1, 4, 24])
def test_bag_max_count_only_in_unconfirmed_response(count):
    bag = {"max_daily_count": count, "max_daily_count_low": True}
    med = medication({**confidences(), "as_needed_check": True, "pill_bag": bag})
    result = to_registered_medication(med)
    assert result.max_daily_count == count
    assert result.low_fields == ["max_daily_count"]
    assert result.as_needed_low_fields == []
    assert med.max_daily_count is None
    confirmed = to_registered_medication(med, confirmed=True)
    assert confirmed.max_daily_count is None
    assert confirmed.low_fields == []


@pytest.mark.parametrize("count", [0, 25, True, 4.0, "4", None])
def test_invalid_bag_max_count_is_ignored(count):
    bag = {"max_daily_count": count, "max_daily_count_low": True}
    med = medication({**confidences(), "as_needed_check": True, "pill_bag": bag})
    result = to_registered_medication(med)
    assert result.max_daily_count is None
    assert result.low_fields == []


def test_bag_max_count_preserves_old_snapshot_and_prescription_count():
    bag = {"max_daily_count": 4, "max_daily_count_low": True}
    snapshot = {"as_needed_check": True, "pill_bag": bag}
    result = to_registered_medication(medication(snapshot))
    assert result.max_daily_count == 4
    assert result.low_fields is None
    med = medication({**snapshot, **confidences(), "max_daily_count": 2})
    result = to_registered_medication(med)
    assert result.max_daily_count == 2
    assert result.low_fields == []


def test_api_mismatch_only_for_low_unedited_fields():
    mismatch = {"number_mismatch_fields": ["daily_count", "dose_per_time", "total_days"]}
    med = medication({**confidences(daily_count=0.5, dose_per_time=0.6, usage=0.7), **mismatch}, daily_count=2)
    assert to_registered_medication(med).mismatch_low_fields == ["dose_per_time"]
    assert to_registered_medication(medication(mismatch)).mismatch_low_fields == []
    assert to_registered_medication(medication(confidences(daily_count=0.5))).mismatch_low_fields == []
