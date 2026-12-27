"""'질정'이 든 이름을 허가 자료로 질에 넣는 약과 먹는 약으로 가른다."""

import csv
import re
from pathlib import Path

import pytest

from ocr.ocr_result_formatter import format_prescription_medication
from ocr.tools.build_permit_drug_name_dictionary import DEFAULT_PERMIT_CSV, build_vaginal_list
from ocr.vaginal_medicine_names import VAGINAL_LIST_PATH, is_vaginal_medicine, looks_vaginal


def permit_rows():
    with Path(DEFAULT_PERMIT_CSV).open(encoding="utf-8-sig", newline="") as f:
        return [r for r in csv.DictReader(f) if not r["CANCEL_DATE"].strip()]


def test_every_permit_name_with_jiljeong_matches_atc_code():
    """허가 목록에서 이름에 '질정'이 든 약 전부: ATC가 G면 질에 넣는 약, 아니면 먹는 약."""
    rows = [r for r in permit_rows() if "질정" in re.split(r"[(\[]", r["ITEM_NAME"])[0]]
    assert len(rows) > 100
    wrong = [r["ITEM_NAME"] for r in rows if is_vaginal_medicine(r["ITEM_NAME"]) is not r["ATC_CODE"].startswith("G")]
    assert wrong == []


def test_ordinary_medicines_are_untouched():
    """질정·질캡슐로 읽히지 않고 부인과 약도 아닌 품목은 하나도 건드리지 않는다."""
    hit = {r["ITEM_NAME"] for r in permit_rows() if is_vaginal_medicine(r["ITEM_NAME"])}
    atc = {r["ITEM_NAME"]: r["ATC_CODE"] for r in permit_rows()}
    assert [n for n in hit if not atc[n].startswith("G")] == []


def test_list_file_is_built_from_current_permit_data(tmp_path):
    out = tmp_path / "list.csv"
    build_vaginal_list(DEFAULT_PERMIT_CSV, out)
    assert out.read_text(encoding="utf-8") == VAGINAL_LIST_PATH.read_text(encoding="utf-8")


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("카네스텐질정", True),
        ("카네스텐 질정", True),
        ("오엔지질연질캡슐", True),
        ("프로비질정100mg", False),  # 상표가 '질'로 끝나는 먹는 약
        ("도네페질정5mg/1정", False),  # 업소명을 뺀 이름
        ("새로나온질정(세프프로질수화물)", False),
        ("새로나온질정", None),
        ("새로나온질정(클로트리마졸)", None),
        ("로질정", None),  # 짧게 잘린 이름
        ("타이레놀정500밀리그람", None),
    ],
)
def test_is_vaginal_medicine(name, expected):
    assert is_vaginal_medicine(name) is expected


def test_code_and_name_that_disagree_are_not_decided():
    with VAGINAL_LIST_PATH.open(encoding="utf-8", newline="") as f:
        oral_code = next(r["edi_codes"].split()[0] for r in csv.DictReader(f) if r["mark"] == "N" and r["edi_codes"])
    assert is_vaginal_medicine("카네스텐질정", oral_code) is None


def test_capsule_kind_is_not_vaginal():
    assert not looks_vaginal("코러스이부프로펜연질캡슐")
    assert not looks_vaginal("그린라인경질캡슐")


@pytest.mark.parametrize(
    ("name", "usage", "route", "form"),
    [
        ("카네스텐질정(클로트리마졸)", None, "EXTERNAL", "ETC"),
        ("경보세프프로질정250밀리그램(세프프로질수화물)", None, "ORAL", "TABLET"),
        ("새로나온질정", None, None, None),  # 화면이 먹는 약인지 묻는다
        ("새로나온질정", "취침 전 질내 삽입", "EXTERNAL", "ETC"),
    ],
)
def test_ocr_result_route(name, usage, route, form):
    med = format_prescription_medication({"명칭": name, "용법": usage, "1회투약량": "1"})
    assert (med["route"], med["dosage_form"], med["unit"]) == (route, form, "정")
