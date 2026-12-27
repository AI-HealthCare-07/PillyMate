import math

import pytest

from ocr import medicine_bag_parser
from ocr.ocr_result_formatter import format_medicine_bag_result
from ocr.tests.fake_clova_fields import fake_field, fake_medicine_bag_fields, rotate_fields


@pytest.mark.parametrize("angle_degrees", [0, 2, -2])
def test_reads_guide_panel_drug_cards(angle_degrees):
    fields = rotate_fields(fake_medicine_bag_fields(), math.radians(angle_degrees))

    drugs = medicine_bag_parser.parse(fields)["약품"]

    assert [d["명칭"] for d in drugs] == ["세파클러건조시럽", "세토펜현탁액", "후시딘연고"]
    assert [d["분류"] for d in drugs] == ["항생제", "해열진통제", "외용 항생제"]
    assert (drugs[0]["1회용량"], drugs[0]["단위"], drugs[0]["1일횟수"], drugs[0]["일수"]) == (4.2, "mL", 3, 5)
    assert drugs[0]["성상"] == "분홍색 현탁액"
    assert drugs[0]["보관"] == "냉장 보관"
    assert drugs[1]["필요시"] is True
    assert drugs[1]["주의사항"] == "1일 최대 4회"
    assert drugs[2]["1회용량"] == "적당량"


def test_reads_patient_hospital_and_taking_time():
    result = medicine_bag_parser.parse(fake_medicine_bag_fields())

    assert result["복약안내"]["환자"] == {"성명": "김하윤", "나이": 3}
    assert result["복약안내"]["병원"] == "해솔소아청소년과의원"
    assert result["복약안내"]["다음내방일"] == "2026-11-19"
    assert result["복용표시"] == {"1일횟수": 3, "일분": 5, "복용시점": "식후 30분"}


def test_reads_receipt_panel_separately_from_guide_panel():
    receipt = medicine_bag_parser.parse(fake_medicine_bag_fields())["영수증"]

    assert receipt["환자성명"] == "김하윤"
    assert receipt["약제비총액"] == 15300
    assert receipt["본인부담금"] == 4600
    assert [(d["명칭"], d["투약량"], d["횟수"], d["일수"]) for d in receipt["약품내역"]] == [
        ("세파클러건조시럽", 4.2, 3, 5),
        ("비오플250산", 1, 2, 5),
    ]


def test_bag_without_category_labels_has_no_guide_drugs():
    fields = [f for f in fake_medicine_bag_fields() if not f["inferText"].startswith("[")]

    assert medicine_bag_parser.parse(fields)["약품"] == []


@pytest.mark.parametrize(
    ("dose_text", "expected"),
    [
        ("1정씩 3회 14일분", {"1회용량": 1, "단위": "정", "1일횟수": 3, "일수": 14, "필요시": False}),
        ("5mL씩 필요시", {"1회용량": 5, "단위": "mL", "1일횟수": None, "일수": None, "필요시": True}),
        ("적당량 2회 7일분", {"1회용량": "적당량", "단위": None, "1일횟수": 2, "일수": 7, "필요시": False}),
        # 3차 세트 약봉투: '필요시'가 양 앞에 오고, 최대 횟수·일수는 다음 줄에 있다
        ("필요시 2.5mL씩 1일최대4회 3일분", {"1회용량": 2.5, "단위": "mL", "1일횟수": None, "일수": 3, "필요시": True}),
        # 소수점 앞자리가 다른 상자로 나뉘거나('0.' '67포씩') 0이 알파벳 O로 읽힘 (2차 bag2_15·bag2_11)
        ("0. 67포씩2회14일분", {"1회용량": 0.67, "단위": "포", "1일횟수": 2, "일수": 14, "필요시": False}),
        ("O. 25정씩3회10일분", {"1회용량": 0.25, "단위": "정", "1일횟수": 3, "일수": 10, "필요시": False}),
        ("O.25정씩 3회 10일분", {"1회용량": 0.25, "단위": "정", "1일횟수": 3, "일수": 10, "필요시": False}),
        ("필요시 2. 5mL씩 3일분", {"1회용량": 2.5, "단위": "mL", "1일횟수": None, "일수": 3, "필요시": True}),
        ("o .O5정씩 3회 5일분", {"1회용량": 0.05, "단위": "정", "1일횟수": 3, "일수": 5, "필요시": False}),
        # 점만 앞에 남거나 뒤에 하나 더 붙어도 숫자로 읽는다 (예외가 나면 봉투 전체가 실패한다)
        (".25정씩 3회 5일분", {"1회용량": 0.25, "단위": "정", "1일횟수": 3, "일수": 5, "필요시": False}),
        ("5.정씩 3회 5일분", {"1회용량": 5, "단위": "정", "1일횟수": 3, "일수": 5, "필요시": False}),
        ("0.5.정씩 3회 5일분", {"1회용량": 0.5, "단위": "정", "1일횟수": 3, "일수": 5, "필요시": False}),
        # 앞 글자가 숫자가 아니면 마침표를 소수점으로 잇지 않는다
        ("식후. 5mL씩 3회 5일분", {"1회용량": 5, "단위": "mL", "1일횟수": 3, "일수": 5, "필요시": False}),
        ("No. 2정씩 3회 5일분", {"1회용량": 2, "단위": "정", "1일횟수": 3, "일수": 5, "필요시": False}),
        ("필요시 1/2정씩 3일분", {"1회용량": 0.5, "단위": "정", "1일횟수": None, "일수": 3, "필요시": True}),
    ],
)
def test_parse_dose_text(dose_text, expected):
    assert medicine_bag_parser.parse_dose(dose_text) == expected


