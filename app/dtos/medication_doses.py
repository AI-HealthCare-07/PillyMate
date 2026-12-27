from datetime import date, datetime

from pydantic import BaseModel, Field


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
    # true면 오늘 새로 먹인 약에 최근 24시간에 먹인 필요시 약·집 약과 해열 성분이 겹치는지 보고, 겹치면 저장하지 않고 409로 알려 준다.
    # 기본 false는 예전 화면이 그대로 저장되게 하려는 것이다.
    check_overlap: bool = False
    # 경고를 본 뒤 "그래도 기록하기": 경고에 있던 값. 그사이 기록이 더 생겼으면 다시 409.
    confirm_overlap: str | None = Field(default=None, max_length=4000)
