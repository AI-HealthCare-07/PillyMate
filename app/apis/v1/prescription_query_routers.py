from fastapi import APIRouter, status

from app.dependencies.ownership import SharedChild, SharedPrescription
from app.dependencies.security import CurrentGuardian
from app.dtos.prescription_query import PrescriptionDetailResponse, PrescriptionSummaryResponse
from app.services.prescription_query import get_prescription_detail, list_child_prescriptions

prescription_query_router = APIRouter(tags=["prescriptions"])


@prescription_query_router.get(
    "/prescriptions/{prescription_id}",
    response_model=PrescriptionDetailResponse,
    status_code=status.HTTP_200_OK,
    responses={404: {"description": "없거나 내(공유받은) 처방전이 아님"}},
)
async def get_prescription(prescription: SharedPrescription, guardian: CurrentGuardian) -> PrescriptionDetailResponse:
    """6. 처방전 상세 — OCR로 읽은 약 목록과 원본 사진 주소(7일이 지나면 null).

    부보호자도 볼 수 있지만 원본 사진 주소는 주보호자에게만 내려 준다(부보호자는 항상 null).
    """
    is_owner = prescription.child.guardian_id == guardian.id
    return await get_prescription_detail(prescription, include_image=is_owner)


@prescription_query_router.get(
    "/children/{child_id}/prescriptions",
    response_model=list[PrescriptionSummaryResponse],
    status_code=status.HTTP_200_OK,
    responses={404: {"description": "내(공유받은) 자녀가 아님"}},
)
async def get_child_prescriptions(child: SharedChild) -> list[PrescriptionSummaryResponse]:
    """10. 자녀별 처방전 목록 — 최신 등록순. 없으면 []."""
    return await list_child_prescriptions(child)
