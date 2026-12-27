from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field

from app.dtos.prescription_registration import MedicationEfficacy


class TemporaryShareItem(BaseModel):
    medication_id: int = Field(gt=0)
    slot: Literal["아침", "점심", "저녁", "자기 전"]


class TemporaryShareCreateRequest(BaseModel):
    label: str = Field(min_length=1, max_length=50)
    share_date: date
    items: list[TemporaryShareItem] = Field(min_length=1)


class TemporaryShareSummary(BaseModel):
    share_id: int
    child_id: int
    label: str
    share_date: date
    created_at: datetime
    expires_at: datetime
    revoked_at: datetime | None = None
    last_used_at: datetime | None = None
    pin_locked: bool = False


class TemporaryShareCreateResponse(TemporaryShareSummary):
    share_url: str
    pin: str


class TemporarySharePinRequest(BaseModel):
    token: str = Field(min_length=1, max_length=128)
    pin: str = Field(pattern=r"^[0-9]{6}$")


class TemporaryShareSessionResponse(BaseModel):
    share_id: int
    session_token: str
    expires_at: datetime


class TemporaryShareAccessRequest(BaseModel):
    share_id: int = Field(gt=0)
    session_token: str = Field(min_length=1, max_length=128)


class TemporaryShareMedicationResponse(BaseModel):
    medication_id: int
    prescription_id: int
    medication_name: str
    dose_per_time: Decimal | None = None
    unit: str | None = None
    usage: str | None = None
    # 화면이 '먹였어요/발랐어요/사용했어요'를 고를 때 쓴다 (careVerb.js)
    dosage_form: str | None = None
    route: str | None = None
    slot: str
    is_taken: bool
    checked_at: datetime | None = None
    checked_by_label: str | None = None
    # 이 링크(돌보미)가 먹였다고 남긴 기록인지. 돌보미는 이 기록만 취소할 수 있다
    checked_by_me: bool = False
    # 약 이름 옆 약효 딱지(홈과 같은 값). 확실하지 않으면 null
    efficacy: MedicationEfficacy | None = None


class TemporaryShareDetailResponse(BaseModel):
    child_name: str
    label: str
    share_date: date
    expires_at: datetime
    items: list[TemporaryShareMedicationResponse]


class TemporaryShareDoseRequest(TemporaryShareAccessRequest):
    medication_id: int = Field(gt=0)
    slot: Literal["아침", "점심", "저녁", "자기 전"]
    is_taken: bool
    # 보호자 복약 체크(DoseCheckRequest)와 같은 뜻. 돌보미에게는 약 이름 없이 겹친다는 사실만 알린다.
    check_overlap: bool = False
    confirm_overlap: str | None = Field(default=None, max_length=4000)
