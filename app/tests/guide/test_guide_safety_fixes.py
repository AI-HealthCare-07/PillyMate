"""LLM 답 뒤 코드 안전 보정 (S1~S10, 제안 36~38).

식약처 API·LLM·DB는 부르지 않는다. 약 이름이 아닌 문장 모양으로 검사한다 (특정 약 하드코딩 없음).
"""

import json
import re

import pytest

from app.services.guide import final_guards as fg
from app.services.guide import taboo_notice as tn
from app.services.guide import unreviewed_summary as us
from app.services.guide.drug_reference import DrugRefIndex, salt_free_key
from app.services.guide.easy_drug_info_fields import EasyDrugInfo
from app.services.guide.llm_answer_fixes import side_effect_frequency
from app.services.guide.permit_document_sections import PermitDocument
from app.services.guide.permit_ingredient_index import PermitIngredientIndex, PermitItem, ingredient_set
from app.services.guide.rx_tips import guard as rx_guard
from app.services.guide.unreviewed_drug_reference import UNREVIEWED_HEADER, UnreviewedSources

SHOCK_STOP = (
    "1) 쇼크(청색증, 호흡곤란, 흉부불쾌감, 혈압저하 등의 쇼크 현상이 나타나는 경우) "
    "2) 경련, 흥분 등이 나타나는 경우 3) 과민증상(발진 등)이 나타나는 경우 4) 재생불량성빈혈, 무과립구증이 나타나는 경우"
)


# ------------------------------------------------------------ 제안 37: 번호 금기 나누기
def test_paren_numbered_taboo_is_split_into_items():
    field = "다음 환자에는 투여하지 말 것: (1) 소화성궤양 환자 (2) 중증의 혈액이상 환자 (3) 이 약의 성분에 과민증이 있는 환자"
    items = [i["text"] for i in tn.split_items(field)]
    assert items == ["소화성궤양 환자", "중증의 혈액이상 환자", "이 약의 성분에 과민증이 있는 환자"]


def test_circled_numbers_and_header_only_items():
    items = [i["text"] for i in tn.split_items("다음 환자에는 투여하지 말 것: ① 천식 환자 ② 신부전 환자")]
    assert items == ["천식 환자", "신부전 환자"]  # 머리말만 남은 항목은 버린다


# ------------------------------------------------------------ 제안 36: 조건부 금기 조건 보존
def test_conditional_taboo_keeps_its_condition():
    out = tn._condition("페니실린계 항생제에 과민반응이 있는 환자(A균 박멸을 위해 B약과 병용요법시)", "정")
    assert out and "병용요법시" in out and "페니실린계" in out


def test_explanation_paren_is_not_a_condition():
    """'(…보고되었다)' 같은 이유 설명 괄호는 조건으로 붙이지 않는다."""
    out = tn._condition("뇌전증 등의 경련성 질환 환자(이 약을 투여하는 동안 드물게 경련이 보고되었다)", "정")
    assert out is None or "보고되었다" not in out


# ------------------------------------------------------------ 제안 38: 중대 반응 중단 조건
def _src(stop_signs: str, side_effects: str = "") -> UnreviewedSources:
    doc = PermitDocument(
        "9",
        "가상정",
        efficacy="가려움",
        sections={"contraindication": "투여하지 말 것: 과민증 환자", "stop_signs": stop_signs},
    )
    easy = EasyDrugInfo("9", "가상정", {"부작용": side_effects}) if side_effects else None
    return UnreviewedSources(doc=doc, easy=easy)


def test_summary_stop_field_keeps_serious_reaction_first():
    text = us.summarize(_src(SHOCK_STOP), True)
    assert "중단 조건:" in text
    stop = text.split("중단 조건:", 1)[1]
    assert "쇼크" in stop or "청색증" in stop


def test_summary_without_serious_bonus_can_drop_shock():
    """수정 전 점수(보너스 0)와 비교: 보너스가 쇼크 항목을 살린다는 것을 고정."""
    tr_on = us.summarize_trace(_src(SHOCK_STOP), True, serious_first=True)
    assert "쇼크" in tr_on.text or "청색증" in tr_on.text


def test_serious_stop_item_picks_condition_not_frequency_text():
    assert fg.serious_stop_item("1) 드물게 호흡곤란이 나타날 수 있다") is None
    item = fg.serious_stop_item(SHOCK_STOP)
    assert item and item.endswith("경우") and "혈압저하" in item


def _guide(cautions, side_effects=()):
    return {
        "medications": [
            {
                "medication_id": 1,
                "cautions": list(cautions),
                "common_side_effects": list(side_effects),
                "how_to_give": [],
            }
        ]
    }


@pytest.fixture
def stop_sections(monkeypatch):
    monkeypatch.setattr(tn, "permit_sections", lambda med, *a, **k: {"stop_signs": SHOCK_STOP})


def test_stop_slot_adds_shock_stop_sentence_for_unreviewed_drug(stop_sections):
    g = _guide(["졸릴 수 있어요."], ["청색증", "졸음"])
    fg.stop_slot(g, {1: UNREVIEWED_HEADER + " ..."}, {1: {"medication_id": 1, "route": "내복"}})
    card = g["medications"][0]
    assert card["cautions"][0].startswith("청색증") and "멈추고" in card["cautions"][0]
    assert card["common_side_effects"] == ["졸음"]  # 중단해야 할 반응을 '흔한 부작용'으로만 두지 않는다


def test_stop_slot_keeps_existing_stop_sentence(stop_sections):
    cau = ["쇼크 증상이 나타나면 바로 먹이기를 멈추고 진료받아요."]
    g = _guide(cau)
    fg.stop_slot(g, {1: UNREVIEWED_HEADER}, {1: {"medication_id": 1}})
    assert g["medications"][0]["cautions"] == cau


def test_stop_slot_skips_reviewed_reference(stop_sections):
    g = _guide(["졸릴 수 있어요."])
    fg.stop_slot(g, {1: "[출처: 검수 문서]"}, {1: {"medication_id": 1}})
    assert g["medications"][0]["cautions"] == ["졸릴 수 있어요."]


def test_stop_slot_respects_four_caution_limit(stop_sections):
    g = _guide([f"주의 {i}." for i in range(4)])
    fg.stop_slot(g, {1: UNREVIEWED_HEADER}, {1: {"medication_id": 1, "route": "외용"}})
    cau = g["medications"][0]["cautions"]
    assert len(cau) == 4 and "사용을 멈추고" in cau[0]


# ------------------------------------------------------------ S9: 건너뛰기·중복
def test_skip_guard_removes_skip_advice_for_regular_drug():
    g = _guide(["열이 내리면 먹이지 않아도 돼요. 식후에 먹여요."])
    fg.skip_guard(g, {1: {"as_needed": False}})
    assert g["medications"][0]["cautions"] == ["식후에 먹여요."]


def test_skip_guard_keeps_negated_do_not_stop_advice():
    """'끊어도 되는 약이 아니에요'·'그만 먹여도 되는 게 아니에요'는 끝까지 먹이라는 안전 안내라 지우지 않는다 (#152 리뷰)."""
    keep = [
        "증상이 나아졌다고 마음대로 끊어도 되는 약이 아니에요.",
        "열이 내렸다고 그만 먹여도 되는 게 아니에요, 끝까지 먹여요.",
        "먹일 때를 놓쳐도 건너뛰어도 안 돼요.",
        "마음대로 끊어도 안 됩니다.",
    ]
    g = _guide(list(keep))
    fg.skip_guard(g, {1: {"as_needed": False}})
    assert g["medications"][0]["cautions"] == keep


def test_skip_guard_still_removes_real_skip_advice_next_to_negated_one():
    g = _guide(
        ["열이 내리면 그만 먹여도 돼요. 마음대로 끊어도 되는 약이 아니에요.", "기침이 줄면 건너뛰어도 괜찮아요."]
    )
    fg.skip_guard(g, {1: {"as_needed": False}})
    assert g["medications"][0]["cautions"] == ["마음대로 끊어도 되는 약이 아니에요."]


def test_skip_guard_keeps_as_needed_drug():
    g = _guide(["열이 내리면 먹이지 않아도 돼요."])
    fg.skip_guard(g, {1: {"as_needed": True}})
    assert g["medications"][0]["cautions"] == ["열이 내리면 먹이지 않아도 돼요."]


# ------------------------------------------------------------ S4: 부작용 빈도
def test_side_effect_frequency_reads_rare_marker():
    ref = "흔한 부작용: 졸음, 두통. 드물게 발진"
    assert side_effect_frequency(ref, "발진") != side_effect_frequency(ref, "졸음")


# ------------------------------------------------------------ S7: 처방 횟수와 다른 팁
def test_rx_tip_guard_drops_tip_looser_than_prescribed_max():
    tips = {"classes": {"해열": [{"id": "T1"}]}, "ingredient_to_class": {}}
    guide = {
        "medications": [{"medication_id": 1, "schedule": {"times_per_day": 3}, "how_to_give": [], "cautions": []}],
        "with_this_medicine": [{"template_item_id": "T1", "text": "하루 최대 5회까지 먹일 수 있어요."}],
    }
    meds = [{"medication_id": 1, "ingredient": "아세트아미노펜", "max_daily_count": 4, "as_needed": True}]
    out = rx_guard(guide, meds, tips, lambda ing, table: ["해열"])
    assert out["with_this_medicine"] == []  # 처방 최대 4회보다 느슨한 '최대 5회' 팁은 숨긴다


def test_rx_tip_guard_keeps_tip_matching_prescription():
    tips = {"classes": {"해열": [{"id": "T1"}]}, "ingredient_to_class": {}}
    tip = {"template_item_id": "T1", "text": "하루 최대 4회까지 먹일 수 있어요."}
    guide = {"medications": [{"medication_id": 1, "how_to_give": [], "cautions": []}], "with_this_medicine": [tip]}
    meds = [{"medication_id": 1, "ingredient": "아세트아미노펜", "max_daily_count": 4, "as_needed": True}]
    assert rx_guard(guide, meds, tips, lambda ing, table: ["해열"])["with_this_medicine"] == [tip]


# ------------------------------------------------------------ S10: 염 낱말만 다른 이름
@pytest.fixture
def salt_index(tmp_path):
    docs = {
        "drugs": [
            {"key": "가상레보정염산염정", "names": [], "status": "done", "item_seq": "11", "ingredient": "가상레보"},
            {"key": "가상트리정", "names": [], "status": "done", "item_seq": "12", "ingredient": "가상트리"},
            {"key": "가상중복말레산염정", "names": [], "status": "done", "item_seq": "13"},
            {"key": "가상중복황산염정", "names": [], "status": "done", "item_seq": "14"},
        ]
    }
    p = tmp_path / "refs.json"
    p.write_text(json.dumps(docs, ensure_ascii=False), encoding="utf-8")
    permit = PermitIngredientIndex(
        [
            PermitItem("11", "가상레보정염산염정", ingredient_set("[X1]가상레보염산염"), ()),
            PermitItem("12", "가상트리정", ingredient_set("[X2]가상트리"), ()),
        ]
    )
    return DrugRefIndex(p, permit)


def test_salt_free_key_removes_salt_and_units():
    assert salt_free_key("가상염산염정10밀리그램") == salt_free_key("가상정10mg")


def test_salt_name_links_unique_doc_as_other_product(salt_index):
    d, m = salt_index.find({"medication_id": 1, "name": "가상레보정정"})
    assert d and d["key"] == "가상레보정염산염정" and m.method == "salt_name" and not m.same_product


def test_salt_name_does_not_link_ambiguous_docs(salt_index):
    d, m = salt_index.find({"medication_id": 1, "name": "가상중복정"})
    assert d is None and m.method == "none"


def test_salt_name_does_not_change_exact_match(salt_index):
    d, m = salt_index.find({"medication_id": 1, "name": "가상트리정"})
    assert d["key"] == "가상트리정" and m.method != "salt_name"


# ------------------------------------------------------------ S8: 계열 알레르기는 허가 문장으로만
from app.services.guide import allergy_class_label as acl  # noqa: E402


@pytest.fixture
def label(monkeypatch):
    items = [
        {
            "text": "세팔로스포린계 항생물질에 과민반응 환자",
            "kind": "금기",
            "field": "contraindication",
            "source": "허가 원문 9",
        },
        {"text": "페니실린계와 병용 시 세팔로스포린 과민 환자 주의", "kind": "주의", "field": "warning"},
        {"text": "천식 환자에게는 신중히 투여한다", "kind": "주의", "field": "general"},
    ]
    monkeypatch.setattr(acl, "label_items", lambda m: items)


def test_class_allergy_hits_label_sentence(label):
    assert acl.class_hit("세팔로스포린", {})["text"].startswith("세팔로스포린계")


def test_unrelated_allergy_has_no_hit(label):
    assert acl.class_hit("땅콩", {}) is None


def test_general_section_is_not_used_for_disease(label):
    """일반 주의 문장만 있는 기저질환은 연결하지 않는다 (과잉 경고 방지)."""
    assert acl.dz_hit("천식", {}) is None


