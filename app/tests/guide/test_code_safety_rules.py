"""프롬프트로는 일정하게 지켜지지 않아 코드로 켜는 안전 규칙 (2026-12-01 평가 v1에서 확인).

- 간격·하루 최대 횟수가 없는 필요시 약 → 약사 확인
- 참고자료 주의 문장의 'N세 미만(이하)에게는 먹이지(쓰지) 않아요'에 아이 나이가 걸리면 → 주의 맨 앞 + 약사 확인
"""

from typing import Any

from app.services.guide import service


def _card(mid: int = 1, **kw: Any) -> dict[str, Any]:
    card = {"medication_id": mid, "cautions": [], "pharmacist_check": {"needed": False, "reason": None},
            "schedule": {"type": "fixed", "min_interval_hours": None, "max_daily_count": None}}  # fmt: skip
    card.update(kw)
    return card


def test_as_needed_without_limits_turns_on_check():
    no_limits = _card(schedule={"type": "as_needed", "min_interval_hours": None, "max_daily_count": None})
    out = service.require_check_for_as_needed_without_limits({"medications": [no_limits]})
    assert out["medications"][0]["pharmacist_check"] == {"needed": True, "reason": service.AS_NEEDED_LIMIT_REASON}


def test_as_needed_keeps_llm_reason_and_skips_complete_prescription():
    own_reason = _card(
        schedule={"type": "as_needed", "min_interval_hours": 4, "max_daily_count": None},
        pharmacist_check={"needed": True, "reason": "다른 해열제와 겹치는지 확인해 주세요."},
    )
    complete = _card(2, schedule={"type": "as_needed", "min_interval_hours": 4, "max_daily_count": 5})
    fixed = _card(3)
    out = service.require_check_for_as_needed_without_limits({"medications": [own_reason, complete, fixed]})
    checks = [c["pharmacist_check"] for c in out["medications"]]
    # LLM 이유를 두고 간격·최대 횟수 이유도 함께 둔다 (S11 후속: 다른 이유가 간격 확인 이유를 밀어내던 #152 남은 문제)
    assert checks[0] == {
        "needed": True,
        "reason": "다른 해열제와 겹치는지 확인해 주세요.; 필요할 때 먹이는 간격과 하루 최대 횟수를 약사에게 확인해 주세요.",
    }
    assert checks[1] == {"needed": False, "reason": None}
    assert checks[2] == {"needed": False, "reason": None}


REF = (
    "[출처: 식약처 허가 사용상의 주의사항] 성분: cetirizine 효능: 콧물을 줄여 주는 약이에요. "
    "주의: 6세 미만에게는 먹이지 않아요(정제). 졸릴 수 있어요. 보관: 실온 보관해요."
)


def test_label_age_taboo_found_only_when_child_is_under_limit():
    assert service.reference_age_taboos({1: REF}, age_months=50)[1] == service.LabelAgeTaboo(
        "6세", "6세 미만에게는 먹이지 않아요(정제)."
    )
    assert service.reference_age_taboos({1: REF}, age_months=80) == {}  # 6세 8개월이면 해당 없음


def test_otc_doctor_condition_is_not_a_taboo():
    otc = "주의: 만 2세 미만은 의사 지시 없이는 먹이지 않아요. 열이 3일 넘게 계속되면 진료받아요."
    assert service.reference_age_taboos({1: otc}, age_months=6) == {}


def test_apply_label_taboo_adds_caution_and_check():
    taboo = {1: service.LabelAgeTaboo("6세", "6세 미만에게는 먹이지 않아요(정제).")}
    missing = _card(cautions=["졸릴 수 있어요."])
    out = service.apply_reference_age_taboos({"medications": [missing]}, taboo)["medications"][0]
    assert out["cautions"][0] == "6세 미만에게는 먹이지 않아요(정제)."
    assert out["pharmacist_check"] == {
        "needed": True,
        "reason": service.LABEL_AGE_REASON.format(limit="6세", op="미만"),
    }


