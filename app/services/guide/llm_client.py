"""Claude 호출 (가이드 생성·챗봇 공용).

- API 키: 환경변수 ANTHROPIC_API_KEY (루트 .env → docker compose env_file로 컨테이너에 전달됨)
- 모델: 환경변수 LLM_MODEL (기본 claude-haiku-5-5). 서버를 다시 켜야 바뀐다.
- 1회 호출 25초 제한, SDK 자체 재시도는 끈다. 재시도는 generator.generate()가 1번만 한다.
  → 최악의 경우 25초 × 2회 = 50초로, 서버 가이드 타임아웃(60초) 안에 끝난다.
- 답은 tool 호출로 받아 LLMGuideOutput 모양을 강제한다 (Structured Output).
- 실패하면 LLMCallError(ValueError)를 내고, generate()가 이를 잡아 재시도 → fallback 가이드로 넘어간다.
"""

from __future__ import annotations

import logging
from typing import Any, cast

import anthropic
from anthropic.types import MessageParam, TextBlockParam, ToolChoiceToolParam, ToolParam

from app.core import config
from app.dtos.guide import LLMGuideOutput

logger = logging.getLogger(__name__)

MODEL_FAMILIES = {"haiku": "Claude Haiku", "sonnet": "Claude Sonnet", "opus": "Claude Opus"}


def llm_label(model: str) -> str:
    """가이드 '검증 정보'에 적을 이름. 'claude-haiku-5-5' → 'Claude Haiku (claude-haiku-5-5)'"""
    family = next((name for key, name in MODEL_FAMILIES.items() if key in model.lower()), "Claude")
    return f"{family} ({model})"


MODEL = config.LLM_MODEL
LLM_LABEL = llm_label(MODEL)  # generate(llm_label=...)에 넘겨 가이드 '검증 정보'에 표시
TIMEOUT_SECONDS = 25.0
MAX_TOKENS = 3000
TOOL_NAME = "submit_guide"


class LLMCallError(ValueError):
    """LLM 호출 실패 (타임아웃·API 오류·답 형식 오류)."""


_client: anthropic.Anthropic | None = None


def _get_client() -> anthropic.Anthropic:
    # 처음 호출할 때 만든다. import만 해도 API 키를 요구하지 않도록.
    global _client
    if _client is None:
        _client = anthropic.Anthropic(timeout=TIMEOUT_SECONDS, max_retries=0)
    return _client


def call_tool(
    system: str | list[str],
    messages: list[dict[str, Any]],
    tool_name: str,
    description: str,
    input_schema: dict[str, Any],
    max_tokens: int = MAX_TOKENS,
) -> dict[str, Any]:
    """LLM(MODEL)을 1번 불러 tool 입력(dict)을 받는다. 가이드·챗봇이 함께 쓴다. 실패하면 LLMCallError."""
    tool: ToolParam = {"name": tool_name, "description": description, "input_schema": input_schema}
    tool_choice: ToolChoiceToolParam = {"type": "tool", "name": tool_name}
    # 프롬프트 캐싱: 도구 정의 + 시스템 프롬프트(요청마다 같은 앞부분)를 5분 동안 캐시한다.
    # 캐시는 앞에서부터 글자가 똑같아야 맞으므로, 모두에게 같은 규칙을 첫 블록에 둔다.
    # system을 목록으로 주면 블록마다 캐시 표시를 한다 (최대 3개). 챗봇은 [규칙, 이 처방의 정보]로 넘겨서
    # 같은 처방으로 5분 안에 이어 묻는 질문은 처방 정보까지 캐시에서 읽는다.
    # 너무 짧으면 캐시되지 않는다(모델마다 최소 길이, 과정 가이드 기준 약 1,024~4,096토큰). 맞았는지는 아래 로그의
    # cache_write·cache_read로 확인한다. 챗봇은 규칙 블록 3,996토큰이 캐시에서 읽힌다 (평가 로그, 2026-12-15).
    texts = [system] if isinstance(system, str) else system
    if not 1 <= len(texts) <= 3:
        raise ValueError("system 블록은 1~3개여야 해요")
    system_blocks: list[TextBlockParam] = [
        {"type": "text", "text": t, "cache_control": {"type": "ephemeral"}} for t in texts
    ]
    try:
        res = _get_client().messages.create(
            model=MODEL,
            max_tokens=max_tokens,
            system=system_blocks,
            messages=cast(list[MessageParam], messages),
            tools=[tool],
            tool_choice=tool_choice,
        )
    except anthropic.APIError as e:  # 타임아웃·연결 오류·4xx/5xx 모두 포함
        raise LLMCallError(f"LLM 호출 실패: {type(e).__name__}") from e
    u = res.usage
    logger.info(
        "LLM usage(%s): input=%s output=%s cache_write=%s cache_read=%s stop=%s",
        tool_name,
        u.input_tokens,
        u.output_tokens,
        u.cache_creation_input_tokens,
        u.cache_read_input_tokens,
        res.stop_reason,
    )
    for block in res.content:
        if block.type == "tool_use" and block.name == tool_name:
            return dict(block.input)  # type: ignore[arg-type]
    raise LLMCallError(f"LLM이 답을 제출하지 않았어요 (tool={tool_name}, stop_reason={res.stop_reason})")


def call_haiku(system: str, user: str) -> dict[str, Any]:
    """generate(call_llm=call_haiku, ...)에 넣는 함수. LLMGuideOutput 모양의 dict를 돌려준다."""
    return call_tool(
        system,
        [{"role": "user", "content": user}],
        TOOL_NAME,
        "완성한 가이드를 제출한다.",
        LLMGuideOutput.model_json_schema(),
    )
