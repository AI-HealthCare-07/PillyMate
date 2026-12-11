from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, field_serializer

from app.core import config


def _kst(value: datetime | None) -> str | None:
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=config.TIMEZONE)
    return value.astimezone(config.TIMEZONE).isoformat(timespec="seconds")


ConsentVersion = Annotated[str, Field(min_length=1, max_length=40)]


class ChildConsentState(BaseModel):
    """아이 목록·상세에 붙는 동의 상태. 화면은 이 값으로 '자녀 동의 필요'·'건강정보 동의 철회됨'을 보여 준다."""

    health_agreed: bool  # 건강정보 동의가 살아 있나 (보호자·아이 본인 누구든)
    guardian_confirm_required: bool  # 만 14세 미만인데 법정대리인 확인(이메일 인증번호)을 아직 안 함
    guardian_confirmed: bool  # 메일로 받은 인증번호를 넣어 법정대리인 확인을 마침
    child_consent_required: bool  # 만 14세 이상이라 아이 본인 동의가 필요한가
    child_agreed: bool  # 아이 본인이 건강정보에 동의했나
    grace_until: date | None  # 등록 뒤 만 14세가 된 아이: 이 날까지는 본인 동의 없이도 처방을 올릴 수 있다
    can_register_prescription: bool


class ConsentRecord(BaseModel):
    item: Literal["GUARDIAN", "PERSONAL", "HEALTH"]
    subject: Literal["GUARDIAN", "CHILD"]
    version: str
    agreed_at: datetime
    withdrawn_at: datetime | None
    confirmed_at: datetime | None = None  # 법정대리인 확인 시각 (GUARDIAN 항목)

    @field_serializer("agreed_at", "withdrawn_at", "confirmed_at")
    def _serialize_kst(self, value: datetime | None) -> str | None:
        return _kst(value)


class ChildConsentsResponse(BaseModel):
    state: ChildConsentState
    records: list[ConsentRecord]


class HealthConsentRequest(BaseModel):
    """건강정보 동의를 다시 하기 (철회 뒤). version은 화면이 보여 준 문구 버전."""

    version: ConsentVersion


class ChildConsentLinkResponse(BaseModel):
    token: str
    consent_url: str
    expires_at: datetime

    @field_serializer("expires_at")
    def _serialize_kst(self, value: datetime) -> str | None:
        return _kst(value)


class ChildConsentTokenRequest(BaseModel):
    token: Annotated[str, Field(min_length=1, max_length=200)]


class ChildConsentPreviewResponse(BaseModel):
    child_name: str
    guardian_name: str
    expires_at: datetime

    @field_serializer("expires_at")
    def _serialize_kst(self, value: datetime) -> str | None:
        return _kst(value)


class ChildConsentAcceptRequest(BaseModel):
    """아이 본인 동의. 개인정보·건강정보 두 항목을 따로 체크해서 보낸다(제22조·제23조)."""

    token: Annotated[str, Field(min_length=1, max_length=200)]
    version: ConsentVersion
    personal: bool
    health: bool


class GuardianCodeSentResponse(BaseModel):
    """법정대리인 확인 인증번호를 메일로 보냈다. sent_to는 가린 주소(ab***@naver.com)."""

    sent_to: str
    expires_at: datetime

    @field_serializer("expires_at")
    def _serialize_kst(self, value: datetime) -> str | None:
        return _kst(value)


class GuardianCodeRequest(BaseModel):
    """메일로 받은 6자리 인증번호."""

    code: Annotated[str, Field(pattern=r"^\d{6}$")]
