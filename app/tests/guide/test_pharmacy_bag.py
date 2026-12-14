"""약봉투에 약국이 인쇄한 정보를 가이드 reference로 쓰는지. DB·LLM·네트워크 없이 돈다.

예시는 bag_23_photo(한예린, 고운피부과·교대프라자약국) 약봉투에서 읽은 값.
"""

from types import SimpleNamespace

import pytest

from app.services.guide import service
from app.services.guide.pharmacy_bag import (
    PHARMACY_PREFIX,
    SEPARATOR,
    STORAGE_CONFLICT_REASON,
    pharmacy_fields,
    pharmacy_info_from_snapshot,
    pharmacy_reference,
    storage_with_caution,
    with_pharmacy_references,
)
from app.services.guide.unreviewed_drug_reference import UNREVIEWED_HEADER
from app.services.prescriptions import efficacy_of

LOTION = {
    "category": "외용스테로이드",
    "efficacy": "피부 염증과 가려움을 줄여 주는 약입니다. 얼굴에는 바르지 마세요.",
    "looks": "흰색 로션",
    "caution": "외용",
    "storage": "실온보관",
}
CEFACLOR = {
    "category": "항생제",
    "efficacy": "세균 감염을 치료하는 약입니다. 흔들어서 복용하세요.",
    "looks": "분홍색 현탁 시럽",
    "caution": "흔들어 복용",
    "storage": "냉장보관",
}


def test_snapshot_info_is_used_only_when_name_unchanged():
    snapshot = {"name": "락티케어HC로션1%", "pharmacy_info": LOTION}
    assert pharmacy_info_from_snapshot(snapshot, "락티케어HC로션1%") == LOTION
    assert pharmacy_info_from_snapshot(snapshot, "락티케어 HC로션1%") == LOTION  # 띄어쓰기만 다르면 같은 약
    assert pharmacy_info_from_snapshot(snapshot, "리도멕스로션") is None  # 보호자가 다른 약으로 고침
    assert pharmacy_info_from_snapshot({"name": "x"}, "x") is None  # 처방전 OCR(약봉투 정보 없음)
    assert pharmacy_info_from_snapshot(None, "x") is None


def test_reference_text_keeps_pharmacy_warning():
    text = pharmacy_reference(LOTION)
    assert text.startswith(PHARMACY_PREFIX + "[외용스테로이드] 피부 염증과 가려움")
    assert "얼굴에는 바르지 마세요" in text and "보관: 실온보관" in text
    assert pharmacy_reference(None) is None


def test_pharmacy_reference_goes_first_and_others_follow():
    meds = [
        {"medication_id": 63, "pharmacy_info": LOTION},
        {"medication_id": 65, "pharmacy_info": CEFACLOR},
        {"medication_id": 64, "pharmacy_info": None},
    ]
    refs = {65: "[출처: 식약처 …] 보관: 빛을 피해 실온 보관해요.", 64: "[출처: …] 효능: 가려움"}
    out = with_pharmacy_references(refs, meds)
    assert out[63].startswith(PHARMACY_PREFIX)  # 다른 문서가 없어도 약봉투 안내만으로 '참조 정보 없음'을 면한다
    assert out[65].startswith(PHARMACY_PREFIX) and SEPARATOR + "[출처: 식약처" in out[65]
    assert out[65].index("냉장보관") < out[65].index("실온 보관")  # 약봉투 보관법이 먼저
    assert out[64] == refs[64]  # 약봉투 정보가 없는 약은 그대로
    assert refs[65].startswith("[출처")  # 원래 dict는 바꾸지 않는다


def test_fields_for_generator():
    f = pharmacy_fields(CEFACLOR)
    assert f["has_pharmacy_info"] is True and f["storage"] == "냉장보관" and f["pharmacy_caution"] == "흔들어 복용"
    assert pharmacy_fields(None) == {"pharmacy_info": None, "has_pharmacy_info": False}


def test_fields_for_generator_add_caution_storage():
    """약봉투 주의 칸의 '냉장 금지'가 보관 카드에 함께 나온다 (소아 5차 bag5_18, 3차 bag3_08·bag3_21 클래리트로마이신)."""
    assert pharmacy_fields({"storage": "실온보관", "caution": "냉장 금지"})["storage"] == "실온보관 (냉장 금지)"


