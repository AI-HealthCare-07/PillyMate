from datetime import timedelta
from unittest.mock import AsyncMock, patch

from starlette import status
from tortoise.contrib.test import TestCase
from tortoise.timezone import now

from app.core import config
from app.models.guardian_consents import GuardianConsent, GuardianConsentItem
from app.models.guardians import Guardian
from app.models.signup_email_codes import SignupEmailCode
from app.services.child_shares import hash_token
from app.services.signup_verification import SIGNUP_VERIFICATION_REQUIRED_MESSAGE, TERMS_CHANGED_MESSAGE
from app.tests.auth_apis.helpers import (
    SEND,
    URL,
    VERIFY_URL,
    age_rows,
    birth_date_years_ago,
    mailed_code,
    post,
    verified_signup_payload,
)


class TestSignupAPI(TestCase):
    async def test_signup_success(self) -> None:
        response = await post("/auth/signup", json=await verified_signup_payload())

        assert response.status_code == status.HTTP_201_CREATED
        body = response.json()
        assert set(body) == {"guardian_id", "email", "name", "birth_date", "gender", "phone_number"}
        assert body["email"] == "parent@example.com"
        assert body["name"] == "김보호"
        assert body["birth_date"] == "1990-05-14"
        assert body["gender"] == "FEMALE"
        assert body["phone_number"] == "01012345678"  # 숫자만 저장

        guardian = await Guardian.get(id=body["guardian_id"])
        assert guardian.password_hash != "pilly1234!"  # 해시로 저장

    async def test_email_is_saved_in_lowercase(self) -> None:
        response = await post("/auth/signup", json=await verified_signup_payload(email="Mom@Example.COM"))
        assert response.status_code == status.HTTP_201_CREATED
        assert response.json()["email"] == "mom@example.com"

    async def test_duplicate_email_ignoring_case_returns_409(self) -> None:
        await post("/auth/signup", json=await verified_signup_payload(email="dup@example.com"))
        response = await post("/auth/signup", json=await verified_signup_payload(email="DUP@example.com"))
        assert response.status_code == status.HTTP_409_CONFLICT
        assert response.json() == {"detail": "이미 가입된 이메일이에요."}

    async def test_missing_field_returns_400(self) -> None:
        payload = await verified_signup_payload()
        del payload["birth_date"]
        response = await post("/auth/signup", json=payload)
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert response.json() == {"detail": "필수 항목을 입력해 주세요: birth_date"}

    async def test_password_length_rule(self) -> None:
        for password in ("short7!", "a" * 65):
            response = await post(
                "/auth/signup", json=await verified_signup_payload(email=f"{len(password)}@ex.com", password=password)
            )
            assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
            assert response.json() == {"detail": "비밀번호는 8~64자로 입력해 주세요."}

        ok = await post("/auth/signup", json=await verified_signup_payload(email="len64@ex.com", password="a" * 64))
        assert ok.status_code == status.HTTP_201_CREATED

    async def test_guardian_must_be_19_or_older(self) -> None:
        under = await post(
            "/auth/signup", json=await verified_signup_payload(email="u@ex.com", birth_date=birth_date_years_ago(19, 1))
        )
        assert under.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
        assert under.json() == {"detail": "만 19세 이상만 가입할 수 있어요."}

        exactly = await post(
            "/auth/signup", json=await verified_signup_payload(email="e@ex.com", birth_date=birth_date_years_ago(19))
        )
        assert exactly.status_code == status.HTTP_201_CREATED

    async def test_invalid_email_format_returns_422(self) -> None:
        response = await post("/auth/signup", json=await verified_signup_payload(email="invalid-email"))
        assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
        assert isinstance(response.json()["detail"], list)

    async def test_phone_number_formats_are_normalized(self) -> None:
        for index, raw in enumerate(["010-9876-5432", "01098765432", "+821098765432"]):
            response = await post(
                "/auth/signup", json=await verified_signup_payload(email=f"phone{index}@example.com", phone_number=raw)
            )
            assert response.status_code == status.HTTP_201_CREATED
            assert response.json()["phone_number"] == "01098765432"

    async def test_invalid_phone_number_returns_422(self) -> None:
        for raw in ["02-123-4567", "010-123-4567", "abc", ""]:
            response = await post("/auth/signup", json=await verified_signup_payload(phone_number=raw))
            assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT, raw

    async def test_invalid_gender_returns_422(self) -> None:
        response = await post("/auth/signup", json=await verified_signup_payload(gender="OTHER"))
        assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT

    async def test_missing_phone_returns_400(self) -> None:
        payload = await verified_signup_payload()
        del payload["phone_number"]
        response = await post("/auth/signup", json=payload)
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert response.json() == {"detail": "필수 항목을 입력해 주세요: phone_number"}

    async def test_gender_is_optional(self) -> None:
        # 보호자 성별은 선택 항목 (서비스에 쓰지 않음). 빼거나 null로 보내도 가입된다
        for i, gender in enumerate(("omit", None)):
            payload = await verified_signup_payload(email=f"nogender{i}@example.com", phone_number=f"010-5555-000{i}")
            if gender == "omit":
                del payload["gender"]
            else:
                payload["gender"] = gender
            response = await post("/auth/signup", json=payload)
            assert response.status_code == status.HTTP_201_CREATED, gender
            assert response.json()["gender"] is None


