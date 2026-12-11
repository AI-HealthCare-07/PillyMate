"""자녀 동의 기록 (개인정보 보호법 제22조·제22조의2·제23조).

- ChildConsent: 동의 항목마다 한 줄. 건강정보(민감정보) 동의를 다른 동의와 따로 남긴다(제23조 제1항 제1호).
  · item: GUARDIAN(법정대리인 확인·자녀 등록), PERSONAL(자녀 개인정보), HEALTH(자녀 건강정보)
  · subject: 누가 동의했나. GUARDIAN = 보호자(만 14세 미만은 법정대리인 동의), CHILD = 만 14세 이상 아이 본인
  · version: 동의할 때 본 문구 버전 (화면 CONSENT_VERSION). 문구가 바뀌면 누가 어떤 문구에 동의했는지 알 수 있다.
  · withdrawn_at: 철회한 시각 (제37조). 줄을 지우지 않고 남겨 언제 동의하고 철회했는지 기록한다.
  · confirmed_at: 법정대리인 확인 시각 (GUARDIAN 항목만, 시행령 제17조의2). 가입 이메일로 받은 인증번호를 앱에 넣은 시각.
- ChildConsentLink: 만 14세 이상 아이 본인 동의용 1회용 링크. 원문 토큰은 저장하지 않고 SHA-256만 저장한다.
- GuardianConfirmCode: 만 14세 미만 아이 법정대리인 확인용 이메일 인증번호(OTP). 6자리, 10분, 5번 틀리면 무효.
  번호는 저장하지 않고 행마다 다른 salt를 붙인 SHA-256만 저장한다.
"""

from enum import StrEnum

from tortoise import fields, models


class ConsentItem(StrEnum):
    GUARDIAN = "GUARDIAN"
    PERSONAL = "PERSONAL"
    HEALTH = "HEALTH"


class ConsentSubject(StrEnum):
    GUARDIAN = "GUARDIAN"
    CHILD = "CHILD"


class ChildConsent(models.Model):
    id = fields.BigIntField(primary_key=True, source_field="consent_id")
    child: fields.ForeignKeyRelation = fields.ForeignKeyField(
        "models.Child", related_name="consents", on_delete=fields.CASCADE, source_field="child_id"
    )
    item = fields.CharEnumField(ConsentItem, max_length=20, description="GUARDIAN | PERSONAL | HEALTH")
    subject = fields.CharEnumField(ConsentSubject, max_length=20, description="GUARDIAN(보호자) | CHILD(아이 본인)")
    guardian: fields.ForeignKeyNullableRelation = fields.ForeignKeyField(
        "models.Guardian",
        related_name="child_consents",
        null=True,
        on_delete=fields.SET_NULL,
        source_field="guardian_id",
        description="동의한 보호자 (아이 본인 동의면 NULL)",
    )
    version = fields.CharField(max_length=40, description="동의할 때 본 문구 버전")
    agreed_at = fields.DatetimeField(description="동의 시각")
    withdrawn_at = fields.DatetimeField(null=True, description="철회 시각")
    confirmed_at = fields.DatetimeField(null=True, description="법정대리인 확인 시각 (GUARDIAN 항목, 이메일 인증번호)")

    class Meta:
        table = "child_consent"
        table_description = "자녀 동의 기록 (항목별)"


class ChildConsentLink(models.Model):
    id = fields.BigIntField(primary_key=True, source_field="link_id")
    child: fields.ForeignKeyRelation = fields.ForeignKeyField(
        "models.Child", related_name="consent_links", on_delete=fields.CASCADE, source_field="child_id"
    )
    token_hash = fields.CharField(max_length=64, unique=True, description="토큰의 SHA-256 (원문은 저장하지 않음)")
    expires_at = fields.DatetimeField(description="만료 시각")
    used_at = fields.DatetimeField(null=True, description="아이가 동의한 시각 (1회용)")
    created_at = fields.DatetimeField(auto_now_add=True)

    class Meta:
        table = "child_consent_link"
        table_description = "만 14세 이상 아이 본인 동의 링크"


class GuardianConfirmCode(models.Model):
    id = fields.BigIntField(primary_key=True, source_field="code_id")
    child: fields.ForeignKeyRelation = fields.ForeignKeyField(
        "models.Child", related_name="guardian_codes", on_delete=fields.CASCADE, source_field="child_id"
    )
    salt = fields.CharField(max_length=32, description="번호 해시에 붙이는 무작위 값")
    code_hash = fields.CharField(max_length=64, description="SHA-256(salt:번호). 번호 원문은 저장하지 않음")
    expires_at = fields.DatetimeField(description="만료 시각 (발급 10분 뒤)")
    attempts = fields.SmallIntField(default=0, description="틀린 횟수 (5번이면 무효)")
    used_at = fields.DatetimeField(null=True, description="맞는 번호를 넣은 시각 (1회용)")
    created_at = fields.DatetimeField(auto_now_add=True)

    class Meta:
        table = "guardian_confirm_code"
        table_description = "만 14세 미만 아이 법정대리인 확인 이메일 인증번호"
