"""가이드 모듈 테스트 (진짜 LLM 없이 가짜 LLM으로).

확인하는 것
1. 정상 답 → 스키마에 맞는 가이드, status "ok"
2. 템플릿에 없는 문장 id → 걸러진다
3. 망가진 JSON / LLM 호출 실패 → 서비스가 멈추지 않고 fallback 가이드, 모든 약에 약사 확인
4. 약을 빠뜨린 답 → fallback
"""

from __future__ import annotations

import json
from typing import Any

import pytest

from app.services.guide.generator import RESOURCE_DIR, generate, load
from app.services.guide.llm_client import LLMCallError

DISEASE_GROUP = "cold_bronchitis"

# 가상 데이터 15번과 비슷한 입력: 기침감기, 3세 7개월, 약 2개 (해열제는 필요시)
CHILD = {"birth_date": "2023-04-02", "weight_kg": 16.9, "allergies": []}
PRESCRIPTION = {
    "prescription_id": 15,
    "diagnosis_user_input": "기침감기",
    "symptom_notes": "기침, 콧물",
    "prescription_date": "2026-11-19",
}
MEDS: list[dict[str, Any]] = [
    {
        "medication_id": 1,
        "name": "세토펜현탁액",
        "dosage_form": "현탁액",
        "route": "내복",
        "dose_per_time": 5.0,
        "unit": "mL",
        "as_needed": True,
        "daily_count": None,
        "max_daily_count": 4,
        "min_interval_h": 4,
        "total_days": 3,
        "usage": "열날 때 4시간 간격",
        "ingredient": "acetaminophen",
        "storage": None,
        "pharmacy_caution": None,
        "has_pharmacy_info": False,
    },
    {
        "medication_id": 2,
        "name": "뮤코펙트시럽",
        "dosage_form": "시럽",
        "route": "내복",
        "dose_per_time": 4.0,
        "unit": "mL",
        "as_needed": False,
        "daily_count": 3,
        "max_daily_count": None,
        "min_interval_h": None,
        "total_days": 3,
        "usage": "1일 3회 식후 30분",
        "ingredient": "ambroxol",
        "storage": None,
        "pharmacy_caution": None,
        "has_pharmacy_info": False,
    },
]
REFS = {1: "약국 안내(약봉투): [해열진통제] 열을 내려요", 2: "약국 안내(약봉투): [거담제] 가래를 묽게 해요"}


def _template_ids() -> list[str]:
    tpl = load(f"DATA-REF-006_{DISEASE_GROUP}.json")
    return [i["id"] for s in tpl.get("sections", []) for i in s["items"]]


def _mock_answer() -> dict[str, Any]:
    picks = [{"template_item_id": i, "personal_note": None} for i in _template_ids()[:2]]
    picks.append({"template_item_id": "made.up.item", "personal_note": None})  # 함정: 템플릿에 없는 id
    return {
        "summary": "3세 7개월 아이의 오늘 처방은 약 2가지이고, 열날 때만 먹이는 해열제가 있어요. 기침과 콧물이 있어요.",
        "medications": [
            {
                "medication_id": m["medication_id"],
                "purpose": "처방받은 약",
                "how_to_give": ["정해진 양을 먹이세요."],
                "cautions": [],
                "common_side_effects": [],
                "storage": None,
                "pharmacist_check_needed": False,
                "pharmacist_check_reason": None,
            }
            for m in MEDS
        ],
        "home_care_picks": picks,
    }


def _run(call_llm: Any) -> dict[str, Any]:
    return generate(call_llm, CHILD, PRESCRIPTION, MEDS, REFS, DISEASE_GROUP, llm_label="mock")


def _assert_schema(guide: dict[str, Any]) -> None:
    schema_path = RESOURCE_DIR / "schema" / "guide_content.schema.json"
    if not schema_path.exists():
        pytest.skip("스키마 파일 없음")
    jsonschema = pytest.importorskip("jsonschema")
    jsonschema.validate(guide, json.loads(schema_path.read_text(encoding="utf-8")))


def test_ok_guide_matches_schema() -> None:
    guide = _run(lambda s, u: json.dumps(_mock_answer(), ensure_ascii=False))
    assert guide["status"] == "ok"
    assert guide["child"]["age_months"] == 43  # 2023-04-02 → 2026-11-19
    assert guide["medications"][0]["dose_text"] == "1회 5mL"  # 숫자는 처방 그대로
    _assert_schema(guide)


def test_dict_answer_is_accepted() -> None:
    # call_haiku는 JSON 문자열이 아니라 dict를 돌려준다
    assert _run(lambda s, u: _mock_answer())["status"] == "ok"


