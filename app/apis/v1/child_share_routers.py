"""부보호자 공유 (REQ-UX-001): 1회용 초대 링크·QR로 다른 보호자 계정에 아이를 보여 준다.

초대는 보호자 단위로 한 번, 볼 아이는 주보호자가 고른다. 주보호자는 나중에 보여 줄 아이를 바꿀 수 있다.
"""

from fastapi import APIRouter, Response, status

from app.dependencies.security import CurrentGuardian
from app.dtos.child_shares import (
    CaregiverResponse,
    ChildIdsRequest,
    InviteAcceptRequest,
    InviteAcceptResponse,
    InviteCreateResponse,
    InvitePinResponse,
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
    reissue_invite,
    reissue_pin,
    remove_caregiver,
    remove_caregiver_from_all,
    revoke_invite,
    set_caregiver_children,
)

child_share_router = APIRouter(tags=["child-shares"])


# ------------------------------------------------------------------ 주보호자: 초대
@child_share_router.post(
    "/caregivers/invites", response_model=InviteCreateResponse, status_code=status.HTTP_201_CREATED
)
async def post_invite(data: ChildIdsRequest, guardian: CurrentGuardian) -> InviteCreateResponse:
    """초대 링크 만들기 — 보여 줄 내 아이들을 골라서(1명 이상). 1회용, 링크 1시간·PIN 10분. 프론트는 invite_url로 QR을 그린다.

    남의 아이가 섞이면 404, 부보호자 5명·대기 초대 5개가 차면 409.
    """
    return await create_invite(guardian, data.child_ids)


@child_share_router.post(
    "/caregivers/invites/{invite_id}/reissue", response_model=InviteCreateResponse, status_code=status.HTTP_201_CREATED
)
async def post_invite_reissue(invite_id: int, data: ChildIdsRequest, guardian: CurrentGuardian) -> InviteCreateResponse:
    """링크 바꾸기 — 이전 링크·PIN은 바로 못 쓰게 하고, 고른 아이들로 새 링크(1시간)·PIN(10분)을 발급한다.

    아직 수락·취소되지 않은 내 초대만(링크가 만료된 초대, PIN이 잠긴 초대도 됨), 아니면 404. 부보호자 5명이 다 찼으면 409.
    """
    return await reissue_invite(guardian, invite_id, data.child_ids)


@child_share_router.post(
    "/caregivers/invites/{invite_id}/pin", response_model=InvitePinResponse, status_code=status.HTTP_201_CREATED
)
async def post_invite_pin(invite_id: int, guardian: CurrentGuardian) -> InvitePinResponse:
    """PIN만 새로 받기 — 링크는 그대로, 새 PIN(10분). 이전 PIN은 바로 못 쓴다. 틀린 횟수는 그대로 쌓인다.

    링크가 살아 있는 내 초대만(수락·취소·링크 만료·PIN 5번 틀림이면 404 → 링크 바꾸기).
    """
    return await reissue_pin(guardian, invite_id)


@child_share_router.get("/caregivers/invites", response_model=list[InviteSummary], status_code=status.HTTP_200_OK)
async def get_invites(guardian: CurrentGuardian) -> list[InviteSummary]:
    """아직 쓰이지 않은 초대 목록 (수락·취소·링크 만료·잠긴 것은 빠짐). 링크·PIN 원문은 다시 볼 수 없다(PIN은 새로 받기)."""
    return await list_pending_invites(guardian)


@child_share_router.delete("/caregivers/invites/{invite_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_invite(invite_id: int, guardian: CurrentGuardian) -> Response:
    """보낸 초대 취소 — 취소한 링크를 열면 410."""
    await revoke_invite(guardian, invite_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ------------------------------------------------------------------ 주보호자: 부보호자 관리
@child_share_router.get("/caregivers", response_model=list[CaregiverResponse], status_code=status.HTTP_200_OK)
async def get_caregivers(guardian: CurrentGuardian) -> list[CaregiverResponse]:
    """내 부보호자 목록 — 각자에게 보여 주는 아이와 함께. 없으면 []."""
    return await list_caregivers(guardian)


@child_share_router.put(
    "/caregivers/{guardian_id}/children", response_model=CaregiverResponse, status_code=status.HTTP_200_OK
)
async def put_caregiver_children(
    guardian_id: int, data: ChildIdsRequest, guardian: CurrentGuardian
) -> CaregiverResponse:
    """이 부보호자에게 보여 줄 아이 바꾸기 (고른 아이들로 덮어쓰기 — 새로 등록한 아이 더하기, 빼기).

    내 부보호자가 아니거나 남의 아이가 섞이면 404. 모두 빼려면 DELETE /caregivers/{guardian_id}.
    """
    return await set_caregiver_children(guardian, guardian_id, data.child_ids)


@child_share_router.delete("/caregivers/{guardian_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_caregiver_all(guardian_id: int, guardian: CurrentGuardian) -> Response:
    """이 부보호자와 연결 모두 끊기 (내 모든 아이에서). 내 부보호자가 아니면 404."""
    await remove_caregiver_from_all(guardian, guardian_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@child_share_router.delete("/children/{child_id}/caregivers/{guardian_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_caregiver(child_id: int, guardian_id: int, guardian: CurrentGuardian) -> Response:
    """아이 하나에서 연결 해제 — 주보호자는 누구든, 부보호자는 자기 자신만(공유 그만 받기). 그 밖은 404."""
    await remove_caregiver(child_id, guardian_id, guardian)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ------------------------------------------------------------------ 링크를 받은 사람
# 토큰은 URL 경로가 아니라 본문으로 받는다 (nginx 접속 기록에 원문 토큰이 남지 않게, #109 리뷰).
@child_share_router.post("/invites/preview", response_model=InvitePreviewResponse, status_code=status.HTTP_200_OK)
async def post_invite_preview(data: InviteTokenRequest, guardian: CurrentGuardian) -> InvitePreviewResponse:
    """수락 전 확인 화면용 (보낸 사람, 아이 수 — 이름은 수락 뒤에만). 로그인 필요. 없는 링크 404, 만료·사용·취소된 링크 410."""
    return await preview_invite(data.token)


@child_share_router.post("/invites/accept", response_model=InviteAcceptResponse, status_code=status.HTTP_200_OK)
async def post_accept(data: InviteAcceptRequest, guardian: CurrentGuardian) -> InviteAcceptResponse:
    """초대 수락 (링크 토큰 + PIN 6자리) → 고른 아이들을 볼 수 있게 된다.

    내 링크·PIN 틀림(남은 횟수 안내)·PIN 시간 지남 400, 모두 이미 공유받음·5명 초과 409, 링크 만료·사용·취소·PIN 5번 틀림 410.
    """
    return await accept_invite(data.token, data.pin, guardian)
