from typing import Annotated

from fastapi import APIRouter, Query, status

from app.dependencies.security import CurrentGuardian
from app.dtos.drugs import DrugCandidateResponse
from app.services.drug_search import DEFAULT_LIMIT, MAX_LIMIT, search_drugs

drug_router = APIRouter(prefix="/drugs", tags=["drugs"])


@drug_router.get("/search", response_model=list[DrugCandidateResponse], status_code=status.HTTP_200_OK)
def search_drug_candidates(
    _: CurrentGuardian,
    q: Annotated[str, Query(min_length=1, max_length=50, description="약 이름이나 성분 일부 (2글자 이상)")],
    limit: Annotated[int, Query(ge=1, le=MAX_LIMIT, description="최대 몇 개")] = DEFAULT_LIMIT,
) -> list[DrugCandidateResponse]:
    """S-04 약 검색 — 보호자가 약 카드에서 제품을 고를 때 쓴다. 2글자 미만이거나 없으면 []."""
    return [DrugCandidateResponse.model_validate(c) for c in search_drugs(q, limit)]