def test_apply_label_taboo_keeps_llm_wording_when_already_there():
    taboo = {1: service.LabelAgeTaboo("6세", "6세 미만에게는 먹이지 않아요(정제).")}
    kept = _card(
        cautions=["6세 미만에게는 먹이지 않는 정제예요."],
        pharmacist_check={"needed": True, "reason": "6세 미만 정제라 4세가 먹어도 되는지 물어봐 주세요."},
    )
    other = _card(pharmacist_check={"needed": True, "reason": "알레르기 확인"})
    out = service.apply_reference_age_taboos({"medications": [kept, {**other, "medication_id": 1}]}, taboo)
    first, second = out["medications"]
    assert first["cautions"] == ["6세 미만에게는 먹이지 않는 정제예요."]
    assert first["pharmacist_check"]["reason"] == "6세 미만 정제라 4세가 먹어도 되는지 물어봐 주세요."
    assert second["pharmacist_check"]["reason"] == "허가사항상 6세 미만 금기예요; 알레르기 확인"


# 검수 문서 데소덤크림0.05%의 주의 문장 (#189 리뷰: '이하'를 못 잡았다)
CREAM_REF = "주의: 1세 이하 영아에게는 쓰지 않아요. 좋아지면 그만 바르고, 2주 안에 나아지지 않으면 다시 진료받아요."


def test_label_age_taboo_at_most_includes_the_whole_year():
    # '1세 이하'는 만 1세까지: 10개월·22개월은 금기, 24개월(만 2세)은 아니다
    for months in (10, 22):
        assert service.reference_age_taboos({1: CREAM_REF}, months)[1] == service.LabelAgeTaboo(
            "1세", "1세 이하 영아에게는 쓰지 않아요.", op="이하", oral=False
        )
    assert service.reference_age_taboos({1: CREAM_REF}, 24) == {}


def test_label_age_taboo_under_is_unchanged():
    under = "주의: 1세 미만 영아에게는 먹이지 않아요."
    assert service.reference_age_taboos({1: under}, 10)[1] == service.LabelAgeTaboo(
        "1세", "1세 미만 영아에게는 먹이지 않아요."
    )
    assert service.reference_age_taboos({1: under}, 12) == {}
    assert service.reference_age_taboos({1: under}, 22) == {}


def test_label_age_reason_verb_follows_route():
    # 바르는 약은 주의 문장('쓰지 않아요')과 같은 동사로, 먹는 약은 '먹이지'로 (#189 리뷰 더마톱크림)
    cream = service.reference_age_taboos({1: CREAM_REF}, 22)
    syrup = service.reference_age_taboos({2: "주의: 2세 미만에게는 먹이지 않아요."}, 22)
    out = service.apply_reference_age_taboos({"medications": [_card(1), _card(2)]}, {**cream, **syrup})
    cream_reason, syrup_reason = (c["pharmacist_check"]["reason"] for c in out["medications"])
    assert cream_reason == "허가사항상 1세 이하에게는 쓰지 않는 약이에요. 사용하기 전에 약사에게 꼭 확인해 주세요."
    assert syrup_reason == "허가사항상 2세 미만에게는 먹이지 않는 약이에요. 복용하기 전에 약사에게 꼭 확인해 주세요."
    assert all(len(r) <= 80 for r in (cream_reason, syrup_reason))
    # 다른 이유와 이었다가 혼자 남아 긴 문장으로 되살아나도 외용 카드에서는 '쓰지'로 맞춘다
    card = {"medication_id": 1, "route": "외용", "cautions": [],
            "pharmacist_check": {"needed": True, "reason": service.LABEL_AGE_REASON.format(limit="1세", op="이하")}}  # fmt: skip
    fixed = service.fix_external_wording({"medications": [card]})["medications"][0]["pharmacist_check"]["reason"]
    assert fixed == cream_reason


