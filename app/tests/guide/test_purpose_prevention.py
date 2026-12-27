"""원문 효능에 없는 '예방' 주장은 '막고 치료하는'에서 빼고, 근거가 있는 말은 그대로 둔다 (5차 멘토링 AI 02, 07번)."""

import pytest

from app.services.guide import llm_answer_fixes as fixes
from app.services.guide import unreviewed_drug_reference as udr

_permit_texts = udr.default_prefetched

TREAT_ONLY = "적응증 농가진, 모낭염과 같은 세균성 피부 감염증"


def _purpose(monkeypatch, purpose: str, source: str, ref: str = "") -> str:
    monkeypatch.setattr(fixes, "_permit_efficacy", lambda med: source)
    out = {"medications": [{"medication_id": 1, "purpose": purpose}]}
    fixes._drop_ungrounded_prevention(out, {1: {}}, {1: ref})
    return out["medications"][0]["purpose"]


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ("세균 감염을 막고 치료하는 데 쓰는 연고예요.", "세균 감염을 치료하는 데 쓰는 연고예요."),
        ("세균 감염을 치료하고 예방하는 약이에요.", "세균 감염을 치료하는 약이에요."),
        ("세균 감염의 예방과 치료에 쓰는 약이에요.", "세균 감염의 치료에 쓰는 약이에요."),
        ("세균 감염의 치료와 예방에 쓰는 약이에요.", "세균 감염의 치료에 쓰는 약이에요."),
    ],
)
def test_prevention_without_source_is_dropped(monkeypatch, before, after):
    assert _purpose(monkeypatch, before, TREAT_ONLY) == after


@pytest.mark.parametrize("source", ["말라리아의 치료 및 예방", "구역 및 구토의 방지", "궤양의 치료 및 재발 억제"])
def test_grounded_prevention_is_kept(monkeypatch, source):
    text = "말라리아를 치료하고 예방하는 약이에요."
    assert _purpose(monkeypatch, text, source) == text


def test_reviewed_reference_also_counts_as_source(monkeypatch):
    text = "감염을 막고 치료하는 약이에요."
    assert _purpose(monkeypatch, text, TREAT_ONLY, "[검수] 효능: 감염의 예방 및 치료 투여 금기: 없음") == text


@pytest.mark.parametrize(
    "text",
    [
        "이식 후 거부 반응을 막는 약이에요.",
        "궤양을 치료하고 재발을 막는 약이에요.",
        "혈관이 막혀 생긴 궤양을 치료하는 약이에요.",
    ],
)
def test_other_sentences_are_untouched(monkeypatch, text):
    assert _purpose(monkeypatch, text, TREAT_ONLY) == text


def test_unknown_source_is_untouched(monkeypatch):
    text = "감염을 막고 치료하는 약이에요."
    assert _purpose(monkeypatch, text, "") == text


def test_real_permit_document_of_mentoring_case_07(monkeypatch):
    monkeypatch.setattr(udr, "default_prefetched", _permit_texts)  # 루트 conftest는 빈 파일로 본다
    med = {"medication_id": 1, "name": "베아로반연고", "insurance_code": "655604981", "item_seq": "201601618"}
    assert "농가진" in fixes._permit_efficacy(med)
    out = {"medications": [{"medication_id": 1, "purpose": "포도상구균 감염을 막고 치료하는 데 쓰는 연고예요."}]}
    fixes._drop_ungrounded_prevention(out, {1: med}, {})
    assert out["medications"][0]["purpose"] == "포도상구균 감염을 치료하는 데 쓰는 연고예요."