class TestSignupVerificationAPI(TestCase):
    async def test_signup_saves_two_consents(self) -> None:
        payload = await verified_signup_payload(email="consent@example.com")
        before = now()
        response = await post("/auth/signup", json=payload)
        after = now()

        assert response.status_code == status.HTTP_201_CREATED, response.text
        guardian_id = response.json()["guardian_id"]
        consents = await GuardianConsent.filter(guardian_id=guardian_id).order_by("item")
        assert {c.item for c in consents} == {GuardianConsentItem.TERMS, GuardianConsentItem.PRIVACY}
        assert len(consents) == 2
        versions = {c.item: c.version for c in consents}
        assert versions == {
            GuardianConsentItem.TERMS: config.SIGNUP_TERMS_VERSION,
            GuardianConsentItem.PRIVACY: config.SIGNUP_PRIVACY_VERSION,
        }
        assert len({c.agreed_at for c in consents}) == 1  # 같은 시각
        assert all(before - timedelta(seconds=1) <= c.agreed_at <= after + timedelta(seconds=1) for c in consents)
        assert all(c.withdrawn_at is None for c in consents)

    async def test_signup_deletes_that_emails_code_rows(self) -> None:
        # 가입하면 그 이메일의 인증 줄(쓴 토큰 줄, 예전 번호 줄)을 모두 지운다. 다른 이메일 줄은 그대로.
        await SignupEmailCode.create(email="clean@example.com", salt="s", code_hash="h", expires_at=now())
        await SignupEmailCode.create(email="other@example.com", salt="s", code_hash="h", expires_at=now())
        payload = await verified_signup_payload(email="clean@example.com")

        response = await post("/auth/signup", json=payload)

        assert response.status_code == status.HTTP_201_CREATED, response.text
        assert not await SignupEmailCode.filter(email="clean@example.com").exists()
        assert await SignupEmailCode.filter(email="other@example.com").count() == 1

    async def test_old_terms_version_returns_422(self) -> None:
        # 예전 화면을 띄워 둔 사용자: 서버의 지금 버전과 다르면 동의 기록을 남기지 않고 거절한다
        for agreements in (
            {"terms_version": "draft-old", "privacy_version": config.SIGNUP_PRIVACY_VERSION},
            {"terms_version": config.SIGNUP_TERMS_VERSION, "privacy_version": "draft-old"},
        ):
            payload = await verified_signup_payload(email="oldterms@example.com", agreements=agreements)
            response = await post("/auth/signup", json=payload)

            assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
            assert response.json() == {"detail": TERMS_CHANGED_MESSAGE}
            row = await SignupEmailCode.get(token_hash=hash_token(str(payload["email_verification_token"])))
            assert row.token_used_at is None  # 새로고침 뒤 같은 토큰으로 다시 가입할 수 있다
        assert not await Guardian.filter(email="oldterms@example.com").exists()
        assert await GuardianConsent.all().count() == 0

    async def test_signup_without_token_returns_400(self) -> None:
        payload = await verified_signup_payload(email="notoken@example.com")
        del payload["email_verification_token"]
        response = await post("/auth/signup", json=payload)

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert response.json() == {"detail": "필수 항목을 입력해 주세요: email_verification_token"}

    async def test_send_verify_resend_then_signup_end_to_end(self) -> None:
        with patch(SEND, AsyncMock()) as send:
            sent = await post(URL, json={"email": "New@Example.com"})
            assert sent.status_code == status.HTTP_200_OK, sent.text
            verified = await post(VERIFY_URL, json={"email": "New@Example.com", "code": mailed_code(send)})
            assert verified.status_code == status.HTTP_200_OK, verified.text
            token = verified.json()["verification_token"]
            await age_rows("new@example.com")
            resent = await post(URL, json={"email": "new@example.com"})
            assert resent.status_code == status.HTTP_200_OK, resent.text

        response = await post(
            "/auth/signup",
            json=await verified_signup_payload(email="NEW@example.com", email_verification_token=token),
        )

        assert response.status_code == status.HTTP_201_CREATED, response.text
        assert response.json()["email"] == "new@example.com"
        assert await GuardianConsent.filter(guardian_id=response.json()["guardian_id"]).count() == 2

    async def test_unknown_token_returns_422(self) -> None:
        response = await post(
            "/auth/signup",
            json=await verified_signup_payload(email="unknown@example.com", email_verification_token="not-a-token"),
        )

        assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
        assert response.json() == {"detail": SIGNUP_VERIFICATION_REQUIRED_MESSAGE}
        assert not await Guardian.filter(email="unknown@example.com").exists()

    async def test_token_for_other_email_is_rejected(self) -> None:
        token = (await verified_signup_payload(email="a@example.com"))["email_verification_token"]
        response = await post(
            "/auth/signup", json=await verified_signup_payload(email="b@example.com", email_verification_token=token)
        )

        assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
        assert response.json() == {"detail": SIGNUP_VERIFICATION_REQUIRED_MESSAGE}
        assert not await Guardian.filter(email="b@example.com").exists()
        row = await SignupEmailCode.get(token_hash=hash_token(str(token)))
        assert row.token_used_at is None  # A 이메일 토큰은 쓰이지 않은 채 남는다

    async def test_expired_token_returns_422(self) -> None:
        payload = await verified_signup_payload(email="expired@example.com")
        await SignupEmailCode.filter(email="expired@example.com").update(token_expires_at=now() - timedelta(seconds=1))
        response = await post("/auth/signup", json=payload)

        assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
        assert response.json() == {"detail": SIGNUP_VERIFICATION_REQUIRED_MESSAGE}
        assert not await Guardian.filter(email="expired@example.com").exists()

    async def test_token_cannot_be_reused(self) -> None:
        payload = await verified_signup_payload(email="reuse@example.com")
        first = await post("/auth/signup", json=payload)
        assert first.status_code == status.HTTP_201_CREATED, first.text
        await Guardian.filter(id=first.json()["guardian_id"]).delete()

        again = await post("/auth/signup", json=payload)

        assert again.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
        assert again.json() == {"detail": SIGNUP_VERIFICATION_REQUIRED_MESSAGE}
        assert not await Guardian.filter(email="reuse@example.com").exists()

    async def test_missing_agreements_returns_400(self) -> None:
        payload = await verified_signup_payload(email="agree@example.com")
        del payload["agreements"]
        missing = await post("/auth/signup", json=payload)
        assert missing.status_code == status.HTTP_400_BAD_REQUEST
        assert missing.json() == {"detail": "필수 항목을 입력해 주세요: agreements"}

        empty = await post("/auth/signup", json={**payload, "agreements": {}})
        assert empty.status_code == status.HTTP_400_BAD_REQUEST
        assert "terms_version" in empty.json()["detail"]
        assert "privacy_version" in empty.json()["detail"]

        blank = await post(
            "/auth/signup",
            json={**payload, "agreements": {"terms_version": config.SIGNUP_TERMS_VERSION, "privacy_version": ""}},
        )
        assert blank.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
        assert not await Guardian.filter(email="agree@example.com").exists()

    async def test_failed_token_leaves_no_consents(self) -> None:
        response = await post(
            "/auth/signup",
            json=await verified_signup_payload(email="noconsent@example.com", email_verification_token="wrong"),
        )

        assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
        assert await GuardianConsent.all().count() == 0

    async def test_concurrent_duplicate_rolls_back_token_use(self) -> None:
        # 중복 확인을 지난 뒤 다른 요청이 같은 이메일로 먼저 가입한 경우 (UNIQUE 제약 → 409)
        # except 위치가 아니라 결과(409일 때 토큰 사용 처리가 되돌려졌는지)를 확인한다
        await post("/auth/signup", json=await verified_signup_payload(email="race@example.com"))
        payload = await verified_signup_payload(email="race@example.com")
        with patch(
            "app.repositories.guardian_repository.GuardianRepository.exists_by_email", AsyncMock(return_value=False)
        ):
            response = await post("/auth/signup", json=payload)

        assert response.status_code == status.HTTP_409_CONFLICT
        assert response.json() == {"detail": "이미 가입된 이메일이에요."}
        row = await SignupEmailCode.get(token_hash=hash_token(str(payload["email_verification_token"])))
        assert row.token_used_at is None  # 토큰 사용 처리도 되돌린다
        assert await GuardianConsent.all().count() == 2  # 먼저 가입한 보호자 것만