# ------------------------------------------------------------ S6: 보관 조건 혼용
from app.services.guide import permit_storage as ps  # noqa: E402


def test_bag_fridge_vs_permit_no_fridge_is_conflict():
    s = ps.parse(["기밀용기, 실온(1~30℃)보관. 냉장보관하지 않는다."])
    assert ps.bag_conflict("냉장 보관", s)


def test_bag_room_vs_permit_room_is_not_conflict():
    s = ps.parse(["기밀용기, 실온(1~30℃)보관"])
    assert ps.bag_conflict("실온 보관", s) is None


# ------------------------------------------------------------ LLM 답 모양이 깨졌으면 그대로 넘긴다 (운영 재시도·fallback 유지)
from app.services.guide.llm_answer_fixes import fix_llm_answer  # noqa: E402


@pytest.mark.parametrize("raw", ["{not json", {"medications": "x"}, {"medications": [{"name": "a"}]}, None])
def test_fix_llm_answer_passes_malformed_answer_through(raw):
    child = {"birth_date": "2022-01-01"}
    rx = {"prescription_date": "2026-12-01"}
    assert fix_llm_answer(raw, child, rx, [], {}, set()) == raw


def test_reviewed_doc_sentence_is_not_quoted_as_permit_label(monkeypatch):
    """검수 문서 문장을 '식약처 허가정보'로 인용하지 않고, '꼭 알려요'(허가 '신중히 투여할 것')는 금기라고 쓰지 않는다.

    전에는 이 문장을 쓰지 않아 페니실린 알레르기 + 세파클러·세프디니르에 약사 확인이 켜지지 않았다 (소아 6차 안전 변형 S4).
    계열 짝 규칙(약 문장 없이 계열만으로 거는 것)을 더한 것이 아니라, 그 약 문서에 적힌 문장으로만 건다.
    """
    items = [{"text": "페니실린 알레르기나 알레르기 체질이면 꼭 알려요.", "kind": "주의", "source": "검수 문서 x"}]
    monkeypatch.setattr(acl, "label_items", lambda m: items)
    it = acl.class_hit("페니실린", {})
    assert it is not None and it["kind"] == "주의"
    hit, rule = acl._class_rule("페니실린", it, ["페니실린"], {})
    assert rule.caution.startswith("등록한 페니실린 알레르기와 관련된 주의가 이 약 성분 정보에 있어요")
    assert "식약처 허가정보" not in rule.caution and "금기" not in rule.caution
    assert "꼭 알려요”." in rule.caution  # 인용 끝 마침표를 겹쳐 쓰지 않는다
    assert rule.why == acl.REVIEWED_CAREFUL_WHY


def test_reviewed_doc_unrelated_careful_sentence_does_not_hit(monkeypatch):
    """계열 낱말이 없는 '꼭 알려요' 문장(체질 안내만)은 계열 알레르기에 걸지 않는다."""
    items = [{"text": "천식·두드러기 같은 알레르기 체질이면 꼭 알려요.", "kind": "주의", "source": "검수 문서 x"}]
    monkeypatch.setattr(acl, "label_items", lambda m: items)
    assert acl.class_hit("페니실린", {}) is None


# ------------------------------------------------------------ 통합 검증 뒤 수정 (독립 검증 성과 아님)
def test_stop_item_from_numbered_list_under_stop_header():
    """머리말이 '다음 경우 … 중지'인 번호 목록 항목은 '경우'가 없어도 중단 조건 (허가 원문 194건 중 1건 → 66건)."""
    text = "다음과 같은 경우 이 약의 복용을 즉각 중지하고 의사 또는 약사와 상의할 것: 1) 발진 2) 쇼크, 아나필락시스모양 반응 3) 14일 이상 기침이 계속되는 경우"
    assert fg.serious_stop_item(text) == "쇼크, 아나필락시스모양 반응이 나타나는 경우"


def test_stop_item_skips_report_and_frequency_items():
    text = "다음과 같은 경우 투여를 중지할 것: 1) 시판 후 다음의 이상반응이 자발적으로 보고되었다: 아나필락시스, 경련 2) 매우 드물게 아나필락시스"
    assert fg.serious_stop_item(text) is None


def test_stop_item_list_without_stop_header_is_not_used():
    assert fg.serious_stop_item("이상반응: 1) 쇼크 2) 발진") is None


def test_injection_text_is_not_storage():
    texts = [
        "차광기밀용기, 실온보관. 이 약을 급속히 정맥주사하면 드물게 쇼크 등이 나타날 수 있으므로 희석하여 천천히 주사한다(주사제에 한함)"
    ]
    joined = " ".join(ps.clauses(texts))
    assert "주사" not in joined and "실온" in joined


def test_side_effect_list_drops_serious_items_already_in_stop_field():
    """중단 조건 칸에 이미 나온 중대 반응만 '흔한 부작용'에서 빼서 실제 흔한 부작용 자리를 남긴다 (통합 검증 e45_S1)."""
    se = "청색증, 호흡곤란, 흉부불쾌감, 경련, 졸음, 두통 등이 나타나는 경우 복용을 즉각 중지하고 상의하십시오."
    stop = "1) 청색증, 호흡곤란, 흉부불쾌감 등의 쇼크 현상이 나타나는 경우 2) 경련이 나타나는 경우"
    out = us.drop_listed_symptoms(se, stop)
    assert out.startswith("흉부불쾌감, 경련, 졸음, 두통")  # 중대 반응이 아닌 증상은 남긴다
    assert us.drop_listed_symptoms(se, "") == se


def test_side_effect_list_cut_like_production_without_stop_tail():
    text = "발진, 두드러기, 근허약, 협조불능, 진정, 졸음, 두통 등이 나타나는 경우 복용을 즉각 중지하고 의사 또는 약사와 상의하십시오."
    out = us.item_cut(text, 30)
    assert out == text[:29] + "…" and "중지" not in out  # 운영처럼 앞에서부터 자르고 중지 꼬리는 살리지 않는다


def test_side_effect_paragraph_is_not_cut_as_list():
    """쉼표 목록이 아닌 부작용 문단은 운영 자르기(clause_cut) 그대로 (통합 검증 e45_G2)."""
    text = "시판 후 조사에서 보고된 이상사례를 분석하였다. 본 약물과의 인과관계는 고려되지 않았다. 빈도는 다음과 같다: 소화불량, 속쓰림"
    assert us.item_cut(text, 40) == us.clause_cut(text, 40)


def test_side_effect_paragraph_keeps_serious_words():
    text = "다음 이상사례가 보고되었다. 아나필락시스, 호흡곤란, 소화불량, 속쓰림이 나타날 수 있다."
    assert us.drop_listed_symptoms(text, "아나필락시스, 호흡곤란이 나타나는 경우") == text


# ------------------------------------------------------------ PR #152 추가 리뷰 회귀 테스트
import logging  # noqa: E402

from app.services.guide import generator as gen  # noqa: E402
from app.services.guide import llm_answer_fixes as lf  # noqa: E402
from app.services.guide.drug_reference import Match  # noqa: E402
from app.services.guide.service import generate_guide  # noqa: E402

_CHILD = {"birth_date": "2023-04-02", "allergies": None}
_RX = {"prescription_id": 1, "prescription_date": "2026-11-12", "diagnosis_user_input": "기침감기"}
_MED = {
    "medication_id": 41,
    "name": "세파클러건조시럽(내복)/60(1)mL/병",
    "daily_count": 3,
    "total_days": 5,
    "as_needed": False,
    "usage": "식후 30분",
    "route": "ORAL",
    "dosage_form": "DRY_SYRUP",
}


def _answer(how=None):
    return {
        "summary": "오늘 처방은 약 1가지예요.",
        "medications": [
            {
                "medication_id": 41,
                "purpose": "처방받은 약",
                "how_to_give": how or ["정해진 양을 먹이세요."],
                "cautions": [],
                "common_side_effects": [],
                "storage": None,
                "pharmacist_check_needed": False,
                "pharmacist_check_reason": None,
            }
        ],
        "home_care_picks": [],
    }


# 리뷰 1: 약봉투 처방(prescription_date 없음)에서 LLM 답이 버려지고 fallback이 되던 문제
@pytest.mark.parametrize("rx_date", ["2026-11-12", None], ids=["prescription", "pill_bag_no_date"])
def test_llm_answer_is_used_when_prescription_date_is_missing(rx_date):
    guide = generate_guide(_CHILD, {**_RX, "prescription_date": rx_date}, [_MED], call_llm=lambda s, u: _answer())
    assert guide["status"] == "ok"


def test_fix_llm_answer_uses_today_when_prescription_date_is_missing():
    out = lf.fix_llm_answer(_answer(), _CHILD, {**_RX, "prescription_date": None}, [_MED], {}, set())
    assert out["medications"][0]["medication_id"] == 41


def test_fix_failure_is_not_retried_as_llm_failure_and_unfixed_answer_is_not_used(monkeypatch, caplog):
    """안전 보정이 실패하면 보정 안 된 LLM 답을 쓰지 않고 fallback. LLM을 다시 부르지 않는다 (LLM 실패와 구분)."""
    from app.services.guide import service

    def broken(*a, **k):
        raise KeyError("boom")

    monkeypatch.setattr(service, "fix_llm_answer", broken)
    logging.getLogger("app").addHandler(caplog.handler)  # 'app' 로거는 root로 전달하지 않는다 (app/core/logger.py)
    calls = []

    def llm(s, u):
        calls.append(1)
        return _answer()

    try:
        guide = generate_guide(_CHILD, _RX, [_MED], call_llm=llm)
    finally:
        logging.getLogger("app").removeHandler(caplog.handler)
    assert guide["status"] == "fallback"
    assert len(calls) == 1
    assert "안전 보정" in caplog.text


# 리뷰 2: 알레르기 '확인 못 함' 안내가 계열 알레르기 경고에 덮이던 문제
def test_class_allergy_hit_keeps_unchecked_notice_of_other_allergy(monkeypatch):
    hit_item = {"text": "세팔로스포린계 항생물질에 과민반응 환자", "kind": "금기", "source": "허가 원문 9"}
    monkeypatch.setattr(acl, "same_ingredient_hit", lambda a, m: None)
    monkeypatch.setattr(acl, "class_hit", lambda a, m: hit_item if a == "세팔로스포린" else None)
    monkeypatch.setattr(acl, "label_items", lambda m: [hit_item])
    monkeypatch.setattr(gen, "_label_hits", lambda a, m: ([], ["계란"]))  # 첨가제를 조회했지만 알 수 없는 약
    allergies = ["계란", "세팔로스포린"]
    _, rule = gen._allergy_hits(allergies, [_MED])[41]
    reason = gen.allergy_flags(allergies, [_MED])[41]
    assert not rule.notice_only and "세팔로스포린계" in rule.caution  # 경고 문장 유지
    assert "세팔로스포린" in reason and "계란" in reason and "확인하지 못했어요" in reason  # 확인 못 함 안내도 유지


def test_class_allergy_without_permit_text_is_reported_unchecked(monkeypatch):
    """허가 원문이 없어 계열 알레르기를 실제로 확인하지 못한 약은 '확인 못 함' 안내를 붙인다."""
    monkeypatch.setattr(acl, "same_ingredient_hit", lambda a, m: None)
    monkeypatch.setattr(acl, "label_items", lambda m: [{"text": "검수 문장", "kind": "주의", "source": "검수 문서 x"}])
    hit, rule = gen._allergy_hits(["세팔로스포린"], [_MED])[41]
    assert rule.notice_only and hit == ["세팔로스포린"] and "확인하지 못했어요" in rule.why


def test_class_word_alone_does_not_count_as_checked_allergy():
    assert not gen.is_checked_allergy("세팔로스포린")
    assert gen.unchecked_allergies(["세팔로스포린", "페니실린"]) == ["세팔로스포린"]


# 리뷰 3: 기저질환 허가 문장 연결
class _Idx:
    permit = None

    def __init__(self, doc, same_product):
        self.doc, self.same = doc, same_product

    def find(self, m):
        return self.doc, Match(41, "x", "fuzzy", key="k", same_product=self.same)


def _items_with(monkeypatch, same_product):
    from app.services.guide import drug_reference as dr

    doc = {
        "key": "k",
        "status": "done",
        "cautions": "열이 나면 진료받아요.",
        "product_cautions": [{"text": "천식 환자는 먹이기 전에 상담해요.", "source": "x"}],
    }
    monkeypatch.setattr(dr, "_default_index", lambda: _Idx(doc, same_product))
    acl._label_items.cache_clear()
    try:
        return [i["text"] for i in acl.label_items({"medication_id": 41, "name": f"x{same_product}"})]
    finally:
        acl._label_items.cache_clear()


def test_product_cautions_text_is_used_not_dict_repr(monkeypatch):
    assert _items_with(monkeypatch, True) == ["열이 나면 진료받아요.", "천식 환자는 먹이기 전에 상담해요."]