def test_made_up_template_id_is_dropped() -> None:
    guide = _run(lambda s, u: _mock_answer())
    ids = [i["template_item_id"] for sec in guide["home_care"]["sections"] for i in sec["items"]]
    assert "made.up.item" not in ids


@pytest.mark.parametrize(
    "bad_llm",
    [
        lambda s, u: "{깨진 JSON",
        lambda s, u: (_ for _ in ()).throw(LLMCallError("timeout")),
        lambda s, u: {**_mock_answer(), "medications": _mock_answer()["medications"][:1]},  # 약 하나 빠뜨림
    ],
)
def test_failure_falls_back(bad_llm: Any) -> None:
    guide = _run(bad_llm)
    assert guide["status"] == "fallback"
    assert all(m["pharmacist_check"]["needed"] for m in guide["medications"])
    _assert_schema(guide)


# ------------------------------------------------------------------ LLM 답 받기: 글자 수만 넘긴 칸은 줄인다


def _llm_answer(purpose: str, how_to_give: list[str] | None = None) -> dict:
    return {
        "summary": "요약이에요.",
        "medications": [
            {
                "medication_id": 1,
                "purpose": purpose,
                "how_to_give": how_to_give if how_to_give is not None else ["식후에 먹여요."],
                "cautions": [],
                "common_side_effects": [],
                "storage": None,
                "pharmacist_check_needed": False,
            }
        ],
        "home_care_picks": [],
    }


def test_too_long_text_is_shortened_not_rejected():
    from app.services.guide.generator import parse_llm_output

    long_purpose = "배가 아프거나 소화가 안 될 때 장의 움직임을 조절해 주는 약이에요. " * 3
    out = parse_llm_output(_llm_answer(long_purpose))
    assert len(out.medications[0].purpose) <= 60
    assert out.medications[0].purpose.endswith("요.")  # 문장 끝에서 잘랐다


def test_too_many_list_items_keep_first_ones_not_fallback():
    """부작용 7개처럼 목록 개수만 넘으면 가이드 전체를 버리지 않고 앞에서부터 최대 개수만 받는다 (2026-12-01)."""
    from app.services.guide.generator import parse_llm_output

    answer = _llm_answer("기침을 줄여 주는 약이에요.")
    answer["medications"][0]["common_side_effects"] = ["구역", "소화불량", "설사", "피로감", "졸림", "두통", "어지러움"]
    answer["medications"][0]["cautions"] = [f"주의 {i}" for i in range(6)]
    out = parse_llm_output(answer)
    assert out.medications[0].common_side_effects == ["구역", "소화불량", "설사"]
    assert out.medications[0].cautions == ["주의 0", "주의 1", "주의 2", "주의 3"]


def test_list_count_and_text_length_over_together():
    """PR #65 리뷰: 목록이 넘으면 Pydantic이 항목 글자 수를 검사하지 않는다. 자른 뒤 남은 긴 메모도 줄여야 한다."""
    from app.services.guide.generator import parse_llm_output

    answer = _llm_answer("기침을 줄여 주는 약이에요.")
    answer["home_care_picks"] = [{"template_item_id": f"t{i}", "personal_note": None} for i in range(12)]
    answer["home_care_picks"][2]["personal_note"] = "가" * 90  # 남는 항목
    answer["home_care_picks"][11]["personal_note"] = "나" * 90  # 잘려 나가는 항목
    out = parse_llm_output(answer)
    assert len(out.home_care_picks) == 10
    assert len(out.home_care_picks[2].personal_note or "") <= 80
    assert len(answer["home_care_picks"]) == 12  # 원본은 그대로


def test_fix_length_skips_index_already_cut():
    """두 오류가 함께 와도 앞에서 잘린 위치는 건너뛴다 (IndexError 방지)."""
    from app.services.guide.generator import _fix_length

    data = {"picks": [{"note": "가" * 5} for _ in range(3)]}
    _fix_length(data, {"type": "too_long", "loc": ("picks",), "ctx": {"max_length": 2}})
    _fix_length(data, {"type": "string_too_long", "loc": ("picks", 2, "note"), "ctx": {"max_length": 3}})
    assert len(data["picks"]) == 2


def test_other_format_errors_are_still_rejected():
    import pytest
    from pydantic import ValidationError

    from app.services.guide.generator import parse_llm_output

    with pytest.raises(ValidationError):
        parse_llm_output(_llm_answer("짧아요.", how_to_give=[]))  # how_to_give는 1개 이상


# ------------------------------------------------------------------ 1회 복용량 표시 (dose_text)


