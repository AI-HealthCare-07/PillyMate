"""약효 분류 조회(drug_lookup) 테스트. DB 없이 돈다.

아래 품목 데이터는 테스트용으로 만든 것이다. 분류번호·보험코드·성상은 실제 허가정보와 다를 수 있다.
"""

import pytest

from app.services import drug_lookup
from app.services.drug_lookup import (
    DrugIndex,
    DrugRecord,
    Efficacy,
    atc_label,
    class_label,
    clean_printed_class,
    combo_key,
    efficacy_for,
    find_by_insurance_code,
    find_by_name,
    load_records,
    parse_name,
)

RECORDS = [
    DrugRecord(
        "지스로맥스정250밀리그램(아지트로마이신수화물)",
        "614",
        None,
        "아지트로마이신",
        "600000001",
        "분홍색 장방형 필름코팅정",
    ),
    DrugRecord("지스로맥스건조시럽(아지트로마이신수화물)", "614", None, "아지트로마이신", "600000002", "흰색 가루"),
    DrugRecord("타이레놀정500밀리그람(아세트아미노펜)", "114", None, "아세트아미노펜", "600000003", "흰색 장방형 정제"),
    DrugRecord("타이레놀정160밀리그램(아세트아미노펜)", "114", None, "아세트아미노펜", "600000004", "흰색 원형 정제"),
    DrugRecord("시네츄라시럽", "222", None, None, "600000005", "갈색 시럽"),
    DrugRecord("뮤코솔시럽(암브록솔염산염)", "222", None, "암브록솔염산염", "600000006", "무색 시럽"),
    # 상표는 같은데 분류가 다른 경우 (애매함 시험용)
    DrugRecord("헷갈림정10밀리그램", "114", None, None, "600000007", None),
    DrugRecord("헷갈림정20밀리그램", "141", None, None, "600000008", None),
    # 분류번호 표에 없는 분류 → 데이터의 분류명을 그대로 쓴다
    DrugRecord(
        "엘도스캡슐300밀리그램(에르도스테인)",
        "999",
        "[999]테스트분류",
        "에르도스테인",
        "600000009",
        "녹색 흰색 경질캡슐",
    ),
]


@pytest.fixture(scope="module")
def index() -> DrugIndex:
    return DrugIndex(RECORDS)


# ------------------------------------------------------------------ 이름 쪼개기


@pytest.mark.parametrize(
    ("name", "stem", "form", "strength", "ingredient"),
    [
        ("지스로맥스정250mg", "지스로맥스", "정", "250mg", None),
        ("지스로맥스정250밀리그램(아지트로마이신수화물)", "지스로맥스", "정", "250mg", "아지트로마이신"),
        ("세파클러건조시럽(내복)/60(1)mL/병", "세파클러", "건조시럽", None, None),
        ("엘도스캡슐300mg", "엘도스", "캡슐", "300mg", None),
        ("시네츄라시럽", "시네츄라", "시럽", None, None),
        ("헥사메딘액0.12%", "헥사메딘", "액", "0.12%", None),
        ("타이레놀정 500 mg", "타이레놀", "정", "500mg", None),
        ("뮤코펙트시럽(암브록솔염산염)", "뮤코펙트", "시럽", None, "암브록솔"),
        # 겹친 괄호: 바깥 괄호가 상표에 남지 않는다
        ("오구멘틴정375밀리그램(아목시실린·클라불란산칼륨(2:1))", "오구멘틴", "정", "375mg", "아목시실린+클라불란산"),
        ("타치온정50밀리그램(글루타티온(환원형))", "타치온", "정", "50mg", "글루타티온"),
        ("명인할로페리돌정10밀리그램(수출명:로펠-엠정(할로페리돌))", "명인할로페리돌", "정", "10mg", "할로페리돌"),
        # 닫는 괄호가 빠진 허가 품목명
        ("아목크라네오시럽(아목시실린-클라불란산칼륨(14:1)", "아목크라네오", "시럽", None, "아목시실린+클라불란산"),
        # 복합제 함량 '10/20'의 '/'는 포장 규격이 아니다 → 제형·함량·괄호 성분을 버리지 않는다
        (
            "알셉틴듀오정10/20밀리그램(도네페질염산염수화물,메만틴염산염)",
            "알셉틴듀오",
            "정",
            "10/20mg",
            "도네페질+메만틴",
        ),
        (
            "페모스톤정2/10(에스트라디올반수화물(미분화), 디드로게스테론)",
            "페모스톤",
            "정",
            "2/10",
            "디드로게스테론+에스트라디올",
        ),
        ("심비코트터부헬러160/4.5마이크로그램", "심비코트터부헬러", None, "160/4.5mcg", None),
        ("휴물린70/30", "휴물린70/30", None, None, None),  # 제형 낱말 뒤가 아닌 단위 없는 숫자는 상표의 일부
        ("타이레놀정500mg/1정", "타이레놀", "정", "500mg", None),  # 숫자 사이가 아닌 '/'는 포장 규격
        # 괄호 속이지만 성분이 아닌 말
        ("투수크친시럽(수출용)", "투수크친", "시럽", None, None),
        ("누마렌점안액(1회용)", "누마렌", "점안액", None, None),
        (
            "유한짓정100mg(이소니아지드)(군납명:이소니아지드정케이.피100밀리그람)",
            "유한짓",
            "정",
            "100mg",
            "이소니아지드",
        ),
    ],
)
def test_parse_name(name, stem, form, strength, ingredient):
    p = parse_name(name)
    assert (p.stem, p.form, p.strength, p.ingredient) == (stem, form, strength, ingredient)


