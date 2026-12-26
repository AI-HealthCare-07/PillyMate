"""배치가 다른 약봉투(좌우 반전, 2줄 헤더, 표형/다열 카드형, 분리형 용량) 공통 파서 가짜 상자 테스트."""

import math

import pytest

from ocr import OK, RETAKE, judge_ocr_confidence
from ocr.medicine_bag_other_layout_parser import (
    detect_panels,
    merge_guide_and_receipt,
    parse_other_layout,
    read_guide_blocks_flexible,
    read_receipt_drugs_flexible,
)
from ocr.ocr_pipeline import build_result_from_fields
from ocr.ocr_result_formatter import format_medicine_bag_result
from ocr.tests.fake_clova_fields import fake_field, rotate_fields
from ocr.text_layout_utils import to_boxes


def _fake_form_b_fields(*, with_as_needed: bool = False):
    """좌 영수증(2줄 헤더, 약품명 헤더 없음) + 우 줄무늬 표형 복약안내(대괄호 없음, 용량 없음)."""
    left = [
        fake_field("약제비", 40, 40),
        fake_field("계산서.", 95, 40),
        fake_field("영수증", 155, 40),
        fake_field("영수증번호", 40, 80),
        fake_field("20261214-0041", 160, 80),
        fake_field("환자성명", 40, 110),
        fake_field("김나은", 160, 110),
        fake_field("조제일자", 40, 140),
        fake_field("2026-12-14", 160, 140),
        fake_field("약제비총액", 40, 170),
        fake_field("7,540원", 160, 170),
        fake_field("본인부담금", 40, 200),
        fake_field("1,500원", 160, 200),
        fake_field("합계", 40, 260),
        fake_field("1,500원", 160, 260),
        fake_field("사업자등록번호", 40, 300),
        fake_field("135-37-43001", 160, 300),
        fake_field("발행일", 40, 380),
        fake_field("2026-12-14", 160, 380),
        # 2줄 헤더 (약품명 헤더 없음, 왼쪽 최근내방일)
        fake_field("최근내방일", 40, 440),
        fake_field(":", 120, 440),
        fake_field("2026-11-07", 140, 440),
        fake_field("1회", 265, 430, width=30),
        fake_field("일투여", 320, 430, width=40),
        fake_field("총투약", 375, 430, width=40),
        fake_field("투약량", 260, 452, width=45),
        fake_field("횟수", 325, 452, width=30),
        fake_field("일수", 380, 452, width=30),
        # 약 2개 (1번: 세립 POWDER, 2번: 시럽 SYRUP)
        fake_field("보령메이액트세립(세프디토", 40, 490, width=180),
        fake_field("0.90", 265, 490, width=35),
        fake_field("3", 332, 490, width=15),
        fake_field("7", 387, 490, width=15),
        fake_field("애니펜시럽(덱시부프로펜)", 40, 525, width=180),
        fake_field("4.00", 265, 525, width=35),
        fake_field("3", 332, 525, width=15),
        fake_field("3", 387, 525, width=15),
    ]
    right = [
        fake_field("조제약(복약안내)", 500, 50, width=180),
        fake_field("처방전", 500, 95),
        fake_field("발행기관", 550, 95),
        fake_field(":", 620, 95),
        fake_field("새봄소아청소년과의원", 640, 95, width=180),
        fake_field("환자", 500, 150),
        fake_field("정보", 540, 150),
        fake_field(":", 580, 150),
        fake_field("김나은", 600, 150),
        fake_field("조제일자", 900, 150),
        fake_field(":", 970, 150),
        fake_field("2026-12-14", 990, 150),
        # 표 헤더 (중앙 정렬)
        fake_field("약품명", 560, 210, width=60),
        fake_field("복약안내", 820, 210, width=80),
        fake_field("주의사항", 1120, 210),
        fake_field("or", 1190, 210),
        fake_field("약품사진", 1220, 210),
        # 약 1
        fake_field("보령메이액트세립(세프", 490, 260, width=180),
        fake_field("(담황색의", 490, 290, width=80),
        fake_field("세립)", 575, 290, width=40),
        fake_field("항생제", 720, 260, width=55),
        fake_field("(Antibacterials)", 780, 260, width=130),
        fake_field("세균", 730, 290),
        fake_field("감염을", 770, 290),
        fake_field("치료하는", 825, 290),
        fake_field("항생제입니다.", 895, 290),
        # 약 2
        fake_field("애니펜시럽(덱시부프로펜", 490, 380, width=180),
        fake_field("(흰색~미황색", 490, 410, width=100),
        fake_field("현탁시럽)", 595, 410, width=70),
        fake_field("해열진통소염제", 720, 380, width=110),
        fake_field("(NSAIDs)", 835, 380, width=75),
        fake_field("열을", 730, 410),
        fake_field("내리고", 770, 410),
        fake_field("통증을", 825, 410),
        fake_field("줄여주는", 880, 410),
        fake_field("약입니다.", 950, 410),
        *(
            [
                fake_field("※", 730, 442, width=15),
                fake_field("필요시", 750, 442, width=50, confidence=0.95),
                fake_field("복용", 805, 442, width=35, confidence=0.95),
                fake_field("(1일", 845, 442, width=30, confidence=0.96),
                fake_field("최대", 880, 442, width=35, confidence=0.96),
                fake_field("3회)", 920, 442, width=35, confidence=0.96),
            ]
            if with_as_needed
            else []
        ),
        # 하단 빨간 펜 수기 박스 (표 밖)
        fake_field("1일", 720, 560),
        fake_field("3", 765, 560, confidence=0.72),
        fake_field("회", 795, 560),
        fake_field("☑식후30분", 720, 620, confidence=0.6),
    ]
    return left + right


