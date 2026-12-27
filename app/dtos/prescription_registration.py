from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field, field_serializer

from app.core import config
from app.dtos.diagnosis_codes import DiagnosisCodeResponse
from app.models.prescriptions import PrescriptionStatus, SourceType


class OcrConfidenceJudgement(BaseModel):
    """신뢰도 판정 (ocr.ocr_confidence_policy). RETAKE는 저장하지 않으므로 201 응답에는 OK·REVIEW만 온다."""

    level: Literal["OK", "REVIEW"]
    min_confidence: float | None
    low_confidence_count: int


class MedicationEfficacy(BaseModel):
    """약효 분류 (홈 '오늘 먹을 약' 배지). 찾는 순서는 services/prescription_query.efficacies_of.

    source: insurance_code(내부 허가정보 CSV에서 보험코드로) | name_lookup(내부 허가정보 CSV에서 약 이름으로)
            | mfds_atc(CSV에 없어 식약처 API의 ATC 코드로) | mfds_ingredient(식약처 API, ATC가 없어 주성분으로)
            | pharmacy_bag(앞에서 모두 못 찾아 약봉투에 약국이 인쇄한 분류로)
    atc_code는 mfds_atc일 때만 있고 나머지는 null.
    """

    label: str
    atc_code: str | None
    source: Literal["mfds_atc", "mfds_ingredient", "pharmacy_bag", "insurance_code", "name_lookup"]


class RegisteredMedication(BaseModel):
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
    route: str | None
    dosage_form: str | None
    confidence: float | None
    low_confidence: bool
    is_user_edited: bool
    # S-04에서 고른 제품. 상세를 다시 확정할 때 화면이 그대로 돌려보낸다. 안 골랐거나 허가정보에서 빠진 품목이면 null
    item_seq: str | None = None
    ingredient: str | None = None
    # 6번 상세에서만 채운다. 찾지 못했거나 조회하지 않았으면 null
    efficacy: MedicationEfficacy | None = None
    # OCR이 약 이름을 자동 보정한 약만 채운다(ocr_value_snapshot). 보정하지 않았으면 둘 다 null.
    # name은 지금 적용된 이름(보호자가 고르거나 고친 이름)이라 이 두 값과 다를 수 있다.
    ocr_corrected_name: str | None = None  # 자동 보정된 이름
    name_before_correction: str | None = None  # 처음 인식한 이름
    # 약 이름 확인 단계 (서버에 저장된 OCR 값으로 정함, services/ocr_snapshot.name_review).
    # none: 확인 없음 / notice: 보정 안내만 / required: 보호자가 확인해야 확정 가능(7번 name_checked)
    name_review: Literal["none", "notice", "required"] = "none"
    # code_confirmed(보험코드 품목과 같은 제품) | product_confirmed(코드 없이 상표·함량 그대로, 허가정보의 공식 제품 하나)
    # | name_only(글자 비교로만 고침) | code_conflict(보험코드와 이름이 다른 제품). 확인할 것이 없으면 null
    name_review_reason: str | None = None
    # 항목별 신뢰도가 0.8 미만인(또는 값은 읽었는데 신뢰도가 없는) 칸 이름: name·dose_per_time·unit·daily_count·
    # max_daily_count·total_days·usage. OCR이 항목별 신뢰도를 남기지 않은 예전 데이터는 null(화면은 low_confidence로 경고).
    low_fields: list[str] | None = None
    # 확인할 칸 중 종이에 적힌 숫자가 서로 맞지 않는 칸
    mismatch_low_fields: list[str] = []
    # 필요할 때만 쓰는 약인지 보호자가 골라야 하는지
    as_needed_check: bool = False
    # 확인할 칸 중 위 질문 때문에만 신뢰도를 낮춘 칸
    as_needed_low_fields: list[str] = []
    # 단위를 처방전·약봉투에서 읽지 않고 이름·제형으로 짐작했으면 true. 모르면 null
    unit_inferred: bool | None = None
    # 처방전에 약봉투를 더했을 때(POST /prescriptions/{id}/pill-bag) 이 약을 약봉투와 맞춰 봤는지,
    # 약봉투로 채운 칸, 처방전과 약봉투 값이 다른 칸(dose_per_time·unit·daily_count·total_days·as_needed)
    pill_bag_checked: bool = False
    pill_bag_filled: list[str] = []
    pill_bag_mismatches: list[str] = []
    # 이 약을 먹이는 때 (아침·점심·저녁·자기 전). 복약 알림·복약 체크·투약의뢰서와 같은 규칙
    # (medication_alarms.scheduled_slots)이고, 화면의 복약 달력·홈도 이 값을 그대로 쓴다. 정해진 때가 없는 약(필요시 등)은 [].
    slots: list[str] = []


class PrescriptionRegistrationResponse(BaseModel):
    """5번 처방전 등록 응답. 6번 상세와 같은 형식에 ocr_confidence를 더했다."""

    prescription_id: int
    child_id: int
    source_type: SourceType
    status: PrescriptionStatus
    prescription_date: date | None
    hospital_name: str | None
    diagnosis_extracted: str | None
    diagnosis_codes: list[DiagnosisCodeResponse]  # diagnosis_extracted의 코드마다 쉬운 병명·공식 병명
    diagnosis_codes_checked: bool  # 보호자가 확정 때 기호가 맞다고 확인했는지
    diagnosis_user_input: str | None
    symptom_notes: str | None
    symptoms: list[str] = []  # 보호자가 고른 증상 버튼 값 (diagnosis_input.SYMPTOM_CHOICES 순서)
    image_url: str | None
    has_guide: bool
    created_at: datetime
    duplicate_candidate_ids: list[int] = Field(default_factory=list)
    ocr_confidence: OcrConfidenceJudgement
    medications: list[RegisteredMedication]

    @field_serializer("created_at")
    def _serialize_kst(self, value: datetime) -> str:
        # 명세서 1절: 일시는 ISO 8601 + KST (2026-11-20T10:30:00+09:00)
        if value.tzinfo is None:
            value = value.replace(tzinfo=config.TIMEZONE)
        return value.astimezone(config.TIMEZONE).isoformat(timespec="seconds")
