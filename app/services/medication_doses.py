"""복약 체크(먹였어요) 저장·조회 — MEDICATION_DOSE_LOG.

행이 없으면 '기록 없음', is_taken=false면 '안 먹임', true면 '먹임'이다.
먹는 때와 복용 기간은 알림과 같은 규칙(medication_alarms.scheduled_slots, course_start)으로 확인한다.
자기 전처럼 알림을 보내지 않는 때도 체크는 저장한다.
"""

from datetime import date, datetime, timedelta

from fastapi import HTTPException, status
from starlette.concurrency import run_in_threadpool
from tortoise.exceptions import IntegrityError
from tortoise.transactions import in_transaction

from app.core import config
from app.dtos.medication_doses import DoseCheckItem, DoseCheckRequest, DoseLogResponse
from app.models.children import Child
from app.models.medication_dose_logs import MedicationDoseLog
from app.models.medications import Medication
from app.models.prescriptions import Prescription
from app.services.antipyretic_ingredients import prescription_families
from app.services.dose_checkers import can_change_record, checker_label, checker_names, ensure_can_change_record
from app.services.medication_alarms import ALARM_STATUSES, course_start, scheduled_slots
from app.services.same_ingredient_warning import check_warnings

NOT_CONFIRMED_MESSAGE = "처방을 먼저 확정해 주세요."
EMPTY_ITEMS_MESSAGE = "체크할 약을 1개 이상 보내 주세요."
UNKNOWN_MEDICATION_MESSAGE = "이 처방에 없는 약이 포함돼 있어요."
WRONG_SLOT_MESSAGE = "이 약을 먹이는 때가 아니에요: {name} {slot}"
OUT_OF_COURSE_MESSAGE = "복용 기간이 아닌 날이에요: {name}"
FUTURE_DATE_MESSAGE = "앞으로 먹일 약은 미리 체크할 수 없어요."


def _unprocessable(message: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=message)


def _to_response(
    log: MedicationDoseLog, medication: Medication, names: dict[int, str], guardian_id: int | None, owner_id: int | None
) -> DoseLogResponse:
    return DoseLogResponse(
        prescription_id=medication.prescription_id,  # type: ignore[attr-defined]
        medication_id=medication.id,
        medication_name=medication.name,
        dose_date=log.dose_date,
        slot=log.slot,
        is_taken=log.is_taken,
        checked_at=log.checked_at if log.is_taken else None,
        checked_by_label=checker_label(log, names) if log.is_taken else None,
        can_cancel=log.is_taken and can_change_record(log, guardian_id, owner_id),
    )


async def list_child_doses(
    child: Child, date_from: date | None, date_to: date | None, guardian_id: int
) -> list[DoseLogResponse]:
    """아이의 복약 체크 기록. 날짜 범위를 주면 그 안(양 끝 포함)만, 날짜·먹는 때 순서."""
    query = MedicationDoseLog.filter(medication__prescription__child_id=child.id)
    if date_from:
        query = query.filter(dose_date__gte=date_from)
    if date_to:
        query = query.filter(dose_date__lte=date_to)
    logs = await query.order_by("dose_date", "id").prefetch_related("medication")
    names = await checker_names(child.id, logs)
    return [_to_response(log, log.medication, names, guardian_id, child.guardian_id) for log in logs]


def _validate_item(medication: Medication | None, slot: str, dose_date: date, start: date) -> Medication:
    if medication is None:
        raise _unprocessable(UNKNOWN_MEDICATION_MESSAGE)
    if slot not in scheduled_slots(medication):
        raise _unprocessable(WRONG_SLOT_MESSAGE.format(name=medication.name, slot=slot))
    end = start + timedelta(days=int(medication.total_days or 0) - 1)
    if not start <= dose_date <= end:
        raise _unprocessable(OUT_OF_COURSE_MESSAGE.format(name=medication.name))
    return medication


async def _upsert(
    medication: Medication,
    dose_date: date,
    slot: str,
    is_taken: bool,
    *,
    guardian_id: int | None = None,
    owner_id: int | None = None,
    share_id: int | None = None,
    actor_label: str | None = None,
) -> MedicationDoseLog:
    # save_doses(돌보미 링크는 update_shared_dose)가 약 행을 먼저 잠가 같은 약의 저장은 차례로 온다. 여기서 또 잠그지 않는다:
    # 아직 없는 기록을 FOR UPDATE로 찾으면 MySQL이 빈 구간을 잠가, 다른 처방의 첫 체크와 서로 막힌다(교착 1213 → 500).
    log = await MedicationDoseLog.filter(
        medication_id=medication.id,
        dose_date=dose_date,
        slot=slot,
    ).first()

    # 같은 약 행을 잠근 트랜잭션 안에서 현재 작성자를 확인한다.
    if log is not None and log.is_taken and not is_taken and guardian_id is not None:
        ensure_can_change_record(log, guardian_id, owner_id)

    if log is not None and log.is_taken == is_taken:
        return log

    values = {
        "is_taken": is_taken,
        "checked_by_guardian_id": guardian_id,
        "checked_by_share_id": share_id,
        "checked_by_label": actor_label,
    }

    if log is None:
        return await MedicationDoseLog.create(
            medication_id=medication.id,
            dose_date=dose_date,
            slot=slot,
            **values,
        )

    log.update_from_dict(values)
    await log.save()
    return log


