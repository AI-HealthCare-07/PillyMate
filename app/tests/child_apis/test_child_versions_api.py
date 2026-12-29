"""GET /children/versions — 보호자 화면 동기화용 버전 토큰.

화면은 토큰이 '달라졌는지'만 보고 그 영역을 다시 받는다. 그래서 표마다 쓰기 뒤에 해당 영역 토큰이 바뀌는지,
읽기만 했을 때는 그대로인지를 확인한다.
"""

from datetime import date
from decimal import Decimal

from starlette import status
from tortoise.contrib.test import TestCase
from tortoise.timezone import now

from app.models.child_consents import ChildConsent, ConsentItem, ConsentSubject
from app.models.children import Child
from app.models.guides import Guide
from app.models.medication_alarms import MedicationAlarm
from app.models.medications import Medication
from app.models.prescriptions import Prescription
from app.tests.child_apis.test_child_api import login
from app.tests.child_share_apis.test_child_invite_api import link_caregiver
from app.tests.health_record_apis.test_health_record_api import make_ready_child
from app.tests.medication_alarm_apis.test_medication_alarm_api import make_child, send
from app.tests.medication_dose_apis.test_medication_dose_api import TODAY, make_prescription, med_id

AREAS = {"profile", "records", "doses", "as_needed", "home_meds", "requests"}


async def versions(headers: dict[str, str]) -> dict[str, dict[str, str]]:
    response = await send("GET", "/children/versions", headers=headers)
    assert response.status_code == status.HTTP_200_OK, response.text
    return response.json()


async def changed_areas(headers: dict[str, str], child_id: int, before: dict) -> set[str]:
    after = (await versions(headers))[str(child_id)]
    return {area for area in AREAS if after[area] != before[str(child_id)][area]}