def test_clean_printed_class():
    assert clean_printed_class("[항생제]") == "항생제"
    assert clean_printed_class("  ") is None
    assert clean_printed_class(None) is None


# ------------------------------------------------------------------ 이름으로 찾기


def test_exact_match(index):
    r = find_by_name(index, "타이레놀정500mg", unit="정", chart="흰색 장방형 정제")
    assert r.efficacy == Efficacy("해열진통제", "name_lookup", "exact")


def test_several_products_same_class_is_ok(index):
    # 함량이 없으면 타이레놀정 500·160 둘 다 남지만 분류가 같으니 쓴다
    r = find_by_name(index, "타이레놀정")
    assert r.efficacy == Efficacy("해열진통제", "name_lookup", "class_agree")
    assert len(r.candidates) == 2


def test_form_narrows_candidates(index):
    r = find_by_name(index, "지스로맥스정250mg", unit="정")
    assert r.efficacy is not None and r.efficacy.label == "항생제"
    assert [c.item_name for c in r.candidates] == ["지스로맥스정250밀리그램(아지트로마이신수화물)"]


def test_different_classes_is_ambiguous(index):
    r = find_by_name(index, "헷갈림정")
    assert r.efficacy is None
    assert "분류가 서로 달라요" in r.reason


def test_strength_resolves_ambiguity(index):
    r = find_by_name(index, "헷갈림정20mg")
    assert r.efficacy == Efficacy("항히스타민제", "name_lookup", "exact")


def test_unit_mismatch_drops_candidate(index):
    # 이름은 정제인데 약봉투 단위가 mL → 맞는 품목이 없다
    r = find_by_name(index, "타이레놀정500mg", unit="mL")
    assert r.efficacy is None


def test_color_mismatch_drops_candidate(index):
    r = find_by_name(index, "타이레놀정500mg", chart="빨간색 원형 정제")
    assert r.efficacy is None


def test_efficacy_text_mismatch_is_rejected(index):
    r = find_by_name(index, "타이레놀정500mg", efficacy_text="세균 감염을 치료하는 약입니다.")
    assert r.efficacy is None
    assert "효능 문장" in r.reason


def test_efficacy_text_match_is_kept(index):
    r = find_by_name(index, "타이레놀정500mg", efficacy_text="열을 내리고 통증을 줄여 주는 약입니다.")
    assert r.efficacy is not None and r.efficacy.label == "해열진통제"


def test_unknown_name(index):
    r = find_by_name(index, "없는약정10mg")
    assert r.efficacy is None