def _fake_form_c_fields():
    """좌 2열 카드형 복약안내 + 우 노란 세로 영수증 (좌우 반전, 긴 이름 x0 침범 포함)."""
    left_guide = [
        fake_field("이준서", 180, 50, width=55),
        fake_field("님", 240, 50, width=20),
        fake_field("23년생", 270, 50, width=50),
        fake_field("조제일", 180, 85, width=50),
        fake_field("2026.12.13", 245, 85, width=85),
        fake_field("조제약사", 360, 85, width=60),
        fake_field("성소연", 430, 85, width=50),
        fake_field("처방기관", 180, 115, width=60),
        fake_field("하늘숲소아청소년과의원", 255, 115, width=180),
        fake_field("복약만료일", 80, 155, width=75),
        fake_field("2026.12.17", 170, 155, width=85),
        # 카드 1 (좌상)
        fake_field("아지탑스건조시럽(아지트로마이신수화물)_(흰…", 130, 210, width=290),
        fake_field("[항생제]", 130, 242, width=60),
        fake_field("아지트로마이신수화물", 198, 242, width=150),
        fake_field("흔들어", 130, 272, width=45),
        fake_field("복용", 180, 272, width=35),
        fake_field("실온보관", 225, 272, width=60),
        fake_field("1일", 130, 302, width=25),
        fake_field("1회", 160, 302, width=25),
        fake_field("복용하는", 190, 302, width=60),
        fake_field("항생제입니다.", 255, 302, width=90),
        # 카드 2 (우상) — 필요시 약
        fake_field("신비아시럽(아세트아미노펜)_(흰색~연노란색", 520, 210, width=290),
        fake_field("[해열진통제]", 520, 242, width=85),
        fake_field("아세트아미노펜", 612, 242, width=110),
        fake_field("필요시", 520, 272, width=45, confidence=0.95),
        fake_field("복용·1일", 570, 272, width=60, confidence=0.95),
        fake_field("최대", 635, 272, width=35, confidence=0.95),
        fake_field("3회", 675, 272, width=30, confidence=0.95),
        fake_field("실온보관", 715, 272, width=60),
        fake_field("열을", 520, 302, width=35),
        fake_field("내리고", 560, 302, width=45),
        fake_field("통증을", 610, 302, width=45),
        fake_field("줄여주는", 660, 302, width=60),
        fake_field("약입니다.", 725, 302, width=65),
        # 카드 3 (좌하) — _(성상) 언더스코어 테스트
        fake_field("광동푸로스판시럽_(맑은", 130, 390, width=170),
        fake_field("갈색", 305, 390, width=35),
        fake_field("현탁시럽)", 345, 390, width=70),
        fake_field("[진해거담제]", 130, 422, width=85),
        fake_field("아이비엽건조엑스", 220, 422, width=120),
        fake_field("실온보관", 130, 452, width=60),
        fake_field("기침을", 130, 482, width=45),
        fake_field("줄이는", 180, 482, width=45),
        fake_field("약입니다.", 230, 482, width=65),
    ]
    right_receipt = [
        fake_field("약제비", 940, 45, width=55),
        fake_field("계산서·영수증", 1000, 45, width=105),
        fake_field("영수증번호", 940, 80, width=75),
        fake_field("20261213-0367", 1060, 80, width=110),
        fake_field("환자성명", 940, 110, width=65),
        fake_field("이준서", 1060, 110, width=55),
        fake_field("조제일자", 940, 140, width=65),
        fake_field("20261213", 1060, 140, width=75),
        fake_field("약제비총액", 940, 170, width=75),
        fake_field("11,230원", 1120, 170, width=65),
        fake_field("본인부담금", 940, 200, width=75),
        fake_field("2,300원", 1120, 200, width=60),
        fake_field("사업자등록번호", 940, 310, width=100),
        fake_field("887-35-29257", 1060, 310, width=100),
        fake_field("발행일", 940, 390, width=50),
        fake_field("20261213", 1060, 390, width=75),
        # 영수증 표: 1번 긴 약 이름이 투약량 x0(1105)를 침범 (x0=940, width=175 → x1=1115 > 1105!)
        fake_field("약품명", 990, 455, width=50),
        fake_field("투약량", 1105, 455, width=42),
        fake_field("횟수", 1160, 455, width=30),
        fake_field("일수", 1200, 455, width=30),
        fake_field("아지탑스건조시럽(아지트로마이…", 940, 490, width=175),
        fake_field("4", 1120, 490, width=12),
        fake_field("1", 1170, 490, width=12),
        fake_field("3", 1210, 490, width=12),
        fake_field("신비아시럽(아세트아미노펜)", 940, 522, width=155),
        fake_field("7", 1120, 522, width=12),
        fake_field("3", 1170, 522, width=12),
        fake_field("3", 1210, 522, width=12),
        fake_field("광동푸로스판시럽", 940, 554, width=120),
        fake_field("2.5", 1116, 554, width=22),
        fake_field("3", 1170, 554, width=12),
        fake_field("7", 1210, 554, width=12),
    ]
    return left_guide + right_receipt


