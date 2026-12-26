import pytest

from ocr.ocr_confidence_policy import CORRECTED_NAME_CONFIDENCE, RECEIPT_TABLE_CONFIDENCE, RETAKE, judge_ocr_confidence
from ocr.ocr_result_formatter import (
    display_drug_name,
    format_bag_guide_medication,
    format_bag_receipt_medication,
    format_medicine_bag_result,
    format_prescription_medication,
    infer_dosage_form,
    infer_prescription_unit,
    infer_route,
    needs_as_needed_check,
    normalize_unit,
)


@pytest.mark.parametrize(
    ("name", "hints", "dosage_form", "route"),
    [
        ("세파클러건조시럽(내복)/60(1)mL/병", (), "DRY_SYRUP", "ORAL"),
        ("클래리시드건조사립125mg/5mL/50(1)mL/병", (), "DRY_SYRUP", "ORAL"),  # OCR 오타 '사립'
        ("세토펜현탁액(아세트아미노펜)/100(1)mL/병", (), "SYRUP", "ORAL"),
        ("비오플250산(사카로마이세스보울라디)/1포", (), "POWDER", "ORAL"),
        ("옴니세프세립", (), "POWDER", "ORAL"),
        ("레보세티리진정5mg", (), "TABLET", "ORAL"),
        ("타미플루캡슐30mg", (), "CAPSULE", "ORAL"),
        ("후시딘연고", (), "OINTMENT", "EXTERNAL"),
        ("로코이드크림0.1%", (), "CREAM", "EXTERNAL"),
        ("크라비트점안액0.5%", (), "EYE_DROP", "EXTERNAL"),
        ("써스펜좌약125mg", (), "SUPPOSITORY", "EXTERNAL"),
        ("벤토린에보할러", (), "ETC", "EXTERNAL"),
        ("타리비드이용액0.3%", (), "ETC", "EXTERNAL"),
        # 성상에 '현탁액'이 있어도 뿌리는 약은 먹는 시럽으로 보면 안 된다.
        ("나조넥스나잘스프레이", ("비강용 스테로이드", "흰색 비강 분무 현탁액"), "ETC", "EXTERNAL"),
        # 이름에 '현탁'이 있어도 흡입·분무 약은 먹는 시럽이 아니다 (3차 rx3_05). 터부헬러도 흡입기 (rx3_16).
        ("풀미코트레스퓰분무용현탁액0.5mg/2ml(부데소니드)/1앰플", (), "ETC", "EXTERNAL"),
        ("풀미코트터부헬러200㎍/dose(부데소니드)/1개", (), "ETC", "EXTERNAL"),
        # '겔'이 든 먹는 제산제는 바르는 약으로 바뀌면 안 된다.
        ("알마겔현탁액", (), "SYRUP", "ORAL"),
        ("겔포스현탁액", (), "SYRUP", "ORAL"),
        ("포타겔현탁액", (), "SYRUP", "ORAL"),
        # 짧게 적힌 먹는 겔 상표: 제형은 몰라도 먹는 약이다. 성상·분류 글자가 있으면 그것으로 제형을 정한다.
        ("포타겔", (), None, "ORAL"),
        ("알마겔(알마게이트)/1포", (), None, "ORAL"),
        ("트리겔", ("제산제", "백색의 겔상 현탁액"), "SYRUP", "ORAL"),
        ("알마겔", ("제산제",), None, "ORAL"),  # 분류 '제산제'의 '산제'는 가루약이 아니다
        ("모르는약", ("산제",), "POWDER", "ORAL"),
        # 바르는 겔은 그대로다. '유트리겔'(티로트리신)은 '트리겔'을 품고 있다.
        ("유트리겔", (), "ETC", "EXTERNAL"),
        ("액티브피록시캄겔", (), "ETC", "EXTERNAL"),
        ("디페린겔0.1%", (), "ETC", "EXTERNAL"),
        ("모르는약", (), None, None),
        ("판콜에이내복액", (), "SYRUP", "ORAL"),
        ("나리타점비액", (), "ETC", "EXTERNAL"),
        # 붙이는 약. 허가 제품명은 '패취'로 적혀 있다 (5차 rx5_01·03).
        ("호쿠테롤패취0.5밀리그램(툴로부테롤)/1매", (), "ETC", "EXTERNAL"),
        ("호쿠날린패치0.5mg", (), "ETC", "EXTERNAL"),
        ("세노바액", (), None, None),  # '~액'으로만 끝나면 먹는 약인지 짐작하지 않는다
        # 괄호로 시작하는 이름은 잘라 낸 뒤 남는 글자가 없으니 원래 이름으로 제형을 본다 (#192 리뷰)
        ("[급여]타이레놀시럽", (), "SYRUP", "ORAL"),
        ("(급여)타이레놀시럽", (), "SYRUP", "ORAL"),
    ],
)
def test_infer_dosage_form_and_route(name, hints, dosage_form, route):
    assert infer_dosage_form(name, *hints) == dosage_form
    assert infer_route(dosage_form, name, *hints) == route


