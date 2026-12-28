"""3. 자녀 등록, 4. 내 자녀 목록 (명세 4절), 자녀 수정·삭제 (명세 9절)."""

import logging
import unicodedata
from datetime import date, datetime
from decimal import Decimal

from fastapi import HTTPException, status
from starlette.concurrency import run_in_threadpool
from tortoise.timezone import now
from tortoise.transactions import in_transaction

from app.core import config
from app.core.storage import delete_image
from app.core.validators.guardian_validators import international_age
from app.dtos.child_consents import ChildConsentState
from app.dtos.children import ChildCreateRequest, ChildResponse, ChildUpdateRequest
from app.models.child_consents import ChildConsent
from app.models.child_shares import ChildCaregiver
from app.models.children import Child
from app.models.guardians import Guardian
from app.models.prescriptions import Prescription
from app.services.child_consents import (
    consent_state,
    ensure_health_agreed,
    record_demo_child_consents,
    record_guardian_consents,
    state_of,
)

logger = logging.getLogger(__name__)

CHILD_AGE_LIMIT = 19  # 만 19세 미만만 등록 (12/4 결정, NFR-SEC-006)
WEIGHT_MIN_KG = 0.5
WEIGHT_MAX_KG = 150.0

# 명세서 8절 에러 메시지 문구
MISSING_NAME_MESSAGE = "필수 항목을 입력해 주세요: name"
MISSING_BIRTH_DATE_MESSAGE = "필수 항목을 입력해 주세요: birth_date"
MISSING_GENDER_MESSAGE = "필수 항목을 입력해 주세요: gender"
CONSENT_REQUIRED_MESSAGE = "보호자 동의 3가지에 모두 동의해 주세요."
CHILD_TOO_OLD_MESSAGE = "만 19세 미만 자녀만 등록할 수 있어요."
FUTURE_BIRTH_MESSAGE = "생년월일을 다시 확인해 주세요."
WEIGHT_RANGE_MESSAGE = "체중은 0.5~150kg 사이로 입력해 주세요."
DUPLICATE_CHILD_MESSAGE = "이미 등록된 아이가 있어요."
# 수정(PATCH)에서 null·빈 문자열을 보내면 비우는 글자 칸
NULLABLE_TEXT_FIELDS = frozenset({"allergies", "notes"})


def _unprocessable(message: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=message)


def _blank_to_none(text: str | None) -> str | None:
    return (text or "").strip() or None


def _validate_birth_date(birth_date: date) -> None:
    today = datetime.now(tz=config.TIMEZONE).date()
    if birth_date > today:
        raise _unprocessable(FUTURE_BIRTH_MESSAGE)
    if international_age(birth_date, today) >= CHILD_AGE_LIMIT:
        raise _unprocessable(CHILD_TOO_OLD_MESSAGE)


def child_name_key(name: str | None) -> str:
    """중복 확인용 이름 — 공백을 모두 빼고(유니코드 NFC), 영문 대소문자는 구분하지 않는다. '민 준' = '민준'."""
    return "".join(unicodedata.normalize("NFC", name or "").split()).casefold()


async def _ensure_not_duplicate(guardian_id: int, name: str, birth_date: date, exclude_id: int | None = None) -> None:
    """같은 보호자에게 이름·생년월일이 같은 아이가 있으면 409. 체중·성별·알레르기는 보지 않는다.

    트랜잭션 안에서 보호자 행을 잠가(select_for_update) 같은 보호자의 등록·수정이 동시에 와도 하나씩 확인한다.
    DB 고유 조건은 두지 않는다(이미 있는 중복은 지우거나 합치지 않고 그대로 둔다).
    """
    await Guardian.filter(id=guardian_id).select_for_update().first()
    query = Child.filter(guardian_id=guardian_id, birth_date=birth_date)
    if exclude_id is not None:
        query = query.exclude(id=exclude_id)
    key = child_name_key(name)
    if any(child_name_key(other.name) == key for other in await query):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=DUPLICATE_CHILD_MESSAGE)


def _validate_weight(weight_kg: float | None) -> None:
    if weight_kg is not None and not WEIGHT_MIN_KG <= weight_kg <= WEIGHT_MAX_KG:
        raise _unprocessable(WEIGHT_RANGE_MESSAGE)


