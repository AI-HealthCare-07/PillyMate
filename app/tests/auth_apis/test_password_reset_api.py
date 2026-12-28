"""비밀번호 다시 정하기 (app/services/password_reset.py). Redis는 가짜로 바꾼다."""

import re
from collections.abc import Iterator
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest
from httpx import Response
from redis.exceptions import ConnectionError as RedisConnectionError
from starlette import status
from tortoise.contrib.test import TestCase

from app.core import config
from app.core.config import Env
from app.models.guardians import Guardian
from app.services import password_reset
from app.services.email_codes import (
    CODE_EXPIRED_MESSAGE,
    CODE_LOCKED_MESSAGE,
    CODE_TOO_SOON_MESSAGE,
    MAIL_FAILED_MESSAGE,
)
from app.services.password_reset import UNAVAILABLE_MESSAGE, VERIFICATION_REQUIRED_MESSAGE
from app.services.signup_verification import SEND_LIMIT_MESSAGE
from app.tests.auth_apis.helpers import post, verified_signup_payload

EMAIL = "forgot@example.com"
OLD = "pilly1234!"
NEW = "Brandnew1!"
SEND = "app.services.password_reset.send_mail"
SEND_URL = "/auth/password-reset/email-code"
VERIFY_URL = "/auth/password-reset/email-code/verify"
RESET_URL = "/auth/password-reset"


class FakeRedis:
    """쓰는 명령만 흉내 낸다. 만료는 테스트에서 forget으로 직접 지운다."""

    def __init__(self) -> None:
        self.values: dict[str, Any] = {}
        self.ttl: dict[str, int] = {}

    async def __aenter__(self) -> "FakeRedis":
        return self

    async def __aexit__(self, *_: Any) -> None:
        return None

    def forget(self, kind: str) -> None:
        for key in [k for k in self.values if k.startswith(f"password-reset:{kind}:")]:
            self._delete(key)

    def _set(self, key: str, value: str, ex: int, nx: bool = False) -> bool | None:
        if nx and key in self.values:
            return None
        self.values[key], self.ttl[key] = value, ex
        return True

    def _delete(self, key: str) -> int:
        self.ttl.pop(key, None)
        return int(self.values.pop(key, None) is not None)

    def _add(self, key: str, amount: int) -> int:
        self.values[key] = int(self.values.get(key, 0)) + amount
        return self.values[key]

    async def set(self, key: str, value: str, ex: int, nx: bool = False) -> bool | None:
        return self._set(key, value, ex, nx)

    async def get(self, key: str) -> Any:
        return self.values.get(key)

    async def delete(self, key: str) -> int:
        return self._delete(key)

    async def decr(self, key: str) -> int:
        return self._add(key, -1)

    def pipeline(self, transaction: bool = True) -> "FakePipeline":
        return FakePipeline(self)


class FakePipeline:
    def __init__(self, redis: FakeRedis) -> None:
        self.redis = redis
        self.results: list[Any] = []

    async def __aenter__(self) -> "FakePipeline":
        return self

    async def __aexit__(self, *_: Any) -> None:
        return None

    def get(self, key: str) -> None:
        self.results.append(self.redis.values.get(key))

    def set(self, key: str, value: str, ex: int) -> None:
        self.results.append(self.redis._set(key, value, ex))

    def delete(self, key: str) -> None:
        self.results.append(self.redis._delete(key))

    def incr(self, key: str) -> None:
        self.results.append(self.redis._add(key, 1))

    def expire(self, key: str, seconds: int, nx: bool = False) -> None:
        if not (nx and key in self.redis.ttl):
            self.redis.ttl[key] = seconds
        self.results.append(True)

    async def execute(self) -> list[Any]:
        return self.results


def mailed_code(send: AsyncMock) -> str:
    assert send.await_args is not None
    match = re.search(r"인증번호: (\d{6})", send.await_args.args[2])
    assert match is not None
    return match.group(1)


def wrong(code: str) -> str:
    return f"{(int(code) + 1) % 1_000_000:06d}"


async def sign_up(email: str = EMAIL) -> None:
    response = await post("/auth/signup", json=await verified_signup_payload(email=email))
    assert response.status_code == status.HTTP_201_CREATED, response.text


async def ask(email: str = EMAIL) -> Response:
    return await post(SEND_URL, json={"email": email})


async def verify(code: str, email: str = EMAIL) -> Response:
    return await post(VERIFY_URL, json={"email": email, "code": code})


