"""용법에 적힌 먹는 때로 알림이 가는지, 예전 규칙으로 저장된 알림·체크를 마이그레이션이 옮기는지 (12/29)."""

import importlib
from datetime import date, time
from decimal import Decimal

from starlette import status
from tortoise import connections
from tortoise.contrib.test import TestCase

from app.models.medication_alarms import MedicationAlarm
from app.models.medication_dose_logs import MedicationDoseLog
from app.models.medications import Medication
from app.models.prescriptions import Prescription, PrescriptionStatus, SourceType
from app.services.medication_alarms import _as_time, medication_slots, refit_changed_slots
from app.tests.child_apis.test_child_api import login
from app.tests.medication_alarm_apis.test_medication_alarm_api import make_child, send

DAY = date(2026, 12, 29)
migration = importlib.import_module("app.core.db.migrations.models.29_20261229120000_slots_follow_usage")


async def prescription_with(child_id: int, *meds: tuple[int, str]) -> tuple[Prescription, list[Medication]]:
    prescription = await Prescription.create(
        child_id=child_id,
        source_type=SourceType.PRESCRIPTION,
        status=PrescriptionStatus.CONFIRMED,
        prescription_date=DAY,
    )
    return prescription, [
        await Medication.create(
            prescription=prescription,
            name=f"약{i}",
            dose_per_time=Decimal("4"),
            unit="mL",
            daily_count=count,
            total_days=5,
            usage=usage,
        )
        for i, (count, usage) in enumerate(meds)
    ]


async def old_alarms(medication: Medication, *times: time, enabled: bool = True, sent: date | None = None) -> None:
    for value in times:
        await MedicationAlarm.create(
            medication=medication,
            notify_time=value,
            start_date=DAY,
            end_date=date(2027, 1, 2),
            is_enabled=enabled,
            last_sent_on=sent,
        )


async def times_of(medication: Medication) -> list[time]:
    return [_as_time(a.notify_time) for a in await MedicationAlarm.filter(medication=medication).order_by("id")]


async def logs_of(medication: Medication) -> dict[str, bool]:
    return {log.slot: log.is_taken for log in await MedicationDoseLog.filter(medication=medication)}


async def run_migration() -> None:
    await migration.upgrade(connections.get("models"))


class TestUsageSlots(TestCase):
    async def test_lunch_medicine_alarm_is_at_lunch(self) -> None:
        headers = await login("lunch@example.com")
        child_id = await make_child(headers)
        await prescription_with(child_id, (1, "점심 식후 30분"))

        response = await send("GET", f"/children/{child_id}/alarms", headers=headers)

        assert response.status_code == status.HTTP_200_OK
        assert response.json()[0]["times"] == {"점심": "12:30"}

    async def test_reconfirm_from_morning_to_lunch_moves_alarm(self) -> None:
        child_id = await make_child(await login("reconfirm@example.com"))
        prescription, (med, other) = await prescription_with(child_id, (1, "아침 식후"), (3, "식후"))
        await old_alarms(med, time(7, 0), enabled=False)
        await old_alarms(other, time(7, 0), time(12, 0), time(19, 0), enabled=False)
        before = {m.id: medication_slots(m) for m in (med, other)}
        med.usage = "점심 식후"
        await med.save()

        await refit_changed_slots(prescription, [med, other], before)

        assert await times_of(med) == [time(12, 0)]  # 같은 처방의 점심 시각을 따른다
        assert not (await MedicationAlarm.get(medication=med)).is_enabled
        assert await times_of(other) == [time(7, 0), time(12, 0), time(19, 0)]

    async def test_migration_moves_alarm_and_log_but_keeps_settings(self) -> None:
        child_id = await make_child(await login("migrate@example.com"))
        _, (med,) = await prescription_with(child_id, (1, "점심 식후 30분"))
        await old_alarms(med, time(8, 0), enabled=False, sent=DAY)
        await MedicationDoseLog.create(medication=med, dose_date=DAY, slot="아침", is_taken=True)

        await run_migration()

        alarm = await MedicationAlarm.get(medication=med)
        assert (_as_time(alarm.notify_time), alarm.is_enabled, alarm.last_sent_on) == (time(12, 30), False, DAY)
        assert await logs_of(med) == {"점심": True}

    async def test_migration_two_times_a_day(self) -> None:
        child_id = await make_child(await login("migrate2@example.com"))
        _, (noon, night, base) = await prescription_with(
            child_id, (2, "점심, 저녁 식후"), (2, "저녁 식후, 취침 전"), (3, "식후")
        )
        for med in (noon, night):
            await old_alarms(med, time(7, 30), time(19, 0))
            await MedicationDoseLog.create(medication=med, dose_date=DAY, slot="아침", is_taken=True)
            await MedicationDoseLog.create(medication=med, dose_date=DAY, slot="저녁", is_taken=False)
        await old_alarms(base, time(7, 30), time(12, 0), time(19, 0))

        await run_migration()

        assert await times_of(noon) == [time(12, 0), time(19, 0)]
        assert await logs_of(noon) == {"점심": True, "저녁": False}
        assert await times_of(night) == [time(19, 0)]  # 자기 전은 알림이 없다
        assert await logs_of(night) == {"저녁": True, "자기 전": False}
        assert await times_of(base) == [time(7, 30), time(12, 0), time(19, 0)]

    async def test_migration_leaves_unchanged_medicine(self) -> None:
        child_id = await make_child(await login("migrate3@example.com"))
        _, (morning, bedtime, mismatch) = await prescription_with(
            child_id, (1, "아침 식후"), (1, "취침 전"), (3, "점심 식후")
        )
        await old_alarms(morning, time(9, 0))
        await old_alarms(mismatch, time(9, 0), time(13, 0), time(19, 0))
        await MedicationDoseLog.create(medication=bedtime, dose_date=DAY, slot="자기 전", is_taken=True)

        await run_migration()

        assert await times_of(morning) == [time(9, 0)]
        assert await times_of(mismatch) == [time(9, 0), time(13, 0), time(19, 0)]
        assert await logs_of(bedtime) == {"자기 전": True}
