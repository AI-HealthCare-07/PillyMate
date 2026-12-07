"""부보호자 공유 (REQ-UX-001) — 1회용 초대 링크·QR로 아이를 다른 보호자 계정에 연결한다.

흐름
1. 주보호자: POST /children/{child_id}/invites → token, invite_url 받음 (프론트가 invite_url로 QR 생성)
2. 부보호자: 링크를 열고 로그인(없으면 가입) → POST /invites/preview {token}로 누가 어떤 아이를 공유했는지 확인
3. 부보호자: POST /invites/accept {token} → 연결 완료. 링크는 다시 못 쓴다(1회용)
4. 주보호자: 연결된 부보호자 목록 보기·연결 해제, 보내 둔 초대 취소. 부보호자는 스스로 연결을 끊을 수 있다.

보안 원칙
- 토큰은 secrets.token_urlsafe(32)(256비트)로 만들고, DB에는 SHA-256 해시만 저장한다. DB가 유출돼도 링크를 쓸 수 없다.
- 없는 토큰은 404, 만료·사용·취소된 토큰은 410으로 구분해 화면이 "새 링크를 요청하세요"를 보여 줄 수 있게 한다.
- 토큰이 접속 기록(nginx access log)에 남지 않게 한다.
  - 링크는 {FRONTEND_BASE_URL}/invite#{token}: '#' 뒤는 브라우저가 서버로 보내지 않는다.
  - 미리보기·수락 API는 토큰을 URL 경로가 아니라 요청 본문으로 받는다.
- 수락은 초대 행과 아이 행을 잠그고(select_for_update) 처리한다.
  - 같은 링크를 두 사람이 동시에 눌러도 한 명만 연결된다.
  - 서로 다른 링크를 동시에 수락해도 부보호자 수 제한(5명)을 넘지 않는다.
"""

import hashlib
import secrets
from datetime import timedelta

from fastapi import HTTPException, status
from tortoise.exceptions import IntegrityError
from tortoise.timezone import now
from tortoise.transactions import in_transaction

from app.core import config
from app.dtos.child_shares import (
    CaregiverResponse,
    InviteAcceptResponse,
    InviteCreateResponse,
    InvitePreviewResponse,
    InviteSummary,
)
from app.models.child_shares import ChildCaregiver, ChildInvite
from app.models.children import Child
from app.models.guardians import Guardian

MAX_CAREGIVERS_PER_CHILD = 5
MAX_PENDING_INVITES_PER_CHILD = 5

INVITE_NOT_FOUND_MESSAGE = "초대 링크를 찾을 수 없어요. 주소를 다시 확인해 주세요."
INVITE_EXPIRED_MESSAGE = "만료된 초대 링크예요. 보호자에게 새 링크를 요청해 주세요."
INVITE_USED_MESSAGE = "이미 사용된 초대 링크예요. 보호자에게 새 링크를 요청해 주세요."
INVITE_REVOKED_MESSAGE = "취소된 초대 링크예요. 보호자에게 새 링크를 요청해 주세요."
OWN_CHILD_MESSAGE = "내 아이의 초대 링크는 수락할 수 없어요."
ALREADY_LINKED_MESSAGE = "이미 연결된 아이예요."
TOO_MANY_CAREGIVERS_MESSAGE = f"한 아이에 부보호자는 {MAX_CAREGIVERS_PER_CHILD}명까지 연결할 수 있어요."
TOO_MANY_INVITES_MESSAGE = (
    f"아직 수락되지 않은 초대가 {MAX_PENDING_INVITES_PER_CHILD}개예요. 쓰지 않는 초대를 취소한 뒤 다시 만들어 주세요."
)
CAREGIVER_NOT_FOUND_MESSAGE = "연결된 부보호자를 찾을 수 없어요."
PENDING_INVITE_NOT_FOUND_MESSAGE = "취소할 초대를 찾을 수 없어요."


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def invite_url(token: str) -> str:
    """'#' 뒤(fragment)는 브라우저가 서버로 보내지 않아 접속 기록에 남지 않는다. 화면은 location.hash로 읽는다."""
    return f"{config.FRONTEND_BASE_URL.rstrip('/')}/invite#{token}"


def _pending(child_id: int):  # type: ignore[no-untyped-def]
    return ChildInvite.filter(
        child_id=child_id, accepted_at__isnull=True, revoked_at__isnull=True, expires_at__gt=now()
    )


# ------------------------------------------------------------------ 주보호자: 초대 만들기·목록·취소


