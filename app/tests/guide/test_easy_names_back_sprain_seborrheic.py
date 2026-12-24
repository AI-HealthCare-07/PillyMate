"""허리 염좌(S335)·지루 피부염(L21) 쉬운 병명과 연결표 줄 — 검수 근거: docs/drug-data/references/2026-12-22_쉬운병명_추가_검수표_염좌_지루피부염_thgPwls98.md

허리 염좌는 연결표 S335 줄(5441)을 먼저 두어, 이름으로 찾아도 글자로 찾던 염좌 문서가 빠지지 않게 했다. 팔다리용 문장
(압박·심장보다 높게·'주로 발목이나 무릎')은 이 줄에서 쓰지 않는다. 지루 피부염은 피부염 템플릿 대신 6880 원문을 받는다.
"""

import pytest

from app.services.diagnosis_code_names import easy_name_of, load_easy_names
from app.services.guide.kdca_doc_map import docs_for
from app.services.guide.kdca_home_care import docs_by_name, kdca_home_care_template, load_prefetched
from app.services.guide.service import decide_group

BATCH3 = {"S335": "허리 염좌", "L21": "지루 피부염"}
AGES = (1, 3, 5, 8, 15)
LIMB_WORDS = ("압박하는", "심장보다", "주로 발목이나 무릎")
PF = load_prefetched()


def texts(code: str, age: int) -> list[str]:
    tpl = kdca_home_care_template({"diagnosis_extracted": code}, age * 12, PF) or {}
    return [i["text"] for s in tpl.get("sections", []) for i in s["items"]]


def test_batch3_names_are_in_the_table():
    table = load_easy_names()
    assert {code: table.get(code) for code in BATCH3} == BATCH3


@pytest.mark.parametrize("age", AGES)
def test_back_sprain_gets_sprain_doc_by_code_and_name(age):
    assert [(d.code, d.sn) for d in docs_for(["S335"], age)] == [("S335", 5441)]
    assert [(d.code, d.sn) for d in docs_by_name("허리 염좌", age, False, PF)] == [("S335", 5441)]
    assert [d.sn for d in docs_by_name("허리 염좌, 열", age, False, PF)] == [5441, 6951]


@pytest.mark.parametrize("age", AGES)
@pytest.mark.parametrize("name", ["요추 염좌", "급성 허리 염좌", "허리 염좌"])
def test_back_sprain_words_pick_back_row(name, age):
    assert [(d.code, d.sn) for d in docs_by_name(name, age, False, PF)] == [("S335", 5441)]


@pytest.mark.parametrize("age", AGES)
@pytest.mark.parametrize("name", ["허리 염좌, 발목 염좌", "발목 염좌, 허리 염좌", "급성 허리 염좌, 발목 염좌"])
def test_back_and_ankle_sprain_keeps_limb_sentences(name, age):
    assert [(d.code, d.sn) for d in docs_by_name(name, age, False, PF)] == [("S934", 5441)]


@pytest.mark.parametrize("age", AGES)
@pytest.mark.parametrize("name", ["발목 염좌", "염좌", "요추 염좌, 급성 손목 염좌", "허리와 무릎의 염좌"])
def test_sprain_text_keeps_default_row(name, age):
    assert [(d.code, d.sn) for d in docs_by_name(name, age, False, PF)] == [("S934", 5441)]


@pytest.mark.parametrize("age", AGES)
def test_back_sprain_row_reads_words_not_letters(age):
    # '발열'의 '발'은 '발 염좌'(S936)가 아니고, 부정한 '허리'는 허리 줄을 고르지 않는다 (PR 전 diff 검토)
    assert [(d.code, d.sn) for d in docs_by_name("허리 염좌, 발열", age, False, PF)] == [("S335", 5441), ("R50", 6951)]
    assert [(d.code, d.sn) for d in docs_by_name("허리 염좌 아님, 염좌", age, False, PF)] == [("S934", 5441)]
    assert [(d.code, d.sn) for d in docs_by_name("허리 염좌, 발 염좌", age, False, PF)] == [("S936", 5441)]


@pytest.mark.parametrize("age", AGES)
def test_wider_sprain_row_keeps_first_position(age):
    docs = docs_by_name("허리 염좌, 열, 발목 염좌", age, False, PF)
    assert [d.sn for d in docs] == [5441, 6951]
    assert docs[0].code == "S934"


@pytest.mark.parametrize("age", AGES)
def test_back_sprain_row_skips_limb_sentences(age):
    back = texts("S335", age)
    assert len(back) == 5  # 안정기간·얼음 직접 닿지 않게·온열치료 하지 않기·재활·얼음찜질 (PR 전 diff 검토)
    assert any("안정기간" in t for t in back)
    by_name = kdca_home_care_template({"diagnosis_user_input": "허리 염좌"}, age * 12, PF) or {}
    assert [i["text"] for s in by_name.get("sections", []) for i in s["items"]] == back
    assert not any(w in t for t in back for w in LIMB_WORDS)
    assert len(texts("S934", age)) == 8  # 발목 염좌 줄은 그대로


@pytest.mark.parametrize("code", ["S3350", "S3351"])
def test_back_sprain_children_inherit(code):
    assert easy_name_of(code) == "허리 염좌"


@pytest.mark.parametrize("code", ["S33", "S330", "S331", "S3310", "S334", "S336", "S337", "S13", "S134"])
def test_dislocation_and_other_codes_stay_blank(code):
    # 탈구·디스크 파열과 목 염좌(위험 신호 출처를 찾은 뒤로 미룸)는 이름도 문서도 없다
    assert easy_name_of(code) is None
    assert docs_for([code], 3) == []


def test_neck_sprain_text_still_finds_sprain_doc():
    # 목 염좌는 이름을 미뤘다. 글로 적으면 지금처럼 글자로 5441(발목 줄)을 찾는다
    assert [(d.code, d.sn) for d in docs_by_name("목 염좌", 3, False, PF)] == [("S934", 5441)]


@pytest.mark.parametrize("age", AGES)
def test_seborrheic_code_with_easy_name_keeps_kdca_doc(age):
    # 이름이 붙어도(④ 쉬운 병명 단계) 피부염 템플릿을 고르지 않고 6880 원문을 받는다
    assert decide_group({"diagnosis_extracted": "L21"}).groups == []
    assert [d.sn for d in docs_for(["L21"], age)] == [6880]
    seb = texts("L21", age)
    assert len(seb) == 3
    assert not any("치료는 환자의" in t or "억지로 벗겨내는" in t for t in seb)


@pytest.mark.parametrize("code", ["L210", "L211", "L218", "L219"])
def test_seborrheic_children_inherit(code):
    assert easy_name_of(code) == "지루 피부염"
