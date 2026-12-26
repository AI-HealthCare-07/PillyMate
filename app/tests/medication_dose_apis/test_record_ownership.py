"""공유 아이의 복약 취소·삭제는 주보호자 또는 그 기록을 작성한 부보호자만 가능하다."""

from datetime import timedelta

from httpx import ASGITransport, AsyncClient
from tortoise.contrib.test import TestCase

from app.main import app
from app.models.medication_dose_logs import MedicationDoseLog
from app.tests.auth_apis.helpers import BASE_URL
from app.tests.child_apis.test_child_api import login
from app.tests.child_apis.test_child_versions_api import changed_areas, versions
from app.tests.child_share_apis.test_child_invite_api import link_caregiver
from app.tests.health_record_apis.test_health_record_api import make_ready_child
from app.tests.home_medication_apis.test_home_medication_dose_api import add, record
from app.tests.medication_alarm_apis.test_medication_alarm_api import send
from app.tests.medication_as_needed_apis.test_medication_as_needed_api import give
from app.tests.medication_dose_apis.test_medication_dose_api import TODAY, make_prescription, med_id
from app.tests.temporary_share_apis.test_temporary_share_api import PUBLIC, authenticate, create_link


class TestRecordOwnership(TestCase):
    async def asyncSetUp(self) -> None:
        await super().asyncSetUp()
        self.owner = await login("record-owner@example.com")
        self.helper = await login("record-helper@example.com")
        self.other = await login("record-other@example.com")
        self.stranger = await login("record-stranger@example.com")
        self.child = await make_ready_child(self.owner)
        await link_caregiver(self.child, self.owner, self.helper)
        await link_caregiver(self.child, self.owner, self.other)
        self.rx = await make_prescription(self.child)
        self.syrup = await med_id(self.rx, "세토펜현탁액")
        self.bedtime = await med_id(self.rx, "코대원시럽")
        self.fever = await med_id(self.rx, "부루펜시럽")

    def item(self, slot: str, taken: bool = True) -> dict:
        return {
            "medication_id": self.bedtime if slot == "자기 전" else self.syrup,
            "slot": slot,
            "is_taken": taken,
        }

    async def save(self, account: dict, *items: dict):
        return await send(
            "PUT",
            f"/prescriptions/{self.rx.id}/doses",
            json={"dose_date": TODAY.isoformat(), "items": list(items)},
            headers=account,
        )

    async def listed(self, account: dict, kind: str = "doses") -> list[dict]:
        response = await send("GET", f"/children/{self.child}/{kind}", headers=account)
        assert response.status_code == 200, response.text
        return response.json()

    async def test_scheduled_ownership_and_atomic_rejection(self) -> None:
        for account, slot in ((self.owner, "아침"), (self.helper, "점심"), (self.other, "저녁")):
            saved = await self.save(account, self.item(slot))
            assert saved.status_code == 200, saved.text
            assert saved.json()[0]["can_cancel"] is True

        link = await create_link(
            self.owner,
            f"/children/{self.child}/temporary-shares",
            {
                "label": "돌보미",
                "share_date": str(TODAY),
                "items": [{"medication_id": self.bedtime, "slot": "자기 전"}],
            },
        )
        async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE_URL) as client:
            assert (await authenticate(client, link)).status_code == 200
            saved = await client.put(f"{PUBLIC}/doses", json={"share_id": link["share_id"], **self.item("자기 전")})
            assert saved.status_code == 200, saved.text

        # 예전 기록처럼 작성자 ID가 없으면 부보호자에게 권한을 주지 않는다.
        await MedicationDoseLog.create(
            medication_id=self.syrup, dose_date=TODAY - timedelta(days=1), slot="아침", is_taken=True
        )
        assert all(row["can_cancel"] for row in await self.listed(self.owner))
        before = await self.listed(self.helper)
        assert [row["slot"] for row in before if row["can_cancel"]] == ["점심"]
        before_versions = await versions(self.helper)
        for slot in ("아침", "저녁", "자기 전"):
            assert (await self.save(self.helper, self.item(slot, False))).status_code == 403
        # 내 기록을 먼저 처리하고 다른 사람 기록에서 거절돼도 전부 롤백한다.
        denied = await self.save(self.helper, self.item("점심", False), self.item("아침", False))
        assert denied.status_code == 403, denied.text
        assert await self.listed(self.helper) == before
        assert await versions(self.helper) == before_versions
        assert (await self.save(self.stranger, self.item("점심", False))).status_code == 404
        old_body = {"dose_date": str(TODAY - timedelta(days=1)), "items": [self.item("아침", False)]}
        old_path = f"/prescriptions/{self.rx.id}/doses"
        assert (await send("PUT", old_path, headers=self.helper, json=old_body)).status_code == 403

        # 이미 체크한 약을 다시 눌러도 작성자·시각을 가져가지 못한다.
        repeated = await self.save(self.helper, self.item("아침"))
        assert repeated.status_code == 200 and repeated.json()[0]["can_cancel"] is False
        assert await self.listed(self.helper) == before

        cancelled = await self.save(self.helper, self.item("점심", False))
        assert cancelled.status_code == 200 and cancelled.json()[0]["can_cancel"] is False
        assert await changed_areas(self.owner, self.child, before_versions) == {"doses"}
        assert (await send("PUT", old_path, headers=self.owner, json=old_body)).status_code == 200
        primary = await self.save(self.owner, *(self.item(slot, False) for slot in ("아침", "저녁", "자기 전")))
        assert primary.status_code == 200, primary.text
        assert not any(row["is_taken"] for row in await self.listed(self.owner) if row["dose_date"] == str(TODAY))

    async def test_as_needed_deletion(self) -> None:
        ids = []
        for account in (self.owner, self.helper, self.other, self.helper):
            response = await give(account, self.rx.id, self.fever)
            assert response.status_code == 201, response.text
            assert response.json()["can_delete"] is True
            ids.append(response.json()["log_id"])
        await self.check_deletions("as-needed-doses", "/as-needed-doses", ids)

    async def test_home_dose_deletion(self) -> None:
        home_id = await add(self.owner, self.child)
        ids = []
        for account in (self.owner, self.helper, self.other, self.helper):
            response = await record(account, self.child, home_id, check_limits=False)
            assert response.status_code == 201, response.text
            assert response.json()["can_delete"] is True
            ids.append(response.json()["log_id"])
        await self.check_deletions("home-medication-doses", f"/children/{self.child}/home-medication-doses", ids)

    async def check_deletions(self, kind: str, path: str, ids: list[int]) -> None:
        primary, mine, other, mine2 = ids
        before = await self.listed(self.helper, kind)
        assert {row["log_id"] for row in before if row["can_delete"]} == {mine, mine2}
        assert all(row["can_delete"] for row in await self.listed(self.owner, kind))
        before_versions = await versions(self.helper)
        for log_id in (primary, other):
            forbidden = await send("DELETE", f"{path}/{log_id}", headers=self.helper)
            assert forbidden.status_code == 403, forbidden.text
        assert (await send("DELETE", f"{path}/{mine}", headers=self.stranger)).status_code == 404
        assert await self.listed(self.helper, kind) == before
        assert await versions(self.helper) == before_versions

        assert (await send("DELETE", f"{path}/{mine}", headers=self.helper)).status_code == 204
        assert await changed_areas(self.owner, self.child, before_versions) == {"as_needed"}
        assert {row["log_id"] for row in await self.listed(self.owner, kind)} == {primary, other, mine2}
        for log_id in (primary, other, mine2):
            assert (await send("DELETE", f"{path}/{log_id}", headers=self.owner)).status_code == 204
        assert await self.listed(self.helper, kind) == []
