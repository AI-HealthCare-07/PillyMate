from datetime import date, timedelta

from tortoise.contrib.test import TestCase
from tortoise.exceptions import IntegrityError
from tortoise.timezone import now

from app.models.guardian_consents import GuardianConsent, GuardianConsentItem
from app.models.guardians import Guardian
from app.models.signup_email_codes import SignupEmailCode


class SignupModelsTests(TestCase):
    async def test_guardian_consent_is_deleted_with_guardian(self) -> None:
        guardian = await Guardian.create(
            email="consent@example.com", password_hash="x", name="보호자", birth_date=date(1990, 1, 1)
        )
        await GuardianConsent.create(guardian=guardian, item=GuardianConsentItem.TERMS, version="v1", agreed_at=now())
        guardian_id = guardian.id

        await guardian.delete()

        assert await GuardianConsent.filter(guardian_id=guardian_id).count() == 0

    async def test_token_hash_is_unique(self) -> None:
        expires = now() + timedelta(minutes=10)
        kwargs = {"email": "a@example.com", "salt": "s", "code_hash": "c", "expires_at": expires}
        await SignupEmailCode.create(token_hash="t" * 64, **kwargs)

        with self.assertRaises(IntegrityError):
            await SignupEmailCode.create(token_hash="t" * 64, **kwargs)
