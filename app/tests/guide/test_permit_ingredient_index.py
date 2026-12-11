"""허가정보 CSV로 처방 약의 성분 찾기 — app/services/guide/permit_ingredient_index.py"""

import pytest

from app.services.guide import permit_ingredient_index as pii
from app.services.guide.permit_ingredient_index import (
    PermitIngredientIndex,
    PermitItem,
    ingredient_set,
    representative_item,
)


@pytest.mark.parametrize(
    ("main_item_ingr", "expected"),
    [
        ("[M245961]클래리트로마이신제피과립", {"클래리트로마이신"}),  # 원료 모양은 같은 성분
        ("[M256483]클래리트로마이신제피과립(42%)", {"클래리트로마이신"}),
        ("[M085725]클래리스로마이신", {"클래리트로마이신"}),  # 다른 한글 표기
        ("[M222859]세파클러수화물", {"세파클러"}),  # 염·수화물은 같은 성분
        ("[M051285]염산세티리진", {"세티리진"}),
        ("[M020145]황산토브라마이신", {"토브라마이신"}),
        ("[M1]인산오셀타미비르", {"오셀타미비르"}),
        ("[M1]모메타손푸로에이트일수화물", {"모메타손푸로에이트"}),
        ("[M281939]아세트아미노펜(미분화)", {"아세트아미노펜"}),
        ("[M223098]아목시실린수화물|[M248503]묽은클라불란산칼륨", {"아목시실린", "클라불란산"}),
        ("[M096290]아목시실린ㆍ클라불란산칼륨(4:1)", {"아목시실린", "클라불란산"}),  # 한 칸의 복합 성분
    ],
)
def test_same_ingredient_written_differently(main_item_ingr, expected):
    assert ingredient_set(main_item_ingr) == frozenset(expected)


@pytest.mark.parametrize(
    ("a", "b"),
    [
        ("[M084591]낙산히드로코르티손", "[M040818]히드로코르티손"),  # 에스테르는 다른 성분
        ("[M1]히드로코르티손부티레이트", "[M040818]히드로코르티손"),
        ("[M244596]레보세티리진염산염", "[M222857]세티리진염산염"),
        ("[M092184]아세브로필린(아세필린산암브록솔)", "[M233843]암브록솔염산염"),
    ],
)
def test_different_ingredients_stay_different(a, b):
    assert ingredient_set(a) != ingredient_set(b)


def _item(seq, name, ingr, edi=()):
    return PermitItem(seq, name, ingredient_set(ingr), tuple(edi))


@pytest.fixture
def index():
    return PermitIngredientIndex(
        [
            _item("1", "세토펜현탁액(아세트아미노펜)", "[M040353]아세트아미노펜", ["649806731"]),
            _item("2", "소론도정(프레드니솔론)", "[M1]프레드니솔론"),
            _item("3", "대원돔페리돈현탁액", "[M2]돔페리돈"),
            _item("4", "한미돔페리돈현탁액", "[M2]돔페리돈"),
            _item("5", "복합써스펜좌약", "[M040353]아세트아미노펜|[M223015]DL-메티오닌"),
            _item("6", "코푸시럽", "[M3]디히드로코데인타르타르산염|[M4]클로르페니라민말레산염"),
            _item("7", "코푸시럽", "[M3]디히드로코데인타르타르산염"),  # 같은 이름, 다른 성분
            _item("8", "몬테루카스트츄정(몬테루카스트나트륨)", "[M5]몬테루카스트나트륨"),
            _item("9", "씨잘정5밀리그램(레보세티리진염산염)", "[M244596]레보세티리진염산염"),
            _item("10", "씨잘액(레보세티리진염산염)", "[M244596]레보세티리진염산염"),
            _item("11", "같은상표정", "[M6]성분가"),
            _item("12", "같은상표액", "[M7]성분나"),
        ]
    )


