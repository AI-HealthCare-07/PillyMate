"""허가 원문 금기가 가이드에서 빠지던 문제 회귀 테스트 (일반화 검증 GEN_1215에서 찾음). DB·외부 API 없음.

1 알레르기 규칙이 걸린 약: 금기 목록 한 문장에 알레르기 낱말이 든 항목이 섞이면 apply_allergy_cautions가 그 문장을 통째로
  지워 간·신장애·궤양 같은 다른 금기까지 사라졌다 → 코드 금기 목록은 지우지 않고, 규칙 문장이 알리는 그 알레르기 항목만 목록에서 뺀다.
2 '중증 간장애'의 확인 낱말이 '중증'이라 LLM이 다른 '중증' 금기만 말해도 이미 말한 것으로 보았다 → 병 이름으로 확인.
3 예시 괄호 '(예: …)'의 쌍점 때문에 조건구로 바꾸지 못해 빠지던 항목 → 쌍점만 쉼표로 바꿔 다시 본다.
"""

import json
from functools import cache
from typing import Any

import pytest

from app.services.guide import taboo_notice as tn
from app.services.guide import unreviewed_drug_reference as udr
from app.services.guide.service import generate_guide


@cache
def _permit_texts() -> udr.PrefetchedSources:
    return udr.load_prefetched(udr.PREFETCHED_PATH)


@pytest.fixture
def permit_texts(monkeypatch: pytest.MonkeyPatch) -> None:
    """저장소에 든 허가 원문 파일을 쓴다 (루트 conftest는 기본으로 빈 파일로 본다)."""
    monkeypatch.setattr(udr, "default_prefetched", _permit_texts)


# ------------------------------------------------------------ 2. 확인 낱말
@pytest.mark.parametrize(
    ("item", "llm", "covered"),
    [
        ("중증 간장애 환자", ["중증 신장애가 있으면 먹지 않아요."], False),
        ("중증 간장애 환자", ["간장애가 심하면 먹지 않아요."], True),
        ("활동성 소화성 궤양 환자", ["활동성 결핵이 있으면 먹지 않아요."], False),
        ("수면 무호흡증 환자", ["술이나 다른 수면제와 함께 먹지 않아요."], False),
        ("수면 무호흡증 환자", ["수면 중 무호흡증이 있으면 먹지 않아요."], True),
        ("급성 폐쇄각녹내장 환자", ["급성 폐쇄각녹내장이 있으면 쓰지 않아요."], True),
    ],
)
def test_keys_use_condition_name_not_modifier(item, llm, covered):
    row = next(r for r in tn.plan(llm, f"투여 금기: 1) {item}", 156, [], "정", True)["items"])
    assert row["class"] == "unknown"
    assert row["already_in_llm"] is covered


# ------------------------------------------------------------ 3. 예시 괄호의 쌍점
def test_example_colon_item_becomes_condition():
    item = "정신병적 특징이 있는 우울증, 양극성 장애 또는 내인성 우울(예: 심한 우울증으로 입원 환자)이 있는 우울증 환자"
    row = tn.plan([], f"투여 금기: 1) {item}", 156, [], "정", True)["items"][0]
    assert row["class"] == "unknown"
    assert "양극성 장애" in row["condition"] and "정신병적" in row["condition"]


def test_example_colon_that_already_parsed_is_unchanged():
    row = tn.plan([], "투여 금기: 1) 심한 혈액응고이상이 있는 환자(예 : 혈우병)", 156, [], "정", True)["items"][0]
    assert row["condition"] == "심한 혈액응고이상이 있는 경우(예 : 혈우병)"  # 예전과 같은 결과


# ------------------------------------------------------------ 1. 알레르기 규칙 + 금기 목록 (생성 전체)
def _celecoxib_case() -> tuple[dict, dict, list[dict], str]:
    child = {"birth_date": "2010-12-15", "weight_kg": 62, "allergies": "아스피린"}
    prescription = {
        "prescription_id": 1,
        "prescription_date": "2026-12-15",
        "diagnosis_user_input": "무릎 통증",
        "source_type": "PRESCRIPTION",
    }
    med: dict[str, Any] = {
        "medication_id": 1,
        "name": "셀렉카정200밀리그램",
        "name_on_prescription": "셀렉카정200밀리그램",
        "insurance_code": "648103540",
        "dose_per_time": 1,
        "unit": "정",
        "daily_count": 1,
        "total_days": 7,
        "as_needed": False,
        "usage": "식후 30분",
        "route": "ORAL",
        "dosage_form": "TABLET",
    }
    answer = {
        "summary": "오늘 처방 약 1가지예요.",
        "medications": [
            {
                "medication_id": 1,
                "purpose": "관절 통증과 염증을 줄이는 약이에요.",
                "how_to_give": ["식후 30분에 1정을 먹어요."],
                "cautions": [
                    "아스피린이나 다른 소염진통제를 먹고 천식, 두드러기 같은 알레르기 반응이 있었다면 약사에게 꼭 알려 주세요.",
                    "피부 발진, 물집, 발열이 나타나면 복용을 멈추고 진료를 받아요.",
                ],
                "common_side_effects": ["소화불량"],
                "storage": "실온에 보관해요.",
                "pharmacist_check_needed": True,
                "pharmacist_check_reason": "아스피린 알레르기가 있어 확인해 주세요.",
            }
        ],
    }
    return child, prescription, [med], json.dumps(answer, ensure_ascii=False)


