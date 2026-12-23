"""부보호자 공유 (REQ-UX-001) — 1회용 초대 링크·QR로 다른 보호자 계정에 아이를 보여 준다.

초대는 보호자 단위로 한 번, 볼 아이는 주보호자가 고른다 (12/8 팀 결정).

흐름
1. 주보호자: POST /caregivers/invites {child_ids} → token, invite_url (프론트가 invite_url로 QR 생성)
   + 1회용 PIN 6자리. PIN은 링크·QR에 넣지 않고 주보호자가 말·문자로 따로 전달한다 (12/8 멘토링).
2. 부보호자: 링크를 열고 로그인(없으면 가입) → POST /invites/preview {token}로 누가 보냈는지·아이 수 확인
   (아이 이름은 PIN까지 맞혀 수락한 뒤에만 알려 준다)
3. 부보호자: POST /invites/accept {token, pin} → 고른 아이들이 보인다. 링크는 다시 못 쓴다(1회용)
4. 주보호자: 부보호자 목록(보여 주는 아이 포함), 보여 줄 아이 바꾸기, 연결 해제, 보내 둔 초대 취소,
   PIN만 새로 받기(링크는 그대로, 이전 PIN은 바로 못 씀),
   링크 바꾸기(이전 링크·PIN은 바로 못 쓰고 새 링크·PIN 발급 — 링크가 만료됐을 때도)

링크와 PIN의 유효 시간은 따로다 (12/10).
- 링크(expires_at): CHILD_INVITE_EXPIRE_MINUTES(1시간). 미리 보내 두고 받는 사람이 편할 때 열 수 있게.
- PIN(pin_expires_at): CHILD_INVITE_PIN_EXPIRE_MINUTES(10분). 받는 사람이 링크를 열면 주보호자가 그때 PIN을 새로 받아 불러 준다.
- PIN을 틀린 횟수는 링크 하나에 쌓인다. PIN을 새로 받아도 0으로 돌아가지 않아, 링크 하나로 5번까지만 맞혀 볼 수 있다.
5. 부보호자: 아이마다 스스로 공유를 그만 받을 수 있다

부보호자 수 제한(5명)은 주보호자 한 명당 센다 (아이 수와 상관없이 서로 다른 사람 수).
새로 등록한 아이는 자동으로 공유되지 않는다. 주보호자가 '보여 줄 아이 바꾸기'로 더한다.

보안 원칙
- 토큰은 secrets.token_urlsafe(32)(256비트)로 만들고, DB에는 SHA-256 해시만 저장한다. DB가 유출돼도 링크를 쓸 수 없다.
- 없는 토큰은 404, 만료·사용·취소된 토큰은 410으로 구분해 화면이 "새 링크를 요청하세요"를 보여 줄 수 있게 한다.
- 토큰이 접속 기록(nginx access log)에 남지 않게 한다.
  - 링크는 {FRONTEND_BASE_URL}/invite#{token}: '#' 뒤는 브라우저가 서버로 보내지 않는다.
  - 미리보기·수락 API는 토큰을 URL 경로가 아니라 요청 본문으로 받는다.
- PIN: 링크가 다른 사람에게 넘어가도 PIN 없이는 수락할 수 없다.
  - DB에는 HMAC-SHA256(SECRET_KEY, 토큰 해시 + PIN)만 저장한다. 6자리는 경우의 수가 100만 개뿐이라
    그냥 해시하면 DB 유출 시 바로 풀리므로, 서버 비밀키 없이는 맞춰 볼 수 없게 한다.
  - 5번 틀리면 그 초대는 쓸 수 없다(410). 틀린 횟수는 수락이 실패해도 저장된다.
  - 비교는 hmac.compare_digest (글자마다 걸리는 시간 차이로 PIN을 알아내지 못하게).
- 수락·아이 바꾸기는 초대 행과 주보호자 행을 잠그고(select_for_update) 처리한다.
  - 같은 링크를 두 사람이 동시에 눌러도 한 명만 연결된다.
  - 서로 다른 링크를 동시에 수락해도 부보호자 수 제한(5명)을 넘지 않는다.
"""

