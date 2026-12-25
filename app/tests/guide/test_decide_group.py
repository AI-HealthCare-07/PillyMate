"""질환군을 정하는 한 곳 (service.decide_group).

① 보호자 답 → ② 병명 낱말(빼는 낱말 포함) → ③·④ 처방 기호(match_codes)와 기호의 쉬운 병명, 기호 순서대로 → ⑤ overrides → ⑥ 남은 질문.
"""

import pytest

from app.services.chat import rag
from app.services.guide import generator, service
from app.services.guide.disease_warnings import diseases_of
from app.services.guide.kdca_home_care import kdca_home_care_template

ASK = "tooth_extraction.today"


def _rx(diagnosis: str | None = "", code: str | None = None, answers: dict | None = None) -> dict:
    rx = {"diagnosis_user_input": diagnosis, "diagnosis_extracted": code}
    if answers is not None:
        rx["guide_answers"] = answers
    return rx


@pytest.mark.parametrize(
    ("rx", "group", "reason"),
    [
        (_rx("", "K02"), "dental_care", "처방 기호 K02"),  # 치과 기호만 있으면 치과 치료 후
        (_rx("", "K021"), "dental_care", "처방 기호 K021"),  # 4자리도 앞자리로
        (_rx("", "K05"), "other", "맞는 질환군 없음"),  # 치주질환은 아이 원문이 없어 치과 치료 후에서 뺐다 (#165 리뷰)
        (_rx("유치 발치", "K00"), "tooth_extraction", "병명 낱말"),  # 발치 후가 치과 치료 후를 이긴다
        (_rx("", "K02", {ASK: True}), "tooth_extraction", "보호자 답"),
        (_rx("이 뽑았어요", "K02", {ASK: False}), "dental_care", "처방 기호 K02"),  # 보호자 답이 낱말보다 먼저
        (_rx("중이염", "K02"), "otitis_sinusitis", "병명 낱말"),  # 보호자 병명이 기호보다 먼저
        (_rx("", "B084"), "hfmd", "처방 기호의 쉬운 병명"),  # 지금처럼 쉬운 병명으로
        (_rx("", "Z29"), "other", "맞는 질환군 없음"),
        # ③·④는 같은 단계라 처방에 적힌 기호 순서로 (#165 리뷰: J00, K021이 치과 치료 후로 가던 것)
        (_rx("", "J00, K021"), "cold_bronchitis", "처방 기호의 쉬운 병명"),
        (_rx("", "K021, J00"), "dental_care", "처방 기호 K021"),
        (_rx("", "B084, J00"), "hfmd", "처방 기호의 쉬운 병명"),  # 쉬운 병명끼리는 예전처럼 기호 순서
        (_rx("감기", "K021"), "cold_bronchitis", "병명 낱말"),
    ],
)
def test_one_order_for_every_template(rx: dict, group: str, reason: str):
    d = service.decide_group(rx)
    assert (d.group, d.reason) == (group, reason)


def test_dental_code_asks_whether_a_tooth_was_pulled_until_answered():
    """치과 기호가 있으면 '오늘 이를 뽑았나요?'를 돌려준다. 답했거나 낱말로 이미 정해졌으면 묻지 않는다."""
    asked = service.decide_group(_rx("", "K02")).questions
    assert asked[0] == {"id": ASK, "question": "오늘 치과에서 이를 뽑았나요?", "group": "tooth_extraction"}
    assert [q["id"] for q in asked] == [ASK, "dental_sedation.today"]  # 수면(진정) 치료 질문은 덧붙임 것
    assert ASK not in {q["id"] for q in service.decide_group(_rx("", "K02", {ASK: False})).questions}
    assert ASK not in {q["id"] for q in service.decide_group(_rx("발치", "K02")).questions}
    assert service.decide_group(_rx("", "J00")).questions == []  # 치과 기호가 아니면 묻지 않는다


def test_exclude_words_apply_to_every_template():
    """빼는 낱말(exclude_user_input)은 그 템플릿만 막는다. 다른 질환군 낱말은 그대로 본다."""
    assert service.disease_groups_of("감기, 이 뽑아야 한대요") == ["cold_bronchitis"]


@pytest.mark.parametrize("code", ["J051", "J0510", "J05.1", "J0５1"])
def test_j051_with_cold_name_has_no_cold_template(code):
    assert "cold_bronchitis" not in service.decide_group(_rx("감기", code)).groups


@pytest.mark.parametrize("code", ["J051,H660", "J051,H650"])
def test_epiglottitis_still_checks_other_codes(code):
    """감기를 빼도 함께 적힌 다른 기호의 쉬운 병명은 본다."""
    assert service.decide_group(_rx("감기", code)).groups == ["otitis_sinusitis"]


@pytest.mark.parametrize("rx", [_rx("감기", "J00,J051"), _rx("급성 후두개염, 감기"), _rx("급성 후두 개염, 감기")])
def test_epiglottitis_drops_cold_doc(rx):
    tpl = kdca_home_care_template(rx, 36) or {}
    assert "KDCA-5423" not in tpl.get("sources", {})
    assert "cold_bronchitis" not in service.decide_group(rx).groups


def test_negated_epiglottitis_keeps_cold():
    rx = _rx("급성 후두개염 아님, 감기")
    assert service.decide_group(rx).groups == ["cold_bronchitis"]
    assert "croup" not in diseases_of(rx, 36)
    assert "KDCA-5423" in kdca_home_care_template(rx, 36)["sources"]


def test_blocked_code_keeps_named_disease():
    rx = _rx("중이염", "H669")
    assert service.decide_group(rx).groups == ["otitis_sinusitis"]
    assert "otitis" in generator.conditions_of(rx)


@pytest.mark.parametrize("rx", [_rx("크룹, 급성 후두개염"), _rx("급성 후두개염", "J050")])
def test_epiglottitis_name_drops_croup_home_care(rx):
    tpl = kdca_home_care_template(rx, 36) or {}
    assert "KDCA-5727" not in tpl.get("sources", {})


@pytest.mark.parametrize(
    ("name", "codes"),
    [
        ("크룹, 급성 후두개염", []),
        ("급성 후두개염", ["J050"]),
        ("감기", ["J00", "J051"]),
        ("급성 후두개염, 감기", []),
        ("크룹, 감기", ["J00", "J050", "J05.1"]),
    ],
)
def test_chat_drops_croup_doc_for_epiglottitis(name, codes):
    passages = rag.kdca_passages(codes, 36, False, name)
    assert not any(p.id.startswith(("K5727-", "K5423-")) for p in passages)
