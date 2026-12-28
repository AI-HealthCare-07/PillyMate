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

만 14세 미만 아이 — 법정대리인 확인 (시행령 제17조의2: 동의 내용을 전자우편으로 알리고 동의 의사를 확인. 제5호·제7호 해석은 검토 필요)
- 등록하면 가입한 이메일로 동의 내용과 6자리 인증번호(OTP)를 보낸다(send_guardian_code). 10분 동안 쓸 수 있고,
  5번 틀리면 그 번호는 무효다. 다시 받기는 1분에 한 번. 번호는 salt를 붙인 SHA-256만 저장한다.
- 로그인한 주보호자가 앱에서 번호를 넣으면(confirm_guardian_code) GUARDIAN 항목 줄에 confirmed_at을 남긴다.
- 데모 계정(DEMO_GUARDIAN_EMAIL)은 메일함이 없고 가상의 아이만 써서, 등록할 때 확인한 것으로 남기고 메일을 보내지 않는다.
  만 14세 이상 아이의 본인 동의도 같은 이유로 등록할 때 채운다(record_demo_child_consents).
- 확인 전에는 새 처방 올리기만 막는다. 동의 기록 전에 등록한 아이(PRE_CONSENT_VERSION)는 '확인 필요'로 보여 주기만 하고 막지 않는다.

현재 한계: 아이 동의 링크를 보호자 기기에서 열어도 되게 해서, 실제로 아이가 눌렀는지는 확인하지 않는다
(subject=CHILD는 '아이 동의 링크로 동의함'이라는 뜻). 법정대리인 확인 수단과 함께 팀에서 정한다.

참고: 개인정보위 「아동·청소년 개인정보 보호 안내서」(2024.12.) 2-1 법정대리인 동의·확인(의무), 2-2 알기 쉬운 고지,
4-2 불필요해지면 지체 없이 파기(동의 기록은 법정대리인 동의 입증용으로 아이 정보를 지울 때까지 둔다), 5-1 권리 행사 안내.
법정대리인 동의 '확인'은 문자(비용) 대신 가입 이메일로 한다(시행령 제17조의2 제5호, 아래 send_guardian_confirmation).

