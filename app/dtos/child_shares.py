from datetime import datetime

from pydantic import BaseModel, field_serializer

from app.core import config


def _kst(value: datetime) -> str:
    # 명세서 1절: 일시는 ISO 8601 + KST
    if value.tzinfo is None:
        value = value.replace(tzinfo=config.TIMEZONE)
    return value.astimezone(config.TIMEZONE).isoformat(timespec="seconds")


class InviteCreateResponse(BaseModel):
    """초대 링크 만들기 응답. token·invite_url은 이때 한 번만 내려가고 서버에는 해시만 남는다."""

    invite_id: int
    token: str
    invite_url: str
    expires_at: datetime

    @field_serializer("expires_at")
    def _ser(self, value: datetime) -> str:
        return _kst(value)


class InviteSummary(BaseModel):
    """아직 수락·취소·만료되지 않은 초대 (주보호자 화면의 '보낸 초대' 목록)."""

    invite_id: int
    created_at: datetime
    expires_at: datetime

    @field_serializer("created_at", "expires_at")
    def _ser(self, value: datetime) -> str:
        return _kst(value)


class InvitePreviewResponse(BaseModel):
    """링크를 연 사람이 수락 전에 보는 정보 (누가, 어떤 아이를)."""

    child_name: str
    inviter_name: str
    expires_at: datetime

    @field_serializer("expires_at")
    def _ser(self, value: datetime) -> str:
        return _kst(value)


class CaregiverResponse(BaseModel):
    guardian_id: int
    name: str
    linked_at: datetime

    @field_serializer("linked_at")
    def _ser(self, value: datetime) -> str:
        return _kst(value)


class InviteAcceptResponse(BaseModel):
    child_id: int
    child_name: str