def test_storage_sentences_are_dropped_from_cautions():
    card = _card(cautions=[
        "냉장 보관 표시가 있지만 보관 온도는 1~25℃예요. 냉장고에 두지 않아도 돼요.",
        "보관 이야기는 storage에 있어요.",
        "어린이 손이 닿지 않는 곳에 보관해요.",
        "설사가 심하면 멈추고 진료받아요.",
    ])  # fmt: skip
    meds = [{"medication_id": 1, "storage": "냉장 보관", "storage_from_usage": True}]
    out = service.drop_storage_from_cautions({"medications": [card]}, meds)
    assert out["medications"][0]["cautions"] == [
        "어린이 손이 닿지 않는 곳에 보관해요.",
        "설사가 심하면 멈추고 진료받아요.",
    ]


def test_pharmacy_bag_card_keeps_temperature_sentence_but_not_leaked_field_name():
    card = _card(cautions=["1~25℃에 보관해요.", "보관 이야기는 storage에 있어요."])
    meds = [{"medication_id": 1, "storage": "냉장보관", "storage_from_usage": False}]  # 약봉투 약국 보관
    out = service.drop_storage_from_cautions({"medications": [card]}, meds)
    assert out["medications"][0]["cautions"] == ["1~25℃에 보관해요."]


def test_doctor_order_condition_reason_is_dropped_for_prescribed_drug():
    """평가 v2 rx090: '의사 지시가 있어야 하는 약이니…' 이유가 처방을 의심하게 만들었다."""
    reason = "만 2세 미만은 의사 지시가 있어야 하는 약이니, 처방된 용량이 맞는지 약사에게 확인해 주세요."
    card = _card(pharmacist_check={"needed": True, "reason": reason})
    out = service.drop_prescribed_conditions({"medications": [card]})["medications"][0]
    assert out["pharmacist_check"] == {"needed": False, "reason": None}


def test_at_most_age_condition_is_dropped_when_child_is_older():
    """평가 v2 rx084: 4세 아이 크림 카드에 '1세 이하 영아에게는 쓰지 않는 약이에요'가 남았다."""
    card = _card(cautions=["1세 이하 영아에게는 쓰지 않는 약이에요.", "눈에 닿지 않게 해 주세요."])
    four = service.drop_inapplicable_age_conditions({"medications": [card]}, age_months=48)["medications"][0]
    assert four["cautions"] == ["눈에 닿지 않게 해 주세요."]
    one = _card(cautions=["1세 이하 영아에게는 쓰지 않는 약이에요."])
    kept = service.drop_inapplicable_age_conditions({"medications": [one]}, age_months=18)["medications"][0]
    assert kept["cautions"] == ["1세 이하 영아에게는 쓰지 않는 약이에요."]


def test_drug_reference_sources_are_listed():
    """약 카드 설명·주의의 근거(식약처 허가 문서)가 출처 목록에 올라가야 한다 (평가 v2 rx099·rx084)."""
    guide = {
        "status": "ok",
        "medications": [{"medication_id": 1, "name": "데소덤크림"}, {"medication_id": 2, "name": "다른 크림"}],
        "sources": [{"id": "KDCA_AD", "title": "질병관리청", "url": None, "used_for": "생활 안내"}],
    }
    refs = {
        1: "[출처: 식약처 허가 사용상의 주의사항, 품목기준코드 200404621] 성분: desonide",
        2: "[식약처 원문 발췌, 품목 다른크림] 성분: x",
        3: "[출처: 식약처 허가 사용상의 주의사항, 품목기준코드 1] 카드에 없는 약",
    }
    out = service.add_reference_sources(guide, refs)["sources"]
    assert [s["id"] for s in out] == ["KDCA_AD", "MFDS_200404621", "MFDS_RAW_다른크림"]
    assert out[1]["url"] == service.NEDRUG_ITEM_URL.format("200404621")
    assert out[1]["used_for"] == "약 설명·주의(데소덤크림)"
    assert service.add_reference_sources({"status": "fallback", "medications": []}, refs).get("sources") is None


def test_otc_condition_with_at_most_age_is_dropped():
    """PR #65 리뷰: 'N세 이하 … 의사 지시 없이'도 일반약 조건으로 뺀다."""
    card = _card(cautions=["2세 이하 영아는 의사 지시 없이 먹이지 않아요.", "열이 3일 넘게 계속되면 진료받아요."])
    out = service.drop_prescribed_conditions({"medications": [card]})["medications"][0]
    assert out["cautions"] == ["열이 3일 넘게 계속되면 진료받아요."]


