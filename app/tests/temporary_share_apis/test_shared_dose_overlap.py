"""돌보미 링크 '먹였어요'의 같은 해열 성분 경고. 공유하지 않은 약의 이름은 나가지 않는다."""

from httpx import ASGITransport, AsyncClient
from tortoise.contrib.test import TestCase

from app.main import app
from app.models.medication_dose_logs import MedicationDoseLog
from app.tests.auth_apis.helpers import BASE_URL
from app.tests.child_apis.test_child_api import login
from app.tests.health_record_apis.test_health_record_api import make_ready_child
from app.tests.home_medication_apis.test_home_medication_dose_api import add, record
from app.tests.medication_dose_apis.test_dose_overlap_warning import scheduled
from app.tests.medication_dose_apis.test_medication_dose_api import TODAY
from app.tests.medication_interaction_apis.test_medication_interaction_api import BRUFEN
from app.tests.temporary_share_apis.test_temporary_share_api import PUBLIC, authenticate, create_link


class TestSharedDoseOverlap(TestCase):
    async def prepare(self, email: str, **medicine):
        owner = await login(email)
        child = await make_ready_child(owner)
        _, mid = await scheduled(child, **medicine)
        assert (await record(owner, child, await add(owner, child))).status_code == 201
        payload = {"label": "돌보미", "share_date": str(TODAY), "items": [{"medication_id": mid, "slot": "아침"}]}
        link = await create_link(owner, f"/children/{child}/temporary-shares", payload)
        return link, {"share_id": link["share_id"], "medication_id": mid, "slot": "아침", "is_taken": True}

    async def test_asks_without_names_then_saves_after_confirm(self) -> None:
        link, body = await self.prepare("share-overlap@example.com")
        async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE_URL) as client:
            assert (await authenticate(client, link)).status_code == 200
            asked = await client.put(f"{PUBLIC}/doses", json={**body, "check_overlap": True})
            assert asked.status_code == 409, asked.text
            detail = asked.json()["detail"]
            assert set(detail) == {"message", "code", "confirm_overlap"}
            assert detail["code"] == "SAME_INGREDIENT"
            assert await MedicationDoseLog.filter(medication_id=body["medication_id"], is_taken=True).count() == 0

            seen = {"check_overlap": True, "confirm_overlap": detail["confirm_overlap"]}
            saved = await client.put(f"{PUBLIC}/doses", json={**body, **seen})
            assert saved.status_code == 200, saved.text
            assert saved.json()["items"][0]["checked_by_label"] == "돌보미"
            # 취소는 묻지 않는다
            undo = await client.put(f"{PUBLIC}/doses", json={**body, "is_taken": False, "check_overlap": True})
            assert undo.status_code == 200, undo.text

    async def test_other_ingredient_and_old_screen_are_not_asked(self) -> None:
        link, body = await self.prepare("share-overlap-no@example.com", name="부루펜시럽", seq=BRUFEN)
        async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE_URL) as client:
            assert (await authenticate(client, link)).status_code == 200
            assert (await client.put(f"{PUBLIC}/doses", json={**body, "check_overlap": True})).status_code == 200

        link, body = await self.prepare("share-overlap-old@example.com")
        async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE_URL) as client:
            assert (await authenticate(client, link)).status_code == 200
            assert (await client.put(f"{PUBLIC}/doses", json=body)).status_code == 200
