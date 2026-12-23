"""챗봇 API 요청/응답 형식 (REQ-CHAT-001·002).

답을 만들 때 쓰는 앞 대화는 화면(FE)이 history로 같이 보낸다. 질문과 답은 30일 동안 저장한다 (services/chat/history.py).
- 요청·응답 형식 -
"""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field

# 화면이 보내고 서버가 LLM에 넣는 최근 대화(메시지) 최대 개수 = 질문·답 10번.
# FE(prescriptionFlow.js MAX_HISTORY)와 맞춘다.
CHAT_HISTORY_MAX = 20

# LLM이 질문 종류를 함께 고른다. 코드가 이 값을 보고 안전 문구를 붙인다 (REQ-CHAT-002).
ChatCategory = Literal[
    "medication_use",  # 먹이는 법·시간·보관·빠뜨렸을 때
    "side_effect",  # 부작용·반응
    "home_care",  # 집에서 돌보기
    "dose_change",  # 양을 늘리거나 줄이기, 끊기, 다른 약 더 먹이기
    "diagnosis",  # 무슨 병인지, 낫는 중인지 판단해 달라는 질문
    "emergency",  # 응급 증상
    "out_of_scope",  # 처방·육아와 관계없는 질문
    "small_talk",  # 인사·맞장구·감사 ("ㅇㅋ", "네 감사해요~") — 보통은 코드가 고정 답을 바로 준다 (bot.small_talk_reply)
]


class ChatTurn(BaseModel):
    role: Literal["user", "assistant"]
    text: Annotated[str, Field(min_length=1, max_length=1000)]


class ChatRequest(BaseModel):
    message: Annotated[str, Field(min_length=1, max_length=500, description="보호자 질문")]
    history: Annotated[
        list[ChatTurn],
        Field(
            default_factory=list,
            max_length=CHAT_HISTORY_MAX,
            description=f"최근 대화(오래된 것부터). 최대 {CHAT_HISTORY_MAX}개",
        ),
    ]


class ChatSource(BaseModel):
    """답에 원문을 인용한 공공 자료 (RAG). 화면이 출처 링크로 보여 줄 수 있다."""

    title: str
    url: str = ""


class ChatResponse(BaseModel):
    reply: str
    category: ChatCategory
    needs_professional: bool = Field(description="True면 화면에서 '의사·약사 상담' 강조 표시")
    sources: list[ChatSource] = Field(default_factory=list, description="답에 원문을 인용한 자료 (없으면 빈 목록)")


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


class LLMChatOutput(BaseModel):
    """LLM이 tool 입력으로 채우는 모양."""

    answer: Annotated[str, Field(description="보호자에게 보낼 답. 해요체, 4문장 이내", max_length=600)]
    category: ChatCategory
    quote_ids: list[str] = Field(
        default_factory=list,
        description="참고_자료 중 답 뒤에 원문 그대로 붙일 질병관리청 문단 id (최대 2개, 없으면 빈 목록)",
    )
