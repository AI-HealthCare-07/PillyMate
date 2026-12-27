import math

import pytest

from ocr import prescription_parser
from ocr.ocr_confidence_policy import UNSURE_DOSE_CONFIDENCE
from ocr.tests.fake_clova_fields import fake_field, fake_prescription_fields, rotate_fields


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


def _second_drug_usage(*lines):
    """둘째 약(y=550)의 용법을 지우고 (글자, y) 줄들을 용법 열에 놓는다."""
    fields = [
        f
        for f in fake_prescription_fields()
        if not (f["boundingPoly"]["vertices"][0]["y"] == 550 and f["boundingPoly"]["vertices"][0]["x"] >= 850)
    ]
    return fields + [fake_field(text, 860, y) for text, y in lines]


@pytest.mark.parametrize("angle_degrees", [0, 3, -3])
def test_reads_usage_wrapped_above_and_below_the_drug_row(angle_degrees):
    """칸이 두 줄이면 글자가 약 코드 줄의 위아래에 놓인다 ('필요시 … 씩복 / 용하세요')."""
    fields = _second_drug_usage(("필요시 5mL씩복", 538), ("용(사용)하세요", 562))

    drugs = prescription_parser.parse(rotate_fields(fields, math.radians(angle_degrees)))["처방의약품"]

    assert [d["용법"] for d in drugs] == ["->식후 30분", "필요시 5mL씩복용(사용)하세요"]
    assert [text for text, _ in drugs[1]["글자상자"]["용법"]] == ["필요시 5mL씩복", "용(사용)하세요"]


@pytest.mark.parametrize(
    ("first", "second"),
    [
        ("필요시 5mL씩복", "용(사용)하세요"),
        ("필요시 5mL씩복용(사", "용)하세요"),
        ("필요시 5mL씩복용", "(사용)하세요"),
        ("필요시 5mL씩복용(사용)", "하세요"),
    ],
)
def test_joins_the_printed_phrase_split_in_the_middle_of_a_word(first, second):
    drugs = prescription_parser.parse(_second_drug_usage((first, 538), (second, 562)))["처방의약품"]

    assert drugs[1]["용법"] == "필요시 5mL씩복용(사용)하세요"


def test_reads_usage_line_wrapped_under_the_drug_row():
    drugs = prescription_parser.parse(_second_drug_usage(("필요시 1일", 550), ("최대 4회", 564)))["처방의약품"]

    assert drugs[1]["용법"] == "필요시 1일 최대 4회"


def test_text_below_the_table_is_not_usage():
    fields = _second_drug_usage(("식후", 550), ("조제시 참고사항", 590))

    drugs = prescription_parser.parse(fields)["처방의약품"]

    assert [d["용법"] for d in drugs] == ["->식후 30분", "식후"]


def test_header_note_under_usage_heading_is_not_usage():
    """용법 머리글 아래의 작은 안내는 첫 약 줄보다 머리글에 가깝다."""
    fields = fake_prescription_fields() + [fake_field("매식(전,간,후) 시 분복용", 860, 488)]

    drugs = prescription_parser.parse(fields)["처방의약품"]

    assert drugs[0]["용법"] == "->식후 30분"


def test_nine_digit_number_in_usage_column_does_not_stop_parsing():
    fields = fake_prescription_fields() + [fake_field("123456789", 900, 590)]

    drugs = prescription_parser.parse(fields)["처방의약품"]

    assert [d["코드"] for d in drugs][:2] == ["643901230", "652600871"]


def test_wrapped_lines_keep_reading_order_when_lower_line_starts_further_left():
    fields = _second_drug_usage() + [fake_field("필요시 1일", 860, 553, height=12), fake_field("최대 4회", 858, 559)]

    drugs = prescription_parser.parse(fields)["처방의약품"]

    assert drugs[1]["용법"] == "필요시 1일 최대 4회"


def test_small_symbol_box_does_not_shrink_the_reach():
    fields = _second_drug_usage(("필요시 5mL씩복", 538), ("용(사용)하세요", 562))
    fields.append(fake_field(".", 800, 556, width=3, height=3))

    drugs = prescription_parser.parse(fields)["처방의약품"]

    assert drugs[1]["용법"] == "필요시 5mL씩복용(사용)하세요"


def test_usage_of_a_drug_with_unread_code_is_not_given_to_the_next_drug():
    """코드를 못 읽은 다음 약 줄(실제 양식처럼 한 줄 간격 아래)의 용법은 옆 약의 것이 아니다."""
    unread = [fake_field("64390l230", 40, 590), fake_field("필요시 1일 최대 4회", 860, 590)]

    drugs = prescription_parser.parse(_second_drug_usage(("식후", 550)) + unread)["처방의약품"]

    assert drugs[1]["용법"] == "식후"


def test_keeps_wrapped_lines_when_number_cells_fall_on_the_usage_line():
    """원근이 있는 사진에서는 숫자 칸이 코드 줄이 아니라 용법 윗줄과 같은 줄로 묶일 수 있다."""
    fields = _second_drug_usage(("필요시 5mL씩복", 538), ("용(사용)하세요", 562)) + [fake_field("3", 600, 538)]

    drugs = prescription_parser.parse(fields)["처방의약품"]

    assert drugs[1]["용법"] == "필요시 5mL씩복용(사용)하세요"


def test_average_confidence_includes_wrapped_usage_lines():
    fields = _second_drug_usage()
    fields += [fake_field("필요시", 860, 538, confidence=0.3), fake_field("복용", 860, 562, confidence=0.3)]

    drugs = prescription_parser.parse(fields)["처방의약품"]

    assert drugs[1]["신뢰도"] == 0.76


def test_clear_wrapped_lines_do_not_raise_a_low_average_confidence():
    """줄을 더 읽었다고 흐린 약 줄의 평균 신뢰도가 올라가 확인 판정이 빠지면 안 된다."""
    fields = [
        {**f, "inferConfidence": 0.5} if f["boundingPoly"]["vertices"][0]["y"] == 550 else f
        for f in _second_drug_usage()
    ]
    fields += [fake_field("필요시", 860, 538, confidence=0.99), fake_field("복용", 860, 562, confidence=0.99)]

    drugs = prescription_parser.parse(fields)["처방의약품"]

    assert drugs[1]["신뢰도"] == 0.5