def test_ingredient_fallback(index):
    # 상표(뮤코펙트)는 없지만 괄호 속 성분(암브록솔)으로 찾는다
    r = find_by_name(index, "뮤코펙트시럽(암브록솔염산염)", unit="mL")
    assert r.efficacy == Efficacy("진해거담제", "name_lookup", "ingredient")


def test_combination_ingredient_fallback():
    # 이름 괄호('클라불란산칼륨,아목시실린수화물')와 허가 원료 칸('[M…]아목시실린수화물|[M…]묽은클라불란산칼륨')의
    # 성분 순서·적는 법이 달라도 같은 열쇠가 된다
    idx = DrugIndex(
        [
            DrugRecord(
                "오구멘틴정375밀리그램(아목시실린·클라불란산칼륨(2:1))",
                ingredient="[M223098]아목시실린수화물|[M248503]묽은클라불란산칼륨",
                atc_code="J01CR02",
            )
        ]
    )
    assert list(idx.by_ingredient) == ["아목시실린+클라불란산"]
    r = find_by_name(idx, "없는상표정(클라불란산칼륨,아목시실린수화물)")
    assert r.efficacy == Efficacy("항생제", "name_lookup", "ingredient")


def test_repeated_ingredient_in_permit_is_one_key():
    # 원료 칸에 같은 성분이 여러 번 적힌 품목도 그 성분 하나로 찾는다
    idx = DrugIndex([DrugRecord("중외헤파린주(헤파린나트륨)", ingredient="[M1]헤파린나트륨|[M2]헤파린나트륨")])
    assert list(idx.by_ingredient) == ["헤파린"]


def test_combination_strength_name_found_by_brand():
    # 함량 없이 적은 처방 이름도 '/' 함량이 있는 허가 품목과 같은 상표로 이어진다
    idx = DrugIndex([DrugRecord("알셉틴듀오정10/20밀리그램(도네페질염산염수화물,메만틴염산염)")])
    assert parse_name("알셉틴듀오정").stem in idx.by_stem


@pytest.mark.parametrize(
    ("name", "key"),
    [
        ("심비코트터부헬러160/4.5마이크로그램", "심비코트터부헬러160/4.5"),
        ("심비코트터부헬러160/4.5", "심비코트터부헬러160/4.5"),
        ("포스터100/6에이치에프에이", "포스터100/6"),
        ("포스터100/6에이치에프에이흡입제", "포스터100/6"),
        ("글루코반스정500/2.50밀리그램(메트포르민염산염,글리벤클라미드)", "글루코반스정500/2.5"),
        ("타이레놀정500mg/1정", None),  # 복합제 함량이 아니다
        ("지스로맥스정250밀리그램", None),
    ],
)
def test_combo_key(name, key):
    assert combo_key(name) == key


INHALERS = [
    DrugRecord("심비코트터부헬러80/4.5마이크로그램", atc_code="R03AK07"),
    DrugRecord("심비코트터부헬러160/4.5마이크로그램", atc_code="R03AK07"),
    DrugRecord("심비코트터부헬러320/9마이크로그램", atc_code="R03AK07"),
    DrugRecord("포스터100/6에이치에프에이", atc_code="R03AK08"),
    DrugRecord("포스터200/6에이치에프에이흡입제", atc_code="R03AK08"),
]


@pytest.mark.parametrize(
    ("name", "item"),
    [
        ("심비코트터부헬러160/4.5", "심비코트터부헬러160/4.5마이크로그램"),
        ("심비코트터부헬러320/9", "심비코트터부헬러320/9마이크로그램"),
        ("포스터100/6에이치에프에이흡입제", "포스터100/6에이치에프에이"),
    ],
)
def test_unitless_combination_inhaler_found(name, item):
    """단위를 뺀 흡입제 이름도 함량 숫자까지 같은 품목 하나만 찾는다 (다른 함량 품목은 섞이지 않는다)."""
    r = find_by_name(DrugIndex(INHALERS), name)
    assert r.efficacy is not None and r.efficacy.label == atc_label("R03AK07")
    assert [c.item_name for c in r.candidates] == [item]


