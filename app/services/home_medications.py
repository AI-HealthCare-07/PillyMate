"""집에서 함께 먹이는 약 — 보호자가 적고, 함께 먹는 약 확인(medication_interactions)에 넣는다.

주보호자와 함께 돌보는 보호자 모두 적고 고칠 수 있다(필요시 약 기록과 같음). 집에서 약을 먹이는 사람이 적는다.
처방 올리기와 같은 동의 조건을 마쳐야 적는다(건강정보 동의·법정대리인 확인·만 14세 이상 본인 동의). 철회하면 지운다(child_consents).
"""

from __future__ import annotations

from datetime import date, datetime

from fastapi import HTTPException, status
from starlette.concurrency import run_in_threadpool
from tortoise.transactions import in_transaction

from app.core import config
from app.dtos.home_medications import (
    HomeMedicationCreateRequest,
    HomeMedicationResponse,
    HomeMedicationTip,
    HomeMedicationTipsResponse,
    HomeMedicationUpdateRequest,
)
from app.models.children import Child
from app.models.guardians import Guardian
from app.models.home_medication_dose_logs import HomeMedicationDoseLog
from app.models.home_medications import HomeMedication
from app.services.antipyretic_ingredients import home_ingredients
from app.services.child_consents import ensure_can_save_home_medication
from app.services.guide.generator import age_months_on
from app.services.home_medication_tips import home_medication_tips

NOT_FOUND_MESSAGE = "집에서 쓰는 약을 찾을 수 없어요."
FUTURE_START_MESSAGE = "사용하기 시작한 날은 오늘이나 그 전이어야 해요."
END_BEFORE_START_MESSAGE = "그만 먹인 날은 시작한 날과 같거나 그 뒤여야 해요."


def kst_today() -> date:
    return datetime.now(tz=config.TIMEZONE).date()


def is_active(row: HomeMedication, today: date) -> bool:
    return row.started_on <= today and (row.ended_on is None or today <= row.ended_on)


def to_response(row: HomeMedication, today: date) -> HomeMedicationResponse:
    info = home_ingredients(row.name, row.item_seq)
    return HomeMedicationResponse(
        home_medication_id=row.id,
        name=row.name,
        item_seq=row.item_seq,
        started_on=row.started_on,
        ended_on=row.ended_on,
        active=is_active(row, today),
        ingredient_known=info.ingredient_known,
        external=info.external,
    )


async def active_home_medications(child_id: int, today: date) -> list[HomeMedication]:
    rows = await HomeMedication.filter(child_id=child_id, started_on__lte=today).order_by("id")
    return [r for r in rows if is_active(r, today)]


async def list_home_medications(child: Child) -> list[HomeMedicationResponse]:
    """먹이는 중인 약 먼저, 그다음 그만 먹인 약(최근 것 먼저)."""
    today = kst_today()
    rows = await HomeMedication.filter(child_id=child.id).order_by("-started_on", "-id")
    out = await run_in_threadpool(lambda: [to_response(r, today) for r in rows])
    return sorted(out, key=lambda r: not r.active)


async def list_home_medication_tips(child: Child) -> list[HomeMedicationTipsResponse]:
    """오늘 쓰는 중인 집 약의 주의점. 저장하지 않고 열 때마다 만들어, 가이드를 만든 뒤 적은 약도 바로 보인다."""
    today = kst_today()
    age_months = age_months_on(child.birth_date, today) if child.birth_date else None
    out = []
    for row in await active_home_medications(child.id, today):
        found = await run_in_threadpool(home_medication_tips, row.name, row.item_seq, age_months)
        out.append(
            HomeMedicationTipsResponse(
                home_medication_id=row.id,
                name=row.name,
                tips=[
                    HomeMedicationTip(text=t.text, source_title=t.source_title, source_url=t.source_url)
                    for t in found.tips
                ],
                has_ingredient_tips=found.has_ingredient_tips,
            )
        )
    return out


async def create_home_medication(
    child: Child, data: HomeMedicationCreateRequest, guardian: Guardian
) -> HomeMedicationResponse:
    """동의 절차가 끝나지 않았으면 403, 시작일이 오늘보다 뒤면 422."""
    await ensure_can_save_home_medication(child)
    today = kst_today()
    started = data.started_on or today
    if started > today:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=FUTURE_START_MESSAGE)
    row = await HomeMedication.create(
        child_id=child.id,
        name=data.name,
        item_seq=data.item_seq,
        started_on=started,
        created_by_guardian_id=guardian.id,
    )
    return await run_in_threadpool(to_response, row, today)


async def home_medication_or_404(child: Child, home_medication_id: int) -> HomeMedication:
    row = await HomeMedication.get_or_none(id=home_medication_id, child_id=child.id)
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=NOT_FOUND_MESSAGE)
    return row


async def update_home_medication(
    child: Child, home_medication_id: int, data: HomeMedicationUpdateRequest
) -> HomeMedicationResponse:
    # 두 보호자가 시작일과 종료일을 따로 고쳐도 먼저 저장한 날짜와 비교한다.
    async with in_transaction():
        await Child.filter(id=child.id).select_for_update().get()
        row = await home_medication_or_404(child, home_medication_id)
        if data.name is not None or data.started_on is not None:
            await ensure_can_save_home_medication(child)

        today = kst_today()
        if data.started_on is not None and data.started_on > today:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=FUTURE_START_MESSAGE)
        changes = data.model_dump(exclude_unset=True)
        if data.name is not None:
            changes["item_seq"] = data.item_seq
        row.update_from_dict(changes)
        if row.ended_on is not None and row.ended_on < row.started_on:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=END_BEFORE_START_MESSAGE)
        await row.save(update_fields=[*changes, "updated_at"])
    return await run_in_threadpool(to_response, row, today)


async def delete_home_medication(child: Child, home_medication_id: int) -> None:
    async with in_transaction():
        await Child.filter(id=child.id).select_for_update().get()
        row = await home_medication_or_404(child, home_medication_id)
        if await HomeMedicationDoseLog.filter(home_medication_id=row.id).exists():
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "HOME_MEDICATION_HAS_DOSES",
                    "message": "먹인 기록이 있는 약은 지울 수 없어요. '오늘까지 썼어요'를 눌러 주세요.",
                },
            )
        await row.delete()
