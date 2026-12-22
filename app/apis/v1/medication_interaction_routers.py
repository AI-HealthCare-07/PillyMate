from typing import Annotated, Literal

from fastapi import APIRouter, Query, status

from app.dependencies.ownership import SharedChild
from app.dtos.medication_interactions import MedicationInteractionsResponse
from app.services.medication_interactions import check_child_interactions

medication_interaction_router = APIRouter(tags=["medication-interactions"])


@medication_interaction_router.get(
    "/children/{child_id}/medication-interactions",
    response_model=MedicationInteractionsResponse,
    status_code=status.HTTP_200_OK,
)
async def get_medication_interactions(
    child: SharedChild,
    dur: Annotated[
        Literal["wait", "cached"], Query(description="cached: 식약처 DUR을 기다리지 않고 바로 답한다")
    ] = "wait",
) -> MedicationInteractionsResponse:
    """지금 먹는 처방끼리 같은 성분·DUR 병용금기·DUR 효능군 중복. 함께 돌보는 보호자도 볼 수 있다. 남의 아이는 404.

    dur=cached면 받아 둔 DUR 결과만 쓴다. 없으면 dur_checked=false이고 같은 성분만 확인한 결과다(화면이 먼저 보여 줄 때)."""
    return await check_child_interactions(child, dur_cached_only=dur == "cached")
