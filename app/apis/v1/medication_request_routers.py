from datetime import date

from fastapi import APIRouter, status

from app.dependencies.ownership import MyPrescription
from app.dtos.medication_request import MedicationRequestResponse
from app.services.medication_request import get_medication_request

medication_request_router = APIRouter(tags=["prescriptions"])


@medication_request_router.get(
    "/prescriptions/{prescription_id}/medication-request",
    response_model=MedicationRequestResponse,
    status_code=status.HTTP_200_OK,
    responses={
        404: {"description": "없거나 내 처방전이 아님"},
        409: {"description": "확정하지 않은 처방"},
    },
)
async def get_prescription_medication_request(
    prescription: MyPrescription, request_date: date | None = None
) -> MedicationRequestResponse:
    """투약의뢰서 — 확정한 처방 값으로 어린이집·유치원 투약의뢰서 칸을 채워 돌려준다. 서버는 저장하지 않는다.

    request_date: 의뢰하는 날 (없으면 오늘, KST). 아이 나이를 이 날로 계산한다.
    """
    return await get_medication_request(prescription, request_date)