def test_product_cautions_of_other_product_are_not_linked(monkeypatch):
    assert _items_with(monkeypatch, False) == ["열이 나면 진료받아요."]


@pytest.mark.parametrize(
    ("memo", "want"),
    [
        ("기저질환: 간질", ["경련"]),
        ("기저질환: 간 질환", ["간 질환"]),
        ("기저질환: 천식, 심장 질환", ["천식", "심장 질환"]),
    ],
)
def test_disease_memo_epilepsy_is_not_liver(memo, want):
    assert acl.diseases({"symptom_notes": memo}) == want


def test_interstitial_pneumonia_is_not_epilepsy(monkeypatch):
    monkeypatch.setattr(acl, "label_items", lambda m: [{"text": "간질성 폐렴 환자에는 투여하지 말 것", "kind": "금기"}])
    assert acl.dz_hit("경련", {}) is None
    monkeypatch.setattr(acl, "label_items", lambda m: [{"text": "간질 환자에는 투여하지 말 것", "kind": "금기"}])
    assert acl.dz_hit("경련", {}) is not None


def test_disease_sentence_does_not_drop_existing_cautions(monkeypatch):
    item = {"text": "천식 환자에는 투여하지 말 것", "kind": "금기", "source": "허가 원문 9"}
    monkeypatch.setattr(acl, "label_items", lambda m: [item])
    cautions = ["가.", "나.", "다.", "라."]
    guide = {"medications": [{"medication_id": 41, "cautions": list(cautions), "pharmacist_check": {}}]}
    out = acl.apply_label_followups(guide, {41}, [], [_MED], {"symptom_notes": "기저질환: 천식"})
    cau = out["medications"][0]["cautions"]
    assert len(cau) == 4 and cau[0].startswith("식약처 허가정보")
    assert all(c in " ".join(cau) for c in cautions)  # 기존 문장은 이어 붙여 남는다


# 리뷰 4: 처방 숫자 보정
_TIPS = {"classes": {}, "ingredient_to_class": {}}


def _guard(how, med):
    guide = {"medications": [{"medication_id": 41, "how_to_give": list(how), "cautions": []}], "with_this_medicine": []}
    return rx_guard(guide, [med], _TIPS, lambda ing, table: [])["medications"][0]["how_to_give"]


def test_card_cap_sentence_within_prescription_is_kept():
    """하루 3회 처방에 '하루 최대 5회까지' 상한 문장은 충돌이 아니다 (compare와 같은 기준)."""
    how = ["하루 3번 먹여요.", "하루 최대 5회까지만 먹여요."]
    assert _guard(how, {"medication_id": 41, "daily_count": 3}) == how


def test_card_count_sentence_different_from_prescription_is_dropped():
    how = ["하루 3번 먹여요.", "하루 2번 먹여요."]
    assert _guard(how, {"medication_id": 41, "daily_count": 3}) == ["하루 3번 먹여요."]


def test_card_how_to_give_is_not_left_empty_and_uses_only_prescription_numbers():
    how = ["하루 2번 먹여요.", "하루 4번 먹여요."]
    assert _guard(how, {"medication_id": 41, "daily_count": 3, "route": "내복"}) == ["하루 3번, 처방받은 대로 먹여요."]


def test_card_how_to_give_replacement_for_as_needed_uses_prescribed_max():
    how = ["하루 6번까지 먹여요.", "하루 최대 6회 먹여요."]
    med = {"medication_id": 41, "as_needed": True, "max_daily_count": 4, "route": "내복"}
    assert _guard(how, med) == ["필요할 때만, 하루 최대 4번까지 처방받은 대로 먹여요."]


# 리뷰 5: 보관 기간 조사
@pytest.mark.parametrize(("dur", "josa"), [("14일", "이"), ("4주", "가"), ("1개월", "이")])
def test_storage_period_josa(dur, josa):
    flags = ("original", "airtight", "light", "fridge", "room", "cool", "dry", "no_fridge", "no_freeze", "quality")
    s = {k: False for k in flags}
    s.update(temps=[], clauses=[], verbatim=[])
    s["events"] = [
        {"kind": "opened", "dur": dur, "verb": "USE", "rel": "after_bad", "fridge": False, "immediate": False}
    ]
    assert f"{dur}{josa} 지나면" in ps.render(s)


# 리뷰 2 후속: 계열 알레르기 '확인 못 함' 안내가 필요할 때 먹는 약의 간격·최대 횟수 확인 이유를 밀어내지 않는다
_AS_NEEDED = {
    "medication_id": 42,
    "name": "세토펜현탁액(아세트아미노펜)/100(1)mL/병",
    "daily_count": None,
    "total_days": 3,
    "as_needed": True,
    "max_daily_count": None,
    "usage": "필요시 (5)mL씩복용(사용)하세요",
    "route": "ORAL",
    "dosage_form": "SYRUP",
}


def _as_needed_answer(s, u):
    answer = _answer()
    answer["medications"][0]["medication_id"] = 42
    return answer


@pytest.mark.parametrize("allergy", ["세팔로스포린", "베타락탐"])
def test_class_allergy_notice_keeps_as_needed_limit_reason(allergy):
    from app.services.guide.service import AS_NEEDED_LIMIT_REASON, REASON_MAX

    child = {**_CHILD, "allergies": allergy}
    pc = generate_guide(child, _RX, [_AS_NEEDED], call_llm=_as_needed_answer)["medications"][0]["pharmacist_check"]
    assert pc["needed"] is True
    # 계열 '확인 못 함'과 간격·최대 횟수 확인이 둘 다 '확인 필요'로 남는다  # S11 후속 3차: 이유가 둘 이상이면 상태별 묶음('관련 금기·주의 정보: … / 확인 필요: …')
    assert pc["reason"] == f"확인 필요: {allergy} 알레르기(허가 문장 못 찾음), 먹이는 간격·하루 최대 횟수"
    assert len(pc["reason"]) <= REASON_MAX and AS_NEEDED_LIMIT_REASON  # 혼자면 예전 문장 (아래 테스트)


def test_as_needed_limit_reason_alone_is_unchanged():
    from app.services.guide.service import AS_NEEDED_LIMIT_REASON

    pc = generate_guide(_CHILD, _RX, [_AS_NEEDED], call_llm=_as_needed_answer)["medications"][0]["pharmacist_check"]
    assert pc == {"needed": True, "reason": AS_NEEDED_LIMIT_REASON}


# ------------------------------------------------------------ 같은 처방 반복 생성 일관성 (부작용·주의·약사 확인·먹이는 방법)


def test_rare_only_reviewed_side_effects_are_not_shown_as_common():
    """검수 문서 부작용 칸이 '드물게…, 매우 드물게…'뿐이면 흔한 부작용은 비우고 '드물게' 문장으로만 보인다."""
    d = {"cautions": "", "side_effects": "드물게 배에 가스 참, 변비. 매우 드물게 가려움."}
    r = lf.core_points(d, True, 36)
    assert r["common_side_effects"] == []
    assert r["rare_note"] == "드물게 나타날 수 있는 증상: 배에 가스 참, 변비, 매우 드물게 가려움"


def test_common_and_rare_side_effects_are_kept_apart():
    r = lf.core_points({"cautions": "", "side_effects": "설사, 구토. 드물게 발진."}, True, 36)
    assert r["common_side_effects"] == ["설사", "구토"]
    assert r["rare_note"] == "드물게 나타날 수 있는 증상: 발진"


def test_side_effect_grounding_uses_permit_wording_and_synonyms():
    permit = "구갈, 어지러움, 눈의 충혈, 자극감, 때때로 권태감"
    assert lf.in_text(permit, "입마름")
    assert lf.in_text(permit, "일시적인 따가움")
    assert lf.in_text(permit, "눈 충혈")
    assert lf.in_text(permit, "피로")
    assert not lf.in_text(permit, "두통")


def _card(mid=1, se=None, cautions=None, how=None, check=False, reason=None):
    return {
        "medication_id": mid,
        "common_side_effects": se or [],
        "cautions": cautions or [],
        "how_to_give": how or [],
        "pharmacist_check_needed": check,
        "pharmacist_check_reason": reason,
    }


def test_unreviewed_side_effects_without_frequency_are_not_called_common(monkeypatch):
    """허가 원문에 빈도가 없으면 흔한 부작용 칸에 두지 않고 '얼마나 흔한지 적혀 있지 않음' 문장으로. 원문에 없는 증상·중대 반응은 뺀다."""
    permit = "공포, 불안, 구갈, 어지러움, 식욕부진, 호흡곤란"
    monkeypatch.setattr(lf, "_permit_text", lambda med: permit)
    out = {"medications": [_card(se=["입마름", "두통", "호흡곤란"], cautions=["열이 나면 진료받아요."])]}
    lf._fix_side_effects(out, {1: f"{UNREVIEWED_HEADER}\n흔한 부작용: 공포, 불안"}, {1: {"name": "x"}}, set())
    card = out["medications"][0]
    assert card["common_side_effects"] == []
    assert card["cautions"] == [
        "열이 나면 진료받아요.",
        "호흡곤란이 나타나는 경우에는 바로 먹이기를 멈추고 의사나 약사와 상의해 주세요.",
        "허가정보에 적힌 부작용(얼마나 흔한지는 적혀 있지 않아요): 입마름",
    ]  # 흔한 부작용에서 뺀 중대 반응(호흡곤란)은 원문에 있으면 중단 문장으로 남긴다


def test_unknown_frequency_note_is_merged_when_cautions_are_full(monkeypatch):
    monkeypatch.setattr(lf, "_permit_text", lambda med: "구갈")
    out = {"medications": [_card(se=["입마름"], cautions=["가.", "나.", "다.", "라."])]}
    lf._fix_side_effects(out, {1: UNREVIEWED_HEADER}, {1: {"name": "x"}}, set())
    cau = out["medications"][0]["cautions"]
    assert len(cau) == 4 and cau[-1].startswith("라. 허가정보에 적힌 부작용")


def test_restated_taboo_and_storage_only_sentences_are_dropped():
    assert lf._drop_restated_taboo("녹내장이 있으면 먹이지 마세요. 열이 나면 진료받아요.", [[["녹내장"]]]) == (
        "열이 나면 진료받아요."
    )
    assert (
        lf._drop_storage_only("아이 손이 닿지 않는 곳에 보관해요. 설사가 심하면 상담해요.") == "설사가 심하면 상담해요."
    )
    keep = "개봉 후 4주가 지나면 사용하지 말고 보관해요."
    assert lf._drop_storage_only(keep) == keep


def test_long_taboo_is_always_split_into_the_same_number_of_sentences():
    # 아주 긴 금기(>SPLIT_LONG자)만 나눈다. 110자 기준을 300자로 올려 조건 수를 늘림 (기존 기대값의 뜻은 같음)
    conds = [f"조건{i}이 길게 적힌 경우의 아주 긴 금기 항목 설명이 계속 이어지는 문장" for i in range(10)]
    for keep_len in (0, 1, 2):  # LLM 문장 수가 달라도
        chunks = tn.render_chunks(conds, True, min(lf.TABOO_SLOTS, lf.MAX_CAUTIONS - keep_len))
        assert len(chunks) == 2
        assert chunks[0].startswith("다음 경우에는") and chunks[1].startswith(
            "다음 경우에도"
        )  # 같은 머리말을 두 번 쓰지 않음


def test_pharmacist_check_follows_rules_not_llm(monkeypatch):
    from app.services.guide import service

    monkeypatch.setattr(service, "dur_age_alerts", lambda refs, months: {})
    out = {
        "medications": [
            _card(1, check=True, reason="성장에 영향이 있을 수 있어요."),  # 조건 없음 → 끔
            _card(2, check=False),  # 같은 성분 중복 → 켬
            _card(3, check=False),
        ]
    }
    meds = [
        {"medication_id": 1, "ingredient": "mometasone"},
        {"medication_id": 2, "ingredient": "acetaminophen"},
        {"medication_id": 3, "ingredient": "acetaminophen"},
    ]
    refs = {i: "[출처: 검수 문서]" for i in (1, 2, 3)}
    lf._fix_pharmacist_check(out, {m["medication_id"]: m for m in meds}, refs, {"allergies": None}, meds, 36)
    got = [(c["pharmacist_check_needed"], c["pharmacist_check_reason"]) for c in out["medications"]]
    assert got[0] == (False, None)
    assert got[1][0] is True and got[2][0] is True


