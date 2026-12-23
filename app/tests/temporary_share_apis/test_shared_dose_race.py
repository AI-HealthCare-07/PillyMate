"""보호자와 돌보미가 같은 약을 동시에 저장할 때 (#257 리뷰).

돌보미 저장이 약 행을 잠그기 전에 다른 것을 읽으면, MySQL은 그 트랜잭션에 옛 기록을 계속 보여 준다.
그래서 보호자가 방금 저장한 기록을 못 보고 500이 나거나 보호자 기록을 돌보미 이름으로 바꿨다.
연결 두 개가 실제로 겹쳐야 보여서, 테스트를 트랜잭션으로 감싸지 않는 TruncationTestCase를 쓴다.
"""

import asyncio
from unittest.mock import patch

from httpx import ASGITransport, AsyncClient
from tortoise.contrib.test import TruncationTestCase, requireCapability

from app.main import app
from app.models.medication_dose_logs import MedicationDoseLog
from app.services import medication_doses
from app.tests.auth_apis.helpers import BASE_URL
from app.tests.medication_alarm_apis.test_medication_alarm_api import send
from app.tests.temporary_share_apis.test_temporary_share_api import PUBLIC, authenticate, create_link, prepare


class TestSharedDoseRace(TruncationTestCase):
    async def _overlap(self, *, first: str, cancelled_before: bool = False, caregiver_gives: bool = True):
        """first가 기록을 쓰고 커밋하기 전에 다른 쪽이 저장한다. (보호자 응답, 돌보미 응답, 남은 기록들)을 돌려준다."""
        headers, path, payload, prescription, medication, today = await prepare()
        link = await create_link(headers, path, payload)

        async def guardian(is_taken: bool = True):
            item = {"medication_id": medication.id, "slot": "아침", "is_taken": is_taken}
            body = {"dose_date": today.isoformat(), "items": [item]}
            return await send("PUT", f"/prescriptions/{prescription.id}/doses", json=body, headers=headers)

        if cancelled_before:
            assert (await guardian(True)).status_code == 200
            assert (await guardian(False)).status_code == 200

        written = asyncio.Event()
        original = medication_doses._upsert

        async def slow_first(*args, **kwargs):
            log = await original(*args, **kwargs)
            if (kwargs.get("share_id") is not None) == (first == "caregiver"):
                written.set()
                await asyncio.sleep(0.5)  # 아직 커밋 전. 이 사이에 다른 쪽이 들어온다.
            return log

        # 500도 응답으로 받아 확인하려고 앱 예외를 테스트로 올리지 않는다.
        transport = ASGITransport(app=app, raise_app_exceptions=False)
        async with AsyncClient(transport=transport, base_url=BASE_URL) as client:
            assert (await authenticate(client, link)).status_code == 200

            async def caregiver():
                body = {
                    "share_id": link["share_id"],
                    "medication_id": medication.id,
                    "slot": "아침",
                    "is_taken": caregiver_gives,
                }
                return await client.put(f"{PUBLIC}/doses", json=body)

            leading, following = (guardian, caregiver) if first == "guardian" else (caregiver, guardian)
            with patch.object(medication_doses, "_upsert", slow_first):
                lead = asyncio.create_task(leading())
                await asyncio.wait_for(written.wait(), timeout=5)
                follow_response = await following()
                lead_response = await lead

        by_guardian = lead_response if first == "guardian" else follow_response
        by_caregiver = follow_response if first == "guardian" else lead_response
        return by_guardian, by_caregiver, await MedicationDoseLog.filter(medication_id=medication.id)

    @requireCapability(dialect="mysql")
    async def test_guardian_first_without_log(self) -> None:
        guardian, caregiver, logs = await self._overlap(first="guardian")

        assert (guardian.status_code, caregiver.status_code) == (200, 200)
        assert len(logs) == 1
        assert logs[0].is_taken
        assert logs[0].checked_by_guardian_id is not None
        assert logs[0].checked_by_share_id is None

    @requireCapability(dialect="mysql")
    async def test_guardian_first_keeps_name_on_cancelled_log(self) -> None:
        guardian, caregiver, logs = await self._overlap(first="guardian", cancelled_before=True)

        assert (guardian.status_code, caregiver.status_code) == (200, 200)
        assert len(logs) == 1
        assert logs[0].is_taken
        assert logs[0].checked_by_guardian_id is not None
        assert logs[0].checked_by_share_id is None

    @requireCapability(dialect="mysql")
    async def test_caregiver_cannot_cancel_check_guardian_is_saving(self) -> None:
        guardian, caregiver, logs = await self._overlap(first="guardian", cancelled_before=True, caregiver_gives=False)

        assert (guardian.status_code, caregiver.status_code) == (200, 403)
        assert len(logs) == 1
        assert logs[0].is_taken
        assert logs[0].checked_by_guardian_id is not None

    @requireCapability(dialect="mysql")
    async def test_caregiver_first_keeps_caregiver_name(self) -> None:
        guardian, caregiver, logs = await self._overlap(first="caregiver")

        assert (guardian.status_code, caregiver.status_code) == (200, 200)
        assert len(logs) == 1
        assert logs[0].is_taken
        assert logs[0].checked_by_share_id is not None
        assert logs[0].checked_by_guardian_id is None
