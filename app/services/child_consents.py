"""자녀 동의 (개인정보 보호법 제22조·제22조의2·제23조·제37조).

기록
- 아이를 등록하면 보호자 동의 3항목(GUARDIAN·PERSONAL·HEALTH)을 항목마다 한 줄씩 남긴다.
  건강정보(민감정보) 동의는 다른 동의와 따로 받아야 하므로(제23조 제1항 제1호) 따로 기록한다.
- 철회(제37조)는 줄을 지우지 않고 withdrawn_at을 채운다. 철회하면 건강정보를 지체 없이 파기한다.

만 14세 이상 아이 (법정대리인 동의는 만 14세 미만에만 적용 — 제22조의2)
- 아이 본인의 개인정보·건강정보 동의가 필요하다. 보호자가 1회용 링크를 만들어 아이에게 주거나,
  같은 기기에서 아이가 직접 링크를 열어 동의한다(문자 발송 없이 — 비용이 들지 않게).
- 처음 등록할 때 이미 만 14세 이상이면 아이가 동의할 때까지 새 처방을 올릴 수 없다.
- 등록한 뒤 만 14세가 된 아이는 만 14세 생일부터 GRACE_DAYS일 동안은 그대로 쓸 수 있다
  (약을 먹이는 중에 갑자기 막히지 않게). 그 뒤에도 동의가 없으면 새 처방 올리기만 막고 기존 기록은 그대로 보여 준다.
- 동의 기록을 만들기 전에 등록한 아이(마이그레이션 13이 PRE_CONSENT_VERSION으로 채운 아이)는 만 14세 안내를 본 적이 없다.
  그래서 이미 만 14세 이상이어도 막지 않고, 만 14세 알림을 보낸 날부터 GRACE_DAYS일을 준다(알림 전에는 오늘부터).
- 만 14세가 되면 주보호자에게 한 번 푸시로 알린다(notify_turned_fourteen, 복약 알림 스케줄러가 10분마다 부름).
- 보호자가 건강정보 동의를 철회하면 아이 본인 동의(CHILD)도 함께 철회되고, 아직 쓰지 않은 아이 동의 링크도 만료된다.
- 철회한 동안에는 알레르기·특이사항을 새로 저장할 수 없다(update_child가 ensure_health_agreed로 막는다).

현재 한계: 아이 동의 링크를 보호자 기기에서 열어도 되게 해서, 실제로 아이가 눌렀는지는 확인하지 않는다
(subject=CHILD는 '아이 동의 링크로 동의함'이라는 뜻). 법정대리인 확인 수단과 함께 팀에서 정한다.

참고: 개인정보위 「아동·청소년 개인정보 보호 안내서」(2024.12.) 2-1 법정대리인 동의·확인(의무), 2-2 알기 쉬운 고지,
4-2 불필요해지면 지체 없이 파기(동의 기록은 법정대리인 동의 입증용으로 아이 정보를 지울 때까지 둔다), 5-1 권리 행사 안내.
법정대리인 동의 '확인' 방법(시행령 제17조의2 — 문자·본인인증 등)은 비용 문제로 아직 넣지 않았다.

토큰은 부보호자 초대(child_shares)와 같은 원칙: 256비트 무작위, DB에는 SHA-256만, 링크는 '#' 뒤에 두고 API는 본문으로 받는다.
"""

import logging
import secrets
from datetime import date, datetime, timedelta

from dateutil.relativedelta import relativedelta
from fastapi import HTTPException, status
from starlette.concurrency import run_in_threadpool
from tortoise.timezone import now
from tortoise.transactions import in_transaction

from app.core import config
from app.core.storage import delete_image
from app.core.validators.guardian_validators import international_age
from app.dtos.child_consents import (
    ChildConsentLinkResponse,
    ChildConsentPreviewResponse,
    ChildConsentsResponse,
    ChildConsentState,
    ConsentRecord,
)
from app.models.child_consents import ChildConsent, ChildConsentLink, ConsentItem, ConsentSubject
from app.models.children import Child
from app.models.guardians import Guardian
from app.models.medication_requests import MedicationRequest
from app.models.prescriptions import Prescription
from app.services.child_shares import hash_token

logger = logging.getLogger(__name__)

CHILD_SELF_CONSENT_AGE = 14  # 개인정보 보호법 제22조의2: 만 14세 미만만 법정대리인 동의
GRACE_DAYS = 30  # 등록 뒤 만 14세가 된 아이: 생일부터 이 기간은 본인 동의 없이도 처방을 올릴 수 있다
LEGACY_VERSION = "legacy"  # 버전을 보내지 않은 예전 화면
PRE_CONSENT_VERSION = "draft-2026-11"  # 마이그레이션 13이 기존 아이에게 채운 동의 버전 (동의 기록 전에 등록)

