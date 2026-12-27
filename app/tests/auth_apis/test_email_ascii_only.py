"""DB가 ó와 o를 같은 글자로 봐서, 가입에 쓰는 이메일은 영문·숫자·기호만 받는다 (app/dtos/auth.py)."""

from unittest.mock import AsyncMock, patch

import pytest
from pydantic import ValidationError
from starlette import status
from tortoise.contrib.test import TestCase

from app.dtos.auth import SignupCodeRequest, SignupCodeVerifyRequest
from app.models.guardians import Guardian
from app.models.signup_email_codes import SignupEmailCode
from app.tests.auth_apis.helpers import SEND, URL, post, verified_signup_payload

NOT_ASCII = ["l\u00f3ck@example.com", "lock@ex\u00e1mple.com", "\ud64d\uae38\ub3d9@example.com"]


@pytest.mark.parametrize("email", NOT_ASCII)
def test_signup_code_requests_reject_non_ascii_email(email: str) -> None:
    with pytest.raises(ValidationError):
        SignupCodeRequest(email=email)
    with pytest.raises(ValidationError):
        SignupCodeVerifyRequest(email=email, code="123456")


def test_ascii_email_is_lowercased() -> None:
    assert SignupCodeRequest(email="Parent+pilly@Example.com").email == "parent+pilly@example.com"


class TestNonAsciiEmailAPI(TestCase):
    async def test_code_is_not_sent(self) -> None:
        with patch(SEND, AsyncMock()) as send:
            response = await post(URL, json={"email": NOT_ASCII[0]})
        assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
        send.assert_not_awaited()
        assert await SignupEmailCode.all().count() == 0

    async def test_signup_is_rejected(self) -> None:
        response = await post("/auth/signup", json=await verified_signup_payload(email=NOT_ASCII[0]))
        assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
        assert await Guardian.all().count() == 0