def test_unreviewed_source_title_has_no_unreviewed_word():
    """PR #65 리뷰: 출처 이름에도 '검수 전'을 쓰지 않는다 (프롬프트·평가 P2와 같은 기준)."""
    guide = {"status": "ok", "medications": [{"medication_id": 2, "name": "다른 크림"}]}
    out = service.add_reference_sources(guide, {2: "[식약처 원문 발췌, 품목 다른크림] 성분: x"})["sources"]
    assert out[0]["title"] == "식약처 의약품 허가정보 원문 (품목 다른크림)"
    assert "검수" not in out[0]["title"]


def test_general_drug_allergy_reason_survives_unrelated_child_allergy():
    """PR #65 리뷰: 아이 알레르기(우유)와 상관없는 '이 약 성분 알레르기' 확인은 약 정보에 과민 내용이 있으면 남긴다."""
    general = "이 약 성분에 알레르기가 있었는지 약사에게 확인해 주세요."
    named = "우유 알레르기가 있으니 약사에게 알려 주세요."
    cards = [_card(1, pharmacist_check={"needed": True, "reason": general}),
             _card(2, pharmacist_check={"needed": True, "reason": named}),
             _card(3, pharmacist_check={"needed": True, "reason": general})]  # fmt: skip
    refs = {1: "주의: 이 약에 과민반응이 있었으면 먹이지 않아요.", 2: "주의: 과민반응", 3: "주의: 졸릴 수 있어요."}
    out = service.drop_unsupported_allergy_reasons({"medications": cards}, ["우유"], refs, set())["medications"]
    assert out[0]["pharmacist_check"] == {"needed": True, "reason": general}
    assert out[1]["pharmacist_check"] == {"needed": False, "reason": None}  # 우유 이야기가 약 정보에 없음
    assert out[2]["pharmacist_check"] == {"needed": False, "reason": None}  # 약 정보에 알레르기·과민 내용 없음


def test_korean_allergy_name_is_supported_by_english_ingredient_in_reference():
    """참고자료 성분이 영어(ibuprofen)라 한글 알레르기 이름(이부프로펜)이 글자로 없어도 근거로 본다 (2026-12-03 점검)."""
    reason = "이부프로펜 알레르기가 있어 먹여도 되는지 확인이 필요해요"
    cards = [_card(1, pharmacist_check={"needed": True, "reason": reason}),
             _card(2, pharmacist_check={"needed": True, "reason": "우유 알레르기가 있어요"})]  # fmt: skip
    refs = {1: "성분: ibuprofen 효능: 해열제예요.", 2: "성분: ibuprofen 효능: 해열제예요."}
    out = service.drop_unsupported_allergy_reasons({"medications": cards}, ["이부프로펜", "우유"], refs, set())
    assert out["medications"][0]["pharmacist_check"] == {"needed": True, "reason": reason}
    assert out["medications"][1]["pharmacist_check"] == {"needed": False, "reason": None}


