from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, EmailStr, Field, field_serializer

from app.core import config
from app.core.validators import normalize_phone_number
from app.dtos.child_consents import ConsentVersion


def _lower(value: str) -> str:
    return value.strip().lower()


def _ascii_lower(value: str) -> str:
    # DB(utf8mb4_0900_ai_ci)는 ó와 o를 같은 글자로 봐서, 다른 주소가 같은 계정으로 잡히지 않게 영문·숫자·기호만 받는다
    if not value.isascii():
        raise ValueError("이메일은 영문으로 입력해 주세요.")
    return _lower(value)


def _phone(value: str) -> str:
    normalized = normalize_phone_number(value)
    if normalized is None:
        raise ValueError("휴대전화 번호 형식이 맞지 않아요.")
    return normalized


PhoneNumber = Annotated[str, AfterValidator(_phone)]  # 숫자만 남긴 휴대전화 번호. 가입과 내 정보 수정이 함께 쓴다


def _kst(value: datetime) -> str:
    if value.tzinfo is None:
        value = value.replace(tzinfo=config.TIMEZONE)
    return value.astimezone(config.TIMEZONE).isoformat(timespec="seconds")


class SignupCodeRequest(BaseModel):
    email: Annotated[EmailStr, AfterValidator(_ascii_lower)]


class SignupCodeSentResponse(BaseModel):
    expires_at: datetime
    resend_after_seconds: int

    @field_serializer("expires_at")
    def _serialize_kst(self, value: datetime) -> str:
        return _kst(value)


class SignupCodeVerifyRequest(BaseModel):
    email: Annotated[EmailStr, AfterValidator(_ascii_lower)]
    code: Annotated[str, Field(pattern=r"^\d{6}$")]


class SignupCodeVerifiedResponse(BaseModel):
    verification_token: str
    expires_at: datetime

    @field_serializer("expires_at")
    def _serialize_kst(self, value: datetime) -> str:
        return _kst(value)


class PasswordResetCodeRequest(BaseModel):
    email: Annotated[EmailStr, AfterValidator(_ascii_lower)]


class PasswordResetCodeSentResponse(BaseModel):
    """가입하지 않은 이메일에도 똑같이 응답한다."""

    resend_after_seconds: int


class PasswordResetCodeVerifyRequest(BaseModel):
    email: Annotated[EmailStr, AfterValidator(_ascii_lower)]
    code: Annotated[str, Field(pattern=r"^\d{6}$")]


class PasswordResetCodeVerifiedResponse(BaseModel):
    reset_token: str


class PasswordResetRequest(BaseModel):
    email: Annotated[EmailStr, AfterValidator(_ascii_lower)]
    reset_token: Annotated[str, Field(min_length=1, max_length=100)]  # 인증번호 확인에서 받은 토큰
    # 길이(8~64자)는 가입과 같은 문구로 응답하기 위해 서비스에서 확인한다.
    new_password: str


class SignupAgreements(BaseModel):
    """가입 화면이 보여 준 약관 문구 버전. 둘 다 동의해야 가입할 수 있다."""

    terms_version: ConsentVersion  # 서비스 이용약관
    privacy_version: ConsentVersion  # 개인정보 수집·이용


class SignUpRequest(BaseModel):
    email: Annotated[EmailStr, AfterValidator(_ascii_lower)]
    # 길이(8~64자)는 명세 문구로 응답하기 위해 서비스에서 확인한다.
    password: str
    name: Annotated[str, Field(min_length=1, max_length=50)]
    birth_date: date
    gender: Literal["MALE", "FEMALE"] | None = None  # 선택 항목 (서비스에 쓰지 않음)
    phone_number: PhoneNumber
    email_verification_token: Annotated[str, Field(min_length=1, max_length=100)]  # 인증번호 확인에서 받은 토큰
    agreements: SignupAgreements


class SignUpResponse(BaseModel):
    guardian_id: int
    email: str
    name: str
    birth_date: date
    gender: str | None = None
    phone_number: str | None = None


class LoginRequest(BaseModel):
    # 로그인에서는 형식이 틀린 이메일도 422가 아니라 401로 응답한다 (어느 쪽이 틀렸는지 알려 주지 않음).
    email: Annotated[str, AfterValidator(_lower)]
    password: str


class GuardianSummary(BaseModel):
    guardian_id: int
    name: str
    child_count: int


class LoginResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int
    guardian: GuardianSummary
