"""복약 기록에 누가 체크했는지(checked_by_label) — '주보호자 이름'·'부보호자 이름'·돌보미 링크 이름·'보호자'."""

import logging

from httpx import ASGITransport, AsyncClient
from tortoise.contrib.test import TestCase

from app.main import app
from app.models.guardians import Guardian
from app.models.medication_as_needed_logs import MedicationAsNeededLog
from app.models.medication_dose_logs import MedicationDoseLog
from app.models.prescriptions import Prescription
from app.tests.auth_apis.helpers import BASE_URL
from app.tests.child_apis.test_child_api import login
from app.tests.child_share_apis.test_child_invite_api import add_child, link_caregiver
from app.tests.medication_alarm_apis.test_medication_alarm_api import make_child, send
from app.tests.medication_dose_apis.test_medication_dose_api import TODAY, make_prescription, med_id
from app.tests.temporary_share_apis.test_temporary_share_api import PUBLIC, authenticate, create_link

OWNER, HELPER = "김하나", "이두리"


async def rename(email: str, name: str) -> None:
    await Guardian.filter(email=email).update(name=name)


async def check(
    prescription: Prescription, medication_id: int, slot: str, headers: dict[str, str], taken: bool = True
) -> str | None:
    """체크하고 바로 돌아온 응답의 checked_by_label."""
    response = await send(
        "PUT",
        f"/prescriptions/{prescription.id}/doses",
        json={
            "dose_date": TODAY.isoformat(),
            "items": [{"medication_id": medication_id, "slot": slot, "is_taken": taken}],
        },
        headers=headers,
    )
    assert response.status_code == 200, response.text
    label: str | None = response.json()[0]["checked_by_label"]
    return label


async def labels(child_id: int, headers: dict[str, str], kind: str = "doses") -> list[str | None]:
    response = await send("GET", f"/children/{child_id}/{kind}", headers=headers)
    assert response.status_code == 200, response.text
    return [row["checked_by_label"] for row in response.json()]


