"""가입 이메일 인증번호 (보호자 회원가입).

- SignupEmailCode: 인증번호와 인증 뒤 받는 토큰을 한 줄에 같이 둔다. 보호자가 아직 없으므로 FK 없이 이메일로 묶는다.
  · 번호는 저장하지 않고 행마다 다른 salt를 붙인 SHA-256만 저장한다. 6자리, 10분, 5번 틀리면 무효.
  · 토큰 원문도 저장하지 않고 SHA-256만 저장한다. 인증 뒤 30분, 가입에 한 번만 쓴다.
"""

from tortoise import fields, models


class SignupEmailCode(models.Model):
    id = fields.BigIntField(primary_key=True, source_field="code_id")
    email = fields.CharField(max_length=255, db_index=True, description="소문자로 바꿔 저장")
    salt = fields.CharField(max_length=32, description="번호 해시용 무작위 값")
    code_hash = fields.CharField(max_length=64, description="SHA-256(salt:번호). 번호 원문은 저장하지 않음")
    expires_at = fields.DatetimeField(description="만료 시각 (발급 10분 뒤)")
    attempts = fields.SmallIntField(default=0, description="틀린 횟수 (5번이면 무효)")
    verified_at = fields.DatetimeField(null=True, description="맞는 번호를 넣은 시각")
    token_hash = fields.CharField(
        max_length=64, null=True, unique=True, description="인증 토큰의 SHA-256 (원문은 저장하지 않음)"
    )
    token_expires_at = fields.DatetimeField(null=True, description="토큰 만료 시각 (인증 30분 뒤)")
    token_used_at = fields.DatetimeField(null=True, description="가입에 쓴 시각 (1회용)")
    created_at = fields.DatetimeField(auto_now_add=True, description="재발송 간격 계산")

    class Meta:
        table = "signup_email_code"
        table_description = "가입 이메일 인증번호와 인증 토큰"