@pytest.mark.parametrize("angle_deg", [0, -3, 3])
def test_detect_panels_handles_left_and_right_receipt(angle_deg):
    b_boxes = to_boxes(rotate_fields(_fake_form_b_fields(), math.radians(angle_deg)))
    r_b, g_b = detect_panels(b_boxes)
    assert any("영수증번호" in b.text for b in r_b)
    assert any("새봄소아청소년과의원" in b.text for b in g_b)
    assert not any("새봄소아청소년과의원" in b.text for b in r_b)

    c_boxes = to_boxes(rotate_fields(_fake_form_c_fields(), math.radians(angle_deg)))
    r_c, g_c = detect_panels(c_boxes)
    assert any("영수증번호" in b.text for b in r_c)
    assert any("하늘숲소아청소년과의원" in b.text for b in g_c)
    assert not any("하늘숲소아청소년과의원" in b.text for b in r_c)


def test_receipt_two_line_header_without_drug_name_header():
    r_boxes, _ = detect_panels(to_boxes(_fake_form_b_fields()))
    items = read_receipt_drugs_flexible(r_boxes)
    assert [(i["명칭"], i["투약량"], i["횟수"], i["일수"]) for i in items] == [
        ("보령메이액트세립(세프디토", 0.9, 3, 7),
        ("애니펜시럽(덱시부프로펜)", 4.0, 3, 3),
    ]


def test_long_drug_name_overlapping_dose_header_x0():
    """긴 약 이름의 x1이 투약량 헤더 x0를 침범해도 탈락·오매칭 없이 모든 약을 읽는다."""
    r_boxes, _ = detect_panels(to_boxes(_fake_form_c_fields()))
    items = read_receipt_drugs_flexible(r_boxes)
    assert [(i["명칭"], i["투약량"], i["횟수"], i["일수"]) for i in items] == [
        ("아지탑스건조시럽(아지트로마이…", 4, 1, 3),
        ("신비아시럽(아세트아미노펜)", 7, 3, 3),
        ("광동푸로스판시럽", 2.5, 3, 7),
    ]


