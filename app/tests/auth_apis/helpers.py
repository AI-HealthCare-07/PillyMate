import re
import secrets
from datetime import datetime, timedelta
from unittest.mock import AsyncMock

from dateutil.relativedelta import relativedelta
from httpx import ASGITransport, AsyncClient, Response
from tortoise.timezone import now

from app.core import config
from app.main import app
from app.models.signup_email_codes import SignupEmailCode
from app.services.child_shares import hash_token

BASE_URL = "http://test"

# 가입 이메일 인증번호 API 테스트용
SEND = "app.services.signup_verification.send_mail"
URL = "/auth/signup/email-code"
VERIFY_URL = "/auth/signup/email-code/verify"


def mailed_code(send: AsyncMock) -> str:
    """send_mail 가짜에 넘어간 본문에서 6자리 인증번호를 꺼낸다."""
    match = re.search(r"인증번호: (\d{6})", send.await_args.args[2])
    assert match is not None
    return match.group(1)


async def age_rows(email: str, minutes: int = 2) -> None:
    """재발송 간격(1분)을 넘긴 것처럼 그 이메일의 줄 created_at을 과거로 돌린다."""
    await SignupEmailCode.filter(email=email).update(created_at=now() - timedelta(minutes=minutes))


def signup_payload(**overrides: object) -> dict[str, object]:
    data: dict[str, object] = {
        "email": "parent@example.com",
        "password": "pilly1234!",
        "name": "김보호",
        "birth_date": "1990-05-14",
        "gender": "FEMALE",
        "phone_number": "010-1234-5678",
    }
    data.update(overrides)
    return data


async def verified_signup_payload(**overrides: object) -> dict[str, object]:
    """이메일 인증을 마친 가입 페이로드. 인증 줄(SignupEmailCode)을 DB에 바로 만들고 토큰·약관 동의를 넣는다.

    overrides에 email_verification_token이 있으면 줄을 만들지 않고 그 값만 넣는다
    (같은 token_hash가 두 번 들어가거나, 다른 이메일에 유효한 줄이 생겨 테스트가 거짓으로 통과하지 않게).
    """
    defaults: dict[str, object] = {
        "agreements": {"terms_version": config.SIGNUP_TERMS_VERSION, "privacy_version": config.SIGNUP_PRIVACY_VERSION}
    }
    if "email_verification_token" not in overrides:
        token = secrets.token_urlsafe(32)
        current = now()
        email = str(overrides.get("email", signup_payload()["email"])).strip().lower()
        await SignupEmailCode.create(
            email=email,
            salt="test",
            code_hash="test",
            expires_at=current,
            verified_at=current,
            token_hash=hash_token(token),
            token_expires_at=current + timedelta(minutes=config.SIGNUP_TOKEN_EXPIRE_MINUTES),
        )
        defaults["email_verification_token"] = token
    return signup_payload(**{**defaults, **overrides})


def birth_date_years_ago(years: int, days: int = 0) -> str:
    today = datetime.now(tz=config.TIMEZONE).date()
    return (today - relativedelta(years=years) + relativedelta(days=days)).isoformat()


async def post(path: str, json: object | None = None, headers: dict[str, str] | None = None) -> Response:
    async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE_URL) as client:
        return await client.post(f"/api/v1{path}", json=json, headers=headers)


async def get(path: str, headers: dict[str, str] | None = None) -> Response:
    async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE_URL) as client:
        return await client.get(f"/api/v1{path}", headers=headers)