class TestChildVersionsAPI(TestCase):
    async def test_only_my_and_shared_children(self) -> None:
        owner = await login("ver-owner@example.com")
        helper = await login("ver-helper@example.com")
        stranger = await login("ver-stranger@example.com")
        assert await versions(owner) == {}
        child_id = await make_child(owner)
        assert set(await versions(owner)) == {str(child_id)}
        assert set((await versions(owner))[str(child_id)]) == AREAS
        assert await versions(helper) == {}
        assert await versions(stranger) == {}

        helper_id = await link_caregiver(child_id, owner, helper)
        assert await versions(helper) == await versions(owner)  # 주보호자와 부보호자가 같은 값을 본다

        removed = await send("DELETE", f"/children/{child_id}/caregivers/{helper_id}", headers=owner)
        assert removed.status_code == status.HTTP_204_NO_CONTENT
        assert await versions(helper) == {}

    async def test_requires_login(self) -> None:
        response = await send("GET", "/children/versions")
        assert response.status_code == status.HTTP_401_UNAUTHORIZED

    async def test_dose_checks_change_doses_both_ways(self) -> None:
        owner = await login("ver-dose-owner@example.com")
        helper = await login("ver-dose-helper@example.com")
        child_id = await make_child(owner)
        prescription = await make_prescription(child_id)
        await link_caregiver(child_id, owner, helper)
        syrup = await med_id(prescription, "세토펜현탁액")

        for writer, reader, taken in ((helper, owner, True), (owner, helper, False)):
            before = await versions(reader)
            item = {"medication_id": syrup, "slot": "아침", "is_taken": taken}
            saved = await send(
                "PUT",
                f"/prescriptions/{prescription.id}/doses",
                json={"dose_date": TODAY.isoformat(), "items": [item]},
                headers=writer,
            )
            assert saved.status_code == status.HTTP_200_OK, saved.text
            assert await changed_areas(reader, child_id, before) == {"doses"}

    async def test_as_needed_home_meds_and_health_records(self) -> None:
        owner = await login("ver-home@example.com")
        child_id = await make_ready_child(owner)
        prescription = await make_prescription(child_id)
        fever = await med_id(prescription, "부루펜시럽")

        before = await versions(owner)
        log = await send(
            "POST", f"/prescriptions/{prescription.id}/as-needed-doses", json={"medication_id": fever}, headers=owner
        )
        assert await changed_areas(owner, child_id, before) == {"as_needed"}
        before = await versions(owner)
        await send("DELETE", f"/as-needed-doses/{log.json()['log_id']}", headers=owner)
        assert await changed_areas(owner, child_id, before) == {"as_needed"}

        before = await versions(owner)
        added = await send("POST", f"/children/{child_id}/home-medications", json={"name": "비타민D"}, headers=owner)
        assert added.status_code == status.HTTP_201_CREATED, added.text
        assert await changed_areas(owner, child_id, before) == {"home_meds"}
        hid = added.json()["home_medication_id"]
        before = await versions(owner)
        await send(
            "PATCH", f"/children/{child_id}/home-medications/{hid}", json={"ended_on": str(TODAY)}, headers=owner
        )
        assert await changed_areas(owner, child_id, before) == {"home_meds"}
        before = await versions(owner)
        await send("DELETE", f"/children/{child_id}/home-medications/{hid}", headers=owner)
        assert await changed_areas(owner, child_id, before) == {"home_meds"}

        before = await versions(owner)
        record = await send(
            "POST",
            f"/children/{child_id}/health-records",
            json={"visit_date": str(TODAY), "hospital": "해솔의원", "title": "예방접종"},
            headers=owner,
        )
        assert record.status_code == status.HTTP_201_CREATED, record.text
        assert await changed_areas(owner, child_id, before) == {"records"}
        before = await versions(owner)
        await send("DELETE", f"/health-records/{record.json()['health_record_id']}", headers=owner)
        assert await changed_areas(owner, child_id, before) == {"records"}

    async def test_prescription_medication_guide_and_alarm_changes_records(self) -> None:
        owner = await login("ver-rx@example.com")
        child_id = await make_child(owner)

        before = await versions(owner)
        prescription = await make_prescription(child_id)
        assert await changed_areas(owner, child_id, before) == {"records"}

        before = await versions(owner)
        prescription.diagnosis_user_input = "중이염"
        await prescription.save(update_fields=["diagnosis_user_input", "updated_at"])
        assert await changed_areas(owner, child_id, before) == {"records"}

        before = await versions(owner)
        medication = await Medication.get(id=await med_id(prescription, "세토펜현탁액"))
        medication.dose_per_time = Decimal("5")
        await medication.save(update_fields=["dose_per_time", "updated_at"])
        assert await changed_areas(owner, child_id, before) == {"records"}

        before = await versions(owner)
        guide = await Guide.create(prescription_id=prescription.id, guide_content={"summary": "첫 가이드"})
        assert await changed_areas(owner, child_id, before) == {"records"}
        before = await versions(owner)
        guide.guide_content = {"summary": "다시 만든 가이드"}  # updated_at 칸이 없어 내용을 제자리에서 바꾼다
        await guide.save(update_fields=["guide_content"])
        assert await changed_areas(owner, child_id, before) == {"records"}

        # 알림 조회는 읽으면서 행을 만든다. 한 번 만든 뒤에는 여러 번 읽어도 토큰이 그대로여야 다시 받기가 멈춘다.
        assert (await send("GET", f"/children/{child_id}/alarms", headers=owner)).status_code == 200
        before = await versions(owner)
        for _ in range(2):
            assert (await send("GET", f"/children/{child_id}/alarms", headers=owner)).status_code == 200
        assert await changed_areas(owner, child_id, before) == set()

        for body in ({"enabled": False}, {"times": {"아침": "07:10"}}):
            before = await versions(owner)
            patched = await send("PATCH", f"/prescriptions/{prescription.id}/alarms", json=body, headers=owner)
            assert patched.status_code == status.HTTP_200_OK, patched.text
            assert await changed_areas(owner, child_id, before) == {"records"}

        # 알림을 보낸 날(last_sent_on)만 바뀌면 화면에 보이는 것이 없어 토큰도 그대로다
        before = await versions(owner)
        ids = await MedicationAlarm.filter(medication__prescription_id=prescription.id).values_list("id", flat=True)
        await MedicationAlarm.filter(id__in=list(ids)).update(last_sent_on=date.today())
        assert await changed_areas(owner, child_id, before) == set()

        before = await versions(owner)
        await Prescription.filter(id=prescription.id).delete()
        assert await changed_areas(owner, child_id, before) == {"records"}

    async def test_child_info_and_consent_change_profile(self) -> None:
        owner = await login("ver-profile@example.com")
        child_id = await make_child(owner)

        before = await versions(owner)
        edited = await send("PATCH", f"/children/{child_id}", json={"weight_kg": 17.5}, headers=owner)
        assert edited.status_code == status.HTTP_200_OK
        assert await changed_areas(owner, child_id, before) == {"profile"}

        # 동의 철회는 update()로 바꿔 updated_at이 오르지 않는다
        before = await versions(owner)
        await Child.filter(id=child_id).update(allergies="땅콩")
        assert await changed_areas(owner, child_id, before) == {"profile"}

        # 만 14세 이상 본인 동의는 아이 행이 아니라 동의 행만 생긴다
        before = await versions(owner)
        await ChildConsent.create(
            child_id=child_id, item=ConsentItem.HEALTH, subject=ConsentSubject.CHILD, version="v", agreed_at=now()
        )
        assert await changed_areas(owner, child_id, before) == {"profile"}
        before = await versions(owner)
        await ChildConsent.filter(child_id=child_id, item=ConsentItem.HEALTH).update(withdrawn_at=now())
        assert await changed_areas(owner, child_id, before) == {"profile"}