@pytest.mark.parametrize(
    ("memo", "reason", "kept"),
    [
        (
            "기저질환: 신장 질환",
            "신장 질환이 있어 이 약 용량이 아이에게 맞는지 확인해 주세요.",
            True,
        ),  # 아이에게 적힌 질환
        ("", "신장 질환이 있어 이 약 용량이 아이에게 맞는지 확인해 주세요.", False),  # 메모에 없으면 일반 문장
        ("", "정제를 삼키기 어려우면 먹이는 방법을 확인해 주세요.", False),  # 근거 없는 팁
    ],
)
def test_pharmacist_check_keeps_llm_reason_about_childs_recorded_condition(monkeypatch, memo, reason, kept):
    """일관성 규칙이 아이별 안내('신장 질환이 있어 …')까지 지우지 않는다. 메모에 없는 질환·팁은 예전처럼 끈다."""
    from app.services.guide import service

    monkeypatch.setattr(service, "dur_age_alerts", lambda refs, months: {})
    out = {"medications": [_card(1, check=True, reason=reason)]}
    meds = [{"medication_id": 1, "name": "오구멘틴듀오시럽", "ingredient": "amoxicillin/clavulanate"}]
    rx = {"symptom_notes": memo}
    lf._fix_pharmacist_check(out, {1: meds[0]}, {1: "[출처: 검수 문서]"}, {"allergies": None}, meds, 36, rx)
    card = out["medications"][0]
    assert card["pharmacist_check_needed"] is kept
    assert card["pharmacist_check_reason"] == (reason if kept else None)


def test_pharmacist_check_keeps_same_brand_duplicate_reason_without_ingredient(monkeypatch):
    """성분을 모르는 같은 상표 점안액+안연고: LLM의 '같은 성분 …함께' 이유를 남긴다."""
    from app.services.guide import service

    monkeypatch.setattr(service, "dur_age_alerts", lambda refs, months: {})
    reason = "같은 성분 안연고를 함께 쓰니 사용 순서와 기간을 확인해 주세요."
    out = {"medications": [_card(1, check=True, reason=reason), _card(2)]}
    meds = [{"medication_id": 1, "name": "타리비드점안액"}, {"medication_id": 2, "name": "타리비드안연고"}]
    refs = {1: "[출처: 검수 문서]", 2: "[출처: 검수 문서]"}
    lf._fix_pharmacist_check(out, {m["medication_id"]: m for m in meds}, refs, {"allergies": None}, meds, 36, {})
    assert out["medications"][0]["pharmacist_check_reason"] == reason


def test_pharmacist_check_keeps_llm_allergy_reason(monkeypatch):
    from app.services.guide import service

    monkeypatch.setattr(service, "dur_age_alerts", lambda refs, months: {})
    out = {"medications": [_card(1, check=True, reason="페니실린 알레르기가 있어 약사에게 확인해 주세요.")]}
    meds = [{"medication_id": 1, "ingredient": "amoxicillin"}]
    lf._fix_pharmacist_check(out, {1: meds[0]}, {1: "[출처: 검수 문서]"}, {"allergies": "페니실린"}, meds, 36)
    assert out["medications"][0]["pharmacist_check_needed"] is True
    assert "페니실린" in out["medications"][0]["pharmacist_check_reason"]


def test_how_to_give_drops_unsupported_tips_and_invented_timing():
    out = {
        "medications": [
            _card(
                cautions=["좋아져도 끝까지 먹여요."],
                how=[
                    "하루 3번 정해진 시간에 먹여요.",
                    "다 먹으면 칭찬해 주세요.",
                    "식후 바로 먹여요.",  # 처방 용법에 식사 시점 없음
                    "좋아져도 끝까지 먹여요.",  # 주의 칸에 이미 있음
                    "가루는 적은 양의 물에 개어 먹여요.",
                ],
            )
        ]
    }
    lf._fix_how_to_give(out, {1: "[출처: 검수 문서] 끝까지 먹여요."}, {1: {"usage": "", "total_days": 5}})
    assert out["medications"][0]["how_to_give"] == [
        "하루 3번 정해진 시간에 먹여요.",
        "가루는 적은 양의 물에 개어 먹여요.",
    ]


def test_how_to_give_keeps_completion_only_with_basis():
    how = ["좋아져도 끝까지 먹여요."]
    with_basis = {"medications": [_card(how=list(how))]}
    lf._fix_how_to_give(with_basis, {1: "임의로 중단하지 말 것"}, {1: {"usage": "식후 30분"}})
    assert with_basis["medications"][0]["how_to_give"] == how
    no_basis = {"medications": [_card(how=["식후 30분에 먹여요.", *how])]}
    lf._fix_how_to_give(no_basis, {1: "필요할 때 먹여요."}, {1: {"usage": "식후 30분", "as_needed": True}})
    assert no_basis["medications"][0]["how_to_give"] == ["식후 30분에 먹여요."]


# ------------------------------------------------------------ 검수 전 요약의 이상반응 칸 (RAG 요약 근본 개선)


def test_se_items_dedupes_and_strips_tail_keeping_frequency_words():
    text = "공포, 불안, 어지러움, 호흡곤란, 어지러움, 구갈(목마름), 드물게 피부염, 졸음 등이 나타날 수 있습니다."
    assert us.se_items(text) == ["공포", "불안", "어지러움", "호흡곤란", "구갈(목마름)", "드물게 피부염", "졸음"]


def test_se_items_keeps_stop_instruction_of_list_tail():
    items = us.se_items("발진, 구역, 경련, 두통 등이 나타나는 경우 복용을 즉각 중지하고 의사 또는 약사와 상의하십시오.")
    assert items[-1] == us.SE_STOP_NOTE and "두통" in items


def test_se_items_returns_none_for_paragraph():
    assert us.se_items("1) 쇽 : 드물게 쇽을 일으킬 수 있다. 2) 과민반응 : 발진, 두드러기가 나타날 수 있다.") is None


def test_se_list_keeps_source_order_and_groups_only_serious_items_that_did_not_fit():
    items = ["공포", "불안", "긴장", "진전(떨림)", "쇠약", "창백", "배뇨곤란", "불면", "어지러움", "경련", "부정맥"]
    out = us.se_list_text(items, 60)
    assert out.startswith("공포, 불안, 긴장")  # 원문 순서 그대로
    assert "(중대한 반응: 경련, 부정맥)" in out  # 담지 못한 중대한 반응은 잘리지 않고 따로
    assert us.se_list_text(["백혈구, 적혈구", "혈소판 감소", "두통"], 150) == "백혈구, 적혈구, 혈소판 감소, 두통"


def test_se_list_drops_serious_reaction_already_in_stop_field():
    out = us.se_list_text(["두통", "구역", "쇼크", "발진"], 150, shown="쇼크 증상이 나타나면 중지")
    assert "쇼크" not in out and out == "두통, 구역, 발진"


def test_unreviewed_side_effect_field_is_not_called_common():
    names = [n for n, _ in us.field_limits()]
    assert "이상반응" in names and "흔한 부작용" not in names


# 부작용 원문 대조: 쉬운 말·조사·띄어쓰기 차이로 원문에 있는 증상을 '근거 없음'으로 지우지 않는다
@pytest.mark.parametrize(
    ("text", "item"),
    [
        ("피부 얇아짐, 피부 위축", "피부가 얇아짐"),
        ("자주 간기능 검사치 변화", "간 기능 검사 수치 변화"),
        ("파킨슨증, 좌불안석", "안절부절못함"),
        ("불면, 어지럼, 이명", "어지러움"),
        ("복부팽만감, 구토", "배가 부풀어 오름"),
    ],
)
def test_side_effect_expression_variants_are_found_in_permit_text(text, item):
    assert lf.in_text(text, item)


@pytest.mark.parametrize("item", ["속쓰림", "구역", "가려움"])
def test_side_effect_absent_from_permit_text_is_not_found(item):
    assert not lf.in_text("두통, 설사, 발진, 두드러기", item)


# 처방 용법에 없는 하루 중 시간대는 문장을 버리지 않고 그 말만 덜어낸다 (같은 처방 반복 생성 일관성)
@pytest.mark.parametrize(
    ("before", "after"),
    [
        ("하루 2번, 아침과 저녁에 양쪽 눈에 1방울씩 넣어 주세요.", "하루 2번, 양쪽 눈에 1방울씩 넣어 주세요."),
        ("저녁에 넣어요.", "넣어요."),
        ("아침과 저녁 식후에 먹어요.", "아침과 저녁 식후에 먹어요."),  # 식사 시점과 붙은 말은 다른 규칙이 다룬다
    ],
)
def test_day_part_not_in_prescription_is_removed_from_sentence(before, after):
    assert lf._drop_day_part(before) == after


def test_day_part_in_prescription_usage_is_kept():
    med = {**_MED, "usage": "아침·저녁 식후"}
    out = lf.fix_llm_answer(_answer(["아침과 저녁에 먹여요."]), _CHILD, _RX, [med], {}, set())
    assert out["medications"][0]["how_to_give"] == ["아침과 저녁에 먹여요."]


def test_percent_below_one_is_rare_and_above_is_common():
    t = "3) 과민반응 : 발진(0.9%), 두드러기(0.1%), 설사(3.5%) 이와 같은"
    assert lf.side_effect_frequency(t, "두드러기") == "rare_only"
    assert lf.side_effect_frequency(t, "설사") == "common"


def test_unknown_frequency_note_uses_second_line_instead_of_dropping_items():
    items = [
        "골격통",
        "골격통(뼈·관절 통증)",
        "피부 얇아짐",
        "모세혈관 확장",
        "피부 변색",
        "근육통",
        "요통",
        "관절 부기",
        "손발 저림",
        "등통증",
    ]
    lines = lf._notes(lf.UNKNOWN_FREQ_NOTE, items)
    joined = " ".join(lines)
    assert len(lines) == 2 and all(len(x) <= lf.NOTE_MAX for x in lines)
    assert joined.count("골격통") == 1 and "등통증" in joined


def test_ide_transliteration_variants_are_same_ingredient():
    from app.services.guide import permit_ingredient_index as pii

    assert pii._ingredients_related({"글리클라짓"}, {"글리클라지드"})
    assert not pii._ingredients_related({"글리클라짓"}, {"메트포르민"})


def test_side_effect_paragraph_prefers_sentences_with_frequency_of_one_percent_or_more():
    from app.services.guide import unreviewed_summary as us

    common = "가장 자주 나타난 이상반응은 설사(2.9%), 구역(3.5%)이었다."
    rare = "드물게 과민반응으로 발진(0.9%)이 보고되었다."
    assert us.score(common, us.SE_PCT_KIND) > us.score(rare, us.SE_PCT_KIND)
    assert us.score(rare, us.SE_PCT_KIND) == us.score(rare, "side_effects")


# ---------------------------------------------------------------- 2026-12-11 최종 검증 뒤 후속 (재생으로 찾은 문제)
def test_symptom_inside_another_word_is_not_its_frequency():
    from app.services.guide import llm_answer_fixes as lf

    ref = "흔하게 추체외로장애, 좌불안석 7) 정신신경계 : 드물게 흥분, 불안감 등"
    assert lf.side_effect_frequency(ref, "불안") == "rare_only"  # '좌불안석'(흔하게)은 '불안'이 아니다
    assert lf.side_effect_frequency("흔하게 좌불안석", "불안") == "common"  # 그것뿐이면 예전처럼 쓴다 (지우지 않음)


def test_llm_reason_repeating_the_code_allergy_reason_is_dropped():
    from app.services.guide import generator as gen

    code = "세팔로스포린 알레르기: 식약처 허가정보에 금기·주의로 적혀 있어요"
    assert gen._drop_repeated_allergy_reason(code, "세팔로스포린 알레르기가 있으니 약사에게 확인해 주세요.") is None
    other = "세팔로스포린 알레르기가 있고 같은 성분 약이 중복돼요."
    assert gen._drop_repeated_allergy_reason(code, other) == other
    assert gen._drop_repeated_allergy_reason(None, "x") == "x"


def test_put_first_merges_instead_of_dropping_last_caution():
    from app.services.guide import service

    out = service._put_first("경고", ["a", "b", "c", "드물게 나타날 수 있는 증상: 발진"])
    assert len(out) == service.MAX_CAUTIONS and out[-1] == "c 드물게 나타날 수 있는 증상: 발진"


def test_frequency_legend_is_not_a_common_side_effect_sentence():
    from app.services.guide import unreviewed_summary as us

    assert us._common_pct("신경계 장애 매우 흔하게 졸림 흔하게 추체외로장애")
    assert not us._common_pct(": 매우 흔하게 (≥1/10), 흔하게 (≥1/100, <1/10).")
    assert not us._common_pct("흔하지 않게 근긴장이상")


def test_plain_words_found_by_permit_term():
    from app.services.guide import llm_answer_fixes as lf

    assert lf.in_text("국소 자극감, 작열감", "바른 곳이 화끈거림")
    assert lf.in_text("진전, 근긴장이상", "떨림")
    assert lf.in_text("미각도착", "입안 쓴맛")
    assert not lf.in_text("두통, 설사", "떨림")


