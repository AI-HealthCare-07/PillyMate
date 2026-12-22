from fastapi import APIRouter, Response, status

from app.dependencies.ownership import MyChild, SharedChild
from app.dependencies.security import CurrentGuardian
from app.dtos.health_records import HealthRecordCreateRequest, HealthRecordResponse
from app.services.health_records import create_health_record, delete_health_record, list_health_records

health_record_router = APIRouter(tags=["health-records"])


@health_record_router.get(
    "/children/{child_id}/health-records", response_model=list[HealthRecordResponse], status_code=status.HTTP_200_OK
)
async def get_health_records(child: SharedChild) -> list[HealthRecordResponse]:
    """직접 남긴 건강기록 (다녀온 날 최근 것부터). 주보호자·부보호자, 남의 아이는 404."""
    return await list_health_records(child)


@health_record_router.post(
    "/children/{child_id}/health-records", response_model=HealthRecordResponse, status_code=status.HTTP_201_CREATED
)
async def post_health_record(
    child: MyChild, data: HealthRecordCreateRequest, guardian: CurrentGuardian
) -> HealthRecordResponse:
    """건강기록 직접 남기기. 주보호자만, 건강정보 동의 철회 중 403, 앞으로의 날·빈 병원·이유 422."""
    return await create_health_record(child, data, guardian)


@health_record_router.delete("/health-records/{health_record_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_health_record(health_record_id: int, guardian: CurrentGuardian) -> Response:
    """직접 남긴 건강기록 지우기. 주보호자만, 없거나 남의 기록은 404."""
    await delete_health_record(health_record_id, guardian)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