import hashlib
import hmac
import secrets
from datetime import datetime, timedelta

from fastapi import HTTPException, status
from tortoise.exceptions import IntegrityError
from tortoise.timezone import now
from tortoise.transactions import in_transaction

from app.core import config
from app.dtos.child_shares import (
    CaregiverResponse,
    InviteAcceptResponse,
    InviteCreateResponse,
    InvitePinResponse,
    InvitePreviewResponse,
    InviteSummary,
    SharedChildSummary,
)
from app.models.child_shares import ChildCaregiver, ChildInvite, ChildInviteChild
from app.models.children import Child
from app.models.guardians import Guardian
from app.services.chat.history import delete_messages_of

MAX_CAREGIVERS_PER_GUARDIAN = 5
MAX_PENDING_INVITES_PER_GUARDIAN = 5
MAX_PIN_ATTEMPTS = 5

INVITE_NOT_FOUND_MESSAGE = "초대 링크를 찾을 수 없어요. 주소를 다시 확인해 주세요."
INVITE_EXPIRED_MESSAGE = "만료된 초대 링크예요. 보호자에게 새 링크를 요청해 주세요."
INVITE_USED_MESSAGE = "이미 사용된 초대 링크예요. 보호자에게 새 링크를 요청해 주세요."
INVITE_REVOKED_MESSAGE = "취소된 초대 링크예요. 보호자에게 새 링크를 요청해 주세요."
INVITE_PIN_LOCKED_MESSAGE = (
    f"PIN을 {MAX_PIN_ATTEMPTS}번 틀려서 쓸 수 없는 초대 링크예요. 보호자에게 새 링크를 요청해 주세요."
)
INVITE_PIN_EXPIRED_MESSAGE = "PIN 시간이 지났어요. 보호자에게 새 PIN을 요청해 주세요."
# PIN만 새로 받을 수 없는 초대 (수락·취소·링크 만료·PIN 5번 틀림·남의 초대). 링크 바꾸기로 안내한다 (#144 리뷰)
PIN_RENEW_NOT_ALLOWED_MESSAGE = (
    "이 초대는 PIN을 새로 받을 수 없어요. 링크가 만료됐거나 PIN을 5번 틀렸다면 '링크 바꾸기'로 새로 만들어 주세요."
)
INVITE_NO_CHILDREN_MESSAGE = "공유할 아이가 더 이상 없어요. 보호자에게 새 링크를 요청해 주세요."
OWN_CHILD_MESSAGE = "내 아이의 초대 링크는 수락할 수 없어요."
ALREADY_LINKED_MESSAGE = "이미 공유받고 있는 아이들이에요."
TOO_MANY_CAREGIVERS_MESSAGE = f"부보호자는 {MAX_CAREGIVERS_PER_GUARDIAN}명까지 연결할 수 있어요."
TOO_MANY_INVITES_MESSAGE = f"아직 수락되지 않은 초대가 {MAX_PENDING_INVITES_PER_GUARDIAN}개예요. 쓰지 않는 초대를 취소한 뒤 다시 만들어 주세요."
CHILD_NOT_FOUND_MESSAGE = "아이를 찾을 수 없어요."
CAREGIVER_NOT_FOUND_MESSAGE = "연결된 부보호자를 찾을 수 없어요."
PENDING_INVITE_NOT_FOUND_MESSAGE = "아직 수락되지 않은 초대를 찾을 수 없어요."


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def new_pin() -> str:
    return f"{secrets.randbelow(10**6):06d}"


def hash_pin(token_hash: str, pin: str) -> str:
    return hmac.new(config.SECRET_KEY.encode(), f"{token_hash}:{pin}".encode(), hashlib.sha256).hexdigest()


def wrong_pin_message(remaining: int) -> str:
    return f"PIN이 맞지 않아요. {remaining}번 더 틀리면 이 링크는 쓸 수 없어요."


def invite_url(token: str) -> str:
    """'#' 뒤(fragment)는 브라우저가 서버로 보내지 않아 접속 기록에 남지 않는다. 화면은 location.hash로 읽는다."""
    return f"{config.FRONTEND_BASE_URL.rstrip('/')}/invite#{token}"