def test_allergy_rule_keeps_other_taboos(permit_texts):
    child, prescription, meds, answer = _celecoxib_case()
    guide = generate_guide(child, prescription, meds, call_llm=lambda s, u: answer)
    text = " ".join(guide["medications"][0]["cautions"])
    # 알레르기 규칙 문장은 그대로 있고
    assert "등록한 아스피린 알레르기" in text
    # 같은 목록에 있던 다른 금기도 남는다 (예전: 알레르기 낱말 때문에 목록 문장째 지워짐)
    for word in ("간 기능 이상", "신장 기능 이상", "궤양", "크론병"):
        assert word in text, word
    # 규칙 문장이 원문 그대로 알리는 아스피린 알레르기 항목은 목록에 다시 넣지 않고, 다른 알레르기 금기는 남긴다
    lists = [c for c in guide["medications"][0]["cautions"] if c.startswith("다음 경우")]
    assert lists and not any("아스피린" in c for c in lists)
    assert any("설폰아미드" in c for c in lists)
    # LLM이 쓴 알레르기 문장은 예전처럼 빠진다
    assert "약사에게 꼭 알려 주세요" not in text


def test_allergy_cautions_keep_code_taboo_list_only():
    from app.services.guide.service import apply_allergy_cautions

    code_list = "다음 경우에는 이 약을 먹이지 마세요: 설폰아미드에 대해 알레르기 반응을 보이는 경우, 중증 간장애. 아이가 해당하는지 모르면 먹이기 전에 약사에게 확인해 주세요."
    llm = "아스피린 알레르기가 있으니 두드러기가 생기면 멈추고 진료받아요."
    guide = {"medications": [{"medication_id": 1, "cautions": [code_list, llm]}]}
    out = apply_allergy_cautions(guide, {1: "규칙 문장."}, ["아스피린"])["medications"][0]["cautions"]
    assert out == ["규칙 문장.", code_list]


# ------------------------------------------------------------ 1-2. 조건이 하나인 코드 금기 문장 (PR #184 리뷰)
SULFA = "설폰아미드에 대해 알레르기 반응을 보이는 경우"
LLM_ALLERGY = "아스피린 알레르기가 있으니 두드러기가 생기면 멈추고 진료받아요."


def _allergy_pass(cautions: list[str]) -> list[str]:
    from app.services.guide.service import apply_allergy_cautions

    guide = {"medications": [{"medication_id": 1, "cautions": cautions}]}
    return apply_allergy_cautions(guide, {1: "규칙 문장."}, ["아스피린"])["medications"][0]["cautions"]


@pytest.mark.parametrize("oral", [True, False])
def test_single_condition_code_taboo_is_kept(oral):
    one = tn.render([SULFA], oral)  # '…경우에는 이 약을 먹이지/사용하지 마세요. 아이가 해당하는지 모르면 …'
    assert _allergy_pass([one, LLM_ALLERGY]) == ["규칙 문장.", one]


def test_single_condition_chunks_are_kept():
    # 아주 긴 목록을 칸마다 나누면 조건 하나짜리 블록이 생기고, 확인 권유는 마지막 블록에만 붙는다
    long = "중증 간장애가 있는 경우" + "(" + "가" * 300 + ")"
    chunks = tn.render_chunks([SULFA, long], True, 2)
    assert len(chunks) == 2 and not chunks[0].startswith("다음 경우")
    assert _allergy_pass([*chunks, LLM_ALLERGY]) == ["규칙 문장.", *chunks]


def test_single_condition_shape_without_code_tail_is_not_protected():
    # LLM이 같은 꼴로 쓴 알레르기 문장(코드 확인 권유가 없는 카드)은 예전처럼 뺀다
    llm = "아스피린 알레르기가 있는 경우에는 이 약을 먹이지 마세요."
    assert _allergy_pass([llm, "졸음이 올 수 있어요."]) == ["규칙 문장.", "졸음이 올 수 있어요."]


def test_code_tail_does_not_protect_other_llm_allergy_sentences():
    one = tn.render(["중증 간장애가 있는 경우"], True)
    assert _allergy_pass([one, LLM_ALLERGY]) == ["규칙 문장.", one]
