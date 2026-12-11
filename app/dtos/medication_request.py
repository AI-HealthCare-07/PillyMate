"""투약의뢰서 (REQ-MED-005).

- 칸 채우기: GET /prescriptions/{prescription_id}/medication-request — 확정한 처방 값으로 의뢰서 칸을 미리 채운다(저장 안 함).
  모르는 값은 짐작하지 않고 null로 두어 보호자가 적게 한다.
- 보내기·공유·투약확인서: 보호자가 보낸 의뢰서를 저장하고, 공유 링크로 교사가 투약확인서를 쓴다.
  약 이름·종류·1회 양·투약 방법·보관 방법은 요청으로 받지 않는다. 서버가 처방에서 다시 찾아 남긴다.
"""

from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, field_serializer

from app.core import config


class MedicationRequestChild(BaseModel):
    name: str
    age_text: str  # '4세 2개월', '생후 8개월' (의뢰일 기준)
    # 어린이집·반은 아이 정보에 저장하지 않고 투약의뢰서를 쓸 때만 받는다. 이 아이가 마지막으로 보낸 의뢰서 값을 미리 채운다
    daycare_name: str | None = None
    daycare_class: str | None


class MedicationRequestGuardian(BaseModel):
    name: str
    phone_number: str | None


class MedicationRequestPeriod(BaseModel):
    start: date
    end: date | None  # 원에서 먹일 약의 복용 기간이 없으면 null


class MedicationRequestItem(BaseModel):
    medication_id: int
    name: str
    form_label: str | None  # 교사가 읽기 쉬운 제형 이름 (물약·가루약·알약·연고 …). 모르면 null
    dose_text: str | None  # 확정한 1회 양 그대로 ('4mL', '1포'). 바르는 약은 '적당량'. 모르면 null
    times: list[str]  # 하루 중 먹는 때 (아침·점심·저녁·자기 전). 필요할 때 먹는 약은 []
    usage: str | None  # 처방전·약봉투에 적힌 용법 그대로
    as_needed: bool
    max_daily_count: int | None  # 필요할 때 먹는 약의 하루 최대 횟수
    storage: str | None  # 약봉투·용법에 인쇄된 보관 방법만. 없으면 null
    end_date: date | None  # 이 약을 마지막으로 먹는 날 (복용 기간이 없으면 null)
    at_daycare: bool  # 원에서 먹일 약으로 미리 골라 둘지 (점심에 먹는 약)


class MedicationRequestResponse(BaseModel):
    prescription_id: int
    suggested: bool  # 가이드 화면에 '투약의뢰서 만들기'를 보여 줄지 (만 7세 미만 + 원에서 먹일 약이 있음)
    request_date: date
    child: MedicationRequestChild
    guardian: MedicationRequestGuardian
    hospital_name: str | None
    prescription_date: date | None
    symptoms: str | None  # 보호자가 적은 증상 메모
    diagnosis: str | None  # 보호자가 적은 병명
    period: MedicationRequestPeriod
    medications: list[MedicationRequestItem]


# ---------------------------------------------------------------- 보내기·공유·투약확인서

Slot = Literal["아침", "점심", "저녁", "자기 전"]
HHMM = Annotated[str, Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$", description="HH:MM")]
Signature = Annotated[
    str, Field(min_length=30, max_length=300_000, description="PNG data URL (data:image/png;base64,...)")
]
ResultValue = Literal["GIVEN", "PARTIAL", "NOT_GIVEN"]
# 공유 링크 토큰. URL 경로가 아니라 요청 본문으로 받는다 (접속 기록에 원문 토큰이 남지 않게, #109와 같은 방식)
ShareToken = Annotated[str, Field(min_length=20, max_length=100, pattern=r"^[A-Za-z0-9_-]+$")]
RequestStatus = Literal["REQUESTED", "CONFIRMED"]


def _kst(value: datetime | None) -> str | None:
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=config.TIMEZONE)
    return value.astimezone(config.TIMEZONE).isoformat(timespec="seconds")


class RequestItemIn(BaseModel):
    medication_id: int
    slot: Slot
    request_time: HHMM


