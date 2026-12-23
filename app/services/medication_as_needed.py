"""필요시 약(필요할 때 먹는 약) 복용 기록 — MEDICATION_AS_NEEDED_LOG.

먹일 때마다 한 줄씩 쌓고, 잘못 누른 기록은 지운다.
하루 최대 횟수·간격은 처방 안내로 화면에서 알려 주기만 하고 여기서 막지 않는다
(실제로 먹인 기록을 남기지 못하면 기록이 틀어지기 때문).
"""

from datetime import date, datetime, time, timedelta

from fastapi import HTTPException, status

from app.core import config
from app.dependencies.ownership import get_shared_child_or_404
from app.dtos.medication_as_needed import AsNeededDoseRequest, AsNeededDoseResponse
from app.models.children import Child
from app.models.guardians import Guardian
from app.models.medication_as_needed_logs import MedicationAsNeededLog
from app.models.medications import Medication
from app.models.prescriptions import Prescription
from app.services.dose_checkers import checker_label, checker_names
from app.services.medication_alarms import ALARM_STATUSES
from app.services.medication_doses import NOT_CONFIRMED_MESSAGE, UNKNOWN_MEDICATION_MESSAGE

NOT_AS_NEEDED_MESSAGE = "필요할 때 먹는 약만 이렇게 기록할 수 있어요: {name}"
LOG_NOT_FOUND_MESSAGE = "복용 기록을 찾을 수 없어요."


def _to_response(log: MedicationAsNeededLog, medication: Medication, names: dict[int, str]) -> AsNeededDoseResponse:
    return AsNeededDoseResponse(
        log_id=log.id,
        prescription_id=medication.prescription_id,  # type: ignore[attr-defined]
        medication_id=medication.id,
        medication_name=medication.name,
        taken_at=log.taken_at,
        checked_by_label=checker_label(log, names),
    )


def _day_start(day: date) -> datetime:
    return datetime.combine(day, time.min, tzinfo=config.TIMEZONE)


async def list_child_as_needed(
    child: Child, date_from: date | None, date_to: date | None
) -> list[AsNeededDoseResponse]:
    """아이의 필요시 약 복용 기록. 날짜(한국 날짜, 양 끝 포함)를 주면 그 안만, 먹인 시각 순서."""
    query = MedicationAsNeededLog.filter(medication__prescription__child_id=child.id)
    if date_from:
        query = query.filter(taken_at__gte=_day_start(date_from))
    if date_to:
        query = query.filter(taken_at__lt=_day_start(date_to + timedelta(days=1)))
    logs = await query.order_by("taken_at", "id").prefetch_related("medication")
    names = await checker_names(child.id, logs)
    return [_to_response(log, log.medication, names) for log in logs]


async def record_as_needed(
    prescription: Prescription, data: AsNeededDoseRequest, guardian: Guardian
) -> AsNeededDoseResponse:
    """필요시 약을 지금 먹였다고 남긴다. 확정 전 처방은 409, 이 처방의 필요시 약이 아니면 422."""
    if prescription.status not in ALARM_STATUSES:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=NOT_CONFIRMED_MESSAGE)
    medication = await Medication.get_or_none(id=data.medication_id, prescription_id=prescription.id)
    if medication is None:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=UNKNOWN_MEDICATION_MESSAGE)
    if not medication.as_needed:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=NOT_AS_NEEDED_MESSAGE.format(name=medication.name),
        )
    log = await MedicationAsNeededLog.create(
        medication_id=medication.id,
        taken_at=datetime.now(tz=config.TIMEZONE),
        checked_by_guardian_id=guardian.id,
    )
    names = await checker_names(prescription.child_id, [log])  # type: ignore[attr-defined]
    return _to_response(log, medication, names)


async def delete_as_needed(log_id: int, guardian: Guardian) -> None:
    """잘못 남긴 기록 지우기. 내 아이이거나 공유받은 아이의 기록만, 아니면 404."""
    log = await MedicationAsNeededLog.get_or_none(id=log_id).prefetch_related("medication__prescription")
    if log is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=LOG_NOT_FOUND_MESSAGE)
    try:
        await get_shared_child_or_404(log.medication.prescription.child_id, guardian)
    except HTTPException as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=LOG_NOT_FOUND_MESSAGE) from exc
    await log.delete()