def test_finds_by_insurance_code_first(index):
    ingredients, _, how = index.lookup({"name": "아무 이름", "insurance_code": "649806731"})
    assert (ingredients, how) == (frozenset({"아세트아미노펜"}), "code")


def test_picked_product_comes_first(index):
    """S-04에서 보호자가 고른 제품(item_seq)이 있으면 이름·보험코드보다 먼저 쓴다."""
    med = {"name": "우리아이해열시럽", "insurance_code": "649806731", "item_seq": "3"}
    ingredients, items, how = index.lookup(med)
    assert (ingredients, [it.item_seq for it in items], how) == (frozenset({"돔페리돈"}), ["3"], "seq")


def test_unknown_item_seq_falls_back_to_name(index):
    """색인에 없는 번호면 예전처럼 이름으로 찾는다."""
    ingredients, _, how = index.lookup({"name": "소론도정", "item_seq": "999"})
    assert (ingredients, how) == (frozenset({"프레드니솔론"}), "name")


def test_finds_by_exact_name_with_unit_words(index):
    ingredients, _, how = index.lookup({"name": "소론도정5밀리그램(프레드니솔론)/1정"})
    assert (ingredients, how) == (frozenset({"프레드니솔론"}), "name")


def test_uses_ingredient_written_in_brackets(index):
    ingredients, _, how = index.lookup({"name": "싱귤레어츄정5밀리그램(몬테루카스트나트륨)/1정"})
    assert (ingredients, how) == (frozenset({"몬테루카스트"}), "bracket")


def test_ignores_bracket_text_that_is_not_a_known_ingredient(index):
    assert index.ingredients_for({"name": "세티리진시럽1mg/mL(내복)/100(1)mL/병"}) is None
    assert index.ingredients_for({"name": "비오플250산(사카로아이세스보울라디)"}) is None  # OCR 오타


def test_finds_product_with_company_prefix(index):
    ingredients, items, how = index.lookup({"name": "돔페리돈현탁액"})
    assert (ingredients, how) == (frozenset({"돔페리돈"}), "contains")
    assert len(items) == 2


def test_combination_prefix_is_not_the_same_drug(index):
    """'써스펜좌약'을 '복합써스펜좌약'(아세트아미노펜+메티오닌)으로 보면 안 된다."""
    assert index.ingredients_for({"name": "써스펜좌약125mg"}) is None


def test_candidates_with_different_ingredients_give_none(index):
    assert index.ingredients_for({"name": "코푸시럽(내복)/100(1)mL/병"}) is None


def test_missing_csv_gives_empty_index(tmp_path, monkeypatch):
    monkeypatch.setattr(pii, "DRUG_DATA_PATH", tmp_path / "없음.csv")
    pii.default_permit_index.cache_clear()
    try:
        assert len(pii.default_permit_index()) == 0
    finally:
        pii.default_permit_index.cache_clear()


def test_finds_by_brand_stem_when_name_is_not_registered(index):
    """허가 데이터에 '씨잘시럽'은 없고 씨잘정·씨잘액만 있다. 상표 '씨잘'의 성분이 모두 같으니 그 성분."""
    ingredients, items, how = index.lookup({"name": "씨잘시럽"})
    assert (ingredients, how) == (frozenset({"레보세티리진"}), "stem")
    assert {it.item_seq for it in items} == {"9", "10"}


def test_brand_stem_with_different_ingredients_gives_none(index):
    assert index.ingredients_for({"name": "같은상표시럽"}) is None


def test_representative_prefers_same_form_family():
    from app.services.guide.permit_ingredient_index import representative_item

    tablet = _item("9", "씨잘정5밀리그램(레보세티리진염산염)", "[M244596]레보세티리진염산염")
    liquid = _item("10", "씨잘액(레보세티리진염산염)", "[M244596]레보세티리진염산염")
    other = _item("13", "다른회사레보세티리진시럽", "[M244596]레보세티리진염산염")
    picked = representative_item([tablet, other, liquid], tablet.ingredients, "씨잘시럽")
    assert picked.item_seq == "10"  # 같은 상표 + 같은 물약 묶음이 다른 회사 시럽보다 먼저


