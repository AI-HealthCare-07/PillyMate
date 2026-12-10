"""데모 보호자 시드(app/scripts/seed_guardians.py)의 약관 동의 기록.

- 새로 만들 때만 TERMS·PRIVACY 두 줄을 버전 "seed"로 넣는다. 다시 실행해도 늘어나지 않는다.
- 이미 있던 데모 계정에는 동의 기록을 채우지 않는다.
"""

from datetime import date
from unittest.mock import AsyncMock, patch

from tortoise.contrib.test import TestCase

from app.core import config
from app.models.guardian_consents import GuardianConsent, GuardianConsentItem
from app.models.guardians import Guardian
from app.scripts import seed_guardians


async def run_seed() -> None:
    # 시드는 스스로 DB에 연결하고 닫는다. 테스트에서는 이미 연결된 테스트 DB를 그대로 쓴다.
    with patch.object(seed_guardians, "Tortoise", AsyncMock()):
        await seed_guardians.seed()


class TestSeedDemoGuardianConsents(TestCase):
    async def test_new_demo_guardian_gets_two_seed_consents_once(self) -> None:
        await run_seed()
        await run_seed()

        guardian = await Guardian.get(email=config.DEMO_GUARDIAN_EMAIL.lower())
        consents = await GuardianConsent.filter(guardian_id=guardian.id)
        assert {c.item for c in consents} == {GuardianConsentItem.TERMS, GuardianConsentItem.PRIVACY}
        assert len(consents) == 2
        assert {c.version for c in consents} == {"seed"}

    async def test_existing_demo_guardian_is_not_backfilled(self) -> None:
        guardian = await Guardian.create(
            email=config.DEMO_GUARDIAN_EMAIL.lower(), password_hash="x", name="데모", birth_date=date(1990, 1, 1)
        )

        await run_seed()

        assert await GuardianConsent.filter(guardian_id=guardian.id).count() == 0
