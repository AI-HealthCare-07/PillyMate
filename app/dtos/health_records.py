from datetime import date, datetime
from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints

MAX_MEDICATIONS = 20

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
MedicationName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class HealthRecordCreateRequest(BaseModel):
    """직접 남기는 건강기록. 병원·진료 이유는 꼭 적는다. 다녀온 날은 오늘이거나 지난 날."""

    visit_date: date
    hospital: Name
    title: Name
    medication_names: Annotated[list[MedicationName], Field(max_length=MAX_MEDICATIONS)] = Field(default_factory=list)
    note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] | None = None


class HealthRecordResponse(BaseModel):
    health_record_id: int
    child_id: int
    visit_date: date
    hospital: str
    title: str
    medication_names: list[str]
    note: str | None
    created_at: datetime