def test_allergy_ingredient_support_uses_same_component_rule_not_substring():
    """근거 판정도 알레르기 규칙과 같은 성분 단위 비교(generator.has_allergy_ingredient)를 쓴다.

    'ibuprofen'은 'dexibuprofen' 안에 글자로 있지만, 이부프로펜↔덱시부프로펜은 검수 전 계열 짝이라 근거로 보지 않는다.
    복합제는 한 성분 알레르기면 근거, 복합제 key 알레르기(클라불란산)는 단일 성분 약의 근거가 아니다.
    """
    ibu = "이부프로펜 알레르기가 있어 먹여도 되는지 확인이 필요해요"
    amox = "아목시실린 알레르기가 있어 먹여도 되는지 확인이 필요해요"
    clav = "클라불란산 알레르기가 있어 먹여도 되는지 확인이 필요해요"
    cards = [_card(1, pharmacist_check={"needed": True, "reason": ibu}),
             _card(2, pharmacist_check={"needed": True, "reason": amox}),
             _card(3, pharmacist_check={"needed": True, "reason": clav})]  # fmt: skip
    refs = {1: "성분: dexibuprofen 효능: 열을 내려요.", 2: "성분: amoxicillin/clavulanate 효능: 세균 감염을 치료해요.",
            3: "성분: amoxicillin 효능: 세균 감염을 치료해요."}  # fmt: skip
    allergies = ["이부프로펜", "아목시실린", "클라불란산"]
    out = service.drop_unsupported_allergy_reasons({"medications": cards}, allergies, refs, set())["medications"]
    assert out[0]["pharmacist_check"] == {"needed": False, "reason": None}  # 덱시부프로펜: 계열 짝 없음
    assert out[1]["pharmacist_check"] == {"needed": True, "reason": amox}  # 복합제에 든 한 성분
    assert out[2]["pharmacist_check"] == {"needed": False, "reason": None}  # 복합제 key → 단일 성분 약


def test_allergy_support_ignores_drug_name_prefix_words():
    """'사카로스'(설탕) 알레르기는 정장제 성분(saccharomyces boulardii)의 근거가 아니다 (리뷰 2026-12-03)."""
    reason = "사카로스 알레르기가 있어 먹여도 되는지 확인이 필요해요"
    cards = [_card(1, pharmacist_check={"needed": True, "reason": reason})]
    refs = {1: "성분: saccharomyces boulardii 효능: 장을 편하게 해요."}
    out = service.drop_unsupported_allergy_reasons({"medications": cards}, ["사카로스"], refs, set())
    assert out["medications"][0]["pharmacist_check"] == {"needed": False, "reason": None}


def test_unsure_fridge_sentence_is_dropped_for_printed_fridge():
    """용법에 '냉장보관'이 인쇄된 약: '냉장 보관하지 않…' 문장은 금지 쪽으로 읽어 뺀다 (HEAD 동작 유지, Task 3 재리뷰).

    약봉투 카드는 확실한 금지만 붙이지만(좁게), 가이드 문장 검사는 확실하지 않으면 빼야 안전하다(넓게).
    """
    card = _card(how_to_give=[
        "식후에 먹여요.",
        "냉장 보관하지 않아도 돼요.",
        "냉장 보관하지 않고 실온에 둬요.",
        "냉장고에 보관해요.",
    ])  # fmt: skip
    meds = [{"medication_id": 1, "storage": "냉장보관", "storage_from_usage": True}]
    out = service.drop_storage_sentences_unlike_usage({"medications": [card]}, meds)
    assert out["medications"][0]["how_to_give"] == ["식후에 먹여요.", "냉장고에 보관해요."]


def test_otc_condition_wording_supervision_is_dropped():
    """6차 train 18번 카네스텐크림 원문 '의사의 지시와 감독을 받지 않고 2세 이하의 영아에…'도 일반약 조건이다."""
    for text in [
        "의사의 지시와 감독을 받지 않고 2세 이하의 영아에 투여하지 않습니다.",
        "2세 이하 영아에게는 의사의 지시·감독 없이 쓰지 않아요.",
        "만 2세 미만은 의사의 감독 없이 쓰지 않아요.",
    ]:
        assert service._otc_age_condition(text), text
        card = _card(cautions=[text, "눈에 닿지 않게 해 주세요."])
        out = service.drop_prescribed_conditions({"medications": [card]})["medications"][0]
        assert out["cautions"] == ["눈에 닿지 않게 해 주세요."], text


def test_absolute_age_taboo_in_same_sentence_as_otc_condition_is_kept():
    """한 문장에 그냥 금기와 일반약 조건이 같이 있으면 문장째 빼지 않는다 (그냥 금기까지 사라지던 문제)."""
    for text in [
        "1세 미만은 먹이지 않고, 2세 미만은 의사 지시 없이 먹이지 않아요.",
        "1세 미만은 먹이지 않고 2세 미만은 의사 지시 없이 먹이지 않아요.",
        "2세 미만은 의사 지시 없이 먹이지 않고, 1세 미만에게는 쓰지 않아요.",
    ]:
        assert not service._otc_age_condition(text), text
        card = _card(cautions=[text])
        out = service.drop_prescribed_conditions({"medications": [card]})["medications"][0]
        assert out["cautions"] == [text], text
    # 나이만 늘어놓은 앞 절은 그냥 금기가 아니다 → 예전처럼 일반약 조건으로 뺀다
    assert service._otc_age_condition("만 2세 미만의 영아, 만 7세 미만은 의사 지시 없이 먹이지 않아요.")


