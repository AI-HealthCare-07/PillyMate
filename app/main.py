from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import ORJSONResponse

from app.apis.v1 import v1_routers
from app.core import config
from app.core.db.databases import initialize_tortoise
from app.core.exception_handlers import register_exception_handlers
from app.services.chat.history import chat_history_cleanup_lifespan
from app.services.drug_data_warmup import drug_data_warmup_lifespan
from app.services.prescription_image import image_cleanup_lifespan
from app.services.signup_verification import signup_code_cleanup_lifespan
from app.services.temporary_shares import temporary_share_cleanup_lifespan


@asynccontextmanager
async def cleanup_lifespan(app: FastAPI) -> AsyncIterator[None]:
    """약 허가정보 미리 읽기와 주기 정리 작업들. register_tortoise가 DB 연결 뒤에 이어서 실행한다."""
    async with (
        drug_data_warmup_lifespan(app),
        image_cleanup_lifespan(app),
        signup_code_cleanup_lifespan(app),
        chat_history_cleanup_lifespan(app),
        temporary_share_cleanup_lifespan(app),
    ):
        yield


app = FastAPI(
    # 약 허가정보 미리 읽기, 처방 원본 사진 자동 정리(삭제 실패 재시도·미확정 7일),
    # 하루 지난 가입 인증 기록·보관 기간이 지난 챗봇 대화·종료된 복약 돌보미 공유 링크 정리
    lifespan=cleanup_lifespan,
    default_response_class=ORJSONResponse,
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
)

initialize_tortoise(app)
register_exception_handlers(app)

if config.cors_origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=config.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

app.include_router(v1_routers)


@app.get("/health", tags=["health"])
def health() -> dict[str, str]:
    return {"status": "ok"}
