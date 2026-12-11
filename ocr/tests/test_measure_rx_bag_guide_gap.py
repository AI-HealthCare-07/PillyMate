"""처방전·약봉투 가이드 비교 도구의 건별 나이·병명 입력 — ocr/tools/measure_rx_bag_guide_gap.py

CLOVA·LLM·DB를 부르지 않는다. 가짜 행을 만드는 부분만 본다.
"""

import datetime as dt
import json
from pathlib import Path

import pytest

from app.services.guide.generator import prepare_child
from ocr.tools import compare_rx_bag_guide_cards_with_haiku as haiku_tool
from ocr.tools import measure_rx_bag_guide_gap as gap

CASES_5TH = Path(__file__).parent / "cases_pediatric_5th.json"
RESULT = {"hospital_name": None, "diagnosis_extracted": None, "medications": []}


def test_no_cases_file_means_no_cases():
    assert gap.load_cases(None) == {}


def test_5th_set_cases():
    cases = gap.load_cases(CASES_5TH)

    assert sorted(cases) == [f"{n:02d}" for n in range(1, 26)]
    assert cases["01"] == {"age_months": 7, "diagnosis": "급성 세기관지염"}
    assert cases["08"]["diagnosis"].startswith("가와사키병")
    assert cases["14"]["diagnosis"] == "인플루엔자, 발열"  # 병명 둘은 ', '로 잇는다
    assert all(isinstance(c["age_months"], int) and c["diagnosis"] for c in cases.values())


def test_rows_without_case_keep_the_default_child():
    child, p, _ = gap.fake_rows(RESULT, "PRESCRIPTION", dt.date(2026, 12, 6))

    assert child.birth_date == gap.CHILD["birth_date"]
    assert child.weight_kg == gap.CHILD["weight_kg"]
    assert p.diagnosis_user_input == gap.DIAGNOSIS_INPUT


def test_rows_with_case_use_its_age_and_diagnosis():
    case = {"age_months": 48, "diagnosis": "가와사키병"}

    child, p, _ = gap.fake_rows(RESULT, "PRESCRIPTION", dt.date(2026, 12, 7), case)

    assert child.birth_date == dt.date(2022, 12, 7)
    assert child.weight_kg is None
    assert p.diagnosis_user_input == "가와사키병"
    assert prepare_child({"birth_date": child.birth_date.isoformat()}, "2026-12-07")["age_months"] == 48


def test_case_without_prescription_date_uses_set_date_for_both():
    """처방일이 없으면 생일과 처방일 모두 세트 날짜를 기준으로 한다 (가이드가 오늘 날짜로 나이를 다시 재지 않게)."""
    child, p, _ = gap.fake_rows(RESULT, "MEDICINE_BAG", None, {"age_months": 7, "diagnosis": "x"})

    assert child.birth_date == dt.date(2026, 5, 6)
    assert p.prescription_date == gap.CASE_DATE_FALLBACK


def test_without_case_missing_prescription_date_stays_empty():
    _, p, _ = gap.fake_rows(RESULT, "MEDICINE_BAG", None)

    assert p.prescription_date is None


def test_undated_5th_case_07_is_48_months_on_any_day():
    """처방일을 못 읽은 문서도 --cases로 돌리면 가이드 입력에 처방일이 들어가 언제 돌려도 48개월이다.

    rx5_07은 처방일을 못 읽던 문서다(P5, CLOVA가 '12.월'로 읽음). 파서가 이제 읽으므로 처방일을 지워 같은 상황을 만든다.
    """
    path = gap.ROOT / "ocr/tests/clova_responses_pediatric_5th/rx5_07_photo.json"
    saved = json.loads(path.read_text(encoding="utf-8"))
    result = {**gap.build_result_from_fields(saved["fields"], saved["source_type"]), "prescription_date": None}

    child, p, rows = gap.fake_rows(result, saved["source_type"], None, gap.load_cases(CASES_5TH)["07"])
    child_d, prescription_d, _ = gap.be.guide_inputs(child, p, rows)

    assert prescription_d["prescription_date"] == "2026-12-06"
    assert prepare_child(child_d, prescription_d["prescription_date"])["age_months"] == 48


