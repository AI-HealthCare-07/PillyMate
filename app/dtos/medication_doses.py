from datetime import date, datetime

from pydantic import BaseModel


class DoseLogResponse(BaseModel):
    """복약 체크 기록 하나. 기록이 없는 먹는 때는 목록에 없다('기록 없음')."""

    prescription_id: int
    medication_id: int
    medication_name: str
    dose_date: date
    slot: str
    is_taken: bool
    checked_at: datetime | None = None
    # 먹인 사람: 돌보미 링크 이름, '주보호자 이름', '부보호자 이름'. 이름을 보여 줄 수 없으면 '보호자'. 안 먹임이면 null
    checked_by_label: str | None = None
    can_cancel: bool = False


class DoseCheckItem(BaseModel):
    medication_id: int
    slot: str
    is_taken: bool


class DoseCheckRequest(BaseModel):
    """그날 먹인 약 체크·취소. 같은 약·날·먹는 때를 다시 보내면 덮어쓴다."""

    dose_date: date
    items: list[DoseCheckItem]
