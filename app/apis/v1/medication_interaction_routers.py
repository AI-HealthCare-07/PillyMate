from fastapi import APIRouter, status

from app.dependencies.ownership import SharedChild
from app.dtos.medication_interactions import MedicationInteractionsResponse
from app.services.medication_interactions import check_child_interactions

medication_interaction_router = APIRouter(tags=["medication-interactions"])


@medication_interaction_router.get(
    "/children/{child_id}/medication-interactions",
    response_model=MedicationInteractionsResponse,
    status_code=status.HTTP_200_OK,
)
async def get_medication_interactions(child: SharedChild) -> MedicationInteractionsResponse:
    """지금 먹는 처방끼리 같은 성분·DUR 병용금기·DUR 효능군 중복. 함께 돌보는 보호자도 볼 수 있다. 남의 아이는 404."""
    return await check_child_interactions(child)