@pytest.mark.parametrize(
    ("name", "unit"),
    [
        ("세파클러건조시럽(내복)/60(1)mL/병", "mL"),
        ("비오플250산(사카로마이세스보울라디)/1포", "포"),
        ("부루펜정200밀리그램(이부프로펜)/1정", "정"),
        ("써스펜좌약125mg(아세트아미노펜)/1개", "개"),
        ("풀미코트레스플0.5mg/2mL(부데소니드)/1관", None),  # 마지막 단위 '관'은 허용 목록에 없다
        ("크라비트점안액0.5%(러보플록사신)/5mL/병", "방울"),
        ("타리비드이용액0.3%(오플록사신)/5mL/병", "방울"),
        # 크림·연고·뿌리는 약의 '/1개'는 포장 수라 1회 단위가 아니다 (좌약의 '/1개'는 1회 1개라 그대로 '개')
        ("데소덤크림0.05%(데소나이드)/1개", None),
        ("벤토린에보할러(살부타몰황산염)/1개", None),
        # 패치의 '/1매'는 허용 단위가 아니다
        ("호쿠테롤패취0.5밀리그램(툴로부테롤)/1매", None),
        # '/1앰플'도 포장 단위다. 앞의 '/2ml'를 1회 단위로 쓰지 않는다 ('앰플'은 허용 목록에 없어 None)
        ("풀미코트레스퓰분무용현탁액0.5mg/2ml(부데소니드)/1앰플", None),
        # 숫자 없는 '/g'
        ("씨투스건조시럽(프란루카스트수화물)/g", "g"),
        ("애니세프세립(세프디니르)/g", "g"),
        # 숫자 없는 용기 표기('/개'·'/병')는 단위로 읽지 않는다
        ("로코이드크림0.1%(히드로코르티손부티레이트)/20g/개", "g"),
    ],
)
def test_infer_prescription_unit_uses_last_package_unit(name, unit):
    assert infer_prescription_unit(name, infer_dosage_form(name)) == unit


@pytest.mark.parametrize(("raw", "unit"), [("ml", "mL"), ("cc", "mL"), ("포", "포"), ("분무", None), (None, None)])
def test_normalize_unit_keeps_only_allowed_units(raw, unit):
    assert normalize_unit(raw) == unit


def test_as_needed_prescription_drug_has_no_daily_count_but_max_daily_count():
    drug = {"코드": "652600871", "명칭": "세토펜현탁액/100(1)mL/병", "1회투약량": 5, "1일투여횟수": 4,
            "총투약일수": 3, "용법": "필요시 1일 최대 4회", "신뢰도": 0.9}  # fmt: skip

    medication = format_prescription_medication(drug)

    assert medication["as_needed"] is True
    assert medication["daily_count"] is None
    assert medication["max_daily_count"] == 4
    assert medication["dose_per_time"] == 5.0
    assert medication["confidence"] == 0.9


def test_usage_arrow_is_removed():
    drug = {"코드": "643901230", "명칭": "세파클러건조시럽(내복)/60(1)mL/병", "1회투약량": 4.2,
            "1일투여횟수": 3, "총투약일수": 5, "용법": "->식후 30분"}  # fmt: skip

    assert format_prescription_medication(drug)["usage"] == "식후 30분"


def test_bag_taking_time_applies_only_to_oral_regular_drugs():
    oral = {"명칭": "부루펜시럽", "분류": "해열진통제", "1회용량": 5, "단위": "mL", "1일횟수": 3, "일수": 3}
    ointment = {"명칭": "후시딘연고", "분류": "외용 항생제", "1회용량": "적당량", "1일횟수": 2, "일수": 7}

    assert format_bag_guide_medication(oral, "식후 30분")["usage"] == "식후 30분"
    external = format_bag_guide_medication(ointment, "식후 30분")
    assert external["usage"] == "적당량"
    assert external["dose_per_time"] is None
    assert external["route"] == "EXTERNAL"


@pytest.mark.parametrize(
    ("guide_date", "receipt_date", "expected"),
    [
        ("2026-11-12", "2026-11-12", "2026-11-12"),
        ("2026-11-12", None, "2026-11-12"),
        (None, "2026-11-03", "2026-11-03"),  # 복약안내 쪽을 못 읽으면 영수증 쪽 조제일자
        (None, None, None),
    ],
)
def test_bag_prescription_date_is_dispensing_date(guide_date, receipt_date, expected):
    """약봉투에는 처방일이 없다. 약 받은 날(조제일자)을 prescription_date로 돌려준다."""
    parsed = {"복약안내": {"조제일자": guide_date}, "영수증": {"조제일자": receipt_date}}

    assert format_medicine_bag_result(parsed)["prescription_date"] == expected


