import re
from datetime import date, timedelta
from unittest.mock import AsyncMock, patch

from starlette import status
from tortoise.contrib.test import TestCase
from tortoise.timezone import now

from app.core import config
from app.core.config import Env
from app.models.guardians import Guardian
from app.models.signup_email_codes import SignupEmailCode
from app.services import signup_verification as signup_module
from app.services.child_shares import hash_token
from app.services.email_codes import (
    CODE_EXPIRED_MESSAGE,
    CODE_LOCKED_MESSAGE,
    CODE_TOO_SOON_MESSAGE,
    CODE_WRONG_MESSAGE,
    MAIL_FAILED_MESSAGE,
    code_hash,
)
from app.services.signup_verification import (
    EMAIL_TAKEN_MESSAGE,
    SEND_LIMIT_MESSAGE,
    cleanup_signup_email_codes,
    signup_code_cleanup_lifespan,
)
from app.tests.auth_apis.helpers import SEND, URL, VERIFY_URL, age_rows, mailed_code, post


class TestSignupEmailCodeAPI(TestCase):
    async def test_sends_code_to_email(self) -> None:
        with patch(SEND, AsyncMock()) as send:
            response = await post(URL, json={"email": "New@Example.com"})

        assert response.status_code == status.HTTP_200_OK
        body = response.json()
        assert body["resend_after_seconds"] == 60
        assert body["expires_at"].endswith("+09:00")
        assert send.await_args.args[0] == "new@example.com"
        code = mailed_code(send)
        assert len(code) == 6
        assert code in send.await_args.args[1]
        row = await SignupEmailCode.get(email="new@example.com")
        assert code not in row.code_hash
        assert code not in row.salt

    async def test_taken_email_returns_409(self) -> None:
        await Guardian.create(email="taken@example.com", password_hash="x", name="보호자", birth_date=date(1990, 1, 1))
        with patch(SEND, AsyncMock()) as send:
            response = await post(URL, json={"email": "TAKEN@example.com"})

        assert response.status_code == status.HTTP_409_CONFLICT
        assert response.json() == {"detail": EMAIL_TAKEN_MESSAGE}
        send.assert_not_awaited()

    async def test_resend_within_a_minute_returns_429(self) -> None:
        with patch(SEND, AsyncMock()):
            await post(URL, json={"email": "again@example.com"})
            response = await post(URL, json={"email": "again@example.com"})

        assert response.status_code == status.HTTP_429_TOO_MANY_REQUESTS
        assert response.json() == {"detail": CODE_TOO_SOON_MESSAGE}

    async def test_resend_expires_previous_code(self) -> None:
        with patch(SEND, AsyncMock()):
            await post(URL, json={"email": "again@example.com"})
            first = await SignupEmailCode.get(email="again@example.com")
            await age_rows("again@example.com")
            response = await post(URL, json={"email": "again@example.com"})

        assert response.status_code == status.HTTP_200_OK
        await first.refresh_from_db()
        assert first.expires_at <= now()
        assert await SignupEmailCode.filter(email="again@example.com").count() == 2

    async def test_sixth_send_within_an_hour_returns_429(self) -> None:
        # 1분 간격을 지켜도 한 이메일은 1시간에 config.SIGNUP_CODE_SENDS_PER_HOUR번까지만 받는다
        email = "many@example.com"
        with patch(SEND, AsyncMock()) as send:
            for _ in range(config.SIGNUP_CODE_SENDS_PER_HOUR):
                response = await post(URL, json={"email": email})
                assert response.status_code == status.HTTP_200_OK, response.text
                await age_rows(email, minutes=2)
            blocked = await post(URL, json={"email": email})

        assert blocked.status_code == status.HTTP_429_TOO_MANY_REQUESTS
        assert blocked.json() == {"detail": SEND_LIMIT_MESSAGE}
        assert send.await_count == config.SIGNUP_CODE_SENDS_PER_HOUR
        other = await post(URL, json={"email": "someone@example.com"})
        assert other.status_code == status.HTTP_200_OK  # 다른 이메일은 따로 센다

    async def test_sends_older_than_an_hour_do_not_count(self) -> None:
        email = "later@example.com"
        for _ in range(config.SIGNUP_CODE_SENDS_PER_HOUR):
            await SignupEmailCode.create(email=email, salt="s", code_hash="h", expires_at=now())
        await age_rows(email, minutes=61)

        with patch(SEND, AsyncMock()):
            response = await post(URL, json={"email": email})

        assert response.status_code == status.HTTP_200_OK, response.text

    async def test_failed_mail_does_not_count_toward_hourly_limit(self) -> None:
        email = "flaky@example.com"
        with patch(SEND, AsyncMock(side_effect=OSError("boom"))):
            for _ in range(config.SIGNUP_CODE_SENDS_PER_HOUR):
                await post(URL, json={"email": email})
        with patch(SEND, AsyncMock()):
            response = await post(URL, json={"email": email})

        assert response.status_code == status.HTTP_200_OK, response.text

    async def test_mail_failure_returns_503(self) -> None:
        with patch(SEND, AsyncMock(side_effect=OSError("boom"))):
            response = await post(URL, json={"email": "fail@example.com"})

        assert response.status_code == status.HTTP_503_SERVICE_UNAVAILABLE
        assert response.json() == {"detail": MAIL_FAILED_MESSAGE}
        assert await SignupEmailCode.filter(email="fail@example.com").count() == 0

    async def test_mail_failure_then_immediate_retry(self) -> None:
        with patch(SEND, AsyncMock(side_effect=OSError("boom"))):
            failed = await post(URL, json={"email": "retry@example.com"})
        assert failed.status_code == status.HTTP_503_SERVICE_UNAVAILABLE
        with patch(SEND, AsyncMock()):
            response = await post(URL, json={"email": "retry@example.com"})

        assert response.status_code == status.HTTP_200_OK

    async def test_mail_failure_keeps_previous_code(self) -> None:
        with patch(SEND, AsyncMock()):
            await post(URL, json={"email": "keep@example.com"})
        await age_rows("keep@example.com")
        with patch(SEND, AsyncMock(side_effect=OSError("boom"))):
            response = await post(URL, json={"email": "keep@example.com"})

        assert response.status_code == status.HTTP_503_SERVICE_UNAVAILABLE
        row = await SignupEmailCode.get(email="keep@example.com")
        assert row.expires_at > now()

    async def test_no_smtp_on_prod_returns_503(self) -> None:
        with patch.object(config, "SMTP_HOST", ""), patch.object(config, "ENV", Env.PROD):
            response = await post(URL, json={"email": "prod@example.com"})

        assert response.status_code == status.HTTP_503_SERVICE_UNAVAILABLE
        assert response.json() == {"detail": MAIL_FAILED_MESSAGE}
        assert await SignupEmailCode.filter(email="prod@example.com").count() == 0

    async def test_no_smtp_on_local_logs_code_and_succeeds(self) -> None:
        with (
            patch.object(config, "SMTP_HOST", ""),
            patch.object(config, "ENV", Env.LOCAL),
            self.assertLogs("app.services.signup_verification", level="WARNING") as logs,
        ):
            response = await post(URL, json={"email": "local@example.com"})

        assert response.status_code == status.HTTP_200_OK
        text = "\n".join(logs.output)
        found = re.search(r"\b(\d{6})\b", text)
        assert found is not None
        row = await SignupEmailCode.get(email="local@example.com")
        assert code_hash(row.salt, found.group(1)) == row.code_hash
        assert "local@example.com" not in text
        assert "lo***@example.com" in text

    async def test_invalid_email_returns_422(self) -> None:
        response = await post(URL, json={"email": "not-an-email"})
        assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT

    async def test_missing_email_returns_400(self) -> None:
        response = await post(URL, json={})
        assert response.status_code == status.HTTP_400_BAD_REQUEST