@pytest.mark.parametrize("shift_lines", [0.0, 0.5, 1.0, 1.5, 2.0, 2.5])
def test_vertical_offset_numbers_never_attach_to_wrong_drug(shift_lines):
    """숫자를 0~2.5줄 아래로 내려도 다른 약의 숫자가 잘못 붙는 결과는 0건이다(맞거나 [])."""
    row_gap = 32
    shift = int(row_gap * shift_lines)
    fields = [
        fake_field("약품명", 40, 100, width=60),
        fake_field("투약량", 220, 100, width=42),
        fake_field("횟수", 275, 100, width=30),
        fake_field("일수", 315, 100, width=30),
        fake_field("아지탑스건조시럽", 40, 140, width=120),
        fake_field("씨잘액", 40, 140 + row_gap, width=60),
        fake_field("광동푸로스판시럽", 40, 140 + 2 * row_gap, width=120),
        # 첫 약만 내리거나 전체를 내림: 여기서는 전체를 shift만큼 내려 경계 동작 확인
        fake_field("4", 230, 140 + shift, width=12),
        fake_field("1", 285, 140 + shift, width=12),
        fake_field("3", 325, 140 + shift, width=12),
        fake_field("2.5", 230, 140 + row_gap + shift, width=22),
        fake_field("2", 285, 140 + row_gap + shift, width=12),
        fake_field("5", 325, 140 + row_gap + shift, width=12),
        fake_field("5.5", 230, 140 + 2 * row_gap + shift, width=22),
        fake_field("3", 285, 140 + 2 * row_gap + shift, width=12),
        fake_field("7", 325, 140 + 2 * row_gap + shift, width=12),
    ]
    items = read_receipt_drugs_flexible(to_boxes(fields))
    expected = [("아지탑스건조시럽", 4, 1, 3), ("씨잘액", 2.5, 2, 5), ("광동푸로스판시럽", 5.5, 3, 7)]
    assert items == [] or [(i["명칭"], i["투약량"], i["횟수"], i["일수"]) for i in items] == expected


def test_mismatched_name_and_number_row_counts_returns_empty():
    fields = [
        fake_field("약품명", 40, 100, width=60),
        fake_field("투약량", 220, 100, width=42),
        fake_field("횟수", 275, 100, width=30),
        fake_field("일수", 315, 100, width=30),
        fake_field("아지탑스건조시럽", 40, 140, width=120),
        fake_field("씨잘액", 40, 175, width=60),
        fake_field("4", 230, 140, width=12),
        fake_field("1", 285, 140, width=12),
        fake_field("3", 325, 140, width=12),
    ]
    assert read_receipt_drugs_flexible(to_boxes(fields)) == []


def test_duplicate_numbers_in_same_cell_clears_cell():
    fields = [
        fake_field("약품명", 40, 100, width=60),
        fake_field("투약량", 220, 100, width=42),
        fake_field("횟수", 275, 100, width=30),
        fake_field("일수", 315, 100, width=30),
        fake_field("씨잘액", 40, 140, width=60),
        fake_field("2.5", 225, 140, width=22),
        fake_field("2", 278, 140, width=12),
        fake_field("3", 292, 140, width=12),  # 같은 횟수 칸에 숫자 둘
        fake_field("5", 325, 140, width=12),
    ]
    items = read_receipt_drugs_flexible(to_boxes(fields))
    assert len(items) == 1
    assert items[0]["투약량"] == 2.5
    assert items[0]["횟수"] is None
    assert items[0]["일수"] == 5


def test_tabular_guide_merges_with_receipt_including_as_needed_and_powder_cap():
    """표형(b 계열) 분리형: 영수증 용량 + 복약안내 필요시·1일 최대 3회 결합, POWDER는 dose_per_time 0.79 하향."""
    result = build_result_from_fields(_fake_form_b_fields(with_as_needed=True), "PILL_BAG")
    assert result["prescription_date"] == "2026-12-14"
    assert result["hospital_name"] == "새봄소아청소년과의원"
    assert judge_ocr_confidence(result)["level"] == OK
    meds = result["medications"]
    assert len(meds) == 2

    first, second = meds
    assert (first["name"], first["dose_per_time"], first["daily_count"], first["total_days"], first["as_needed"]) == (
        "보령메이액트세립",
        0.9,
        3,
        7,
        False,
    )
    assert first["dosage_form"] == "POWDER"
    assert first["unit_source"] == "inferred"
    assert first["field_confidence"]["dose_per_time"] <= 0.79
    assert first["pharmacy_info"]["category"] == "항생제"

    assert (
        second["name"],
        second["dose_per_time"],
        second["daily_count"],
        second["max_daily_count"],
        second["total_days"],
        second["as_needed"],
    ) == ("애니펜시럽", 4.0, None, 3, 3, True)
    assert second["field_confidence"]["dose_per_time"] > 0.8
    assert second["field_confidence"]["max_daily_count"] > 0.8
    assert second["field_confidence"]["usage"] > 0.8
    assert second["pharmacy_info"]["category"] == "해열진통소염제"


