"""call_tool이 시스템 블록 목록을 블록마다 캐시 표시해서 보내는지 (API 호출 없이)."""

from types import SimpleNamespace
from typing import Any

import pytest

from app.services.guide import llm_client


class _FakeMessages:
    def __init__(self) -> None:
        self.kwargs: dict[str, Any] = {}

    def create(self, **kwargs: Any) -> Any:
        self.kwargs = kwargs
        usage = SimpleNamespace(
            input_tokens=1, output_tokens=1, cache_creation_input_tokens=0, cache_read_input_tokens=0
        )
        block = SimpleNamespace(type="tool_use", name="t", input={"answer": "a"})
        return SimpleNamespace(usage=usage, stop_reason="tool_use", content=[block], model="m")


@pytest.fixture
def fake(monkeypatch: pytest.MonkeyPatch) -> _FakeMessages:
    messages = _FakeMessages()
    monkeypatch.setattr(llm_client, "_get_client", lambda: SimpleNamespace(messages=messages))
    return messages


def test_string_system_is_one_cached_block(fake: _FakeMessages) -> None:
    llm_client.call_tool("규칙", [{"role": "user", "content": "q"}], "t", "d", {"type": "object"})
    assert fake.kwargs["system"] == [{"type": "text", "text": "규칙", "cache_control": {"type": "ephemeral"}}]


def test_list_system_caches_each_block(fake: _FakeMessages) -> None:
    llm_client.call_tool(["규칙", "<처방_정보>"], [{"role": "user", "content": "q"}], "t", "d", {"type": "object"})
    assert [b["text"] for b in fake.kwargs["system"]] == ["규칙", "<처방_정보>"]
    assert all(b["cache_control"] == {"type": "ephemeral"} for b in fake.kwargs["system"])


def test_too_many_blocks_rejected(fake: _FakeMessages) -> None:
    with pytest.raises(ValueError):
        llm_client.call_tool(["a", "b", "c", "d"], [], "t", "d", {"type": "object"})