HEALTH_CONSENT_REQUIRED_MESSAGE = "건강정보 처리 동의가 없어 처방을 올릴 수 없어요. 아이 정보에서 다시 동의해 주세요."
HEALTH_FIELDS_LOCKED_MESSAGE = (
    "건강정보 처리 동의가 없어 알레르기·특이사항을 저장할 수 없어요. 아이 정보에서 다시 동의해 주세요."
)
CHILD_CONSENT_REQUIRED_MESSAGE = (
    "만 14세 이상 아이는 본인 동의가 필요해요. 아이 정보에서 '아이 동의 받기'를 눌러 주세요."
)
CHILD_CONSENT_NOT_NEEDED_MESSAGE = "만 14세 미만 아이는 보호자 동의만 있으면 돼요."
CHILD_ALREADY_AGREED_MESSAGE = "아이가 이미 동의했어요."
HEALTH_ALREADY_AGREED_MESSAGE = "이미 건강정보 처리에 동의했어요."
HEALTH_NOT_AGREED_MESSAGE = "철회할 건강정보 동의가 없어요."
LINK_NOT_FOUND_MESSAGE = "동의 링크를 찾을 수 없어요. 주소를 다시 확인해 주세요."
LINK_EXPIRED_MESSAGE = "만료된 동의 링크예요. 보호자에게 새 링크를 요청해 주세요."
LINK_USED_MESSAGE = "이미 동의를 마친 링크예요."
BOTH_ITEMS_REQUIRED_MESSAGE = "개인정보·건강정보 두 항목에 모두 동의해야 PillyMate를 쓸 수 있어요."
AGE14_PUSH_TITLE = "PillyMate 동의 안내"


# ------------------------------------------------------------------ 나이·상태 계산


def today_kst() -> date:
    return datetime.now(tz=config.TIMEZONE).date()


def fourteenth_birthday(birth_date: date) -> date:
    """만 14세가 되는 첫날 (international_age와 같은 기준. 2월 29일생도 맞춘다)."""
    day = birth_date + relativedelta(years=CHILD_SELF_CONSENT_AGE)
    while international_age(birth_date, day) < CHILD_SELF_CONSENT_AGE:
        day += timedelta(days=1)
    return day


def _kst_date(moment: datetime) -> date:
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=config.TIMEZONE)
    return moment.astimezone(config.TIMEZONE).date()


def _registered_before_consent_records(consents: list[ChildConsent]) -> bool:
    return any(c.subject == ConsentSubject.GUARDIAN and c.version == PRE_CONSENT_VERSION for c in consents)


def _grace_start(child: Child, consents: list[ChildConsent], today: date) -> date | None:
    """유예(GRACE_DAYS)를 세기 시작하는 날. 처음부터 만 14세 이상으로 등록한 아이는 유예가 없다(None)."""
    birthday = fourteenth_birthday(child.birth_date)
    if _registered_before_consent_records(consents):
        notified = _kst_date(child.age14_notified_at) if child.age14_notified_at else today
        return max(birthday, notified)
    if _kst_date(child.created_at) < birthday:  # 등록한 뒤에 만 14세가 됨
        return birthday
    return None


def state_of(child: Child, consents: list[ChildConsent], today: date | None = None) -> ChildConsentState:
    """consents는 이 아이의 동의 줄 전체(철회 포함). 목록 화면은 prefetch한 값을 넘긴다."""
    today = today or today_kst()
    active_health = [c for c in consents if c.item == ConsentItem.HEALTH and c.withdrawn_at is None]
    health_agreed = bool(active_health)
    required = international_age(child.birth_date, today) >= CHILD_SELF_CONSENT_AGE
    child_agreed = any(c.subject == ConsentSubject.CHILD for c in active_health)
    grace_until = None
    if required and not child_agreed:
        start = _grace_start(child, consents, today)
        if start is not None:
            grace_until = start + timedelta(days=GRACE_DAYS)
    can_register = health_agreed and (
        not required or child_agreed or (grace_until is not None and today <= grace_until)
    )
    return ChildConsentState(
        health_agreed=health_agreed,
        child_consent_required=required,
        child_agreed=child_agreed,
        grace_until=grace_until,
        can_register_prescription=can_register,
    )


async def consent_state(child: Child, today: date | None = None) -> ChildConsentState:
    return state_of(child, await ChildConsent.filter(child_id=child.id), today)


async def ensure_can_register_prescription(child: Child) -> None:
    """처방 올리기(5번) 전에 부른다. 기존 처방·가이드·복약 기록 보기는 막지 않는다."""
    state = await consent_state(child)
    if state.can_register_prescription:
        return
    message = HEALTH_CONSENT_REQUIRED_MESSAGE if not state.health_agreed else CHILD_CONSENT_REQUIRED_MESSAGE
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=message)