def _pending(inviter_id: int):  # type: ignore[no-untyped-def]
    """아직 쓸 수 있는 초대. PIN을 5번 틀려 잠긴 초대는 빼서, 목록에 안 나오고 대기 초대 수(5개)도 차지하지 않는다 (#125 리뷰).

    링크만 살아 있으면 PIN이 지났어도 들어간다 (PIN만 새로 받으면 되니까).
    잠긴 초대도 '링크 바꾸기'(reissue_invite)로는 새로 발급할 수 있다.
    """
    return ChildInvite.filter(
        inviter_id=inviter_id,
        accepted_at__isnull=True,
        revoked_at__isnull=True,
        expires_at__gt=now(),
        pin_failed_count__lt=MAX_PIN_ATTEMPTS,
    )


def _pin_deadline() -> datetime:
    return now() + timedelta(minutes=config.CHILD_INVITE_PIN_EXPIRE_MINUTES)


def _summary(child: Child) -> SharedChildSummary:
    return SharedChildSummary(child_id=child.id, name=child.name)


async def _my_children(owner: Guardian, child_ids: list[int]) -> list[Child]:
    """고른 아이가 모두 내 아이인지 확인한다. 하나라도 아니면 404 (남의 아이가 있는지조차 알려주지 않음)."""
    children = await Child.filter(guardian_id=owner.id, id__in=child_ids).order_by("id")
    if len(children) != len(child_ids):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=CHILD_NOT_FOUND_MESSAGE)
    return list(children)


async def _caregiver_ids(owner_id: int) -> set[int]:
    """이 주보호자의 아이를 하나라도 보는 부보호자들 (수 제한은 이 사람 수로 센다)."""
    rows = await ChildCaregiver.filter(child__guardian_id=owner_id).values_list("guardian_id", flat=True)
    return {int(r) for r in rows}


async def _invite_children(invite_id: int, owner_id: int) -> list[Child]:
    """초대에 고른 아이 중 아직 주보호자의 아이로 남아 있는 아이들 (삭제된 아이는 빠진다)."""
    return list(await Child.filter(invite_links__invite_id=invite_id, guardian_id=owner_id).order_by("id").distinct())


# ------------------------------------------------------------------ 주보호자: 초대 만들기·목록·취소


async def _issue(owner: Guardian, children: list[Child]) -> InviteCreateResponse:
    """새 토큰·PIN으로 초대를 만든다. 트랜잭션 안에서 부른다. 링크는 1시간, PIN은 10분 (CHILD_INVITE_*_MINUTES)."""
    token, pin = secrets.token_urlsafe(32), new_pin()
    token_hash = hash_token(token)
    expires_at = now() + timedelta(minutes=config.CHILD_INVITE_EXPIRE_MINUTES)
    invite = await ChildInvite.create(
        inviter_id=owner.id,
        token_hash=token_hash,
        pin_hash=hash_pin(token_hash, pin),
        expires_at=expires_at,
        pin_expires_at=min(_pin_deadline(), expires_at),  # PIN이 링크보다 오래 살지 않게
    )
    await ChildInviteChild.bulk_create([ChildInviteChild(invite_id=invite.id, child_id=c.id) for c in children])
    return InviteCreateResponse(
        invite_id=invite.id,
        token=token,
        invite_url=invite_url(token),
        pin=pin,
        expires_at=invite.expires_at,
        pin_expires_at=invite.pin_expires_at,
        children=[_summary(c) for c in children],
    )


async def create_invite(owner: Guardian, child_ids: list[int]) -> InviteCreateResponse:
    """고른 아이들을 보여 줄 초대 링크 + PIN. 원문 토큰·PIN은 응답으로 한 번만 내려 준다."""
    children = await _my_children(owner, child_ids)
    if len(await _caregiver_ids(owner.id)) >= MAX_CAREGIVERS_PER_GUARDIAN:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=TOO_MANY_CAREGIVERS_MESSAGE)
    if await _pending(owner.id).count() >= MAX_PENDING_INVITES_PER_GUARDIAN:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=TOO_MANY_INVITES_MESSAGE)
    async with in_transaction():
        return await _issue(owner, children)