토큰은 부보호자 초대(child_shares)와 같은 원칙: 256비트 무작위, DB에는 SHA-256만, 링크는 '#' 뒤에 두고 API는 본문으로 받는다.
"""

import hmac
import logging
import secrets
from datetime import date, datetime, timedelta

from dateutil.relativedelta import relativedelta
from fastapi import HTTPException, status
from starlette.concurrency import run_in_threadpool
from tortoise.timezone import now
from tortoise.transactions import in_transaction

from app.core import config
from app.core.config import Env
from app.core.storage import delete_image
from app.core.validators.guardian_validators import international_age
from app.dtos.child_consents import (
    ChildConsentLinkResponse,
    ChildConsentPreviewResponse,
    ChildConsentsResponse,
    ChildConsentState,
    ConsentRecord,
    GuardianCodeSentResponse,
)
from app.models.child_consents import ChildConsent, ChildConsentLink, ConsentItem, ConsentSubject, GuardianConfirmCode
from app.models.children import Child
from app.models.guardians import Guardian
from app.models.health_records import HealthRecord
from app.models.home_medications import HomeMedication
from app.models.medication_requests import MedicationRequest
from app.models.prescriptions import Prescription
from app.services.child_shares import hash_token
from app.services.email_codes import (
    CODE_DIGITS,
    CODE_EXPIRED_MESSAGE,
    CODE_LOCKED_MESSAGE,
    CODE_MAX_ATTEMPTS,
    CODE_RESEND_SECONDS,
    CODE_TOO_SOON_MESSAGE,
    CODE_WRONG_MESSAGE,
    MAIL_FAILED_MESSAGE,
    code_hash,
    mask_email,
    new_code,
    new_salt,
)
from app.services.mailer import MailNotConfiguredError, send_mail

logger = logging.getLogger(__name__)

CHILD_SELF_CONSENT_AGE = 14  # 개인정보 보호법 제22조의2: 만 14세 미만만 법정대리인 동의
GRACE_DAYS = 30  # 등록 뒤 만 14세가 된 아이: 생일부터 이 기간은 본인 동의 없이도 처방을 올릴 수 있다
LEGACY_VERSION = "legacy"  # 버전을 보내지 않은 예전 화면
DEMO_VERSION = "demo"  # 데모 계정의 가상 아이에게 자동으로 채운 본인 동의 (실제로 받은 동의가 아님)
PRE_CONSENT_VERSION = "draft-2026-11"  # 마이그레이션 13이 기존 아이에게 채운 동의 버전 (동의 기록 전에 등록)

HEALTH_CONSENT_REQUIRED_MESSAGE = "건강정보 처리 동의가 없어 처방을 올릴 수 없어요. 아이 정보에서 다시 동의해 주세요."
GUARDIAN_CONFIRM_REQUIRED_MESSAGE = "법정대리인 확인이 끝나지 않아 처방을 올릴 수 없어요. 가입한 이메일로 받은 인증번호를 아이 정보의 '동의 관리'에 입력해 주세요."
GUARDIAN_CONFIRM_NOT_NEEDED_MESSAGE = "법정대리인 확인이 필요하지 않거나 이미 확인했어요."
HEALTH_FIELDS_LOCKED_MESSAGE = (
    "건강정보 처리 동의가 없어 알레르기·특이사항을 저장할 수 없어요. 아이 정보에서 다시 동의해 주세요."
)
HEALTH_RECORD_CONSENT_REQUIRED_MESSAGE = (
    "건강정보 처리 동의가 없어 건강기록을 남길 수 없어요. 아이 정보에서 다시 동의해 주세요."
)
HEALTH_RECORD_GUARDIAN_CONFIRM_MESSAGE = (
    "법정대리인 확인이 끝나지 않아 건강기록을 남길 수 없어요. "
    "가입한 이메일로 받은 인증번호를 아이 정보의 '동의 관리'에 입력해 주세요."
)
HOME_MEDICATION_CONSENT_REQUIRED_MESSAGE = (
    "건강정보 처리 동의가 없어 집에서 쓰는 약을 적을 수 없어요. 아이 정보에서 다시 동의해 주세요."
)
HOME_MEDICATION_GUARDIAN_CONFIRM_MESSAGE = (
    "법정대리인 확인이 끝나지 않아 집에서 쓰는 약을 적을 수 없어요. "
    "가입한 이메일로 받은 인증번호를 아이 정보의 '동의 관리'에 입력해 주세요."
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
GUARDIAN_MAIL_SUBJECT = "[PillyMate] 인증번호 {code} — {child} 아이 법정대리인 동의 확인"
GUARDIAN_CODE_DIGITS = CODE_DIGITS
GUARDIAN_CODE_MAX_ATTEMPTS = CODE_MAX_ATTEMPTS
GUARDIAN_CODE_RESEND_SECONDS = CODE_RESEND_SECONDS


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
    guardian_confirmed = any(
        c.item == ConsentItem.GUARDIAN and c.withdrawn_at is None and c.confirmed_at is not None for c in consents
    )
    # 법정대리인 확인은 만 14세 미만에만 필요하다(제22조의2). 만 14세 이상은 아이 본인 동의로 대신한다
    confirm_required = not required and not guardian_confirmed
    confirm_blocks = confirm_required and not _registered_before_consent_records(consents)
    grace_until = None
    if required and not child_agreed:
        start = _grace_start(child, consents, today)
        if start is not None:
            grace_until = start + timedelta(days=GRACE_DAYS)
    can_register = (
        health_agreed
        and not confirm_blocks
        and (not required or child_agreed or (grace_until is not None and today <= grace_until))
    )
    return ChildConsentState(
        health_agreed=health_agreed,
        guardian_confirm_required=confirm_required,
        guardian_confirmed=guardian_confirmed,
        child_consent_required=required,
        child_agreed=child_agreed,
        grace_until=grace_until,
        can_register_prescription=can_register,
    )


async def consent_state(child: Child, today: date | None = None) -> ChildConsentState:
    return state_of(child, await ChildConsent.filter(child_id=child.id), today)


async def _ensure_consents_done(child: Child, no_health: str, no_guardian_confirm: str) -> None:
    state = await consent_state(child)
    if state.can_register_prescription:
        return
    if not state.health_agreed:
        message = no_health
    elif state.guardian_confirm_required:
        message = no_guardian_confirm
    else:
        message = CHILD_CONSENT_REQUIRED_MESSAGE
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=message)


async def ensure_can_register_prescription(child: Child) -> None:
    """처방 올리기(5번) 전에 부른다. 기존 처방·가이드·복약 기록 보기는 막지 않는다."""
    await _ensure_consents_done(child, HEALTH_CONSENT_REQUIRED_MESSAGE, GUARDIAN_CONFIRM_REQUIRED_MESSAGE)


async def ensure_can_save_health_record(child: Child) -> None:
    """직접 남긴 건강기록을 저장하기 전에 부른다. 처방 올리기와 같은 동의 조건이다(건강정보라서, #220 리뷰).

    메일 확인 전인 만 14세 미만, 본인 동의 전인 만 14세 이상(유예 기간 밖)은 저장하지 못한다. 보기·지우기는 막지 않는다.
    """
    await _ensure_consents_done(child, HEALTH_RECORD_CONSENT_REQUIRED_MESSAGE, HEALTH_RECORD_GUARDIAN_CONFIRM_MESSAGE)


async def ensure_can_save_home_medication(child: Child) -> None:
    """집에서 함께 먹이는 약을 저장하기 전에 부른다. 건강기록과 같은 동의 조건이다(#228). 보기·그만 먹이기·지우기는 막지 않는다."""
    await _ensure_consents_done(
        child, HOME_MEDICATION_CONSENT_REQUIRED_MESSAGE, HOME_MEDICATION_GUARDIAN_CONFIRM_MESSAGE
    )


async def ensure_health_agreed(child: Child) -> None:
    """알레르기·특이사항을 저장하기 전에 부른다. 건강정보 동의를 철회한 동안에는 새로 받지 않는다."""
    if not (await consent_state(child)).health_agreed:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=HEALTH_FIELDS_LOCKED_MESSAGE)


# ------------------------------------------------------------------ 보호자 동의 (등록·철회·다시 동의)


async def record_guardian_consents(
    child: Child, guardian: Guardian, version: str | None, *, confirmed: bool = False
) -> None:
    """아이 등록(3번) 때. 3항목 모두 동의해야 등록되므로 3줄을 남긴다.

    confirmed=True는 법정대리인 확인을 마친 것으로 남긴다(시연용 시드·데모 계정·테스트). 다른 계정의 앱 등록은 메일 확인으로 채운다.
    """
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
                confirmed_at=agreed_at if confirmed and item == ConsentItem.GUARDIAN else None,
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
                confirmed_at=c.confirmed_at,
            )
            for c in consents
        ],
    )


