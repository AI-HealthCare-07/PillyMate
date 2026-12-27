"""예정 복용 '먹였어요'의 같은 해열 성분 경고 (check_overlap)."""

from datetime import datetime, timedelta

from httpx import Response
from tortoise.contrib.test import TestCase

from app.core import config
from app.models.medication_as_needed_logs import MedicationAsNeededLog
from app.models.medication_dose_logs import MedicationDoseLog
from app.models.medications import Medication
from app.tests.child_apis.test_child_api import login
from app.tests.health_record_apis.test_health_record_api import make_ready_child
from app.tests.home_medication_apis.test_home_medication_dose_api import APAP, add, record, warning
from app.tests.medication_alarm_apis.test_medication_alarm_api import send
from app.tests.medication_dose_apis.test_medication_dose_api import TODAY, med_id
from app.tests.medication_interaction_apis.test_medication_interaction_api import BRUFEN, SETOPEN, rx

YESTERDAY = TODAY - timedelta(days=1)


async def scheduled(child_id: int, name: str = "세토펜현탁액", seq: str = SETOPEN) -> tuple[int, int]:
    prescription = await rx(child_id, "소아과", [(name, seq)], start=YESTERDAY)
    mid = await med_id(prescription, name)
    await Medication.filter(id=mid).update(as_needed=False, daily_count=3, total_days=5, usage="식후 30분")
    return prescription.id, mid


async def check(headers, pid, mid, slot="아침", taken=True, day=None, **body) -> Response:
    items = [{"medication_id": mid, "slot": slot, "is_taken": taken}]
    return await send(
        "PUT",
        f"/prescriptions/{pid}/doses",
        json={"dose_date": str(day or TODAY), "items": items, "check_overlap": True, **body},
        headers=headers,
    )


class TestDoseOverlapWarning(TestCase):
    async def prepare(self, email: str):
        owner = await login(email)
        child = await make_ready_child(owner)
        pid, mid = await scheduled(child)
        return owner, child, pid, mid, await add(owner, child)

    async def test_home_dose_then_scheduled_asks_once_and_saves_after_confirm(self) -> None:
        owner, child, pid, mid, hid = await self.prepare("dose-overlap@example.com")
        home = await record(owner, child, hid)
        detail = warning(await check(owner, pid, mid))
        assert detail["confirm_overlap"] == f"h{home.json()['log_id']}"
        assert [(o["source"], o["ingredients"]) for o in detail["overlaps"]] == [("home", [APAP])]
        assert not await MedicationDoseLog.exists(medication_id=mid)
        assert (await check(owner, pid, mid, confirm_overlap=detail["confirm_overlap"])).status_code == 200
        # 이미 먹임인 약을 다시 보내거나 취소할 때는 묻지 않는다
        assert (await check(owner, pid, mid)).status_code == 200
        assert (await check(owner, pid, mid, taken=False)).status_code == 200

    async def test_new_record_after_warning_asks_again(self) -> None:
        owner, child, pid, mid, hid = await self.prepare("dose-overlap-again@example.com")
        await record(owner, child, hid)
        seen = warning(await check(owner, pid, mid))["confirm_overlap"]
        assert (await record(owner, child, hid, confirm_overlap=seen)).status_code == 201
        assert len(warning(await check(owner, pid, mid, confirm_overlap=seen))["overlaps"]) == 2

    async def test_scheduled_doses_do_not_warn_each_other_but_as_needed_does(self) -> None:
        owner, child, pid, mid, _ = await self.prepare("dose-overlap-rx@example.com")
        assert (await check(owner, pid, mid, "아침")).status_code == 200
        assert (await check(owner, pid, mid, "점심")).status_code == 200
        other, other_mid = await scheduled(child)
        # 다른 처방이어도 예정된 약끼리는 묻지 않는다
        assert (await check(owner, other, other_mid)).status_code == 200
        # 처방받은 '필요할 때 먹는 약'을 먹인 뒤에는 묻는다. 예정 기록은 목록에도 넣지 않는다
        needed = await rx(child, "소아과", [("세토펜현탁액", SETOPEN)], start=YESTERDAY)
        await MedicationAsNeededLog.create(
            medication_id=await med_id(needed, "세토펜현탁액"), taken_at=datetime.now(tz=config.TIMEZONE)
        )
        detail = warning(await check(owner, pid, mid, "저녁"))
        assert [o["source"] for o in detail["overlaps"]] == ["prescription"]

    async def test_not_asked_for_other_family_past_day_or_old_client(self) -> None:
        owner, child, pid, mid, hid = await self.prepare("dose-overlap-no@example.com")
        await record(owner, child, hid)
        ibu, ibu_mid = await scheduled(child, "부루펜시럽", BRUFEN)
        assert (await check(owner, ibu, ibu_mid)).status_code == 200
        assert (await check(owner, pid, mid, day=YESTERDAY)).status_code == 200
        assert (await check(owner, pid, mid, check_overlap=False)).status_code == 200
