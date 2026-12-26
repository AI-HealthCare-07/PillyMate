"""허가 원문 금기가 가이드에서 빠지던 문제 회귀 테스트 (일반화 검증 GEN_1215에서 찾음). DB·외부 API 없음.

1 알레르기 규칙이 걸린 약: 금기 목록 한 문장에 알레르기 낱말이 든 항목이 섞이면 apply_allergy_cautions가 그 문장을 통째로
  지워 간·신장애·궤양 같은 다른 금기까지 사라졌다 → 코드 금기 목록은 지우지 않고, 규칙 문장이 알리는 그 알레르기 항목만 목록에서 뺀다.
2 '중증 간장애'의 확인 낱말이 '중증'이라 LLM이 다른 '중증' 금기만 말해도 이미 말한 것으로 보았다 → 병 이름으로 확인.
3 예시 괄호 '(예: …)'의 쌍점 때문에 조건구로 바꾸지 못해 빠지던 항목 → 쌍점만 쉼표로 바꿔 다시 본다.
4 (PR #184 리뷰) 병 이름이 맞는 LLM 문장을 통째로 빼서 같은 문장의 다른 경고가 사라짐 → 모든 마디가 중복일 때만 뺀다.
5 (PR #184 리뷰) 등록 알레르기 낱말이 든 금기가 규칙 문장 없이도 목록에서 빠짐 → 규칙 문장이 알리는 항목만 뺀다.
생성 전체 테스트는 LLM 답 경로를 타야 한다 (필수 칸이 빠지면 기본 가이드로 넘어가 확인이 늘 통과한다, PR #184 리뷰).
"""

import json
from functools import cache
from typing import Any

import pytest

from app.services.guide import generator
from app.services.guide import llm_answer_fixes as laf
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


def _assert_llm_path(guide: dict) -> None:
    """기본 가이드(fallback)가 아니라 LLM 답으로 만든 가이드인지."""
    assert guide["verification"]["generated_by"] == "LLM", guide["verification"]["generated_by"]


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
        "home_care_picks": [],
    }
    return child, prescription, [med], json.dumps(answer, ensure_ascii=False)


def test_allergy_rule_keeps_other_taboos(permit_texts):
    child, prescription, meds, answer = _celecoxib_case()
    guide = generate_guide(child, prescription, meds, call_llm=lambda s, u: answer)
    _assert_llm_path(guide)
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


# ------------------------------------------------------------ 4. 금기와 다른 경고가 한 문장에 있을 때 (PR #184 리뷰)
_LIVER_KIDNEY_HEART = "투여 금기: 1) 중증 간장애 환자 2) 중증 신장애 환자 3) 중증 심부전 환자"


_PLAIN = "투여 금기: 1) 간장애 환자 2) 신장애 환자 3) 심부전 환자"


def _drop(sentence: str, reference: str = _LIVER_KIDNEY_HEART) -> str:
    """fix_llm_answer와 같게 코드 금기 항목의 확인 낱말과 조건 문구를 넘긴다."""
    rows = [r for r in tn.plan([], reference, 96, [], "정", True)["items"] if r["class"] == "unknown"]
    rows = [r for r in rows if not r["combination"]]
    return laf._drop_restated_taboo(sentence, [r["keys"] for r in rows], [r["condition"] for r in rows])


@pytest.mark.parametrize(
    "sentence",
    [
        "아세트아미노펜이 든 다른 감기약과 함께 먹이지 말고, 간장애가 있으면 약사에게 먼저 알려 주세요.",
        "간장애가 있거나 열이 사흘 넘게 이어지면 더 먹이지 말고 진료를 받아요.",
        "신장애가 있거나 소변량이 줄면 먹이지 말고 바로 진료를 받아요.",
        "심부전이 있으면 먹이지 말고, 숨이 차거나 몸이 부으면 바로 진료를 받아요.",
        "간장애가 있거나 천식이 있으면 이 약을 먹이지 마세요.",
        "간장애가 있으면 먹이지 말고, 5일 넘게 먹여도 열이 내리지 않으면 진료를 받아요.",
    ],
)
def test_compound_caution_keeps_other_warning(sentence):
    # 코드 목록에 없는 경고(병용·발열·진료·천식·기간)가 함께 있으면 문장째 빼지 않는다
    assert _drop(sentence) == sentence
    assert _drop(sentence, _PLAIN) == sentence


