"""처방 응답의 약별 먹는 때(slots) — 화면 복약 달력이 따로 계산하지 않고 이 값을 쓴다 (12/21).

규칙은 복약 알림·복약 체크·투약의뢰서와 같은 medication_alarms.scheduled_slots 하나다.
"""

from decimal import Decimal
from unittest.mock import Mock, patch

from starlette import status
from tortoise.contrib.test import TestCase

from app.models.medications import Medication
from app.models.prescriptions import Prescription, PrescriptionStatus, SourceType
from app.services.medication_alarms import scheduled_slots
from app.services.prescriptions import prescription_detail
from app.tests.prescription_query_apis.test_prescription_query_api import PRESIGNED_URL, get
from app.tests.prescription_registration_apis.test_prescription_registration_api import login, make_child

# (이름, 하루 횟수, 기간, 필요시, 용법) → 먹는 때
CASES = [
    ("하루1번", 1, 5, False, "식후 30분", ["아침"]),
    ("하루2번", 2, 5, False, "식후 30분", ["아침", "저녁"]),
    ("하루3번", 3, 5, False, "식후 30분", ["아침", "점심", "저녁"]),
    ("하루4번", 4, 5, False, "식후 30분", ["아침", "점심", "저녁", "자기 전"]),
    ("자기전약", 1, 5, False, "취침 전", ["자기 전"]),
    # 용법에 적힌 때가 하루 횟수와 맞으면 그 때 (가이드와 같은 규칙, 12/29)
    ("점심약", 1, 5, False, "점심 식후 30분", ["점심"]),
    ("저녁약", 1, 5, False, "저녁 식후", ["저녁"]),
    ("아침점심약", 2, 5, False, "아침, 점심 식후", ["아침", "점심"]),
    ("저녁취침약", 2, 5, False, "저녁 식후, 취침 전", ["저녁", "자기 전"]),
    # 적힌 때와 횟수가 다르면 하루 횟수로 정한다
    ("횟수다름", 3, 5, False, "점심 식후", ["아침", "점심", "저녁"]),
    ("필요시약", None, None, True, "열날 때", []),
    ("기간없음", 3, None, False, "식후 30분", []),
]


class TestMedicationSlots(TestCase):
    async def asyncSetUp(self) -> None:
        await super().asyncSetUp()
        self.presign = patch(
            "app.services.prescription_registration.get_presigned_url", Mock(return_value=PRESIGNED_URL)
        )
        self.presign.start()

    async def asyncTearDown(self) -> None:
        self.presign.stop()
        await super().asyncTearDown()

    async def _prescription(self, email: str) -> tuple[Prescription, list[Medication]]:
        prescription = await Prescription.create(
            child=await make_child(email),
            source_type=SourceType.PRESCRIPTION,
            status=PrescriptionStatus.CONFIRMED,
            prescription_date="2026-12-21",
            hospital_name="해솔소아청소년과의원",
        )
        meds = [
            await Medication.create(
                prescription=prescription,
                name=name,
                dose_per_time=Decimal("5"),
                unit="mL",
                daily_count=count,
                total_days=days,
                as_needed=as_needed,
                max_daily_count=4 if as_needed else None,
                usage=usage,
            )
            for name, count, days, as_needed, usage, _ in CASES
        ]
        return prescription, meds

    async def test_detail_gives_each_medication_slots(self) -> None:
        headers = await login("slots@example.com")
        prescription, _ = await self._prescription("slots@example.com")

        response = await get(f"/prescriptions/{prescription.id}", headers)

        assert response.status_code == status.HTTP_200_OK
        got = {m["name"]: m["slots"] for m in response.json()["medications"]}
        assert got == {name: slots for name, *_, slots in CASES}

    async def test_confirm_response_uses_same_rule_as_alarms(self) -> None:
        await login("slots-confirm@example.com")
        prescription, meds = await self._prescription("slots-confirm@example.com")

        detail = prescription_detail(prescription, meds, has_guide=False)

        assert [m.slots for m in detail.medications] == [scheduled_slots(m) for m in meds]
        assert [m.slots for m in detail.medications] == [slots for *_, slots in CASES]
