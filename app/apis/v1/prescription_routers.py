from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Path, status
from fastapi.responses import JSONResponse as Response
from pydantic import BaseModel, Field

from app.dependencies.security import CurrentGuardian
from app.dtos.prescriptions import GuideResponse, PrescriptionConfirmRequest, PrescriptionDetailResponse
from app.services.prescriptions import PrescriptionService

prescription_router = APIRouter(prefix="/prescriptions", tags=["prescriptions"])

PrescriptionId = Annotated[int, Path(ge=1, description="처방 id")]


@prescription_router.put(
    "/{prescription_id}/confirm", response_model=PrescriptionDetailResponse, status_code=status.HTTP_200_OK
)
async def confirm_prescription(
    prescription_id: PrescriptionId,
    request: PrescriptionConfirmRequest,
    guardian: CurrentGuardian,
    service: Annotated[PrescriptionService, Depends(PrescriptionService)],
) -> Response:
    """S-04 확인 화면에서 보호자가 고친 진단명·약 목록으로 처방을 확정한다."""
    detail = await service.confirm(prescription_id, guardian.id, request)
    return Response(detail.model_dump(mode="json"), status_code=status.HTTP_200_OK)


@prescription_router.post(
    "/{prescription_id}/guide",
    response_model=GuideResponse,
    status_code=status.HTTP_201_CREATED,
    responses={200: {"description": "이미 만든 가이드가 있어 그대로 돌려줌"}},
)
async def create_guide(
    prescription_id: PrescriptionId,
    guardian: CurrentGuardian,
    service: Annotated[PrescriptionService, Depends(PrescriptionService)],
) -> Response:
    """확정된 처방으로 가이드를 만든다. 약 20초 걸리고, 이미 있으면 새로 만들지 않는다."""
    guide, created = await service.create_guide(prescription_id, guardian.id)
    return Response(
        guide.model_dump(mode="json"), status_code=status.HTTP_201_CREATED if created else status.HTTP_200_OK
    )


@prescription_router.get("/{prescription_id}/guide", response_model=GuideResponse, status_code=status.HTTP_200_OK)
async def get_guide(
    prescription_id: PrescriptionId,
    guardian: CurrentGuardian,
    service: Annotated[PrescriptionService, Depends(PrescriptionService)],
) -> Response:
    guide = await service.get_guide(prescription_id, guardian.id)
    return Response(guide.model_dump(mode="json"), status_code=status.HTTP_200_OK)


@prescription_router.post("/{prescription_id}/guide-compare/few-shot")
async def compare_guide_few_shot(
    prescription_id: PrescriptionId,
    guardian: CurrentGuardian,
    service: Annotated[PrescriptionService, Depends(PrescriptionService)],
) -> dict:
    """(로컬 전용) 같은 처방으로 예시 없는 가이드와 few-shot 예시를 붙인 가이드를 만들어 나란히 돌려준다. 저장하지 않는다.

    Haiku를 2번 부른다. copied_example_sentences는 LLM 답에 예시 문장이 그대로 들어간 것이다.
    """
    return await service.compare_few_shot(prescription_id, guardian.id)
  
# 기존 prescription_router, PrescriptionId, CurrentGuardian을 그대로 사용
class GuideCompareRequest(BaseModel):
    medication_id: int = Field(gt=0)
    query: str = Field(min_length=1, max_length=200, pattern=r"\S")
    embedding_model: Literal["e5", "openai"] = "e5"


class GuideCompareFullRequest(GuideCompareRequest):
    # vector: 설명 부분을 벡터 상위 문단으로 바꾸기, hybrid: 규칙 요약 + 남는 자리만 벡터 문단
    mode: Literal["vector", "hybrid"] = "vector"


@prescription_router.post("/{prescription_id}/guide-compare")
async def compare_guide(
    prescription_id: PrescriptionId,
    body: GuideCompareRequest,
    guardian: CurrentGuardian,
    service: Annotated[PrescriptionService, Depends(PrescriptionService)],
) -> dict:
    return await service.compare_guide_references(
        prescription_id, guardian.id, body.medication_id, body.query, body.embedding_model
    )


@prescription_router.post("/{prescription_id}/guide-compare/full")
async def compare_guide_full(
    prescription_id: PrescriptionId,
    body: GuideCompareFullRequest,
    guardian: CurrentGuardian,
    service: Annotated[PrescriptionService, Depends(PrescriptionService)],
) -> dict:
    # 같은 모델·프롬프트로 규칙 참고정보와 벡터 참고정보의 가이드를 각각 만든다 (저장하지 않음)
    return await service.compare_guides(
        prescription_id, guardian.id, body.medication_id, body.query, body.embedding_model, body.mode
    )
