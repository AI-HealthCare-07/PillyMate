"""먹이는 법 칸의 근거 없는 안내·영어 칸 이름·영문 단위 뒤 조사·회복 경과 문장의 근거 (남은 문제 102·77·127·109). LLM·API는 부르지 않는다."""

import json
import re
from pathlib import Path

import pytest

from app.services.guide import combination_notice, service
from app.services.guide import taboo_notice as tn
from app.services.guide.kdca_home_care import load_prefetched

HOW = "식후에 먹여요."
TEMPLATES = Path(service.__file__).resolve().parents[2] / "resources" / "guide" / "templates"


def test_card_field_names_are_replaced_in_how_to_give():
    texts = ["보관은 storage 칸을 확인해요.", "자세한 내용은 common_side_effects에 있어요."]
    guide = {"medications": [{"medication_id": 1, "how_to_give": texts, "cautions": []}]}
    out = service.fix_internal_field_names(guide)["medications"][0]["how_to_give"]
    assert out == ["보관은 보관 칸을 확인해요.", "자세한 내용은 흔한 부작용에 있어요."]


@pytest.mark.parametrize(
    ("name", "josa"),
    [
        ("클래리시드건조시럽250mg/5mL", "와"),
        ("클래리시드건조시럽125mg/5ml", "와"),
        ("하이드라섹산30mg", "과"),
        ("오큐메토론점안액0.02%", "와"),
        ("풀미코트터부헬러200㎍", "과"),
        ("판콜에이내복액30 mL", "와"),
        ("챔프시럽", "과"),
        ("코미시럽제", "와"),
        ("비타민C", "과"),  # 숫자 뒤 단위가 아닌 영문은 전처럼 둔다
    ],
)
def test_particle_after_unit_follows_how_it_is_read(name, josa):
    assert tn._josa(name, "과", "와") == josa
    assert combination_notice.tn is tn  # 병용 문장도 같은 함수를 쓴다


def test_course_note_has_the_same_meaning_in_its_source():
    """109: '아이에 따라 다를 수 있어요 … 다시 진료를 받으세요'의 근거가 출처로 적은 「소아 발열 대처법」(6951) 원문에 있다."""
    note = json.loads((TEMPLATES / "DATA-REF-006_common.json").read_text(encoding="utf-8"))["course_note"]
    assert (note["id"], note["source"]) == ("common.course.varies", "KDCA_FEVER")
    source = " ".join(s["text"] for s in load_prefetched()["6951"]["sections"])
    assert re.search(r"지속 기간은 원인과 아이의 연령 및 건강 상태에 따라 달라질 수 있습니다", source)
    assert "호전되지 않거나 새로운 증상이 나타나면 다시 진료받기" in source


TAKE_OUT_TIPS = [
    "시럽은 먹이기 전에 꺼내 두세요.",
    "냉장 보관한 약은 먹이기 전에 꺼내 두었다가 먹여요.",
    "냉장 보관한 시럽은 먹이기 전에 실온에 잠깐 두었다가 먹여요.",
    # #290 리뷰: 시간·'상온'·'꺼내 놓으면'처럼 말만 다른 같은 안내
    "실온에 10분 두었다가 먹여요.",
    "상온에 잠시 두었다가 먹여요.",
    "냉장고에서 미리 꺼내 놓으면 먹기 편해요.",
    "먹이기 10분 전에 냉장고에서 꺼내 두면 덜 차가워요.",
    # 다른 절에 붙은 금지·폐기 안내 때문에 요령이 남으면 안 된다
    "냉장고에서 꺼내 두었다가 먹이고 남은 약은 다시 얼리지 마세요.",
    "실온에 두었다가 먹이고 남은 약은 버리세요.",
]


@pytest.mark.parametrize("tip", TAKE_OUT_TIPS)
@pytest.mark.parametrize(
    ("reference", "kept"),
    [
        ("먹이기 전에 냉장고에서 꺼내 실온에 둔다.", True),
        ("냉장 보관한 약은 복용 전에 꺼내 두었다가 복용한다.", True),
        ("복용 30분 전에 냉장고에서 꺼낸 후 상온에 방치한다.", True),
        ("복용 전 상온에 30분 두었다가 복용한다.", True),
        ("용법: 하루 1회", False),
        ("이 약은 냉장 보관한다.", False),
        ("알약은 포장에서 꺼내 복용한다.", False),
        ("냉장고에서 꺼내 실온에 두지 않는다.", False),
    ],
)
def test_taking_out_of_fridge_needs_a_source(tip, reference, kept):
    guide = {"medications": [{"medication_id": 1, "how_to_give": [HOW, tip]}]}
    meds = [{"medication_id": 1, "name": "가상시럽", "dosage_form": "시럽", "route": "내복"}]
    out = service.drop_unsupported_form_tips(guide, meds, {1: reference})
    assert (tip in out["medications"][0]["how_to_give"]) is kept


@pytest.mark.parametrize(
    "sentence",
    [
        "냉장고에서 꺼내 두면 안 돼요.",
        "실온에 2시간 두면 약이 상할 수 있어요.",
        "상온에 1시간 두었다가 다시 냉장고에 넣지 마세요.",
        "실온에 두고 30일 안에 먹여요.",
        "실온에 두었다가 다시 냉장고에 넣지 마세요.",
        "냉장고에서 꺼내 두었다가 먹이면 안 돼요.",
        "냉장고에서 꺼내 두고 먹이지 마세요.",
        "실온에 잠시 두고 먹이면 안 돼요.",
    ],
)
def test_storage_warning_is_not_a_take_out_tip(sentence):
    """꺼내 두지 말라는 주의나 보관 기한까지 근거 없는 요령으로 보고 빼지 않는다 (#290 리뷰를 반영하며 확인)."""
    assert not service._TAKE_OUT_TIP.search(sentence)
    guide = {"medications": [{"medication_id": 1, "how_to_give": [HOW, sentence]}]}
    meds = [{"medication_id": 1, "name": "가상시럽", "dosage_form": "시럽", "route": "내복"}]
    out = service.drop_unsupported_form_tips(guide, meds, {1: "이 약은 냉장 보관한다."})
    assert sentence in out["medications"][0]["how_to_give"]


@pytest.mark.parametrize("tip", ["보관은 어린이 손이 닿지 않는 곳에서 빛을 피해 실온에 두세요.", "실온에 두세요."])
def test_plain_room_temperature_storage_is_not_a_take_out_tip(tip):
    guide = {"medications": [{"medication_id": 1, "how_to_give": ["식후에 먹여요.", tip]}]}
    meds = [{"medication_id": 1, "name": "가상시럽", "dosage_form": "시럽", "route": "내복"}]
    out = service.drop_unsupported_form_tips(
        guide, meds, {1: "차광기밀용기, 실온(1-30℃)보관. 어린이의 손이 닿지 않는 곳에 보관한다."}
    )
    assert tip in out["medications"][0]["how_to_give"]