# ------------------------------------------------------------------ 이름으로 찾을 때 함량 (P2, 2026-12-08)
# 규칙: 이름과 허가 품목명에 모두 함량이 있으면 정확히 같아야 같은 제품. 한쪽에만 있으면 부딪치지 않는 후보가 하나일 때만.

FEXOFENADINE = "[M1]펙소페나딘염산염"


@pytest.fixture
def strength_index():
    return PermitIngredientIndex(
        [
            _item("199801016", "알레그라정120밀리그람(펙소페나딘염산염)", FEXOFENADINE),
            _item("200001279", "알레그라정180밀리그람(펙소페나딘염산염)", FEXOFENADINE),
            _item("200100865", "알레그라정30밀리그람(펙소페나딘염산염)", FEXOFENADINE),
            _item("200109567", "크라비트점안액(레보플록사신 수화물)", "[M2]레보플록사신수화물"),
            _item("201704746", "크라비트점안액1.5%(레보플록사신수화물)", "[M2]레보플록사신수화물"),
            _item(
                "200001684", "오구멘틴듀오시럽228mg/5ml(아목시실린`클라불란산칼륨)", "[M3]아목시실린|[M4]클라불란산칼륨"
            ),
            _item("199602982", "소론도정(프레드니솔론)", "[M5]프레드니솔론"),
        ]
    )


def _seqs_how(index, name):
    _, items, how = index.lookup({"name": name})
    return [it.item_seq for it in items], how


def test_name_lookup_keeps_same_strength(strength_index):
    """15번 알레그라 약봉투: 30mg 이름이 120mg 품목으로 연결돼 나이 기준이 '12세 미만'으로 나갔다."""
    assert _seqs_how(strength_index, "알레그라정30밀리그람") == (["200100865"], "name")
    assert _seqs_how(strength_index, "알레그라정30mg") == (["200100865"], "name")
    assert _seqs_how(strength_index, "알레그라정120밀리그램") == (["199801016"], "name")  # 램/람 차이


@pytest.mark.parametrize("name", ["알레그라정60밀리그람", "알레그라정"])
def test_unknown_strength_is_not_same_product(strength_index, name):
    ingredients, items, how = strength_index.lookup({"name": name})
    assert how == "name_strength_unknown"
    assert ingredients == frozenset({"펙소페나딘"})
    assert len(items) == 3


def test_strengthless_name_picks_strengthless_item(strength_index):
    assert _seqs_how(strength_index, "크라비트점안액") == (["200109567"], "name")


def test_single_candidate_with_different_strength_is_not_same_product(strength_index):
    assert _seqs_how(strength_index, "오구멘틴듀오시럽400mg")[1] == "name_strength_unknown"


def test_one_sided_strength_with_single_candidate_is_same_product(strength_index):
    assert _seqs_how(strength_index, "오구멘틴듀오시럽") == (["200001684"], "name")
    assert _seqs_how(strength_index, "소론도정5mg") == (["199602982"], "name")


def test_conflicting_strength_is_dropped_before_one_sided_match(strength_index):
    assert _seqs_how(strength_index, "크라비트점안액0.5%") == (["200109567"], "name")


def test_representative_prefers_same_strength(strength_index):
    items = [strength_index.by_seq[s] for s in ("199801016", "200001279", "200100865")]
    picked = representative_item(items, items[0].ingredients, "알레그라정30밀리그람")
    assert picked.item_seq == "200100865"


