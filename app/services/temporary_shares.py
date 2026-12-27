"""복약 돌보미 복약 공유 서비스."""

import asyncio
import hmac
import logging
import secrets
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
from datetime import datetime, timedelta

from fastapi import HTTPException
from tortoise.expressions import Q
from tortoise.transactions import in_transaction

from app.core import config
from app.dtos.temporary_shares import (
    TemporaryShareCreateRequest,
    TemporaryShareCreateResponse,
    TemporarySharePinRequest,
    TemporaryShareSessionResponse,
    TemporaryShareSummary,
)
from app.models.children import Child
from app.models.medications import Medication
from app.models.temporary_shares import TemporaryShare
from app.services.child_shares import hash_pin, hash_token, new_pin
from app.services.medication_alarms import (
    ALARM_STATUSES,
    course_start,
    scheduled_slots,
)
from app.services.same_ingredient_warning import OVERLAP_CODE

logger = logging.getLogger(__name__)

MAX_ACTIVE_LINKS = 5
SHARE_CLEANUP_INTERVAL_SECONDS = 30
OVERLAP_MESSAGE = "최근 24시간에 같은 해열 성분을 먹인 기록이 있어요. 보호자에게 확인해 주세요."


def now():
    return datetime.now(tz=config.TIMEZONE)


def midnight_after(day):
    return datetime.combine(
        day + timedelta(days=1),
        datetime.min.time(),
        tzinfo=config.TIMEZONE,
    )


def effective_expiry(share):
    return min(share.expires_at, midnight_after(share.share_date))


def to_summary(share: TemporaryShare):
    return TemporaryShareSummary(
        share_id=share.id,
        child_id=share.child_id,
        label=share.label,
        share_date=share.share_date,
        created_at=share.created_at,
        expires_at=effective_expiry(share),
        revoked_at=share.revoked_at,
        last_used_at=share.last_used_at,
        pin_locked=share.pin_attempts >= MAX_PIN_ATTEMPTS,
    )


async def validate_share_items(child_id, data):
    items = []
    seen = set()

    for item in data.items:
        key = (item.medication_id, item.slot)
        if key in seen:
            continue

        medication = (
            await Medication.filter(
                id=item.medication_id,
                prescription__child_id=child_id,
            )
            .prefetch_related("prescription")
            .first()
        )

        if medication is None or medication.as_needed:
            raise HTTPException(422, "공유할 수 없는 약이에요.")

        prescription = medication.prescription

        if prescription.status not in ALARM_STATUSES:
            raise HTTPException(422, "확정된 처방만 공유할 수 있어요.")

        start = course_start(prescription)
        end = start + timedelta(days=int(medication.total_days or 0) - 1)

        if not start <= data.share_date <= end:
            raise HTTPException(422, "복용 기간이 아닌 약이에요.")

        if item.slot not in scheduled_slots(medication):
            raise HTTPException(422, "올바르지 않은 복약 시간대예요.")

        items.append(item.model_dump())
        seen.add(key)
    return items


async def create_share(
    child_id: int,
    guardian_id: int,
    data: TemporaryShareCreateRequest,
):
    current = now()

    if data.share_date != current.date():
        raise HTTPException(422, "오늘의 복약 정보만 공유할 수 있어요.")

    label = data.label.strip()
    if not label:
        raise HTTPException(422, "보호자 이름표를 입력해 주세요.")

    async with in_transaction():
        child = (
            await Child.filter(
                id=child_id,
                guardian_id=guardian_id,
            )
            .select_for_update()
            .first()
        )

        if child is None:
            raise HTTPException(404, "아이를 찾을 수 없어요.")

        count = await TemporaryShare.filter(
            child_id=child_id,
            revoked_at__isnull=True,
            expires_at__gt=current,
            share_date=current.date(),
        ).count()

        if count >= MAX_ACTIVE_LINKS:
            raise HTTPException(
                409,
                "공유 링크는 아이당 최대 5개까지 만들 수 있어요.",
            )

        items = await validate_share_items(child_id, data)

        token = secrets.token_urlsafe(32)
        token_digest = hash_token(token)
        pin = new_pin()

        share = await TemporaryShare.create(
            child_id=child_id,
            created_by_id=guardian_id,
            label=label,
            token_hash=token_digest,
            pin_hash=hash_pin(token_digest, pin),
            items=items,
            share_date=data.share_date,
            expires_at=midnight_after(data.share_date),
        )

    base = config.FRONTEND_BASE_URL.rstrip("/")

    return TemporaryShareCreateResponse(
        **to_summary(share).model_dump(),
        share_url=f"{base}/share/temporary#{token}",
        pin=pin,
    )


