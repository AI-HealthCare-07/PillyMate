from unittest.mock import AsyncMock, Mock, patch

from httpx import ASGITransport, AsyncClient
from tortoise.contrib.test import TestCase

from app.core import config
from app.main import app
from app.models.guardians import Guardian
from app.models.social_accounts import SocialAccount


async def webhook(
    authorization="KakaoAK test-admin-key",
    app_id="12345",
    user_id="10001",
    referrer_type="UNLINK_FROM_APPS",
):
    with (
        patch.object(config, "KAKAO_ADMIN_KEY", "test-admin-key"),
        patch.object(config, "KAKAO_APP_ID", "12345"),
    ):
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            return await client.post(
                "/api/v1/auth/kakao/unlink-webhook",
                headers={"Authorization": authorization},
                data={
                    "app_id": app_id,
                    "user_id": user_id,
                    "referrer_type": referrer_type,
                },
            )


class TestKakaoUnlinkWebhook(TestCase):
    async def test_invalid_authorization(self):
        response = await webhook(authorization="invalid")
        assert response.status_code == 401

    async def test_invalid_app_id(self):
        response = await webhook(app_id="99999")
        assert response.status_code == 403

    async def test_invalid_user_id(self):
        response = await webhook(user_id="invalid")
        assert response.status_code == 400

    async def test_invalid_referrer_type(self):
        response = await webhook(referrer_type="INVALID")
        assert response.status_code == 400

    async def test_unlink_preserves_guardian(self):
        guardian = await Guardian.create(
            email="unlink@example.com",
            password_hash="test-hash",
            name="테스트",
            birth_date="1990-01-01",
        )
        await SocialAccount.create(
            guardian=guardian,
            provider="kakao",
            provider_user_id="10001",
        )

        response = await webhook()
        assert response.status_code == 200
        assert await Guardian.filter(id=guardian.id).exists()
        assert not await SocialAccount.filter(
            provider="kakao",
            provider_user_id="10001",
        ).exists()

        response = await webhook()
        assert response.status_code == 200

    async def test_database_failure(self):
        query = Mock()
        query.delete = AsyncMock(side_effect=RuntimeError("DB error"))

        with patch(
            "app.apis.v1.auth_routers.SocialAccount.filter",
            return_value=query,
        ):
            response = await webhook()

        assert response.status_code == 500