# ------------------------------------------------------------------ 주의 칸의 보관 문구 (P1, 2026-12-08)


def test_caution_storage_is_added():
    assert storage_with_caution("실온보관", "냉장 금지") == "실온보관 (냉장 금지)"


def test_same_storage_is_not_repeated():
    assert storage_with_caution("냉장보관", "냉장 보관") == "냉장보관"


def test_opposite_storage_is_not_merged():
    assert storage_with_caution("냉장보관", "냉장 금지") == "냉장보관"
    assert storage_with_caution("실온보관, 냉장 금지", "냉장 보관") == "실온보관, 냉장 금지"


@pytest.mark.parametrize(
    ("storage", "caution"),
    [
        ("냉장보관", "냉장 금지"),
        ("냉장보관", "냉장보관하지 마세요"),
        ("실온보관, 냉장 금지", "냉장 보관"),  # 반대 방향도 같다
    ],
)
def test_opposite_storage_turns_on_pharmacist_check(storage, caution):
    """보관 칸과 주의 칸이 냉장을 서로 반대로 말하면 보관 칸은 그대로 두고 약사 확인 이유를 넘긴다 (#127 리뷰)."""
    f = pharmacy_fields({"storage": storage, "caution": caution})
    assert f["storage"] == storage
    assert f["pharmacy_storage_conflict"] == STORAGE_CONFLICT_REASON


@pytest.mark.parametrize(
    ("storage", "caution"),
    [
        ("실온보관", "냉장 금지"),  # 붙일 뿐 반대가 아니다
        ("냉장보관", "냉장 보관"),
        ("냉장보관", "냉장보관하지 않아도 됩니다"),  # 금지가 확실하지 않으면 반대로 보지 않는다
        ("실온보관", "개봉 후 냉장보관"),
        ("냉장보관", None),
        (None, "냉장 금지"),  # 보관 칸이 비면 약봉투 보관 카드가 아니다
    ],
)
def test_storage_without_conflict_has_no_reason(storage, caution):
    assert (
        pharmacy_fields({"storage": storage, "caution": caution, "efficacy": "해열"})["pharmacy_storage_conflict"]
        is None
    )


def test_caution_without_storage_word():
    assert storage_with_caution("실온보관", "흔들어 복용") == "실온보관"
    assert storage_with_caution("실온보관", None) == "실온보관"
    assert storage_with_caution(None, None) is None


def test_caution_alone_does_not_fill_empty_storage():
    """보관 칸이 비면 붙이지 않는다. 카드는 예전처럼 문서 보관법을 쓰고, 주의 칸 온도 문장 거르기도 그대로 돈다 (리뷰 3)."""
    assert storage_with_caution(None, "냉장 금지") is None
    assert storage_with_caution("", "냉장 금지") == ""
    assert pharmacy_fields({"storage": None, "caution": "냉장 금지"})["storage"] is None


@pytest.mark.parametrize(
    ("storage", "caution"),
    [
        ("실온보관", "냉장고에 넣지 마세요"),  # '냉장'으로 읽혀 '(냉장보관)'이 붙으면 뜻이 뒤집힌다 (리뷰 1)
        ("실온보관", "냉동하지 마세요"),  # '(냉동보관)'이 붙으면 뜻이 뒤집힌다 (리뷰 1)
        ("실온보관", "개봉 후 냉장보관"),  # '실온보관 (냉장보관)'은 어느 쪽인지 모른다 (리뷰 2)
        ("차광보관", "실온에 두지 마세요"),  # 보관 칸에 '실온'이 없어야 허용 목록을 실제로 검사한다
        ("실온보관", "냉장보관하지 않아도 됩니다"),  # 허락이지 금지가 아니다 (재리뷰)
        ("실온보관", "냉장보관하지 않으면 효과가 떨어집니다"),  # 냉장 보관하라는 뜻이다 (재리뷰)
        ("실온보관", "차광하지 않아도 됩니다"),  # '차광' 뒤에 '하지'가 오면 붙이지 않는다 (재리뷰)
        ("실온보관", "차광보관하지 않아도 됩니다"),  # 사이에 '보관'이 껴도 같다 (재리뷰 2)
    ],
)
def test_only_clear_no_fridge_and_light_are_added(storage, caution):
    """주의 칸에서는 확실한 '냉장 금지'와 '차광'만 붙인다. 문장 뜻을 확신할 수 없으면 붙이지 않는다."""
    assert storage_with_caution(storage, caution) == storage


