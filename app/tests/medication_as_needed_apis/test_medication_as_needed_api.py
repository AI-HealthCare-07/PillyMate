import asyncio
from datetime import datetime, timedelta

from starlette import status
from tortoise.contrib.test import TestCase, TruncationTestCase

from app.core import config
from app.models.guides import Guide
from app.models.medication_as_needed_logs import MedicationAsNeededLog
from app.models.medications import Medication
from app.models.prescriptions import PrescriptionStatus
from app.tests.child_apis.test_child_api import login
from app.tests.medication_alarm_apis.test_medication_alarm_api import make_child, send
from app.tests.medication_dose_apis.test_medication_dose_api import TODAY, make_prescription, med_id


class TestMedicationAsNeededAPI(TestCase):
    async def test_record_list_and_delete(self) -> None:
        headers = await login("prn@example.com")
        child_id = await make_child(headers)
        prescription = await make_prescription(child_id)
        fever = await med_id(prescription, "부루펜시럽")

        for _ in range(2):
            created = await send(
                "POST",
                f"/prescriptions/{prescription.id}/as-needed-doses",
                json={"medication_id": fever},
                headers=headers,
            )
            assert created.status_code == status.HTTP_201_CREATED, created.text
        body = created.json()
        assert body["medication_name"] == "부루펜시럽"
        assert body["prescription_id"] == prescription.id
        assert body["checked_by_label"] == "주보호자 김보호"

        day = TODAY.isoformat()
        listed = await send("GET", f"/children/{child_id}/as-needed-doses?from={day}&to={day}", headers=headers)
        assert listed.status_code == status.HTTP_200_OK
        assert [row["medication_id"] for row in listed.json()] == [fever, fever]

        deleted = await send("DELETE", f"/as-needed-doses/{body['log_id']}", headers=headers)
        assert deleted.status_code == status.HTTP_204_NO_CONTENT
        assert await MedicationAsNeededLog.filter(medication_id=fever).count() == 1

        # 날짜 범위는 한국 날짜 기준 — 어제까지만 물으면 오늘 기록은 없다.
        yesterday = (TODAY - timedelta(days=1)).isoformat()
        before = await send("GET", f"/children/{child_id}/as-needed-doses?to={yesterday}", headers=headers)
        assert before.json() == []

    async def test_rejects_scheduled_medicine_and_unconfirmed(self) -> None:
        headers = await login("prn-reject@example.com")
        child_id = await make_child(headers)
        prescription = await make_prescription(child_id)
        syrup = await med_id(prescription, "세토펜현탁액")

        scheduled = await send(
            "POST", f"/prescriptions/{prescription.id}/as-needed-doses", json={"medication_id": syrup}, headers=headers
        )
        assert scheduled.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT

        draft = await make_prescription(child_id, PrescriptionStatus.OCR_DONE)
        fever = await med_id(draft, "부루펜시럽")
        unconfirmed = await send(
            "POST", f"/prescriptions/{draft.id}/as-needed-doses", json={"medication_id": fever}, headers=headers
        )
        assert unconfirmed.status_code == status.HTTP_409_CONFLICT

    async def test_other_guardian_gets_404(self) -> None:
        owner = await login("prn-owner@example.com")
        child_id = await make_child(owner)
        prescription = await make_prescription(child_id)
        fever = await med_id(prescription, "부루펜시럽")
        created = await send(
            "POST", f"/prescriptions/{prescription.id}/as-needed-doses", json={"medication_id": fever}, headers=owner
        )
        log_id = created.json()["log_id"]

        stranger = await login("prn-stranger@example.com")
        post = await send(
            "POST", f"/prescriptions/{prescription.id}/as-needed-doses", json={"medication_id": fever}, headers=stranger
        )
        assert post.status_code == status.HTTP_404_NOT_FOUND
        listed = await send("GET", f"/children/{child_id}/as-needed-doses", headers=stranger)
        assert listed.status_code == status.HTTP_404_NOT_FOUND
        deleted = await send("DELETE", f"/as-needed-doses/{log_id}", headers=stranger)
        assert deleted.status_code == status.HTTP_404_NOT_FOUND
        assert await MedicationAsNeededLog.filter(id=log_id).exists()


async def setup(email: str, *, max_daily: int = 4, usage: str | None = None, guide_hours: int | None = None):
    headers = await login(email)
    child_id = await make_child(headers)
    prescription = await make_prescription(child_id)
    fever = await med_id(prescription, "부루펜시럽")
    await Medication.filter(id=fever).update(max_daily_count=max_daily, usage=usage)
    if guide_hours:
        detail = {
            "medications": [
                {"name": "부루펜시럽", "schedule": {"type": "as_needed", "min_interval_hours": guide_hours}}
            ]
        }
        await Guide.create(prescription_id=prescription.id, guide_content={"detail": detail})
    return headers, child_id, prescription, fever


