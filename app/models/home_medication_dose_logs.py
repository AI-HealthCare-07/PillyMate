from tortoise import fields, models


class HomeMedicationDoseLog(models.Model):
    """집에서 쓰는 약을 먹이거나 쓸 때마다 한 줄씩 남긴다."""

    id = fields.BigIntField(primary_key=True, source_field="home_dose_log_id")
    home_medication: fields.ForeignKeyRelation = fields.ForeignKeyField(
        "models.HomeMedication", related_name="dose_logs", on_delete=fields.CASCADE, source_field="home_medication_id"
    )
    taken_at = fields.DatetimeField(description="먹이거나 쓴 시각")
    checked_by_guardian: fields.ForeignKeyNullableRelation = fields.ForeignKeyField(
        "models.Guardian", related_name="checked_home_dose_logs", null=True, on_delete=fields.SET_NULL
    )
    created_at = fields.DatetimeField(auto_now_add=True)

    class Meta:
        table = "home_medication_dose_log"
        table_description = "집에서 쓰는 약 복용 기록"
        indexes = (("home_medication", "taken_at"),)
