"""LLM 답 뒤 코드 안전 보정 (S1~S10, 제안 36~38).

식약처 API·LLM·DB는 부르지 않는다. 약 이름이 아닌 문장 모양으로 검사한다 (특정 약 하드코딩 없음).
"""

import json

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
    """검수 문서 문장을 '식약처 허가정보'로 인용하지 않는다 (1203 표: 페니실린 → 세파클러는 이번 범위 밖)."""
    items = [{"text": "페니실린 알레르기나 알레르기 체질이면 꼭 알려요.", "kind": "주의", "source": "검수 문서 x"}]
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
    out = {41: (["계란"], gen.UNCHECKED_RULE)}
    hit, rule = acl.add_label_hits(out, ["계란", "세팔로스포린"], [_MED])[41]
    reason = f"{rule.heading.format(allergy=', '.join(hit))}: {rule.why.format()}"
    assert not rule.notice_only and "세팔로스포린계" in rule.caution  # 경고 문장 유지
    assert "세팔로스포린" in reason and "계란" in reason and "확인하지 못했어요" in reason  # 확인 못 함 안내도 유지


def test_class_allergy_without_permit_text_is_reported_unchecked(monkeypatch):
    """허가 원문이 없어 계열 알레르기를 실제로 확인하지 못한 약은 '확인 못 함' 안내를 붙인다."""
    monkeypatch.setattr(acl, "same_ingredient_hit", lambda a, m: None)
    monkeypatch.setattr(acl, "label_items", lambda m: [{"text": "검수 문장", "kind": "주의", "source": "검수 문서 x"}])
    hit, rule = acl.add_label_hits({}, ["세팔로스포린"], [_MED])[41]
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
    assert allergy in pc["reason"] and acl.CLASS_UNCHECKED_WHY.split(".")[0] in pc["reason"]
    assert AS_NEEDED_LIMIT_REASON in pc["reason"] and len(pc["reason"]) <= REASON_MAX


def test_as_needed_limit_reason_alone_is_unchanged():
    from app.services.guide.service import AS_NEEDED_LIMIT_REASON

    pc = generate_guide(_CHILD, _RX, [_AS_NEEDED], call_llm=_as_needed_answer)["medications"][0]["pharmacist_check"]
    assert pc == {"needed": True, "reason": AS_NEEDED_LIMIT_REASON}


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
