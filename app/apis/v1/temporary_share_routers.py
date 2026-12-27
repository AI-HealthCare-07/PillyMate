from datetime import datetime
from typing import Literal

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field

from app.core import config
from app.dependencies.security import CurrentGuardian
from app.dtos.temporary_shares import (
    TemporaryShareCreateRequest,
    TemporaryShareCreateResponse,
    TemporaryShareDetailResponse,
    TemporaryShareDoseRequest,
    TemporarySharePinRequest,
    TemporaryShareSummary,
)
from app.services import temporary_shares as service

temporary_share_router = APIRouter(tags=["temporary-shares"])

COOKIE_NAME = "temporary_share_session"
COOKIE_PATH = "/api/v1/shared/temporary-shares"


class ResumeBody(BaseModel):
    token: str = Field(min_length=1, max_length=128)


class DoseUpdateBody(BaseModel):
    share_id: int = Field(gt=0)
    medication_id: int = Field(gt=0)
    slot: Literal["아침", "점심", "저녁", "자기 전"]
    is_taken: bool
    check_overlap: bool = False
    confirm_overlap: str | None = Field(default=None, max_length=4000)


def protect(response: Response):
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Robots-Tag"] = "noindex, nofollow"


def session_of(request: Request, share_id: int):
    token = request.cookies.get(f"{COOKIE_NAME}_{share_id}")
    if not token:
        raise HTTPException(401, "PIN 인증이 필요해요.")
    return token


def verify_origin(request: Request):
    origin = request.headers.get("origin")
    allowed = config.FRONTEND_BASE_URL.rstrip("/")
    if origin and origin.rstrip("/") != allowed:
        raise HTTPException(403, "허용되지 않은 요청이에요.")


@temporary_share_router.post(
    "/children/{child_id}/temporary-shares",
    response_model=TemporaryShareCreateResponse,
    status_code=201,
)
async def create_link(
    child_id: int,
    data: TemporaryShareCreateRequest,
    guardian: CurrentGuardian,
    response: Response,
):
    protect(response)
    return await service.create_share(child_id, guardian.id, data)


@temporary_share_router.get(
    "/children/{child_id}/temporary-shares",
    response_model=list[TemporaryShareSummary],
)
async def list_links(
    child_id: int,
    guardian: CurrentGuardian,
    response: Response,
):
    protect(response)
    return await service.list_shares(child_id, guardian.id)


@temporary_share_router.delete(
    "/children/{child_id}/temporary-shares/{share_id}",
    status_code=204,
)
async def revoke_link(
    child_id: int,
    share_id: int,
    guardian: CurrentGuardian,
):
    await service.revoke_share(child_id, guardian.id, share_id)
    return Response(status_code=204)


@temporary_share_router.post(
    "/shared/temporary-shares/resume",
)
async def resume_link(
    data: ResumeBody,
    request: Request,
    response: Response,
):
    verify_origin(request)
    protect(response)
    return await service.resume_share(data.token, request.cookies)


@temporary_share_router.post(
    "/shared/temporary-shares/pin",
)
async def verify_pin(
    data: TemporarySharePinRequest,
    request: Request,
    response: Response,
):
    verify_origin(request)
    protect(response)

    result = await service.authenticate_pin(data)

    seconds = max(
        0,
        int((result.expires_at - datetime.now(tz=config.TIMEZONE)).total_seconds()),
    )

    response.set_cookie(
        key=f"{COOKIE_NAME}_{result.share_id}",
        value=result.session_token,
        httponly=True,
        secure=config.FRONTEND_BASE_URL.startswith("https://"),
        samesite="strict",
        max_age=seconds,
        path=COOKIE_PATH,
    )

    return {
        "authenticated": True,
        "share_id": result.share_id,
        "expires_at": result.expires_at,
    }


@temporary_share_router.get(
    "/shared/temporary-shares/detail",
    response_model=TemporaryShareDetailResponse,
)
async def shared_detail(
    share_id: int,
    request: Request,
    response: Response,
):
    protect(response)
    return await service.get_shared_detail(session_of(request, share_id), share_id)


@temporary_share_router.put(
    "/shared/temporary-shares/doses",
    response_model=TemporaryShareDetailResponse,
)
async def update_dose(
    data: DoseUpdateBody,
    request: Request,
    response: Response,
):
    verify_origin(request)
    protect(response)

    token = session_of(request, data.share_id)

    await service.update_shared_dose(
        TemporaryShareDoseRequest(
            session_token=token,
            **data.model_dump(),
        )
    )

    return await service.get_shared_detail(token, data.share_id)