def test_split_decimal_point_lowers_the_dose_confidence_only():
    """나뉜 '0.' 상자도 1회 양을 만든 글자라 그 신뢰도를 함께 본다. 단위·횟수·일수는 뒤 상자만 본다."""
    confidences = medicine_bag_parser.dose_confidences([("O.", 0.41), ("25정씩3회10일분", 0.99)])

    assert confidences == {"1회용량": 0.41, "단위": 0.99, "1일횟수": 0.99, "일수": 0.99}


@pytest.mark.parametrize(
    ("pieces", "times"),
    [
        ([("1", 0.91), ("/", 0.41), ("2", 0.92), ("정씩", 0.93), ("3회", 0.94), ("5일분", 0.95)], 0.94),
        ([("필요시", 0.31), ("0,", 0.41), ("25", 0.92), ("정씩", 0.93), ("5일분", 0.95)], None),
    ],
)
def test_split_amount_includes_separator_in_confidence(pieces, times):
    confidences = medicine_bag_parser.dose_confidences(pieces)

    assert confidences == {"1회용량": 0.41, "단위": 0.93, "1일횟수": times, "일수": 0.95}


def test_number_label_is_not_part_of_the_dose():
    confidences = medicine_bag_parser.dose_confidences([("No.", 0.41), ("2정씩3회5일분", 0.99)])

    assert confidences["1회용량"] == 0.99


@pytest.mark.parametrize(
    "text", ["1/ 2정씩 필요시", "0, 25정씩 3회 5일분", "0 25정씩 3회 5일분", "필요시 4.mL씩", "1. 2정씩 3회 5일분"]
)
def test_incomplete_or_ambiguous_dose_needs_check(text):
    assert medicine_bag_parser.needs_dose_check(text)


def test_as_needed_card_keeps_dose_lines_out_of_storage():
    """'필요시 5mL씩' / '1일최대4회 3일분' / '실온보관' 세 줄 카드 (3차 bag3_01 등).

    둘째 줄은 복용법이다. 보관 칸에 들어가면 필요시·최대 횟수·일수를 잃고, 가이드 보관 줄에 복용 횟수가 나간다.
    """
    old_card = {
        ("5mL씩", 1040, 330),
        ("필요시", 1110, 330),
        ("1일", 1250, 330),
        ("최대", 1285, 330),
        ("4회", 1325, 330),
    }
    fields = [
        f
        for f in fake_medicine_bag_fields()
        if (f["inferText"], f["boundingPoly"]["vertices"][0]["x"], f["boundingPoly"]["vertices"][0]["y"])
        not in old_card
    ]
    fields += [
        fake_field("필요시", 1040, 330),
        fake_field("5mL씩", 1110, 330),
        fake_field("1일최대4회", 1040, 360),
        fake_field("3일분", 1150, 360),
        fake_field("실온보관", 1040, 385),
    ]

    drug = medicine_bag_parser.parse(fields)["약품"][1]

    assert drug["명칭"] == "세토펜현탁액"
    assert (drug["필요시"], drug["1회용량"], drug["단위"], drug["일수"]) == (True, 5, "mL", 3)
    assert drug["복용법"] == "필요시 5mL씩 1일최대4회 3일분"
    assert drug["보관"] == "실온보관"