def test_multi_column_card_guide_merges_with_receipt():
    """2열 격자 카드형(c 계열) 분리형: 좌우 반전·_(성상) 제거·필요시·DRY_SYRUP 0.79 하향·환자명/병원명/날짜."""
    fields = _fake_form_c_fields()
    parsed = parse_other_layout(to_boxes(fields))
    assert parsed["복약안내"]["환자"]["성명"] == "이준서"
    assert parsed["영수증"]["환자성명"] == "이준서"

    result = build_result_from_fields(fields, "PILL_BAG")
    assert result["prescription_date"] == "2026-12-13"
    assert result["hospital_name"] == "하늘숲소아청소년과의원"
    assert judge_ocr_confidence(result)["level"] == OK
    meds = result["medications"]
    assert [m["name"] for m in meds] == ["아지탑스건조시럽", "신비아시럽", "광동푸로스판시럽"]

    # DRY_SYRUP: 단위 미인쇄 → inferred 유지 + dose_per_time 0.79 하향
    assert meds[0]["dosage_form"] == "DRY_SYRUP"
    assert meds[0]["unit_source"] == "inferred"
    assert meds[0]["field_confidence"]["dose_per_time"] <= 0.79
    assert (meds[0]["dose_per_time"], meds[0]["daily_count"], meds[0]["total_days"]) == (4.0, 1, 3)

    # 필요시 약: 영수증 횟수 3 대신 as_needed=True, daily_count=None, max_daily_count=3
    assert (
        meds[1]["dose_per_time"],
        meds[1]["daily_count"],
        meds[1]["max_daily_count"],
        meds[1]["total_days"],
        meds[1]["as_needed"],
    ) == (7.0, None, 3, 3, True)
    assert meds[1]["field_confidence"]["max_daily_count"] > 0.8

    # 3번 약: _(성상) 분리되어 '_'가 남지 않음
    assert (meds[2]["dose_per_time"], meds[2]["daily_count"], meds[2]["total_days"]) == (2.5, 3, 7)
    assert meds[2]["pharmacy_info"]["looks"] == "맑은 갈색 현탁시럽"


def test_merge_failure_falls_back_to_receipt_retake_cap():
    """복약안내 약과 영수증 약 개수가 안 맞으면 결합하지 않고 영수증 단독 0.59 RETAKE로 유지한다."""
    assert merge_guide_and_receipt([{"명칭": "애니펜시럽"}], [{"명칭": "애니펜시럽"}, {"명칭": "자디텐시럽"}]) == []
    # 카드 3개 중 3번 카드를 제거한 c 양식 → 결합 실패 → 영수증 단독(0.59, RETAKE)
    broken = [
        f
        for f in _fake_form_c_fields()
        if not (f["boundingPoly"]["vertices"][0]["x"] < 500 and f["boundingPoly"]["vertices"][0]["y"] >= 380)
    ]
    result = build_result_from_fields(broken, "PILL_BAG")
    assert judge_ocr_confidence(result)["level"] == RETAKE
    assert all(m["confidence"] <= 0.59 for m in result["medications"])


def test_spaced_as_needed_keeps_usage_confidence():
    """'필요' '시' 2상자로 쪼개져도 usage 신뢰도가 None이 되지 않는다."""
    fields = [f for f in _fake_form_b_fields(with_as_needed=True) if f["inferText"] != "필요시"] + [
        fake_field("필요", 750, 442, width=24, confidence=0.72),
        fake_field("시", 778, 442, width=16, confidence=0.95),
    ]
    result = build_result_from_fields(fields, "PILL_BAG")
    as_needed_med = result["medications"][1]
    assert as_needed_med["as_needed"] is True
    assert as_needed_med["field_confidence"]["usage"] == 0.72


