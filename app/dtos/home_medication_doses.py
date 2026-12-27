from datetime import datetime

from pydantic import BaseModel, Field


class HomeMedicationDoseRequest(BaseModel):
    check_limits: bool = True
    confirm_overlap: str | None = Field(default=None, max_length=4000)


class HomeMedicationDoseResponse(BaseModel):
    log_id: int
    home_medication_id: int
    medication_name: str
    taken_at: datetime
    checked_by_label: str
    can_delete: bool = False


class UncheckedHomeDosesResponse(BaseModel):
    names: list[str]