async def give(headers: dict, prescription_id: int, medication_id: int, **extra):
    body = {"medication_id": medication_id, **extra}
    return await send("POST", f"/prescriptions/{prescription_id}/as-needed-doses", json=body, headers=headers)


async def earlier(medication_id: int, hours: float) -> MedicationAsNeededLog:
    taken_at = datetime.now(tz=config.TIMEZONE) - timedelta(hours=hours)
    return await MedicationAsNeededLog.create(medication_id=medication_id, taken_at=taken_at)


class TestAsNeededLimits(TestCase):
    async def test_old_screen_still_saves_without_checking(self) -> None:
        headers, _, prescription, fever = await setup("lim-old@example.com", max_daily=1)
        for _ in range(3):
            assert (await give(headers, prescription.id, fever)).status_code == status.HTTP_201_CREATED

    async def test_daily_max_asks_again_and_saves_after_confirm(self) -> None:
        headers, _, prescription, fever = await setup("lim-max@example.com", max_daily=1)
        # 같은 해열 성분 경고와 별개로 횟수만 걸리는 경우
        await Medication.filter(id=fever).update(name="필요시 알레르기약")
        first = await give(headers, prescription.id, fever, check_limits=True)
        assert first.status_code == status.HTTP_201_CREATED

        blocked = await give(headers, prescription.id, fever, check_limits=True)
        assert blocked.status_code == status.HTTP_409_CONFLICT
        detail = blocked.json()["detail"]
        assert detail["code"] == "AS_NEEDED_LIMIT"
        assert "하루 최대 횟수(1번)" in detail["message"]
        assert detail["last_log_id"] == first.json()["log_id"]
        assert detail["last_taken_at"]
        assert detail["last_checked_by_label"] == "주보호자 김보호"
        assert await MedicationAsNeededLog.filter(medication_id=fever).count() == 1

        confirmed = await give(
            headers, prescription.id, fever, check_limits=True, confirmed_last_log_id=detail["last_log_id"]
        )
        assert confirmed.status_code == status.HTTP_201_CREATED

        # 경고에서 본 뒤에 기록이 더 생겼으면 새 내용으로 다시 묻는다
        stale = await give(
            headers, prescription.id, fever, check_limits=True, confirmed_last_log_id=detail["last_log_id"]
        )
        assert stale.status_code == status.HTTP_409_CONFLICT
        assert stale.json()["detail"]["last_log_id"] == confirmed.json()["log_id"]

    async def test_interval_from_usage_range_uses_first_number(self) -> None:
        headers, _, prescription, fever = await setup("lim-range@example.com", usage="4~6시간 간격", guide_hours=8)
        last = await earlier(fever, 4.5)  # 4시간은 지났다. 가이드의 8시간보다 처방 용법의 범위가 먼저다
        assert (
            await give(headers, prescription.id, fever, check_limits=True, confirm_overlap=f"n{last.id}")
        ).status_code == 201
        blocked = await give(headers, prescription.id, fever, check_limits=True)
        assert blocked.status_code == status.HTTP_409_CONFLICT
        assert "4~6시간" in blocked.json()["detail"]["message"]

    async def test_interval_from_guide_sees_yesterday(self) -> None:
        headers, _, prescription, fever = await setup("lim-guide@example.com", guide_hours=30)
        await earlier(fever, 25)  # 자정 전(어제 이전) 기록도 간격에는 센다
        blocked = await give(headers, prescription.id, fever, check_limits=True)
        assert blocked.status_code == status.HTTP_409_CONFLICT
        assert "30시간" in blocked.json()["detail"]["message"]

    async def test_no_interval_information_means_no_interval_check(self) -> None:
        headers, _, prescription, fever = await setup("lim-none@example.com")
        last = await earlier(fever, 0.1)
        assert (
            await give(headers, prescription.id, fever, check_limits=True, confirm_overlap=f"n{last.id}")
        ).status_code == 201


class TestAsNeededRace(TruncationTestCase):
    async def test_two_guardians_at_once_only_one_saves_without_warning(self) -> None:
        headers, _, prescription, fever = await setup("lim-race@example.com", max_daily=1)
        results = await asyncio.gather(*[give(headers, prescription.id, fever, check_limits=True) for _ in range(2)])
        assert sorted(r.status_code for r in results) == [201, 409]
        assert await MedicationAsNeededLog.filter(medication_id=fever).count() == 1
