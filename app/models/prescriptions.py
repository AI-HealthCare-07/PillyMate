from enum import StrEnum

from tortoise import fields, models


class SourceType(StrEnum):
    PRESCRIPTION = "PRESCRIPTION"
    PILL_BAG = "PILL_BAG"


class PrescriptionStatus(StrEnum):
    UPLOADED = "UPLOADED"
    OCR_DONE = "OCR_DONE"
    CONFIRMED = "CONFIRMED"
    GUIDE_DONE = "GUIDE_DONE"
    FAILED = "FAILED"


class Prescription(models.Model):
    """처방전 (ERD v1.1 2.3 PRESCRIPTION).

    마이그레이션에서 직접 추가하는 것 (Tortoise가 표현하지 못함):
    - CHECK chk_prescription_source_type, chk_prescription_status
      (chk_prescription_diagnosis는 24번에서 지웠다: 병명을 몰라도 확정·가이드를 만들 수 있게)
    - INDEX idx_prescription_child_created (child_id, created_at DESC)

    OCR 원문·마스킹 원문은 저장하지 않는다 (11/24 멘토링 4절). 정리된 항목만 이 표와 medication에 남는다.
    """

    id = fields.BigIntField(primary_key=True, source_field="prescription_id")
    child: fields.ForeignKeyRelation = fields.ForeignKeyField(
        "models.Child",
        related_name="prescriptions",
        on_delete=fields.CASCADE,
        source_field="child_id",
    )
    source_type = fields.CharEnumField(SourceType, max_length=20)
    status = fields.CharEnumField(PrescriptionStatus, max_length=20)
    prescription_date = fields.DateField(null=True, description="처방전은 교부일, 약봉투는 조제일자. 둘 다 없으면 NULL")
    hospital_name = fields.CharField(max_length=100, null=True)
    diagnosis_extracted = fields.CharField(
        max_length=50, null=True, description="OCR 질병분류기호 쉼표 연결 (참고용). 약봉투는 항상 NULL"
    )
    diagnosis_codes_checked = fields.BooleanField(
        default=False,
        description="보호자가 확인 화면에서 처방전 질병분류기호가 맞다고 확인했는지. false면 가이드·챗봇이 기호를 쓰지 않는다",
    )
    diagnosis_user_input = fields.CharField(
        max_length=200,
        null=True,
        description="보호자 입력 병명. NULL이면 병명 모름 (모름·없음·잘 모르겠어요 같은 말은 저장하지 않고 NULL)",
    )
    symptom_notes = fields.TextField(null=True)
    symptoms = fields.JSONField(
        null=True,
        description='보호자가 고른 증상 버튼 값 목록 (예: ["열", "기침"]). 병명을 추측하는 데 쓰지 않는다',
    )
    image_storage_key = fields.CharField(
        max_length=512, null=True, description="저장소 키. 처방을 확정하면 사진을 지우고 NULL"
    )
    created_at = fields.DatetimeField(auto_now_add=True)
    updated_at = fields.DatetimeField(auto_now=True)

    class Meta:
        table = "prescription"
        table_description = "처방전"