@pytest.mark.parametrize(
    ("dosage_form", "dose_per_time", "unit", "expected"),
    [
        # 처방전 크림·로션(rx3_07·17)은 '/1개' 포장 표기라 단위가 없다 → 단위 없는 '1'을 보이지 않고 약봉투처럼 쓴다
        ("크림", 1.0, None, "환부에 얇게"),
        ("로션", 1.0, None, "환부에 얇게"),
        ("연고", 1.0, None, "환부에 얇게"),
        # 단위가 있으면 처방 그대로 (rx_05·rx_15 '1회 1g')
        ("크림", 1.0, "g", "1회 1g"),
        # 1회량이 없으면 지금처럼
        ("크림", None, None, "환부에 얇게"),
        # 흡입기·코 스프레이는 바르는 약이 아니다 → 단위가 없어도 처방 숫자 그대로
        ("흡입제", 2.0, None, "1회 2"),
        ("비강분무제", 1.0, None, "1회 1번 뿌리기"),
        # 1회량을 모르는 바르지 않는 외용약에 '환부에 얇게'를 붙이지 않는다 (먹는 약처럼 '처방전 확인')
        ("흡입제", None, None, "처방전 확인"),
        ("비강분무제", None, None, "처방전 확인"),
        ("점안액", None, None, "처방전 확인"),
        ("점이액", None, None, "처방전 확인"),
        ("좌제", None, None, "처방전 확인"),
        ("기타", None, None, "처방전 확인"),
        # 제형을 모르는 외용약(겔·외용액은 가이드 제형 목록에 없어 '기타')의 단위 없는 1회량은 보이지 않는다
        ("기타", 1.0, None, "처방전 확인"),
        # 단위가 있으면 처방 그대로
        ("기타", 1.0, "g", "1회 1g"),
    ],
)
def test_dose_text_of_external_medication(dosage_form, dose_per_time, unit, expected) -> None:
    from app.services.guide.generator import dose_text

    med = {"route": "외용", "dosage_form": dosage_form, "dose_per_time": dose_per_time, "unit": unit}
    assert dose_text(med) == expected


@pytest.mark.parametrize(
    ("route", "dosage_form", "dose_per_time", "unit", "expected"),
    [
        ("내복", "시럽", 4.0, "mL", "4mL"),
        # 1회 양을 비워 확정한 먹는 약·안약·좌약을 '바르는 약'으로 읽히게 하지 않는다
        ("내복", "시럽", None, None, None),
        ("외용", "점안액", None, None, None),
        ("외용", "좌제", None, None, None),
        ("외용", "기타", None, None, None),
        # 피부에 바르는 외용약만 '환부에 적당량'
        ("외용", "크림", None, None, "환부에 적당량"),
        ("외용", "연고", None, None, "환부에 적당량"),
        ("외용", "로션", None, None, "환부에 적당량"),
    ],
)
def test_context_dose(route, dosage_form, dose_per_time, unit, expected) -> None:
    from app.services.guide.generator import context_dose

    med = {"route": route, "dosage_form": dosage_form, "dose_per_time": dose_per_time, "unit": unit}
    assert context_dose(med) == expected


def test_build_context_sends_route() -> None:
    """프롬프트의 route 규칙('외용'이면 바르다·넣다·쓰다)이 걸리도록 LLM 입력에 route를 넣는다."""
    from app.services.guide.generator import build_context

    child = {"age_months": 43, "weight_kg": 16.9, "allergies": []}
    meds = [
        *MEDS,
        {
            **MEDS[1],
            "medication_id": 3,
            "name": "리도맥스크림",
            "dosage_form": "크림",
            "route": "외용",
            "dose_per_time": None,
            "unit": None,
        },
    ]
    ctx = json.loads(build_context(child, PRESCRIPTION, meds, REFS, {"sections": []}))
    assert [m["route"] for m in ctx["medications"]] == ["내복", "내복", "외용"]
    assert ctx["medications"][2]["dose"] == "환부에 적당량"


def test_build_context_sends_section_title() -> None:
    """생활 안내 후보마다 화면의 분류 이름(section_title)을 함께 보낸다. key만 보내면 LLM이 영어 key로 분류를 짐작한다."""
    from app.services.guide.generator import build_context

    child = {"age_months": 43, "weight_kg": 16.9, "allergies": []}
    tpl = load(f"DATA-REF-006_{DISEASE_GROUP}.json")
    titles = {s["key"]: s["title"] for s in tpl["sections"]}
    cands = json.loads(build_context(child, PRESCRIPTION, MEDS, REFS, tpl))["home_care_candidates"]
    assert cands
    assert all(c["section_title"] == titles[c["section"]] for c in cands)