async def reissue_invite(owner: Guardian, invite_id: int, child_ids: list[int]) -> InviteCreateResponse:
    """링크 바꾸기 — 이전 초대를 취소하고 고른 아이들로 새 링크·PIN을 발급한다 (한 번에, 둘 중 하나만 되는 일 없이).

    아직 수락·취소되지 않은 내 초대만 바꿀 수 있다(링크가 만료된 초대, PIN을 5번 틀려 잠긴 초대도 된다). 아니면 404.
    """
    children = await _my_children(owner, child_ids)
    if len(await _caregiver_ids(owner.id)) >= MAX_CAREGIVERS_PER_GUARDIAN:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=TOO_MANY_CAREGIVERS_MESSAGE)
    async with in_transaction():
        old = (
            await ChildInvite.filter(
                id=invite_id, inviter_id=owner.id, accepted_at__isnull=True, revoked_at__isnull=True
            )
            .select_for_update()
            .first()
        )
        if old is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=PENDING_INVITE_NOT_FOUND_MESSAGE)
        old.revoked_at = now()
        await old.save(update_fields=["revoked_at"])
        return await _issue(owner, children)


async def reissue_pin(owner: Guardian, invite_id: int) -> InvitePinResponse:
    """PIN만 새로 받기 — 링크는 그대로 두고 새 PIN(10분)을 발급한다. 이전 PIN은 바로 못 쓴다.

    링크가 살아 있는 내 초대만 된다(아직 수락·취소 안 됨, 링크 안 지남, PIN 5번 틀려 잠기지 않음). 아니면 404 → 링크 바꾸기.
    틀린 횟수는 그대로 둔다: 0으로 돌리면 링크를 가진 사람이 PIN을 받을 때마다 5번씩 더 맞혀 볼 수 있다.
    """
    pin = new_pin()
    async with in_transaction():
        invite = await _pending(owner.id).filter(id=invite_id).select_for_update().first()
        if invite is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=PIN_RENEW_NOT_ALLOWED_MESSAGE)
        invite.pin_hash = hash_pin(invite.token_hash, pin)
        invite.pin_expires_at = min(_pin_deadline(), invite.expires_at)
        await invite.save(update_fields=["pin_hash", "pin_expires_at"])
    return InvitePinResponse(
        invite_id=invite.id, pin=pin, pin_expires_at=invite.pin_expires_at, expires_at=invite.expires_at
    )


async def list_pending_invites(owner: Guardian) -> list[InviteSummary]:
    invites = await _pending(owner.id).order_by("id")
    return [
        InviteSummary(
            invite_id=i.id,
            created_at=i.created_at,
            expires_at=i.expires_at,
            pin_expires_at=i.pin_expires_at,
            children=[_summary(c) for c in await _invite_children(i.id, owner.id)],
        )
        for i in invites
    ]


async def revoke_invite(owner: Guardian, invite_id: int) -> None:
    updated = await ChildInvite.filter(
        id=invite_id, inviter_id=owner.id, accepted_at__isnull=True, revoked_at__isnull=True
    ).update(revoked_at=now())
    if not updated:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=PENDING_INVITE_NOT_FOUND_MESSAGE)


# ------------------------------------------------------------------ 부보호자: 미리보기·수락


def _check_usable(invite: ChildInvite | None) -> ChildInvite:
    if invite is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=INVITE_NOT_FOUND_MESSAGE)
    if invite.revoked_at is not None:
        raise HTTPException(status_code=status.HTTP_410_GONE, detail=INVITE_REVOKED_MESSAGE)
    if invite.accepted_at is not None:
        raise HTTPException(status_code=status.HTTP_410_GONE, detail=INVITE_USED_MESSAGE)
    if invite.expires_at <= now():
        raise HTTPException(status_code=status.HTTP_410_GONE, detail=INVITE_EXPIRED_MESSAGE)
    if invite.pin_failed_count >= MAX_PIN_ATTEMPTS:
        raise HTTPException(status_code=status.HTTP_410_GONE, detail=INVITE_PIN_LOCKED_MESSAGE)
    return invite


