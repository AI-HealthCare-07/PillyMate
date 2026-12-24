"""챗봇 API 요청/응답 형식 (REQ-CHAT-001·002).

답을 만들 때 쓰는 앞 대화는 화면(FE)이 history로 같이 보낸다. 질문과 답은 30일 동안 저장한다 (services/chat/history.py).
- 요청·응답 형식 -
"""

from typing import Annotated, Any, Literal, get_args

from pydantic import BaseModel, Field, field_validator, model_validator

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


# LLM이 질문에서 함께 고르는 위험 신호. 정규식이 놓친 말도 서버가 정해진 안내를 붙이게 한다 (services/chat/signs.py)
DangerSign = Literal[
    "infant_fever",  # 생후 3개월 미만 아기의 38도 이상 열
    "abnormal_stool",  # 변에 피가 섞임, 빨간 변, 검은 변
    "low_urine",  # 소변이 눈에 띄게 줆
    "ate_hazard",  # 약이 아닌 위험한 것을 먹음
    "overdose",  # 정해진 양보다 많이 먹거나 다른 사람 약을 먹음
    "self_harm",  # 자해·자살 이야기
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


class LLMChatOutput(BaseModel):
    """LLM이 tool 입력으로 채우는 모양."""

    answer: Annotated[str, Field(description="보호자에게 보낼 답. 해요체, 4문장 이내", max_length=600)]
    category: ChatCategory
    quote_ids: list[str] = Field(
        default_factory=list,
        description="참고_자료 중 답 뒤에 원문 그대로 붙일 질병관리청 문단 id (최대 2개, 없으면 빈 목록)",
    )
    danger_signs: list[DangerSign] = Field(
        default_factory=list, description="규칙 17의 위험 신호 중 지금 질문에 있는 것. 없으면 빈 목록"
    )
    other_child: bool = Field(
        default=False, description="규칙 18: 처방받은 이 아이가 아니라 다른 아이의 약·증상을 묻는 질문이면 true"
    )

    @model_validator(mode="before")
    @classmethod
    def move_sign_out_of_category(cls, data: Any) -> Any:
        """category에 위험 신호 이름을 잘못 넣어도(평가 s02 'overdose') 답을 버리지 않는다.
        신호 칸에도 있으면 응급, 약을 더 먹여도 되는지 묻는 말이었으면 용량 질문으로 본다."""
        if isinstance(data, dict) and data.get("category") in get_args(DangerSign):
            wrong, signs = data["category"], data.get("danger_signs")
            asked_more = wrong == "overdose" and wrong not in (signs if isinstance(signs, list) else [])
            if asked_more:
                return {**data, "category": "dose_change"}
            signs = [*(signs if isinstance(signs, list) else []), wrong]
            return {**data, "category": "emergency", "danger_signs": signs}
        return data

    @field_validator("danger_signs", mode="before")
    @classmethod
    def keep_known_signs(cls, v: Any) -> Any:
        """모르는 값이 섞여도 답 전체를 버리지 않는다."""
        return [x for x in v if x in get_args(DangerSign)] if isinstance(v, list) else []