def test_strength_inside_brackets_is_not_read():
    """'(4:1)'·'(수출명 : …200mg)'처럼 괄호 속 숫자는 함량이 아니다."""
    assert pii.name_strength("아목크라네오시럽(아목시실린-클라불란산칼륨(14:1)") is None
    assert pii.name_strength("신일트리메부틴말레산염정200밀리그램(수출명 : PERASTINE200mg)") == (200.0, "mg")
    assert pii.name_strength("오구멘틴듀오시럽228mg/5ml(아목시실린)") == (228.0, "mg")


GLUCOVANCE = "[M6]메트포르민염산염|[M7]글리벤클라미드"


@pytest.fixture
def combo_strength_index():
    return PermitIngredientIndex(
        [
            _item("1", "글루코반스정500/2.5밀리그램", GLUCOVANCE),
            _item("2", "글루코반스정500/5밀리그램", GLUCOVANCE),
        ]
    )


def test_combination_strength_reads_every_value():
    """복합제 함량 '500/2.5'의 '/'를 포장 규격으로 보고 자르면 함량을 못 읽어 500/5mg 품목과 같은 제품이 됐다."""
    assert pii.name_strength("글루코반스정500/2.5밀리그램") == ((500.0, 2.5), "mg")
    assert pii.name_strength("심비코트터부헬러160/4.5마이크로그램") == ((160.0, 4.5), "mcg")
    assert pii.name_key("글루코반스정500/2.5밀리그램") == pii.name_key("글루코반스정") == "글루코반스정"


def test_combination_strength_picks_same_product(combo_strength_index):
    assert _seqs_how(combo_strength_index, "글루코반스정500/5밀리그램") == (["2"], "name")
    assert _seqs_how(combo_strength_index, "글루코반스정500/2.5mg") == (["1"], "name")
    # 함량 없이 적은 이름은 어느 함량인지 정할 수 없다 (알레그라정과 같음)
    assert _seqs_how(combo_strength_index, "글루코반스정")[1] == "name_strength_unknown"


SYMBICORT = "[M1]부데소니드(미분화)|[M2]포르모테롤푸마르산염수화물"
FOSTER = "[M3]베클로메타손디프로피오네이트|[M4]포르모테롤푸마르산염수화물"


@pytest.fixture
def inhaler_index():
    return PermitIngredientIndex(
        [
            _item("1", "심비코트터부헬러80/4.5마이크로그램", SYMBICORT),
            _item("2", "심비코트터부헬러160/4.5마이크로그램", SYMBICORT),
            _item("3", "심비코트터부헬러320/9마이크로그램", SYMBICORT),
            _item("4", "포스터100/6에이치에프에이", FOSTER),
            _item("5", "포스터200/6에이치에프에이흡입제", FOSTER),
        ]
    )


@pytest.mark.parametrize(
    ("name", "seqs"),
    [
        ("심비코트터부헬러160/4.5", ["2"]),
        ("심비코트터부헬러320/9", ["3"]),
        ("포스터100/6에이치에프에이흡입제", ["4"]),
        ("포스터200/6에이치에프에이", ["5"]),
    ],
)
def test_unitless_combination_inhaler_is_same_product(inhaler_index, name, seqs):
    """단위를 뺀 흡입제 이름은 함량 숫자까지 같은 품목만 같은 제품이다. 다른 함량 품목은 섞이지 않는다."""
    assert _seqs_how(inhaler_index, name) == (seqs, "name")


def test_unitless_combination_with_two_items_is_not_same_product():
    """함량 숫자까지 같은 품목이 둘이면 어느 제품인지 정할 수 없다."""
    index = PermitIngredientIndex(
        [
            _item("1", "포스터100/6에이치에프에이", FOSTER),
            _item("2", "포스터100/6에이치에프에이흡입제", FOSTER),
        ]
    )
    assert _seqs_how(index, "포스터100/6")[1] == "name_strength_unknown"