async def save(token: str, email: str = EMAIL, password: str = NEW) -> Response:
    return await post(RESET_URL, json={"email": email, "reset_token": token, "new_password": password})


async def reset(code: str, email: str = EMAIL, password: str = NEW) -> Response:
    """번호 확인부터 저장까지. 번호가 맞지 않으면 그 응답을 돌려준다."""
    checked = await verify(code, email)
    if checked.status_code != status.HTTP_200_OK:
        return checked
    return await save(checked.json()["reset_token"], email, password)


async def login_status(password: str, email: str = EMAIL) -> int:
    return (await post("/auth/login", json={"email": email, "password": password})).status_code


class TestPasswordResetAPI(TestCase):
    @pytest.fixture(autouse=True)
    def fakes(self) -> Iterator[None]:
        self.redis = FakeRedis()
        with patch.object(password_reset, "_client", lambda: self.redis), patch(SEND, AsyncMock()) as send:
            self.send = send
            yield

    async def test_reset_changes_only_that_password(self) -> None:
        await sign_up()
        await sign_up("other@example.com")
        sent = await ask("Forgot@Example.com")  # 대문자로 넣어도 같은 계정
        assert (sent.status_code, sent.json()) == (status.HTTP_200_OK, {"resend_after_seconds": 60})
        assert self.send.await_args.args[0] == EMAIL

        with patch.object(password_reset, "clear_attempts", AsyncMock()) as clear:
            done = await reset(mailed_code(self.send))

        assert (done.status_code, done.content) == (status.HTTP_204_NO_CONTENT, b"")
        clear.assert_awaited_once_with(EMAIL)  # 5번 틀려 막힌 로그인을 푼다
        assert await login_status(NEW) == status.HTTP_200_OK
        assert await login_status(OLD) == status.HTTP_401_UNAUTHORIZED
        assert await login_status(OLD, "other@example.com") == status.HTTP_200_OK

    async def test_code_works_once(self) -> None:
        await sign_up()
        await ask()
        code = mailed_code(self.send)
        await reset(code)
        again = await reset(code, password="Another1!")
        assert (again.status_code, again.json()) == (status.HTTP_410_GONE, {"detail": CODE_EXPIRED_MESSAGE})
        assert await login_status(NEW) == status.HTTP_200_OK

    async def test_fifth_wrong_code_locks_even_the_right_one(self) -> None:
        await sign_up()
        await ask()
        code = mailed_code(self.send)
        answers = [await reset(wrong(code)) for _ in range(5)]
        assert [a.status_code for a in answers] == [status.HTTP_400_BAD_REQUEST] * 4 + [status.HTTP_410_GONE]
        assert "4번" in answers[0].json()["detail"]
        right = await reset(code)
        assert (right.status_code, right.json()) == (status.HTTP_410_GONE, {"detail": CODE_LOCKED_MESSAGE})
        assert await login_status(OLD) == status.HTTP_200_OK

        self.redis.forget("cooldown")
        await ask()  # 새 번호를 받으면 다시 5번까지 넣을 수 있다
        assert (await reset(mailed_code(self.send))).status_code == status.HTTP_204_NO_CONTENT

    async def test_expired_code(self) -> None:
        await sign_up()
        await ask()
        code_ttl = [ttl for key, ttl in self.redis.ttl.items() if ":code:" in key]
        assert code_ttl == [600]
        self.redis.forget("code")
        assert (await reset(mailed_code(self.send))).status_code == status.HTTP_410_GONE
        assert await login_status(OLD) == status.HTTP_200_OK

    async def test_code_of_another_email_is_rejected(self) -> None:
        await sign_up()
        await sign_up("other@example.com")
        await ask()
        code = mailed_code(self.send)
        assert (await reset(code, email="other@example.com")).status_code == status.HTTP_410_GONE
        assert await login_status(OLD, "other@example.com") == status.HTTP_200_OK

    async def test_bad_password_keeps_the_token(self) -> None:
        await sign_up()
        await ask()
        token = (await verify(mailed_code(self.send))).json()["reset_token"]
        short = await save(token, password="short7!")
        assert short.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
        assert short.json() == {"detail": "비밀번호는 8~64자로 입력해 주세요."}
        assert (await save(token)).status_code == status.HTTP_204_NO_CONTENT

    async def test_token_is_needed_works_once_and_only_for_that_email(self) -> None:
        await sign_up()
        await sign_up("other@example.com")
        await ask()
        token = (await verify(mailed_code(self.send))).json()["reset_token"]
        assert token not in repr(self.redis.values)  # 원문은 저장하지 않는다
        assert [ttl for key, ttl in self.redis.ttl.items() if ":token:" in key] == [600]
        for bad in (await save("made-up"), await save(token, email="other@example.com")):
            assert (bad.status_code, bad.json()) == (status.HTTP_410_GONE, {"detail": VERIFICATION_REQUIRED_MESSAGE})
        assert (await save(token)).status_code == status.HTTP_204_NO_CONTENT
        assert (await save(token, password="Another1!")).status_code == status.HTTP_410_GONE
        assert await login_status(NEW) == status.HTTP_200_OK
        assert await login_status(OLD, "other@example.com") == status.HTTP_200_OK

    async def test_expired_token(self) -> None:
        await sign_up()
        await ask()
        token = (await verify(mailed_code(self.send))).json()["reset_token"]
        self.redis.forget("token")
        assert (await save(token)).status_code == status.HTTP_410_GONE
        assert await login_status(OLD) == status.HTTP_200_OK

    async def test_unknown_email_and_demo_look_the_same_but_get_no_mail(self) -> None:
        await sign_up()
        await sign_up(config.DEMO_GUARDIAN_EMAIL)
        before = (await Guardian.get(email=config.DEMO_GUARDIAN_EMAIL.lower())).password_hash
        known = await ask()
        self.send.reset_mock()
        with patch.object(password_reset, "new_code", lambda: "123456"):
            for email in ("nobody@example.com", config.DEMO_GUARDIAN_EMAIL):
                answer = await ask(email)
                assert (answer.status_code, answer.json()) == (known.status_code, known.json())
                assert (await ask(email)).json() == {"detail": CODE_TOO_SOON_MESSAGE}
                assert "4번" in (await reset("654321", email=email)).json()["detail"]
                # 번호를 우연히 맞혀도 바뀌지 않는다
                assert (await reset("123456", email=email)).status_code == status.HTTP_410_GONE
        self.send.assert_not_awaited()
        assert (await Guardian.get(email=config.DEMO_GUARDIAN_EMAIL.lower())).password_hash == before

    async def test_send_limits(self) -> None:
        await sign_up()
        for _ in range(5):
            assert (await ask()).status_code == status.HTTP_200_OK
            soon = await ask()
            assert (soon.status_code, soon.json()) == (
                status.HTTP_429_TOO_MANY_REQUESTS,
                {"detail": CODE_TOO_SOON_MESSAGE},
            )
            self.redis.forget("cooldown")
        sixth = await ask()
        assert (sixth.status_code, sixth.json()) == (
            status.HTTP_429_TOO_MANY_REQUESTS,
            {"detail": SEND_LIMIT_MESSAGE},
        )
        assert self.send.await_count == 5

    async def test_mail_failure_can_be_retried_and_keeps_the_previous_code(self) -> None:
        await sign_up()
        await ask()
        first = mailed_code(self.send)
        self.redis.forget("cooldown")
        self.send.side_effect = OSError("smtp down")
        for _ in range(6):  # 실패는 1분 간격이나 1시간 5번에 세지 않는다
            failed = await ask()
            assert (failed.status_code, failed.json()) == (
                status.HTTP_503_SERVICE_UNAVAILABLE,
                {"detail": MAIL_FAILED_MESSAGE},
            )
        assert (await reset(first)).status_code == status.HTTP_204_NO_CONTENT

    async def test_missing_smtp_fails_outside_local(self) -> None:
        await sign_up()
        self.send.side_effect = password_reset.MailNotConfiguredError()
        with patch.object(config, "ENV", Env.PROD):
            assert (await ask()).status_code == status.HTTP_503_SERVICE_UNAVAILABLE

    async def test_redis_down_returns_503(self) -> None:
        await sign_up()

        class Down(FakeRedis):
            async def __aenter__(self) -> "FakeRedis":
                raise RedisConnectionError("down")

        with patch.object(password_reset, "_client", Down):
            for answer in (await ask(), await verify("123456"), await save("token")):
                assert (answer.status_code, answer.json()) == (
                    status.HTTP_503_SERVICE_UNAVAILABLE,
                    {"detail": UNAVAILABLE_MESSAGE},
                )
        assert await login_status(OLD) == status.HTTP_200_OK

    async def test_redis_keeps_no_raw_email_or_code(self) -> None:
        await sign_up()
        await ask()
        dump = repr(self.redis.values)
        assert EMAIL not in dump
        assert mailed_code(self.send) not in dump
        assert set(self.redis.values) == set(self.redis.ttl)  # 모두 만료 시간이 있다