@pytest.mark.parametrize(
    ("raw", "shown"),
    [
        ("맥시부펜시럽(덱시부프로펜)/100(1)mL/병", "맥시부펜시럽"),
        ("돔페리돈현탁액1mg/mL/100(1)mL/병", "돔페리돈현탁액1mg"),
        ("세파클러건조시럽 (내복)", "세파클러건조시럽"),
        ("오논드라이시럽（프란루카스트수화물）", "오논드라이시럽"),  # 전각 괄호
        # 허가 품목명의 대괄호 (7차 rx7_train_07)
        ("듀오넥스건조시럽[(아목시실린.클라불란산칼륨(7:1)]/1mL", "듀오넥스건조시럽"),
        ("옴니세프세립", "옴니세프세립"),
        ("(급여)타이레놀", "(급여)타이레놀"),  # 앞에 남는 글자가 없으면 원래 이름
    ],
)
def test_display_drug_name_keeps_text_before_parenthesis_or_slash(raw, shown):
    assert display_drug_name(raw) == shown


def test_name_is_shortened_but_unit_still_comes_from_package_notation():
    med = format_prescription_medication({"명칭": "맥시부펜시럽(덱시부프로펜)/100(1)mL/병", "1회투약량": 4})
    assert med["name"] == "맥시부펜시럽"
    assert med["unit"] == "mL"
    assert med["dosage_form"] == "SYRUP"


# ------------------------------------------------------------------ 약 이름 오타 교정 (O1)


def test_bag_drug_name_typo_is_corrected_and_original_is_kept():
    drug = {"명칭": "풀미코트레스풀0.5mg", "분류": "흡입용 스테로이드", "1회용량": 1, "1일횟수": 2, "일수": 7,
            "신뢰도": 0.97}  # fmt: skip

    medication = format_bag_guide_medication(drug, None)

    assert medication["name"] == "풀미코트레스퓰0.5mg"
    assert medication["name_before_correction"] == "풀미코트레스풀0.5mg"
    assert medication["confidence"] == CORRECTED_NAME_CONFIDENCE  # S-04에서 노란 표시로 확인하게
    assert medication["dosage_form"] == "ETC"
    assert medication["route"] == "EXTERNAL"


def test_corrected_name_keeps_lower_original_confidence():
    drug = {"명칭": "멕시부펜시럽", "1회용량": 5, "단위": "mL", "1일횟수": 3, "일수": 3, "신뢰도": 0.65}

    assert format_bag_guide_medication(drug, None)["confidence"] == 0.65


def test_name_in_dictionary_is_not_corrected():
    drug = {"명칭": "맥시부펜시럽", "1회용량": 5, "단위": "mL", "1일횟수": 3, "일수": 3, "신뢰도": 0.95}

    medication = format_bag_guide_medication(drug, None)

    assert medication["name"] == "맥시부펜시럽"
    assert medication["name_before_correction"] is None
    assert medication["confidence"] == 0.95


def test_prescription_name_typo_is_corrected_with_insurance_code():
    drug = {"코드": "643500802", "명칭": "멕시부펜시럽(덱시부프로펜)/100(1)mL/병", "1회투약량": 4, "신뢰도": 0.9}

    medication = format_prescription_medication(drug)

    assert medication["name"] == "맥시부펜시럽"
    assert medication["name_before_correction"] == "멕시부펜시럽"
    assert medication["insurance_code"] == "643500802"


def test_bag_receipt_drug_name_typo_is_corrected():
    parsed = {"영수증": {"약품내역": [{"명칭": "멕시부펜시럽", "투약량": 5, "횟수": 3, "일수": 3, "신뢰도": 0.9}]}}

    medication = format_medicine_bag_result(parsed)["medications"][0]

    assert medication["name"] == "맥시부펜시럽"
    assert medication["name_before_correction"] == "멕시부펜시럽"


def test_eye_drop_typo_is_corrected_before_dosage_form_is_decided():
    # rx3_18: '점안액'을 '점인액'으로 읽으면 제형·경로를 몰라 가이드가 '먹였나요?'로 물었다 (M3 남은 문제 6번)
    drug = {"코드": "653603021", "명칭": "토브렉스0.3%점인액/5mL/병", "1회투약량": 1, "1일투여횟수": 4,
            "총투약일수": 5, "용법": "양쪽 눈", "신뢰도": 0.95}  # fmt: skip

    medication = format_prescription_medication(drug)

    assert medication["name"] == "토브렉스0.3%점안액"
    assert medication["name_before_correction"] == "토브렉스0.3%점인액"
    assert medication["name_on_prescription"] == "토브렉스0.3%점인액/5mL/병"  # 처방전 원래 글자는 그대로
    assert (medication["dosage_form"], medication["route"], medication["unit"]) == ("EYE_DROP", "EXTERNAL", "방울")
    assert medication["confidence"] == CORRECTED_NAME_CONFIDENCE


