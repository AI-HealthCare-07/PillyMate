from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import ORJSONResponse

from app.apis.v1 import v1_routers
from app.core import config
from app.core.db.databases import initialize_tortoise
from app.core.exception_handlers import register_exception_handlers
from app.services.prescription_image import image_cleanup_lifespan

app = FastAPI(
    # 처방 원본 사진 자동 정리(삭제 실패 재시도·미확정 7일). register_tortoise가 DB 연결 뒤에 이어서 실행한다.
    lifespan=image_cleanup_lifespan,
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
