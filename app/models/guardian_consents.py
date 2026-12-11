"""보호자 약관 동의 기록.

- GuardianConsent: 동의 항목마다 한 줄. 보호자가 탈퇴하면 같이 지운다.
  · item: TERMS(서비스 이용약관), PRIVACY(개인정보 수집·이용)
  · version: 동의할 때 화면이 보여 준 문구 버전
  · 이번 변경 전에 가입한 보호자에게는 줄이 없다 (실제 동의 시각이 없어서 채우지 않았다).
"""

from enum import StrEnum

from tortoise import fields, models


class GuardianConsentItem(StrEnum):
    TERMS = "TERMS"
    PRIVACY = "PRIVACY"


class GuardianConsent(models.Model):
    id = fields.BigIntField(primary_key=True, source_field="consent_id")
    guardian: fields.ForeignKeyRelation = fields.ForeignKeyField(
        "models.Guardian", related_name="consents", on_delete=fields.CASCADE, source_field="guardian_id"
    )
    item = fields.CharEnumField(
        GuardianConsentItem, max_length=20, description="TERMS(서비스 이용약관) | PRIVACY(개인정보 수집·이용)"
    )
    version = fields.CharField(max_length=40, description="화면이 보여 준 문구 버전")
    agreed_at = fields.DatetimeField(description="서버가 정한 동의 시각")
    withdrawn_at = fields.DatetimeField(null=True, description="철회 시각 (지금은 쓰지 않음, 선택 항목 대비)")

    class Meta:
        table = "guardian_consent"
        table_description = "보호자 약관 동의 기록 (항목별)"