async def send_code(email: str) -> str:
    with patch(SEND, AsyncMock()) as send:
        response = await post(URL, json={"email": email})
    assert response.status_code == status.HTTP_200_OK
    return mailed_code(send)


class TestVerifySignupCode(TestCase):
    async def test_right_code_returns_token(self) -> None:
        code = await send_code("new@example.com")

        response = await post(VERIFY_URL, json={"email": "new@example.com", "code": code})

        assert response.status_code == status.HTTP_200_OK
        body = response.json()
        token = body["verification_token"]
        assert len(token) >= 40
        assert body["expires_at"].endswith("+09:00")
        row = await SignupEmailCode.get(email="new@example.com")
        assert row.token_hash == hash_token(token)
        assert row.verified_at is not None
        assert token not in {row.token_hash, row.code_hash, row.salt}

    async def test_wrong_code_returns_400_with_left(self) -> None:
        code = await send_code("new@example.com")
        wrong = "000000" if code != "000000" else "111111"

        response = await post(VERIFY_URL, json={"email": "new@example.com", "code": wrong})

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert response.json() == {"detail": CODE_WRONG_MESSAGE.format(left=4)}

    async def test_fifth_wrong_code_locks(self) -> None:
        code = await send_code("new@example.com")
        wrong = "000000" if code != "000000" else "111111"
        for _ in range(4):
            response = await post(VERIFY_URL, json={"email": "new@example.com", "code": wrong})
            assert response.status_code == status.HTTP_400_BAD_REQUEST

        response = await post(VERIFY_URL, json={"email": "new@example.com", "code": wrong})
        assert response.status_code == status.HTTP_410_GONE
        assert response.json() == {"detail": CODE_LOCKED_MESSAGE}
        assert (await SignupEmailCode.get(email="new@example.com")).attempts == 5

        response = await post(VERIFY_URL, json={"email": "new@example.com", "code": code})
        assert response.status_code == status.HTTP_410_GONE
        assert response.json() == {"detail": CODE_LOCKED_MESSAGE}

    async def test_expired_code_returns_410(self) -> None:
        code = await send_code("new@example.com")
        await SignupEmailCode.filter(email="new@example.com").update(expires_at=now() - timedelta(seconds=1))

        response = await post(VERIFY_URL, json={"email": "new@example.com", "code": code})

        assert response.status_code == status.HTTP_410_GONE
        assert response.json() == {"detail": CODE_EXPIRED_MESSAGE}

    async def test_code_cannot_be_used_twice(self) -> None:
        code = await send_code("new@example.com")
        first = await post(VERIFY_URL, json={"email": "new@example.com", "code": code})
        assert first.status_code == status.HTTP_200_OK

        second = await post(VERIFY_URL, json={"email": "new@example.com", "code": code})

        assert second.status_code == status.HTTP_410_GONE
        assert second.json() == {"detail": CODE_EXPIRED_MESSAGE}

    async def test_verify_ignores_email_case(self) -> None:
        code = await send_code("New@Example.com")

        response = await post(VERIFY_URL, json={"email": "new@example.com", "code": code})

        assert response.status_code == status.HTTP_200_OK

    async def test_verify_lowercases_email_sent_in_mixed_case(self) -> None:
        code = await send_code("new@example.com")

        response = await post(VERIFY_URL, json={"email": "NEW@Example.com", "code": code})

        assert response.status_code == status.HTTP_200_OK

    async def test_code_for_other_email_returns_410(self) -> None:
        code = await send_code("a@example.com")

        response = await post(VERIFY_URL, json={"email": "b@example.com", "code": code})

        assert response.status_code == status.HTTP_410_GONE
        assert response.json() == {"detail": CODE_EXPIRED_MESSAGE}
        row = await SignupEmailCode.get(email="a@example.com")
        assert row.token_hash is None
        assert row.verified_at is None

    async def test_missing_code_returns_400(self) -> None:
        response = await post(VERIFY_URL, json={"email": "new@example.com"})

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert response.json() == {"detail": "필수 항목을 입력해 주세요: code"}

    async def test_malformed_code_returns_422(self) -> None:
        for bad in ("12345", "abcdef"):
            response = await post(VERIFY_URL, json={"email": "new@example.com", "code": bad})
            assert response.status_code == 422, bad

    async def test_resend_after_verify_keeps_token_row(self) -> None:
        code = await send_code("new@example.com")
        verified = await post(VERIFY_URL, json={"email": "new@example.com", "code": code})
        assert verified.status_code == status.HTTP_200_OK
        before = await SignupEmailCode.get(token_hash=hash_token(verified.json()["verification_token"]))
        await age_rows("new@example.com")

        await send_code("new@example.com")

        after = await SignupEmailCode.get(id=before.id)
        assert after.token_hash == before.token_hash
        assert after.token_expires_at == before.token_expires_at
        assert after.expires_at == before.expires_at


