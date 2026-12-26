"""약 이름 오타 교정 (O1). 허가정보 사전(ocr/data/permit_drug_names.csv)과 자음·모음 거리로 고친다."""

import re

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


def test_square_bracket_name_in_dictionary_is_not_changed_by_other_code():
    # 허가 품목명 '명문아모클란듀오시럽[…(7:1)]'. 사전도 화면 이름처럼 '['에서 잘라야 '사전에 있는 이름'으로 지켜진다.
    # 보험코드를 네오시럽(14:1, 649807541)으로 잘못 읽어도 다른 약 이름으로 바꾸지 않는다 (#192 리뷰)
    result = correct_drug_name("명문아모클란듀오시럽", insurance_code="649807541")

    assert result.name == "명문아모클란듀오시럽"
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
        "official_form": "",
    }


def test_dictionary_row_keeps_official_route_and_form_by_item_seq():
    """심평원 주성분코드의 투여경로·제형(소아 다빈도 표)을 품목기준코드로 붙인다. 케프라액은 '내복 LQ'(액제)."""
    from ocr.tools.build_permit_drug_name_dictionary import dictionary_row_from_permit_row

    row = {"ITEM_SEQ": "200703693", "ITEM_NAME": "케프라액(레비티라세탐)", "EDI_CODE": "654100132",
           "CLASS_NAME": "", "CANCEL_DATE": ""}  # fmt: skip

    assert dictionary_row_from_permit_row(row, {"200703693": "내복 LQ"})["official_form"] == "내복 LQ"


def test_official_forms_by_item_seq_drops_items_with_two_forms(tmp_path):
    from ocr.tools.build_permit_drug_name_dictionary import official_forms_by_item_seq

    ranking = tmp_path / "ranking.csv"
    ranking.write_text(
        "투여경로,제형코드,품목기준코드\n내복,LQ,200703693 111\n외용,LQ,222\n내복,SY,111\n",
        encoding="utf-8",
    )

    assert official_forms_by_item_seq(ranking) == {"200703693": "내복 LQ", "222": "외용 LQ"}


def test_dictionary_skips_cancelled_items():
    from ocr.tools.build_permit_drug_name_dictionary import dictionary_row_from_permit_row

    row = {"ITEM_NAME": "가나다정", "EDI_CODE": "", "CLASS_NAME": "", "CANCEL_DATE": "20200101"}

    assert dictionary_row_from_permit_row(row) is None


# ------------------------------------------------------------------ 함량 뒤 단위·낱말, 보험코드로 확인한 상표 (2026-12-01)


@pytest.mark.parametrize(
    ("read", "insurance_code", "corrected"),
    [
        ("풀미코트터부헬러200yg", None, "풀미코트터부헬러200㎍"),  # bag3_16: 단위 오독, 사전 표기 '㎍'
        ("풀미코트터부헬러200ys", "650700611", "풀미코트터부헬러200㎍"),  # rx3_16
        ("풀미코트레스풀분무용현탁액0.5nng", "650700571", "풀미코트레스퓰분무용현탁액0.5mg"),  # rx3_05: 상표·단위 둘 다
        ("토브렉스0.3%점인액", "653603021", "토브렉스0.3%점안액"),  # rx3_18: 함량 뒤 제형 낱말
        ("토브렉스0.3%점인액", None, "토브렉스0.3%점안액"),  # 약봉투처럼 코드가 없어도 후보가 하나라서
        (
            "광동클래리트로미아이신건조시럽125mg",
            "641805291",
            "광동클래리트로마이신건조시럽125mg",
        ),  # rx3_08: 코드로 확인
    ],
)
def test_corrects_unit_and_words_after_strength_without_touching_numbers(read, insurance_code, corrected):
    result = correct_drug_name(read, insurance_code=insurance_code)

    assert result.name == corrected
    assert result.corrected
    assert re.findall(r"\d+(?:\.\d+)?", result.name) == re.findall(r"\d+(?:\.\d+)?", read)  # 함량 숫자는 그대로


