from datetime import date
from typing import Annotated

from fastapi import APIRouter, Path, status

from app.dependencies.ownership import MyChild, MyPrescription
from app.dependencies.security import CurrentGuardian
from app.dtos.medication_request import (
    CreatedRequestOut,
    GuardianRequestOut,
    MedicationRequestCreate,
    MedicationRequestResponse,
    RequestSummaryOut,
    SentRequestOut,
    ShareOut,
    TeacherResultIn,
)
from app.services.medication_request import (
    create_request,
    get_by_token,
    get_for_guardian,
    get_medication_request,
    guardian_view,
    list_requests,
    renew_share,
    shared_view,
    submit_result,
)

medication_request_router = APIRouter(tags=["prescriptions"])
# 교사 (공유 링크, 로그인 없음) — 토큰으로 의뢰서 하나만 볼 수 있다
shared_medication_request_router = APIRouter(
    prefix="/shared/medication-requests", tags=["medication-requests (shared)"]
)

ShareToken = Annotated[str, Path(min_length=20, max_length=100, pattern=r"^[A-Za-z0-9_-]+$")]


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


@medication_request_router.post(
    "/children/{child_id}/medication-requests",
    response_model=CreatedRequestOut,
    status_code=status.HTTP_201_CREATED,
    tags=["medication-requests"],
)
async def create_medication_request(child: MyChild, data: MedicationRequestCreate) -> CreatedRequestOut:
    """투약의뢰서 보내기. 약 정보는 서버가 처방에서 찾아 남기고, 공유 토큰은 이 응답에서만 한 번 돌려준다."""
    return await create_request(child, data)


@medication_request_router.get(
    "/children/{child_id}/medication-requests",
    response_model=list[RequestSummaryOut],
    status_code=status.HTTP_200_OK,
    tags=["medication-requests"],
)
async def get_child_medication_requests(child: MyChild) -> list[RequestSummaryOut]:
    """아이의 투약의뢰서 목록 (최근 20개, 새것부터). 교사 확인 결과 수를 함께 준다."""
    return await list_requests(child)


@medication_request_router.get(
    "/medication-requests/{request_id}",
    response_model=GuardianRequestOut,
    status_code=status.HTTP_200_OK,
    tags=["medication-requests"],
)
async def get_sent_medication_request(request_id: int, guardian: CurrentGuardian) -> GuardianRequestOut:
    """투약의뢰서·투약확인서 하나. 남의 의뢰서는 404."""
    return await guardian_view(await get_for_guardian(request_id, guardian))


@medication_request_router.post(
    "/medication-requests/{request_id}/share",
    response_model=ShareOut,
    status_code=status.HTTP_200_OK,
    tags=["medication-requests"],
)
async def renew_medication_request_share(request_id: int, guardian: CurrentGuardian) -> ShareOut:
    """공유 링크를 새로 만든다 (이전 링크는 바로 막힘)."""
    return await renew_share(await get_for_guardian(request_id, guardian))


@shared_medication_request_router.get("/{token}", response_model=SentRequestOut, status_code=status.HTTP_200_OK)
async def get_shared_medication_request(token: ShareToken) -> SentRequestOut:
    """교사가 공유 링크로 보는 의뢰서. 없는 링크는 404, 기간이 지난 링크는 410."""
    return await shared_view(await get_by_token(token))


@shared_medication_request_router.post("/{token}/result", response_model=SentRequestOut, status_code=status.HTTP_200_OK)
async def submit_shared_medication_result(token: ShareToken, data: TeacherResultIn) -> SentRequestOut:
    """교사의 투약확인서. 한 번만 보낼 수 있다(이미 보냈으면 409). 복약 기록은 바꾸지 않는다."""
    return await submit_result(await get_by_token(token), data)