class MedicationRequestCreate(BaseModel):
    request_date: date
    daycare_name: Annotated[str | None, Field(None, max_length=100)]
    class_name: Annotated[str | None, Field(None, max_length=50)]
    symptom: Annotated[str, Field(max_length=500)]
    allergy: Annotated[str | None, Field(None, max_length=200)]
    note: Annotated[str | None, Field(None, max_length=1000)]
    guardian_name: Annotated[str, Field(max_length=50)]
    guardian_phone: Annotated[str, Field(max_length=20)]
    guardian_signature: Signature
    items: Annotated[list[RequestItemIn], Field(max_length=40)]


class RequestItemOut(BaseModel):
    item_id: int
    medication_id: int | None  # 처방을 지우면 null (의뢰서의 약 이름 등은 남는다)
    prescription_id: int
    hospital_name: str | None
    prescription_date: date | None
    source_type: str | None
    slot: str
    request_time: str
    medication_name: str
    dosage_kind: str | None  # null = 확인 필요
    dose_text: str | None  # null = 확인 필요
    method_text: str | None  # null = 확인 필요
    storage_text: str | None  # null = 확인 필요
    result: ResultValue | None
    given_time: str | None
    given_amount: str | None
    result_reason: str | None


class SentRequestOut(BaseModel):
    """보호자·교사가 함께 보는 의뢰서 본문. 아이는 이름만 담는다 (생년월일·체중·병명 없음)."""

    request_id: int
    child_name: str
    request_date: date
    daycare_name: str | None
    class_name: str | None
    symptom: str
    allergy: str | None
    note: str | None
    guardian_name: str
    guardian_phone: str
    guardian_signature: str
    status: RequestStatus
    teacher_name: str | None
    teacher_signature: str | None
    teacher_note: str | None
    confirmed_at: datetime | None
    created_at: datetime
    share_expires_at: datetime | None
    items: list[RequestItemOut]

    @field_serializer("confirmed_at", "created_at", "share_expires_at")
    def _ser_kst(self, value: datetime | None) -> str | None:
        return _kst(value)


class GuardianRequestOut(SentRequestOut):
    """보호자용: 아이 번호를 더한다."""

    child_id: int
    share_active: bool  # 공유 링크가 살아 있는지 (보호자가 공유를 멈췄으면 false — 기간·결과와는 따로)


class CreatedRequestOut(GuardianRequestOut):
    """만들 때만 공유 토큰 원문을 한 번 돌려준다 (서버에는 해시만 남음)."""

    share_token: str


class ShareOut(BaseModel):
    share_token: str
    share_expires_at: datetime

    @field_serializer("share_expires_at")
    def _ser(self, value: datetime) -> str | None:
        return _kst(value)


class ResultCounts(BaseModel):
    given: int
    partial: int
    not_given: int


class RequestSummaryOut(BaseModel):
    request_id: int
    request_date: date
    daycare_name: str | None
    status: RequestStatus
    slots: list[str]
    item_count: int
    results: ResultCounts | None  # 교사 확인 전이면 null
    share_active: bool  # 공유를 멈췄으면 false
    share_expires_at: datetime | None  # 공유 링크(결과 받기) 마감. 지나도록 결과가 없으면 화면은 '링크 만료'로 보인다
    created_at: datetime

    @field_serializer("created_at", "share_expires_at")
    def _ser(self, value: datetime | None) -> str | None:
        return _kst(value)


class ItemResultIn(BaseModel):
    item_id: int
    result: ResultValue
    given_time: HHMM | None = None
    given_amount: Annotated[str | None, Field(None, max_length=50)]
    reason: Annotated[str | None, Field(None, max_length=300)]


class SharedTokenRequest(BaseModel):
    """교사용 의뢰서 보기. 링크의 '#' 뒤 토큰을 화면이 본문으로 보낸다."""

    token: ShareToken


class TeacherResultIn(BaseModel):
    token: ShareToken
    teacher_name: Annotated[str, Field(max_length=50)]
    teacher_signature: Signature
    teacher_note: Annotated[str | None, Field(None, max_length=1000)]
    items: Annotated[list[ItemResultIn], Field(max_length=40)]