@pytest.mark.parametrize(
    ("sentence", "reference"),
    [
        ("간장애가 있으면 이 약을 먹이지 마세요.", _PLAIN),
        ("간장애가 있거나 신장애가 있으면 이 약을 먹이지 마세요.", _PLAIN),
        ("간장애, 신장애, 심부전이 있으면, 이 약을 먹이지 마세요.", _PLAIN),
        ("심한 간장애가 있으면 이 약을 먹이지 마세요.", _LIVER_KIDNEY_HEART),
        ("중증 간장애가 있거나 중증 신장애가 있으면 이 약을 먹이지 마세요.", _LIVER_KIDNEY_HEART),
    ],
)
def test_fully_restated_caution_is_still_dropped(sentence, reference):
    # 모든 마디가 코드 목록의 금기이고 정도·조건도 같으면 예전처럼 뺀다
    assert _drop(sentence, reference) == ""


_ULCER = "투여 금기: 1) 중증 간장애 환자 2) 중증 신장애 환자 3) 소화성 궤양 환자"


@pytest.mark.parametrize(
    "sentence",
    [
        "심한 간장애가 있으면 먹이지 않고 소변이 줄면 바로 진료를 받아요.",
        "소화성 궤양이 있으면 먹이지 않고 검은 변을 보면 바로 병원에 가요.",
        "심한 간장애가 있으면 먹이지 않으며 소변이 줄면 바로 진료를 받아요.",
        "소화성 궤양이 있으면 먹이지 않으며 검은 변을 보면 바로 병원에 가요.",
    ],
)
def test_taboo_joined_by_not_keeps_other_warning(sentence):
    # '않고'·'않으며' 뒤에 붙은 다른 안전 안내(증상이 생기면 진료)가 있으면 문장째 빼지 않는다 (PR #184 리뷰)
    assert _drop(sentence, _ULCER) == sentence


@pytest.mark.parametrize(
    "link",
    [
        "먹이지 마시고",
        "먹이지 마시며",
        "먹이지 말며",
        "먹이면 안 되며",
        "먹이면 안 되고",
        "먹이면 안 되니",
        "먹이지 않도록 하고",
    ],
)
@pytest.mark.parametrize(
    "head, tail",
    [
        ("심한 간장애가 있으면", "소변이 줄면 바로 진료를 받아요."),
        ("소화성 궤양이 있으면", "검은 변을 보면 바로 병원에 가요."),
    ],
)
def test_taboo_joined_by_other_link_keeps_other_warning(link, head, tail):
    # 병 이름으로 금기를 맞추면서 새로 맞게 된 문장도, 다른 연결 뒤의 안전 안내가 있으면 문장째 빼지 않는다 (PR #184 리뷰)
    sentence = f"{head} {link} {tail}"
    assert _drop(sentence, _ULCER) == sentence


@pytest.mark.parametrize(
    "sentence",
    [
        "심한 간장애가 있으면 이 약을 먹이지 마세요.",
        "소화성 궤양이 있으면 먹이면 안 돼요.",
        "심한 간장애가 있으면 이 약을 먹이지 마시고, 쓰지 마세요.",
    ],
)
def test_taboo_other_link_pure_restatement_is_dropped(sentence):
    # 연결 표현을 더 나눠도 모든 마디가 코드 금기이거나 금기 말끝이면 예전처럼 뺀다
    assert _drop(sentence, _ULCER) == ""


@pytest.mark.parametrize(
    "sentence",
    [
        "심한 간장애가 있으면 이 약을 먹이지 않고 쓰지 않아요.",
        "심한 간장애가 있거나 소화성 궤양이 있으면 먹이지 않으며, 이 약을 쓰지 마세요.",
        "소화성 궤양이 있으면 먹이지 않아요.",
    ],
)
def test_taboo_joined_by_not_pure_restatement_is_dropped(sentence):
    # '않고'·'않으며'로 이어도 모든 마디가 코드 금기이거나 금기 말끝이면 예전처럼 뺀다
    assert _drop(sentence, _ULCER) == ""