async def withdraw_health_consent(child: Child) -> ChildConsentState:
    """건강정보 동의 철회 (제37조). child는 주보호자 확인을 마친 내 아이.

    철회하면 건강정보를 지체 없이 파기한다(제37조 제3항): 처방(약·가이드·복약 알림·복약 기록·챗봇 대화는 CASCADE),
    투약의뢰서, 직접 남긴 건강기록, 집에서 먹이는 약, 처방전 원본 사진, 아이의 알레르기·특이사항. 이름·생년월일 등 아이 기본 정보와 부보호자 연결은 남긴다.
    아이 본인 동의(CHILD)도 같이 철회하고, 아직 쓰지 않은 아이 동의 링크는 만료시킨다
    (철회 전에 만든 링크로 아이가 동의해 처리가 다시 시작되지 않게).
    """
    current = now()
    async with in_transaction():
        # 복약 기록과 같은 순서로 아이부터 잠가 약을 지울 때 교착을 피한다.
        await Child.filter(id=child.id).select_for_update().get()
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
        await HealthRecord.filter(child_id=child.id).delete()
        await HomeMedication.filter(child_id=child.id).delete()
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


async def _record_child_consents(child_id: int, version: str, agreed_at: datetime) -> None:
    await ChildConsent.bulk_create(
        [
            ChildConsent(
                child_id=child_id,
                item=item,
                subject=ConsentSubject.CHILD,
                version=version,
                agreed_at=agreed_at,
            )
            for item in (ConsentItem.PERSONAL, ConsentItem.HEALTH)
        ]
    )


