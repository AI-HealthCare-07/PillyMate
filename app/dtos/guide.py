"""LLM이 돌려줘야 하는 답의 모양 (Structured Output). AI-2 guide_module.py v0.3 1번 섹션."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

REASON_PROMPT_MAX = 50  # 프롬프트 규칙 "pharmacist_check_reason(50자 이내)"와 같은 숫자


def _reason_schema(schema: dict[str, Any]) -> None:
    """LLM이 보는 양식에는 프롬프트와 같은 50자를 적는다. 검증은 80자 그대로 둔다.

    예전에는 양식이 80자, 프롬프트가 50자라 LLM이 51-62자 이유를 자주 썼다.
    검증까지 50자로 하면 넘친 답을 _fix_length가 문장 중간에서 자르므로, 화면 한도(80자)는 그대로 둔다.
    """
    for option in schema.get("anyOf", []):
        if option.get("type") == "string":
            option["maxLength"] = REASON_PROMPT_MAX
    schema["description"] = f"약사에게 물어볼 것 한 가지, 한 문장, {REASON_PROMPT_MAX}자 이내"


class LLMMedication(BaseModel):
    medication_id: int
    purpose: str = Field(max_length=60, description="어떤 약인지. 병명 추측 금지")
    how_to_give: list[str] = Field(min_length=1, max_length=4)
    cautions: list[str] = Field(max_length=4)
    common_side_effects: list[str] = Field(max_length=3)
    storage: str | None = Field(default=None, max_length=80)
    pharmacist_check_needed: bool
    pharmacist_check_reason: str | None = Field(default=None, max_length=80, json_schema_extra=_reason_schema)


class LLMHomeCarePick(BaseModel):
    template_item_id: str
    personal_note: str | None = Field(default=None, max_length=80)


class LLMGuideOutput(BaseModel):
    summary: str = Field(max_length=200)
    medications: list[LLMMedication]
    home_care_picks: list[LLMHomeCarePick] = Field(max_length=10)
    # v0.3: 오늘 체크리스트는 LLM이 쓰지 않는다. 약 시간표·관리 포인트에서 코드가 구체적인 행동으로 만든다.