# ------------------------------------------------------------------ 코드 리뷰 반영: 필요시 문맥·카드 끝·나뉜 소수·총투·다른 상표
def _replace(fields, text, *new_fields):
    """inferText가 text인 첫 상자를 new_fields로 바꾼다."""
    idx = next(i for i, f in enumerate(fields) if f["inferText"] == text)
    return [*fields[:idx], *new_fields, *fields[idx + 1 :]]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("※ 필요시 복용 (1일 최대 3회)", True),
        ("필요시 복용·1일 최대 3회", True),
        ("필요시 1포 먹이세요", True),
        ("※ 필요시", True),
        ("이상반응 필요시 의사와 상담하세요", False),
        ("증상이 계속되면 필요시 병원에 내원하세요", False),
        ("필요시 복용을 중단하고 상담하세요", False),
        ("□식후 □필요시", False),
    ],
)
def test_as_needed_instruction_only_for_dose_directions(text, expected):
    from ocr.medicine_bag_other_layout_parser import _is_as_needed_instruction

    assert _is_as_needed_instruction(text) is expected


def test_guidance_sentence_with_as_needed_word_keeps_regular_drug():
    """정기약 효능 칸의 '이상반응 필요시 의사와 상담하세요'로 필요시 약이 되지 않는다 (하루 횟수가 지워지지 않는다)."""
    fields = _fake_form_b_fields() + [
        fake_field("이상반응", 730, 320, width=60),
        fake_field("필요시", 795, 320, width=45),
        fake_field("의사와", 845, 320, width=45),
        fake_field("상담하세요.", 895, 320, width=80),
    ]
    first = build_result_from_fields(fields, "PILL_BAG")["medications"][0]
    assert (first["name"], first["as_needed"], first["daily_count"], first["max_daily_count"]) == (
        "보령메이액트세립",
        False,
        3,
        None,
    )


def test_card_bottom_checkbox_row_does_not_make_as_needed():
    """카드형 정기약 카드 아래 '□식후 □필요시' 복용표시 칸은 카드 내용이 아니다 (필요시 약이 되지 않는다)."""
    fields = _fake_form_c_fields() + [
        fake_field("□식후", 130, 332, width=45),
        fake_field("□필요시", 185, 332, width=55),
    ]
    meds = build_result_from_fields(fields, "PILL_BAG")["medications"]
    assert meds[0]["name"] == "아지탑스건조시럽"
    assert (meds[0]["as_needed"], meds[0]["daily_count"]) == (False, 1)
    assert "필요시" not in (meds[0]["pharmacy_info"].get("efficacy") or "")


@pytest.mark.parametrize(
    ("original", "head", "tail", "expected"),
    [("0.90", "0.", "90", 0.9), ("4.00", "4.", "00", 4.0)],
)
def test_split_decimal_boxes_are_joined_not_read_as_100x(original, head, tail, expected):
    """영수증 숫자 칸의 '0.' + '90', '4.' + '00'을 한 숫자로 합친다 ('90'·'00'만 남아 용량이 바뀌지 않게)."""
    x = 265
    fields = _replace(
        _fake_form_b_fields(),
        original,
        fake_field(head, x, 490 if original == "0.90" else 525, width=14),
        fake_field(tail, x + 16, 490 if original == "0.90" else 525, width=18),
    )
    r_boxes, _ = detect_panels(to_boxes(fields))
    items = read_receipt_drugs_flexible(r_boxes)
    doses = [i["투약량"] for i in items]
    assert expected in doses
    assert 90 not in doses and 0 not in doses


def test_broken_decimal_without_partner_is_kept_but_flagged():
    """짝이 없는 '4.'은 버리지 않고 4로 읽되 칸 신뢰도를 0.79 이하로 낮춘다."""
    fields = _replace(_fake_form_b_fields(), "4.00", fake_field("4.", 265, 525, width=16))
    r_boxes, _ = detect_panels(to_boxes(fields))
    item = read_receipt_drugs_flexible(r_boxes)[1]
    assert item["투약량"] == 4
    assert item["칸신뢰도"]["투약량"] <= 0.79


def _form_c_with_total_column(totals):
    fields = _fake_form_c_fields() + [fake_field("총투", 1240, 455, width=30)]
    for y, total in zip((490, 522, 554), totals, strict=True):
        fields.append(fake_field(total, 1245, y, width=22))
    return fields


