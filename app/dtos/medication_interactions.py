"""아이가 지금 함께 먹는 약끼리 확인 결과 (GET /children/{child_id}/medication-interactions)."""

from typing import Literal

from pydantic import BaseModel


class InteractionMedication(BaseModel):
    prescription_id: int
    medication_id: int
    name: str
    hospital_name: str | None
    title: str | None  # 보호자가 적은 병명 (처방 이름표)


class MedicationInteraction(BaseModel):
    # dur_taboo: 식약처 DUR 병용금기 / same_ingredient: 같은 성분이 두 처방에 / efficacy_duplicate: DUR 효능군 중복
    kind: Literal["dur_taboo", "same_ingredient", "efficacy_duplicate"]
    a: InteractionMedication
    b: InteractionMedication
    reason: str | None = None  # DUR 금기 사유 원문 (PROHBT_CONTENT)
    condition: str | None = None  # DUR 조건 원문 (REMARK). 있으면 앱이 판단하지 못한 조건이다
    ingredients: list[str] = []  # 같은 성분 이름
    effect_name: str | None = None  # DUR 효능군 (예: 해열진통소염제)


class MedicationInteractionsResponse(BaseModel):
    interactions: list[MedicationInteraction]
    unchecked: list[InteractionMedication]  # 어떤 약인지 정하지 못해 확인하지 못한 약 ('문제없음'이 아니다)
    dur_checked: bool  # 식약처 DUR 확인을 마쳤는지. false면 같은 성분만 확인한 결과다
    checked_count: int  # 확인한 약 수