LIMIT_WORDS = [["최대", "4회"], ["4회", "이내"], ["3회", "초과", "금지"], ["최대", "4회", "3일분"]]


def bag_with_daily_limit_on_its_own_row(words, left=1250):
    """주의사항의 '1일 …' 문구가 한 줄로 따로 읽힌 봉투 (2차 bag2_08·10·20은 '1일 최대 N회')."""
    moved = {("1일", 330), ("최대", 330), ("4회", 330)}
    fields = [
        f for f in fake_medicine_bag_fields() if (f["inferText"], f["boundingPoly"]["vertices"][0]["y"]) not in moved
    ]
    return fields + [fake_field(word, left + 45 * i, 385) for i, word in enumerate(["1일", *words])]


@pytest.mark.parametrize("words", LIMIT_WORDS)
@pytest.mark.parametrize("angle_degrees", [0, 2, -2])
def test_daily_limit_row_does_not_end_the_drug_table(words, angle_degrees):
    fields = rotate_fields(bag_with_daily_limit_on_its_own_row(words), math.radians(angle_degrees))

    result = medicine_bag_parser.parse(fields)

    assert [d["명칭"] for d in result["약품"]] == ["세파클러건조시럽", "세토펜현탁액", "후시딘연고"]
    assert result["복용표시"] == {"1일횟수": 3, "일분": 5, "복용시점": "식후 30분"}
    # 주의사항은 그 약에 남고, 마지막 약에 맨 아래 칸 글자가 섞이지 않는다 (표 끝을 못 찾으면 섞인다)
    assert result["약품"][1]["주의사항"] == " ".join(["1일", *words])
    last = result["약품"][2]
    assert (last["성상"], last["효능"], last["보관"], last["주의사항"]) == ("흰색 연고", None, None, None)


def test_daily_limit_row_in_the_dose_column_does_not_end_the_drug_table():
    """복용법 칸의 '1일 최대 4회 3일분'이 한 줄로 따로 읽혀도 표가 끊기지 않는다."""
    result = medicine_bag_parser.parse(bag_with_daily_limit_on_its_own_row(["최대", "4회", "3일분"], left=1040))

    assert [d["명칭"] for d in result["약품"]] == ["세파클러건조시럽", "세토펜현탁액", "후시딘연고"]
    assert result["복용표시"]["복용시점"] == "식후 30분"


@pytest.mark.parametrize("position", [(650, 185), (630, 540)], ids=["above_table", "below_table"])
def test_bracketed_note_outside_the_table_does_not_hide_the_taking_row(position):
    """표 위나 아래 왼쪽에 '[안내]' 같은 글자가 있어도 맨 아래 '1일 ( )회' 칸을 찾는다."""
    result = medicine_bag_parser.parse([*fake_medicine_bag_fields(), fake_field("[안내]", *position)])

    assert result["복용표시"]["복용시점"] == "식후 30분"
    last = result["약품"][-1]
    assert (last["명칭"], last["성상"], last["보관"]) == ("후시딘연고", "흰색 연고", None)


@pytest.mark.parametrize(
    ("x", "effect", "storage"), [(900, "세균 감염 발열시", "냉장 보관"), (1040, "세균 감염", "냉장 보관 발열시")]
)
def test_condition_in_effect_or_lower_dose_row(x, effect, storage):
    fields = [*fake_medicine_bag_fields(), fake_field("발열시", x, 305)]
    parsed = medicine_bag_parser.parse(fields)
    first = parsed["약품"][0]
    assert "발열시" in first["안내줄"]
    assert "설사시" not in first["안내줄"]
    assert (first["효능"], first["보관"], first["주의사항"]) == (effect, storage, "설사시")

    meds = format_medicine_bag_result(parsed)["medications"]
    assert [m["as_needed_check"] for m in meds] == [True, False, False]
    assert (meds[0]["usage"], meds[0]["daily_count"], meds[0]["as_needed"]) == ("식후 30분", 3, False)
    assert meds[0]["pharmacy_info"]["efficacy"] == effect
