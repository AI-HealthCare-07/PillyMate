"""check_parser_accuracy의 '틀린 칸 나누기': 틀린 칸을 빈칸 / 확인 표시 있음 / 조용한 오류로 나눈다.

확인 표시는 BE ocr_snapshot.field_checks(S-04의 low_fields)와 같은 규칙으로 판정한다.
조용한 오류 = 값이 있는데 틀렸고, 화면이 확인을 묻지 않는 칸 (5차 rx5_21 알마겔: 필요시 약을 하루 3번으로 확신).
"""

from ocr.tools.check_parser_accuracy import classify_wrong

READ = 0.95


def med(**overrides):
    """run_ocr 약 하나. 칸 신뢰도는 모두 READ, 이름 보정 없음, 단위는 읽음."""
    base = {
        "name": "알마겔현탁액",
        "name_before_correction": None,
        "insurance_code": "641100470",
        "dose_per_time": 1.0,
        "unit": "포",
        "unit_source": "read",
        "daily_count": 3,
        "total_days": 3,
        "max_daily_count": 3,
        "as_needed": False,
        "usage": "속쓰릴 때 1포, 1일 최대 3회",
        "route": "ORAL",
        "dosage_form": "SYRUP",
        "field_confidence": {
            k: READ
            for k in (
                "name",
                "insurance_code",
                "dose_per_time",
                "unit",
                "daily_count",
                "max_daily_count",
                "total_days",
                "usage",
            )
        },
    }
    base.update(overrides)
    return base


def result(*meds, date="2026-12-07"):
    return {"prescription_date": date, "medications": list(meds)}


def kinds(wrong):
    return {w.field: w.kind for w in wrong}


def test_wrong_as_needed_without_flag_is_silent():
    actual = result(med(field_confidence={**med()["field_confidence"], "daily_count": 0.99}))
    expected = result(med(as_needed=True, daily_count=None))

    assert kinds(classify_wrong(actual, expected)) == {
        "medications[0].daily_count": "silent",
        "medications[0].as_needed": "silent",
    }


def test_low_field_confidence_is_flagged():
    actual = result(med(field_confidence={**med()["field_confidence"], "daily_count": 0.79}))
    expected = result(med(as_needed=True, daily_count=None))

    assert kinds(classify_wrong(actual, expected)) == {
        "medications[0].daily_count": "flagged",
        "medications[0].as_needed": "flagged",
    }


def test_missing_value_is_empty():
    actual = result(med(total_days=None))
    expected = result(med(total_days=3))

    wrong = classify_wrong(actual, expected)

    assert kinds(wrong) == {"medications[0].total_days": "empty"}
    assert (wrong[0].actual, wrong[0].expected) == (None, 3)


def test_corrected_name_is_flagged():
    actual = result(med(name="알마겔정", name_before_correction="알마갤정"))
    expected = result(med(name="알마겔현탁액"))

    assert kinds(classify_wrong(actual, expected)) == {"medications[0].name": "flagged"}


def test_inferred_unit_is_flagged():
    actual = result(med(unit="mL", unit_source="inferred"))
    expected = result(med(unit="포"))

    assert kinds(classify_wrong(actual, expected)) == {"medications[0].unit": "flagged"}


def test_wrong_date_with_value_is_silent():
    actual = result(med(), date="2026-12-06")
    expected = result(med(), date="2026-12-07")

    assert kinds(classify_wrong(actual, expected)) == {"prescription_date": "silent"}


def test_usage_and_hospital_are_not_counted():
    actual = {**result(med(usage="식후 30분")), "hospital_name": "가나의원"}
    expected = {**result(med(usage=None)), "hospital_name": "다라의원"}

    assert classify_wrong(actual, expected) == []


def test_missing_medication_counts_as_empty():
    actual = result()
    expected = result(med())

    wrong = classify_wrong(actual, expected)

    assert wrong and {w.kind for w in wrong} == {"empty"}
