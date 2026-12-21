from tortoise import fields, models


class MedicationAsNeededLog(models.Model):
    """필요할 때 먹는 약(필요시 약)을 먹인 기록 — 먹일 때마다 한 줄씩 쌓인다 (12/18 추가).

    필요시 약은 정해진 먹는 때가 없고 하루에 여러 번 먹일 수 있어서,
    약·날짜·먹는 때마다 한 줄인 MEDICATION_DOSE_LOG에 넣지 않고 따로 둔다.
    잘못 누른 기록은 지운다(행 삭제).
    """

    id = fields.BigIntField(primary_key=True, source_field="as_needed_log_id")
    medication: fields.ForeignKeyRelation = fields.ForeignKeyField(
        "models.Medication",
        related_name="as_needed_logs",
        on_delete=fields.CASCADE,
        source_field="medication_id",
    )
    taken_at = fields.DatetimeField(description="먹인 시각")
    checked_by_guardian: fields.ForeignKeyNullableRelation = fields.ForeignKeyField(
        "models.Guardian",
        related_name="checked_as_needed_logs",
        null=True,
        on_delete=fields.SET_NULL,
    )
    checked_by_label = fields.CharField(max_length=50, null=True)
    created_at = fields.DatetimeField(auto_now_add=True)

    class Meta:
        table = "medication_as_needed_log"
        table_description = "필요시 약 복용 기록"
        indexes = (("medication", "taken_at"),)