def test_liquid_named_only_with_aek_is_oral_syrup_when_official_form_says_oral_liquid():
    """'~액'으로만 끝나는 이름은 짐작하지 않지만, 심평원 공식 제형이 내복 액제면 먹는 물약(SYRUP)이다 (5차 rx5_11).
    DB 제형 목록에 액제가 없어 시럽·액제·현탁액을 SYRUP으로 묶는다."""
    drug = {"코드": "654100132", "명칭": "케프라액(레비티라세탐)/mL", "1회투약량": 3, "1일투여횟수": 2,
            "총투약일수": 28, "용법": "->아침·저녁 12시간 간격", "신뢰도": 0.95}  # fmt: skip

    medication = format_prescription_medication(drug)

    assert (medication["dosage_form"], medication["route"], medication["unit"]) == ("SYRUP", "ORAL", "mL")


def test_bag_liquid_without_code_uses_official_form_by_name():
    """약봉투에는 보험코드가 없어 허가 이름으로 찾는다 (5차 bag5_11)."""
    drug = {"명칭": "케프라액", "분류": "항경련제", "성상": "무색~연황갈색 투명한 액", "복용법": "3mL씩2회28일분",
            "1회용량": 3, "단위": "mL", "1일횟수": 2, "일수": 28, "신뢰도": 0.99}  # fmt: skip

    medication = format_bag_guide_medication(drug, None)

    assert (medication["dosage_form"], medication["route"]) == ("SYRUP", "ORAL")


def test_liquid_with_official_external_form_is_not_made_oral():
    """공식 제형이 외용 액제(흡입용 아세틸시스테인)면 먹는 약으로 바꾸지 않는다."""
    drug = {"코드": "641901241", "명칭": "보령뮤코미스트액(아세틸시스테인)/4mL", "1회투약량": 1,
            "1일투여횟수": 2, "총투약일수": 3, "용법": "->네뷸라이저", "신뢰도": 0.95}  # fmt: skip

    medication = format_prescription_medication(drug)

    assert medication["dosage_form"] != "SYRUP"
    assert medication["route"] != "ORAL"


# ------------------------------------------------------------------ S-04 확인 근거 (2026-12-03)


def test_corrected_name_keeps_confidence_before_correction():
    drug = {"명칭": "풀미코트레스풀0.5mg", "1회용량": 1, "1일횟수": 2, "일수": 7, "신뢰도": 0.97}

    medication = format_bag_guide_medication(drug, None)

    assert medication["confidence"] == CORRECTED_NAME_CONFIDENCE  # 판정용 값은 그대로 낮춘다
    assert medication["confidence_before_correction"] == 0.97


@pytest.mark.parametrize("read_confidence", [0.95, 0.65, None])
def test_uncorrected_name_confidence_before_correction_is_same(read_confidence):
    drug = {"명칭": "맥시부펜시럽", "1회용량": 5, "단위": "mL", "1일횟수": 3, "일수": 3, "신뢰도": read_confidence}

    medication = format_bag_guide_medication(drug, None)

    assert medication["confidence_before_correction"] == medication["confidence"] == read_confidence


def test_receipt_table_cap_is_not_undone_by_confidence_before_correction():
    # 영수증 표 상한은 이름 보정이 아니다. 보정 전 값으로 다시 찍기(RETAKE)를 피하지 않게 상한을 건 값을 남긴다
    parsed = {"영수증": {"약품내역": [{"명칭": "멕시부펜시럽", "투약량": 5, "횟수": 3, "일수": 3, "신뢰도": 0.95}]}}

    medication = format_medicine_bag_result(parsed)["medications"][0]

    assert medication["confidence_before_correction"] == RECEIPT_TABLE_CONFIDENCE


@pytest.mark.parametrize(
    ("raw_unit", "name", "unit", "unit_source"),
    [
        ("mL", "세파클러건조시럽", "mL", "read"),  # 약봉투 단위 칸에서 읽음
        (None, "세파클러건조시럽", "mL", "inferred"),  # 단위 칸이 비어 제형으로 짐작
        ("앰플", "풀미코트레스퓰0.5mg/2mL", None, None),  # 읽었지만 허용 단위가 아니라 비움
        (None, "벤토린에보할러", None, None),  # 짐작도 못 함
    ],
)
def test_bag_unit_source(raw_unit, name, unit, unit_source):
    drug = {"명칭": name, "1회용량": 1, "단위": raw_unit, "1일횟수": 2, "일수": 5, "신뢰도": 0.95}

    medication = format_bag_guide_medication(drug, None)

    assert (medication["unit"], medication["unit_source"]) == (unit, unit_source)


