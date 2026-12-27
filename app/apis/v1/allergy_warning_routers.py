from fastapi import APIRouter, status

from app.dependencies.ownership import SharedChild
from app.dtos.allergy_warnings import AllergyWarningsResponse
from app.services.allergy_warnings import check_child_allergies

allergy_warning_router = APIRouter(tags=["allergy-warnings"])


@allergy_warning_router.get(
    "/children/{child_id}/allergy-warnings",
    response_model=AllergyWarningsResponse,
    status_code=status.HTTP_200_OK,
)
async def get_allergy_warnings(child: SharedChild) -> AllergyWarningsResponse:
    """지금 쓰는 약(처방 약·집 약) 중 아이 알레르기에 걸리는 약. 함께 돌보는 보호자도 볼 수 있다. 남의 아이는 404."""
    return await check_child_allergies(child)