def test_unitless_combination_strength_matches_numbers():
    """'글루코반스정500/2.5'처럼 단위 없이 적은 함량은 숫자로 비교한다: 500/2.5mg 품목만 남고 500/5mg은 빠진다."""
    idx = DrugIndex(
        [
            DrugRecord("글루코반스정500/2.5밀리그램", atc_code="A10BD02"),
            DrugRecord("글루코반스정500/5밀리그램", atc_code="A10BD02"),
        ]
    )
    r = find_by_name(idx, "글루코반스정500/2.5")
    assert [c.item_name for c in r.candidates] == ["글루코반스정500/2.5밀리그램"]


def test_class_name_used_when_number_unknown(index):
    r = find_by_name(index, "엘도스캡슐300mg", unit="캡슐")
    assert r.efficacy is not None and r.efficacy.label == "테스트분류"


# ------------------------------------------------------------------ OCR 오타


def test_typo_with_enough_evidence_is_fuzzy(index):
    # '맥'→'멕' 한 글자 오타. 제형·함량·단위·색이 모두 맞는다
    r = find_by_name(index, "지스로멕스정250mg", unit="정", chart="분홍색 장방형 필름코팅정")
    assert r.efficacy == Efficacy("항생제", "name_lookup", "fuzzy")


def test_typo_without_evidence_is_rejected(index):
    # 오타인데 제형·함량 정보가 없어 후보가 여러 개 남는다
    r = find_by_name(index, "지스로멕스")
    assert r.efficacy is None
    assert "근거가 부족" in r.reason


def test_short_name_typo_is_not_guessed(index):
    # 너무 짧은 이름은 한 글자 차이로 엉뚱한 약과 이어질 수 있어 오타로 보지 않는다
    assert find_by_name(index, "타이레늘정").efficacy is None


# ------------------------------------------------------------------ 보험코드·전체 순서


def test_insurance_code(index):
    assert find_by_insurance_code(index, "600000001") == Efficacy("항생제", "insurance_code", "code")
    assert find_by_insurance_code(index, "123456789") is None
    assert find_by_insurance_code(index, None) is None


def test_printed_class_comes_first(index):
    # 약봉투 분류가 있으면 조회하지 않고 그대로 쓴다
    med = {"name": "헷갈림정", "printed_class": "[해열진통제]"}
    assert efficacy_for(med, index) == Efficacy("해열진통제", "pharmacy_bag", "printed")


def test_insurance_code_before_name(index):
    med = {"name": "헷갈림정", "insurance_code": "600000005"}
    assert efficacy_for(med, index) == Efficacy("진해거담제", "insurance_code", "code")


def test_name_lookup_last(index):
    med = {"name": "시네츄라시럽", "unit": "mL", "efficacy_text": "기침을 가라앉히고 가래 배출을 돕는 약입니다."}
    assert efficacy_for(med, index) == Efficacy("진해거담제", "name_lookup", "exact")


def test_no_index_only_printed(index):
    assert efficacy_for({"name": "타이레놀정500mg"}, None) is None
    assert efficacy_for({"name": "x", "printed_class": "항생제"}, None) == Efficacy("항생제", "pharmacy_bag", "printed")


def test_as_dict_shape():
    assert Efficacy("항생제", "name_lookup", "exact").as_dict() == {
        "label": "항생제",
        "source": "name_lookup",
        "match": "exact",
    }


# ------------------------------------------------------------------ 파일 읽기


def test_load_records_cp949(tmp_path):
    path = tmp_path / "drugs.csv"
    text = "ITEM_NAME,CLASS_NO,ITEM_INGR_NAME,EDI_CODE,CHART\n시네츄라시럽,222,,600000005,갈색 시럽\n,114,,,\n"
    path.write_bytes(text.encode("cp949"))
    records = load_records(path)
    assert len(records) == 1  # 품목명이 빈 줄은 건너뛴다
    assert records[0].item_name == "시네츄라시럽" and records[0].label == "진해거담제"


