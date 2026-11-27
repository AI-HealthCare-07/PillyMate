"""약봉투 복약안내 카드의 분류·효능·성상·주의·보관이 run_ocr() 결과(pharmacy_info)에 남는지."""

from ocr.ocr_result_formatter import format_bag_guide_medication, pharmacy_info

CARD = {
    "명칭": "락티케어HC로션1%",
    "성상": "흰색 로션",
    "분류": "외용스테로이드",
    "효능": "피부 염증과 가려움을 줄여 주는 약입니다. 얼굴에는 바르지 마세요.",
    "복용법": "적당량씩2회7일분",
    "1회용량": "적당량",
    "단위": None,
    "1일횟수": 2,
    "일수": 7,
    "필요시": False,
    "보관": "실온보관",
    "주의사항": "외용",
    "신뢰도": 0.99,
}


def test_bag_card_keeps_pharmacy_info():
    med = format_bag_guide_medication(CARD, "식후 30분")
    assert med["pharmacy_info"] == {
        "category": "외용스테로이드",
        "efficacy": "피부 염증과 가려움을 줄여 주는 약입니다. 얼굴에는 바르지 마세요.",
        "looks": "흰색 로션",
        "caution": "외용",
        "storage": "실온보관",
    }
    assert (med["daily_count"], med["total_days"]) == (2, 7)


def test_empty_cells_are_left_out():
    assert pharmacy_info({"분류": "항생제", "효능": " ", "보관": None}) == {"category": "항생제"}
    assert pharmacy_info({"명칭": "약"}) is None
