"""필요시 약(필요할 때 먹는 약) 복용 기록 — MEDICATION_AS_NEEDED_LOG.

먹일 때마다 한 줄씩 쌓고, 잘못 누른 기록은 지운다.
하루 최대 횟수·간격에 걸려도 저장을 막지 않는다(실제로 먹인 기록을 남기지 못하면 기록이 틀어지기 때문).
대신 check_limits로 저장하면 한 번 되묻는다(409). 두 보호자가 서로의 기록을 보기 전에 눌러도
뒤에 누른 사람이 경고를 받게 아이 행을 잠그고 확인한다.
"""

from datetime import date, datetime, time, timedelta

from fastapi import HTTPException, status
from starlette.concurrency import run_in_threadpool
from tortoise.transactions import in_transaction

from app.core import config
from app.dependencies.ownership import get_shared_child_or_404
from app.dtos.medication_as_needed import AsNeededDoseRequest, AsNeededDoseResponse
from app.models.children import Child
from app.models.guardians import Guardian
from app.models.guides import Guide
from app.models.medication_as_needed_logs import MedicationAsNeededLog
from app.models.medications import Medication
from app.models.prescriptions import Prescription
from app.services.antipyretic_ingredients import prescription_families
from app.services.dose_checkers import can_change_record, checker_label, checker_names, ensure_can_change_record
from app.services.guide.merge import interval_range_text
from app.services.medication_alarms import ALARM_STATUSES
from app.services.medication_doses import NOT_CONFIRMED_MESSAGE, UNKNOWN_MEDICATION_MESSAGE
from app.services.same_ingredient_warning import check_warnings

NOT_AS_NEEDED_MESSAGE = "필요할 때 먹는 약만 이렇게 기록할 수 있어요: {name}"
LOG_NOT_FOUND_MESSAGE = "복용 기록을 찾을 수 없어요."
MAX_COUNT_MESSAGE = "오늘 처방의 하루 최대 횟수({count}번)만큼 이미 기록했어요."
INTERVAL_MESSAGE = "마지막 기록에서 {elapsed} 지났어요. 처방 간격은 {interval}이에요."


def _to_response(
    log: MedicationAsNeededLog, medication: Medication, names: dict[int, str], guardian_id: int, owner_id: int
) -> AsNeededDoseResponse:
    return AsNeededDoseResponse(
        log_id=log.id,
        prescription_id=medication.prescription_id,  # type: ignore[attr-defined]
        medication_id=medication.id,
        medication_name=medication.name,
        taken_at=log.taken_at,
        checked_by_label=checker_label(log, names),
        can_delete=can_change_record(log, guardian_id, owner_id),
    )


def _day_start(day: date) -> datetime:
    return datetime.combine(day, time.min, tzinfo=config.TIMEZONE)


async def list_child_as_needed(
    child: Child, date_from: date | None, date_to: date | None, guardian_id: int
) -> list[AsNeededDoseResponse]:
    """아이의 필요시 약 복용 기록. 날짜(한국 날짜, 양 끝 포함)를 주면 그 안만, 먹인 시각 순서."""
    query = MedicationAsNeededLog.filter(medication__prescription__child_id=child.id)
    if date_from:
        query = query.filter(taken_at__gte=_day_start(date_from))
    if date_to:
        query = query.filter(taken_at__lt=_day_start(date_to + timedelta(days=1)))
    logs = await query.order_by("taken_at", "id").prefetch_related("medication")
    names = await checker_names(child.id, logs)
    return [_to_response(log, log.medication, names, guardian_id, child.guardian_id) for log in logs]


def _name_key(name: str | None) -> str:
    """약 이름 비교용 — 괄호·슬래시 뒤 포장 표기와 띄어쓰기를 뺀다 (화면 records.jsx medKey와 같게)."""
    return "".join(str(name or "").split("(")[0].split("/")[0].split())


def _elapsed_text(minutes: int) -> str:
    hours, rest = divmod(minutes, 60)
    if not hours:
        return f"{rest}분"
    return f"{hours}시간 {rest}분" if rest else f"{hours}시간"