@pytest.mark.parametrize(
    "name",
    [
        "풀미코트터부헬러200mg",  # 맞는 단위 글자는 사전과 달라도 바꾸지 않는다 (mg ↔ ㎍은 1000배 차이)
        "타미플루캡슐30mg",  # mg과 사전의 '밀리그램'은 같은 단위라 그대로
        "타미플루캡슐75mg",
        "토브렉스점안액0.3%",  # 정상 이름. '토브라덱스점안액'(다른 약)과 거리 2지만 코드 없이 2개 차이는 고치지 않는다
        "소론도정5mg",  # 사전 '소론도정'에 함량이 없으면 함량 뒤는 보지 않는다
        "세파클러건조시럽",  # '세파클린건조시럽'과 거리 2
    ],
)
def test_keeps_normal_names(name):
    result = correct_drug_name(name)

    assert result.name == name
    assert not result.corrected


def test_keeps_strength_that_is_not_in_dictionary():
    # 타미플루캡슐은 30·45·75mg뿐. 60은 다른 함량으로 바꾸지 않고, 단위 오독도 고치지 않는다
    assert correct_drug_name("타미플루캡슐60yg").name == "타미플루캡슐60yg"
    assert correct_drug_name("타미플로캡슐60mg").name == "타미플로캡슐60mg"


def test_corrects_brand_only_to_the_item_with_same_strength():
    result = correct_drug_name("타미플로캡슐75mg")

    assert result.name == "타미플루캡슐75mg"
    assert [item.name for item in result.items] == ["타미플루캡슐75밀리그램"]  # 30·45mg 품목이 아니다


@pytest.mark.parametrize(
    ("read", "insurance_code", "rules", "code_checked", "code_confirmed"),
    [
        ("풀미코트레스풀0.5mg", None, ("R1",), False, False),  # 이름만으로 상표 자모 1개
        ("풀미코트레스풀0.5mg", "999999999", ("R1",), False, False),  # 사전에 없는 코드는 확인 근거가 아니다
        ("멕시부펜시럽", "643500802", ("R1",), True, True),  # 코드 품목 안에서 자모 1개 — 확인은 code_confirmed로
        ("풀미코트터부헬러200yg", None, ("R2",), False, False),  # 단위 오독
        ("풀미코트터부헬러200ys", "650700611", ("R2",), True, True),
        ("토브렉스0.3%점인액", None, ("R3",), False, False),  # 함량 뒤 낱말
        ("토브렉스0.3%점인액", "653603021", ("R3",), True, True),
        ("광동클래리트로미아이신건조시럽125mg", "641805291", ("R4",), True, True),  # 코드로 확인한 상표 자모 2개
        ("풀미코트레스풀분무용현탁액0.5nng", "650700571", ("R1", "R2"), True, True),  # 상표·단위 둘 다
        # 코드(643500802 = 맥시부펜시럽)가 사전 품목을 가리켰지만 고친 품목의 코드가 아니다 — 알려진 단위 오독이라 고친다
        ("풀미코트터부헬러200yg", "643500802", ("R2",), True, False),
    ],
)
def test_records_rules_and_code_check_used_for_correction(read, insurance_code, rules, code_checked, code_confirmed):
    result = correct_drug_name(read, insurance_code=insurance_code)

    assert result.corrected
    assert result.rules == rules
    assert (result.code_checked, result.code_confirmed) == (code_checked, code_confirmed)


def test_uncorrected_name_has_no_rules():
    result = correct_drug_name("맥시부펜시럽", insurance_code="643500802")

    assert not result.corrected
    assert result.rules == ()
    assert not result.code_confirmed


def test_code_confirmed_brand_needs_same_strength_number():
    # 641805291 = 광동클래리트로마이신건조시럽125mg/5mL. 250이면 코드와 이름 중 무엇이 틀렸는지 모른다
    assert correct_drug_name("광동클래리트로미아이신건조시럽250mg", insurance_code="641805291").corrected is False


def test_two_jamo_brand_typo_needs_insurance_code():
    assert correct_drug_name("광동클래리트로미아이신건조시럽125mg").corrected is False