@pytest.mark.parametrize(
    ("class_no", "class_name", "label"),
    [
        ("222", None, "진해거담제"),
        ("[02220]진해거담제", None, "진해거담제"),  # 번호에 이름이 붙어 오는 경우
        ("06180", None, "항생제"),  # 앞의 0을 떼고 61x
        ("[09990]테스트분류", None, "테스트분류"),  # 표에 없으면 붙어 온 이름
        ("999", "[999]테스트분류", "테스트분류"),
        (None, None, None),
    ],
)
def test_class_label(class_no, class_name, label):
    assert class_label(class_no, class_name) == label


def test_get_drug_index_without_file(tmp_path, monkeypatch):
    monkeypatch.setattr(drug_lookup, "DRUG_DATA_PATH", tmp_path / "없음.csv")
    drug_lookup.get_drug_index.cache_clear()
    try:
        assert drug_lookup.get_drug_index() is None
    finally:
        drug_lookup.get_drug_index.cache_clear()


def test_get_drug_index_reads_once(tmp_path, monkeypatch):
    path = tmp_path / "drugs.csv"
    path.write_text("ITEM_NAME,CLASS_NO\n시네츄라시럽,222\n", encoding="utf-8")
    monkeypatch.setattr(drug_lookup, "DRUG_DATA_PATH", path)
    drug_lookup.get_drug_index.cache_clear()
    try:
        first = drug_lookup.get_drug_index()
        assert first is not None and first.size == 1
        assert drug_lookup.get_drug_index() is first
    finally:
        drug_lookup.get_drug_index.cache_clear()


# ------------------------------------------------------------------ ATC 코드 (식약처 허가 상세정보)


@pytest.mark.parametrize(
    ("atc", "label"),
    [
        ("J01FA10", "항생제"),  # 아지트로마이신
        ("N02BE01", "해열진통제"),  # 아세트아미노펜
        ("M01AE01", "해열진통소염제"),  # 이부프로펜
        ("R05CB06", "가래약(거담제)"),  # 암브록솔 (조회 표 drug_efficacy.ATC_LABELS 이름)
        ("A01AB03", "구강소독제"),  # 클로르헥시딘
        ("R02AA05", "인후소독제"),  # 헥사메딘액 (실제 허가정보 값)
        ("J01FA10, J01FA10", "항생제"),
        ("J01FA10,N02BE01", None),  # 코드가 서로 다른 분류면 쓰지 않는다
        ("Z99XX01", None),  # 표에 없는 코드는 짐작하지 않는다
        ("", None),
        (None, None),
    ],
)
def test_atc_label(atc, label):
    assert atc_label(atc) == label


def test_atc_comes_before_class_no():
    r = DrugRecord("테스트정", class_no="114", atc_code="J01FA10")
    assert r.label == "항생제"


def test_real_api_row_shape():
    # 식약처 허가 상세정보 응답 그대로의 모양 (try_mfds 결과)
    r = DrugRecord(
        "지스로맥스정250밀리그람(아지트로마이신수화물)",
        ingredient="[M250781]아지트로마이신수화물",
        edi_code="648900880",
        atc_code="J01FA10",
    )
    idx = DrugIndex(
        [r, DrugRecord("지스로맥스건조시럽(아지트로마이신수화물)", edi_code="648900871,648900872", atc_code="J01FA10")]
    )
    assert r.parsed.stem == "지스로맥스" and r.parsed.strength == "250mg"
    assert find_by_insurance_code(idx, "648900872") == Efficacy("항생제", "insurance_code", "code")
    assert find_by_name(idx, "지스로맥스정250mg", unit="정").efficacy == Efficacy("항생제", "name_lookup", "exact")
    # 성분 앞의 [M250781] 코드는 떼고 비교한다
    assert find_by_name(idx, "다른이름정(아지트로마이신)").efficacy is not None


def test_load_records_api_columns(tmp_path):
    path = tmp_path / "drugs.csv"
    path.write_text(
        "ITEM_NAME,MAIN_ITEM_INGR,EDI_CODE,CHART,ATC_CODE\n"
        "지스로맥스정250밀리그람(아지트로마이신수화물),[M250781]아지트로마이신수화물,"
        "648900880,분홍색 장방형 필름코팅정,J01FA10\n",
        encoding="utf-8-sig",
    )
    (record,) = load_records(path)
    assert record.label == "항생제" and record.edi_code == "648900880"


