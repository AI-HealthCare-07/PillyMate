from fastapi import APIRouter, BackgroundTasks, Response, status

from app.dependencies.ownership import SharedChild
from app.dependencies.security import CurrentGuardian
from app.dtos.home_medications import (
    HomeMedicationCreateRequest,
    HomeMedicationResponse,
    HomeMedicationTipsResponse,
    HomeMedicationUpdateRequest,
)
from app.services.home_medications import (
    create_home_medication,
    delete_home_medication,
    list_home_medication_tips,
    list_home_medications,
    update_home_medication,
)
from app.services.medication_interactions import warm_interactions

home_medication_router = APIRouter(tags=["home-medications"])
BASE = "/children/{child_id}/home-medications"


@home_medication_router.get(BASE, response_model=list[HomeMedicationResponse], status_code=status.HTTP_200_OK)
async def get_home_medications(child: SharedChild) -> list[HomeMedicationResponse]:
    """집에서 함께 먹이는 약 (먹이는 중인 약 먼저). 남의 아이는 404."""
    return await list_home_medications(child)


@home_medication_router.get(
    BASE + "/tips", response_model=list[HomeMedicationTipsResponse], status_code=status.HTTP_200_OK
)
async def get_home_medication_tips(child: SharedChild) -> list[HomeMedicationTipsResponse]:
    """오늘 쓰는 중인 집 약의 주의점(공식 자료 문장과 출처). 횟수·간격은 넣지 않는다. 남의 아이는 404."""
    return await list_home_medication_tips(child)


@home_medication_router.post(BASE, response_model=HomeMedicationResponse, status_code=status.HTTP_201_CREATED)
async def post_home_medication(
    child: SharedChild, data: HomeMedicationCreateRequest, guardian: CurrentGuardian, background: BackgroundTasks
) -> HomeMedicationResponse:
    """집에서 먹이는 약 적기. 동의 절차가 끝나지 않은 아이는 403, 시작일이 오늘보다 뒤면 422."""
    row = await create_home_medication(child, data, guardian)
    background.add_task(warm_interactions, child.id)  # 챗봇이 바로 답할 수 있게 식약처 확인을 미리 받아 둔다
    return row


@home_medication_router.patch(
    BASE + "/{home_medication_id}", response_model=HomeMedicationResponse, status_code=status.HTTP_200_OK
)
async def patch_home_medication(
    child: SharedChild, home_medication_id: int, data: HomeMedicationUpdateRequest
) -> HomeMedicationResponse:
    """그만 먹인 날 적기(null이면 다시 먹이는 중). 시작일보다 앞이면 422, 이 아이의 약이 아니면 404."""
    return await update_home_medication(child, home_medication_id, data)


@home_medication_router.delete(BASE + "/{home_medication_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_home_medication(child: SharedChild, home_medication_id: int) -> Response:
    """잘못 적은 약 지우기. 이 아이의 약이 아니면 404."""
    await delete_home_medication(child, home_medication_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