@pytest.mark.parametrize(
    ("sentence", "reference"),
    [
        # 코드는 중증만 금기, LLM은 정도 없이 말함
        ("간장애가 있으면 이 약을 먹이지 마세요.", _LIVER_KIDNEY_HEART),
        # LLM만 용량·횟수·기간·나이·병용 조건을 붙임 (코드 금기는 조건 없음)
        ("간장애가 있으면 하루 2번 넘게 먹이지 마세요.", _PLAIN),
        ("간장애가 있으면 3일 넘게 먹이지 마세요.", _PLAIN),
        ("간장애가 있으면 하루 2번까지만 먹이고 그 이상 먹이지 마세요.", _PLAIN),
        ("간장애가 있는 2세 미만 아이에게는 먹이지 마세요.", _PLAIN),
        ("간장애가 있으면 다른 해열제와 함께 먹이지 마세요.", _PLAIN),
        ("신장애가 있으면 이뇨제를 먹고 있을 때 먹이지 마세요.", _PLAIN),
    ],
)
def test_same_disease_with_different_condition_is_kept(sentence, reference):
    # 병 이름이 같아도 정도·조건이 다르면 같은 뜻인지 모르므로 빼지 않는다 (남긴다고 근거가 확인된 것은 아님)
    assert _drop(sentence, reference) == sentence


def test_compound_caution_kept_in_generated_guide(permit_texts):
    child = {"birth_date": "2018-06-15", "weight_kg": 25, "allergies": None}
    prescription = {
        "prescription_id": 1,
        "prescription_date": "2026-12-15",
        "diagnosis_user_input": "감기",
        "source_type": "PRESCRIPTION",
    }
    med = {
        "medication_id": 1,
        "name": "동화록소닌정",
        "name_on_prescription": "동화록소닌정",
        "insurance_code": "642700370",
        "dose_per_time": 1,
        "unit": "정",
        "daily_count": 3,
        "total_days": 3,
        "as_needed": False,
        "usage": "식후 30분",
        "route": "ORAL",
        "dosage_form": "TABLET",
    }
    mixed = "아세트아미노펜이 든 다른 감기약과 함께 먹이지 말고, 간장애가 있으면 약사에게 먼저 알려 주세요."
    answer = _answer([mixed])
    guide = generate_guide(child, prescription, [med], call_llm=lambda s, u: answer)
    _assert_llm_path(guide)
    text = " ".join(guide["medications"][0]["cautions"])
    assert "다른 감기약과 함께 먹이지 말고" in text
    assert "심한 간 기능 이상" in text  # 코드 금기 목록도 그대로


# ------------------------------------------------------------ 5. 등록 알레르기와 관련된 금기 (PR #184 리뷰)
def _answer(cautions: list[str]) -> str:
    return json.dumps(
        {
            "summary": "오늘 처방 약 1가지예요.",
            "medications": [
                {
                    "medication_id": 1,
                    "purpose": "증상을 줄이는 약이에요.",
                    "how_to_give": ["식후 30분에 먹어요."],
                    "cautions": cautions,
                    "common_side_effects": ["소화불량"],
                    "storage": "실온에 보관해요.",
                    "pharmacist_check_needed": True,
                    "pharmacist_check_reason": "확인해 주세요.",
                }
            ],
            "home_care_picks": [],
        },
        ensure_ascii=False,
    )


def _allergy_guide(name: str, code: str, form: str, age: int, allergies: str) -> dict:
    child = {"birth_date": f"{2026 - age}-06-15", "weight_kg": 10 + 3 * age, "allergies": allergies}
    prescription = {
        "prescription_id": 1,
        "prescription_date": "2026-12-15",
        "diagnosis_user_input": "감기",
        "source_type": "PRESCRIPTION",
    }
    med = {
        "medication_id": 1,
        "name": name,
        "name_on_prescription": name,
        "insurance_code": code,
        "dose_per_time": 1,
        "unit": "정",
        "daily_count": 1,
        "total_days": 3,
        "as_needed": False,
        "usage": "식후 30분",
        "route": "ORAL",
        "dosage_form": form,
    }
    guide = generate_guide(child, prescription, [med], call_llm=lambda s, u: _answer(["졸음이 올 수 있어요."]))
    _assert_llm_path(guide)
    return guide


