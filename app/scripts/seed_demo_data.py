"""개발용 데모 계정의 아이와 처방을 지우고 다시 만들어요.

데모 보호자를 만든 뒤 python -m app.scripts.seed_demo_data 로 실행해 주세요.
"""

import asyncio
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any

from dateutil.relativedelta import relativedelta
from tortoise import Tortoise
from tortoise.timezone import now
from tortoise.transactions import in_transaction

from app.core import config
from app.core.config import Env
from app.core.db.databases import TORTOISE_ORM
from app.models.children import Child
from app.models.guardians import Guardian
from app.models.medications import DosageForm, Medication, Route
from app.models.prescriptions import Prescription, PrescriptionStatus, SourceType
from app.services import children
from app.services.child_consents import record_guardian_consents
from app.services.prescriptions import PrescriptionService


async def _create_medication(
    prescription: Prescription,
    name: str,
    dose_ml: float | None,
    *,
    days: int,
    dosage_form: DosageForm = DosageForm.SYRUP,
) -> None:
    # 이 예시에는 먹는 시럽과 바르는 연고만 있어요. 연고는 1회 양과 단위를 비워 둬요.
    external = dosage_form == DosageForm.OINTMENT
    route = Route.EXTERNAL if external else Route.ORAL
    values: dict[str, Any] = {
        "name": name,
        "dose_per_time": dose_ml,
        "unit": None if external else "mL",
        "daily_count": 2 if external else 3,
        "total_days": days,
        "as_needed": False,
        "max_daily_count": None,
        "usage": "하루 2회 얇게 바르기" if external else "하루 3회 식후",
        "route": route.value,
        "dosage_form": dosage_form.value,
    }
    await Medication.create(
        prescription_id=prescription.id,
        confidence=Decimal("0.95"),
        ocr_value_snapshot=values,
        is_user_edited=False,
        **{
            **values,
            "dose_per_time": Decimal(str(dose_ml)) if dose_ml is not None else None,
            "route": route,
            "dosage_form": dosage_form,
        },
    )


async def _create_prescription(child: Child, start: date, diagnosis: str) -> Prescription:
    # 복용 시작일은 medication_alarms.course_start가 쓰는 처방일이에요.
    return await Prescription.create(
        child=child,
        source_type=SourceType.PRESCRIPTION,
        status=PrescriptionStatus.CONFIRMED,
        prescription_date=start,
        hospital_name="데모소아청소년과의원",
        diagnosis_user_input=diagnosis,
    )


async def seed_demo_data(guardian: Guardian, today: date) -> None:
    if config.ENV == Env.PROD:
        raise RuntimeError("운영 환경에서는 데모 아이를 다시 만들 수 없어요.")
    if guardian.email.lower() != config.DEMO_GUARDIAN_EMAIL.lower():
        raise RuntimeError("데모 보호자 계정에서만 실행할 수 있어요.")

    async with in_transaction():
        # 동시에 두 번 실행해도 아이가 겹쳐 생기지 않게 보호자 행을 잠가요.
        await Guardian.select_for_update().get(id=guardian.id)
        # 원본 사진은 DB와 함께 되돌릴 수 없어서 키만 모아 두고 커밋이 끝난 뒤에 지워요.
        image_keys: list[str] = await Prescription.filter(
            child__guardian_id=guardian.id, image_storage_key__isnull=False
        ).values_list("image_storage_key", flat=True)  # type: ignore[assignment]
        await Child.filter(guardian_id=guardian.id).delete()

        # 아이, 병원 이름, 병명과 약은 모두 화면을 확인하기 위한 가상 예시예요. 실제 환자 기록은 쓰지 않아요.
        sky = await Child.create(
            guardian=guardian,
            name="데모하늘",
            birth_date=today - relativedelta(years=3, months=2),
            weight_kg=Decimal("15.0"),
            consent_agreed_at=now(),
        )
        await record_guardian_consents(sky, guardian, "seed", confirmed=True)
        past = await _create_prescription(sky, today - timedelta(days=21), "중이염")
        await _create_medication(past, "아세트아미노펜현탁액 160mg/5mL", 5.0, days=2)
        active = await _create_prescription(sky, today - timedelta(days=1), "감기, 피부염")
        await _create_medication(active, "암브록솔염산염시럽 3mg/mL", 2.5, days=3)
        await _create_medication(active, "비판텐연고", None, days=3, dosage_form=DosageForm.OINTMENT)

        sea = await Child.create(
            guardian=guardian,
            name="데모바다",
            birth_date=today - relativedelta(years=8, months=4),
            weight_kg=Decimal("26.0"),
            consent_agreed_at=now(),
        )
        await record_guardian_consents(sea, guardian, "seed", confirmed=True)
        past = await _create_prescription(sea, today - timedelta(days=14), "급성 인두염")
        await _create_medication(past, "아세트아미노펜현탁액 160mg/5mL", 10.0, days=2)
        active = await _create_prescription(sea, today - timedelta(days=1), "급성 기관지염")
        await _create_medication(active, "암브록솔염산염시럽 3mg/mL", 5.0, days=3)

    await children.delete_images_quietly(image_keys, f"guardian_id={guardian.id}")


async def create_demo_guides(guardian: Guardian) -> None:
    if not config.ANTHROPIC_API_KEY:
        print("ANTHROPIC_API_KEY가 없어 가이드 생성을 건너뛰어요.")
        return

    service = PrescriptionService()
    prescriptions = await Prescription.filter(child__guardian_id=guardian.id, status=PrescriptionStatus.CONFIRMED)
    for prescription in prescriptions:
        try:
            await service.create_guide(prescription.id, guardian.id)
        except Exception as error:
            print(f"가이드 생성에 실패했어요 ({type(error).__name__}).")


async def main() -> None:
    if config.ENV == Env.PROD:
        raise SystemExit("운영 환경에서는 데모 아이를 다시 만들 수 없어요.")
    await Tortoise.init(config=TORTOISE_ORM)
    try:
        guardian = await Guardian.get_or_none(email=config.DEMO_GUARDIAN_EMAIL.lower())
        if guardian is None:
            raise SystemExit("데모 보호자가 없어요. 먼저 python -m app.scripts.seed_guardians 를 실행해 주세요.")
        await seed_demo_data(guardian, datetime.now(config.TIMEZONE).date())
        print("데모 아이 2명과 처방을 다시 만들었어요.")
        await create_demo_guides(guardian)
    finally:
        await Tortoise.close_connections()


if __name__ == "__main__":
    asyncio.run(main())
