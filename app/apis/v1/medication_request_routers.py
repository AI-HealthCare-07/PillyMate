from datetime import date
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Query, Response, status

from app.dependencies.ownership import MyChild, MyPrescription
from app.dependencies.security import CurrentGuardian
from app.dtos.medication_request import (
    CreatedRequestOut,
    GuardianRequestOut,
    MedicationRequestCreate,
    MedicationRequestResponse,
    RequestSummaryOut,
    SentRequestOut,
    SharedTokenRequest,
    ShareOut,
    TeacherResultIn,
)
from app.services.medication_request import (
    create_request,
    delete_request,
    get_by_token,
    get_for_guardian,
    get_medication_request,
    guardian_view,
    list_requests,
    notify_result,
    renew_share,
    shared_view,
    stop_share,
    submit_result,
)

NO_STORE = "no-store"

medication_request_router = APIRouter(tags=["prescriptions"])
# 교사 (공유 링크, 로그인 없음) — 토큰으로 의뢰서 하나만 볼 수 있다.
# 토큰은 URL 경로가 아니라 본문으로 받는다 (nginx 접속 기록에 원문 토큰이 남지 않게, #109와 같은 방식).
# 조회지만 본문이 필요해서 POST로 둔다.
shared_medication_request_router = APIRouter(
    prefix="/shared/medication-requests", tags=["medication-requests (shared)"]
)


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
async def get_child_medication_requests(
    child: MyChild,
    offset: Annotated[int, Query(ge=0, description="앞에서 건너뛸 개수 (더 보기)")] = 0,
    limit: Annotated[int, Query(ge=1, le=50, description="한 번에 받을 개수")] = 20,
    request_date: Annotated[date | None, Query(description="이 투약일의 의뢰서만")] = None,
) -> list[RequestSummaryOut]:
    """아이의 투약의뢰서 목록 (투약일 최신순, 같은 날은 늦게 만든 것부터). 교사 확인 결과 수를 함께 준다.

    기본은 앞에서 20개 — 그 뒤는 offset으로 이어서 받는다.
    """
    return await list_requests(child, offset=offset, limit=limit, request_date=request_date)


@medication_request_router.get(
    "/medication-requests/{request_id}",
    response_model=GuardianRequestOut,
    status_code=status.HTTP_200_OK,
    tags=["medication-requests"],
)
async def get_sent_medication_request(request_id: int, guardian: CurrentGuardian) -> GuardianRequestOut:
    """투약의뢰서·투약확인서 하나. 남의 의뢰서는 404."""
    return await guardian_view(await get_for_guardian(request_id, guardian))


@medication_request_router.delete(
    "/medication-requests/{request_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    tags=["medication-requests"],
    responses={
        404: {"description": "없거나 남의 의뢰서"},
        409: {"description": "이미 투약확인서를 받은 의뢰서"},
    },
)
async def delete_medication_request(request_id: int, guardian: CurrentGuardian) -> None:
    """의뢰서를 지운다 (공유 링크도 함께 없어짐). 교사 결과를 받은 의뢰서는 409."""
    await delete_request(await get_for_guardian(request_id, guardian))


@medication_request_router.post(
    "/medication-requests/{request_id}/share",
    response_model=ShareOut,
    status_code=status.HTTP_200_OK,
    tags=["medication-requests"],
)
async def renew_medication_request_share(request_id: int, guardian: CurrentGuardian) -> ShareOut:
    """공유 링크를 새로 만든다 (이전 링크는 바로 막힘)."""
    return await renew_share(await get_for_guardian(request_id, guardian))


@medication_request_router.delete(
    "/medication-requests/{request_id}/share",
    status_code=status.HTTP_204_NO_CONTENT,
    tags=["medication-requests"],
)
async def stop_medication_request_share(request_id: int, guardian: CurrentGuardian) -> None:
    """공유를 멈춘다 (지금 링크만 막힘, 의뢰서·결과는 그대로). 남의 의뢰서는 404."""
    await stop_share(await get_for_guardian(request_id, guardian))


@shared_medication_request_router.post("/view", response_model=SentRequestOut, status_code=status.HTTP_200_OK)
async def view_shared_medication_request(data: SharedTokenRequest, response: Response) -> SentRequestOut:
    """교사가 공유 링크로 보는 의뢰서. 없는 링크는 404, 기간이 지난 링크는 410."""
    response.headers["Cache-Control"] = NO_STORE  # 아이 정보가 든 응답을 브라우저·중간 캐시에 남기지 않는다
    return await shared_view(await get_by_token(data.token))


@shared_medication_request_router.post("/result", response_model=SentRequestOut, status_code=status.HTTP_200_OK)
async def submit_shared_medication_result(
    data: TeacherResultIn, response: Response, background: BackgroundTasks
) -> SentRequestOut:
    """교사의 투약확인서. 한 번만 보낼 수 있다(이미 보냈으면 409). 복약 기록은 바꾸지 않는다."""
    response.headers["Cache-Control"] = NO_STORE
    saved = await submit_result(await get_by_token(data.token), data)
    background.add_task(notify_result, saved.request_id)  # 푸시가 늦어도 선생님은 기다리지 않는다
    return saved
