"""자녀 동의 — 항목별 동의 기록, 건강정보 동의 철회·다시 동의, 만 14세 이상 아이 본인 동의 링크.

규칙은 app/services/child_consents.py 참고.
"""

from fastapi import APIRouter, Response, status

from app.dependencies.ownership import MyChild
from app.dependencies.security import CurrentGuardian
from app.dtos.child_consents import (
    ChildConsentAcceptRequest,
    ChildConsentLinkResponse,
    ChildConsentPreviewResponse,
    ChildConsentsResponse,
    ChildConsentState,
    ChildConsentTokenRequest,
    HealthConsentRequest,
)
from app.services.child_consents import (
    accept_consent_link,
    agree_health_again,
    create_consent_link,
    list_consents,
    preview_consent_link,
    withdraw_health_consent,
)

child_consent_router = APIRouter(tags=["child-consents"])


@child_consent_router.get(
    "/children/{child_id}/consents", response_model=ChildConsentsResponse, status_code=status.HTTP_200_OK
)
async def get_child_consents(child: MyChild) -> ChildConsentsResponse:
    """동의 기록 — 항목(GUARDIAN·PERSONAL·HEALTH)별로 누가, 어떤 문구 버전에, 언제 동의·철회했는지. 주보호자만."""
    return await list_consents(child)


@child_consent_router.post(
    "/children/{child_id}/consents/health/withdraw", response_model=ChildConsentState, status_code=status.HTTP_200_OK
)
async def withdraw_health(child: MyChild) -> ChildConsentState:
    """건강정보 동의 철회 — 처방·가이드·복약 기록·투약의뢰서·사진·알레르기·특이사항을 바로 파기한다. 없으면 409."""
    return await withdraw_health_consent(child)


@child_consent_router.post(
    "/children/{child_id}/consents/health", response_model=ChildConsentState, status_code=status.HTTP_200_OK
)
async def agree_health(child: MyChild, guardian: CurrentGuardian, data: HealthConsentRequest) -> ChildConsentState:
    """철회한 건강정보 동의를 보호자가 다시 한다. 이미 동의 중이면 409."""
    return await agree_health_again(child, guardian, data.version)


@child_consent_router.post(
    "/children/{child_id}/consent-links", response_model=ChildConsentLinkResponse, status_code=status.HTTP_201_CREATED
)
async def make_consent_link(child: MyChild) -> ChildConsentLinkResponse:
    """만 14세 이상 아이 본인 동의 링크 (1회용, 72시간). 예전 링크는 만료된다. 만 14세 미만·이미 동의면 409."""
    return await create_consent_link(child)


@child_consent_router.post(
    "/child-consents/preview", response_model=ChildConsentPreviewResponse, status_code=status.HTTP_200_OK
)
async def preview_link(data: ChildConsentTokenRequest) -> ChildConsentPreviewResponse:
    """로그인 없이 — 아이 이름·보호자 이름만. 없는 링크 404, 만료·사용한 링크 410."""
    return await preview_consent_link(data.token)


@child_consent_router.post("/child-consents/accept", status_code=status.HTTP_204_NO_CONTENT)
async def accept_link(data: ChildConsentAcceptRequest) -> Response:
    """로그인 없이 — 아이 본인이 개인정보·건강정보 두 항목에 동의. 하나라도 빠지면 422."""
    await accept_consent_link(data.token, data.version, data.personal, data.health)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
