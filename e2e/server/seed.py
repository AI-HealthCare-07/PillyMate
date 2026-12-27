"""가상 보호자 2명(주·부), 아이 2명, 확정 처방. 모두 지어낸 값이고 테스트마다 새로 만들어 서로 섞이지 않는다."""

import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any

from tortoise.timezone import now

from app.core import config
from app.core.utils.security import hash_password
from app.models.child_shares import ChildCaregiver
from app.models.children import Child
from app.models.guardian_consents import GuardianConsent, GuardianConsentItem
from app.models.guardians import Guardian
from app.models.medications import DosageForm, Medication, Route
from app.models.prescriptions import Prescription, PrescriptionStatus, SourceType
from app.services.child_consents import record_guardian_consents
from app.services.jwt import JwtService

PASSWORD = "e2e-only-1234!"


async def _guardian(tag: str, name: str) -> Guardian:
    guardian = await Guardian.create(
        email=f"{tag}-{uuid.uuid4().hex[:12]}@e2e.test",
        password_hash=hash_password(PASSWORD),
        name=name,
        birth_date=date(1990, 1, 1),
        gender="FEMALE",
        phone_number="01000000000",
    )
    for item in (GuardianConsentItem.TERMS, GuardianConsentItem.PRIVACY):
        await GuardianConsent.create(guardian=guardian, item=item, version="e2e", agreed_at=now())
    return guardian


async def _prescription(child: Child, names: list[str]) -> dict[str, Any]:
    prescription = await Prescription.create(
        child_id=child.id,
        source_type=SourceType.PRESCRIPTION,
        status=PrescriptionStatus.CONFIRMED,
        prescription_date=datetime.now(tz=config.TIMEZONE).date() - timedelta(days=1),
        hospital_name="가상의원",
        diagnosis_user_input="감기",
    )
    medications = [
        await Medication.create(
            prescription_id=prescription.id,
            name=name,
            dose_per_time=Decimal("5"),
            unit="mL",
            daily_count=3,
            total_days=5,
            as_needed=False,
            usage="식후 30분",
            route=Route.ORAL,
            dosage_form=DosageForm.SYRUP,
            confidence=Decimal("0.99"),
            ocr_value_snapshot={},
            is_user_edited=False,
        )
        for name in names
    ]
    return {"id": prescription.id, "medication_ids": [m.id for m in medications]}


async def seed(prescriptions: int) -> dict[str, Any]:
    owner, helper = await _guardian("a", "주보호자"), await _guardian("b", "부보호자")
    children = []
    for name, year in (("가온", 2021), ("나래", 2023)):
        child = await Child.create(
            guardian_id=owner.id,
            name=name,
            birth_date=date(year, 3, 1),
            weight_kg=Decimal("17"),
            consent_agreed_at=datetime.now(UTC),
        )
        await record_guardian_consents(child, owner, "e2e", confirmed=True)
        children.append(child)
    await ChildCaregiver.create(child_id=children[0].id, guardian_id=helper.id)
    accounts = {
        key: {"id": g.id, "email": g.email, "token": str(JwtService().create_access_token(g))}
        for key, g in (("owner", owner), ("helper", helper))
    }
    return {
        "password": PASSWORD,
        "today": str(datetime.now(tz=config.TIMEZONE).date()),
        **accounts,
        "children": {child.name: child.id for child in children},
        "prescriptions": [
            await _prescription(children[0], ["뮤코펙트시럽", "코미시럽"] if i == 0 else [f"가상시럽{i}"])
            for i in range(prescriptions)
        ],
        "narae_prescription": await _prescription(children[1], ["나래전용시럽"]),
    }
