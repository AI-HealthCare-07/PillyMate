"""복약안내 칸에 다 들어가지 않은 약 이름."""

import pytest

from ocr import judge_ocr_confidence
from ocr.drug_name_spelling_correction import PermitDrugName
from ocr.ocr_confidence_policy import CORRECTED_NAME_CONFIDENCE
from ocr.ocr_result_formatter import format_medicine_bag_result, format_prescription_medication

SHORT = "트라몰8시간서방정6"
PARTIAL = "트라몰8시간서방정650m"
FULL = "트라몰8시간서방정650밀리그람"


def guide(name):
    return {"명칭": name, "신뢰도": 0.97, "글자상자": {"명칭": [(name, 0.96)]}, "1회용량": 1, "1일횟수": 2, "일수": 3}


def bag(names, receipts=()):
    return format_medicine_bag_result({"약품": [guide(name) for name in names], "영수증": {"약품내역": receipts}})


@pytest.mark.parametrize(
    "printed,receipt,expected,rules",
    [
        (SHORT, PARTIAL, FULL, ["R6", "R7"]),
        (SHORT, PARTIAL + "g", PARTIAL + "g", ["R6"]),
        (SHORT + "…", PARTIAL + "G(가상성분)", PARTIAL + "G", ["R6"]),
        (PARTIAL, None, FULL, ["R7"]),
        (PARTIAL[:-1] + "밀리...", None, FULL, ["R7"]),
    ],
)
def test_corrected_name_and_strength(printed, receipt, expected, rules):
    (med,) = bag([printed], [{"명칭": receipt}] if receipt else [])["medications"]
    assert med["name"] == expected
    assert med["name_before_correction"] == printed
    assert med["confidence"] == CORRECTED_NAME_CONFIDENCE
    assert med["confidence_before_correction"] == 0.97
    assert med["name_correction"] == {
        "rules": rules,
        "code_checked": False,
        "code_confirmed": False,
        "matched_items": [{"name": FULL, "edi_codes": ["670301800"], "strength": "650mg"}],
    }


def test_infer_from_longer_name():
    (med,) = bag(["트라몰8시간"], [{"명칭": FULL}])["medications"]
    assert (med["dosage_form"], med["unit"], med["route"]) == ("TABLET", "정", "ORAL")


def assert_only_name_flagged(med, printed=SHORT):
    assert med["name"] == printed
    assert med["name_before_correction"] is med["name_correction"] is None
    assert med["field_confidence"]["name"] == 0.79
    assert med["confidence"] == 0.97
    assert judge_ocr_confidence({"medications": [med]})["level"] == "OK"


@pytest.mark.parametrize("extra", [{"투약량": 2}, {"횟수": 3}, {"일수": 4}])
def test_different_numbers_block_pair(extra):
    assert_only_name_flagged(bag([SHORT], [{"명칭": FULL, **extra}])["medications"][0])


@pytest.mark.parametrize("receipts", [[], [{"명칭": SHORT + "50"}], [{"명칭": FULL}, {"명칭": PARTIAL}]])
def test_no_guess_from_digits_or_two_receipts(receipts):
    assert_only_name_flagged(bag([SHORT], receipts)["medications"][0])


def test_receipt_name_without_strength_is_not_confirmed():
    # 사전에 '안플레임정'과 '안플레임정200mg'이 모두 있어 영수증의 '안플레임정'만으로는 함량을 모른다.
    (med,) = bag(["안플레임"], [{"명칭": "안플레임정"}])["medications"]
    assert_only_name_flagged(med, "안플레임")


def test_two_guides_for_one_receipt():
    meds = bag([SHORT, SHORT + "5"], [{"명칭": FULL}])["medications"]
    for med in meds:
        assert_only_name_flagged(med, med["name"])


def test_equal_names_reserved_first():
    first, second = bag([SHORT, FULL], [{"명칭": PARTIAL + "g"}, {"명칭": PARTIAL}])["medications"]
    assert first["name_correction"]["rules"] == ["R6", "R7"]
    assert second["name_correction"] is None


def test_listed_short_name_is_unchanged():
    (med,) = bag(["세토펜정"], [{"명칭": "세토펜정325mg"}])["medications"]
    assert med["name"] == "세토펜정" and med["field_confidence"]["name"] == 0.96


