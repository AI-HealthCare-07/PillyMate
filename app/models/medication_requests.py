from enum import StrEnum

from tortoise import fields, models


class MedicationRequestStatus(StrEnum):
    REQUESTED = "REQUESTED"  # 보호자가 보냄, 교사 확인 전
    CONFIRMED = "CONFIRMED"  # 교사가 투약확인서를 씀


class DoseResult(StrEnum):
    GIVEN = "GIVEN"  # 투약 완료
    PARTIAL = "PARTIAL"  # 일부 투약
    NOT_GIVEN = "NOT_GIVEN"  # 미투약


class MedicationRequest(models.Model):
    """투약의뢰서 (보호자 작성) + 투약확인서 (교사 작성). 어린이집에 약을 맡길 때 쓴다.

    약 정보는 항목(MedicationRequestItem)에 보낸 날 기준으로 남긴다. 공유 링크 토큰은 해시만 저장한다.
    """

    id = fields.BigIntField(primary_key=True, source_field="request_id")
    child: fields.ForeignKeyRelation = fields.ForeignKeyField(
        "models.Child",
        related_name="medication_requests",
        on_delete=fields.CASCADE,
        source_field="child_id",
    )
    request_date = fields.DateField(description="어린이집에서 먹일 날 (KST)")
    daycare_name = fields.CharField(max_length=100, null=True)
    class_name = fields.CharField(max_length=50, null=True)
    symptom = fields.CharField(max_length=500, description="보호자가 적은 지금 증상 (병명 아님)")
    allergy = fields.CharField(max_length=200, null=True)
    note = fields.CharField(max_length=1000, null=True, description="보호자 추가 전달사항")
    guardian_name = fields.CharField(max_length=50)
    guardian_phone = fields.CharField(max_length=20, description="숫자만 (01012345678)")
    guardian_signature = fields.TextField(description="보호자 서명 PNG data URL")
    status = fields.CharEnumField(MedicationRequestStatus, max_length=20, default=MedicationRequestStatus.REQUESTED)
    share_token_hash = fields.CharField(max_length=64, null=True, unique=True, description="공유 링크 토큰의 SHA-256")
    share_expires_at = fields.DatetimeField(null=True, description="공유 링크 만료 시각")
    teacher_name = fields.CharField(max_length=50, null=True)
    teacher_signature = fields.TextField(null=True, description="교사 서명 PNG data URL")
    teacher_note = fields.CharField(max_length=1000, null=True)
    confirmed_at = fields.DatetimeField(null=True, description="교사가 투약확인서를 보낸 시각")
    created_at = fields.DatetimeField(auto_now_add=True)
    updated_at = fields.DatetimeField(auto_now=True)

    class Meta:
        table = "medication_request"
        table_description = "투약의뢰서·투약확인서"


class MedicationRequestItem(models.Model):
    """투약의뢰서의 약 한 줄 (먹는 때 × 약). 약 정보는 보낸 날의 처방 값을 그대로 남긴다(없으면 NULL = 확인 필요)."""

    id = fields.BigIntField(primary_key=True, source_field="item_id")
    request: fields.ForeignKeyRelation = fields.ForeignKeyField(
        "models.MedicationRequest",
        related_name="items",
        on_delete=fields.CASCADE,
        source_field="request_id",
    )
    # 처방을 지워도 보낸 의뢰서는 남는다 (약 이름 등은 아래 칸에 남아 있음)
    medication: fields.ForeignKeyNullableRelation = fields.ForeignKeyField(
        "models.Medication",
        related_name="request_items",
        null=True,
        on_delete=fields.SET_NULL,
        source_field="medication_id",
    )
    prescription_id = fields.BigIntField(description="보낸 날의 처방 번호 (묶어 보이기용, FK 아님)")
    hospital_name = fields.CharField(max_length=100, null=True)
    prescription_date = fields.DateField(null=True)
    source_type = fields.CharField(max_length=20, null=True, description="PRESCRIPTION | PILL_BAG")
    slot = fields.CharField(max_length=10, description="먹는 때: 아침·점심·저녁·자기 전")
    request_time = fields.TimeField(description="보호자가 요청한 투약 시각")
    medication_name = fields.CharField(max_length=100)
    dosage_kind = fields.CharField(max_length=30, null=True, description="약 종류 (제형). NULL이면 확인 필요")
    dose_text = fields.CharField(max_length=50, null=True, description="1회 용량. NULL이면 확인 필요")
    method_text = fields.CharField(max_length=200, null=True, description="투약 방법 (먹는 약·바르는 약 + 용법)")
    storage_text = fields.CharField(max_length=300, null=True, description="보관 방법 (가이드). NULL이면 확인 필요")
    result = fields.CharEnumField(DoseResult, max_length=20, null=True)
    given_time = fields.TimeField(null=True)
    given_amount = fields.CharField(max_length=50, null=True)
    result_reason = fields.CharField(max_length=300, null=True, description="미투약·일부 투약 사유")

    class Meta:
        table = "medication_request_item"
        table_description = "투약의뢰서 약 항목"
