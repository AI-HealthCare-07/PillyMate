"""PR #166 추가 리뷰(JR1121-oss, 0fcb54e) 회귀 테스트. DB·외부 API 없음.

1 성분 이름과 약물 계열('HIV 프로테아제 억제제')  2 다른 약의 조건을 빌려 오지 않기 (공통 머리말만 붙이기)
3 괄호 속 성분은 원문에 실제로 걸린 성분  4 띄어 쓴 병 이름 ('신장 질환' ≠ '간 질환')  5 '신장애인' → '신장 기능 이상인'
"""

import csv
from functools import cache
from typing import Any

import pytest

from app.services.guide import combination_notice as cn
from app.services.guide import final_guards as fg
from app.services.guide import sentence_guard as sg
from app.services.guide import taboo_notice as tn
from app.services.guide import unreviewed_drug_reference as udr


@cache
def _permit_texts() -> udr.PrefetchedSources:
    return udr.load_prefetched(udr.PREFETCHED_PATH)


@pytest.fixture
def permit_texts(monkeypatch: pytest.MonkeyPatch) -> None:
    """저장소에 든 허가 원문 파일(app/data/mfds_sources_prefetched.json.gz)을 쓴다.
    루트 conftest(no_prefetched_mfds_sources)는 기본으로 빈 파일로 보므로, 실제 원문으로 시험할 때는 직접 넣는다."""
    monkeypatch.setattr(udr, "default_prefetched", _permit_texts)


def _med(i: int, prefix: str) -> dict[str, Any]:
    with open("app/data/drug_permit.csv", encoding="utf-8-sig") as f:
        r = next(x for x in csv.DictReader(f) if x["ITEM_NAME"].startswith(prefix) and not x["CANCEL_DATE"])
    code = (r["EDI_CODE"] or "").split(",")[0]
    return {"medication_id": i, "name": r["ITEM_NAME"].split("(")[0], "insurance_code": code, "item_seq": r["ITEM_SEQ"]}


# ------------------------------------------------------------ 1. 성분 이름과 약물 계열
@pytest.mark.parametrize(
    ("text", "name"),
    [
        ("1) HIV 프로테아제 억제제(아타자나비어, 넬피나비어)를 투약중인 환자", "프로테아제"),
        ("1) 도파민 효능제를 투여 중인 환자", "도파민"),
        ("1) 히스타민 H2 수용체 차단제를 투여 중인 환자", "히스타민"),
    ],
)
def test_class_name_is_not_the_ingredient(text, name):
    assert cn.find(text, {name}, "ORAL") is None


@pytest.mark.parametrize(
    ("text", "name"),
    [
        ("1) HIV 프로테아제 억제제(아타자나비어, 넬피나비어)를 투약중인 환자", "아타자나비어"),
        ("1) 케토코나졸 등 강력한 CYP3A4 저해제를 투여 중인 환자", "케토코나졸"),
        ("1) MAO 억제제 또는 셀레길린을 투여 중인 환자", "셀레길린"),
        ("1) 이 약은 에르고타민 제제와 병용하지 않는다", "에르고타민"),
    ],
)
def test_real_ingredient_next_to_class_word_is_kept(text, name):
    assert cn.find(text, {name}, "ORAL") is not None


def test_digestive_enzyme_and_ppi_are_not_paired(permit_texts):
    ppi = _med(1, "란시드캡슐30밀리그램")
    assert "프로테아제 억제제" in tn.full_contraindication(ppi)  # 원문이 있어야 '알림 없음'이 의미가 있다
    assert cn.combinations([ppi, _med(2, "베아제정")]) == {}


# ------------------------------------------------------------ 2. 다른 약의 조건을 빌려 오지 않기
FLUCONAZOLE = (
    "1) 이 약 및 다른 부형제, 다른 아졸계 약물에 과민반응의 병력이 있는 환자 "
    "3) 다음의 약을 투여받고 있는 환자: - 다회용량상호작용시험결과에 근거하여, 이 약을 1일 당 400 mg 또는 그 이상 용량을 "
    "반복 투여 받고 있는 환자에게 테르페나딘과의 병용 - QT 간격 연장 시키는 약물 및 CYP3A4에 의해 대사되는 시사프라이드, "
    "아스테미졸, 에리트로마이신, 피모짓, 퀴니딘과의 병용 - 에르고타민, 디히드로에르고타민"
)