@pytest.mark.parametrize(
    ("case", "message"),
    [
        ({"age_months": None, "diagnosis": "수두"}, "03번 건: age_months"),
        ({"age_months": "12", "diagnosis": "수두"}, "03번 건: age_months"),
        ({"age_months": 12, "diagnosis": " "}, "03번 건: diagnosis"),
        ({"age_months": 12}, "03번 건: diagnosis"),
    ],
)
def test_bad_case_file_names_the_case(tmp_path, case, message):
    path = tmp_path / "cases.json"
    path.write_text(json.dumps({"01": {"age_months": 7, "diagnosis": "x"}, "03": case}), encoding="utf-8")

    with pytest.raises(ValueError, match=message):
        gap.load_cases(path)


@pytest.mark.parametrize("num", ["1", "001", "1a", "26번"])
def test_case_number_must_be_two_digits(tmp_path, num):
    """'1'로 적으면 '01번 건이 없음'으로 멈춰 원인을 찾기 어렵다. 읽을 때 건 번호 모양을 먼저 본다 (#128 리뷰)."""
    path = tmp_path / "cases.json"
    path.write_text(json.dumps({num: {"age_months": 7, "diagnosis": "x"}}), encoding="utf-8")

    with pytest.raises(ValueError, match=f"건 번호 '{num}'"):
        gap.load_cases(path)


def test_case_not_in_the_set_stops(tmp_path):
    """파일에만 있는 건 번호(오타 '26' 등)는 조용히 무시하지 않고 멈춘다 (#128 리뷰)."""
    cases = {"01": {"age_months": 7, "diagnosis": "x"}, "26": {"age_months": 12, "diagnosis": "y"}}
    with pytest.raises(ValueError, match="세트에 없는 건 번호: 26"):
        gap.check_cases_used(cases, {"01"})
    gap.check_cases_used(cases, {"01", "26"})
    gap.check_cases_used({}, {"01"})  # --cases 없으면 보지 않는다

    with pytest.raises(ValueError, match="세트에 없는 건 번호: 01, 26"):
        gap.collect(tmp_path, cases=cases)  # 응답이 하나도 없는 폴더


def test_haiku_tool_stops_on_case_not_in_the_set():
    cases = {**gap.load_cases(CASES_5TH), "26": {"age_months": 12, "diagnosis": "y"}}
    with pytest.raises(ValueError, match="세트에 없는 건 번호: 26"):
        haiku_tool.documents(gap.ROOT / "ocr/tests/clova_responses_pediatric_5th", cases)


def test_birth_date_on_a_short_month_end():
    """3월 31일에서 1개월 전은 2월 말일이다 (없는 날짜로 깨지지 않게)."""
    child, _, _ = gap.fake_rows(RESULT, "PRESCRIPTION", dt.date(2026, 3, 31), {"age_months": 1, "diagnosis": "x"})

    assert child.birth_date == dt.date(2026, 2, 28)
    assert prepare_child({"birth_date": child.birth_date.isoformat()}, "2026-03-31")["age_months"] == 1


def test_haiku_tool_documents_carry_the_case():
    """Haiku 비교 도구도 같은 건 번호의 나이·병명을 처방전·약봉투 두 문서에 넣는다."""
    cases = gap.load_cases(CASES_5TH)
    docs = haiku_tool.documents(gap.ROOT / "ocr/tests/clova_responses_pediatric_5th", cases)

    assert len(docs) == 50
    for path, _, case in docs:
        assert case == cases[path.name.split("_")[1]]


def test_haiku_tool_stops_on_saved_result_with_other_case(tmp_path):
    """--cases 없이 저장한 결과를 --cases로 다시 쓰면(또는 그 반대) 몰래 섞지 않고 멈춘다."""
    saved = {"photo": "rx5_08_scan", "run": 0, "cards": []}
    (tmp_path / "rx5_08_scan_run0.json").write_text(json.dumps(saved), encoding="utf-8")
    path = Path("rx5_08_scan.json")

    assert haiku_tool.generate_one(path, None, None, 0, tmp_path, None, None, None) == saved
    with pytest.raises(RuntimeError, match="나이·병명"):
        haiku_tool.generate_one(
            path, None, {"age_months": 48, "diagnosis": "가와사키병"}, 0, tmp_path, None, None, None
        )
