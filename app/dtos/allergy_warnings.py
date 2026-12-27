"""아이가 지금 쓰는 약의 알레르기 확인 결과 (GET /children/{child_id}/allergy-warnings)."""

from typing import Literal

from pydantic import BaseModel


class AllergyWarning(BaseModel):
    source: Literal["prescription", "home"]  # 처방 약 / 집에서 함께 쓰는 약
    medication_id: int | None = None  # 처방 약만
    home_medication_id: int | None = None  # 집 약만
    name: str
    # warning: 알레르기 규칙에 걸린 약 / unchecked: 앱이 이 약의 첨가제를 확인하지 못했다 ('문제없음'이 아니다)
    level: Literal["warning", "unchecked"]
    reason: str  # 가이드의 약사 확인 이유와 같은 문장


class AllergyWarningsResponse(BaseModel):
    warnings: list[AllergyWarning]
    # 앱 규칙 어디에도 맞지 않아 확인하지 못한 알레르기 입력 ('우유' 등). 지금 쓰는 약이 없으면 []
    unchecked_allergies: list[str]
    checked_count: int  # 확인한 약 수