def test_reference_age_taboo_reads_absolute_clause_of_mixed_sentence():
    """섞인 문장에서 참고자료 나이 금기는 그냥 금기 쪽 나이(1세)로 잡는다. 일반약 조건 쪽(2세)이 아니다."""
    ref = "2세 미만은 의사 지시 없이 먹이지 않고, 1세 미만에게는 먹이지 않아요."
    assert service.reference_age_taboos({1: ref}, age_months=8)[1].limit == "1세"
    assert service.reference_age_taboos({1: ref}, age_months=18) == {}


# ------------------------------------------------------------------ 커밋 1: 옮긴 최대 횟수의 약사 확인 유지
def _fake_llm_for_as_needed(mid: int = 1, *, check_needed: bool = False, reason: str | None = None):
    def call_llm(_system: str, _user: str) -> dict[str, Any]:
        return {
            "summary": "열이 날 때만 먹이는 해열제예요.",
            "medications": [
                {
                    "medication_id": mid,
                    "purpose": "열을 내려 주는 해열제예요.",
                    "how_to_give": ["열이 날 때 4시간 이상 간격을 두고 먹여요."],
                    "cautions": [],
                    "common_side_effects": [],
                    "storage": "실온에 보관해요.",
                    "pharmacist_check_needed": check_needed,
                    "pharmacist_check_reason": reason,
                }
            ],
            "home_care_picks": [],
        }

    return call_llm


def _guide_inputs_med(
    *,
    as_needed: bool = True,
    max_daily_count: int | None = 3,
    snapshot: dict[str, Any] | None = None,
    usage: str = "발열 시 4시간 이상 간격",
):
    from datetime import date
    from types import SimpleNamespace

    from app.services.prescriptions import guide_inputs

    child = SimpleNamespace(birth_date=date(2022, 1, 1), weight_kg=15.0, allergies=[])
    prescription = SimpleNamespace(
        id=1,
        prescription_date=date(2026, 12, 16),
        hospital_name="테스트소아과",
        diagnosis_user_input="감기",
        symptom_notes=None,
        source_type="PRESCRIPTION",
        diagnosis_extracted=None,
    )
    med = SimpleNamespace(
        id=1,
        name="신비아시럽",
        insurance_code=None,
        item_seq=None,
        ingredient="아세트아미노펜",
        dose_per_time=5.0,
        unit="mL",
        daily_count=None if as_needed else 3,
        total_days=3,
        as_needed=as_needed,
        max_daily_count=max_daily_count,
        usage=usage,
        route=SimpleNamespace(value="ORAL"),
        dosage_form=SimpleNamespace(value="SYRUP"),
        ocr_value_snapshot=snapshot,
    )
    return guide_inputs(child, prescription, [med])


def test_unchecked_moved_max_count_keeps_pharmacist_check():
    """옮긴 최대 횟수(신뢰도 0.79)를 고치지 않고 확정하면 간격이 있어도 약사 확인 이유가 남는다."""
    snapshot = {
        "name": "신비아시럽",
        "max_daily_count": 3,
        "usage": "발열 시 4시간 이상 간격",
        "field_confidence": {"name": 0.99, "max_daily_count": 0.79, "usage": 0.99},
    }
    child, rx, meds = _guide_inputs_med(as_needed=True, max_daily_count=3, snapshot=snapshot)
    assert meds[0]["max_count_unsure"] is True
    ref = "[출처: 식약처 허가 사용상의 주의사항] 성분: acetaminophen 효능: 열을 내려요. 보관: 실온 보관해요."
    guide = service.generate_guide(child, rx, meds, references={1: ref}, call_llm=_fake_llm_for_as_needed())
    check = guide["medications"][0]["pharmacist_check"]
    assert check["needed"] is True
    assert check["reason"] == service.AS_NEEDED_LIMIT_REASON