@pytest.mark.parametrize(
    ("name", "unit", "unit_source"),
    [
        ("세파클러건조시럽(내복)/60(1)mL/병", "mL", "inferred"),  # 처방전에는 단위 칸이 없다
        ("벤토린에보할러/1개", None, None),
    ],
)
def test_prescription_unit_is_always_inferred(name, unit, unit_source):
    medication = format_prescription_medication({"코드": "123456789", "명칭": name, "1회투약량": 1, "신뢰도": 0.95})

    assert (medication["unit"], medication["unit_source"]) == (unit, unit_source)


def test_bag_receipt_unit_is_inferred():
    parsed = {
        "영수증": {"약품내역": [{"명칭": "세파클러건조시럽", "투약량": 4.2, "횟수": 3, "일수": 5, "신뢰도": 0.9}]}
    }

    medication = format_medicine_bag_result(parsed)["medications"][0]

    assert (medication["unit"], medication["unit_source"]) == ("mL", "inferred")


def test_name_correction_evidence_is_kept():
    drug = {"코드": "653603021", "명칭": "토브렉스0.3%점인액/5mL/병", "1회투약량": 1, "1일투여횟수": 4,
            "총투약일수": 5, "용법": "양쪽 눈", "신뢰도": 0.95}  # fmt: skip

    medication = format_prescription_medication(drug)

    assert medication["name_correction"] == {
        "rules": ["R3"],
        "code_checked": True,
        "code_confirmed": True,
        "matched_items": [{"name": "토브렉스0.3%점안액", "edi_codes": ["653603021"], "strength": "0.3%"}],
    }


def test_uncorrected_name_has_no_correction_evidence():
    drug = {"명칭": "맥시부펜시럽", "1회용량": 5, "단위": "mL", "1일횟수": 3, "일수": 3, "신뢰도": 0.95}

    assert format_bag_guide_medication(drug, None)["name_correction"] is None


def test_bag_unit_typo_in_drug_name_keeps_strength_number():
    # bag3_16: '200㎍'을 '200yg'로 읽음. 단위 글자만 사전 표기로 바꾸고 숫자 200은 그대로
    drug = {"명칭": "풀미코트터부헬러200yg", "1회용량": 1, "1일횟수": 2, "일수": 30, "신뢰도": 0.96}

    medication = format_bag_guide_medication(drug, None)

    assert medication["name"] == "풀미코트터부헬러200㎍"
    assert medication["name_before_correction"] == "풀미코트터부헬러200yg"
    assert (medication["dosage_form"], medication["route"]) == ("ETC", "EXTERNAL")


# ------------------------------------------------------------------ 약봉투 영수증 대체 경로의 신뢰도 (O4 C안)


@pytest.mark.parametrize(
    ("read_confidence", "confidence"),
    [
        # 영수증 표는 필요시·용법·약국 안내가 없어 글자를 잘 읽어도 다시 찍기(RETAKE)로 막는다 (팀 결정)
        (0.95, RECEIPT_TABLE_CONFIDENCE),
        # 원래 더 낮으면 그 값 그대로 (0.6 미만이면 다시 찍기)
        (0.5, 0.5),
        (None, RECEIPT_TABLE_CONFIDENCE),
    ],
)
def test_bag_receipt_medication_confidence_is_capped(read_confidence, confidence):
    parsed = {
        "영수증": {
            "약품내역": [{"명칭": "세파클러건조시럽", "투약량": 4.2, "횟수": 3, "일수": 5, "신뢰도": read_confidence}]
        }
    }

    assert format_medicine_bag_result(parsed)["medications"][0]["confidence"] == confidence


def test_bag_read_from_receipt_table_is_retake():
    """글자를 잘 읽어도(0.99) 영수증 표로 읽었으면 저장하지 않고 다시 찍기 모달로 보낸다."""
    parsed = {
        "영수증": {"약품내역": [{"명칭": "세파클러건조시럽", "투약량": 4.2, "횟수": 3, "일수": 5, "신뢰도": 0.99}]}
    }

    assert judge_ocr_confidence(format_medicine_bag_result(parsed))["level"] == RETAKE


def test_bag_guide_table_confidence_is_kept():
    parsed = {
        "약품": [{"명칭": "세파클러건조시럽", "1회용량": 4.2, "단위": "mL", "1일횟수": 3, "일수": 5, "신뢰도": 0.95}]
    }

    assert format_medicine_bag_result(parsed)["medications"][0]["confidence"] == 0.95


def test_correct_spelling_of_respule_is_external_inhaler():
    assert infer_dosage_form("풀미코트레스퓰0.5mg") == "ETC"


# ------------------------------------------------------------------ 처방전 필요시 낱말 (3차 세트)