async def _usable_children(invite: ChildInvite) -> list[Child]:
    children = await _invite_children(invite.id, invite.inviter_id)  # type: ignore[attr-defined]
    if not children:  # 고른 아이가 모두 삭제된 경우
        raise HTTPException(status_code=status.HTTP_410_GONE, detail=INVITE_NO_CHILDREN_MESSAGE)
    return children


async def preview_invite(token: str) -> InvitePreviewResponse:
    invite = _check_usable(await ChildInvite.get_or_none(token_hash=hash_token(token)).prefetch_related("inviter"))
    children = await _usable_children(invite)
    # PIN 확인 전이라 아이 이름은 내려 주지 않는다 (수 만)
    return InvitePreviewResponse(
        inviter_name=invite.inviter.name, child_count=len(children), expires_at=invite.expires_at
    )


async def _link(invite: ChildInvite, guardian: Guardian) -> tuple[Guardian, list[Child]]:
    """PIN까지 맞은 초대로 부보호자를 연결한다. 트랜잭션 안에서 부른다."""
    owner_id = invite.inviter_id  # type: ignore[attr-defined]
    # 주보호자 행을 잠가, 서로 다른 링크가 동시에 수락돼도 부보호자 수 확인과 연결이 한 번에 하나씩 일어나게 한다
    owner = await Guardian.filter(id=owner_id).select_for_update().first()
    if owner is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=INVITE_NOT_FOUND_MESSAGE)
    children = await _usable_children(invite)

    already = set(
        await ChildCaregiver.filter(guardian_id=guardian.id, child_id__in=[c.id for c in children]).values_list(
            "child_id", flat=True
        )
    )
    new = [c for c in children if c.id not in already]
    if not new:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=ALREADY_LINKED_MESSAGE)
    caregivers = await _caregiver_ids(owner_id)
    if guardian.id not in caregivers and len(caregivers) >= MAX_CAREGIVERS_PER_GUARDIAN:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=TOO_MANY_CAREGIVERS_MESSAGE)

    await ChildCaregiver.bulk_create([ChildCaregiver(child_id=c.id, guardian_id=guardian.id) for c in new])
    invite.accepted_at = now()
    invite.accepted_by_id = guardian.id  # type: ignore[attr-defined]
    await invite.save(update_fields=["accepted_at", "accepted_by_id"])
    return owner, children


async def accept_invite(token: str, pin: str, guardian: Guardian) -> InviteAcceptResponse:
    remaining: int | None = None  # PIN이 틀렸을 때 남은 횟수
    try:
        async with in_transaction():
            invite = _check_usable(await ChildInvite.filter(token_hash=hash_token(token)).select_for_update().first())
            if invite.inviter_id == guardian.id:  # type: ignore[attr-defined]
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=OWN_CHILD_MESSAGE)
            # PIN이 지났으면 맞는지 보지 않고 거절한다. 틀린 횟수에도 넣지 않는다 (보호자가 PIN만 새로 주면 같은 링크로 된다).
            if invite.pin_expires_at <= now():
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=INVITE_PIN_EXPIRED_MESSAGE)
            if hmac.compare_digest(invite.pin_hash, hash_pin(invite.token_hash, pin)):
                owner, children = await _link(invite, guardian)
            else:
                # 틀린 횟수는 남겨야 한다: 여기서 예외를 던지면 롤백되므로, 저장하고 트랜잭션을 끝낸 뒤 알린다
                invite.pin_failed_count += 1
                await invite.save(update_fields=["pin_failed_count"])
                remaining = MAX_PIN_ATTEMPTS - invite.pin_failed_count
    except IntegrityError as err:
        # 서로 다른 두 링크로 같은 사람이 같은 아이에 동시에 연결되는 경우 (unique child+guardian)
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=ALREADY_LINKED_MESSAGE) from err
    if remaining is not None:
        if remaining <= 0:
            raise HTTPException(status_code=status.HTTP_410_GONE, detail=INVITE_PIN_LOCKED_MESSAGE)
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=wrong_pin_message(remaining))
    return InviteAcceptResponse(inviter_name=owner.name, children=[_summary(c) for c in children])


