from datetime import date
from typing import Annotated

from fastapi import APIRouter, Query, Response, status

from app.dependencies.ownership import SharedChild, SharedPrescription
from app.dependencies.security import CurrentGuardian
from app.dtos.medication_as_needed import AsNeededDoseRequest, AsNeededDoseResponse
from app.services.medication_as_needed import delete_as_needed, list_child_as_needed, record_as_needed

medication_as_needed_router = APIRouter(tags=["doses"])


@medication_as_needed_router.get(
    "/children/{child_id}/as-needed-doses", response_model=list[AsNeededDoseResponse], status_code=status.HTTP_200_OK
)
async def get_child_as_needed(
    child: SharedChild,
    guardian: CurrentGuardian,
    date_from: Annotated[date | None, Query(alias="from")] = None,
    date_to: Annotated[date | None, Query(alias="to")] = None,
) -> list[AsNeededDoseResponse]:
    """아이의 필요시 약 복용 기록 (from·to는 한국 날짜, 선택, 양 끝 포함). 남의 아이는 404."""
    return await list_child_as_needed(child, date_from, date_to, guardian.id)


@medication_as_needed_router.post(
    "/prescriptions/{prescription_id}/as-needed-doses",
    response_model=AsNeededDoseResponse,
    status_code=status.HTTP_201_CREATED,
)
async def post_as_needed(
    prescription: SharedPrescription, data: AsNeededDoseRequest, guardian: CurrentGuardian
) -> AsNeededDoseResponse:
    """필요시 약을 지금 먹였다고 기록. 확정 전 409, 필요시 약이 아니거나 이 처방에 없는 약 422, 남의 처방 404."""
    return await record_as_needed(prescription, data, guardian)


@medication_as_needed_router.delete("/as-needed-doses/{log_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_as_needed_log(log_id: int, guardian: CurrentGuardian) -> Response:
    """잘못 남긴 필요시 약 기록 지우기. 남의 기록은 404."""
    await delete_as_needed(log_id, guardian)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
