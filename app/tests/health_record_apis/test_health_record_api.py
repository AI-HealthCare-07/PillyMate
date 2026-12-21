"""직접 남긴 건강기록 API (테스트용 MySQL DB에서 돈다).

보기는 주보호자·부보호자, 남기기·지우기는 주보호자만. 건강정보 동의를 철회하면 새로 남기지 못하고 기록도 지운다.
"""

from datetime import datetime, timedelta

from starlette import status
from tortoise.contrib.test import TestCase

from app.core import config
from app.models.health_records import HealthRecord
from app.tests.child_apis.test_child_api import login
from app.tests.child_share_apis.test_child_invite_api import link_caregiver
from app.tests.medication_alarm_apis.test_medication_alarm_api import make_child, send

TODAY = datetime.now(tz=config.TIMEZONE).date()


def body(**overrides: object) -> dict[str, object]:
    return {
        "visit_date": TODAY.isoformat(),
        "hospital": " 튼튼소아청소년과 ",
        "title": "예방접종",
        "medication_names": ["타이레놀", " 타이레놀 ", "부루펜시럽"],
        "note": "열 38.5도",
    } | overrides


class TestHealthRecordAPI(TestCase):
    async def test_create_list_delete(self) -> None:
        headers = await login("health-owner@example.com")
        child_id = await make_child(headers)

        created = await send("POST", f"/children/{child_id}/health-records", json=body(), headers=headers)
        assert created.status_code == status.HTTP_201_CREATED, created.text
        record = created.json()
        # 앞뒤 공백은 지우고, 같은 약은 한 번만
        assert (record["hospital"], record["medication_names"]) == ("튼튼소아청소년과", ["타이레놀", "부루펜시럽"])

        older = body(visit_date=(TODAY - timedelta(days=3)).isoformat(), medication_names=[], note=None)
        await send("POST", f"/children/{child_id}/health-records", json=older, headers=headers)
        listed = await send("GET", f"/children/{child_id}/health-records", headers=headers)
        assert listed.status_code == status.HTTP_200_OK
        assert [r["visit_date"] for r in listed.json()] == [TODAY.isoformat(), older["visit_date"]]

        deleted = await send("DELETE", f"/health-records/{record['health_record_id']}", headers=headers)
        assert deleted.status_code == status.HTTP_204_NO_CONTENT
        assert await HealthRecord.filter(child_id=child_id).count() == 1

    async def test_rejects_future_date_and_blank_fields(self) -> None:
        headers = await login("health-invalid@example.com")
        child_id = await make_child(headers)
        path = f"/children/{child_id}/health-records"

        future = await send(
            "POST", path, json=body(visit_date=(TODAY + timedelta(days=1)).isoformat()), headers=headers
        )
        assert future.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
        blank = await send("POST", path, json=body(hospital="  "), headers=headers)
        assert blank.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
        too_many = await send("POST", path, json=body(medication_names=[f"약{i}" for i in range(21)]), headers=headers)
        assert too_many.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
        assert not await HealthRecord.filter(child_id=child_id).exists()

    async def test_caregiver_reads_only_and_stranger_gets_404(self) -> None:
        owner = await login("health-share-owner@example.com")
        helper = await login("health-share-grandma@example.com")
        stranger = await login("health-share-stranger@example.com")
        child_id = await make_child(owner)
        record_id = (await send("POST", f"/children/{child_id}/health-records", json=body(), headers=owner)).json()[
            "health_record_id"
        ]
        await link_caregiver(child_id, owner, helper)

        assert len((await send("GET", f"/children/{child_id}/health-records", headers=helper)).json()) == 1
        post = await send("POST", f"/children/{child_id}/health-records", json=body(), headers=helper)
        assert post.status_code == status.HTTP_404_NOT_FOUND
        assert (await send("DELETE", f"/health-records/{record_id}", headers=helper)).status_code == 404

        assert (await send("GET", f"/children/{child_id}/health-records", headers=stranger)).status_code == 404
        assert (await send("DELETE", f"/health-records/{record_id}", headers=stranger)).status_code == 404
        assert await HealthRecord.filter(id=record_id).exists()

    async def test_withdrawing_health_consent_deletes_and_blocks(self) -> None:
        headers = await login("health-withdraw@example.com")
        child_id = await make_child(headers)
        await send("POST", f"/children/{child_id}/health-records", json=body(), headers=headers)

        withdrawn = await send("POST", f"/children/{child_id}/consents/health/withdraw", headers=headers)
        assert withdrawn.status_code == status.HTTP_200_OK, withdrawn.text
        assert not await HealthRecord.filter(child_id=child_id).exists()

        blocked = await send("POST", f"/children/{child_id}/health-records", json=body(), headers=headers)
        assert blocked.status_code == status.HTTP_403_FORBIDDEN
