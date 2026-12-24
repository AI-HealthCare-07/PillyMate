from fastapi import APIRouter, BackgroundTasks, Response, status

from app.dependencies.ownership import MyChild
from app.dependencies.security import CurrentGuardian
from app.dtos.children import ChildCreateRequest, ChildResponse, ChildUpdateRequest, ChildVersions
from app.services.child_consents import send_guardian_code_quietly
from app.services.child_data_versions import child_data_versions
from app.services.children import (
    child_response,
    create_child,
    delete_child,
    list_children,
    to_child_response,
    update_child,
)

child_router = APIRouter(prefix="/children", tags=["children"])


@child_router.post("", response_model=ChildResponse, status_code=status.HTTP_201_CREATED)
async def register_child(
    guardian: CurrentGuardian, data: ChildCreateRequest, background: BackgroundTasks
) -> ChildResponse:
    """3. 자녀 등록 — 보호자 동의(consent_agreed=true)가 있어야 하고, 만 19세 미만만 등록한다.

    만 14세 미만이면 응답을 보낸 뒤 가입 이메일로 법정대리인 확인 인증번호를 보낸다(시행령 제17조의2).
    """
    response = await child_response(await create_child(guardian, data))
    if response.consent is not None and response.consent.guardian_confirm_required:
        background.add_task(send_guardian_code_quietly, response.child_id)
    return response


@child_router.get("", response_model=list[ChildResponse], status_code=status.HTTP_200_OK)
async def get_my_children(guardian: CurrentGuardian) -> list[ChildResponse]:
    """4. 내 자녀 목록 — 내가 등록한 아이(OWNER) 다음에 공유받은 아이(CAREGIVER). 없으면 []."""
    return [to_child_response(child, guardian) for child in await list_children(guardian)]


@child_router.get("/versions", response_model=dict[str, ChildVersions], status_code=status.HTTP_200_OK)
async def get_child_versions(guardian: CurrentGuardian) -> dict[str, dict[str, str]]:
    """내 아이와 공유받은 아이의 영역별 버전 토큰. 화면이 5초마다 물어 달라진 영역만 다시 받는다. 아이가 없으면 {}."""
    return await child_data_versions(guardian)


@child_router.patch(
    "/{child_id}",
    response_model=ChildResponse,
    status_code=status.HTTP_200_OK,
    responses={403: {"description": "건강정보 동의를 철회한 아이에게 알레르기·특이사항을 보냄 (비우기는 됨)"}},
)
async def edit_child(child: MyChild, data: ChildUpdateRequest) -> ChildResponse:
    """자녀 정보 수정 (명세 9절) — 내 자녀만. 보낸 항목만 바꾸고, 규칙·문구는 3번 등록과 같다. 남의 자녀는 404."""
    return await child_response(await update_child(child, data))


@child_router.delete("/{child_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_child(child: MyChild) -> Response:
    """자녀 삭제 (명세 9절) — 내 자녀만. 처방·약·가이드·알림과 원본 사진까지 영구 삭제. 남의 자녀는 404."""
    await delete_child(child)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