async def ensure_health_agreed(child: Child) -> None:
    """알레르기·특이사항을 저장하기 전에 부른다. 건강정보 동의를 철회한 동안에는 새로 받지 않는다."""
    if not (await consent_state(child)).health_agreed:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=HEALTH_FIELDS_LOCKED_MESSAGE)


# ------------------------------------------------------------------ 보호자 동의 (등록·철회·다시 동의)


async def record_guardian_consents(child: Child, guardian: Guardian, version: str | None) -> None:
    """아이 등록(3번) 때. 3항목 모두 동의해야 등록되므로 3줄을 남긴다."""
    agreed_at = child.consent_agreed_at
    await ChildConsent.bulk_create(
        [
            ChildConsent(
                child_id=child.id,
                item=item,
                subject=ConsentSubject.GUARDIAN,
                guardian_id=guardian.id,
                version=version or LEGACY_VERSION,
                agreed_at=agreed_at,
            )
            for item in ConsentItem
        ]
    )


async def list_consents(child: Child) -> ChildConsentsResponse:
    consents = await ChildConsent.filter(child_id=child.id).order_by("id")
    return ChildConsentsResponse(
        state=state_of(child, consents),
        records=[
            ConsentRecord(
                item=c.item.value,
                subject=c.subject.value,
                version=c.version,
                agreed_at=c.agreed_at,
                withdrawn_at=c.withdrawn_at,
            )
            for c in consents
        ],
    )


async def withdraw_health_consent(child: Child) -> ChildConsentState:
    """건강정보 동의 철회 (제37조). child는 주보호자 확인을 마친 내 아이.

    철회하면 건강정보를 지체 없이 파기한다(제37조 제3항): 처방(약·가이드·복약 알림·복약 기록은 CASCADE),
    투약의뢰서, 처방전 원본 사진, 아이의 알레르기·특이사항. 이름·생년월일 등 아이 기본 정보와 부보호자 연결은 남긴다.
    아이 본인 동의(CHILD)도 같이 철회하고, 아직 쓰지 않은 아이 동의 링크는 만료시킨다
    (철회 전에 만든 링크로 아이가 동의해 처리가 다시 시작되지 않게).
    """
    current = now()
    async with in_transaction():
        updated = await ChildConsent.filter(
            child_id=child.id, item=ConsentItem.HEALTH, withdrawn_at__isnull=True
        ).update(withdrawn_at=current)
        if not updated:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=HEALTH_NOT_AGREED_MESSAGE)
        await ChildConsentLink.filter(child_id=child.id, used_at__isnull=True, expires_at__gt=current).update(
            expires_at=current
        )
        image_keys: list[str] = await Prescription.filter(
            child_id=child.id, image_storage_key__isnull=False
        ).values_list("image_storage_key", flat=True)  # type: ignore[assignment]
        await Prescription.filter(child_id=child.id).delete()
        await MedicationRequest.filter(child_id=child.id).delete()
        await Child.filter(id=child.id).update(allergies=None, notes=None)
        child.allergies = None
        child.notes = None
    for key in image_keys:
        try:
            await run_in_threadpool(delete_image, key)
        except Exception as error:  # noqa: BLE001 — 남은 사진은 고아 사진 정리(prescription_image)가 지운다
            logger.warning("동의 철회 후 원본 사진 삭제 실패 (child_id=%s): %s", child.id, type(error).__name__)
    return await consent_state(child)


async def agree_health_again(child: Child, guardian: Guardian, version: str) -> ChildConsentState:
    """철회한 뒤 보호자가 건강정보 처리에 다시 동의한다. 만 14세 이상이면 아이 본인 동의는 따로 필요하다."""
    state = await consent_state(child)
    if state.health_agreed:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=HEALTH_ALREADY_AGREED_MESSAGE)
    await ChildConsent.create(
        child_id=child.id,
        item=ConsentItem.HEALTH,
        subject=ConsentSubject.GUARDIAN,
        guardian_id=guardian.id,
        version=version,
        agreed_at=now(),
    )
    return await consent_state(child)


# ------------------------------------------------------------------ 만 14세 이상 아이 본인 동의 링크


def consent_url(token: str) -> str:
    """'#' 뒤(fragment)는 브라우저가 서버로 보내지 않아 접속 기록에 남지 않는다."""
    return f"{config.FRONTEND_BASE_URL.rstrip('/')}/child-consent#{token}"


