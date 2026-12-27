"""최근 24시간에 같은 계열의 해열 성분을 먹였는지 세 가지 기록에서 함께 본다."""

from datetime import datetime, timedelta

from fastapi import HTTPException, status
from starlette.concurrency import run_in_threadpool

from app.core import config
from app.models.home_medication_dose_logs import HomeMedicationDoseLog
from app.models.medication_as_needed_logs import MedicationAsNeededLog
from app.models.medication_dose_logs import MedicationDoseLog
from app.services.antipyretic_ingredients import home_ingredients, prescription_families
from app.services.dose_checkers import DoseLog, checker_label, checker_names

LOOKBACK = timedelta(hours=24)
OVERLAP_CODE = "SAME_INGREDIENT"
LIMIT_CODE = "AS_NEEDED_LIMIT"  # 횟수·간격만 걸린 경우. 같은 409인 '확정 전 처방'과 구분한다


def _matches(logs: list[DoseLog], target: frozenset[str], names: dict[int, str]) -> list[tuple[str, dict]]:
    matches = []
    for log in logs:
        if isinstance(log, HomeMedicationDoseLog):
            med = log.home_medication
            families = home_ingredients(med.name, med.item_seq).families
        else:
            med = log.medication
            families = prescription_families(med)
        if not (common := target & families):
            continue
        slot = dose_date = None
        if isinstance(log, MedicationDoseLog):
            # 체크 기록은 취소했다가 다시 체크해도 같은 행이라, 체크한 시각까지 봐야 새 기록을 알 수 있다.
            source, key, taken_at = "scheduled", f"d{log.id}-{int(log.checked_at.timestamp())}", log.checked_at
            slot, dose_date = log.slot, log.dose_date.isoformat()
        elif isinstance(log, HomeMedicationDoseLog):
            source, key, taken_at = "home", f"h{log.id}", log.taken_at
        else:
            source, key, taken_at = "prescription", f"n{log.id}", log.taken_at
        item = {
            "source": source,
            "name": med.name,
            "ingredients": sorted(common),
            "taken_at": taken_at.astimezone(config.TIMEZONE).isoformat(timespec="seconds"),
            "checked_by_label": checker_label(log, names),
            "slot": slot,
            "dose_date": dose_date,
        }
        matches.append((taken_at, key, item))
    matches.sort(key=lambda row: row[0], reverse=True)
    return [(key, item) for _, key, item in matches]


async def _recent_matches(
    child_id: int, target: frozenset[str], *, include_scheduled: bool = True
) -> list[tuple[str, dict]]:
    if not target:
        return []
    since = datetime.now(tz=config.TIMEZONE) - LOOKBACK
    needed = await MedicationAsNeededLog.filter(
        medication__prescription__child_id=child_id, taken_at__gte=since
    ).prefetch_related("medication")
    home = await HomeMedicationDoseLog.filter(home_medication__child_id=child_id, taken_at__gte=since).prefetch_related(
        "home_medication"
    )
    scheduled = []
    if include_scheduled:
        # 며칠 전 것을 오늘 몰아서 체크한 기록은 빼고, 체크한 시각을 보여 준다.
        scheduled = await MedicationDoseLog.filter(
            medication__prescription__child_id=child_id,
            is_taken=True,
            checked_at__gte=since,
            dose_date__gte=since.date(),
        ).prefetch_related("medication")
    logs: list[DoseLog] = [*needed, *home, *scheduled]
    names = await checker_names(child_id, logs)
    return await run_in_threadpool(_matches, logs, target, names)


async def unchecked_home_names(child_id: int) -> list[str]:
    """최근 24시간에 먹인 집 약 중 허가 품목을 못 찾아 겹치는지 알 수 없는 약. 바르는 약은 빼고 최근 것부터."""
    since = datetime.now(tz=config.TIMEZONE) - LOOKBACK
    logs = (
        await HomeMedicationDoseLog.filter(home_medication__child_id=child_id, taken_at__gte=since)
        .order_by("-taken_at", "-id")
        .prefetch_related("home_medication")
    )
    meds = [(log.home_medication.name, log.home_medication.item_seq) for log in logs]

    def unknown() -> list[str]:
        infos = [(name, home_ingredients(name, item_seq)) for name, item_seq in meds]
        return list(dict.fromkeys(name for name, info in infos if not (info.ingredient_known or info.external)))

    return await run_in_threadpool(unknown)


async def check_warnings(
    child_id: int,
    target: frozenset[str],
    confirm_overlap: str | None,
    *,
    limit: dict | None = None,
    confirmed_last_log_id: int | None = None,
    include_scheduled: bool = True,
) -> None:
    """두 경고를 따로 확인하고, 새로 보여 줄 것이 하나라도 있으면 함께 돌려준다.

    include_scheduled=False: 예정 복용 기록은 빼고 필요시 약·집 약만 본다. 예정 약끼리도 물으면 매일 떠서 번거롭다.
    """
    matches = await _recent_matches(child_id, target, include_scheduled=include_scheduled)
    keys = [key for key, _ in matches]
    seen = set((confirm_overlap or "").split("."))
    if set(keys) <= seen and (not limit or limit["last_log_id"] == confirmed_last_log_id):
        return
    raise HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail={
            "message": "",
            **(limit or {}),
            "code": OVERLAP_CODE if matches else LIMIT_CODE,
            "overlaps": [item for _, item in matches],
            "confirm_overlap": ".".join(keys),
        },
    )