class TestDoseCheckerLabel(TestCase):
    async def asyncSetUp(self) -> None:
        await super().asyncSetUp()
        self.owner = await login("checker-owner@example.com")
        self.helper = await login("checker-helper@example.com")
        await rename("checker-owner@example.com", OWNER)
        await rename("checker-helper@example.com", HELPER)
        self.child_id = await make_child(self.owner)
        self.helper_id = await link_caregiver(self.child_id, self.owner, self.helper)
        self.prescription = await make_prescription(self.child_id)
        self.syrup = await med_id(self.prescription, "세토펜현탁액")
        self.fever = await med_id(self.prescription, "부루펜시럽")

    async def test_owner_and_caregiver(self) -> None:
        assert await check(self.prescription, self.syrup, "아침", self.owner) == f"주보호자 {OWNER}"
        assert await check(self.prescription, self.syrup, "점심", self.helper) == f"부보호자 {HELPER}"
        # 이미 먹인 약을 다른 사람이 또 눌러도 처음 체크한 사람이 남는다
        assert await check(self.prescription, self.syrup, "점심", self.owner) == f"부보호자 {HELPER}"
        # 안 먹임이면 이름이 없다
        assert await check(self.prescription, self.syrup, "저녁", self.owner, taken=False) is None

        expected = [f"주보호자 {OWNER}", f"부보호자 {HELPER}", None]
        assert await labels(self.child_id, self.owner) == expected
        assert await labels(self.child_id, self.helper) == expected

    async def test_role_follows_the_child(self) -> None:
        # 자기 아이를 먼저 등록한 뒤 다른 아이의 부보호자로 연결된 계정
        mixed = await login("checker-mixed@example.com")
        await rename("checker-mixed@example.com", HELPER)
        own_child = await make_child(mixed)
        await link_caregiver(self.child_id, self.owner, mixed)
        own = await make_prescription(own_child)
        syrup = await med_id(own, "세토펜현탁액")
        assert await check(own, syrup, "아침", mixed) == f"주보호자 {HELPER}"
        assert await check(self.prescription, self.syrup, "점심", mixed) == f"부보호자 {HELPER}"

    async def test_records_saved_before(self) -> None:
        # 이름표 없이 보호자 번호만 저장된 기록 / 체크한 사람을 남기지 않던 때의 기록
        await MedicationDoseLog.create(
            medication_id=self.syrup,
            dose_date=TODAY,
            slot="아침",
            is_taken=True,
            checked_by_guardian_id=self.helper_id,
        )
        await MedicationDoseLog.create(medication_id=self.syrup, dose_date=TODAY, slot="점심", is_taken=True)
        assert await labels(self.child_id, self.owner) == [f"부보호자 {HELPER}", "보호자"]

    async def test_unlinked_withdrawn_or_blank_name(self) -> None:
        await check(self.prescription, self.syrup, "아침", self.helper)
        path = f"/prescriptions/{self.prescription.id}/as-needed-doses"
        await send("POST", path, json={"medication_id": self.fever}, headers=self.helper)

        await rename("checker-helper@example.com", "")
        assert await labels(self.child_id, self.owner) == ["부보호자"]
        await rename("checker-helper@example.com", HELPER)

        # 연결을 끊으면 이름을 보여 주지 않고, 다시 연결하면 나온다
        removed = await send("DELETE", f"/caregivers/{self.helper_id}", headers=self.owner)
        assert removed.status_code == 204, removed.text
        assert await labels(self.child_id, self.owner) == ["보호자"]
        assert await labels(self.child_id, self.owner, "as-needed-doses") == ["보호자"]
        await link_caregiver(self.child_id, self.owner, self.helper)
        assert await labels(self.child_id, self.owner) == [f"부보호자 {HELPER}"]

        # 계정이 지워지면 기록은 남고 체크한 사람 칸만 비워진다
        await Guardian.filter(id=self.helper_id).delete()
        assert await labels(self.child_id, self.owner) == ["보호자"]
        assert await labels(self.child_id, self.owner, "as-needed-doses") == ["보호자"]

    async def test_unlinked_from_one_child_only(self) -> None:
        # 두 아이를 함께 보다가 한 아이에서만 해제하면, 그 아이 기록에서만 이름이 빠진다 (#254 리뷰)
        other_child = await add_child(self.owner, "둘째")
        await link_caregiver(other_child, self.owner, self.helper)
        other = await make_prescription(other_child)
        other_syrup = await med_id(other, "세토펜현탁액")
        for prescription, medication_id in ((self.prescription, self.syrup), (other, other_syrup)):
            assert await check(prescription, medication_id, "아침", self.helper) == f"부보호자 {HELPER}"

        removed = await send("DELETE", f"/children/{other_child}/caregivers/{self.helper_id}", headers=self.owner)
        assert removed.status_code == 204, removed.text
        assert await labels(other_child, self.owner) == ["보호자"]
        assert await labels(self.child_id, self.owner) == [f"부보호자 {HELPER}"]

    async def test_as_needed(self) -> None:
        path = f"/prescriptions/{self.prescription.id}/as-needed-doses"
        for headers, expected in ((self.owner, f"주보호자 {OWNER}"), (self.helper, f"부보호자 {HELPER}")):
            response = await send("POST", path, json={"medication_id": self.fever}, headers=headers)
            assert response.json()["checked_by_label"] == expected
        assert await labels(self.child_id, self.owner, "as-needed-doses") == [f"주보호자 {OWNER}", f"부보호자 {HELPER}"]
        assert await MedicationAsNeededLog.filter(checked_by_label__isnull=False).count() == 0

    async def test_temporary_share_keeps_label_and_hides_names(self) -> None:
        payload = {
            "label": "할머니",
            "share_date": TODAY.isoformat(),
            "items": [{"medication_id": self.syrup, "slot": slot} for slot in ("아침", "점심", "저녁")],
        }
        link = await create_link(self.owner, f"/children/{self.child_id}/temporary-shares", payload)
        await check(self.prescription, self.syrup, "아침", self.owner)
        await check(self.prescription, self.syrup, "점심", self.helper)

        async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE_URL) as client:
            assert (await authenticate(client, link)).status_code == 200
            detail = await client.get(f"{PUBLIC}/detail", params={"share_id": link["share_id"]})
            # 보호자가 이미 체크한 약을 돌보미가 또 눌러도, 새로 체크해도 이름은 나가지 않는다
            saved = [
                await client.put(
                    f"{PUBLIC}/doses",
                    json={"share_id": link["share_id"], "medication_id": self.syrup, "slot": slot, "is_taken": True},
                )
                for slot in ("점심", "저녁")
            ]
        for response in (detail, *saved):
            assert response.status_code == 200, response.text
            assert OWNER not in response.text and HELPER not in response.text
        assert [i["checked_by_label"] for i in detail.json()["items"]] == ["보호자", "보호자", None]
        assert [i["checked_by_label"] for i in saved[-1].json()["items"]] == ["보호자", "보호자", "할머니"]

        # 로그인한 보호자에게는 링크 이름이 그대로 나온다
        assert await labels(self.child_id, self.owner) == [f"주보호자 {OWNER}", f"부보호자 {HELPER}", "할머니"]

    async def test_list_does_not_query_per_record(self) -> None:
        async def query_count() -> int:
            with self.assertLogs("tortoise.db_client", logging.DEBUG) as captured:
                await labels(self.child_id, self.owner)
            return len(captured.records)

        await check(self.prescription, self.syrup, "아침", self.owner)
        one = await query_count()
        await check(self.prescription, self.syrup, "점심", self.helper)
        await check(self.prescription, self.syrup, "저녁", self.owner)
        assert await query_count() == one
