from app.services.guide import service

REF = ("[출처: 식약처 허가 사용상의 주의사항, 품목기준코드 200001684] (같은 성분의 다른 제품 정보 — 제품별 차이는 약사 확인) "
       "성분: amoxicillin/clavulanate 효능: 세균 감염을 치료해요. 주의: 페니실린계에 과민반응이 있으면 먹이지 않아요.")  # fmt: skip


def test_reads_known_ingredient_from_reference():
    assert service.ingredient_from_reference(REF) == "amoxicillin/clavulanate"
    assert (
        service.ingredient_from_reference("성분: saccharomyces boulardii 효능: 정장제예요.")
        == "saccharomyces boulardii"
    )


def test_reads_ingredient_before_dur_label_or_after_pharmacy_info():
    assert service.ingredient_from_reference("성분: cefaclor 연령 금기(DUR): 신생아") == "cefaclor"
    assert service.ingredient_from_reference("성분: ibuprofen") == "ibuprofen"  # 글 끝까지
    pharmacy_first = "약국 안내(약봉투): 해열진통제 / 추가 참고: [출처: 식약처] 성분: ibuprofen 효능: 열을 내려요."
    assert service.ingredient_from_reference(pharmacy_first) == "ibuprofen"


def test_unknown_or_missing_reference_ingredient_is_ignored():
    assert service.ingredient_from_reference(None) is None
    assert service.ingredient_from_reference("[식약처 원문 발췌, 품목 x] 효능: 열을 내려요.") is None
    assert service.ingredient_from_reference("성분: unknownium 효능: 모름") is None  # INGREDIENT_RULES에 없는 key


def test_generate_guide_fills_missing_ingredient_for_allergy_rule():
    med = {"medication_id": 1, "name": "아모크라듀오시럽", "name_on_prescription": "아모크라듀오시럽",
           "dose_per_time": 5, "unit": "mL", "daily_count": 2, "total_days": 5,
           "route": "ORAL", "dosage_form": "시럽", "usage": "1일 2회"}  # fmt: skip
    rx = {"prescription_id": 1, "prescription_date": "2026-12-03", "diagnosis_user_input": "중이염"}
    guide = service.generate_guide({"birth_date": "2021-10-01", "allergies": "페니실린"}, rx, [med],
                                   references={1: REF}, call_llm=lambda *_: "x")  # fmt: skip
    check = guide["medications"][0]["pharmacist_check"]
    assert check["needed"] and "페니실린 알레르기" in check["reason"]


def test_existing_ingredient_is_not_replaced_by_reference():
    """이미 성분이 있는 약은 참고자료(퍼지로 붙은 다른 약일 수 있음)의 성분으로 바꾸지 않는다."""
    meds = [{"medication_id": 1, "ingredient": "ibuprofen"}, {"medication_id": 2, "ingredient": None}]
    out = service.fill_missing_ingredients(meds, {1: REF, 2: REF})
    assert [m["ingredient"] for m in out] == ["ibuprofen", "amoxicillin/clavulanate"]
    assert meds[1]["ingredient"] is None  # 원래 dict는 바꾸지 않는다


def test_salt_or_hydrate_name_maps_to_ingredient_key():
    """약 정보 파일 성분은 염·수화물 이름(levocetirizine hydrochloride)이라 성분 표 key로 맞춘다 (리뷰 2026-12-03)."""
    assert service.ingredient_from_reference("성분: levocetirizine hydrochloride 효능: 콧물") == "levocetirizine"
    assert service.ingredient_from_reference("성분: hydroxyzine hydrochloride 효능: 가려움") == "hydroxyzine"
    assert service.ingredient_from_reference("성분: levofloxacin hydrate 효능: 결막염") == "levofloxacin"
    combo = "성분: amoxicillin trihydrate/clavulanate potassium 효능: 세균 감염"
    assert service.ingredient_from_reference(combo) == "amoxicillin/clavulanate"
    # 성분이 달라지는 에스터 이름은 떼지 않는다: hydrocortisone butyrate는 hydrocortisone이 아니다
    assert service.ingredient_from_reference("성분: hydrocortisone butyrate 효능: 습진") == "hydrocortisone butyrate"
    assert service.ingredient_from_reference("성분: mometasone furoate monohydrate 효능: 비염") is None


def test_guessed_reference_does_not_fill_ingredient():
    """이름이 비슷해서(퍼지) 붙고 같은 제품인지 모르는 문서의 성분은 약 성분으로 쓰지 않는다 (리뷰 2026-12-03)."""
    meds = [{"medication_id": 1, "ingredient": None}, {"medication_id": 2, "ingredient": None}]
    refs = {1: REF, 2: REF}
    out = service.fill_missing_ingredients(meds, refs, guessed_ids={2})
    assert [m["ingredient"] for m in out] == ["amoxicillin/clavulanate", None]


def test_generate_guide_skips_fuzzy_unconfirmed_document(monkeypatch):
    from app.services.guide.drug_reference import Match

    ibu_ref = "[출처: 식약처] 성분: ibuprofen 효능: 열을 내려요."
    matches = {
        1: Match(1, "모르는시럽", "fuzzy", "x", 0.9, same_product=False),  # 퍼지 + 같은 제품 확인 안 됨 → 쓰지 않음
        2: Match(2, "모르는정", "fuzzy", "y", 0.9, same_product=True),  # 퍼지지만 허가 품목이 같음 → 씀
        3: Match(3, "모르는산", "permit_ingredient", "z"),  # 허가 성분 집합이 같은 문서 → 씀
    }
    monkeypatch.setattr(service, "build_references_with_report", lambda meds: ({1: ibu_ref, 2: ibu_ref, 3: ibu_ref},
                                                                            list(matches.values())))  # fmt: skip
    monkeypatch.setattr(service, "unreviewed_references", lambda meds, **_: {})
    meds = [{"medication_id": i, "name": f"모르는약{i}", "dose_per_time": 5, "unit": "mL", "daily_count": 3,
             "total_days": 5, "route": "ORAL", "dosage_form": "시럽", "usage": "1일 3회"} for i in (1, 2, 3)]  # fmt: skip
    rx = {"prescription_id": 1, "prescription_date": "2026-12-03", "diagnosis_user_input": "감기"}
    guide = service.generate_guide({"birth_date": "2021-10-01", "allergies": "이부프로펜"}, rx, meds,
                                   call_llm=lambda *_: "x")  # fmt: skip
    checks = {c["medication_id"]: c["pharmacist_check"] for c in guide["medications"]}
    assert "이부프로펜" not in (checks[1]["reason"] or "")
    assert "이부프로펜 알레르기" in checks[2]["reason"] and "이부프로펜 알레르기" in checks[3]["reason"]


def test_other_strength_of_same_ingredient_still_fills_ingredient():
    """허가 확인으로 '다른 제품'이 된 같은 성분 문서도 성분은 채운다 (락티케어 2.5% → 함량 없는 락티케어 문서)."""
    med = {"medication_id": 1, "name": "락티케어에취씨로션2.5%"}
    refs, guessed = service.references_and_guessed_ids([med])
    assert 1 not in guessed
    assert service.fill_missing_ingredients([med], refs, guessed)[0]["ingredient"]