def test_merged_caution_notes_keep_sentence_boundary():
    """4칸을 넘어 이어 붙일 때 마침표 없는 코드 안내('…증상: 졸음')가 다음 안내와 한 문장처럼 섞이지 않는다."""
    from app.services.guide import llm_answer_fixes as lf

    cau = lf._fit_after(
        ["금기 문장이에요."],
        [
            "가.",
            "나.",
            "드물게 나타날 수 있는 증상: 졸음",
            "허가정보에 적힌 부작용(얼마나 흔한지는 적혀 있지 않아요): 구토",
        ],
        4,
    )
    assert len(cau) == 4
    assert cau[-1] == "드물게 나타날 수 있는 증상: 졸음. 허가정보에 적힌 부작용(얼마나 흔한지는 적혀 있지 않아요): 구토"
    # 이미 끝맺은 문장·한 칸짜리는 그대로
    assert tn.join_sentences(["멈춰요.", "상담해요."]) == "멈춰요. 상담해요."
    assert tn.join_sentences(["드물게 나타날 수 있는 증상: 졸음"]) == "드물게 나타날 수 있는 증상: 졸음"
    assert tn.fit(["가.", "나.", "다.", "라: 구토"], "금기예요.", 4)[0][-1] == "다. 라: 구토"


def test_numbered_taboo_without_space_is_split():
    """'2.다음 환자에는 투여하지 말 것: 1)… 2)… 3)…'처럼 번호 뒤 띄어쓰기가 없어도 금기 항목을 나눈다 (제안 37)."""
    field = (
        "2.다음 환자에는 투여하지 말 것: 1)이 약 및 다른 마크로라이드계 항생제에 과민반응 환자 "
        "2)에르고트 알칼로이드를 투여 중인 환자 (말초혈관경련을 일으킬 수 있다.) "
        "3)이 약에는 백당이 포함되어 있으므로 과당 불내성이 있는 환자에게는 투여해서는 안된다."
    )
    items = tn.split_items(field)
    assert len(items) == 3
    conds = [tn.classify(it, 60, [], "시럽").get("condition") for it in items]
    assert conds[1] == "에르고트 알칼로이드를 투여 중인 경우"
    assert conds[2] == "과당 불내성이 있는 경우"
    # 번호 뒤에 숫자가 오는 기준('1)2세')은 나누지 않는다 (아래 한 줄)


def test_pediatric_limit_keeps_llm_age_reason():
    """참고자료가 소아·청소년에게 쓰지 말라고 적은 약은 LLM의 나이 이유를 남기고, 흔한 '확립되지 않았다' 문구만으로는 남기지 않는다."""
    from app.services.guide import llm_answer_fixes as lf

    med = {"name": "가나다캡슐"}
    reason = "청소년에게 사용이 승인되지 않은 약이라 복용이 맞는지 약사에게 확인해 주세요."
    strong = "[식약처 원문 발췌] 소아: 이 약은 소아 및 청소년에서의 사용은 승인되지 않았다."
    weak = "[식약처 원문 발췌] 소아: 소아에 대한 안전성 및 유효성은 확립되지 않았다."
    assert lf._grounded_llm_reason(reason, strong, "", med, [], [], 14 * 12)
    assert not lf._grounded_llm_reason(reason, weak, "", med, [], [], 14 * 12)
    assert not lf._grounded_llm_reason(reason, strong, "", med, [], [], 20 * 12)  # 성인은 해당 없음
    assert lf._grounded_llm_reason(
        "생후 10개월 아이에게 먹여도 되는지 확인해 주세요.", "소아는 이 약을 복용하지 마십시오", "", med, [], [], 10
    )


def test_numbered_taboo_digit_after_patient_is_split():
    """띄어쓰기 없는 '7)2세 이하의 영아'가 앞 항목에 붙어 나이 금기가 빠지던 것. 문장 속 번호는 나누지 않는다."""
    items = [i["text"] for i in tn.split_items("1) 과민증 환자 7)2세 이하의 영아")]
    assert items == ["과민증 환자", "2세 이하의 영아"]
    assert len(tn.split_items("1) 혈청 칼륨이 5)2 이상인 환자")) == 1


def test_restated_allergy_taboo_dropped_only_when_same():
    """코드가 '이 약 및 …마크로라이드계 … 항생제에 과민반응' 금기를 쓰면 같은 뜻의 LLM 문장만 뺀다 (지스로맥스 중복)."""
    from app.services.guide.llm_answer_fixes import _drop_restated_taboo

    field = (
        "투여 금기: 1)이 약 및 에리스로마이신, 다른 마크로라이드계 또는 케톨라이드계 항생제에 과민반응 환자 "
        "2)에르고트 알칼로이드를 투여 중인 환자"
    )
    rows = [r for r in tn.plan([], field, 60, [], "시럽", True)["items"] if r["class"] == "unknown"]
    keys = [r["keys"] for r in rows]
    same = "이 약이나 다른 마크로라이드계 항생제에 과민반응이 있었다면 먹이지 마세요."
    assert _drop_restated_taboo(same, keys) == ""
    # 다른 계열 알레르기, 멈춤 문장, 다른 조건을 묶은 문장은 남긴다
    for keep in (
        "페니실린계 항생제에 알레르기가 있었다면 먹이지 마세요.",
        "두드러기나 숨쉬기 힘듦이 생기면 먹이기를 멈추고 바로 진료받으세요.",
        "위궤양이 있거나 다른 마크로라이드계 항생제에 과민반응이 있었으면 먹이지 마세요.",
    ):
        assert _drop_restated_taboo(keep, keys) == keep
    # 계열 이름이 없는 과민 금기는 '이 약·성분' 대상 문장만 같은 금기로 본다
    k2 = tn._keys("이 약 성분에 과민증이 있는 경우", "이 약 성분에 과민증 환자")
    assert tn.covered(["이 약 성분에 알레르기가 있었다면 먹이지 마세요."], k2)
    assert not tn.covered(["세팔로스포린계에 알레르기가 있었다면 먹이지 마세요."], k2)


PERIOD_GENERAL = (
    "3. 일반적 주의: 1) 정해진 용법ㆍ용량을 잘 지킨다. "
    "2) 1개월 정도 투여하여도 증상의 개선이 없을 경우에는 투여를 중지하고 약사 또는 의사와 상의한다."
)


def test_period_stop_item_keeps_period_and_whom():
    assert fg.period_stop_item({"general": PERIOD_GENERAL}) == (30, "1개월", ("의사", "약사"))
    stop = (
        "다음과 같은 경우 이 약의 복용을 즉각 중지하고 의사와 상의할 것: 1) 2주정도 복용하여도 증상의 개선이 없을 경우"
    )
    assert fg.period_stop_item({"stop_signs": stop}) == (14, "2주", ("의사",))
    # 의료진에게 하는 지시(다른 치료로 바꾸기)는 보호자 중단 행동이 아님
    other = "7일간 투여하여도 증상의 개선이 없을 경우에는 다른 치료방법으로 바꾸어야 한다."
    assert fg.period_stop_item({"general": other}) is None


def _period_guide(cautions):
    return {"medications": [{"medication_id": 1, "name": "가나다과립", "cautions": list(cautions)}]}


@pytest.mark.parametrize(
    ("total_days", "cautions", "added"),
    [
        (30, ["주의 1"], True),
        (None, ["주의 1"], True),  # 처방 일수를 모르면 넣음
        (5, ["주의 1"], False),  # 처방 5일 < 원문 1개월: 이번 처방 안에 생길 수 없는 조건
        (30, ["한 달 정도 먹여도 나아지지 않으면 먹이기를 멈추고 약사와 상의해요."], False),  # 이미 있음
        # 같은 기간·'나아지지 않으면'만 있고 멈추기 지시가 없으면 같은 안내가 아님 → 넣음
        (30, ["한 달 정도 먹여도 나아지지 않으면 약사와 상의해요."], True),
        # '4주'는 원문 '1개월'과 같은 기간으로 보지 않음 → 원문 기간 문장을 넣음
        (30, ["4주 먹여도 나아지지 않으면 멈추고 약사와 상의해요."], True),
        # 멈추라고만 하고 상의 상대가 없으면(원문은 의사·약사와 상의) → 넣음
        (30, ["한 달 먹여도 나아지지 않으면 그만 먹여요."], True),
    ],
)
def test_period_stop_slot(monkeypatch, total_days, cautions, added):
    from app.services.guide.unreviewed_drug_reference import UNREVIEWED_HEADER

    monkeypatch.setattr(tn, "permit_sections", lambda med: {"general": PERIOD_GENERAL})
    g = _period_guide(cautions)
    meds = {1: {"medication_id": 1, "route": "내복", "total_days": total_days}}
    fg.period_stop_slot(g, {1: UNREVIEWED_HEADER + "]"}, meds)
    sent = "1개월 정도 먹여도 증상이 나아지지 않으면 먹이기를 멈추고 의사나 약사와 상의해요."
    assert (sent in g["medications"][0]["cautions"]) is added
    assert g["medications"][0]["cautions"][: len(cautions)] == cautions  # 기존 문장은 그대로


def test_period_stop_slot_full_cautions_keeps_list_line_last(monkeypatch):
    from app.services.guide.unreviewed_drug_reference import UNREVIEWED_HEADER

    monkeypatch.setattr(tn, "permit_sections", lambda med: {"general": PERIOD_GENERAL})
    cau = ["주의 1", "주의 2", "주의 3", "허가정보에 적힌 부작용(얼마나 흔한지는 적혀 있지 않아요): 설사"]
    g = _period_guide(cau)
    fg.period_stop_slot(g, {1: UNREVIEWED_HEADER + "]"}, {1: {"medication_id": 1, "route": "외용"}})
    out = g["medications"][0]["cautions"]
    assert len(out) == 4
    assert out[3].startswith("1개월 정도 써도 증상이 나아지지 않으면 사용을 멈추고 의사나 약사와 상의해요.")
    assert out[3].endswith(": 설사")

    # 검수 문서 약(식약처 원문 경로 아님)에는 넣지 않음
    g2 = _period_guide(["주의 1"])
    fg.period_stop_slot(g2, {1: "검수 문서"}, {1: {"medication_id": 1}})
    assert g2["medications"][0]["cautions"] == ["주의 1"]


def test_allergy_rule_keeps_reference_sentences():
    """알레르기 규칙이 '알레르기' 낱말로 뺀 문장 중 참고자료에 그대로 있는 검수 문장만 되살린다 (크로세프·오구멘틴 실제 생성)."""
    from app.services.guide import service
    from app.services.guide.llm_answer_fixes import keep_reference_sentences

    ref = (
        "주의: 이 약으로 쇼크가 있었거나 세팔로스포린계 항생제에 과민반응이 있었으면 먹이지 않아요. "
        "페니실린 알레르기나 천식·두드러기 같은 알레르기 체질이면 꼭 알려요."
    )
    notice = "등록한 세팔로스포린 알레르기와 관련된 금기가 있어요: “이 약으로 쇼크가 있었거나 세팔로스포린계 항생제에 과민반응이 있었으면 먹이지 않아요.”"
    old = [
        "페니실린 알레르기나 천식·두드러기 같은 알레르기 체질이면 꼭 알려요.",
        "세팔로스포린 알레르기가 있으니 두드러기가 생기면 멈추고 진료받아요.",  # LLM 문장: 되살리지 않음
        "이 약으로 쇼크가 있었거나 세팔로스포린계 항생제에 과민반응이 있었으면 먹이지 않아요.",  # 코드 안내에 인용됨
        "좋아져도 끝까지 먹여요.",
    ]
    g = {"medications": [{"medication_id": 1, "cautions": list(old)}]}
    before = {1: list(old)}
    g = service.apply_allergy_cautions(g, {1: notice}, ["세팔로스포린"])
    assert g["medications"][0]["cautions"] == [notice, "좋아져도 끝까지 먹여요."]  # 팀 함수 동작은 그대로
    g = keep_reference_sentences(g, before, {1: ref})
    assert g["medications"][0]["cautions"] == [
        notice,
        "좋아져도 끝까지 먹여요.",
        "페니실린 알레르기나 천식·두드러기 같은 알레르기 체질이면 꼭 알려요.",
    ]
    # 참고자료가 없거나 규칙이 안 걸린 약은 그대로
    assert keep_reference_sentences({"medications": [{"medication_id": 2, "cautions": ["a"]}]}, {2: ["a"]}, {}) == {
        "medications": [{"medication_id": 2, "cautions": ["a"]}]
    }


# ------------------------------------------------------------ fallback 가이드의 금기·중단 문장 (#162 '남아 있는 문제' 후속)
def _llm_down(s, u):
    from app.services.guide.llm_client import LLMCallError

    raise LLMCallError("timeout")


def test_fallback_guide_keeps_reviewed_taboo_and_stop_sentences():
    """LLM 답이 없어도 검수 문서의 금기 문장이 주의 칸에 붙는다 (전에는 약봉투 주의만 남아 비어 있었다)."""
    guide = generate_guide(_CHILD, _RX, [_MED], call_llm=_llm_down)
    assert guide["status"] == "fallback"
    card = guide["medications"][0]
    assert any("세팔로스포린" in c and "먹이지 않아요" in c for c in card["cautions"])
    assert len(card["cautions"]) <= 4
    # fallback은 그대로 모든 약 약사 확인, 먹이는 방법은 기본 문장
    assert card["pharmacist_check"]["needed"] is True
    assert card["how_to_give"] == ["처방전과 약봉투에 적힌 대로 먹이거나 사용하세요."]


