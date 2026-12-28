"""PATCH /me 내 정보 수정: 이름과 휴대전화만, 보낸 항목만 바꾼다."""

from httpx import ASGITransport, AsyncClient, Response
from starlette import status
from tortoise.contrib.test import TestCase

from app.core import config
from app.main import app
from app.models.guardians import Guardian
from app.tests.auth_apis.helpers import get, post, verified_signup_payload

EMAIL = "me@example.com"


async def patch_me(json: object, headers: dict[str, str] | None = None) -> Response:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        return await client.patch("/api/v1/me", json=json, headers=headers)


class TestUpdateMeAPI(TestCase):
    async def login(self, email: str = EMAIL) -> dict[str, str]:
        await post("/auth/signup", json=await verified_signup_payload(email=email))
        login = await post("/auth/login", json={"email": email, "password": "pilly1234!"})
        return {"Authorization": f"Bearer {login.json()['access_token']}"}

    async def test_updates_name_and_phone(self) -> None:
        headers = await self.login()
        before = (await get("/me", headers=headers)).json()

        response = await patch_me({"name": " 이보호 ", "phone_number": "010-9876-5432"}, headers)

        assert response.status_code == status.HTTP_200_OK
        assert response.json() == {**before, "name": "이보호", "phone_number": "01098765432"}
        assert (await get("/me", headers=headers)).json() == response.json()

    async def test_only_sent_field_changes(self) -> None:
        headers = await self.login()

        assert (await patch_me({"phone_number": "01098765432"}, headers)).json()["name"] == "김보호"
        assert (await patch_me({"name": "이보호"}, headers)).json()["phone_number"] == "01098765432"

    async def test_other_fields_and_other_guardian_stay(self) -> None:
        headers = await self.login()
        await self.login("other@example.com")
        before = await Guardian.get(email=EMAIL)

        response = await patch_me(
            {"name": "이보호", "email": "new@example.com", "birth_date": "2020-01-01", "password_hash": "x"}, headers
        )

        assert response.status_code == status.HTTP_200_OK
        after = await Guardian.get(id=before.id)
        assert (after.email, after.birth_date, after.password_hash) == (EMAIL, before.birth_date, before.password_hash)
        assert (await Guardian.get(email="other@example.com")).name == "김보호"

    async def test_invalid_values_change_nothing(self) -> None:
        headers = await self.login()
        for body in (
            {},
            {"email": "new@example.com"},
            {"name": "   "},
            {"name": None},
            {"name": "가" * 51},
            {"phone_number": ""},
            {"phone_number": None},
            {"name": "이보호", "phone_number": "02-123-4567"},
        ):
            with self.subTest(body=body):
                assert (await patch_me(body, headers)).status_code == status.HTTP_422_UNPROCESSABLE_ENTITY
        me = (await get("/me", headers=headers)).json()
        assert (me["name"], me["phone_number"]) == ("김보호", "01012345678")

    async def test_demo_account_cannot_change(self) -> None:
        headers = await self.login(config.DEMO_GUARDIAN_EMAIL)

        response = await patch_me({"name": "이보호"}, headers)

        assert response.status_code == status.HTTP_403_FORBIDDEN
        assert response.json() == {"detail": "데모 계정은 정보를 바꿀 수 없어요."}
        assert (await Guardian.get(email=config.DEMO_GUARDIAN_EMAIL.lower())).name == "김보호"

    async def test_without_token_returns_401(self) -> None:
        assert (await patch_me({"name": "이보호"})).status_code == status.HTTP_401_UNAUTHORIZED