def _to_weight(weight_kg: float | None) -> Decimal | None:
    return None if weight_kg is None else Decimal(str(weight_kg)).quantize(Decimal("0.01"))


def validate_new_child(data: ChildCreateRequest) -> None:
    if not data.name.strip():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=MISSING_NAME_MESSAGE)
    if not data.consent_agreed:
        raise _unprocessable(CONSENT_REQUIRED_MESSAGE)
    _validate_birth_date(data.birth_date)
    _validate_weight(data.weight_kg)


async def create_child(guardian: Guardian, data: ChildCreateRequest) -> Child:
    validate_new_child(data)
    async with in_transaction():
        await _ensure_not_duplicate(guardian.id, data.name, data.birth_date)
        # 아이를 공유받기만 한 계정은 등록할 수 없다. 내 자녀도 있는 보호자와 신규 가입자는 허용한다.
        if (
            not await Child.filter(guardian_id=guardian.id).exists()
            and await ChildCaregiver.filter(guardian_id=guardian.id).exists()
        ):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="부보호자는 아이를 추가할 수 없어요.")
        child = await Child.create(
            guardian=guardian,
            name=data.name.strip(),
            birth_date=data.birth_date,
            gender=data.gender,
            weight_kg=_to_weight(data.weight_kg),
            allergies=_blank_to_none(data.allergies),
            notes=_blank_to_none(data.notes),
            # 화면에서 동의 3항목을 모두 체크했을 때만 true가 온다. 서버는 받은 시각을 동의 시각으로 남긴다.
            consent_agreed_at=now(),
        )
        # 항목별 동의 기록 — 건강정보(민감정보) 동의를 따로 남긴다 (개인정보 보호법 제23조)
        # 데모 계정은 받는 메일함이 없고 가상의 아이만 쓴다. 메일 확인(만 14세 미만)과 본인 동의(만 14세 이상)를 등록할 때 채운다.
        is_demo = guardian.email == config.DEMO_GUARDIAN_EMAIL.lower()
        await record_guardian_consents(child, guardian, data.consent_version, confirmed=is_demo)
        if is_demo:
            await record_demo_child_consents(child)
        return child


async def list_children(guardian: Guardian) -> list[Child]:
    """내가 등록한 아이를 등록 순서대로, 그 뒤에 공유받은 아이(REQ-UX-001)를 연결된 순서대로."""
    owned = await Child.filter(guardian_id=guardian.id).order_by("id").prefetch_related("consents")
    shared = (
        await Child.filter(caregivers__guardian_id=guardian.id).order_by("caregivers__id").prefetch_related("consents")
    )
    return [*owned, *shared]


def _ensure_required_kept(data: ChildUpdateRequest) -> None:
    """필수 항목(이름·생년월일·성별)을 비우려고 보내면 400."""
    sent = data.model_fields_set
    if "name" in sent and not (data.name or "").strip():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=MISSING_NAME_MESSAGE)
    if "birth_date" in sent and data.birth_date is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=MISSING_BIRTH_DATE_MESSAGE)
    if "gender" in sent and data.gender is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=MISSING_GENDER_MESSAGE)


async def update_child(child: Child, data: ChildUpdateRequest) -> Child:
    """보낸 항목만 바꾼다. 검사 규칙과 문구는 등록(3번)과 같다. child는 소유권 확인을 마친 내 자녀.

    이름·생년월일이 실제로 바뀔 때만 다른 아이와 겹치는지 본다(409). 이미 중복인 아이도 체중·알레르기 등은 고칠 수 있다.
    """
    _ensure_required_kept(data)
    sent = data.model_fields_set
    old_key, old_birth = child_name_key(child.name), child.birth_date
    if data.name is not None:
        child.name = data.name.strip()
    if data.birth_date is not None:
        _validate_birth_date(data.birth_date)
        child.birth_date = data.birth_date
    if data.gender is not None:
        child.gender = data.gender
    if "weight_kg" in sent:
        _validate_weight(data.weight_kg)
        child.weight_kg = _to_weight(data.weight_kg)  # type: ignore[assignment]  # null 허용 컬럼
    if any(_blank_to_none(getattr(data, key)) for key in NULLABLE_TEXT_FIELDS & sent):
        await ensure_health_agreed(child)  # 건강정보 동의를 철회한 동안에는 새로 받지 않는다 (비우기는 된다)
    for key in NULLABLE_TEXT_FIELDS & sent:  # null 허용 글자 칸: null·빈 문자열이면 비운다
        setattr(child, key, _blank_to_none(getattr(data, key)))
    if child_name_key(child.name) == old_key and child.birth_date == old_birth:
        await child.save()
        return child
    async with in_transaction():
        await _ensure_not_duplicate(child.guardian_id, child.name, child.birth_date, exclude_id=child.id)  # type: ignore[attr-defined]
        await child.save()
    return child


