from datetime import timedelta

from starlette import status
from tortoise.contrib.test import TestCase

from app.models.medication_as_needed_logs import MedicationAsNeededLog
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