@pytest.mark.parametrize(
    ("usage", "times", "as_needed", "daily_count", "max_daily_count"),
    [
        ("->발열시 6시간 간격, 1일 최대 4회", 4, True, None, 4),
        ("->발열·통증시 복용, 1일 최대 3회", 3, True, None, 3),
        # 최대 횟수가 없어도 열이 날 때만 먹는 약. 처방전 1일 투여횟수를 최대 횟수로 옮긴다(아래 test_prescription_count_moves_to_max)
        ("발열시 복용", 4, True, None, 4),
        ("열날시 복용", 4, True, None, 4),  # '열 날 때'와 같은 뜻
        ("열 날 시 복용", 4, True, None, 4),
        ("통증시 복용", 4, True, None, 4),
        ("->숨찰 때 2회 흡입, 1일 최대 4회", 4, True, None, 4),
        ("숨이 찰 때 1회 2번 흡입, 1일 최대 4회", 4, True, None, 4),  # 7차 rx7_train_04·13
        ("숨이찰때1회2번흡입, 1일 최대 4회", 4, True, None, 4),  # CLOVA가 띄어쓰기를 붙여 읽은 것
        # 매일 쓰고 숨찰 때 더 쓰는 흡입기. '추가'가 있으면 필요시로 정하지 않는다 (#192 리뷰)
        ("1일 2회 흡입, 숨이 찰 때 추가 1회, 1일 최대 8회", 2, False, 2, 8),
        # 하루 4회 정해 쓰고 숨찰 때 더 쓰는 흡입기 (기존 rx_10). '숨찰 때'는 최대 횟수가 함께 있을 때만 필요시다.
        ("흡입, 숨찰 때 추가 가능", 4, False, 4, None),
        ("취침 시", 1, False, 1, None),
        ("취침 전", 1, False, 1, None),
    ],
)
def test_prescription_as_needed_words(usage, times, as_needed, daily_count, max_daily_count):
    drug = {"코드": "643500801", "명칭": "맥시부펜시럽(덱시부프로펜)/100(1)mL/병", "1회투약량": 4,
            "1일투여횟수": times, "총투약일수": 3, "용법": usage}  # fmt: skip

    medication = format_prescription_medication(drug)

    assert (medication["as_needed"], medication["daily_count"], medication["max_daily_count"]) == (
        as_needed,
        daily_count,
        max_daily_count,
    )


# ------------------------------------------------------------------ 약봉투 필요시 약의 복용 간격 (인쇄된 글자 그대로)


def _as_needed_syrup(**columns):
    return {"명칭": "세토펜현탁액", "분류": "해열진통제", "1회용량": 5, "단위": "mL", "필요시": True, **columns}


@pytest.mark.parametrize(
    ("columns", "usage"),
    [
        ({"복용법": "5mL씩 필요시", "주의사항": "간격 4시간"}, "필요시 간격 4시간"),
        # 범위를 줄이지 않는다 ('4시간 간격'으로 바꾸면 더 자주 먹어도 되는 것처럼 읽힌다)
        ({"복용법": "5mL씩 필요시 4~6시간 간격"}, "필요시 4~6시간 간격"),
        ({"주의사항": "6시간 이상 간격"}, "필요시 6시간 이상 간격"),
        # 효능 칸은 보지 않는다
        ({"효능": "열을 내리는 약입니다. 4시간 간격으로 드세요."}, "필요시"),
        # 다른 약과 사이의 간격은 이 약의 복용 간격이 아니다 (bag_09 '철분제와는 2시간 간격을 두세요')
        ({"주의사항": "철분제와는 2시간 간격을 두세요."}, "필요시"),
        ({"주의사항": "다른 약과 2시간 간격"}, "필요시"),
        ({"주의사항": "다른 해열제와 번갈아 쓸 때 2시간 간격"}, "필요시"),
        # 다른 약 문장 뒤에 이 약의 간격 문장이 있으면 그 문장을 쓴다
        ({"주의사항": "철분제와는 2시간 간격. 간격 4시간"}, "필요시 간격 4시간"),
        # 해열제 교차·교대 복용 간격은 이 약의 복용 간격이 아니다 (2시간마다 먹여도 되는 것처럼 읽힌다)
        ({"주의사항": "해열제 교차 복용 시 2시간 간격"}, "필요시"),
        ({"주의사항": "다른 해열제는 2시간 간격"}, "필요시"),
        ({"주의사항": "해열제 교대로 먹일 때 2시간 간격"}, "필요시"),
        # 교차·교대·번갈아는 간격 문구 뒤에 와도 같은 문장이면 거른다
        ({"주의사항": "해열제는 2시간 간격으로 교차 복용할 수 있어요"}, "필요시"),
        ({"주의사항": "2시간 간격으로 번갈아 먹여요"}, "필요시"),
        # 교차 문장 뒤의 다른 문장에 있는 이 약의 간격은 그대로 쓴다
        ({"주의사항": "해열제 교차 복용 시 2시간 간격. 4~6시간 간격"}, "필요시 4~6시간 간격"),
    ],
)
def test_bag_as_needed_interval_is_printed_text(columns, usage):
    assert format_bag_guide_medication(_as_needed_syrup(**columns), None)["usage"] == usage


