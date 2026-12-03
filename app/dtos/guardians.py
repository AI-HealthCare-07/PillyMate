from datetime import date, datetime

from pydantic import BaseModel, Field, field_serializer

from app.core import config


class WithdrawRequest(BaseModel):
    """회원 탈퇴 본인 확인: 지금 비밀번호."""

    password: str = Field(min_length=1, max_length=128)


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