def test_unconditional_item_does_not_borrow_sibling_condition():
    quote, ask, hit = cn.find(FLUCONAZOLE, {"에르고타민"}, "ORAL")
    assert quote == "다음의 약을 투여받고 있는 환자: 에르고타민, 디히드로에르고타민"
    assert "400" not in quote and "테르페나딘" not in quote and ask == cn.ASK and hit == ("에르고타민",)


def test_conditional_item_keeps_its_own_condition():
    quote, ask, _ = cn.find(FLUCONAZOLE, {"테르페나딘"}, "ORAL")
    assert "400 mg 또는 그 이상" in quote and ask == cn.ASK_CONDITION
    quote, ask, _ = cn.find(FLUCONAZOLE, {"퀴니딘"}, "ORAL")
    assert "400" not in quote and ask == cn.ASK


def test_condition_in_common_header_is_kept_for_every_line():
    # 머리말에 든 조건은 아래 줄 모두에 걸린다: 빠뜨려 무조건 금기로 바꾸지 않는다
    text = "1) 이 약을 1일 400 mg 이상 투여받는 환자에서 다음의 약을 투여받고 있는 환자: - 테르페나딘 - 에르고타민"
    quote, ask, _ = cn.find(text, {"에르고타민"}, "ORAL")
    assert "400 mg 이상" in quote and ask == cn.ASK_CONDITION


def test_fluconazole_with_ergotamine_product_end_to_end(permit_texts):
    out = cn.combinations([_med(1, "원플루캡슐"), _med(2, "크래밍정")])
    assert {mid: taboo for mid, (_, taboo) in out.items()} == {1: True, 2: True}
    for said, _ in out.values():
        assert "400" not in said[0] and "적힌 조건" not in said[0]
    assert "크래밍정(에르고타민)" in out[1][0][0]  # ③ 걸린 성분 (예전: 이름이 가장 짧은 '카페인')


# ------------------------------------------------------------ 3. 괄호 속 성분
def test_label_uses_matched_ingredient():
    assert cn._label({"name": "베아제정"}, ("프로테아제",), hit=True) == "베아제정(프로테아제)"
    assert cn._label({"name": "베아제정"}, ("프로테아제", "디아스타제"), hit=True) == "베아제정(디아스타제·프로테아제)"
    # 자기 약 이름 쪽은 예전처럼 하나, 염을 뗀 이름과 붙은 이름은 짧은 쪽
    assert cn._label({"name": "이트코나정"}, {"이트라코나졸", "이트라코나졸고체분산체"}) == "이트코나정(이트라코나졸)"
    assert cn._label({"name": "명인피모짓정"}, ("피모짓",), hit=True) == "명인피모짓정"


def test_matched_names_returns_every_hit_component():
    quote = "다음의 약을 투여받고 있는 환자: 에르고타민, 카페인"
    assert cn.matched_names(quote, {"에르고타민", "카페인", "벨라돈나"}) == ("에르고타민", "카페인")


# ------------------------------------------------------------ 4. 띄어 쓴 병 이름
@pytest.mark.parametrize(
    ("patient", "text", "expected"),
    [
        ("간 질환", "신장 질환이 있으므로 주의해요.", "신장 질환이 있으면 주의해요."),
        ("신장 질환이 있음", "장 질환이 있으므로 주의해요.", "장 질환이 있으면 주의해요."),
        ("신장 기능 장애", "간 기능 장애가 있으므로 주의해요.", "간 기능 장애가 있으면 주의해요."),
        ("심장 질환", "심장 질환 및 신장 질환이 있으므로 주의해요.", "심장 질환 및 신장 질환이 있으면 주의해요."),
        # 등록된 병은 띄어쓰기·꾸밈말이 달라도 그대로
        ("간 질환", "간 질환이 있으므로 주의해요.", "간 질환이 있으므로 주의해요."),
        ("신장질환", "신장 질환이 있으므로 주의해요.", "신장 질환이 있으므로 주의해요."),
        ("신장 질환", "만성 신장 질환이 있으므로 주의해요.", "만성 신장 질환이 있으므로 주의해요."),
        ("신장 질환", "특히 신장 질환이 있으므로 주의해요.", "특히 신장 질환이 있으므로 주의해요."),
        ("천식", "아이는 천식이 있으므로 주의해요.", "아이는 천식이 있으므로 주의해요."),
        ("천식", "중증 천식이 있으므로 주의해요.", "중증 천식이 있으므로 주의해요."),
        ("유당불내증", "유당 불내증이 있으므로 주의해요.", "유당 불내증이 있으므로 주의해요."),
    ],
)
def test_spaced_disease_name_is_compared_whole(patient, text, expected):
    assert sg.as_condition(text, patient) == expected