def test_total_amount_mismatch_flags_numbers_of_regular_drug_only():
    """총투가 '투약량 × 횟수 × 일수'와 크게 다른 정기약만 숫자 칸을 확인 필요(0.79 이하)로 둔다.

    1번 4×1×3=12인데 총투 30 → 확인. 2번은 필요시 약이라 보지 않는다. 3번 2.5×3×7=52.5 → 총투 53(반올림)은 정상.
    """
    result = build_result_from_fields(_form_c_with_total_column(("30", "5", "53")), "PILL_BAG")
    first, second, third = result["medications"]
    for key in ("dose_per_time", "daily_count", "total_days"):
        assert first["field_confidence"][key] <= 0.79, key
    assert second["as_needed"] is True
    assert second["field_confidence"]["dose_per_time"] > 0.8
    for key in ("dose_per_time", "daily_count", "total_days"):
        assert third["field_confidence"][key] > 0.8, key


def test_total_amount_matching_value_or_pack_count_is_not_flagged():
    """총투가 '투약량 × 횟수 × 일수'(12) 또는 포장 수 '횟수 × 일수'(21)와 맞으면 헛경고가 없다."""
    result = build_result_from_fields(_form_c_with_total_column(("12", "63", "21")), "PILL_BAG")
    first, _second, third = result["medications"]
    assert first["field_confidence"]["daily_count"] > 0.8
    assert third["field_confidence"]["daily_count"] > 0.8
    assert judge_ocr_confidence(result)["level"] == OK


def test_other_brand_in_caution_sentence_is_not_missing_drug():
    """카드 안내 문장 '타이레놀 등과 함께 복용금지' 속 다른 상표 때문에 정상 약봉투가 RETAKE되지 않는다."""
    fields = _fake_form_c_fields() + [
        fake_field("타이레놀", 520, 332, width=60),
        fake_field("등과", 585, 332, width=30),
        fake_field("함께", 620, 332, width=30),
        fake_field("복용금지", 655, 332, width=60),
    ]
    result = build_result_from_fields(fields, "PILL_BAG")
    assert len(result["medications"]) == 3
    assert judge_ocr_confidence(result)["level"] == OK


@pytest.mark.parametrize("on_category", [True, False])
def test_tabular_condition_keeps_dose_and_effect(on_category):
    fields = _fake_form_b_fields()
    effect = "열을 내리고 통증을 줄여주는 약입니다."
    if on_category:
        fields = [f for f in fields if f["inferText"] not in ("해열진통소염제", "(NSAIDs)")]
        fields.append(fake_field("[해열진통소염제] 발열시", 720, 380))
    else:
        fields.append(fake_field("발열시", 730, 442))
        effect += " 발열시"

    boxes = to_boxes(fields)
    _, guide = detect_panels(boxes)
    blocks = read_guide_blocks_flexible(guide)
    parsed = parse_other_layout(boxes)
    assert blocks[1]["안내줄"] == parsed["약품"][1]["안내줄"]
    assert "발열시" in blocks[1]["안내줄"]
    meds = format_medicine_bag_result(parsed)["medications"]
    assert [m["as_needed_check"] for m in meds] == [False, True]
    assert (meds[1]["usage"], meds[1]["daily_count"], meds[1]["as_needed"]) == (None, 3, False)
    assert meds[1]["pharmacy_info"]["efficacy"] == effect


@pytest.mark.parametrize("on_category", [True, False])
def test_card_condition_keeps_dose_and_effect(on_category):
    fields = _fake_form_c_fields()
    effect = "기침을 줄이는 약입니다."
    if on_category:
        fields = [f for f in fields if f["inferText"] != "아이비엽건조엑스"]
        fields.append(fake_field("기침이 심한 경우", 220, 422))
    else:
        fields.append(fake_field("기침이 심한 경우", 205, 452))
        effect = "기침이 심한 경우 " + effect

    boxes = to_boxes(fields)
    _, guide = detect_panels(boxes)
    blocks = read_guide_blocks_flexible(guide)
    parsed = parse_other_layout(boxes)
    assert blocks[2]["안내줄"] == parsed["약품"][2]["안내줄"]
    assert "기침이 심한 경우" in blocks[2]["안내줄"]
    meds = format_medicine_bag_result(parsed)["medications"]
    assert [m["as_needed_check"] for m in meds] == [False, False, True]
    assert (meds[2]["usage"], meds[2]["daily_count"], meds[2]["as_needed"]) == (None, 3, False)
    assert meds[2]["pharmacy_info"]["efficacy"] == effect