async def record_demo_child_consents(child: Child) -> None:
    """데모 계정이 만 14세 이상 가상 아이를 등록할 때, 동의 링크 없이 본인 동의를 채운다. 만 14세 미만은 필요 없다."""
    if international_age(child.birth_date, today_kst()) >= CHILD_SELF_CONSENT_AGE:
        await _record_child_consents(child.id, DEMO_VERSION, child.consent_agreed_at)


async def accept_consent_link(token: str, version: str, personal: bool, health: bool) -> None:
    """아이 본인이 개인정보·건강정보 동의를 따로 체크해 보낸다. 링크는 한 번만 쓸 수 있다."""
    if not (personal and health):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=BOTH_ITEMS_REQUIRED_MESSAGE)
    async with in_transaction():
        link = _check_link(await ChildConsentLink.filter(token_hash=hash_token(token)).select_for_update().first())
        agreed_at = now()
        await _record_child_consents(link.child_id, version, agreed_at)  # type: ignore[attr-defined]
        link.used_at = agreed_at
        await link.save(update_fields=["used_at"])


# ------------------------------------------------------------------ 만 14세 미만 아이 법정대리인 확인 (이메일 인증번호)


def _guardian_mail_text(guardian: Guardian, child: Child, code: str) -> str:
    contact = config.PRIVACY_CONTACT_EMAIL or "PillyMate 앱의 문의 안내"
    return (
        f"{guardian.name}님, PillyMate에서 '{child.name}' 아이를 등록하며 아래 내용에 동의하셨어요.\n\n"
        "- 법정대리인 확인: 등록한 아이의 부모 또는 법정대리인이에요.\n"
        "- 아이 개인정보 수집·이용: 이름 또는 별명, 생년월일, 체중, 성별\n"
        "- 아이 건강정보(민감정보) 처리: 알레르기, 특이사항, 처방전 사진과 처방 내용, 복약 기록, "
        f"직접 남긴 건강기록, 집에서 쓰는 약, 챗봇 대화({config.CHAT_HISTORY_DAYS}일 보관)\n"
        "- 국외 이전: 정보는 호주 시드니의 AWS 서버에 저장하고, 복약 가이드와 챗봇 답변은 미국 Anthropic이 만들어요.\n\n"
        "직접 동의하신 것이 맞으면 아래 인증번호를 PillyMate 앱에 입력해 주세요. 확인 전에는 처방을 올릴 수 없어요.\n\n"
        f"인증번호: {code}\n"
        f"(10분 동안 쓸 수 있어요. {GUARDIAN_CODE_MAX_ATTEMPTS}번 틀리면 다시 받아야 해요.)\n\n"
        "직접 등록하지 않았다면 번호를 입력하지 말고, PillyMate에서 아이 정보를 삭제하거나 아래로 알려 주세요.\n"
        f"개인정보 문의: {contact}\n\n"
        "개인정보 보호법 제22조의2와 시행령 제17조의2에 따라 법정대리인 동의를 확인하려고 보내는 메일이에요."
    )


async def _ensure_confirm_required(child: Child) -> None:
    if not (await consent_state(child)).guardian_confirm_required:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=GUARDIAN_CONFIRM_NOT_NEEDED_MESSAGE)


