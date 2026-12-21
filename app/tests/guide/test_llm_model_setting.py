"""가이드·챗봇 LLM 모델을 환경변수 LLM_MODEL로 고른다 (NFR-PERF-002, app/services/guide/llm_client.py)."""

import os
import subprocess
import sys
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from app.core.config import Config
from app.services.guide import llm_client


def test_default_model_is_haiku(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("LLM_MODEL", raising=False)
    assert Config(_env_file=None).LLM_MODEL == "claude-haiku-5-5"  # type: ignore[call-arg]


def test_env_changes_model(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_MODEL", "claude-sonnet-5-5")
    assert Config(_env_file=None).LLM_MODEL == "claude-sonnet-5-5"  # type: ignore[call-arg]


@pytest.mark.parametrize(
    ("model", "label"),
    [
        ("claude-haiku-5-5", "Claude Haiku (claude-haiku-5-5)"),
        ("claude-sonnet-5-5", "Claude Sonnet (claude-sonnet-5-5)"),
        ("claude-opus-5-5", "Claude Opus (claude-opus-5-5)"),
        ("claude-fable-5-2", "Claude (claude-fable-5-2)"),  # 모르는 이름은 'Claude'로만
    ],
)
def test_label_follows_model(model: str, label: str) -> None:
    assert llm_client.llm_label(model) == label


def test_env_reaches_module_model_and_label() -> None:
    """LLM_MODEL을 준 새 프로세스에서 llm_client.MODEL·LLM_LABEL이 그 모델이 된다.

    같은 프로세스에서 모듈을 다시 불러오면 LLMCallError 클래스가 바뀌어 다른 테스트에 영향을 주므로 따로 띄운다.
    """
    code = "from app.services.guide import llm_client as c; print(c.MODEL); print(c.LLM_LABEL)"
    env = {**os.environ, "LLM_MODEL": "claude-sonnet-5-5"}
    out = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, check=True)
    assert out.stdout.splitlines() == ["claude-sonnet-5-5", "Claude Sonnet (claude-sonnet-5-5)"]


def test_api_call_uses_module_model() -> None:
    block = SimpleNamespace(type="tool_use", name="t", input={"ok": True})
    usage = SimpleNamespace(input_tokens=1, output_tokens=1, cache_creation_input_tokens=0, cache_read_input_tokens=0)
    client = MagicMock()
    client.messages.create.return_value = SimpleNamespace(content=[block], usage=usage, stop_reason="tool_use")
    with patch.object(llm_client, "_get_client", return_value=client), patch.object(llm_client, "MODEL", "claude-x"):
        answer = llm_client.call_tool("규칙", [{"role": "user", "content": "q"}], "t", "d", {"type": "object"})
    assert answer == {"ok": True}
    assert client.messages.create.call_args.kwargs["model"] == "claude-x"


def _call(
    model: str, content: list[SimpleNamespace] | None = None, stop: str = "tool_use"
) -> tuple[MagicMock, dict | Exception]:
    block = SimpleNamespace(type="tool_use", name="t", input={"ok": True})
    usage = SimpleNamespace(input_tokens=1, output_tokens=1, cache_creation_input_tokens=0, cache_read_input_tokens=0)
    client = MagicMock()
    client.messages.create.return_value = SimpleNamespace(
        content=[block] if content is None else content, usage=usage, stop_reason=stop
    )
    with patch.object(llm_client, "_get_client", return_value=client), patch.object(llm_client, "MODEL", model):
        try:
            answer: dict | Exception = llm_client.call_tool(
                "규칙", [{"role": "user", "content": "q"}], "t", "d", {"type": "object"}
            )
        except llm_client.LLMCallError as e:
            answer = e
    return client, answer


def _text(t: str) -> SimpleNamespace:
    return SimpleNamespace(type="text", text=t)


def test_haiku_keeps_forced_tool_call() -> None:
    client, answer = _call("claude-haiku-5-5")
    kwargs = client.messages.create.call_args.kwargs
    assert answer == {"ok": True}
    assert kwargs["tool_choice"] == {"type": "tool", "name": "t"}
    assert kwargs["tools"][0] == {"name": "t", "description": "d", "input_schema": {"type": "object"}}
    assert "thinking" not in kwargs and "output_config" not in kwargs  # Haiku 요청은 전과 같다


def test_sonnet_55_uses_json_output_and_between_tools() -> None:
    """Sonnet 5.5는 도구 강제 호출을 400으로 거절한다 (#214 리뷰).

    도구를 auto로 주면 실제로 61건 중 12건이 도구를 안 부르거나 max_tokens에 잘려서, 도구 없이 JSON 출력으로 받는다.
    """
    client, answer = _call("claude-sonnet-5-5", [_text('{"ok": true}')], stop="end_turn")
    kwargs = client.messages.create.call_args.kwargs
    assert answer == {"ok": True}
    assert "tools" not in kwargs and "tool_choice" not in kwargs
    assert kwargs["thinking"] == {"type": "between_tools"}
    fmt = kwargs["output_config"]["format"]
    assert fmt["type"] == "json_schema"
    assert fmt["schema"]["additionalProperties"] is False
    assert kwargs["system"] == [{"type": "text", "text": "규칙", "cache_control": {"type": "ephemeral"}}]


@pytest.mark.parametrize(
    ("content", "stop"),
    [
        ([_text('{"answer": "잘린')], "max_tokens"),  # 잘린 답
        ([_text("죄송해요")], "refusal"),  # 거절
        ([_text("JSON이 아님")], "end_turn"),
        ([_text("[1, 2]")], "end_turn"),  # 객체가 아님
    ],
)
def test_sonnet_55_bad_output_is_llm_error(content: list[SimpleNamespace], stop: str) -> None:
    """가이드는 LLMCallError → 1번 다시 부르고 안 되면 기본 가이드, 챗봇은 502."""
    _, answer = _call("claude-sonnet-5-5", content, stop=stop)
    assert isinstance(answer, llm_client.LLMCallError)


def test_strict_schemas_have_no_unsupported_keywords() -> None:
    """가이드·챗봇 스키마를 strict용으로 바꾸면 strict가 못 받는 제한(maxLength 등)이 남지 않는다."""
    from app.services.chat.bot import LLMChatOutput
    from app.services.guide.generator import LLMGuideOutput

    unsupported = {"minLength", "maxLength", "maxItems", "minimum", "maximum", "pattern"}

    def keys(node: object) -> set[str]:
        if isinstance(node, dict):
            assert node.get("minItems", 0) in (0, 1)  # strict는 minItems 0·1만 받는다
            return set(node) | {k for v in node.values() for k in keys(v)}
        if isinstance(node, list):
            return {k for v in node for k in keys(v)}
        return set()

    for model in (LLMGuideOutput, LLMChatOutput):
        schema = llm_client.anthropic.transform_schema(model.model_json_schema())
        assert not keys(schema) & unsupported, model.__name__
