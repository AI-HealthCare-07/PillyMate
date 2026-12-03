from fastapi import APIRouter, Response, status

from app.dependencies.security import CurrentGuardian
from app.dtos.guardians import MeResponse, WithdrawRequest
from app.services.guardians import withdraw_guardian

me_router = APIRouter(prefix="/me", tags=["me"])


@me_router.get("", response_model=MeResponse, status_code=status.HTTP_200_OK)
async def get_me(guardian: CurrentGuardian) -> MeResponse:
    """A2. 내 정보 (저장된 토큰이 유효한지 확인할 때 사용, 401이면 로그인 화면으로)"""
    return MeResponse(
        guardian_id=guardian.id,
        email=guardian.email,
        name=guardian.name,
        birth_date=guardian.birth_date,
        gender=guardian.gender,
        phone_number=guardian.phone_number,
        created_at=guardian.created_at,
    )


@me_router.delete("", status_code=status.HTTP_204_NO_CONTENT)
async def withdraw(guardian: CurrentGuardian, data: WithdrawRequest) -> Response:
    """회원 탈퇴. 비밀번호가 틀리면 400(아무것도 지우지 않음), 데모 계정은 403. 기존 토큰은 이후 401."""
    await withdraw_guardian(guardian, data.password)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