# ------------------------------------------------------------------ 주보호자: 부보호자 목록·보여 줄 아이 바꾸기·해제


async def _caregiver_response(owner_id: int, caregiver_id: int) -> CaregiverResponse | None:
    rows = (
        await ChildCaregiver.filter(guardian_id=caregiver_id, child__guardian_id=owner_id)
        .order_by("child_id")
        .prefetch_related("child", "guardian")
    )
    if not rows:
        return None
    first_linked: datetime = min(r.created_at for r in rows)
    return CaregiverResponse(
        guardian_id=caregiver_id,
        name=rows[0].guardian.name,
        linked_at=first_linked,
        children=[_summary(r.child) for r in rows],
    )


async def list_caregivers(owner: Guardian) -> list[CaregiverResponse]:
    """내 부보호자들 — 처음 연결된 순서대로, 각자에게 보여 주는 아이와 함께."""
    rows = (
        await ChildCaregiver.filter(child__guardian_id=owner.id)
        .order_by("created_at", "id")
        .values_list("guardian_id", flat=True)
    )
    ordered = list(dict.fromkeys(int(r) for r in rows))
    responses = [await _caregiver_response(owner.id, cid) for cid in ordered]
    return [r for r in responses if r is not None]


async def set_caregiver_children(owner: Guardian, caregiver_id: int, child_ids: list[int]) -> CaregiverResponse:
    """이 부보호자에게 보여 줄 아이를 고른 아이들로 바꾼다 (더하기·빼기). 이미 연결된 부보호자만 (아니면 404)."""
    children = await _my_children(owner, child_ids)
    async with in_transaction():
        await Guardian.filter(id=owner.id).select_for_update().first()
        if caregiver_id not in await _caregiver_ids(owner.id):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=CAREGIVER_NOT_FOUND_MESSAGE)
        wanted = {c.id for c in children}
        current = set(
            await ChildCaregiver.filter(guardian_id=caregiver_id, child__guardian_id=owner.id).values_list(
                "child_id", flat=True
            )
        )
        if removed := current - wanted:
            await ChildCaregiver.filter(guardian_id=caregiver_id, child_id__in=list(removed)).delete()
            await delete_messages_of(caregiver_id, removed)
        if added := wanted - current:
            await ChildCaregiver.bulk_create(
                [ChildCaregiver(child_id=cid, guardian_id=caregiver_id) for cid in sorted(added)]
            )
    response = await _caregiver_response(owner.id, caregiver_id)
    assert response is not None
    return response


async def remove_caregiver_from_all(owner: Guardian, caregiver_id: int) -> None:
    """이 부보호자와의 연결을 모두 끊는다 (내 모든 아이에서)."""
    child_ids = await Child.filter(guardian_id=owner.id).values_list("id", flat=True)
    async with in_transaction():
        deleted = await ChildCaregiver.filter(guardian_id=caregiver_id, child_id__in=list(child_ids)).delete()
        if not deleted:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=CAREGIVER_NOT_FOUND_MESSAGE)
        await delete_messages_of(caregiver_id, child_ids)  # type: ignore[arg-type]


async def remove_caregiver(child_id: int, caregiver_guardian_id: int, requester: Guardian) -> None:
    """아이 하나에서 연결 해제 — 주보호자는 누구든, 부보호자는 자기 자신만(공유 그만 받기). 그 밖은 모두 404."""
    is_owner = await Child.exists(id=child_id, guardian_id=requester.id)
    if not is_owner and requester.id != caregiver_guardian_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=CAREGIVER_NOT_FOUND_MESSAGE)
    async with in_transaction():
        deleted = await ChildCaregiver.filter(child_id=child_id, guardian_id=caregiver_guardian_id).delete()
        if not deleted:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=CAREGIVER_NOT_FOUND_MESSAGE)
        await delete_messages_of(caregiver_guardian_id, [child_id])
