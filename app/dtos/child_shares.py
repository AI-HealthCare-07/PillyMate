from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, Field, field_serializer, field_validator

from app.core import config


def _kst(value: datetime) -> str:
    # 명세서 1절: 일시는 ISO 8601 + KST
    if value.tzinfo is None:
        value = value.replace(tzinfo=config.TIMEZONE)
    return value.astimezone(config.TIMEZONE).isoformat(timespec="seconds")


class SharedChildSummary(BaseModel):
    """공유하는(공유받은) 아이 — 이름만 (생년월일 등은 자녀 목록 API에서)."""

    child_id: int
    name: str


class ChildIdsRequest(BaseModel):
    """주보호자가 고른 아이들 (1명 이상, 겹치면 하나로)."""

    child_ids: Annotated[list[int], Field(min_length=1, max_length=20)]

    @field_validator("child_ids")
    @classmethod
    def _unique(cls, value: list[int]) -> list[int]:
        return list(dict.fromkeys(value))


class InviteTokenRequest(BaseModel):
    """미리보기·수락 요청. 토큰을 URL 경로가 아니라 본문으로 받아 nginx 접속 기록에 남지 않게 한다."""

    token: Annotated[str, Field(min_length=1, max_length=100)]


class InviteAcceptRequest(InviteTokenRequest):
    """수락 요청: 링크 토큰 + 주보호자에게 따로 받은 1회용 PIN 6자리."""

    pin: Annotated[str, Field(pattern=r"^\d{6}$", examples=["482913"])]


class InviteCreateResponse(BaseModel):
    """초대 링크 만들기 응답. token·invite_url·pin은 이때 한 번만 내려가고 서버에는 해시만 남는다.

    pin은 링크·QR에 넣지 않는다. 주보호자 화면에만 보여 주고 링크와 따로(말·문자) 전달한다.
    """

    invite_id: int
    token: str
    invite_url: str
    pin: str
    expires_at: datetime  # 링크 만료 (1시간)
    pin_expires_at: datetime  # PIN 만료 (10분). 지나면 POST /caregivers/invites/{invite_id}/pin으로 PIN만 새로 받는다
    children: list[SharedChildSummary]

    @field_serializer("expires_at", "pin_expires_at")
    def _ser(self, value: datetime) -> str:
        return _kst(value)


class InvitePinResponse(BaseModel):
    """PIN만 새로 받기 응답. 링크는 그대로이고 이전 PIN은 바로 못 쓴다. PIN 원문은 이때 한 번만 내려간다."""

    invite_id: int
    pin: str
    pin_expires_at: datetime
    expires_at: datetime  # 링크 만료 (그대로)

    @field_serializer("pin_expires_at", "expires_at")
    def _ser(self, value: datetime) -> str:
        return _kst(value)


class InviteSummary(BaseModel):
    """아직 수락·취소·만료되지 않은 초대 (주보호자 화면의 '보낸 초대' 목록)."""

    invite_id: int
    created_at: datetime
    expires_at: datetime  # 링크 만료
    pin_expires_at: datetime  # PIN 만료 (지났으면 PIN만 새로 받기)
    children: list[SharedChildSummary]

    @field_serializer("created_at", "expires_at", "pin_expires_at")
    def _ser(self, value: datetime) -> str:
        return _kst(value)


class InvitePreviewResponse(BaseModel):
    """링크를 연 사람이 PIN을 넣기 전에 보는 정보 — 누가 보냈는지와 아이 수만.

    아이 이름은 PIN까지 맞혀 수락한 뒤에만 알려 준다(InviteAcceptResponse). 링크만 손에 넣은 사람에게 아이 이름이 보이지 않게.
    """

    inviter_name: str
    child_count: int
    expires_at: datetime

    @field_serializer("expires_at")
    def _ser(self, value: datetime) -> str:
        return _kst(value)


class CaregiverResponse(BaseModel):
    """내 부보호자 한 명 — 그 사람에게 보여 주는 아이들."""

    guardian_id: int
    name: str
    linked_at: datetime  # 처음 연결된 시각
    children: list[SharedChildSummary]

    @field_serializer("linked_at")
    def _ser(self, value: datetime) -> str:
        return _kst(value)


class InviteAcceptResponse(BaseModel):
    inviter_name: str
    children: list[SharedChildSummary]  # 이번 수락으로 볼 수 있는 아이 (이미 보던 아이 포함)
