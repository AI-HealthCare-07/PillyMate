"""처방·약·가이드 DB 조회와 저장만 담당한다. 규칙 검사는 services/prescriptions.py에서 한다."""

from typing import Any

from tortoise.expressions import Q

from app.models.children import Child
from app.models.guides import Guide
from app.models.medications import Medication
from app.models.prescriptions import Prescription, PrescriptionStatus


class PrescriptionRepository:
    async def get_for_guardian(self, prescription_id: int, guardian_id: int) -> Prescription | None:
        """보호자 본인 자녀의 처방만 찾는다. 남의 처방이면 None (→ 404, 있는지조차 알려주지 않음)."""
        return await Prescription.get_or_none(id=prescription_id, child__guardian_id=guardian_id).prefetch_related(
            "child"
        )

    async def get_shared_for_guardian(self, prescription_id: int, guardian_id: int) -> Prescription | None:
        """주보호자이거나 공유받은 부보호자면 찾는다 (가이드 보기처럼 함께 보는 기능용). 아니면 None (→ 404)."""
        return (
            await Prescription.filter(
                Q(child__guardian_id=guardian_id) | Q(child__caregivers__guardian_id=guardian_id), id=prescription_id
            )
            .distinct()
            .prefetch_related("child")
            .first()
        )

    async def get_family(self, child: Child, asker_id: int) -> tuple[list[Child], list[Child]]:
        """(물어본 사람이 볼 수 있는 다른 아이들, 같은 주보호자의 다른 아이들)."""
        seen = Child.filter(Q(guardian_id=asker_id) | Q(caregivers__guardian_id=asker_id)).exclude(id=child.id)
        return await seen.distinct(), await Child.filter(guardian_id=child.guardian_id).exclude(id=child.id)

    async def get_previous_prescriptions(
        self,
        current: Prescription,
        guardian_id: int,
        limit: int = 3,
    ) -> list[Prescription]:
        """같은 보호자와 자녀의 이전 확정 처방을 조회한다."""
        current_date = current.prescription_date or current.created_at.date()

        records = await Prescription.filter(
            child_id=current.child_id,
            child__guardian_id=guardian_id,
            status__in=[
                PrescriptionStatus.CONFIRMED,
                PrescriptionStatus.GUIDE_DONE,
            ],
        ).exclude(id=current.id)

        def effective_date(record: Prescription):
            return record.prescription_date or record.created_at.date()

        previous = [
            record
            for record in records
            if effective_date(record) < current_date
            or (
                effective_date(record) == current_date
                and current.prescription_date is None
                and record.prescription_date is None
                and record.created_at < current.created_at
            )
        ]

        previous.sort(
            key=lambda record: (
                effective_date(record),
                record.created_at,
                record.id,
            ),
            reverse=True,
        )

        selected = previous[:limit]
        for record in selected:
            await record.fetch_related("medications")

        return selected

    async def get_confirmed_prescriptions(self, child_id: int) -> list[Prescription]:
        """이 아이의 확인을 마친 처방 전부와 약. 볼 권한은 부르는 쪽에서 먼저 확인한다."""
        return (
            await Prescription.filter(
                child_id=child_id, status__in=[PrescriptionStatus.CONFIRMED, PrescriptionStatus.GUIDE_DONE]
            )
            .order_by("id")
            .prefetch_related("medications")
        )

    async def get_medications(self, prescription_id: int) -> list[Medication]:
        return await Medication.filter(prescription_id=prescription_id).order_by("id")

    async def has_guide(self, prescription_id: int) -> bool:
        return await Guide.exists(prescription_id=prescription_id)

    async def get_guide(self, prescription_id: int) -> Guide | None:
        return await Guide.get_or_none(prescription_id=prescription_id)

    async def update_prescription(self, prescription: Prescription, data: dict[str, Any]) -> None:
        for key, value in data.items():
            setattr(prescription, key, value)
        await prescription.save(update_fields=[*data.keys(), "updated_at"])

    async def update_medication(self, medication: Medication, data: dict[str, Any]) -> None:
        for key, value in data.items():
            setattr(medication, key, value)
        await medication.save(update_fields=[*data.keys(), "updated_at"])

    async def create_medication(self, prescription_id: int, data: dict[str, Any]) -> Medication:
        return await Medication.create(prescription_id=prescription_id, **data)

    async def delete_medications(self, medication_ids: list[int]) -> None:
        if medication_ids:
            await Medication.filter(id__in=medication_ids).delete()

    async def create_guide(self, prescription_id: int, guide_content: dict[str, Any]) -> Guide:
        return await Guide.create(prescription_id=prescription_id, guide_content=guide_content)

    async def lock_prescription(self, prescription_id: int) -> Prescription | None:
        """처방 행을 잠그고 지금 저장된 값을 읽는다. in_transaction() 안에서만 쓴다.
        병명 고치기와 가이드 만들기가 겹칠 때 어느 병명으로 만든 가이드인지 견주려고 쓴다."""
        return await Prescription.filter(id=prescription_id).select_for_update().first()

    async def get_guide_for_update(self, prescription_id: int) -> Guide | None:
        """가이드 행을 잠그고 지금 저장된 값을 읽는다. in_transaction() 안에서만 쓴다."""
        return await Guide.filter(prescription_id=prescription_id).select_for_update().first()

    async def update_guide_content(self, guide: Guide, guide_content: dict[str, Any]) -> Guide:
        guide.guide_content = guide_content
        await guide.save(update_fields=["guide_content"])
        return guide