async def delete_child(child: Child) -> None:
    """자녀를 영구 삭제한다 (ERD 4절 삭제 정책).

    처방전·약품·가이드·복약 알림은 DB의 ON DELETE CASCADE로 함께 지워진다.
    저장소(S3·로컬)의 원본 사진은 CASCADE로 지워지지 않으므로, 행을 지운 뒤 남아 있던 키를 직접 지운다.
    사진 삭제가 실패해도 자녀 삭제는 되돌리지 않는다.
    이때 처방 행은 이미 없으므로, 남은 사진은 고아 사진 정리(services/prescription_image, 24시간마다)가
    저장소와 DB를 비교해 지운다. 로컬 저장소와 S3 모두 정리한다.
    """
    image_keys: list[str] = await Prescription.filter(child_id=child.id, image_storage_key__isnull=False).values_list(
        "image_storage_key", flat=True
    )  # type: ignore[assignment]
    child_id = child.id
    await child.delete()
    await delete_images_quietly(image_keys, f"child_id={child_id}")


async def delete_images_quietly(image_keys: list[str], owner: str) -> None:
    """DB 행을 지운 뒤 남은 원본 사진을 지운다. 실패한 사진은 고아 사진 정리(services/prescription_image)가 다시 지운다.

    자녀 삭제와 회원 탈퇴(services/guardians)가 함께 쓴다. owner는 로그에 남길 대상 (예: 'child_id=3').
    """
    for key in image_keys:
        try:
            await run_in_threadpool(delete_image, key)
        except Exception as error:  # noqa: BLE001 — 사진 하나 실패로 응답을 실패시키지 않는다
            logger.warning("삭제 후 원본 사진 삭제 실패 (%s): %s", owner, type(error).__name__)


async def child_response(child: Child, viewer: Guardian | None = None) -> ChildResponse:
    """등록·수정 응답 — 동의 상태를 DB에서 읽어 붙인다. 목록은 prefetch한 동의로 to_child_response를 바로 부른다."""
    return to_child_response(child, viewer, await consent_state(child))


def to_child_response(
    child: Child, viewer: Guardian | None = None, consent: ChildConsentState | None = None
) -> ChildResponse:
    """viewer를 주면 그 보호자 기준으로 role(OWNER·CAREGIVER)을 채운다. 없으면 OWNER (등록·수정 응답).

    consent를 주지 않으면 prefetch한 child.consents로 계산한다(목록).
    """
    if consent is None:
        consent = _prefetched_state(child)
    is_caregiver = viewer is not None and child.guardian_id != viewer.id  # type: ignore[attr-defined]
    return ChildResponse(
        child_id=child.id,
        name=child.name,
        birth_date=child.birth_date,
        gender=child.gender,
        weight_kg=None if child.weight_kg is None else float(child.weight_kg),
        allergies=child.allergies,
        notes=child.notes,
        created_at=child.created_at,
        role="CAREGIVER" if is_caregiver else "OWNER",
        consent=consent,
    )


def _prefetched_state(child: Child) -> ChildConsentState | None:
    try:
        consents: list[ChildConsent] = list(child.consents)  # type: ignore[attr-defined]
    except Exception:  # noqa: BLE001 — prefetch하지 않은 아이 (NoValuesFetched)
        return None
    return state_of(child, consents)
