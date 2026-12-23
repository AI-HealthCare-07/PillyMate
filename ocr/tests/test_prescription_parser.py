import math

import pytest

from ocr import prescription_parser
from ocr.ocr_confidence_policy import UNSURE_DOSE_CONFIDENCE
from ocr.tests.fake_clova_fields import fake_prescription_fields, rotate_fields


@pytest.mark.parametrize("angle_degrees", [0, 3, -3])
def test_reads_every_prescription_item_even_when_photo_is_tilted(angle_degrees):
    fields = rotate_fields(fake_prescription_fields(), math.radians(angle_degrees))

    result = prescription_parser.parse(fields)

    assert result["보험종류"] == "건강보험"
    assert result["요양기관기호"] == "31283746"
    assert result["교부일"] == "2026-11-12"
    assert result["교부번호"] == "00231"
    assert result["환자"] == {"성명": "김하윤", "주민등록번호": "230512-4083217"}
    assert result["의료기관"]["명칭"] == "해솔소아청소년과의원"
    assert result["의료기관"]["전화번호"] == "031-764-2210"
    assert result["질병분류기호"] == ["J00", "J209"]
    assert result["처방의료인"] == {"성명": "박정민", "면허종별": "의사", "면허번호": "84213"}
    assert result["사용기간_일"] == 3


def test_reads_drug_table_columns_by_position():
    drugs = prescription_parser.parse(fake_prescription_fields())["처방의약품"]

    assert [(d["코드"], d["1회투약량"], d["1일투여횟수"], d["총투약일수"]) for d in drugs] == [
        ("643901230", 4.2, 3, 5),
        ("652600871", 5, 4, 3),
    ]
    assert drugs[0]["명칭"] == "세파클러건조시럽(내복)/60(1)mL/병"
    assert drugs[0]["용법"] == "->식후 30분"
    assert drugs[0]["신뢰도"] == 0.95


def test_reads_drug_table_when_header_has_stray_punctuation():
    """CLOVA가 머리글에 문장부호를 붙여 읽어도('투약일수, 구분기호,) 약 표를 읽는다 (3차 rx3_19)."""
    misread = {"투약일수": "'투약일수", "구분기호": "구분기호,"}
    fields = [{**f, "inferText": misread.get(f["inferText"], f["inferText"])} for f in fake_prescription_fields()]
    assert {f["inferText"] for f in fields} >= set(misread.values())

    drugs = prescription_parser.parse(fields)["처방의약품"]

    assert [(d["코드"], d["1회투약량"], d["1일투여횟수"], d["총투약일수"], d["용법"]) for d in drugs] == [
        ("643901230", 4.2, 3, 5, "->식후 30분"),
        ("652600871", 5, 4, 3, "필요시 1일 최대 4회"),
    ]


@pytest.mark.parametrize(
    "misread",
    [{"투약량": "두여량"}, {"투여횟수": "두여횟수"}, {"투약일수": "두약일수"}],
)
def test_reads_drug_table_when_ocr_reads_tu_as_du_in_header(misread):
    """CLOVA가 머리글 '투'를 '두'로 읽어도('두여량', '두여횟수') 약 표를 읽는다 (6차 rx6_08·rx6_18은 약 0개였다)."""
    fields = [{**f, "inferText": misread.get(f["inferText"], f["inferText"])} for f in fake_prescription_fields()]
    assert {f["inferText"] for f in fields} >= set(misread.values())

    drugs = prescription_parser.parse(fields)["처방의약품"]

    assert [(d["코드"], d["1회투약량"], d["1일투여횟수"], d["총투약일수"]) for d in drugs] == [
        ("643901230", 4.2, 3, 5),
        ("652600871", 5, 4, 3),
    ]


def _misread_at(fields, y, misread):
    """y줄에 있는 상자 중 misread의 글자를 CLOVA가 잘못 읽은 글자로 바꾼다."""
    return [
        {**f, "inferText": misread.get(f["inferText"], f["inferText"])}
        if f["boundingPoly"]["vertices"][0]["y"] == y
        else f
        for f in fields
    ]


def test_reads_issue_date_when_ocr_puts_dot_after_month():
    """CLOVA가 '12월'을 '12.월'로 읽어도 교부일을 읽는다 (5차 rx5_07)."""
    fields = _misread_at(fake_prescription_fields(), 130, {"11": "11."})

    assert prescription_parser.parse(fields)["교부일"] == "2026-11-12"


def test_reads_whole_number_cells_when_ocr_puts_dot_after_number():
    """CLOVA가 총투약일수 '5'를 '5.'로 읽어도 숫자로 읽는다 (5차 rx5_10). 하루 횟수도 같다."""
    fields = _misread_at(fake_prescription_fields(), 510, {"3": "3.", "5": "5."})

    first = prescription_parser.parse(fields)["처방의약품"][0]

    assert (first["1일투여횟수"], first["총투약일수"]) == (3, 5)
    assert first["칸신뢰도"]["총투약일수"] > UNSURE_DOSE_CONFIDENCE
    assert isinstance(first["총투약일수"], int)


@pytest.mark.parametrize(("ocr_text", "unit"), [("4.", None), ("4.mL", "mL")])
def test_dose_with_dot_after_number_is_read_but_asked(ocr_text, unit):
    """1회투약량은 소수가 잘렸을 수 있어('4.2' → '4.') 점 앞 숫자를 쓰고 신뢰도를 낮춰 S-04에서 묻는다."""
    fields = _misread_at(fake_prescription_fields(), 510, {"4.2": ocr_text})

    first = prescription_parser.parse(fields)["처방의약품"][0]

    assert (first["1회투약량"], first["단위"]) == (4, unit)
    assert first["칸신뢰도"]["1회투약량"] <= UNSURE_DOSE_CONFIDENCE
    assert first["칸신뢰도"]["1일투여횟수"] > UNSURE_DOSE_CONFIDENCE


def test_zero_dose_with_dot_stays_empty():
    """'0.5'가 '0.'으로 잘리면 1회 양이 0이 되므로 읽지 않는다 (S-04 '비어 있음')."""
    fields = _misread_at(fake_prescription_fields(), 510, {"4.2": "0."})

    assert prescription_parser.parse(fields)["처방의약품"][0]["1회투약량"] is None


@pytest.mark.parametrize(("ocr_text", "dose"), [("4.2", 4.2), ("4", 4)])
def test_clean_dose_keeps_confidence(ocr_text, dose):
    fields = _misread_at(fake_prescription_fields(), 510, {"4.2": ocr_text})

    first = prescription_parser.parse(fields)["처방의약품"][0]

    assert first["1회투약량"] == dose
    assert first["칸신뢰도"]["1회투약량"] > UNSURE_DOSE_CONFIDENCE


def test_empty_fields_give_none():
    assert prescription_parser.parse([]) is None


@pytest.mark.parametrize(
    ("ocr_text", "expected"),
    [("s800", "S800"), ("J2O9", "J209"), ("J0", None), ("800", None)],
)
def test_normalize_disease_code_fixes_common_ocr_mistakes(ocr_text, expected):
    assert prescription_parser.normalize_disease_code(ocr_text) == expected
