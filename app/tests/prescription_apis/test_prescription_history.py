from datetime import UTC, date, datetime, timedelta

from httpx import ASGITransport, AsyncClient

from app.main import app
from app.models.children import Child
from app.models.guardians import Guardian
from app.models.medications import Medication
from app.models.prescriptions import Prescription, PrescriptionStatus, SourceType
from app.repositories.prescription_repository import PrescriptionRepository
from app.tests.prescription_apis.test_prescription_guide_apis import PrescriptionApiBase


class TestPrescriptionHistory(PrescriptionApiBase):
    async def test_previous_prescriptions(self):
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            _, current, _ = await self.prepare(client, email="history@example.com")
            guardian = await Guardian.get(email="history@example.com")

            async def make_rx(child_id, days, state):
                rx = await Prescription.create(
                    child_id=child_id,
                    source_type=SourceType.PRESCRIPTION,
                    status=state,
                    prescription_date=date(2026, 11, 12) - timedelta(days=days),
                    diagnosis_user_input="감기",
                )
                await Prescription.filter(id=rx.id).update(created_at=current.created_at - timedelta(days=days))
                await Medication.create(
                    prescription_id=rx.id,
                    name="테스트약",
                )
                return rx

            confirmed = PrescriptionStatus.CONFIRMED
            previous = [await make_rx(current.child_id, days, confirmed) for days in range(1, 6)]

            await make_rx(current.child_id, 1, PrescriptionStatus.OCR_DONE)

            sibling = await Child.create(
                guardian_id=guardian.id,
                name="다른 자녀",
                birth_date=date(2022, 1, 1),
                consent_agreed_at=datetime.now(UTC),
            )
            await make_rx(sibling.id, 1, confirmed)

            _, other, _ = await self.prepare(client, email="history-other@example.com")
            await make_rx(other.child_id, 1, confirmed)

            await Prescription.filter(id=current.id).update(
                status=confirmed,
                diagnosis_user_input="감기",
            )

            repo = PrescriptionRepository()
            result = await repo.get_previous_prescriptions(current, guardian.id)

            assert [p.id for p in result] == [p.id for p in previous[:3]]
            assert all(m.name == "테스트약" for p in result for m in p.medications)

            other_guardian = await Guardian.get(email="history-other@example.com")
            assert await repo.get_previous_prescriptions(current, other_guardian.id) == []

    async def test_prescription_date_priority(self):
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            _, current, _ = await self.prepare(client, email="history-date@example.com")
            guardian = await Guardian.get(email="history-date@example.com")

            current.prescription_date = date(2026, 11, 18)
            await current.save(update_fields=["prescription_date"])

            async def make_rx(rx_date, offset, source):
                rx = await Prescription.create(
                    child_id=current.child_id,
                    source_type=source,
                    status=PrescriptionStatus.CONFIRMED,
                    prescription_date=rx_date,
                )
                await Prescription.filter(id=rx.id).update(created_at=current.created_at + timedelta(days=offset))
                return rx

            older = await make_rx(date(2026, 11, 12), 2, SourceType.PRESCRIPTION)
            recent = await make_rx(date(2026, 11, 17), 1, SourceType.PRESCRIPTION)
            future = await make_rx(date(2026, 11, 20), -2, SourceType.PRESCRIPTION)
            same_day = await make_rx(date(2026, 11, 18), -3, SourceType.PRESCRIPTION)
            bag = await make_rx(
                None,
                (date(2026, 11, 15) - current.created_at.date()).days,
                SourceType.PILL_BAG,
            )

            repo = PrescriptionRepository()
            result = await repo.get_previous_prescriptions(current, guardian.id)

            ids = [rx.id for rx in result]

            assert ids == [recent.id, bag.id, older.id]
            assert future.id not in ids
            assert same_day.id not in ids
