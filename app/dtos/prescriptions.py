"""처방 확정·가이드 API의 요청/응답 형식 (API 명세서 v1.0 7·8·9번).

필수값 누락(400)과 약 규칙(422)은 명세서 문구 그대로 내려고 서비스에서 검사한다.
그래서 여기서는 대부분 None을 허용해 두었다.

요청·응답 형식 (명세서 7·8·9번)
"""

from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field

from app.dtos.base import BaseSerializerModel
from app.dtos.diagnosis_codes import DiagnosisCodeResponse
from app.dtos.prescription_registration import MedicationEfficacy
from app.models.medications import DosageForm, Route
from app.models.prescriptions import PrescriptionStatus, SourceType

Unit = Literal["mL", "포", "정", "캡슐", "g", "방울", "개"]


class MedicationConfirmItem(BaseModel):
    medication_id: Annotated[
        int | None, Field(None, description="OCR로 만들어진 약이면 그 id, 사용자가 새로 넣은 약이면 null")
    ]
    name: Annotated[str | None, Field(None, max_length=100)]
    dose_per_time: Annotated[Decimal | None, Field(None, gt=0, max_digits=7, decimal_places=2)]
    unit: Unit | None = None
    daily_count: Annotated[int | None, Field(None, ge=1, le=24, description="필요시 약이면 null")]
    total_days: Annotated[int | None, Field(None, ge=1, le=365)]
    as_needed: bool = False
    max_daily_count: Annotated[int | None, Field(None, ge=1, le=24, description="필요시 약이면 필수")]
    usage: Annotated[str | None, Field(None, max_length=100)]
    route: Route | None = None
    dosage_form: DosageForm | None = None
    item_seq: Annotated[
        str | None,
        Field(
            None,
            max_length=20,
            description="S-04 약 검색(GET /drugs/search)에서 고른 제품의 item_seq. 안 골랐으면 null",
        ),
    ]
    name_checked: bool = Field(
        False,
        description="약 이름 확인이 꼭 필요한 약(6번 name_review가 required: 자동 보정 근거가 부족하거나 보험코드와 이름이 "
        "다른 제품)을 보호자가 S-04에서 확인했는지(이름을 고르거나, 그대로 맞다고 확인하거나, 직접 고침). 그런 약이 false면 "
        "확정할 수 없다(422). notice·none 약은 보지 않는다. DB에는 저장하지 않는다.",
    )


class PrescriptionConfirmRequest(BaseModel):
    prescription_date: date | None = None
    hospital_name: Annotated[str | None, Field(None, max_length=100)]
    diagnosis_user_input: Annotated[str | None, Field(None, max_length=200)]
    diagnosis_codes_checked: bool | None = Field(
        None,
        description="보호자가 S-04에서 처방전 질병분류기호(diagnosis_codes)가 이번 처방과 맞는지 고른 답. "
        "true(맞아요)일 때만 가이드(질환군·위험 신호·질병관리청 원문)와 챗봇 근거 검색이 기호를 쓴다. "
        "기호가 있는 처방은 true나 false 중 하나를 꼭 보내야 하고, 비우면 422. 기호가 없는 처방은 비워도 되고 false로 저장한다.",
    )
    symptom_notes: str | None = None
    medications: list[MedicationConfirmItem] = Field(default_factory=list)


class EfficacyResponse(BaseSerializerModel):
    """내부 허가정보 CSV로 찾은 약효 분류(services/prescriptions.efficacy_of). 응답에는 MedicationEfficacy로 바꿔 내보낸다."""

    label: str  # 예: 항생제
    source: str  # pharmacy_bag(약봉투 인쇄) | insurance_code(보험코드) | name_lookup(약 이름)
    match: str


class MedicationResponse(BaseSerializerModel):
    medication_id: int
    name: str
    insurance_code: str | None
    dose_per_time: float | None
    unit: str | None
    daily_count: int | None
    total_days: int | None
    as_needed: bool
    max_daily_count: int | None
    usage: str | None
    route: Route | None
    dosage_form: DosageForm | None
    confidence: float | None
    is_user_edited: bool
    item_seq: str | None = None
    ingredient: str | None = None
    # 6번 상세·돌보미 화면과 같은 값(찾는 순서: services/prescription_query.efficacies_of). 확실하지 않으면 null
    efficacy: MedicationEfficacy | None = None
    # 이 약을 먹이는 때 (아침·점심·저녁·자기 전). 복약 알림·복약 체크·투약의뢰서와 같은 규칙
    # (medication_alarms.scheduled_slots)이고, 화면의 복약 달력·홈도 이 값을 그대로 쓴다. 정해진 때가 없는 약(필요시 등)은 [].
    slots: list[str] = []


class PrescriptionDetailResponse(BaseSerializerModel):
    prescription_id: int
    child_id: int
    source_type: SourceType
    status: PrescriptionStatus
    prescription_date: date | None
    hospital_name: str | None
    diagnosis_extracted: str | None
    diagnosis_codes: list[DiagnosisCodeResponse]  # diagnosis_extracted의 코드마다 쉬운 병명·공식 병명
    diagnosis_codes_checked: bool  # 보호자가 기호가 맞다고 확인했는지 (확정 요청 값)
    diagnosis_user_input: str | None
    symptom_notes: str | None
    image_url: str | None
    has_guide: bool
    created_at: datetime
    medications: list[MedicationResponse]


class GuideResponse(BaseSerializerModel):
    guide_id: int
    prescription_id: int
    created_at: datetime
    guide_content: dict[str, Any]