async def list_shares(child_id: int, guardian_id: int):
    if not await Child.exists(
        id=child_id,
        guardian_id=guardian_id,
    ):
        raise HTTPException(404, "아이를 찾을 수 없어요.")

    current = now()
    shares = await TemporaryShare.filter(
        child_id=child_id,
        revoked_at__isnull=True,
        expires_at__gt=current,
        share_date__gte=current.date(),
    ).order_by("-created_at")

    return [to_summary(share) for share in shares]


async def revoke_share(
    child_id: int,
    guardian_id: int,
    share_id: int,
):
    # 보호자 소유권을 먼저 검사한다. 링크를 지워도 SET_NULL인 복약 기록의 연결만 비워지고,
    # 저장된 복약 여부·시각·checked_by_label은 그대로 남는다.
    if not await Child.exists(id=child_id, guardian_id=guardian_id):
        raise HTTPException(404, "공유 링크를 찾을 수 없어요.")
    deleted = await TemporaryShare.filter(
        id=share_id,
        child_id=child_id,
        revoked_at__isnull=True,
    ).delete()

    if not deleted:
        raise HTTPException(404, "공유 링크를 찾을 수 없어요.")


async def cleanup_ended_shares() -> int:
    """만료·해제된 링크를 보존하지 않는다. 복약 기록은 FK SET_NULL로 유지한다."""
    current = now()
    # effective_expiry = min(expires_at, 공유일 다음 자정). 기존 해제 기록도 정리한다.
    return await TemporaryShare.filter(
        Q(revoked_at__isnull=False) | Q(expires_at__lte=current) | Q(share_date__lt=current.date())
    ).delete()


async def _cleanup_loop() -> None:
    while True:
        try:
            deleted = await cleanup_ended_shares()
            if deleted:
                logger.info("종료된 복약 돌보미 공유 링크 %s건을 정리했어요", deleted)
        except Exception:
            logger.exception("복약 돌보미 공유 링크 정리 실패, 다음 차례에 다시 해요")
        await asyncio.sleep(SHARE_CLEANUP_INTERVAL_SECONDS)


@asynccontextmanager
async def temporary_share_cleanup_lifespan(_app: object) -> AsyncIterator[None]:
    """DB 연결 뒤부터 즉시 정리하고, 실행 중 30초마다 만료 링크를 지운다."""
    task = asyncio.create_task(_cleanup_loop())
    try:
        yield
    finally:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task


MAX_PIN_ATTEMPTS = 5
INVALID_SHARE_MESSAGE = (
    "유효하지 않은 공유 링크예요. 만료되었거나 해제된 링크일 수 있어요. 보호자에게 새 링크를 요청해 주세요."
)
NOT_MY_CHECK_MESSAGE = "다른 분이 먹였다고 남긴 기록은 취소할 수 없어요."


def validate_active_share(share):
    if share is None:
        raise HTTPException(404, INVALID_SHARE_MESSAGE)

    if share.revoked_at is not None or effective_expiry(share) <= now():
        raise HTTPException(410, "만료되거나 해제된 공유 링크예요.")