def test_negated_fridge_sentence_is_no_fridge():
    """인쇄 글자를 그대로 붙이면 '냉장보관하지 마세요'가 '(냉장보관)'으로 붙어 뜻이 뒤집힌다."""
    assert storage_with_caution("실온보관", "냉장보관하지 마세요") == "실온보관 (냉장 금지)"
    assert storage_with_caution("실온보관", "냉장 보관하지 마십시오") == "실온보관 (냉장 금지)"
    assert storage_with_caution("냉장보관", "냉장보관하지 마세요") == "냉장보관"
    assert storage_with_caution("실온보관", "냉장 보관하지 않도록 하세요") == "실온보관 (냉장 금지)"


def test_several_caution_words_follow_label_order():
    assert storage_with_caution("실온보관", "차광, 냉장 금지") == "실온보관 (냉장 금지, 차광보관)"


def test_references_for_puts_bag_first_and_keeps_unreviewed_flag(monkeypatch):
    unreviewed = f"{UNREVIEWED_HEADER} — 식약처 허가정보 원문 발췌, 품목 X] 효능: 피부 감염"
    monkeypatch.setattr(service, "build_references_with_report", lambda meds: ({}, []))
    monkeypatch.setattr(service, "unreviewed_references", lambda meds, **_: {62: unreviewed})
    meds = [
        {
            "medication_id": 62,
            "pharmacy_info": {"category": "항생연고", "efficacy": "피부 세균 감염을 치료하는 연고입니다."},
        }
    ]
    refs = service.references_for(meds)
    assert refs[62].startswith(PHARMACY_PREFIX + "[항생연고]")
    assert UNREVIEWED_HEADER in refs[62]  # generate_guide()가 이 약의 약사 확인을 그대로 켠다


def test_dissolve_tip_dropped_for_mixed_dry_syrup_but_kept_for_powder():
    tip = "가루를 적은 양의 물에 개어 먹이고, 남은 약이 없도록 용기를 헹궈 함께 먹여 주세요."
    guide = {
        "medications": [
            {"medication_id": 65, "dosage_form": "건조시럽", "how_to_give": ["식후 30분에 먹여 주세요.", tip]},
            {"medication_id": 70, "dosage_form": "산제", "how_to_give": ["식후 30분에 먹여 주세요.", tip]},
        ]
    }
    meds = [{"medication_id": 65, "usage": "식후 30분"}, {"medication_id": 70, "usage": "식후 30분"}]
    out = service.drop_unsupported_form_tips(guide, meds, {})
    assert out["medications"][0]["how_to_give"] == ["식후 30분에 먹여 주세요."]  # 이미 물에 탄 현탁 시럽
    assert tip in out["medications"][1]["how_to_give"]  # 가루약은 기본 요령


# ------------------------------------------------------------------ 약효 분류에 약봉투 분류 넘기기 (A3)


def bag_medication(name, snapshot_name=None, info=CEFACLOR):
    return SimpleNamespace(
        name=name,
        insurance_code=None,
        unit="mL",
        ocr_value_snapshot={"name": snapshot_name or name, "pharmacy_info": info},
    )


def test_efficacy_uses_printed_bag_category():
    found = efficacy_of(bag_medication("세파클러건조시럽"))
    assert (found.label, found.source, found.match) == ("항생제", "pharmacy_bag", "printed")


def test_efficacy_ignores_bag_category_after_guardian_renamed_medication():
    found = efficacy_of(bag_medication("코푸시럽", snapshot_name="세파클러건조시럽"))
    assert found is None or found.source != "pharmacy_bag"


def test_prescription_medication_efficacy_does_not_use_bag_category():
    med = SimpleNamespace(
        name="세파클러건조시럽", insurance_code=None, unit="mL", ocr_value_snapshot={"name": "세파클러건조시럽"}
    )
    found = efficacy_of(med)
    assert found is None or found.source != "pharmacy_bag"
