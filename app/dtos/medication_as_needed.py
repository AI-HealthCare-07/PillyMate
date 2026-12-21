from datetime import datetime

from pydantic import BaseModel


class AsNeededDoseRequest(BaseModel):
    """필요시 약을 지금 먹였다고 기록하기. 시각은 서버가 받은 때로 정한다."""

    medication_id: int


class AsNeededDoseResponse(BaseModel):
    """필요시 약 복용 기록 하나."""

    log_id: int
    prescription_id: int
    medication_id: int
    medication_name: str
    taken_at: datetime
    checked_by_label: str | None = None