# ------------------------------------------------------------ 5. '…이다' 꼴 붙여 쓰기
@pytest.mark.parametrize(
    ("before", "after"),
    [
        ("신장애인 경우 주의해요", "신장 기능 이상인 경우 주의해요"),
        ("신장애일 때 줄여요", "신장 기능 이상일 때 줄여요"),
        ("중증 신장애로 약을 줄여요", "심한 신장 기능 이상으로 약을 줄여요"),
        ("쇽에도 주의", "쇼크에도 주의"),
        ("병용금기", "함께 사용 금기"),
    ],
)
def test_copula_after_plain_term_is_attached(before, after):
    assert fg.gloss(before) == after


# ------------------------------------------------------------ 4-1. 지금 있는 병이 아닌 메모
@pytest.mark.parametrize(
    ("patient", "text", "expected"),
    [
        ("신장 질환 없음", "신장 질환이 있으므로 주의해요.", "신장 질환이 있으면 주의해요."),
        ("천식 의심", "천식이 있으므로 주의해요.", "천식이 있으면 주의해요."),
        ("가족이 천식", "천식이 있으므로 주의해요.", "천식이 있으면 주의해요."),
        ("과거 천식 병력", "천식이 있으므로 주의해요.", "천식이 있으면 주의해요."),
        ("천식이 아님", "천식이 있으므로 주의해요.", "천식이 있으면 주의해요."),
        # 토막마다 본다: 있는 병은 그대로, 없다고 적은 병만 조건으로
        ("기저질환: 천식, 신장 질환 없음", "천식이 있으므로 주의해요.", "천식이 있으므로 주의해요."),
        ("기저질환: 천식, 신장 질환 없음", "신장 질환이 있으므로 주의해요.", "신장 질환이 있으면 주의해요."),
    ],
)
def test_memo_that_is_not_current_disease(patient, text, expected):
    assert sg.as_condition(text, patient) == expected


# ------------------------------------------------------------ 2-1. 목록 안의 작은 머리말
NESTED = "3) 다음의 약을 투여받고 있는 환자: - 1일 400 mg 이상 투여 시: - 테르페나딘 - 에르고타민"


@pytest.mark.parametrize("name", ["테르페나딘", "에르고타민"])
def test_sub_header_condition_is_kept(name):
    quote, ask, _ = cn.find(NESTED, {name}, "ORAL")
    assert "400 mg 이상" in quote and ask == cn.ASK_CONDITION


def test_header_of_another_item_is_not_borrowed():
    text = "3) 이 약을 1일 400 mg 이상 투여받는 환자에서 다음의 약을 투여받고 있는 환자: - 테르페나딘 4) 에르고타민을 투여받고 있는 환자"
    quote, ask, _ = cn.find(text, {"에르고타민"}, "ORAL")
    assert "400" not in quote and ask == cn.ASK


# ------------------------------------------------------------ 6. '쇽크' (허가 원문 표기)
@pytest.mark.parametrize(
    ("before", "after"),
    [
        ("쇽크", "쇼크"),
        ("쇽", "쇼크"),
        ("쇼크", "쇼크"),
        ("쇽크가 나타나면", "쇼크가 나타나면"),
        ("쇽크 증상", "쇼크 증상"),
        ("쇽이 나타나면", "쇼크가 나타나면"),
        ("심계항진, 쇽크(순환부전), 혈관확장", "심계항진, 쇼크(순환부전), 혈관확장"),
    ],
)
def test_shock_spelling_with_extra_k(before, after):
    # 'ㅋ'을 받침과 '크'로 두 번 적은 원문 표기: '쇽'만 바꾸면 '쇼크 크'가 됐다
    assert fg.gloss(before) == after