class TestCleanupSignupEmailCodes(TestCase):
    async def test_deletes_rows_older_than_a_day(self) -> None:
        current = now()
        old = await SignupEmailCode.create(email="old@example.com", salt="s", code_hash="h", expires_at=current)
        fresh = await SignupEmailCode.create(email="fresh@example.com", salt="s", code_hash="h", expires_at=current)
        await SignupEmailCode.filter(id=old.id).update(created_at=current - timedelta(hours=24, minutes=1))
        await SignupEmailCode.filter(id=fresh.id).update(created_at=current - timedelta(hours=23))

        deleted = await cleanup_signup_email_codes()

        assert deleted == 1
        assert not await SignupEmailCode.filter(id=old.id).exists()
        assert await SignupEmailCode.filter(id=fresh.id).exists()


async def test_lifespan_does_not_start_cleanup_when_interval_is_zero() -> None:
    with (
        patch.object(signup_module.config, "SIGNUP_CODE_CLEANUP_INTERVAL_SECONDS", 0),
        patch.object(signup_module, "_cleanup_loop") as loop,
    ):
        async with signup_code_cleanup_lifespan(None):
            pass
    loop.assert_not_called()


async def test_lifespan_starts_cleanup_and_stops_it_on_exit() -> None:
    with (
        patch.object(signup_module.config, "SIGNUP_CODE_CLEANUP_INTERVAL_SECONDS", 3600),
        patch.object(signup_module, "_cleanup_loop", AsyncMock()) as loop,
    ):
        async with signup_code_cleanup_lifespan(None):
            pass
    loop.assert_called_once_with(3600)