def test_fallback_guide_keeps_pharmacy_caution_after_code_sentences():
    med = {**_MED, "pharmacy_caution": "다른 감기약과 같이 먹이지 마세요."}
    card = generate_guide(_CHILD, _RX, [med], call_llm=_llm_down)["medications"][0]
    assert any("세팔로스포린" in c for c in card["cautions"])
    assert any("다른 감기약" in c for c in card["cautions"])  # 약봉투 주의는 빠지지 않는다 (4칸 넘으면 이어 붙임)


def test_fallback_safety_does_not_touch_ok_guide_or_failed_fix(monkeypatch):
    ok = {"status": "ok", "medications": [{"medication_id": 41, "cautions": ["a"]}]}
    assert lf.fallback_safety_cautions(ok, _CHILD, _RX, [_MED], {}, set()) is ok

    def broken(*a, **k):
        raise KeyError("boom")

    monkeypatch.setattr(lf, "fix_llm_answer", broken)
    fb = {"status": "fallback", "medications": [{"medication_id": 41, "cautions": ["a"]}]}
    out = lf.fallback_safety_cautions(fb, _CHILD, _RX, [_MED], {}, set())
    # 보정이 실패하면 확인하지 못했다는 문장을 맨 앞에, 원래 문장은 그대로 (원본 가이드는 바꾸지 않음)
    assert out["medications"][0]["cautions"] == [lf.FIX_FAILED_CAUTION, "a"] and fb["medications"][0]["cautions"] == [
        "a"
    ]


# ------------------------------------------------------------ 자살 경고: 참고자료(800자 요약)에 없어도 허가 원문 경고 칸에 있으면
def test_warn_slot_reads_permit_warning_when_reference_lacks_it(monkeypatch):
    monkeypatch.setattr(
        tn, "permit_sections", lambda med: {"warning": "1) 자살 충동 및 행동이 보고되었으므로 관찰한다."}
    )
    g = _guide(["졸릴 수 있어요."])
    fg.warn_slot(g, {1: "요약에는 자살 낱말이 없음"}, {1: {"medication_id": 1, "name": "가상정"}})
    assert g["medications"][0]["cautions"][0] == fg.WARN_SUICIDE


def test_warn_slot_ignores_suicide_outside_warning_and_mismatched_product(monkeypatch):
    # 부작용 칸에만 있는 '자살'은 경고로 보지 않는다
    monkeypatch.setattr(tn, "permit_sections", lambda med: {"side_effects": "드물게 자살 사고"})
    g = _guide(["졸릴 수 있어요."])
    fg.warn_slot(g, {1: ""}, {1: {"medication_id": 1, "name": "가상정"}})
    assert fg.WARN_SUICIDE not in g["medications"][0]["cautions"]
    # 이름·보험코드가 다른 제품이면 원문을 보지 않는다
    from app.services.guide import permit_ingredient_index as pii

    monkeypatch.setattr(tn, "permit_sections", lambda med: {"warning": "자살 충동"})
    monkeypatch.setattr(pii, "is_code_name_mismatch", lambda med, permit=None: True)
    g = _guide(["졸릴 수 있어요."])
    fg.warn_slot(g, {1: ""}, {1: {"medication_id": 1, "name": "가상정"}})
    assert fg.WARN_SUICIDE not in g["medications"][0]["cautions"]


def test_fallback_multi_drug_with_unknown_drug_keeps_each_card():
    """여러 약 + 공식 정보 없는 약: 아는 약만 코드 문장이 붙고, 모르는 약은 지어내지 않는다 (모두 약사 확인)."""
    unknown = {**_MED, "medication_id": 42, "name": "가상튼튼시럽", "pharmacy_caution": "식후에 먹이세요."}
    guide = generate_guide(_CHILD, _RX, [_MED, unknown], call_llm=_llm_down)
    known, other = guide["medications"]
    assert any("세팔로스포린" in c for c in known["cautions"])
    assert (
        other["cautions"] == [lf.NO_OFFICIAL_CAUTION, lf.no_official_common_safety(), "식후에 먹이세요."]
        and other["common_side_effects"] == []
    )
    assert known["pharmacist_check"]["needed"] and other["pharmacist_check"]["needed"]


def test_fallback_fix_failure_is_isolated_per_drug(monkeypatch):
    """한 번에 보정하다 실패하면 약마다 다시 한다: 실패한 약만 그대로, 다른 약에는 안전 문장이 붙는다."""
    real = lf.fix_llm_answer

    def flaky(raw, child, rx, meds, refs, guessed):
        if len(raw["medications"]) > 1 or raw["medications"][0]["medication_id"] == 42:
            raise KeyError("boom")
        return real(raw, child, rx, meds, refs, guessed)

    monkeypatch.setattr(lf, "fix_llm_answer", flaky)
    other = {**_MED, "medication_id": 42, "pharmacy_caution": "식후에 먹이세요."}
    guide = generate_guide(_CHILD, _RX, [_MED, other], call_llm=_llm_down)
    ok, failed = guide["medications"]
    assert any("세팔로스포린" in c for c in ok["cautions"])
    assert failed["cautions"] == [lf.FIX_FAILED_CAUTION, "식후에 먹이세요."] and failed["pharmacist_check"]["needed"]


def test_fallback_join_over_four_keeps_every_sentence_verbatim():
    code = ["가 금기예요.", "나 있으면 먹이지 않아요.", "다 생기면 멈추고 상담해요.", "라 끝까지 먹여요."]
    fb = {"status": "fallback", "medications": [{"medication_id": 41, "cautions": ["약봉투: 식후 30분."]}]}
    import app.services.guide.llm_answer_fixes as mod

    orig = mod.fix_llm_answer
    try:
        mod.fix_llm_answer = lambda raw, *a: {"medications": [{"medication_id": 41, "cautions": code}]}
        out = mod.fallback_safety_cautions(fb, _CHILD, _RX, [_MED], {}, set())
    finally:
        mod.fix_llm_answer = orig
    cau = out["medications"][0]["cautions"]
    assert len(cau) == 4 and cau[:3] == code[:3]
    joined = " ".join(cau)
    assert all(s in joined for s in [*code, "약봉투: 식후 30분."])  # 문장을 고치거나 버리지 않고 이어 붙이기만


def test_warn_slot_ignores_family_history_screening_sentence(monkeypatch):
    # ADHD 약 경고의 '자살, 양극성 장애와 우울의 가족력' 확인 문장은 환자 자살 경고가 아니다
    monkeypatch.setattr(
        tn,
        "permit_sections",
        lambda med: {"warning": "이러한 스크리닝에는 자살, 양극성 장애와 우울의 가족력을 포함한다."},
    )
    g = _guide(["졸릴 수 있어요."])
    fg.warn_slot(g, {1: ""}, {1: {"medication_id": 1, "name": "가상정"}})
    assert fg.WARN_SUICIDE not in g["medications"][0]["cautions"]


def test_warn_slot_drops_only_pure_restatement_of_fixed_warning(monkeypatch):
    monkeypatch.setattr(tn, "permit_sections", lambda med: {"warning": "자살 충동 및 행동의 위험"})
    extra = "우울감이 계속 나빠지거나 극단적인 생각이 들면 약 복용을 멈추지 말고 바로 의사와 상의해요."
    g = _guide(["복용 중 기분이나 행동 변화가 있으면 바로 의사에게 알려 주세요. 졸릴 수 있어요.", extra])
    fg.warn_slot(g, {1: ""}, {1: {"medication_id": 1, "name": "가상정"}})
    cau = g["medications"][0]["cautions"]
    assert cau[0] == fg.WARN_SUICIDE
    assert "졸릴 수 있어요." in cau and extra in cau  # 다른 문장·더 알려 주는 문장은 남는다
    assert not any("기분이나 행동 변화가 있으면 바로 의사에게" in c for c in cau)  # 같은 말만 하는 문장만 빠진다


def _llm_answer(cautions, side_effects, mids=(41, 42)):
    def call(system, user):
        return {
            "summary": "약 안내",
            "medications": [
                {
                    "medication_id": mid,
                    "purpose": "기침을 돕는 약",
                    "how_to_give": ["처방대로 먹여요."],
                    "cautions": list(cautions),
                    "common_side_effects": list(side_effects),
                    "storage": None,
                    "pharmacist_check_needed": False,
                    "pharmacist_check_reason": None,
                }
                for mid in mids
            ],
            "home_care_picks": [],
        }

    return call


_UNKNOWN = {**_MED, "medication_id": 42, "name": "가상튼튼시럽", "insurance_code": None}
_GUESS = ["가래가 아주 많거나 심한 간 질환이 있으면 먹이지 마세요.", "졸릴 수 있어요."]


def test_no_official_reference_drops_llm_own_knowledge_and_keeps_official_drug():
    """공식 정보가 없는 약: LLM이 지어낸 금기·부작용은 빠지고 공식 정보 없음 문장 + 약사 확인. 공식 정보가 있는 약은 그대로."""
    guide = generate_guide(_CHILD, _RX, [_MED, _UNKNOWN], call_llm=_llm_answer(_GUESS, ["졸림"]))
    known, other = guide["medications"]
    assert other["cautions"][:2] == [lf.NO_OFFICIAL_CAUTION, lf.no_official_common_safety()]
    assert not any("간 질환" in c or "졸릴" in c for c in other["cautions"])
    assert other["common_side_effects"] == [] and other["pharmacist_check"]["needed"]
    assert any("세팔로스포린" in c for c in known["cautions"])
    assert lf.NO_OFFICIAL_CAUTION not in known["cautions"]


def test_no_official_reference_keeps_pharmacy_bag_caution_sentence():
    refs = {42: "약국 안내(약봉투): [진해거담제] 기침약 / 주의: 흔들어 복용 / 보관: 실온보관"}
    out = {
        "medications": [
            {
                "medication_id": 42,
                "cautions": ["먹이기 전에 흔들어 복용하세요. 간 질환이 있으면 먹이지 마세요."],
                "common_side_effects": ["졸림"],
            }
        ]
    }
    lf._limit_without_official(out, refs)
    assert out["medications"][0]["cautions"] == [
        lf.NO_OFFICIAL_CAUTION,
        lf.no_official_common_safety(),
        "먹이기 전에 흔들어 복용하세요.",
    ]
    assert out["medications"][0]["common_side_effects"] == []


def test_failed_official_lookup_is_treated_like_no_reference(monkeypatch):
    """식약처 조회 실패·타임아웃·결과 없음은 모두 참고자료가 비는 같은 경로로 온다."""
    from app.services.guide import service as svc

    real = svc.references_and_guessed_ids

    def failed(meds, *_):
        refs, guessed = real(meds)
        return {k: v for k, v in refs.items() if k != 41}, guessed

    monkeypatch.setattr(svc, "references_and_guessed_ids", failed)
    guide = generate_guide(_CHILD, _RX, [_MED], call_llm=_llm_answer(_GUESS, ["설사"], mids=(41,)))
    card = guide["medications"][0]
    assert (
        card["cautions"][:2] == [lf.NO_OFFICIAL_CAUTION, lf.no_official_common_safety()]
        and card["common_side_effects"] == []
    )
    assert card["pharmacist_check"]["needed"]


def test_fallback_unreviewed_drug_gets_general_stop_from_permit(monkeypatch):
    """fallback 미검수 약: 허가 '중단 조건' 번호 항목을 원문 낱말로 한 문장. 기간 조건은 넣지 않는다(따로 처리)."""
    from app.services.guide.unreviewed_drug_reference import UNREVIEWED_HEADER

    stop = (
        "3. 다음과 같은 경우 이 약의 복용을 즉각 중지하고 의사, 약사와 상의할 것.: 1) 소화기계 : 복부팽만감, 구토, 변비 등 "
        "2) 피부 : 두드러기, 발진 및 혈관 부종 등의 알레르기 증상 3) 복용한지 7일이 지나도 증상이 개선되지 않는 경우"
    )
    monkeypatch.setattr(tn, "permit_sections", lambda med: {"stop_signs": stop})
    refs = {41: f"{UNREVIEWED_HEADER} 발췌] 효능: 설사"}
    sent = lf._fallback_general_stop(41, ["소아는 먹이지 않아요."], [_MED], refs)
    assert sent.startswith(
        "복부팽만감, 구토, 변비 등, 두드러기, 발진 및 혈관 부종 등의 알레르기 증상이 나타나는 경우에는 바로"
    )
    assert "7일" not in sent
    assert lf._fallback_general_stop(41, ["설사가 심하면 멈추고 상담해요."], [_MED], refs) is None  # 이미 멈추기 문장
    assert lf._fallback_general_stop(41, [], [_MED], {41: "[출처: 검수 문서]"}) is None  # 검수 문서 약은 검수 문장