def test_load_records_multiline_field(tmp_path):
    # 성상 칸 안에 줄바꿈이 있어도 한 품목으로 읽는다 (실제 허가정보에 있음)
    path = tmp_path / "drugs.csv"
    path.write_text(
        "ITEM_NAME,CHART,ATC_CODE\n"
        '대한멸균증류수(주사용수),"무색투명한 액을 충진한\n플라스틱제 용기",V07AB\n'
        "시네츄라시럽,갈색,R05\n",
        encoding="utf-8-sig",
    )
    records = load_records(path)
    assert [r.item_name for r in records] == ["대한멸균증류수(주사용수)", "시네츄라시럽"]


def test_hexamedine_real_row():
    idx = DrugIndex([DrugRecord("헥사메딘액0.12%(클로르헥시딘글루콘산염액)", atc_code="R02AA05")])
    r = find_by_name(idx, "헥사메딘액0.12%", unit="mL", efficacy_text="목 안을 소독하는 가글액입니다.")
    assert r.efficacy == Efficacy("인후소독제", "name_lookup", "exact")


def test_unknown_atc_reason_names_the_code():
    idx = DrugIndex([DrugRecord("모르는약정", atc_code="Z99XX01")])
    r = find_by_name(idx, "모르는약정")
    assert r.efficacy is None and "Z99XX01" in r.reason


def test_nested_bracket_permit_names_are_found_by_brand():
    # 허가 품목명이 겹친 괄호여도 처방 이름 '오구멘틴정'으로 정(알약) 품목을 찾는다 (실제 허가정보)
    drug_lookup.get_drug_index.cache_clear()
    if not drug_lookup.DRUG_DATA_PATH.exists():
        pytest.skip("허가정보 파일이 없어요.")
    try:
        idx = drug_lookup.get_drug_index()
        assert not [stem for stem in idx.by_stem if "(" in stem or ")" in stem]
        assert efficacy_for({"name": "오구멘틴정"}, idx) == Efficacy("항생제", "name_lookup", "class_agree")
    finally:
        drug_lookup.get_drug_index.cache_clear()


@pytest.fixture(scope="module")
def permit_index():
    index = drug_lookup.get_drug_index()
    assert index is not None
    return index


@pytest.mark.parametrize(
    ("name", "label"),
    [
        ("오논드라이시럽(프란루카스트수화물)/1g", "기관지·천식약"),
        ("뮤코펙트시럽(암브록솔염산염)/100(1)mL/병", "가래약(거담제)"),
    ],
)
def test_other_oral_form_is_found_by_printed_ingredient(permit_index, name, label):
    """51: 상표가 같은 품목이 다른 제형(오논캡슐·뮤코펙트정)뿐이면 이름 괄호와 같은 성분의 먹는 약으로 찾는다."""
    found = find_by_name(permit_index, name).efficacy
    assert found and (found.label, found.match) == (label, "other_form")


def test_other_form_label_is_not_stated_in_guide_card():
    """다른 제형으로 찾은 분류는 추정이라 배지에만 쓴다. 카드 첫 줄로 단정하지 않는다."""
    from app.services.drug_lookup import efficacy_for, get_drug_index
    from app.services.guide.llm_answer_fixes import _drug_type_sentence

    med = {"name": "프래빅스시럽(클로피도그렐황산수소염)", "unit": None}
    badge = efficacy_for(med, get_drug_index())
    assert badge and (badge.label, badge.match) == ("항혈소판제", "other_form")
    assert _drug_type_sentence(med) is None


@pytest.mark.parametrize(
    ("name", "unit"),
    [
        ("뮤코펙트시럽", None),  # 성분이 적혀 있지 않다
        ("뮤코펙트시럽(프란루카스트수화물)", None),  # 상표 품목의 성분과 다르다
        ("뮤코펙트시럽(암브록솔염산염)", "정"),  # 단위가 이름의 제형과 다르다
        ("뮤코펙트연고(암브록솔염산염)", None),  # 먹는 약이 아니다
    ],
)
def test_other_oral_form_is_not_guessed(permit_index, name, unit):
    assert find_by_name(permit_index, name, unit=unit).efficacy is None
