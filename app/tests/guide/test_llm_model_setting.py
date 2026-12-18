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
