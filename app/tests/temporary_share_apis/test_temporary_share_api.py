from datetime import datetime, timedelta
from decimal import Decimal

from httpx import ASGITransport, AsyncClient
from tortoise.contrib.test import TestCase

from app.core import config
from app.main import app
from app.models.medication_dose_logs import MedicationDoseLog
from app.models.medications import Medication
from app.models.prescriptions import Prescription, PrescriptionStatus, SourceType
from app.models.temporary_shares import TemporaryShare
from app.services.temporary_shares import cleanup_ended_shares
from app.tests.auth_apis.helpers import BASE_URL
from app.tests.child_apis.test_child_api import login
from app.tests.medication_alarm_apis.test_medication_alarm_api import make_child, send

PUBLIC = "/api/v1/shared/temporary-shares"
INVALID_LINK_MESSAGE = (
    "유효하지 않은 공유 링크예요. 만료되었거나 해제된 링크일 수 있어요. 보호자에게 새 링크를 요청해 주세요."
)


async def prepare():
    headers = await login("temporary-owner@example.com")
    child_id = await make_child(headers)
    today = datetime.now(tz=config.TIMEZONE).date()

    prescription = await Prescription.create(
        child_id=child_id,
        source_type=SourceType.PRESCRIPTION,
        status=PrescriptionStatus.CONFIRMED,
        prescription_date=today,
        hospital_name="테스트 병원",
    )

    medication = await Medication.create(
        prescription=prescription,
        name="테스트 약",
        daily_count=3,
        total_days=5,
        dose_per_time=Decimal("4"),
        unit="mL",
    )

    path = f"/children/{child_id}/temporary-shares"
    payload = {
        "label": "할머니",
        "share_date": today.isoformat(),
        "items": [{"medication_id": medication.id, "slot": "아침"}],
    }

    return headers, path, payload, prescription, medication, today