@pytest.mark.parametrize("age", [1, 3, 5, 8, 15])
def test_registered_allergy_taboo_without_rule_sentence_is_kept(permit_texts, age):
    # 에리스로마이신 알레르기를 등록해도 규칙 문장이 없으면 허가 원문 금기(마크로라이드계 과민반응)를 목록에 남긴다
    guide = _allergy_guide("지스로맥스건조시럽", "648900871", "SYRUP", age, "에리스로마이신")
    text = " ".join(guide["medications"][0]["cautions"])
    assert "마크로라이드계" in text and "에리스로마이신" in text


@pytest.mark.parametrize("age", [1, 3, 5, 8, 15])
def test_registered_allergy_taboo_not_quoted_by_rule_is_kept(permit_texts, age):
    # 걸린 알레르기는 모두 규칙 문장이 말하고(남은 문제 90), 같은 금기를 목록에 다시 넣지 않는다
    guide = _allergy_guide("셀렉카정200밀리그램", "648103540", "TABLET", age, "아스피린, 설폰아미드")
    cautions = guide["medications"][0]["cautions"]
    text = " ".join(cautions)
    assert text.count("등록한 아스피린 알레르기") == 1
    assert "설폰아미드" in text
    lists = [c for c in cautions if c.startswith("다음 경우")]
    assert not any("아스피린" in c for c in lists)
    reason = guide["medications"][0]["pharmacist_check"]["reason"]
    assert "아스피린" in reason and "설폰아미드" in reason


def test_registered_allergy_taboo_kept_for_ultramet(permit_texts):
    guide = _allergy_guide("울트라메트세미정", "642801070", "TABLET", 15, "아스피린")
    assert "아스피린 천식" in " ".join(guide["medications"][0]["cautions"])


def test_registered_allergy_taboo_kept_when_rule_calc_fails(permit_texts, monkeypatch):
    # 앞 단계(fix_llm_answer)의 알레르기 규칙 계산이 실패하면 공식 금기를 빼지 않는다
    def boom(*_a, **_k):
        raise RuntimeError("rule failed")

    monkeypatch.setattr(generator, "allergy_cautions", boom)
    guide = _allergy_guide("셀렉카정200밀리그램", "648103540", "TABLET", 15, "아스피린, 설폰아미드")
    lists = [c for c in guide["medications"][0]["cautions"] if c.startswith("다음 경우")]
    # 어느 항목을 규칙 문장이 알리는지 모르므로 아스피린·설폰아미드 금기를 모두 목록에 남긴다
    assert any("설폰아미드" in c for c in lists)
    assert any("아스피린" in c for c in lists)


# ------------------------------------------------------------ 6. 무관 알레르기 문장 정리 (PR #184 리뷰)
def test_unrelated_allergy_cleanup_keeps_other_sentences_in_same_slot(monkeypatch):
    # 칸 수를 맞추느라 한 칸에 이어 붙은 진료 안내·부작용 목록은 남기고 무관 알레르기 문장만 뺀다 (푸로스판시럽 + 우유)
    from app.services.guide import allergy_class_label as acl

    monkeypatch.setattr(acl, "label_items", lambda m: [{"text": "x", "kind": "금기", "source": "허가 원문"}])
    monkeypatch.setattr(acl, "related", lambda a, m: False)
    monkeypatch.setattr(acl, "diseases", lambda p: [])
    joined = (
        "1주일 정도 먹여도 증상이 나아지지 않으면 다시 진료를 받아 주세요. "
        "우유 알레르기가 있으니 약 성분과 함께 적힌 첨가물을 약사에게 확인해 주세요. "
        "드물게 나타날 수 있는 증상: 설사, 구역, 구토"
    )
    only = "우유 알레르기가 있으면 약사에게 알려 주세요."
    guide = {"medications": [{"medication_id": 1, "cautions": ["설사가 나면 진료를 받아요.", joined, only]}]}
    out = acl.apply_label_followups(guide, set(), ["우유"], [{"medication_id": 1}], {})
    assert out["medications"][0]["cautions"] == [
        "설사가 나면 진료를 받아요.",
        "1주일 정도 먹여도 증상이 나아지지 않으면 다시 진료를 받아 주세요. 드물게 나타날 수 있는 증상: 설사, 구역, 구토",
    ]