async def create_consent_link(child: Child) -> ChildConsentLinkResponse:
    """주보호자가 만든다. 새 링크를 만들면 아직 쓰지 않은 예전 링크는 바로 만료시킨다(링크는 늘 하나)."""
    state = await consent_state(child)
    if not state.child_consent_required:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=CHILD_CONSENT_NOT_NEEDED_MESSAGE)
    if state.child_agreed:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=CHILD_ALREADY_AGREED_MESSAGE)
    token = secrets.token_urlsafe(32)
    current = now()
    async with in_transaction():
        await ChildConsentLink.filter(child_id=child.id, used_at__isnull=True, expires_at__gt=current).update(
            expires_at=current
        )
        link = await ChildConsentLink.create(
            child_id=child.id,
            token_hash=hash_token(token),
            expires_at=current + timedelta(hours=config.CHILD_CONSENT_LINK_EXPIRE_HOURS),
        )
    return ChildConsentLinkResponse(token=token, consent_url=consent_url(token), expires_at=link.expires_at)


def _check_link(link: ChildConsentLink | None) -> ChildConsentLink:
    if link is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=LINK_NOT_FOUND_MESSAGE)
    if link.used_at is not None:
        raise HTTPException(status_code=status.HTTP_410_GONE, detail=LINK_USED_MESSAGE)
    if link.expires_at <= now():
        raise HTTPException(status_code=status.HTTP_410_GONE, detail=LINK_EXPIRED_MESSAGE)
    return link


async def preview_consent_link(token: str) -> ChildConsentPreviewResponse:
    """로그인 없이 연다. 아이 이름과 보호자 이름만 보여 준다(생년월일·건강정보는 내려 주지 않음)."""
    link = _check_link(await ChildConsentLink.filter(token_hash=hash_token(token)).prefetch_related("child").first())
    guardian = await Guardian.get(id=link.child.guardian_id)  # type: ignore[attr-defined]
    return ChildConsentPreviewResponse(
        child_name=link.child.name, guardian_name=guardian.name, expires_at=link.expires_at
    )


async def accept_consent_link(token: str, version: str, personal: bool, health: bool) -> None:
    """아이 본인이 개인정보·건강정보 동의를 따로 체크해 보낸다. 링크는 한 번만 쓸 수 있다."""
    if not (personal and health):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=BOTH_ITEMS_REQUIRED_MESSAGE)
    async with in_transaction():
        link = _check_link(await ChildConsentLink.filter(token_hash=hash_token(token)).select_for_update().first())
        agreed_at = now()
        await ChildConsent.bulk_create(
            [
                ChildConsent(
                    child_id=link.child_id,  # type: ignore[attr-defined]
                    item=item,
                    subject=ConsentSubject.CHILD,
                    version=version,
                    agreed_at=agreed_at,
                )
                for item in (ConsentItem.PERSONAL, ConsentItem.HEALTH)
            ]
        )
        link.used_at = agreed_at
        await link.save(update_fields=["used_at"])


# ------------------------------------------------------------------ 만 14세 알림 (복약 알림 스케줄러가 부름)


async def notify_turned_fourteen(today: date | None = None) -> int:
    """등록한 뒤 만 14세가 됐는데 아이 본인 동의가 없는 아이의 주보호자에게 한 번 알린다. 보낸 아이 수를 돌려준다.

    알리기 전에 age14_notified_at을 '아직 안 알린 행만' 조건으로 채운다(찜하기) — 스케줄러가 둘 떠 있어도 한 번만 간다.
    구독이 없거나 발송이 실패해도 다시 보내지 않는다(화면의 '아이 동의 필요' 표시가 남아 있다).
    """
    from app.services import push  # 스케줄러에서만 쓰는 의존성

    today = today or today_kst()
    cutoff = today - relativedelta(years=CHILD_SELF_CONSENT_AGE)
    sent = 0
    for child in await Child.filter(birth_date__lte=cutoff, age14_notified_at__isnull=True).prefetch_related(
        "guardian"
    ):
        state = await consent_state(child, today)
        if state.child_agreed or state.grace_until is None:
            # 이미 동의했거나, 처음부터 만 14세 이상으로 등록한 아이(등록 화면에서 이미 안내함): 다음부터 보지 않게 표시만.
            # 동의 기록 전에 등록한 아이는 grace_until이 늘 있어서 여기로 오지 않고 푸시를 받는다
            await Child.filter(id=child.id, age14_notified_at__isnull=True).update(age14_notified_at=now())
            continue
        claimed = await Child.filter(id=child.id, age14_notified_at__isnull=True).update(age14_notified_at=now())
        if not claimed:
            continue
        body = (
            f"🎂 {child.name} 만 14세가 됐어요. {state.grace_until.month}월 {state.grace_until.day}일까지 "
            "아이 본인의 동의를 받아 주세요."
        )
        try:
            result = await push.send_to_guardian(child.guardian, AGE14_PUSH_TITLE, body)
        except Exception:  # noqa: BLE001 — VAPID 설정 없음 등. 화면 표시로 대신한다
            logger.exception("만 14세 동의 알림을 보내지 못했어요 child_id=%s", child.id)
            continue
        sent += 1 if result.sent else 0
    return sent
