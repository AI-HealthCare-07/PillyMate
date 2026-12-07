from starlette import status
from tortoise.contrib.test import TestCase

from app.models.children import Child
from app.tests.auth_apis.helpers import post
from app.tests.child_apis.test_child_api import child_payload, login, send


class TestChildDaycareClassAPI(TestCase):
    async def test_register_patch_and_clear_daycare_class(self) -> None:
        """반은 선택 항목 — 등록·수정할 수 있고, 빈 문자열이나 null을 보내면 비운다. 보내지 않으면 그대로 둔다."""
        headers = await login("daycare@example.com")
        created = await post("/children", json=child_payload(daycare_class=" 햇살반 "), headers=headers)
        assert created.status_code == status.HTTP_201_CREATED
        assert created.json()["daycare_class"] == "햇살반"
        path = f"/children/{created.json()['child_id']}"

        kept = await send("PATCH", path, json={"weight_kg": 15.2}, headers=headers)
        assert kept.json()["daycare_class"] == "햇살반"
        changed = await send("PATCH", path, json={"daycare_class": "달님반"}, headers=headers)
        assert changed.json()["daycare_class"] == "달님반"
        for empty in ("", None):
            await send("PATCH", path, json={"daycare_class": "달님반"}, headers=headers)
            cleared = await send("PATCH", path, json={"daycare_class": empty}, headers=headers)
            assert cleared.json()["daycare_class"] is None, empty
        assert (await Child.get(id=created.json()["child_id"])).daycare_class is None

    async def test_daycare_class_too_long_is_422(self) -> None:
        headers = await login("daycarelong@example.com")
        response = await post("/children", json=child_payload(daycare_class="반" * 51), headers=headers)
        assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
