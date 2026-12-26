"""OCR이 제형 글자를 빠뜨린 처방전 한 장이 파서를 지나 약 정보로 나오기까지 (남은 문제 17번).

실제 응답(rx7_train_12·22)은 저장소에 없어, 가짜 처방전의 약 이름과 보험코드를 그때 읽힌 글자로 바꿔 본다.
"""

import pytest

from ocr.ocr_pipeline import PRESCRIPTION, build_result_from_fields
from ocr.tests.fake_clova_fields import fake_prescription_fields


def _first_medication(name, code):
    swap = {"643901230": code}
    fields = [
        {
            **f,
            "inferText": name
            if f["inferText"].startswith("세파클러건조시럽")
            else swap.get(f["inferText"], f["inferText"]),
        }
        for f in fake_prescription_fields()
    ]
    return build_result_from_fields(fields, PRESCRIPTION)["medications"][0]


@pytest.mark.parametrize(
    ("read", "code", "name", "form", "unit"),
    [
        ("지미아이30%시", "694004051", "지미아이30%시럽", "SYRUP", "mL"),
        ("라모크린375밀리그람", "670104710", "라모크린정375밀리그람", "TABLET", "정"),
    ],
)
def test_missing_form_letters_are_restored_through_the_parser(read, code, name, form, unit):
    medication = _first_medication(read, code)

    assert medication["name"] == name
    assert medication["name_before_correction"] == read
    assert medication["name_correction"]["code_confirmed"]
    assert (medication["dosage_form"], medication["route"], medication["unit"]) == (form, "ORAL", unit)
    assert medication["confidence"] <= 0.79  # 확인 화면에 노란 표시가 되게


def test_wrong_code_leaves_the_name_as_read():
    medication = _first_medication("지미아이30%시", "643901230")

    assert medication["name"] == "지미아이30%시"
    assert medication["name_before_correction"] is None
