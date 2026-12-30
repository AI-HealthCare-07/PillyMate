"""응답시간 측정용 가상 자료를 만든다. 측정 전용 DB(이름에 perf가 들어간 DB)에서만 실행된다.

보호자 50명 × 아이 2명 × 처방 6건(약 3개씩). 지난 처방의 복약 체크 기록, 알림, 건강기록, 집 약, 가이드도 넣는다.
모두 지어낸 자료이고, 가이드 내용은 few-shot 예시(app/resources/guide/few_shot/ex1.json)를 쓴다.
"""

import asyncio
import json
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from pathlib import Path

from dateutil.relativedelta import relativedelta
from tortoise import Tortoise
from tortoise.timezone import now

from app.core import config
from app.core.db.databases import TORTOISE_ORM
from app.core.utils.security import hash_password
from app.models.children import Child
from app.models.guardians import Guardian
from app.models.guides import Guide
from app.models.health_records import HealthRecord
from app.models.home_medications import HomeMedication
from app.models.medication_alarms import MedicationAlarm
from app.models.medication_dose_logs import MedicationDoseLog
from app.models.medications import DosageForm, Medication, Route
from app.models.prescriptions import Prescription, PrescriptionStatus, SourceType
from app.services.child_consents import record_guardian_consents
from app.services.guide.service import generate_guide
from app.services.guide.view import to_view

GUARDIANS = 50
CHILDREN = 2
PRESCRIPTIONS = 6  # 아이마다. 가장 최근 1건은 오늘 먹이는 처방이고 가이드가 없다(가이드 만들기 측정용)
DAYS = 5
SLOTS = {"아침": time(8), "점심": time(13), "저녁": time(19)}
PASSWORD = "perf-test-1234!"
MEDICINES = ["세프디니르세립", "어린이부루펜시럽", "암브록솔염산염시럽"]


def email_of(index: int) -> str:
    return f"perf{index:03d}@example.com"


def sample_guide() -> dict:
    """LLM을 부르지 않고 예시 답으로 만든 가이드 (화면 형식)."""
    example = json.loads(Path("app/resources/guide/few_shot/ex1.json").read_text(encoding="utf-8"))
    case = example["case"]
    return to_view(
        generate_guide(
            case["child"], case["prescription"], case["medications"], call_llm=lambda system, user: example["answer"]
        )
    )


async def seed_child(guardian: Guardian, index: int, today: date, guide: dict) -> None:
    child = await Child.create(
        guardian=guardian,
        name=f"가상아이{index}",
        birth_date=today - relativedelta(years=3 + index * 4),
        weight_kg=Decimal("15.0"),
        consent_agreed_at=now(),
    )
    await record_guardian_consents(child, guardian, "seed", confirmed=True)
    for order in range(PRESCRIPTIONS):
        latest = order == PRESCRIPTIONS - 1
        start = today - timedelta(days=0 if latest else 14 * (PRESCRIPTIONS - order))
        prescription = await Prescription.create(
            child=child,
            source_type=SourceType.PRESCRIPTION,
            status=PrescriptionStatus.CONFIRMED if latest else PrescriptionStatus.GUIDE_DONE,
            prescription_date=start,
            hospital_name="가상소아청소년과의원",
            diagnosis_user_input="감기",
        )
        logs, alarms = [], []
        for name in MEDICINES:
            values = {
                "name": name,
                "dose_per_time": 5.0,
                "unit": "mL",
                "daily_count": 3,
                "total_days": DAYS,
                "as_needed": False,
                "max_daily_count": None,
                "usage": "하루 3회 식후",
                "route": Route.ORAL.value,
                "dosage_form": DosageForm.SYRUP.value,
            }
            medication = await Medication.create(
                prescription_id=prescription.id,
                confidence=Decimal("0.95"),
                ocr_value_snapshot=values,
                is_user_edited=False,
                **{**values, "dose_per_time": Decimal("5.0"), "route": Route.ORAL, "dosage_form": DosageForm.SYRUP},
            )
            for slot, at in SLOTS.items():
                alarms.append(
                    MedicationAlarm(
                        medication=medication,
                        notify_time=at,
                        start_date=start,
                        end_date=start + timedelta(days=DAYS - 1),
                    )
                )
                if not latest:
                    logs += [
                        MedicationDoseLog(
                            medication=medication,
                            dose_date=start + timedelta(days=day),
                            slot=slot,
                            is_taken=True,
                            checked_at=now(),
                            checked_by_guardian=guardian,
                        )
                        for day in range(DAYS)
                    ]
        await MedicationAlarm.bulk_create(alarms)
        if not latest:
            await MedicationDoseLog.bulk_create(logs)
            await Guide.create(prescription=prescription, guide_content=guide)
    for order in range(5):
        await HealthRecord.create(
            child=child,
            visit_date=today - timedelta(days=30 * order),
            hospital="가상의원",
            title="예방접종",
            created_by_guardian=guardian,
        )
    await HomeMedication.create(child=child, name="어린이타이레놀현탁액", started_on=today - timedelta(days=3))


async def main() -> None:
    if "perf" not in config.DB_NAME:
        raise SystemExit("측정 전용 DB에서만 실행할 수 있어요. DB_NAME에 perf를 넣어 주세요.")
    await Tortoise.init(config=TORTOISE_ORM)
    try:
        if await Guardian.exists():
            raise SystemExit("이미 자료가 있어요. 측정 전용 DB를 새로 만든 뒤 실행해 주세요.")
        today = datetime.now(config.TIMEZONE).date()
        password_hash, guide = hash_password(PASSWORD), sample_guide()
        for index in range(GUARDIANS):
            guardian = await Guardian.create(
                email=email_of(index),
                password_hash=password_hash,
                name="가상보호자",
                birth_date=date(1990, 1, 1),
                gender="FEMALE",
                phone_number=f"010{index:08d}",
            )
            for child_index in range(CHILDREN):
                await seed_child(guardian, child_index, today, guide)
        print(
            f"보호자 {await Guardian.all().count()}, 아이 {await Child.all().count()}, "
            f"처방 {await Prescription.all().count()}, 약 {await Medication.all().count()}, "
            f"복약 체크 {await MedicationDoseLog.all().count()}"
        )
    finally:
        await Tortoise.close_connections()


if __name__ == "__main__":
    asyncio.run(main())
