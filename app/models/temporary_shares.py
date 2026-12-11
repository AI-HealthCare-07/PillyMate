from tortoise import fields, models


class TemporaryShare(models.Model):
    """복약 돌보미 복약 일정 공유."""

    id = fields.BigIntField(primary_key=True)

    child = fields.ForeignKeyField(
        "models.Child",
        related_name="temporary_shares",
        on_delete=fields.CASCADE,
        source_field="child_id",
    )

    token_hash = fields.CharField(
        max_length=64,
        unique=True,
    )

    created_by = fields.ForeignKeyField(
        "models.Guardian",
        related_name="created_temporary_shares",
        on_delete=fields.CASCADE,
    )

    label = fields.CharField(max_length=50)
    pin_hash = fields.CharField(max_length=255)
    pin_attempts = fields.IntField(default=0)
    pin_used_at = fields.DatetimeField(null=True)
    session_token_hash = fields.CharField(
        max_length=64,
        null=True,
        unique=True,
    )
    last_used_at = fields.DatetimeField(null=True)

    items = fields.JSONField(default=list)
    share_date = fields.DateField()
    expires_at = fields.DatetimeField()
    revoked_at = fields.DatetimeField(null=True)
    created_at = fields.DatetimeField(auto_now_add=True)

    class Meta:
        table = "temporary_share"
        table_description = "복약 돌보미 공유 링크"