def test_unreviewed_permit_age_taboo_applies_to_child(monkeypatch):
    """미검수 약 허가 '투여 금기'의 나이 항목('3) 2세 미만 영아')에 아이가 걸리면 검수 문서 나이 금기와 같게:
    주의 맨 앞 문장 + 약사 확인 이유. LLM이 말하지 않아도 빠지지 않는다 (저장 답 재생: 뮤테란 8개월 50장 중 19장 누락)."""
    from app.services.guide.unreviewed_drug_reference import UNREVIEWED_HEADER

    taboo = "1) 이 약 또는 이 약의 구성성분에 과민반응 환자 2) 위·십이지장궤양 환자 3) 2세 미만 영아"
    monkeypatch.setattr(tn, "full_contraindication", lambda med: taboo)
    sent = lf._permit_age_taboo(f"투여 금기: {taboo}", 18, [], {"dosage_form": "SYRUP"}, True)
    assert sent is not None and sent.limit == "2세"
    assert sent.sentence == "허가정보상 2세 미만에게는 먹이지 않는 약이에요."
    assert lf._permit_age_taboo(f"투여 금기: {taboo}", 30, [], {"dosage_form": "SYRUP"}, True) is None  # 나이 해당 없음
    ext = lf._permit_age_taboo(f"투여 금기: {taboo}", 18, [], {"dosage_form": "CREAM"}, False)
    assert ext is not None and "쓰지 않는" in ext.sentence
    assert lf._permit_age_taboo(f"{UNREVIEWED_HEADER} 발췌] 효능: 가래", 18, [], {}, True) is None  # 금기 칸 없음


def test_code_name_mismatch_reason_survives_80_char_trim():
    """불일치 안내가 '공식 정보 없음'·'자동 설명 실패' 같은 다른 이유와 겹쳐도 80자 줄임에서 빠지지 않는다."""
    from app.services.guide import service as svc

    joined = svc._join_reasons(
        [svc.NO_OFFICIAL_REFERENCE_REASON_SHORT, "자동 설명을 만들지 못했어요", svc.CODE_NAME_MISMATCH_REASON]
    )
    assert "약 이름과 보험코드가 서로 다른" in joined and len(joined) <= svc.REASON_MAX
    assert svc._is_code_reason(svc.CODE_NAME_MISMATCH_REASON)
    assert svc._shorter_forms(svc.CODE_NAME_MISMATCH_REASON)[-1] == svc.CODE_NAME_MISMATCH_REASON_SHORT


def test_no_official_how_to_give_keeps_only_prescription_or_bag_supported_tips():
    """공식 정보가 없는 약: 약별 사용 요령(입 헹구기·흔들기·코 풀기)은 처방 용법·약봉투 글에 있을 때만 남긴다."""
    out = {
        "medications": [
            {
                "medication_id": 1,
                "how_to_give": [
                    "아침과 저녁에 흡입하고, 흡입 후 입을 헹궈요.",
                    "분무 전에 코를 가볍게 풀어 주세요.",
                    "먹기 전에 병을 잘 흔들어 주세요.",
                    "흡입기 사용법을 보호자가 함께 확인해 주세요.",
                ],
                "cautions": [],
            }
        ]
    }
    lf._limit_without_official(out, {1: ""}, {1: "아침·저녁 2회 흡입 후 입 헹굼"})
    assert out["medications"][0]["how_to_give"] == [
        "아침과 저녁에 흡입하고, 흡입 후 입을 헹궈요.",
        "흡입기 사용법을 보호자가 함께 확인해 주세요.",
    ]
    out["medications"][0]["how_to_give"] = ["먹기 전에 병을 잘 흔들어 주세요."]
    lf._limit_without_official(out, {1: "약국 안내(약봉투): [진해거담제] 기침약 / 주의: 흔들어 복용"}, {1: ""})
    assert out["medications"][0]["how_to_give"] == ["먹기 전에 병을 잘 흔들어 주세요."]  # 약봉투 근거


def test_other_product_doc_must_match_body_site():
    """같은 성분 다른 제품 문서라도 쓰는 곳(눈·귀·코)이 다르면 쓰지 않는다: 눈약에 귀약 문서('귀에만 넣고')가 붙던 문제."""
    from app.services.guide.drug_reference import DrugRefIndex, site_of

    assert site_of("점안액 타리비드점안액") == "눈" and site_of("연고 타리비드안연고") == "눈"
    assert site_of("이용액 에펙신이용액") == "귀" and site_of("나잘스프레이") == "코"
    assert site_of("정제 오구멘틴정") is None
    ear = {"key": "에펙신이용액", "dosage_forms": ["이용액"]}
    eye = {"key": "크라비트점안액", "dosage_forms": ["점안액"]}
    med = {"name": "타리비드안연고", "dosage_form": "연고", "route": "외용"}
    assert not DrugRefIndex._route_ok(ear, med)
    assert DrugRefIndex._route_ok(eye, med)
    assert DrugRefIndex._route_ok({"key": "어떤연고", "dosage_forms": ["연고"]}, med)  # 쓰는 곳 모름 → 막지 않음


def test_no_official_caution_reuses_disclaimer_common_safety_sentence():
    """공식 정보가 없는 약 카드의 공통 안전 문장은 가이드 고지문 문구 그대로 (복용 중단 지시·새 조건 없음), 안내 다음 칸."""
    from app.services.guide import generator

    text = lf.no_official_common_safety()
    assert text == "아이 상태가 걱정되면 바로 진료를 받으세요." and text in generator.DISCLAIMER
    assert not re.search(r"멈추|중단|그만", text)
    out = {"medications": [{"medication_id": 1, "cautions": ["가래가 많으면 먹이지 마세요."], "how_to_give": []}]}
    lf._limit_without_official(out, {1: "약국 안내(약봉투): [진해거담제] 기침약 / 주의: 1번 2번 3번 4번 5번"}, {1: ""})
    assert out["medications"][0]["cautions"][:2] == [lf.NO_OFFICIAL_CAUTION, text]


def test_nasal_spray_is_not_linked_to_inhaler_doc():
    """코 분무제(점비액)와 입으로 들이마시는 흡입제는 쓰는 곳이 달라 서로의 문서를 쓰지 않는다. 흡입제끼리는 그대로."""
    from app.services.guide import drug_reference as dr

    assert dr.site_of("점비액 나리타점비액") == "코"
    assert dr.site_of("터부헬러 풀미코트터부헬러200㎍/dose") == "폐"
    assert dr.site_of("액제 풀미칸분무용현탁액") == "폐"
    assert dr.site_of("나잘스프레이 나조넥스나잘스프레이") == "코"
    inhaler = {"dosage_forms": ["터부헬러"], "key": "풀미코트터부헬러200㎍/dose"}
    assert not dr.DrugRefIndex._route_ok(inhaler, {"name": "나리타점비액", "dosage_form": "점비액"})
    assert dr.DrugRefIndex._route_ok(inhaler, {"name": "풀미칸분무용현탁액", "dosage_form": "흡입제"})
    assert dr.DrugRefIndex._route_ok(inhaler, {"name": "풀미코트터부헬러", "dosage_form": None})


def _permit_index(rows):
    from app.services.guide import permit_ingredient_index as pi

    return pi, pi.PermitIngredientIndex(
        [pi.PermitItem(seq, name, frozenset(ings), tuple(codes)) for seq, name, ings, codes in rows]
    )


def test_brand_only_name_with_unrelated_insurance_code_is_mismatch():
    """이름에 성분 낱말이 없어도 허가 품목 상표로 성분이 정해지고 보험코드 품목과 성분이 무관하면 불일치 (당뇨약 정보 연결 방지)."""
    pi, idx = _permit_index(
        [
            ("1", "후코날캡슐50밀리그램(플루코나졸)", {"플루코나졸"}, ["111"]),
            ("2", "글리시타메트엑스알서방정50/500밀리그램", {"시타글립틴", "메트포르민"}, ["222"]),
        ]
    )
    assert idx.lookup({"name": "후코날캡슐", "insurance_code": "222"})[2] == pi.CODE_NAME_MISMATCH
    assert idx.lookup({"name": "후코날캡슐50밀리그램", "insurance_code": "111"})[2] == "code"


def test_same_brand_other_strength_name_with_own_code_is_not_mismatch():
    """이름이 같은 상표·같은 성분의 다른 함량 품목과 먼저 맞아도 보험코드 품목이 그 상표면 정상 처방 (불일치 아님)."""
    pi, idx = _permit_index(
        [
            ("1", "스로펜정(이부프로펜) 수출명:Korus Ibuprofen Tab.", {"이부프로펜"}, ["111"]),
            ("2", "스로펜정400mg(이부프로펜)(수출용)", {"이부프로펜"}, []),
            ("3", "프레졸(에이액)", {"에이액"}, ["333"]),
            ("4", "프레졸(비)액(탄산수소나트륨)", {"탄산수소나트륨"}, ["444"]),
        ]
    )
    assert idx.lookup({"name": "스로펜정", "insurance_code": "111"})[2] == "code"
    # 같은 이름의 성분이 다른 제품은 그대로 불일치
    assert idx.lookup({"name": "프레졸", "insurance_code": "444"})[2] == pi.CODE_NAME_MISMATCH


# ---------------------------------------------------------------- 공통 출력 처리 (전체 약 공통 규칙)
def test_medium_taboo_list_stays_one_block():
    """110~300자 금기 목록은 한 블록: 같은 머리말이 두 번 나오고 주의 칸을 하나 더 차지하던 문제 (개선본 9/27장)."""
    conds = [f"조건{i}이 있는 경우" for i in range(12)]
    one = tn.render(conds, True)
    assert 110 < len(one) <= tn.SPLIT_LONG
    assert tn.render_chunks(conds, True, 2) == [one]


@pytest.mark.parametrize(
    ("text", "want"),
    [
        ("상처 또는 점막부위", "상처 또는 점막부위"),  # 사람이 아닌 부위 항목도 버리지 않음
        ("넓은 부위(체표면적의 10% 이상)", "넓은 부위(체표면적의 10% 이상)"),
        ("소아", "소아인 경우"),  # 나이 숫자 없는 대상 항목
        ("신생아 및 미숙아", "신생아 및 미숙아인 경우"),
        (
            "크롬 친화 세포종 환자: 심각한 고혈압을 유발할 수 있으므로 사용해서는 안된다.",
            "크롬 친화 세포종이 있는 경우",
        ),
        ("녹내장 환자(항콜린 작용에 의해 안(눈)압이 상승되어 녹내장이 악화될 수 있다)", "녹내장이 있는 경우"),
        (
            "프로락틴분비종양 환자(프로락틴선종)(항도파민 작용에 의해 프로락틴 분비가 촉진될 수 있다.)",
            "프로락틴분비종양이 있는 경우(프로락틴선종)",
        ),
        ("울혈성 심부전 환자 (NYHA II - IV)", "울혈성 심부전이 있는 경우(NYHA II - IV)"),
    ],
)
def test_taboo_items_that_were_dropped_are_now_kept(text, want):
    assert tn._condition(text, "정") == want


def test_colon_tail_with_more_condition_is_not_cut():
    """콜론 뒤가 조건(중단 후 14일 이내 등)을 더 말하면 자르지 않는다: 잘린 조건으로 LLM의 '끊은 뒤 14일' 문장이 지워지던 회귀."""
    t = "MAO 저해제를 투여 중인 환자 : 이 약과 MAO 저해제를 병용투여하거나 이 약 투여 중단 후 14일 이내에 MAO저해제를 투여하는 것은 금기"
    assert tn._condition(t, "정") != "MAO 저해제를 투여 중인 경우"


def test_taboo_explanation_and_reference_parens_still_dropped():
    assert tn._condition("중등도 ~ 중증의 간장애 환자(11. 기타항 참조)", "정") == "중등도 ~ 중증의 간장애가 있는 경우"
    assert (
        tn._condition("신부전 환자(크레아티닌 청소율 <30 mL/min)", "정")
        == "신부전(크레아티닌 청소율 <30 mL/min)이 있는 경우"
    )


def test_combined_use_term_is_not_doubled():
    from app.services.guide import final_guards as fg

    g = {"medications": [{"cautions": ["QTc 간격을 지연시키는 약물을 병용투여중인 경우에는 이 약을 먹이지 마세요."]}]}
    fg.plain_terms(g)
    c = g["medications"][0]["cautions"][0]
    assert "함께 사용 투여" not in c and "함께 사용 중인" in c


def test_frequency_found_through_permit_spelling(monkeypatch):
    """LLM 쉬운 말('졸림')과 원문 표기('졸음 0.8')가 달라도 빈도를 찾는다: 1% 미만이면 '드물게' 문장으로."""
    permit = "1 % 미만으로 보고된 이상반응 신경계 졸음 0.8 두통 0.6 소화기계 구강건조증 1.7"
    monkeypatch.setattr(lf, "_permit_text", lambda med: permit)
    assert lf.side_effect_frequency(permit, "졸림") == "rare_only"
    out = {"medications": [_card(se=["졸림"], cautions=["열이 나면 진료받아요."])]}
    lf._fix_side_effects(out, {1: UNREVIEWED_HEADER}, {1: {"name": "x"}}, set())
    card = out["medications"][0]
    assert card["common_side_effects"] == []
    assert card["cautions"][-1] == "드물게 나타날 수 있는 증상: 졸림"
    assert not any("얼마나 흔한지" in c for c in card["cautions"])


