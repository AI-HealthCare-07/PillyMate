"""저장된 챗봇 대화를 돌려주는 형식."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.dtos.chat import ChatSource


class ChatMessageItem(BaseModel):
    """저장된 대화 한 마디."""

    id: int
    role: Literal["user", "assistant"]
    text: str
    needs_professional: bool
    sources: list[ChatSource]
    created_at: datetime


class ChatHistoryResponse(BaseModel):
    messages: list[ChatMessageItem] = Field(description="내가 물어본 대화, 오래된 것부터 (최근 200개까지)")
    keep_days: int = Field(description="대화를 보관하는 날 수")