@pytest.mark.parametrize(
    ("name", "unit", "dosage_form"),
    [
        ("포타겔", "mL", "SYRUP"),
        ("포타겔(디옥타헤드랄스멕타이트)/100(1)mL/병", None, "SYRUP"),
        ("트리겔", "정", "TABLET"),
        ("포타겔", "포", None),  # 현탁액 1포일 수 있어 가루약으로 보지 않는다
        ("포타겔", None, None),
    ],
)
def test_short_oral_gel_name_is_oral_and_form_follows_unit(name, unit, dosage_form):
    """'포타겔'처럼 '현탁액' 없이 적힌 먹는 겔은 처방전·약봉투 모두 먹는 약이고, 제형은 단위로만 정한다."""
    prescription = {**prescription_drug("1일 3회 식후 30분", 3), "명칭": name, "단위": unit}
    bag = {"명칭": name, "1회용량": 5, "단위": unit, "1일횟수": 3, "일수": 3}

    for medication in (format_prescription_medication(prescription), format_bag_guide_medication(bag, "식후 30분")):
        assert (medication["dosage_form"], medication["route"]) == (dosage_form, "ORAL")
        assert medication["usage"].endswith("식후 30분")


# ------------------------------------------------------------------ 필요시인지 모르면 묻기 (P3, 2026-12-08)
# '1일 최대 N회'가 있는데 아는 필요시 낱말이 없으면 정기약으로 단정하지 않고, 값은 그대로 두되
# 하루 횟수·용법 칸 신뢰도를 0.8 아래로 낮춰 S-04가 '확인 필요'로 묻게 한다 (소아 5차 rx5_21 알마겔·rx5_24 부스코판).
READ_USAGE = 0.97


def prescription_drug(usage, daily_count):
    return {
        "코드": "641100470",
        "명칭": "알마겔현탁액/1포",
        "1회투약량": 1,
        "1일투여횟수": daily_count,
        "총투약일수": 3,
        "용법": usage,
        "신뢰도": 0.98,
        "칸신뢰도": {"1일투여횟수": 0.98, "1회투약량": 0.98, "총투약일수": 0.98},
        "글자상자": {"용법": [(usage, READ_USAGE)]},
    }


@pytest.mark.parametrize(
    ("count_score", "usage_score", "total", "expected"),
    [
        (0.8, 0.97, 9, ["daily_count", "usage"]),
        (0.6, 0.97, 9, ["usage"]),
        (0.98, 0.6, 9, ["daily_count"]),
        (0.98, 0.97, 8, ["usage"]),
        (None, None, 9, []),
        (True, 0.97, 9, ["usage"]),
    ],
)
def test_only_fields_lowered_for_as_needed_question(count_score, usage_score, total, expected):
    drug = prescription_drug("가려울 때", 3)
    drug["칸신뢰도"]["1일투여횟수"] = count_score
    drug["글자상자"]["용법"] = [(drug["용법"], usage_score)] if usage_score is not None else []
    drug["총량"] = total
    assert format_prescription_medication(drug)["as_needed_low_fields"] == expected


def test_bag_and_receipt_have_no_fields_lowered_for_question():
    drug = {"명칭": "가나다정", "복용법": "발열시", "횟수": 3}
    guide = format_bag_guide_medication(drug, None)
    assert guide["as_needed_check"] is True
    assert guide["as_needed_low_fields"] == []
    assert format_bag_receipt_medication(drug)["as_needed_low_fields"] == []


@pytest.mark.parametrize("usage", ["속쓰릴 때 1포, 1일 최대 3회", "복통시 복용, 1일 최대 3회"])
def test_unknown_condition_with_max_daily_count_is_asked(usage):
    medication = format_prescription_medication(prescription_drug(usage, 3))

    assert medication["as_needed"] is False
    assert medication["daily_count"] == 3
    assert medication["max_daily_count"] == 3
    assert medication["confidence"] == 0.98  # 약 한 줄 신뢰도는 그대로
    assert medication["field_confidence"]["daily_count"] <= 0.79
    assert medication["field_confidence"]["usage"] <= 0.79


def test_known_as_needed_is_not_asked():
    medication = format_prescription_medication(prescription_drug("발열시 4~6시간 간격, 1일 최대 4회", 4))

    assert medication["as_needed"] is True
    assert medication["field_confidence"]["daily_count"] is None  # 필요시 약은 하루 횟수가 비어 있다
    assert medication["field_confidence"]["usage"] == READ_USAGE