async def authenticate_pin(data: TemporarySharePinRequest):
    failed = False

    async with in_transaction():
        share = (
            await TemporaryShare.filter(
                token_hash=hash_token(data.token),
            )
            .select_for_update()
            .first()
        )

        validate_active_share(share)

        if share.pin_attempts >= MAX_PIN_ATTEMPTS:
            raise HTTPException(429, "PIN 인증이 잠겼어요. 보호자에게 새 링크를 요청해 주세요.")

        if share.pin_used_at is not None:
            raise HTTPException(
                409, "이미 사용된 PIN이에요. 기존 브라우저에서 접속하거나 보호자에게 새 링크를 요청해 주세요."
            )

        expected = hash_pin(share.token_hash, data.pin)

        if not hmac.compare_digest(expected, share.pin_hash):
            share.pin_attempts += 1
            await share.save(update_fields=["pin_attempts"])
            failed = True
        else:
            session_token = secrets.token_urlsafe(32)
            share.session_token_hash = hash_token(session_token)
            share.pin_used_at = now()
            share.last_used_at = now()
            await share.save(
                update_fields=[
                    "session_token_hash",
                    "pin_used_at",
                    "last_used_at",
                ]
            )

    if failed:
        remaining = MAX_PIN_ATTEMPTS - share.pin_attempts
        if remaining <= 0:
            raise HTTPException(
                429,
                "PIN 인증이 잠겼어요. 보호자에게 새 링크를 요청해 주세요.",
            )
        raise HTTPException(
            401,
            f"PIN 번호가 올바르지 않아요. 남은 인증 횟수: {remaining}회",
        )

    return TemporaryShareSessionResponse(
        share_id=share.id,
        session_token=session_token,
        expires_at=effective_expiry(share),
    )


async def resume_share(token: str, cookies):
    share = await TemporaryShare.filter(
        token_hash=hash_token(token),
    ).first()

    validate_active_share(share)

    if share.pin_used_at is None:
        if share.pin_attempts >= MAX_PIN_ATTEMPTS:
            raise HTTPException(429, "PIN 인증이 잠겼어요. 보호자에게 새 링크를 요청해 주세요.")
        return {"authenticated": False}

    session_token = cookies.get(f"temporary_share_session_{share.id}")

    if (
        not session_token
        or not share.session_token_hash
        or not hmac.compare_digest(hash_token(session_token), share.session_token_hash)
    ):
        raise HTTPException(
            409,
            "이미 인증된 링크예요. 기존 브라우저를 이용하거나 보호자에게 새 링크를 요청해 주세요.",
        )

    return {
        "authenticated": True,
        "share_id": share.id,
        "expires_at": effective_expiry(share),
    }


def _without_shared_names(error: HTTPException) -> HTTPException:
    """같은 성분 경고에서 약 이름·먹인 사람·시각을 뺀다. 돌보미에게 공유하지 않은 약일 수 있다."""
    detail = error.detail
    if not isinstance(detail, dict) or detail.get("code") != OVERLAP_CODE:
        return error
    return HTTPException(
        error.status_code,
        {"message": OVERLAP_MESSAGE, "code": OVERLAP_CODE, "confirm_overlap": detail["confirm_overlap"]},
    )


async def update_shared_dose(data):
    from app.dtos.medication_doses import DoseCheckRequest
    from app.services.medication_doses import save_doses

    # 겹치는지 볼 때는 보호자 저장과 같은 순서(아이 → 약)로 잠근다. 순서가 다르면 동시에 저장할 때 서로 기다리다 실패한다.
    # 아이 번호는 트랜잭션 밖에서 읽는다: 안에서 잠그지 않고 읽으면 그 뒤로 옛 기록이 보인다.
    shared = await TemporaryShare.filter(id=data.share_id).first() if data.check_overlap and data.is_taken else None

    async with in_transaction():
        if shared:
            await Child.filter(id=shared.child_id).select_for_update().first()  # type: ignore[attr-defined]
        share = (
            await TemporaryShare.filter(
                id=data.share_id,
            )
            .select_for_update()
            .first()
        )

        validate_active_share(share)

        # 다른 읽기보다 먼저 약 행을 잠가, 보호자가 방금 저장한 기록을 보게 한다.
        # 먼저 읽으면 MySQL이 그때의 옛 기록을 계속 보여 줘서 500이 나거나 보호자 기록을 덮어쓴다.
        await Medication.filter(id=data.medication_id).select_for_update().first()

        if not share.session_token_hash or not hmac.compare_digest(
            share.session_token_hash, hash_token(data.session_token)
        ):
            raise HTTPException(404, INVALID_SHARE_MESSAGE)

        if share.share_date != now().date():
            raise HTTPException(410, "오늘의 복약 공유 링크를 다시 받아 주세요.")

        allowed = any(item["medication_id"] == data.medication_id and item["slot"] == data.slot for item in share.items)

        if not allowed:
            raise HTTPException(403, "공유되지 않은 복약 항목이에요.")

        medication = (
            await Medication.filter(
                id=data.medication_id,
                prescription__child_id=share.child_id,
                as_needed=False,
            )
            .prefetch_related("prescription")
            .first()
        )

        if medication is None:
            raise HTTPException(404, "약을 찾을 수 없어요.")

        # 돌보미는 자기가 먹였다고 남긴 기록만 취소할 수 있다. 보호자나 다른 링크가 남긴 기록은 그대로 둔다.
        if not data.is_taken:
            from app.models.medication_dose_logs import MedicationDoseLog

            log = await MedicationDoseLog.filter(
                medication_id=medication.id,
                dose_date=share.share_date,
                slot=data.slot,
            ).first()
            if log and log.is_taken and log.checked_by_share_id != share.id:  # type: ignore[attr-defined]
                raise HTTPException(403, NOT_MY_CHECK_MESSAGE)

        request = DoseCheckRequest(
            dose_date=share.share_date,
            items=[
                {
                    "medication_id": data.medication_id,
                    "slot": data.slot,
                    "is_taken": data.is_taken,
                }
            ],
            check_overlap=data.check_overlap,
            confirm_overlap=data.confirm_overlap,
        )

        try:
            result = await save_doses(
                medication.prescription,
                request,
                share_id=share.id,
                actor_label=share.label,
            )
        except HTTPException as error:
            raise _without_shared_names(error) from error

        share.last_used_at = now()
        await share.save(update_fields=["last_used_at"])

        return result


