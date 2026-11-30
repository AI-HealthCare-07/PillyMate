"""약봉투 분류(pharmacy_info.category) 오타 교정 (O3)."""

from ocr.bag_category_spelling_correction import BagCategoryList, correct_bag_category
from ocr.ocr_result_formatter import format_bag_guide_medication


def test_corrects_one_jamo_typo_to_the_only_listed_category():
    assert correct_bag_category("흠입용 스테로이드") == ("흡입용 스테로이드", True)


def test_keeps_listed_category():
    assert correct_bag_category("해열진통제") == ("해열진통제", False)


def test_ignores_spaces_when_checking_the_list():
    assert correct_bag_category("해열 진통제") == ("해열 진통제", False)


def test_keeps_category_when_two_listed_categories_are_one_jamo_away():
    categories = BagCategoryList(["가나다라제", "가나다마제"])

    assert categories.correct("가나다바제") == ("가나다바제", False)


def test_keeps_short_category():
    categories = BagCategoryList(["지사제"])

    assert categories.correct("지샤제") == ("지샤제", False)


def test_keeps_unknown_category_far_from_the_list():
    assert correct_bag_category("항진균제") == ("항진균제", False)


def test_bag_medication_keeps_original_category_when_corrected():
    drug = {"명칭": "풀미코트레스퓰0.5mg", "분류": "흠입용 스테로이드", "1회용량": 1, "1일횟수": 2, "일수": 7}

    info = format_bag_guide_medication(drug, None)["pharmacy_info"]

    assert info["category"] == "흡입용 스테로이드"
    assert info["category_before_correction"] == "흠입용 스테로이드"


def test_bag_medication_has_no_original_category_when_not_corrected():
    drug = {"명칭": "부루펜시럽", "분류": "해열진통제", "1회용량": 5, "단위": "mL", "1일횟수": 3, "일수": 3}

    info = format_bag_guide_medication(drug, None)["pharmacy_info"]

    assert info == {"category": "해열진통제"}
