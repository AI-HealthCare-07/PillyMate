"""집에서 쓰는 약을 먹이거나 쓴 기록. 주보호자와 부보호자가 함께 남긴다."""

from datetime import date, datetime, time, timedelta

from fastapi import HTTPException, status
from starlette.concurrency import run_in_threadpool
from tortoise.transactions import in_transaction

from app.core import config
from app.dtos.home_medication_doses import (
    HomeMedicationDoseRequest,
    HomeMedicationDoseResponse,
    UncheckedHomeDosesResponse,
)
from app.models.children import Child
from app.models.guardians import Guardian
from app.models.home_medication_dose_logs import HomeMedicationDoseLog
from app.models.home_medications import HomeMedication
from app.models.medications import Medication
from app.services.antipyretic_ingredients import home_ingredients, prescription_families
from app.services.child_consents import ensure_can_save_home_medication
from app.services.dose_checkers import can_change_record, checker_label, checker_names, ensure_can_change_record
from app.services.home_medications import home_medication_or_404, is_active
from app.services.same_ingredient_warning import check_warnings, unchecked_home_names


def _to_response(
    log: HomeMedicationDoseLog, med: HomeMedication, names: dict[int, str], guardian_id: int, owner_id: int
) -> HomeMedicationDoseResponse:
    return HomeMedicationDoseResponse(
        log_id=log.id,
        home_medication_id=med.id,
        medication_name=med.name,
        taken_at=log.taken_at,
        checked_by_label=checker_label(log, names),
        can_delete=can_change_record(log, guardian_id, owner_id),
    )


async def list_home_doses(
    child: Child, date_from: date | None, date_to: date | None, guardian_id: int
) -> list[HomeMedicationDoseResponse]:
    """한국 날짜로 양 끝을 포함한다."""
    query = HomeMedicationDoseLog.filter(home_medication__child_id=child.id)
    if date_from:
        query = query.filter(taken_at__gte=datetime.combine(date_from, time.min, tzinfo=config.TIMEZONE))
    if date_to:
        query = query.filter(
            taken_at__lt=datetime.combine(date_to + timedelta(days=1), time.min, tzinfo=config.TIMEZONE)
        )
    logs = await query.order_by("taken_at", "id").prefetch_related("home_medication")
    names = await checker_names(child.id, logs)
    return [_to_response(log, log.home_medication, names, guardian_id, child.guardian_id) for log in logs]


async def list_unchecked_home_doses(
    child: Child, medication_id: int | None, home_medication_id: int | None
) -> UncheckedHomeDosesResponse:
    """기록하려는 약에 해열 성분이 있으면, 겹치는지 알 수 없는 집 약의 이름을 알린다."""
    if (medication_id is None) == (home_medication_id is None):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="medication_id와 home_medication_id 중 하나만 보내 주세요.",
        )
    if home_medication_id is not None:
        home = await home_medication_or_404(child, home_medication_id)
        families = (await run_in_threadpool(home_ingredients, home.name, home.item_seq)).families
    else:
        medication = await Medication.get_or_none(id=medication_id, prescription__child_id=child.id)
        if medication is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="약을 찾을 수 없어요.")
        families = await run_in_threadpool(prescription_families, medication)
    return UncheckedHomeDosesResponse(names=await unchecked_home_names(child.id) if families else [])


async def record_home_dose(
    child: Child, home_medication_id: int, data: HomeMedicationDoseRequest, guardian: Guardian
) -> HomeMedicationDoseResponse:
    """오늘 쓰는 약에 지금 시각으로 남긴다."""
    async with in_transaction():
        locked = await Child.filter(id=child.id).select_for_update().get()
        await ensure_can_save_home_medication(locked)
        med = await home_medication_or_404(locked, home_medication_id)
        now = datetime.now(tz=config.TIMEZONE)
        if not is_active(med, now.date()):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="지금 쓰지 않는 약에는 남길 수 없어요."
            )
        if data.check_limits:
            info = await run_in_threadpool(home_ingredients, med.name, med.item_seq)
            await check_warnings(child.id, info.families, data.confirm_overlap)
        log = await HomeMedicationDoseLog.create(
            home_medication_id=med.id, taken_at=now, checked_by_guardian_id=guardian.id
        )
    names = await checker_names(child.id, [log])
    return _to_response(log, med, names, guardian.id, child.guardian_id)


async def delete_home_dose(child: Child, log_id: int, guardian: Guardian) -> None:
    """이 아이의 기록만 지운다."""
    log = await HomeMedicationDoseLog.get_or_none(id=log_id, home_medication__child_id=child.id)
    if log is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="복용 기록을 찾을 수 없어요.")
    ensure_can_change_record(log, guardian.id, child.guardian_id)
    await log.delete()