async def get_shared_detail(session_token: str, share_id: int):
    from app.dtos.temporary_shares import (
        TemporaryShareDetailResponse,
        TemporaryShareMedicationResponse,
    )
    from app.models.medication_dose_logs import MedicationDoseLog
    from app.services.prescription_query import efficacies_of
    from app.services.prescriptions import to_efficacy_response

    share = await TemporaryShare.filter(id=share_id).first()
    validate_active_share(share)
    if not share.session_token_hash or not hmac.compare_digest(share.session_token_hash, hash_token(session_token)):
        raise HTTPException(404, INVALID_SHARE_MESSAGE)

    validate_active_share(share)

    if share.share_date != now().date():
        raise HTTPException(410, "오늘의 복약 공유 링크를 다시 받아 주세요.")

    rows: list[tuple[Medication, dict]] = []

    for item in share.items:
        medication = (
            await Medication.filter(
                id=item["medication_id"],
                prescription__child_id=share.child_id,
                as_needed=False,
            )
            .prefetch_related("prescription")
            .first()
        )

        if medication is None:
            continue

        prescription = medication.prescription
        start = course_start(prescription)
        end = start + timedelta(days=int(medication.total_days or 0) - 1)

        if (
            prescription.status not in ALARM_STATUSES
            or not start <= share.share_date <= end
            or item["slot"] not in scheduled_slots(medication)
        ):
            continue

        log = await MedicationDoseLog.filter(
            medication_id=medication.id,
            dose_date=share.share_date,
            slot=item["slot"],
        ).first()

        actor = None

        if log and log.is_taken:
            actor = log.checked_by_label
            if not actor and log.checked_by_guardian_id:
                actor = "보호자"

        rows.append(
            (
                medication,
                dict(
                    medication_id=medication.id,
                    prescription_id=medication.prescription_id,
                    medication_name=medication.name,
                    dose_per_time=medication.dose_per_time,
                    unit=medication.unit,
                    dosage_form=medication.dosage_form,
                    route=medication.route,
                    slot=item["slot"],
                    is_taken=log.is_taken if log else False,
                    checked_at=log.checked_at if log and log.is_taken else None,
                    checked_by_label=actor,
                    checked_by_me=bool(log and log.is_taken and log.checked_by_share_id == share.id),  # type: ignore[attr-defined]
                ),
            )
        )

    # 약효 딱지는 홈(6번 상세)과 같은 순서(약봉투 인쇄 → 내부 CSV → 식약처 API)로, 같은 약은 한 번만 찾는다
    medications = list({medication.id: medication for medication, _ in rows}.values())
    efficacies = await efficacies_of(medications)
    items = [
        TemporaryShareMedicationResponse(**values, efficacy=to_efficacy_response(efficacies.get(medication.id)))
        for medication, values in rows
    ]

    return TemporaryShareDetailResponse(
        child_name="아이",
        label=share.label,
        share_date=share.share_date,
        expires_at=effective_expiry(share),
        items=items,
    )