@pytest.mark.parametrize(("usage", "daily_count"), [("흡입, 숨찰 때 추가 가능", 2), ("1일 2회 식후 30분", 2)])
def test_regular_drug_without_max_is_not_asked(usage, daily_count):
    medication = format_prescription_medication(prescription_drug(usage, daily_count))

    assert medication["as_needed"] is False
    assert medication["field_confidence"]["daily_count"] == 0.98
    assert medication["field_confidence"]["usage"] == READ_USAGE


def test_prescription_count_moves_to_max_and_is_asked():
    """처방전에 '1일 최대'가 없는 필요시 약: 1일 투여횟수를 최대 횟수로 옮기고 그 칸을 묻는다 (6차 협의안 1번)."""
    medication = format_prescription_medication(prescription_drug("발열 시 4시간 이상 간격", 3))

    assert (medication["as_needed"], medication["daily_count"], medication["max_daily_count"]) == (True, None, 3)
    assert medication["field_confidence"]["max_daily_count"] <= 0.79
    assert medication["confidence"] == 0.98  # 약 한 줄 신뢰도는 그대로


def test_printed_max_is_kept_over_count():
    medication = format_prescription_medication(prescription_drug("발열시 6시간 간격, 1일 최대 4회", 3))

    assert medication["max_daily_count"] == 4
    assert medication["field_confidence"]["max_daily_count"] > 0.79


@pytest.mark.parametrize("usage", ["가려울 때, 식후", "속쓰릴 때", "복통시 복용", "기침할 때", "설사 시"])
def test_condition_expression_is_asked_but_values_kept(usage):
    """목록에 없는 증상 표현은 필요시로 바꾸지 않고 묻는다 (6차 협의안 5번, rx6_17 '가려울 때')."""
    medication = format_prescription_medication(prescription_drug(usage, 3))

    assert (medication["as_needed"], medication["daily_count"]) == (False, 3)
    assert medication["field_confidence"]["daily_count"] <= 0.79
    assert medication["field_confidence"]["usage"] <= 0.79


@pytest.mark.parametrize("usage", ["식후 즉시", "취침 시", "잘 때 1정", "아침·저녁 식후", "6시간 간격"])
def test_timing_expression_is_not_asked(usage):
    medication = format_prescription_medication(prescription_drug(usage, 2))

    assert medication["field_confidence"]["daily_count"] == 0.98


def test_bedtime_with_max_is_asked_but_values_kept():
    medication = format_prescription_medication(prescription_drug("취침 시 1일 최대 1회", 1))

    assert medication["as_needed"] is False
    assert medication["daily_count"] == 1
    assert medication["field_confidence"]["daily_count"] <= 0.79


def test_unsure_as_needed_without_read_confidence_is_still_asked():
    drug = {**prescription_drug("속쓰릴 때 1포, 1일 최대 3회", 3), "칸신뢰도": {}, "글자상자": {}}

    medication = format_prescription_medication(drug)

    assert medication["field_confidence"]["daily_count"] <= 0.79
    assert medication["field_confidence"]["usage"] <= 0.79


# ------------------------------------------------------------------ 커밋 3: 증상 표현 구분 보강
@pytest.mark.parametrize(
    "usage",
    [
        "공복 시",
        "수면 시",
        "사용 시 흔들기",
        "흡입 시 천천히",
        "투약 시",
        "보관 시 차광",
        "개봉 시",
        "잠잘 때",
        "먹을 때",
        "외출할 때",
        "복용할 때 물과 함께",
        "사용할 때 흔들기",
        "의사 지시에 따라",
        "식사와 동시에",
        "잠시만 기다림",
        "눈금 표시에 맞춰",
    ],
)
def test_non_symptom_timing_and_action_expressions_are_not_asked(usage):
    medication = format_prescription_medication(prescription_drug(usage, 2))

    assert medication["field_confidence"]["daily_count"] == 0.98
    assert medication["field_confidence"]["usage"] == READ_USAGE


@pytest.mark.parametrize(
    "usage",
    [
        "복통시에만",
        "복통 시에",
        "복통시",
        "가려울 때",
        "생리 시",
        "운동 시",
        "운동할 때",
        "공복 시 복용, 복통 시 추가 복용",
    ],
)
def test_symptom_expressions_with_particles_are_asked(usage):
    medication = format_prescription_medication(prescription_drug(usage, 3))

    assert medication["field_confidence"]["daily_count"] <= 0.79
    assert medication["field_confidence"]["usage"] <= 0.79


@pytest.mark.parametrize("usage", ["분유·수유 시 함께", "수유 시", "수유할 때 함께"])
def test_feeding_time_is_not_an_as_needed_question(usage):
    """'수유 시'는 증상 조건이 아니라 먹는 때다."""
    assert needs_as_needed_check(usage) is False


@pytest.mark.parametrize("usage", ["수유 시 열이 나면", "수유 후 토하면"])
def test_symptom_with_feeding_word_is_still_asked(usage):
    assert needs_as_needed_check(usage) is True
