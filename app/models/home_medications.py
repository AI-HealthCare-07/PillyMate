from tortoise import fields, models


class HomeMedication(models.Model):
    """처방전 없이 집에서 함께 먹이는 약 (영양제·상비약·다른 병원 약 등, 12/22 추가).

    처방과 함께 먹는 약 확인(같은 성분·식약처 DUR 병용금기·효능군 중복)에 넣으려고 보호자가 직접 적는다.
    약 검색에서 고르면 item_seq(품목기준코드)가 있고, 직접 적은 이름만 있으면 이름으로 허가 품목을 찾는다.
    그만 먹이면 ended_on을 적고, 잘못 적은 약은 지운다(행 삭제).
    """

    id = fields.BigIntField(primary_key=True, source_field="home_medication_id")
    child: fields.ForeignKeyRelation = fields.ForeignKeyField(
        "models.Child", related_name="home_medications", on_delete=fields.CASCADE, source_field="child_id"
    )
    name = fields.CharField(max_length=200, description="약 이름 (보호자가 적거나 약 검색에서 고른 이름)")
    item_seq = fields.CharField(max_length=20, null=True, description="약 검색에서 고른 품목기준코드")
    started_on = fields.DateField(description="먹이기 시작한 날 (한국 날짜)")
    ended_on = fields.DateField(null=True, description="그만 먹인 날 (포함). 비어 있으면 아직 먹이는 중")
    created_by_guardian: fields.ForeignKeyNullableRelation = fields.ForeignKeyField(
        "models.Guardian", related_name="created_home_medications", null=True, on_delete=fields.SET_NULL
    )
    created_at = fields.DatetimeField(auto_now_add=True)
    updated_at = fields.DatetimeField(auto_now=True)

    class Meta:
        table = "home_medication"
        table_description = "집에서 함께 먹이는 약"
        indexes = (("child", "started_on"),)
