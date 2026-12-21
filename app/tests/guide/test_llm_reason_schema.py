"""LLM에 보내는 답 양식의 약사 확인 이유 길이가 프롬프트(50자)와 같은지 (2026-12-17, 소아 6차 few-shot 측정).

양식은 80자, 프롬프트는 50자라 LLM이 51-62자 이유를 자주 썼다(6차 train 가이드 100개 중 21개).
양식에 보이는 길이만 50자로 맞추고, 검증은 화면 한도 80자를 그대로 둔다 (넘친 답을 문장 중간에서 자르지 않게).
"""

from __future__ import annotations

from app.dtos.guide import REASON_PROMPT_MAX, LLMGuideOutput, LLMMedication
from app.services.guide.prompts import SYSTEM_PROMPT
from app.services.guide.service import REASON_MAX


def _reason_schema() -> dict:
    return LLMGuideOutput.model_json_schema()["$defs"]["LLMMedication"]["properties"]["pharmacist_check_reason"]


def test_schema_shows_prompt_limit() -> None:
    text = [o for o in _reason_schema()["anyOf"] if o.get("type") == "string"][0]
    assert text["maxLength"] == REASON_PROMPT_MAX
    assert f"pharmacist_check_reason({REASON_PROMPT_MAX}자 이내)" in SYSTEM_PROMPT


def test_validation_keeps_screen_limit() -> None:
    med = LLMMedication(
        medication_id=1,
        purpose="열을 내려 주는 약이에요.",
        how_to_give=["열날 때만 먹여요."],
        cautions=[],
        common_side_effects=[],
        pharmacist_check_needed=True,
        pharmacist_check_reason="가" * REASON_MAX,
    )
    assert len(med.pharmacist_check_reason or "") == REASON_MAX