@pytest.mark.parametrize("read", ["토브렉스점안액", "토브렉스0.3%점안액", "토브렉스점안액0.3%"])
def test_misread_code_does_not_turn_listed_drug_into_other_drug(read):
    # 토브렉스 653603021의 숫자 하나를 잘못 읽은 653603001 = 토브라덱스점안액(스테로이드 복합). 이름이 이미 있는 약이면 그대로
    assert correct_drug_name(read, insurance_code="653603001").name == read


def test_listed_drug_name_is_not_changed_by_other_items_code():
    dictionary = PermitDrugNameDictionary(
        PermitDrugName(name=n, strength=(5.0, "mg"), edi_codes=(code,), class_name=None)
        for n, code in [("가나다라정5mg", "111"), ("가나다리정5mg", "222")]
    )

    assert dictionary.correct("가나다라정5mg", insurance_code="222").corrected is False
    assert dictionary.correct("가나다루정5mg", insurance_code="222").name == "가나다리정5mg"


def test_unit_misreading_needs_single_dictionary_unit():
    dictionary = small_dictionary("가나다라정5mg", "가나다라정5mcg")

    assert dictionary.correct("가나다라정5yg").name == "가나다라정5yg"


def test_unknown_unit_letters_need_known_misreading_or_code():
    dictionary = small_dictionary("가나다라정5mg")

    assert dictionary.correct("가나다라정5xq").name == "가나다라정5xq"
    assert dictionary.correct("가나다라정5nng").name == "가나다라정5mg"


def test_keeps_words_after_strength_when_two_dictionary_words_are_close():
    dictionary = small_dictionary("가나다라0.3%점안액", "가나다라0.3%점인겔")

    assert dictionary.correct("가나다라0.3%점언액").name == "가나다라0.3%점안액"  # '점안액'만 거리 1
    assert dictionary.correct("가나다라0.3%점인").name == "가나다라0.3%점인"  # 사전 '점인겔' 앞부분에 그대로 있음


def test_keeps_words_after_strength_when_ambiguous():
    dictionary = small_dictionary("가나다라0.3%점안액", "가나다라0.3%점인액")

    assert dictionary.correct("가나다라0.3%점언액").name == "가나다라0.3%점언액"  # 둘 다 거리 1


def test_never_changes_numbers_in_words_after_strength():
    dictionary = small_dictionary("가나다라시럽5mg/2ml")

    assert dictionary.correct("가나다라시럽5mg/3ml").name == "가나다라시럽5mg/3ml"


@pytest.mark.parametrize(
    ("read", "insurance_code", "expected"),
    [
        ("지미아이30%시", "694004051", "지미아이30%시럽"),  # 제형 글자 일부가 빠짐 (rx7_train_12·22)
        ("라모크린375밀리그람", "670104710", "라모크린정375밀리그람"),  # 함량 앞 제형이 빠짐
        ("맥시부펜시", "643500802", "맥시부펜시럽"),
    ],
)
def test_restores_missing_form_letters_from_insurance_code(read, insurance_code, expected):
    result = correct_drug_name(read, insurance_code=insurance_code)

    assert result.name == expected
    assert result.rules == ("R5",)
    assert result.code_confirmed


@pytest.mark.parametrize(
    ("read", "insurance_code"),
    [
        ("지미아이30%시", None),  # 코드가 없으면 채우지 않는다
        ("지미아이30%시", "694000571"),  # 코드가 함량 없는 다른 품목(지미아이시럽)을 가리킴
        ("라모크린375밀리그람", "670100210"),  # 코드 품목은 625mg
        ("맥시부펜", "643500802"),  # 짧게 적은 이름일 수 있다
        ("코미플루현탁용분말6mg", "670304831"),  # 뒤의 '/mL'만 다른 맞는 이름
    ],
)
def test_does_not_restore_when_code_or_strength_differs(read, insurance_code):
    result = correct_drug_name(read, insurance_code=insurance_code)

    assert not result.corrected
    assert result.name == read