def test_existing_correction_takes_priority():
    (med,) = bag(["멕시부펜시럽"], [{"명칭": "멕시부펜시럽100m"}])["medications"]
    assert med["name_correction"]["rules"] == ["R1"]
    assert med["field_confidence"]["name"] == 0.96


def test_prescription_and_receipt_only_unchanged():
    for med in (format_prescription_medication(guide(PARTIAL)), bag([], [guide(PARTIAL)])["medications"][0]):
        assert med["name"] == PARTIAL and med["name_correction"] is None
        assert med["field_confidence"]["name"] == 0.96


def use_dictionary(monkeypatch, *names):
    from ocr import truncated_drug_name

    index = truncated_drug_name.TruncatedNameIndex([PermitDrugName(name, None, (), None) for name in names])
    monkeypatch.setattr(truncated_drug_name, "default_index", lambda: index)


@pytest.mark.parametrize("other", ["10밀리리터", "10마이크로그램", "10mg서방형"])
def test_ambiguous_product_or_unit(monkeypatch, other):
    use_dictionary(monkeypatch, "가상제품정10mg", "가상제품정" + other)
    printed = "가상제품정10m"
    assert_only_name_flagged(bag([printed])["medications"][0], printed)


@pytest.mark.parametrize(
    "unit,printed", [("㎍", "μg"), ("마이크로그램", "mcg"), ("㎖", "mL"), ("㎎", "mg"), ("그램", "g")]
)
def test_equivalent_units(monkeypatch, unit, printed):
    use_dictionary(monkeypatch, "가상제품정10" + unit)
    expected = "가상제품정10" + printed
    (med,) = bag(["가상제품_"], [{"명칭": expected + "/포장"}])["medications"]
    assert med["name"] == expected
    assert med["name_correction"]["rules"] == ["R6"]


def test_short_head_or_different_number(monkeypatch):
    use_dictionary(monkeypatch, "가1mg", "가상제품정100mg")
    for printed in ("가1m", "가상제품정10m"):
        assert_only_name_flagged(bag([printed])["medications"][0], printed)


def test_do_not_pick_between_different_packages(monkeypatch):
    use_dictionary(monkeypatch, "가상제품주10mg/1ml", "가상제품주10mg/2ml")
    printed = "가상제품주10m"
    assert_only_name_flagged(bag([printed])["medications"][0], printed)


def test_receipt_ending_in_digits_is_not_enough(monkeypatch):
    use_dictionary(monkeypatch, "가상제품정10mg/1ml", "가상제품정10")
    assert_only_name_flagged(bag(["가상제품정"], [{"명칭": "가상제품정10"}])["medications"][0], "가상제품정")


def test_receipt_truncation_mark_is_not_part_of_corrected_name():
    (med,) = bag([SHORT], [{"명칭": PARTIAL + "g…"}])["medications"]
    assert med["name"] == PARTIAL + "g"


def test_keep_lower_confidence():
    drug = guide(SHORT)
    drug["글자상자"]["명칭"] = [(SHORT, 0.5)]
    drug["신뢰도"] = 0.55
    (unresolved,) = format_medicine_bag_result({"약품": [drug]})["medications"]
    assert unresolved["field_confidence"]["name"] == 0.5
    (resolved,) = format_medicine_bag_result({"약품": [drug], "영수증": {"약품내역": [{"명칭": FULL}]}})["medications"]
    assert resolved["confidence"] == 0.55


def test_split_layout_completes_receipt_name():
    # 분리형 약봉투는 두 표를 합칠 때 이미 더 긴 영수증 이름을 쓴다. 남은 잘린 단위만 채운다.
    from ocr.medicine_bag_other_layout_parser import merge_guide_and_receipt

    receipts = [{"명칭": PARTIAL, "투약량": 1, "횟수": 2, "일수": 3}]
    merged = merge_guide_and_receipt([guide(SHORT)], receipts)
    (med,) = format_medicine_bag_result({"약품": merged, "영수증": {"약품내역": receipts}})["medications"]
    assert med["name"] == FULL
    assert med["name_before_correction"] == PARTIAL
    assert med["name_correction"]["rules"] == ["R7"]