async def _families_to_check(
    data: DoseCheckRequest, checked: list[tuple[Medication, DoseCheckItem]]
) -> dict[int, frozenset[str]]:
    """겹치는지 볼 약 번호 → 해열 성분 계열. 볼 것이 없으면 빈 dict (해열 성분이 없는 약은 뺀다)."""
    if not data.check_overlap or data.dose_date != datetime.now(tz=config.TIMEZONE).date():
        return {}
    targets = {medication.id: medication for medication, item in checked if item.is_taken}
    found = {id_: await run_in_threadpool(prescription_families, m) for id_, m in targets.items()}
    return {id_: families for id_, families in found.items() if families}


async def _check_overlap(
    prescription: Prescription,
    data: DoseCheckRequest,
    checked: list[tuple[Medication, DoseCheckItem]],
    families: dict[int, frozenset[str]],
) -> None:
    """이번에 새로 '먹였어요'가 되는 약만 본다. 이미 먹임인 약을 다시 보낸 것은 묻지 않는다."""
    taken = {
        (log.medication_id, log.slot)  # type: ignore[attr-defined]
        for log in await MedicationDoseLog.filter(
            medication_id__in=list(families), dose_date=data.dose_date, is_taken=True
        )
    }
    target: frozenset[str] = frozenset().union(
        *(families.get(m.id, frozenset()) for m, item in checked if item.is_taken and (m.id, item.slot) not in taken)
    )
    await check_warnings(
        prescription.child_id,  # type: ignore[attr-defined]
        target,
        data.confirm_overlap,
        include_scheduled=False,
    )


async def save_doses(
    prescription: Prescription,
    data: DoseCheckRequest,
    *,
    guardian_id: int | None = None,
    share_id: int | None = None,
    actor_label: str | None = None,
) -> list[DoseLogResponse]:
    """그날 먹인 약을 체크하거나 취소한다. 확정 전 처방은 409, 잘못된 약·때·날짜는 422(아무것도 저장하지 않음).

    check_overlap이면 오늘 새로 먹인 약의 해열 성분이 최근 24시간의 필요시 약·집 약 기록과 겹치는지 보고 409로 되묻는다.
    지난 날짜를 나중에 체크하는 것은 지금 먹이는 것이 아니라 묻지 않는다.
    """
    if prescription.status not in ALARM_STATUSES:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=NOT_CONFIRMED_MESSAGE)
    if not data.items:
        raise _unprocessable(EMPTY_ITEMS_MESSAGE)
    if data.dose_date > datetime.now(tz=config.TIMEZONE).date():
        raise _unprocessable(FUTURE_DATE_MESSAGE)
    medications = {m.id: m for m in await Medication.filter(prescription_id=prescription.id)}
    start = course_start(prescription)
    checked = [
        (_validate_item(medications.get(item.medication_id), item.slot, data.dose_date, start), item)
        for item in data.items
    ]
    owner_id = (await Child.get(id=prescription.child_id)).guardian_id if guardian_id is not None else None
    families = await _families_to_check(data, checked)
    for attempt in range(2):
        try:
            async with in_transaction():
                if families:
                    # 필요시 약·집 약 기록과 같은 순서(아이 → 약)로 잠가, 동시에 남긴 기록도 서로 보게 한다.
                    await Child.filter(id=prescription.child_id).select_for_update().get()  # type: ignore[attr-defined]
                # 같은 약의 동시 체크를 순서대로 처리한다.
                # 아직 복약 기록이 없는 경우에도 약 행을 잠근다.
                medication_ids = sorted({medication.id for medication, _ in checked})
                for medication_id in medication_ids:
                    await Medication.filter(id=medication_id).select_for_update().get()

                if families:
                    await _check_overlap(prescription, data, checked, families)

                saved = [
                    (
                        await _upsert(
                            medication,
                            data.dose_date,
                            item.slot,
                            item.is_taken,
                            guardian_id=guardian_id,
                            owner_id=owner_id,
                            share_id=share_id,
                            actor_label=actor_label,
                        ),
                        medication,
                    )
                    for medication, item in checked
                ]
        except IntegrityError:
            # 동시 저장 충돌 시 다시 조회하고 기존 완료 기록을 유지한다.
            if attempt:
                raise
            continue
        names = await checker_names(prescription.child_id, [log for log, _ in saved])  # type: ignore[attr-defined]
        return [_to_response(log, medication, names, guardian_id, owner_id) for log, medication in saved]
    return []