async def create_invite(child: Child, inviter: Guardian) -> InviteCreateResponse:
    """child는 MyChild(주보호자 확인 완료). 원문 토큰은 응답으로 한 번만 내려 준다."""
    if await ChildCaregiver.filter(child_id=child.id).count() >= MAX_CAREGIVERS_PER_CHILD:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=TOO_MANY_CAREGIVERS_MESSAGE)
    if await _pending(child.id).count() >= MAX_PENDING_INVITES_PER_CHILD:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=TOO_MANY_INVITES_MESSAGE)

    token = secrets.token_urlsafe(32)
    invite = await ChildInvite.create(
        child_id=child.id,
        inviter_id=inviter.id,
        token_hash=hash_token(token),
        expires_at=now() + timedelta(hours=config.CHILD_INVITE_EXPIRE_HOURS),
    )
    return InviteCreateResponse(
        invite_id=invite.id, token=token, invite_url=invite_url(token), expires_at=invite.expires_at
    )


async def list_pending_invites(child: Child) -> list[InviteSummary]:
    invites = await _pending(child.id).order_by("id")
    return [InviteSummary(invite_id=i.id, created_at=i.created_at, expires_at=i.expires_at) for i in invites]


async def revoke_invite(child: Child, invite_id: int) -> None:
    updated = await ChildInvite.filter(
        id=invite_id, child_id=child.id, accepted_at__isnull=True, revoked_at__isnull=True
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
    return invite


async def preview_invite(token: str) -> InvitePreviewResponse:
    invite = _check_usable(
        await ChildInvite.get_or_none(token_hash=hash_token(token)).prefetch_related("child", "inviter")
    )
    return InvitePreviewResponse(
        child_name=invite.child.name, inviter_name=invite.inviter.name, expires_at=invite.expires_at
    )


async def accept_invite(token: str, guardian: Guardian) -> InviteAcceptResponse:
    try:
        async with in_transaction():
            invite = _check_usable(await ChildInvite.filter(token_hash=hash_token(token)).select_for_update().first())
            # 아이 행도 잠가, 서로 다른 링크가 동시에 수락돼도 부보호자 수 확인과 연결이 한 번에 하나씩 일어나게 한다
            child = await Child.filter(id=invite.child_id).select_for_update().first()  # type: ignore[attr-defined]
            if child is None:  # 수락 직전에 아이가 삭제된 경우
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=INVITE_NOT_FOUND_MESSAGE)
            if child.guardian_id == guardian.id:  # type: ignore[attr-defined]
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=OWN_CHILD_MESSAGE)
            if await ChildCaregiver.exists(child_id=child.id, guardian_id=guardian.id):
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=ALREADY_LINKED_MESSAGE)
            if await ChildCaregiver.filter(child_id=child.id).count() >= MAX_CAREGIVERS_PER_CHILD:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=TOO_MANY_CAREGIVERS_MESSAGE)

            await ChildCaregiver.create(child_id=child.id, guardian_id=guardian.id)
            invite.accepted_at = now()
            invite.accepted_by_id = guardian.id  # type: ignore[attr-defined]
            await invite.save(update_fields=["accepted_at", "accepted_by_id"])
    except IntegrityError as err:
        # 서로 다른 두 링크로 같은 사람이 동시에 연결되는 경우 (unique child+guardian)
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=ALREADY_LINKED_MESSAGE) from err
    return InviteAcceptResponse(child_id=child.id, child_name=child.name)


# ------------------------------------------------------------------ 연결 목록·해제


async def list_caregivers(child: Child) -> list[CaregiverResponse]:
    rows = await ChildCaregiver.filter(child_id=child.id).order_by("id").prefetch_related("guardian")
    return [CaregiverResponse(guardian_id=r.guardian.id, name=r.guardian.name, linked_at=r.created_at) for r in rows]


async def remove_caregiver(child_id: int, caregiver_guardian_id: int, requester: Guardian) -> None:
    """주보호자는 누구든 해제할 수 있고, 부보호자는 자기 연결만 끊을 수 있다. 그 밖은 모두 404."""
    is_owner = await Child.exists(id=child_id, guardian_id=requester.id)
    if not is_owner and requester.id != caregiver_guardian_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=CAREGIVER_NOT_FOUND_MESSAGE)
    deleted = await ChildCaregiver.filter(child_id=child_id, guardian_id=caregiver_guardian_id).delete()
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=CAREGIVER_NOT_FOUND_MESSAGE)
