"""약 이름 오타 교정 (O1). 허가정보 사전(ocr/data/permit_drug_names.csv)과 자음·모음 거리로 고친다."""

import pytest

from ocr.drug_name_spelling_correction import (
    PermitDrugName,
    PermitDrugNameDictionary,
    correct_drug_name,
    parse_strength,
    split_brand_and_rest,
)
from ocr.hangul_jamo_distance import jamo_distance, split_jamo

# ------------------------------------------------------------------ 자음·모음 거리


def test_split_jamo_breaks_syllables_into_consonants_and_vowels():
    assert split_jamo("퓰") == ["ㅍ", "ㅠ", "ㄹ"]
    assert split_jamo("가a1") == ["ㄱ", "ㅏ", "a", "1"]


@pytest.mark.parametrize(
    ("a", "b", "distance"),
    [
        ("풀미코트레스풀", "풀미코트레스퓰", 1),  # ㅜ → ㅠ
        ("풀미코트레스플", "풀미코트레스퓰", 1),  # ㅡ → ㅠ
        ("멕시부펜시럽", "맥시부펜시럽", 1),  # ㅔ → ㅐ
        ("동페리돈", "돔페리돈", 1),  # 받침 ㅇ → ㅁ
        ("건조사립", "건조시럽", 2),
        ("맥시부펜시럽", "맥시부펜시럽", 0),
    ],
)
def test_jamo_distance(a, b, distance):
    assert jamo_distance(a, b) == distance


def test_jamo_distance_stops_counting_past_limit():
    assert jamo_distance("가나다라", "마바사아", limit=2) == 3  # limit+1에서 멈춘다


# ------------------------------------------------------------------ 이름 나누기


def test_split_brand_and_rest_cuts_at_first_digit():
    assert split_brand_and_rest("풀미코트레스풀0.5mg") == ("풀미코트레스풀", "0.5mg")
    assert split_brand_and_rest("맥시부펜시럽") == ("맥시부펜시럽", "")


@pytest.mark.parametrize(
    ("text", "strength"),
    [
        ("0.5mg", (0.5, "mg")),
        ("250밀리그람", (250.0, "mg")),
        ("30밀리그램", (30.0, "mg")),
        ("0.1%점안액", (0.1, "%")),
        ("200㎍/dose", (200.0, "mcg")),
        ("375밀리그", (375.0, None)),  # OCR이 단위를 잘못 읽으면 숫자만 비교한다
        ("", None),
    ],
)
def test_parse_strength(text, strength):
    assert parse_strength(text) == strength


# ------------------------------------------------------------------ 실제 허가정보 사전으로 교정


@pytest.mark.parametrize(
    ("read", "corrected"),
    [
        ("풀미코트레스풀0.5mg", "풀미코트레스퓰0.5mg"),
        ("풀미코트레스플0.5mg", "풀미코트레스퓰0.5mg"),
        ("멕시부펜시럽", "맥시부펜시럽"),
    ],
)
def test_corrects_one_jamo_typo_to_the_only_dictionary_name(read, corrected):
    result = correct_drug_name(read)

    assert result.name == corrected
    assert result.corrected


@pytest.mark.parametrize("name", ["맥시부펜시럽", "지스로맥스정250mg", "타미플루캡슐30mg", "비오플250산"])
def test_keeps_name_that_is_already_in_dictionary(name):
    result = correct_drug_name(name)

    assert result.name == name
    assert not result.corrected


def test_keeps_name_when_strength_differs_from_dictionary():
    # 풀미코트레스퓰은 0.5mg만 있다
    assert correct_drug_name("풀미코트레스풀1mg").name == "풀미코트레스풀1mg"


def test_keeps_name_two_jamo_away():
    assert correct_drug_name("클래리시드건조사립125mg").name == "클래리시드건조사립125mg"


def test_prescription_code_confirms_dictionary_name_first():
    # 643500802 = 맥시부펜시럽
    result = correct_drug_name("멕시부펜시럽", insurance_code="643500802")

    assert result.name == "맥시부펜시럽"
    assert result.corrected


def test_prescription_code_of_other_drug_blocks_name_guess():
    # 보험코드가 가리키는 품목(맥시부펜시럽)과 이름이 멀면 이름으로 짐작해 고치지 않는다
    result = correct_drug_name("풀미코트레스풀0.5mg", insurance_code="643500802")

    assert result.name == "풀미코트레스풀0.5mg"
    assert not result.corrected


def test_unknown_prescription_code_falls_back_to_name():
    result = correct_drug_name("풀미코트레스풀0.5mg", insurance_code="999999999")

    assert result.name == "풀미코트레스퓰0.5mg"


# ------------------------------------------------------------------ 안전장치 (작은 사전으로)


def small_dictionary(*names):
    return PermitDrugNameDictionary(
        PermitDrugName(name=n, strength=parse_strength(split_brand_and_rest(n)[1]), edi_codes=(), class_name=None)
        for n in names
    )


def test_keeps_name_when_two_dictionary_names_are_one_jamo_away():
    dictionary = small_dictionary("가나다라시럽", "가나다마시럽")

    assert dictionary.correct("가나다바시럽").name == "가나다바시럽"


def test_counts_same_name_with_different_strengths_as_one_candidate():
    dictionary = small_dictionary("가나다라정10mg", "가나다라정20mg")

    assert dictionary.correct("가나다러정20mg").name == "가나다라정20mg"


def test_keeps_names_shorter_than_four_letters():
    dictionary = small_dictionary("가나다시럽")

    assert dictionary.correct("가나디").name == "가나디"


def test_keeps_name_when_dosage_form_differs():
    dictionary = small_dictionary("가나다라점안액")

    # '가나다라정'과 '가나다라점'은 받침 하나 차이지만 정제와 점안액은 제형이 달라서 고치지 않는다
    assert dictionary.correct("가나다라정").name == "가나다라정"


def test_compares_with_the_front_of_longer_dictionary_names():
    dictionary = small_dictionary("가나다라분무용현탁액0.5mg/2ml")

    assert dictionary.correct("가나다러0.5mg").name == "가나다라0.5mg"


def test_keeps_name_when_dictionary_has_no_strength_but_ocr_does():
    dictionary = small_dictionary("가나다라시럽")

    assert dictionary.correct("가나다러시럽5mg").name == "가나다러시럽5mg"


# ------------------------------------------------------------------ 사전 만들기 도구


def test_dictionary_row_keeps_name_before_bracket_strength_and_codes():
    from ocr.tools.build_permit_drug_name_dictionary import dictionary_row_from_permit_row

    row = {
        "ITEM_NAME": "풀미코트레스퓰분무용현탁액0.5mg/2ml(부데소니드(미분화))",
        "EDI_CODE": "650700571,650700572",
        "CLASS_NAME": "[01310]부신호르몬제",
        "CANCEL_DATE": "",
    }

    assert dictionary_row_from_permit_row(row) == {
        "name": "풀미코트레스퓰분무용현탁액0.5mg/2ml",
        "strength": "0.5mg",
        "edi_codes": "650700571 650700572",
        "class_name": "[01310]부신호르몬제",
    }


def test_dictionary_skips_cancelled_items():
    from ocr.tools.build_permit_drug_name_dictionary import dictionary_row_from_permit_row

    row = {"ITEM_NAME": "가나다정", "EDI_CODE": "", "CLASS_NAME": "", "CANCEL_DATE": "20200101"}

    assert dictionary_row_from_permit_row(row) is None
