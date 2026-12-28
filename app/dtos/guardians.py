from datetime import date, datetime
from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints, field_serializer, model_validator

from app.core import config
from app.dtos.auth import PhoneNumber


class WithdrawRequest(BaseModel):
    """회원 탈퇴 본인 확인: 지금 비밀번호."""

    password: str = Field(min_length=1, max_length=128)


class MeUpdateRequest(BaseModel):
    """내 정보 수정: 보낸 항목만 바꾼다. 둘 다 필수 정보라 null이나 빈 값으로 지울 수 없다(기본값은 저장에 쓰지 않는다)."""

    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50)] = ""
    phone_number: PhoneNumber = ""

    @model_validator(mode="after")
    def _changes(self) -> "MeUpdateRequest":
        if not self.model_fields_set:
            raise ValueError("바꿀 내용을 보내 주세요.")
        return self


class MeResponse(BaseModel):
    guardian_id: int
    email: str
    name: str
    birth_date: date
    gender: str | None = None
    phone_number: str | None = None
    created_at: datetime

    @field_serializer("created_at")
    def _serialize_kst(self, value: datetime) -> str:
        # 명세서 1절: 일시는 ISO 8601 + KST (2026-11-20T10:30:00+09:00)
        if value.tzinfo is None:
            value = value.replace(tzinfo=config.TIMEZONE)
        return value.astimezone(config.TIMEZONE).isoformat(timespec="seconds")
