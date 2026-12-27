from datetime import datetime

from pydantic import BaseModel, Field


class AsNeededDoseRequest(BaseModel):
    """필요시 약을 지금 먹였다고 기록하기. 시각은 서버가 받은 때로 정한다."""

    medication_id: int
    # true면 하루 최대 횟수·최소 간격을 먼저 확인하고, 걸리면 저장하지 않고 409로 알려 준다.
    # 기본 false는 예전 화면이 그대로 저장되게 하려는 것이다.
    check_limits: bool = False
    # 경고를 본 뒤 "그래도 기록하기": 경고에 있던 마지막 기록 번호. 그사이 기록이 더 생겼으면 다시 409.
    confirmed_last_log_id: int | None = None
    confirm_overlap: str | None = Field(default=None, max_length=4000)


class AsNeededDoseResponse(BaseModel):
    """필요시 약 복용 기록 하나."""

    log_id: int
    prescription_id: int
    medication_id: int
    medication_name: str
    taken_at: datetime
    # 먹인 사람: 돌보미 링크 이름, '주보호자 이름', '부보호자 이름'. 이름을 보여 줄 수 없으면 '보호자'
    checked_by_label: str | None = None
    can_delete: bool = False