def test_listed_side_effect_note_does_not_claim_missing_frequency(monkeypatch):
    """원문에 빈도 표기가 있는데 그 증상의 빈도를 못 짚으면 '적혀 있지 않아요'라고 하지 않는다. 빈도 표기가 아예 없을 때만 그 문장."""
    monkeypatch.setattr(lf, "_permit_text", lambda med: "흔하게: 두통. 그 밖에 보고된 증상: 구갈")
    out = {"medications": [_card(se=["입마름"], cautions=[])]}
    lf._fix_side_effects(out, {1: UNREVIEWED_HEADER}, {1: {"name": "x"}}, set())
    assert out["medications"][0]["cautions"] == ["허가정보에 적힌 부작용: 입마름"]


def test_code_name_mismatch_caution_states_real_reason():
    out = {"medications": [_card(1, cautions=["지어낸 금기예요."]), _card(2, cautions=["지어낸 금기예요."])]}
    lf._limit_without_official(out, {1: "", 2: ""}, {}, {1})
    assert out["medications"][0]["cautions"][0] == lf.CODE_NAME_MISMATCH_CAUTION
    assert "찾지 못해" not in out["medications"][0]["cautions"][0]
    assert out["medications"][1]["cautions"][0] == lf.NO_OFFICIAL_CAUTION


def test_cough_water_tip_excluded_under_6_months() -> None:
    from app.services.guide.generator import assemble

    meds = [{"medication_id": 1, "name": "코푸시럽", "ingredient": "ambroxol", "route": "내복", "dosage_form": "시럽"}]
    rx = {"prescription_id": 1, "prescription_date": "2026-12-01", "diagnosis_user_input": "감기"}

    under_6m = assemble(
        {"age_months": 5, "allergies": []},
        rx,
        meds,
        llm=None,
        disease_group="cold_bronchitis",
        home_care_template={"template_id": "none", "sections": []},
    )
    over_6m = assemble(
        {"age_months": 6, "allergies": []},
        rx,
        meds,
        llm=None,
        disease_group="cold_bronchitis",
        home_care_template={"template_id": "none", "sections": []},
    )

    assert "cough.water" not in {t["template_item_id"] for t in under_6m["with_this_medicine"]}
    assert "cough.water" in {t["template_item_id"] for t in over_6m["with_this_medicine"]}


@pytest.mark.parametrize(("birth", "young"), [("2026-07-10", True), ("2026-01-10", True), ("2025-11-01", False)])
def test_enteritis_age_conditions_also_apply_to_focus_points(birth: str, young: bool) -> None:
    """#171 리뷰: 생활 안내에만 나이 조건(이온음료 6개월부터, 자극적 음식 12개월부터)을 달아 관리 포인트로 같은 문장이 나갔다.
    관리 포인트도 손 씻기처럼 나이별로 나눠, 경구수액·평소처럼 먹이기는 모든 나이에 남긴다. 처방일 기준 5개월, 11개월, 13개월."""
    from app.services.guide.service import generate_guide
    from app.services.guide.view import to_view

    rx = {"prescription_id": 1, "prescription_date": "2026-12-14", "diagnosis_user_input": "장염"}
    meds = [{"medication_id": 1, "name": "유산균", "route": "ORAL", "dosage_form": "POWDER"}]
    guide = generate_guide({"birth_date": birth}, rx, meds, references={}, call_llm=lambda s, u: "{}")
    focus = [a for f in guide["focus_points"] for a in f["actions"]]
    life = to_view(guide)["life"]
    shown = " ".join([*focus, *life])
    assert ("이온음료" in shown) is (birth != "2026-07-10")  # 6개월부터
    assert ("자극적" in shown) is not young  # 12개월부터
    assert any("경구수액" in a for a in focus)


@pytest.mark.parametrize(
    ("med", "expected"),
    [
        ({"name": "모닝엘시럽", "insurance_code": "670502541"}, "변비약이에요."),
        ({"name": "모닝엘시럽", "insurance_code": None}, "변비약이에요."),
        ({"name": "조제시럽", "insurance_code": None}, None),
    ],
)
def test_drug_type_sentence_uses_permit_data_only(med, expected):
    assert lf._drug_type_sentence(med) == expected


@pytest.mark.parametrize(
    ("label", "expected"),
    [("항생제", "항생제예요."), ("가래약(거담제)", "가래약이에요."), ("코 막힘약", "코 막힘약이에요.")],
)
def test_drug_type_sentence_wording(monkeypatch, label, expected):
    from app.services import drug_lookup

    found = drug_lookup.Efficacy(label, "name_lookup", "exact")
    monkeypatch.setattr(drug_lookup, "efficacy_for", lambda *_: found)
    assert lf._drug_type_sentence({"name": "가"}) == expected


def _purpose(ref="", mismatch=None):
    out = {"medications": [{"medication_id": 1, "purpose": "LLM이 쓴 말"}]}
    med = {"medication_id": 1, "name": "모닝엘시럽", "insurance_code": "670502541"}
    lf._limit_without_official(out, {1: ref}, {}, mismatch, {1: med})
    return out["medications"][0]


def test_no_official_reference_still_tells_drug_type():
    card = _purpose()
    assert card["purpose"] == "변비약이에요."
    assert card["cautions"][0] == lf.NO_OFFICIAL_CAUTION


def test_drug_type_gives_way_to_pharmacy_text_and_mismatch():
    assert _purpose("약국 안내(약봉투): [하제] 변을 부드럽게 해요")["purpose"] == "변을 부드럽게 해요"
    assert _purpose(mismatch={1})["purpose"] == lf.NO_OFFICIAL_PURPOSE


def test_permit_age_taboo_at_most_includes_that_age(monkeypatch):
    """'1세 이하의 영아'는 만 1세(12-23개월)까지 금기다. 소아 6차 train 18번 더마톱크림(22개월)에서
    unknown_age로 분류돼 금기 목록에서도 나이 금기 규칙에서도 빠졌다 (6번 생성 모두, 채점 S3 3/3 위반)."""
    from app.services.guide import service

    taboo = "1) 세균.진균.바이러스.동물성 피부감염증 환자 6) 1세 이하의 영아"
    item = {"text": "1세 이하의 영아", "section": "투여 금기", "co_medication": False}
    assert tn.classify(item, 22, [], "CREAM")["class"] == "applies"
    assert tn.classify(item, 8, [], "CREAM")["class"] == "applies"
    assert tn.classify(item, 24, [], "CREAM")["class"] == "not_applicable"  # 만 2세부터 해당 없음
    assert tn.classify(item, None, [], "CREAM")["class"] == "unknown_age"  # 나이를 모르면 단정하지 않음

    monkeypatch.setattr(tn, "full_contraindication", lambda med: taboo)
    age = lf._permit_age_taboo(f"투여 금기: {taboo}", 22, [], {"dosage_form": "CREAM"}, False)
    assert age is not None and (age.limit, age.op) == ("1세", "이하")
    assert age.sentence == "허가정보상 1세 이하에게는 쓰지 않는 약이에요."
    assert lf._permit_age_taboo(f"투여 금기: {taboo}", 24, [], {"dosage_form": "CREAM"}, False) is None

    # 약사 확인 이유도 원문 기준 말(이하)로. '1세 미만'이라고 하면 22개월 아이에게 맞지 않는다
    card = {"medication_id": 1, "cautions": ["바르는 곳을 깨끗이 해요."], "pharmacist_check": {"needed": False}}
    out = service.apply_reference_age_taboos({"medications": [card]}, {1: age})["medications"][0]
    assert out["cautions"][0] == age.sentence
    assert "1세 이하" in out["pharmacist_check"]["reason"] and "미만" not in out["pharmacist_check"]["reason"]
    # 이미 '1세 이하'를 말한 카드에는 같은 문장을 또 넣지 않는다
    said = {"medication_id": 1, "cautions": ["1세 이하 영아에게는 쓰지 않아요."], "pharmacist_check": {"needed": False}}
    again = service.apply_reference_age_taboos({"medications": [said]}, {1: age})["medications"][0]
    assert again["cautions"] == ["1세 이하 영아에게는 쓰지 않아요."]


def test_permit_age_taboo_reason_reaches_final_guide(monkeypatch):
    """허가 원문 나이 금기는 최종 가이드의 주의 맨 앞과 약사 확인 이유에 모두 남는다.
    예전에는 LLM 답 모양 카드에 최종 모양 칸(pharmacist_check)으로 써서 이유가 버려졌다."""
    from app.services.guide.service import generate_guide
    from app.services.guide.unreviewed_drug_reference import UNREVIEWED_HEADER

    taboo = "1) 세균.진균.바이러스.동물성 피부감염증 환자 6) 1세 이하의 영아"
    monkeypatch.setattr(tn, "full_contraindication", lambda med: taboo)
    med = {"medication_id": 1, "name": "가상크림", "dosage_form": "CREAM", "route": "EXTERNAL", "dose_per_time": None,
           "unit": None, "daily_count": 2, "total_days": 7, "as_needed": False, "max_daily_count": None,
           "usage": "환부에 얇게 도포"}  # fmt: skip
    raw = {"summary": "오늘 처방 약이에요.", "home_care_picks": [],
           "medications": [{"medication_id": 1, "purpose": "피부염을 가라앉히는 약이에요.", "how_to_give": ["얇게 발라요."],
                            "cautions": ["피부가 따가우면 멈추고 진료받아요."], "common_side_effects": [], "storage": None,
                            "pharmacist_check_needed": False, "pharmacist_check_reason": None}]}  # fmt: skip
    child = {"birth_date": "2025-02-13", "weight_kg": None, "allergies": None}  # 2026-12-13 기준 22개월
    p = {
        "prescription_id": 1,
        "prescription_date": "2026-12-13",
        "diagnosis_user_input": "기저귀 피부염",
        "symptom_notes": None,
    }
    ref = {1: f"{UNREVIEWED_HEADER} 발췌, 품목 가상크림] 투여 금기: {taboo}"}
    guide = generate_guide(child, p, [med], call_llm=lambda s, u: raw, references=ref)
    card = guide["medications"][0]
    assert card["cautions"][0] == "허가정보상 1세 이하에게는 쓰지 않는 약이에요."
    assert card["pharmacist_check"]["needed"] and "1세 이하" in card["pharmacist_check"]["reason"]


@pytest.mark.parametrize("llm_reason", [None, ""])
def test_duplicate_ingredient_without_llm_reason_keeps_pharmacist_check(monkeypatch, llm_reason):
    """같은 성분 약 둘(에이씰린캡슐 + 맥시썰탐정, 둘 다 아목시실린)에 LLM이 이유를 쓰지 않아도, 원문 요약 안내를
    출처 배지로 뺀 뒤 '함께 처방된 약과 같은 성분' 이유가 경고로 남는다 (#206 리뷰)."""
    from app.services.guide import service
    from app.services.guide.view import SOURCE_NOTE, split_source_note

    monkeypatch.setattr(service, "dur_age_alerts", lambda refs, months: {})
    out = {"medications": [_card(1, check=True, reason=llm_reason), _card(2, check=False, reason=llm_reason)]}
    meds = [
        {"medication_id": 1, "name": "에이씰린캡슐", "ingredient": "amoxicillin"},
        {"medication_id": 2, "name": "맥시썰탐정", "ingredient": "amoxicillin/sulbactam"},
    ]
    refs = {i: "[식약처 원문 요약]" for i in (1, 2)}
    lf._fix_pharmacist_check(out, {m["medication_id"]: m for m in meds}, refs, {"allergies": None}, meds, 36)
    guide = {
        "medications": [
            {
                "medication_id": c["medication_id"],
                "pharmacist_check": {"needed": True, "reason": c["pharmacist_check_reason"]},
            }
            for c in out["medications"]
        ]
    }
    service.finalize_pharmacist_reasons(guide)
    for card in guide["medications"]:
        rest, note = split_source_note(card["pharmacist_check"]["reason"])
        assert note == SOURCE_NOTE
        assert rest and "같은 성분" in rest


def test_duplicate_reason_is_not_added_when_llm_already_wrote_one(monkeypatch):
    from app.services.guide import service

    monkeypatch.setattr(service, "dur_age_alerts", lambda refs, months: {})
    reason = "함께 처방된 해열제와 같은 성분이 겹쳐요."
    out = {"medications": [_card(1, check=True, reason=reason), _card(2, check=True, reason=reason)]}
    meds = [{"medication_id": i, "ingredient": "acetaminophen"} for i in (1, 2)]
    refs = {i: "[출처: 검수 문서]" for i in (1, 2)}
    lf._fix_pharmacist_check(out, {m["medication_id"]: m for m in meds}, refs, {"allergies": None}, meds, 36)
    assert [c["pharmacist_check_reason"] for c in out["medications"]] == [reason, reason]
    assert lf.DUPLICATE_REASON not in out["medications"][0]["pharmacist_check_reason"]
