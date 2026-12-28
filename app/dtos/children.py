from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, field_serializer

from app.core import config
from app.dtos.child_consents import ChildConsentState

# 보호자 가입(SignUpRequest.gender)과 같은 값. 자녀는 필수 항목이다 (12/24 결정).
# 그 전에 고르지 않고 등록한 아이는 DB에 NULL로 남아 있어 응답은 None일 수 있다.
ChildGender = Literal["MALE", "FEMALE"]


class ChildCreateRequest(BaseModel):
    """3. 자녀 등록. 나이·동의·체중 범위는 명세 8절 문구로 답하려고 서비스에서 검사한다."""

    name: Annotated[str, Field(max_length=50)]
    birth_date: date
    consent_agreed: bool
    # 동의할 때 본 문구 버전 (화면 CONSENT_VERSION). 항목별 동의 기록(child_consent)에 남긴다
    consent_version: Annotated[str | None, Field(max_length=40)] = None
    gender: ChildGender
    weight_kg: float | None = None
    allergies: str | None = None
    notes: str | None = None


class ChildUpdateRequest(BaseModel):
    """자녀 정보 수정 (명세 9절 PATCH /children/{child_id}).

    보낸 항목만 바꾼다. weight_kg·allergies·notes는 null(또는 빈 문자열)을 보내면 비운다.
    name·birth_date·gender는 비울 수 없다(null이면 400). 동의 시각(consent_agreed_at)은 등록 때 값을 그대로 둔다.
    """

    name: Annotated[str | None, Field(max_length=50)] = None
    birth_date: date | None = None
    gender: ChildGender | None = None
    weight_kg: float | None = None
    allergies: str | None = None
    notes: str | None = None


class ChildVersions(BaseModel):
    """아이 하나의 영역별 버전 토큰 (GET /children/versions). 값은 '달라졌는지'만 본다."""

    profile: str  # 아이 정보와 동의
    records: str  # 처방, 약, 알림 설정, 가이드, 건강기록
    doses: str  # 복약 체크
    as_needed: str  # 필요시 약 기록
    home_meds: str  # 집에서 함께 먹이는 약
    requests: str  # 투약의뢰서와 투약확인서


class ChildResponse(BaseModel):
    """3번 등록 응답이자 4번 목록의 한 줄.

    명세 4번 목록은 child_id·name·birth_date·weight_kg만 정했지만, 처방 올리기 화면이 알레르기를 보여 주므로
    3번 응답과 같은 값을 모두 돌려준다.
    """

    child_id: int
    name: str
    birth_date: date
    gender: str | None = None
    weight_kg: float | None
    allergies: str | None
    notes: str | None
    created_at: datetime
    # REQ-UX-001: OWNER(내가 등록한 아이) | CAREGIVER(공유받은 아이). 화면은 CAREGIVER면 수정·삭제·처방 등록 버튼을 숨긴다
    role: Literal["OWNER", "CAREGIVER"] = "OWNER"
    # 동의 상태 (만 14세 이상 본인 동의·건강정보 동의 철회). 처방 올리기 버튼을 막을지 화면이 이 값으로 정한다
    consent: ChildConsentState | None = None

    @field_serializer("created_at")
    def _serialize_kst(self, value: datetime) -> str:
        # 명세서 1절: 일시는 ISO 8601 + KST (2026-11-20T10:30:00+09:00)
        if value.tzinfo is None:
            value = value.replace(tzinfo=config.TIMEZONE)
        return value.astimezone(config.TIMEZONE).isoformat(timespec="seconds")