async def _min_interval(medication: Medication) -> tuple[int, str] | None:
    """(최소 간격 시간, 보여 줄 말). 처방 용법의 '4~6시간'이면 앞 값, 아니면 가이드의 min_interval_hours.

    화면의 사전 안내(records.jsx asNeededMedsOf)와 같은 순서다. 둘 다 없으면 None(간격은 확인하지 않는다).
    """
    if found := interval_range_text(medication.usage):
        return int(found.split("~")[0]), f"{found}시간"
    guide = await Guide.get_or_none(prescription_id=medication.prescription_id)  # type: ignore[attr-defined]
    detail = (guide.guide_content or {}).get("detail") if guide else None
    for item in (detail or {}).get("medications") or []:
        schedule = item.get("schedule") or {}
        hours = schedule.get("min_interval_hours")
        if schedule.get("type") == "as_needed" and hours and _name_key(item.get("name")) == _name_key(medication.name):
            return int(hours), f"{int(hours)}시간"
    return None


async def _limit_warning(medication: Medication, child_id: int) -> dict | None:
    """하루 최대 횟수나 최소 간격에 걸리면 사유와 마지막 기록을 돌려준다."""
    logs = MedicationAsNeededLog.filter(medication_id=medication.id)
    last = await logs.order_by("-taken_at", "-id").first()
    if last is None:
        return None
    now = datetime.now(tz=config.TIMEZONE)
    reasons = []
    max_count = medication.max_daily_count
    if max_count and await logs.filter(taken_at__gte=_day_start(now.date())).count() >= max_count:
        reasons.append(MAX_COUNT_MESSAGE.format(count=max_count))
    if interval := await _min_interval(medication):  # 마지막 기록은 자정을 넘겨도 본다
        hours, label = interval
        minutes = max(0, int((now - last.taken_at).total_seconds() // 60))
        if minutes < hours * 60:
            reasons.append(INTERVAL_MESSAGE.format(elapsed=_elapsed_text(minutes), interval=label))
    if not reasons:
        return None
    names = await checker_names(child_id, [last])
    return {
        "message": " ".join(reasons),
        "last_log_id": last.id,
        "last_taken_at": last.taken_at.astimezone(config.TIMEZONE).isoformat(timespec="seconds"),
        "last_checked_by_label": checker_label(last, names),
    }


async def record_as_needed(
    prescription: Prescription, data: AsNeededDoseRequest, guardian: Guardian
) -> AsNeededDoseResponse:
    """필요시 약을 지금 먹였다고 남긴다. 확정 전 처방은 409, 이 처방의 필요시 약이 아니면 422.

    check_limits면 하루 최대 횟수·최소 간격과 같은 해열 성분을 확인한다.
    """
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
    child_id = prescription.child_id  # type: ignore[attr-defined]
    target = await run_in_threadpool(prescription_families, medication) if data.check_limits else frozenset()
    async with in_transaction():
        # 잠금을 트랜잭션의 첫 조회로 둔다. 앞사람이 저장을 마친 뒤의 기록을 읽어야 한다.
        child = await Child.filter(id=child_id).select_for_update().get()
        # 처방 삭제는 아이 행을 잠그지 않는다. 약 행도 잠가, 그사이 지워졌으면 500 대신 422로 알린다.
        if await Medication.filter(id=medication.id).select_for_update().get_or_none() is None:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=UNKNOWN_MEDICATION_MESSAGE)
        if data.check_limits:
            limit = await _limit_warning(medication, child_id)
            await check_warnings(
                child_id, target, data.confirm_overlap, limit=limit, confirmed_last_log_id=data.confirmed_last_log_id
            )
        log = await MedicationAsNeededLog.create(
            medication_id=medication.id,
            taken_at=datetime.now(tz=config.TIMEZONE),
            checked_by_guardian_id=guardian.id,
        )
    names = await checker_names(child_id, [log])
    return _to_response(log, medication, names, guardian.id, child.guardian_id)


async def delete_as_needed(log_id: int, guardian: Guardian) -> None:
    """잘못 남긴 기록 지우기. 내 아이이거나 공유받은 아이의 기록만, 아니면 404."""
    log = await MedicationAsNeededLog.get_or_none(id=log_id).prefetch_related("medication__prescription")
    if log is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=LOG_NOT_FOUND_MESSAGE)
    try:
        child = await get_shared_child_or_404(log.medication.prescription.child_id, guardian)
    except HTTPException as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=LOG_NOT_FOUND_MESSAGE) from exc
    ensure_can_change_record(log, guardian.id, child.guardian_id)
    await log.delete()