def test_unchecked_moved_max_count_does_not_duplicate_reason_or_add_unreviewed():
    """식약처 원문 약 + 약봉투 불일치가 겹쳐도 간격·최대 횟수 이유가 두 번 나오거나 원문 이유가 불필요하게 섞이지 않는다."""
    snapshot = {
        "name": "신비아시럽",
        "max_daily_count": 3,
        "usage": "발열 시 4시간 이상 간격",
        "field_confidence": {"name": 0.99, "max_daily_count": 0.79, "usage": 0.99},
        "pill_bag": {"name": "신비아시럽", "dose_per_time": 6.0, "total_days": 3, "as_needed": True},
    }
    child, rx, meds = _guide_inputs_med(as_needed=True, max_daily_count=3, snapshot=snapshot)
    ref = f"{service.UNREVIEWED_HEADER}] 성분: acetaminophen 효능: 열을 내려요. 보관: 실온 보관해요."
    guide = service.generate_guide(child, rx, meds, references={1: ref}, call_llm=_fake_llm_for_as_needed())
    reason = guide["medications"][0]["pharmacist_check"]["reason"]
    assert reason.count("먹이는 간격") + reason.count(service.AS_NEEDED_LIMIT_REASON) == 1
    assert service.UNREVIEWED_REASON not in reason
    assert "원문 요약" not in reason


def test_edited_max_count_does_not_add_reason():
    """보호자가 옮긴 최대 횟수 3을 4로 고쳐 확정하면 max_count_unsure가 꺼지고 이유도 붙지 않는다."""
    snapshot = {
        "name": "신비아시럽",
        "max_daily_count": 3,
        "usage": "발열 시 4시간 이상 간격",
        "field_confidence": {"name": 0.99, "max_daily_count": 0.79, "usage": 0.99},
    }
    child, rx, meds = _guide_inputs_med(as_needed=True, max_daily_count=4, snapshot=snapshot)
    assert meds[0]["max_count_unsure"] is False
    ref = "[출처: 식약처 허가 사용상의 주의사항] 성분: acetaminophen 효능: 열을 내려요. 보관: 실온 보관해요."
    guide = service.generate_guide(child, rx, meds, references={1: ref}, call_llm=_fake_llm_for_as_needed())
    assert guide["medications"][0]["pharmacist_check"] == {"needed": False, "reason": None}


def test_old_snapshot_without_field_confidence():
    """field_confidence가 없는 예전 스냅샷은 기존과 같다."""
    snapshot = {"name": "신비아시럽", "max_daily_count": 3, "usage": "발열 시 4시간 이상 간격"}
    child, rx, meds = _guide_inputs_med(as_needed=True, max_daily_count=3, snapshot=snapshot)
    assert meds[0]["max_count_unsure"] is False


def test_regular_medicine_is_not_flagged():
    """정기약은 max_daily_count 신뢰도가 낮아도 max_count_unsure가 켜지지 않는다."""
    snapshot = {
        "name": "신비아시럽",
        "max_daily_count": 3,
        "field_confidence": {"name": 0.99, "max_daily_count": 0.79},
    }
    child, rx, meds = _guide_inputs_med(as_needed=False, max_daily_count=3, snapshot=snapshot, usage="식후 30분")
    assert meds[0]["max_count_unsure"] is False
    # rule_flags 자체에도 정기약 방어가 걸리는지 확인
    meds[0]["max_count_unsure"] = True
    ref = "[출처: 식약처 허가 사용상의 주의사항] 성분: acetaminophen 효능: 열을 내려요. 보관: 실온 보관해요."
    guide = service.generate_guide(child, rx, meds, references={1: ref}, call_llm=_fake_llm_for_as_needed())
    assert guide["medications"][0]["pharmacist_check"] == {"needed": False, "reason": None}