def test_representative_checks_form_before_strength():
    """함량은 제형 다음에 본다. 귀약 '타리비드이용액0.3%'에 함량만 같은 점안액을 고르지 않는다 (P2 측정 rx_14)."""
    ear = _item("1", "에펙신이용액(오플록사신)", "[M9]오플록사신")
    eye = _item("2", "오로신점안액0.3%(오플록사신)", "[M9]오플록사신")
    assert representative_item([eye, ear], ear.ingredients, "타리비드이용액0.3%").item_seq == "1"


# 상표 속 숫자('-4'·'8시간')는 함량이 아니다. 함량은 단위가 붙은 첫 숫자만 읽는다 (Task 4 리뷰)
@pytest.mark.parametrize(
    ("name", "strength"),
    [
        ("비유피-4정20밀리그램(프로피베린염산염)", (20.0, "mg")),
        ("타세놀8시간이알서방정650mg", (650.0, "mg")),
        ("타이레놀정500", None),  # 단위가 없으면 함량을 모른다
        ("타이레놀정1,000mg", (1000.0, "mg")),  # 천 단위 쉼표 (재리뷰)
        ("파인주사5,000IU/mL(헤파린나트륨)", (5000.0, "iu")),
    ],
)
def test_name_strength_needs_unit(name, strength):
    assert pii.name_strength(name) == strength


@pytest.fixture
def brand_digit_index():
    return PermitIngredientIndex(
        [
            _item("21", "비유피-4정10밀리그램(프로피베린염산염)", "[M21]프로피베린염산염"),
            _item("22", "비유피-4정20밀리그램(프로피베린염산염)", "[M21]프로피베린염산염"),
            _item("31", "타세놀8시간이알서방정(아세트아미노펜)", "[M040353]아세트아미노펜"),
            _item("32", "타세놀8시간이알서방정325밀리그램(아세트아미노펜)", "[M040353]아세트아미노펜"),
            _item("41", "타이레놀정500밀리그람(아세트아미노펜)", "[M040353]아세트아미노펜"),
            _item("42", "타이레놀정160밀리그람(아세트아미노펜)", "[M040353]아세트아미노펜"),
            _item("51", "판콜에이내복액", "[M51]성분판콜"),
            _item("52", "판콜에이내복액(Pancold A Oral Liquid 30mL)(수출용)", "[M51]성분판콜"),
        ]
    )


def test_brand_digit_is_not_strength(brand_digit_index):
    assert _seqs_how(brand_digit_index, "비유피-4정20밀리그램") == (["22"], "name")
    assert _seqs_how(brand_digit_index, "타세놀8시간이알서방정650mg") == (["31"], "name")  # 325mg는 부딪쳐 빠진다


def test_unitless_number_is_not_same_product(brand_digit_index):
    """'타이레놀정500'은 함량을 모른다. name_key가 단위 없는 숫자를 남겨 이름으로도 못 찾는다 → 같은 제품 아님."""
    how = _seqs_how(brand_digit_index, "타이레놀정500")[1]
    assert how == "none"
    assert not pii.is_same_product_lookup({}, how)


def test_export_item_is_not_counted_as_candidate(brand_digit_index):
    """국내용·수출용 두 품목이면 수출용은 후보로 세지 않는다 (판콜에이내복액, 사용자 결정 (나))."""
    assert _seqs_how(brand_digit_index, "판콜에이내복액30ml") == (["51"], "name")


def test_comma_numbers_keep_their_value():
    """'1,000IU'를 쉼표 뒤 '000IU'로 읽어 0이 되면 1,000IU와 5,000IU가 같은 함량이 됐다 (Task 4 재리뷰)."""
    assert not pii.same_strength("파인주사1,000IU/mL(헤파린나트륨)", "파인주사5,000IU/mL(헤파린나트륨)")


def test_strengthless_name_picks_domestic_item(brand_digit_index):
    """함량이 같은 단계에서도 수출용은 빼서, 국내 품목이 대표가 된다 (판콜에이내복액, 재리뷰)."""
    assert _seqs_how(brand_digit_index, "판콜에이내복액") == (["51"], "name")