async def send_guardian_code(child: Child) -> GuardianCodeSentResponse:
    """주보호자 가입 이메일로 6자리 인증번호를 보낸다. 1분에 한 번.

    예전 번호는 새 메일이 나간 뒤에 무효로 한다. 메일이 실패하면 방금 만든 줄을 지워서, 예전 번호를 계속 쓰고 바로 다시 받을 수 있다.
    """
    await _ensure_confirm_required(child)
    current = now()
    latest = await GuardianConfirmCode.filter(child_id=child.id).order_by("-id").first()
    if latest is not None and (current - latest.created_at).total_seconds() < GUARDIAN_CODE_RESEND_SECONDS:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=CODE_TOO_SOON_MESSAGE)
    guardian = await Guardian.get(id=child.guardian_id)  # type: ignore[attr-defined]
    code = new_code()
    salt = new_salt()
    row = await GuardianConfirmCode.create(
        child_id=child.id,
        salt=salt,
        code_hash=code_hash(salt, code),
        expires_at=current + timedelta(minutes=config.GUARDIAN_CODE_EXPIRE_MINUTES),
    )
    subject = GUARDIAN_MAIL_SUBJECT.format(code=code, child=child.name)
    try:
        await send_mail(guardian.email, subject, _guardian_mail_text(guardian, child, code))
    except MailNotConfiguredError:
        if config.ENV != Env.LOCAL:
            logger.error("SMTP 설정이 없어 법정대리인 인증번호를 보내지 못했어요 child_id=%s", child.id)
            await row.delete()
            raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=MAIL_FAILED_MESSAGE) from None
        # 로컬 개발: 메일 대신 번호를 로그에 남겨 입력해 볼 수 있게 한다
        logger.warning("SMTP 설정이 없어 메일 대신 로그로 남겨요 (로컬 전용) child_id=%s 인증번호=%s", child.id, code)
    except Exception as error:  # noqa: BLE001 — SMTP 오류는 종류가 많다. 다시 받기로 회복한다
        logger.warning("법정대리인 인증번호 메일 발송 실패 child_id=%s: %s", child.id, type(error).__name__)
        await row.delete()
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=MAIL_FAILED_MESSAGE) from None
    await GuardianConfirmCode.filter(
        child_id=child.id, used_at__isnull=True, id__lt=row.id, expires_at__gt=current
    ).update(expires_at=current)
    return GuardianCodeSentResponse(sent_to=mask_email(guardian.email), expires_at=row.expires_at)


async def send_guardian_code_quietly(child_id: int) -> None:
    """아이 등록 직후 백그라운드에서 부른다. 실패해도 화면의 '인증번호 다시 받기'로 회복한다."""
    child = await Child.get_or_none(id=child_id)
    if child is None:
        return
    try:
        await send_guardian_code(child)
    except HTTPException:
        pass  # 필요 없음(409), 너무 빨리 다시 보냄(429), 메일 실패(503, 이미 로그 남김)


async def confirm_guardian_code(child: Child, code: str) -> ChildConsentState:
    """로그인한 주보호자가 메일로 받은 번호를 넣는다. 맞으면 이 아이의 보호자 동의(GUARDIAN 항목)에 확인 시각을 남긴다.

    틀린 횟수는 오류를 돌려줘도 남아야 해서, 트랜잭션을 끝낸 뒤에 오류를 던진다.
    """
    await _ensure_confirm_required(child)
    error: HTTPException | None = None
    async with in_transaction():
        current = now()
        row = (
            await GuardianConfirmCode.filter(child_id=child.id, used_at__isnull=True)
            .order_by("-id")
            .select_for_update()
            .first()
        )
        if row is None or row.expires_at <= current:
            error = HTTPException(status_code=status.HTTP_410_GONE, detail=CODE_EXPIRED_MESSAGE)
        elif row.attempts >= GUARDIAN_CODE_MAX_ATTEMPTS:
            error = HTTPException(status_code=status.HTTP_410_GONE, detail=CODE_LOCKED_MESSAGE)
        elif not hmac.compare_digest(row.code_hash, code_hash(row.salt, code)):
            row.attempts += 1
            await row.save(update_fields=["attempts"])
            left = GUARDIAN_CODE_MAX_ATTEMPTS - row.attempts
            error = (
                HTTPException(status_code=status.HTTP_410_GONE, detail=CODE_LOCKED_MESSAGE)
                if left <= 0
                else HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=CODE_WRONG_MESSAGE.format(left=left))
            )
        else:
            row.used_at = current
            await row.save(update_fields=["used_at"])
            await ChildConsent.filter(
                child_id=child.id,
                item=ConsentItem.GUARDIAN,
                subject=ConsentSubject.GUARDIAN,
                withdrawn_at__isnull=True,
            ).update(confirmed_at=current)
    if error is not None:
        raise error
    return await consent_state(child)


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