async def create_link(headers, path, payload):
    response = await send("POST", path, json=payload, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


async def authenticate(client, link):
    return await client.post(
        f"{PUBLIC}/pin",
        json={
            "token": link["share_url"].split("#", 1)[1],
            "pin": link["pin"],
        },
    )


class TestTemporaryShareAPI(TestCase):
    async def test_create_and_authenticate(self):
        headers, path, payload, _, _, _ = await prepare()
        link = await create_link(headers, path, payload)

        assert len(link["pin"]) == 6
        assert link["pin"].isdigit()

        created = datetime.fromisoformat(link["created_at"])
        expires = datetime.fromisoformat(link["expires_at"])
        expected = (created.astimezone(config.TIMEZONE) + timedelta(days=1)).replace(
            hour=0, minute=0, second=0, microsecond=0
        )
        assert expires == expected

        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url=BASE_URL,
        ) as client:
            params = {"share_id": link["share_id"]}

            response = await client.get(f"{PUBLIC}/detail", params=params)
            assert response.status_code == 401

            response = await authenticate(client, link)
            assert response.status_code == 200, response.text
            assert "HttpOnly" in response.headers["set-cookie"]

            response = await client.get(f"{PUBLIC}/detail", params=params)
            assert response.status_code == 200, response.text
            assert len(response.json()["items"]) == 1

            response = await authenticate(client, link)
            assert response.status_code == 409

    async def test_detail_tells_dosage_form_and_route(self):
        # 화면이 '먹였어요/발랐어요'를 약 이름이 아니라 제형·경로로도 고를 수 있게 내려 준다
        headers, path, payload, _, medication, _ = await prepare()
        await Medication.filter(id=medication.id).update(dosage_form="CREAM", route="EXTERNAL")
        link = await create_link(headers, path, payload)

        async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE_URL) as client:
            assert (await authenticate(client, link)).status_code == 200
            response = await client.get(f"{PUBLIC}/detail", params={"share_id": link["share_id"]})

        item = response.json()["items"][0]
        assert (item["dosage_form"], item["route"]) == ("CREAM", "EXTERNAL")

    async def test_dose_sync_and_revoke(self):
        headers, path, payload, prescription, medication, today = await prepare()
        link = await create_link(headers, path, payload)

        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url=BASE_URL,
        ) as client:
            response = await authenticate(client, link)
            assert response.status_code == 200, response.text

            body = {
                "share_id": link["share_id"],
                "medication_id": medication.id,
                "slot": "아침",
                "is_taken": True,
            }

            response = await client.put(f"{PUBLIC}/doses", json=body)
            assert response.status_code == 200, response.text
            assert response.json()["items"][0]["is_taken"] is True
            assert response.json()["items"][0]["checked_by_label"] == "할머니"
            # 약효 딱지 칸이 함께 내려간다 (이름으로 못 찾는 '테스트 약'은 null)
            assert response.json()["items"][0]["efficacy"] is None

            guardian_response = await send(
                "PUT",
                f"/prescriptions/{prescription.id}/doses",
                json={
                    "dose_date": today.isoformat(),
                    "items": [
                        {
                            "medication_id": medication.id,
                            "slot": "아침",
                            "is_taken": False,
                        }
                    ],
                },
                headers=headers,
            )
            assert guardian_response.status_code == 200

            response = await client.get(
                f"{PUBLIC}/detail",
                params={"share_id": link["share_id"]},
            )
            assert response.json()["items"][0]["is_taken"] is False
            assert response.json()["items"][0]["checked_at"] is None
            assert response.json()["items"][0]["checked_by_label"] is None

            for taken in (True, False):
                response = await client.put(
                    f"{PUBLIC}/doses",
                    json={**body, "is_taken": taken},
                )
                assert response.status_code == 200, response.text
                assert response.json()["items"][0]["is_taken"] is taken

            response = await send(
                "DELETE",
                f"{path}/{link['share_id']}",
                headers=headers,
            )
            assert response.status_code == 204

            response = await client.get(
                f"{PUBLIC}/detail",
                params={"share_id": link["share_id"]},
            )
            assert response.status_code in (401, 403, 404, 410)

    async def test_cannot_cancel_others_check(self):
        headers, path, payload, prescription, medication, today = await prepare()
        link = await create_link(headers, path, payload)

        # 보호자가 먼저 먹였다고 체크
        guardian_response = await send(
            "PUT",
            f"/prescriptions/{prescription.id}/doses",
            json={
                "dose_date": today.isoformat(),
                "items": [{"medication_id": medication.id, "slot": "아침", "is_taken": True}],
            },
            headers=headers,
        )
        assert guardian_response.status_code == 200

        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url=BASE_URL,
        ) as client:
            response = await authenticate(client, link)
            assert response.status_code == 200, response.text

            response = await client.get(f"{PUBLIC}/detail", params={"share_id": link["share_id"]})
            assert response.json()["items"][0]["is_taken"] is True
            assert response.json()["items"][0]["checked_by_me"] is False

            body = {"share_id": link["share_id"], "medication_id": medication.id, "slot": "아침", "is_taken": False}
            response = await client.put(f"{PUBLIC}/doses", json=body)
            assert response.status_code == 403, response.text

            # 보호자 기록은 그대로 남는다
            response = await client.get(f"{PUBLIC}/detail", params={"share_id": link["share_id"]})
            assert response.json()["items"][0]["is_taken"] is True
            assert response.json()["items"][0]["checked_by_me"] is False

            # 보호자가 취소한 뒤 돌보미가 체크하면 자기 기록이라 취소할 수 있다
            await send(
                "PUT",
                f"/prescriptions/{prescription.id}/doses",
                json={
                    "dose_date": today.isoformat(),
                    "items": [{"medication_id": medication.id, "slot": "아침", "is_taken": False}],
                },
                headers=headers,
            )
            response = await client.put(f"{PUBLIC}/doses", json={**body, "is_taken": True})
            assert response.json()["items"][0]["checked_by_me"] is True
            response = await client.put(f"{PUBLIC}/doses", json=body)
            assert response.status_code == 200, response.text
            assert response.json()["items"][0]["is_taken"] is False

    async def test_pin_lock(self):
        headers, path, payload, _, _, _ = await prepare()
        link = await create_link(headers, path, payload)

        wrong_pin = "000000" if link["pin"] != "000000" else "111111"

        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url=BASE_URL,
        ) as client:
            for attempt in range(5):
                response = await authenticate(client, {**link, "pin": wrong_pin})
                assert response.status_code == (429 if attempt == 4 else 401)

            response = await authenticate(client, link)
            assert response.status_code == 429

        response = await send("GET", path, headers=headers)
        assert response.status_code == 200
        locked = next(item for item in response.json() if item["share_id"] == link["share_id"])
        assert locked["pin_locked"] is True

    async def test_max_active_links(self):
        headers, path, payload, _, _, _ = await prepare()

        for i in range(5):
            await create_link(headers, path, {**payload, "label": f"돌보미{i}"})

        response = await send("POST", path, json=payload, headers=headers)
        assert response.status_code == 409

    async def test_expired_link(self):
        headers, path, payload, _, _, _ = await prepare()
        link = await create_link(headers, path, payload)

        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url=BASE_URL,
        ) as client:
            response = await authenticate(client, link)
            assert response.status_code == 200

            await TemporaryShare.filter(id=link["share_id"]).update(
                expires_at=datetime.now(tz=config.TIMEZONE) - timedelta(seconds=1)
            )

            response = await client.get(
                f"{PUBLIC}/detail",
                params={"share_id": link["share_id"]},
            )
            assert response.status_code == 410

    async def test_cleanup_ended_links_keeps_active_and_dose_record(self):
        headers, path, payload, _, medication, today = await prepare()
        expired = await create_link(headers, path, payload)
        past_day = await create_link(headers, path, payload)
        revoked = await create_link(headers, path, payload)
        active = await create_link(headers, path, payload)

        async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE_URL) as client:
            assert (await authenticate(client, expired)).status_code == 200
            response = await client.put(
                f"{PUBLIC}/doses",
                json={
                    "share_id": expired["share_id"],
                    "medication_id": medication.id,
                    "slot": "아침",
                    "is_taken": True,
                },
            )
            assert response.status_code == 200, response.text
            before = await MedicationDoseLog.get(medication_id=medication.id, dose_date=today, slot="아침")
            current = datetime.now(tz=config.TIMEZONE)
            await TemporaryShare.filter(id=expired["share_id"]).update(expires_at=current - timedelta(seconds=1))
            # 이전 데이터에서 expires_at이 실제 자정보다 늦은 경우도 정리한다.
            await TemporaryShare.filter(id=past_day["share_id"]).update(
                share_date=today - timedelta(days=1), expires_at=current + timedelta(hours=1)
            )
            await TemporaryShare.filter(id=revoked["share_id"]).update(revoked_at=current)

            listed = await send("GET", path, headers=headers)
            assert listed.status_code == 200
            assert [row["share_id"] for row in listed.json()] == [active["share_id"]]
            assert await cleanup_ended_shares() == 3
            assert await cleanup_ended_shares() == 0
            assert await TemporaryShare.exists(id=active["share_id"])
            for link in (expired, past_day, revoked):
                assert not await TemporaryShare.exists(id=link["share_id"])

            after = await MedicationDoseLog.get(id=before.id)
            assert after.is_taken is True
            assert after.checked_at == before.checked_at
            assert after.checked_by_label == "할머니"
            assert after.checked_by_share_id is None

            detail = await client.get(f"{PUBLIC}/detail", params={"share_id": expired["share_id"]})
            assert detail.status_code == 404
            assert detail.json()["detail"] == INVALID_LINK_MESSAGE

    async def test_revoke_deletes_link_but_keeps_taken_record(self):
        headers, path, payload, _, medication, today = await prepare()
        link = await create_link(headers, path, payload)
        share_id = link["share_id"]

        async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE_URL) as client:
            assert (await authenticate(client, link)).status_code == 200
            body = {"share_id": share_id, "medication_id": medication.id, "slot": "아침", "is_taken": True}
            assert (await client.put(f"{PUBLIC}/doses", json=body)).status_code == 200
            before = await MedicationDoseLog.get(medication_id=medication.id, dose_date=today, slot="아침")

            other = await login("temporary-other@example.com")
            assert (await send("DELETE", f"{path}/{share_id}", headers=other)).status_code == 404
            assert await TemporaryShare.exists(id=share_id)

            assert (await send("DELETE", f"{path}/{share_id}", headers=headers)).status_code == 204
            assert not await TemporaryShare.exists(id=share_id)
            assert (await send("DELETE", f"{path}/{share_id}", headers=headers)).status_code == 404

            after = await MedicationDoseLog.get(id=before.id)
            assert after.is_taken is True
            assert after.checked_at == before.checked_at
            assert after.checked_by_label == "할머니"
            assert after.checked_by_share_id is None
            assert (await client.put(f"{PUBLIC}/doses", json={**body, "is_taken": False})).status_code == 404

    async def test_unshared_dose(self):
        headers, path, payload, _, medication, _ = await prepare()
        link = await create_link(headers, path, payload)

        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url=BASE_URL,
        ) as client:
            response = await authenticate(client, link)
            assert response.status_code == 200

            response = await client.put(
                f"{PUBLIC}/doses",
                json={
                    "share_id": link["share_id"],
                    "medication_id": medication.id,
                    "slot": "점심",
                    "is_taken": True,
                },
            )
            assert response.status_code == 403

    async def test_link_session_isolation(self):
        headers, path, payload, _, _, _ = await prepare()

        first = await create_link(headers, path, payload)
        second = await create_link(headers, path, {**payload, "label": "돌봄 선생님"})

        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url=BASE_URL,
        ) as client:
            response = await authenticate(client, first)
            assert response.status_code == 200

            response = await client.get(
                f"{PUBLIC}/detail",
                params={"share_id": second["share_id"]},
            )
            assert response.status_code == 401

            response = await authenticate(client, second)
            assert response.status_code == 200

            for link in (first, second):
                response = await client.get(
                    f"{PUBLIC}/detail",
                    params={"share_id": link["share_id"]},
                )
                assert response.status_code == 200
                assert response.json()["label"] == link["label"]

    async def test_repeated_dose_check_no_duplicates(self):
        headers, path, payload, prescription, medication, today = await prepare()
        link = await create_link(headers, path, payload)

        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url=BASE_URL,
        ) as client:
            response = await authenticate(client, link)
            assert response.status_code == 200

            item = {
                "medication_id": medication.id,
                "slot": "아침",
                "is_taken": True,
            }

            guardian = await send(
                "PUT",
                f"/prescriptions/{prescription.id}/doses",
                json={
                    "dose_date": today.isoformat(),
                    "items": [item],
                },
                headers=headers,
            )

            caregiver = await client.put(
                f"{PUBLIC}/doses",
                json={
                    **item,
                    "share_id": link["share_id"],
                },
            )

            assert guardian.status_code == 200, guardian.text
            assert caregiver.status_code == 200, caregiver.text

            logs = await MedicationDoseLog.filter(
                medication_id=medication.id,
                dose_date=today,
                slot="아침",
            )

            assert len(logs) == 1
            assert logs[0].is_taken is True
            assert logs[0].checked_by_guardian_id is not None
            assert logs[0].checked_by_label is None
            assert logs[0].checked_by_share_id is None

    async def test_resume_same_browser(self):
        headers, path, payload, _, _, _ = await prepare()
        link = await create_link(headers, path, payload)
        body = {"token": link["share_url"].split("#", 1)[1]}

        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url=BASE_URL,
        ) as client:
            response = await client.post(f"{PUBLIC}/resume", json=body)
            assert response.status_code == 200
            assert response.json()["authenticated"] is False

            response = await authenticate(client, link)
            assert response.status_code == 200

            response = await client.post(f"{PUBLIC}/resume", json=body)
            assert response.status_code == 200
            assert response.json()["authenticated"] is True
            assert response.json()["share_id"] == link["share_id"]

        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url=BASE_URL,
        ) as other:
            response = await other.post(f"{PUBLIC}/resume", json=body)
            assert response.status_code == 409

    async def test_resume_revoked_link(self):
        headers, path, payload, _, _, _ = await prepare()
        link = await create_link(headers, path, payload)
        body = {"token": link["share_url"].split("#", 1)[1]}

        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url=BASE_URL,
        ) as client:
            response = await authenticate(client, link)
            assert response.status_code == 200

            response = await send(
                "DELETE",
                f"{path}/{link['share_id']}",
                headers=headers,
            )
            assert response.status_code == 204

            response = await client.post(f"{PUBLIC}/resume", json=body)
            assert response.status_code == 404
            assert response.json()["detail"] == INVALID_LINK_MESSAGE

            response = await authenticate(client, link)
            assert response.status_code == 404
            assert response.json()["detail"] == INVALID_LINK_MESSAGE

    async def test_revoked_link_blocks_detail_and_dose(self):
        headers, path, payload, _, medication, _ = await prepare()
        link = await create_link(headers, path, payload)

        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url=BASE_URL,
        ) as client:
            response = await authenticate(client, link)
            assert response.status_code == 200

            response = await send(
                "DELETE",
                f"{path}/{link['share_id']}",
                headers=headers,
            )
            assert response.status_code == 204

            response = await client.get(
                f"{PUBLIC}/detail",
                params={"share_id": link["share_id"]},
            )
            assert response.status_code == 404, response.text
            assert response.json()["detail"] == INVALID_LINK_MESSAGE

            response = await client.put(
                f"{PUBLIC}/doses",
                json={
                    "share_id": link["share_id"],
                    "medication_id": medication.id,
                    "slot": "아침",
                    "is_taken": True,
                },
            )
            assert response.status_code == 404, response.text
            assert response.json()["detail"] == INVALID_LINK_MESSAGE
