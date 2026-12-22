from tortoise import fields, models


class HealthRecord(models.Model):
    """보호자가 직접 남긴 건강기록 — 처방전 없이 다녀온 진료(예방접종, 검진 등) (12/21 추가).

    처방전으로 만든 기록은 처방(PRESCRIPTION)에서 화면이 만들고, 여기에는 직접 적은 기록만 둔다.
    약은 보호자가 적은 이름만 남긴다(처방 약처럼 복약 일정·알림을 만들지 않는다).
    아이를 지우거나 건강정보 동의를 철회하면 함께 지운다.
    """

    id = fields.BigIntField(primary_key=True, source_field="health_record_id")
    child: fields.ForeignKeyRelation = fields.ForeignKeyField(
        "models.Child",
        related_name="health_records",
        on_delete=fields.CASCADE,
        source_field="child_id",
    )
    visit_date = fields.DateField(description="다녀온 날 (KST)")
    hospital = fields.CharField(max_length=100, description="병원 이름")
    title = fields.CharField(max_length=100, description="진료 이유 (예: 예방접종, 감기)")
    medication_names = fields.JSONField(default=list, description="처방받은 약 이름 목록 (보호자가 적은 그대로)")
    note = fields.CharField(max_length=500, null=True, description="메모")
    created_by_guardian: fields.ForeignKeyNullableRelation = fields.ForeignKeyField(
        "models.Guardian",
        related_name="created_health_records",
        null=True,
        on_delete=fields.SET_NULL,
    )
    created_at = fields.DatetimeField(auto_now_add=True)

    class Meta:
        table = "health_record"
        table_description = "직접 남긴 건강기록"
        indexes = (("child", "visit_date"),)
