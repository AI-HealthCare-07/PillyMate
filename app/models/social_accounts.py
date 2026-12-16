"""보호자 소셜 로그인 계정 정보."""

from tortoise import fields, models


class SocialAccount(models.Model):
    id = fields.BigIntField(primary_key=True, source_field="social_account_id")
    guardian: fields.ForeignKeyRelation = fields.ForeignKeyField(
        "models.Guardian",
        related_name="social_accounts",
        on_delete=fields.CASCADE,
        source_field="guardian_id",
    )
    provider = fields.CharField(max_length=20)
    provider_user_id = fields.CharField(max_length=255)
    created_at = fields.DatetimeField(auto_now_add=True)
    updated_at = fields.DatetimeField(auto_now=True)

    class Meta:
        table = "social_account"
        unique_together = (
            ("provider", "provider_user_id"),
            ("guardian", "provider"),
        )
        table_description = "보호자 소셜 로그인 계정"
