"""부보호자 공유 (REQ-UX-001): 1회용 초대 링크·QR로 아이를 다른 보호자 계정에 연결한다."""

from fastapi import APIRouter, Response, status

from app.dependencies.ownership import MyChild
from app.dependencies.security import CurrentGuardian
from app.dtos.child_shares import (
    CaregiverResponse,
    InviteAcceptResponse,
    InviteCreateResponse,
    InvitePreviewResponse,
    InviteSummary,
    InviteTokenRequest,
)
from app.services.child_shares import (
    accept_invite,
    create_invite,
    list_caregivers,
    list_pending_invites,
    preview_invite,
    remove_caregiver,
    revoke_invite,
)

child_share_router = APIRouter(tags=["child-shares"])


# ------------------------------------------------------------------ 주보호자 전용
@child_share_router.post(
    "/children/{child_id}/invites", response_model=InviteCreateResponse, status_code=status.HTTP_201_CREATED
)
async def post_invite(child: MyChild, guardian: CurrentGuardian) -> InviteCreateResponse:
    """초대 링크 만들기 — 내 아이만(남의 아이 404). 1회용, 기본 24시간. 프론트는 invite_url로 QR을 그린다."""
    return await create_invite(child, guardian)


@child_share_router.get(
    "/children/{child_id}/invites", response_model=list[InviteSummary], status_code=status.HTTP_200_OK
)
async def get_invites(child: MyChild) -> list[InviteSummary]:
    """아직 쓰이지 않은 초대 목록 (수락·취소·만료된 것은 빠짐). 링크 원문은 다시 볼 수 없다."""
    return await list_pending_invites(child)


@child_share_router.delete("/children/{child_id}/invites/{invite_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_invite(child: MyChild, invite_id: int) -> Response:
    """보낸 초대 취소 — 취소한 링크를 열면 410."""
    await revoke_invite(child, invite_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@child_share_router.get(
    "/children/{child_id}/caregivers", response_model=list[CaregiverResponse], status_code=status.HTTP_200_OK
)
async def get_caregivers(child: MyChild) -> list[CaregiverResponse]:
    """연결된 부보호자 목록 — 내 아이만."""
    return await list_caregivers(child)


@child_share_router.delete("/children/{child_id}/caregivers/{guardian_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_caregiver(child_id: int, guardian_id: int, guardian: CurrentGuardian) -> Response:
    """연결 해제 — 주보호자는 누구든, 부보호자는 자기 자신만(공유 그만 받기). 그 밖은 404."""
    await remove_caregiver(child_id, guardian_id, guardian)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ------------------------------------------------------------------ 링크를 받은 사람
# 토큰은 URL 경로가 아니라 본문으로 받는다 (nginx 접속 기록에 원문 토큰이 남지 않게, #109 리뷰).
# 조회지만 본문이 필요해서 POST로 둔다.
@child_share_router.post("/invites/preview", response_model=InvitePreviewResponse, status_code=status.HTTP_200_OK)
async def post_invite_preview(data: InviteTokenRequest, guardian: CurrentGuardian) -> InvitePreviewResponse:
    """수락 전 확인 화면용. 로그인 필요. 없는 링크 404, 만료·사용·취소된 링크 410."""
    return await preview_invite(data.token)


@child_share_router.post("/invites/accept", response_model=InviteAcceptResponse, status_code=status.HTTP_200_OK)
async def post_accept(data: InviteTokenRequest, guardian: CurrentGuardian) -> InviteAcceptResponse:
    """초대 수락 → 부보호자로 연결. 내 아이 링크 400, 이미 연결 409, 만료·사용·취소 410."""
    return await accept_invite(data.token, guardian)
