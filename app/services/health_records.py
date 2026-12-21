"""직접 남긴 건강기록 저장·조회·삭제 — HEALTH_RECORD.

- 보기는 주보호자와 부보호자, 남기기·지우기는 주보호자만 한다(처방 등록·삭제와 같다).
- 처방 올리기와 같은 동의 조건을 마쳐야 남긴다(건강정보 동의·법정대리인 확인·만 14세 이상 본인 동의). 철회하면 기록도 지운다(child_consents).
- 같은 약 이름은 한 번만 남긴다(적은 순서 유지).
"""

from datetime import datetime

from fastapi import HTTPException, status

from app.core import config
from app.dtos.health_records import HealthRecordCreateRequest, HealthRecordResponse
from app.models.children import Child
from app.models.guardians import Guardian
from app.models.health_records import HealthRecord
from app.services.child_consents import ensure_can_save_health_record

FUTURE_DATE_MESSAGE = "다녀온 날은 오늘이거나 지난 날이어야 해요."
RECORD_NOT_FOUND_MESSAGE = "건강기록을 찾을 수 없어요."


def _to_response(record: HealthRecord) -> HealthRecordResponse:
    return HealthRecordResponse(
        health_record_id=record.id,
        child_id=record.child_id,  # type: ignore[attr-defined]
        visit_date=record.visit_date,
        hospital=record.hospital,
        title=record.title,
        medication_names=list(record.medication_names or []),
        note=record.note,
        created_at=record.created_at,
    )


async def list_health_records(child: Child) -> list[HealthRecordResponse]:
    """아이의 직접 남긴 건강기록, 다녀온 날 최근 것부터(같은 날이면 나중에 남긴 것부터)."""
    records = await HealthRecord.filter(child_id=child.id).order_by("-visit_date", "-id")
    return [_to_response(r) for r in records]


async def create_health_record(
    child: Child, data: HealthRecordCreateRequest, guardian: Guardian
) -> HealthRecordResponse:
    """child는 주보호자 확인을 마친 내 아이. 동의 절차가 끝나지 않았으면 403, 앞으로의 날이면 422."""
    await ensure_can_save_health_record(child)
    if data.visit_date > datetime.now(tz=config.TIMEZONE).date():
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=FUTURE_DATE_MESSAGE)
    record = await HealthRecord.create(
        child_id=child.id,
        visit_date=data.visit_date,
        hospital=data.hospital,
        title=data.title,
        medication_names=list(dict.fromkeys(data.medication_names)),
        note=data.note or None,
        created_by_guardian_id=guardian.id,
    )
    return _to_response(record)


async def delete_health_record(record_id: int, guardian: Guardian) -> None:
    """내 아이(주보호자)의 기록만 지운다. 없거나 남의 기록·부보호자는 404 (있는지 알려주지 않는다)."""
    # MySQL은 JOIN이 든 DELETE를 받지 않아서, 내 아이의 기록인지 먼저 찾고 지운다
    record = await HealthRecord.get_or_none(id=record_id, child__guardian_id=guardian.id)
    if record is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=RECORD_NOT_FOUND_MESSAGE)
    await record.delete()
