"""투약의뢰서 조회 응답 (REQ-MED-005, GET /prescriptions/{prescription_id}/medication-request).

확정한 처방 값으로 의뢰서 칸을 미리 채워 돌려준다. 서버는 의뢰서를 만들거나 저장하지 않는다(PDF·이미지는 화면이 만든다).
모르는 값은 짐작하지 않고 null로 두어 보호자가 적게 한다.
"""

from datetime import date

from pydantic import BaseModel


class MedicationRequestChild(BaseModel):
    name: str
    age_text: str  # '4세 2개월', '생후 8개월' (의뢰일 기준)
    daycare_class: str | None


class MedicationRequestGuardian(BaseModel):
    name: str
    phone_number: str | None


class MedicationRequestPeriod(BaseModel):
    start: date
    end: date | None  # 원에서 먹일 약의 복용 기간이 없으면 null


class MedicationRequestItem(BaseModel):
    medication_id: int
    name: str
    form_label: str | None  # 교사가 읽기 쉬운 제형 이름 (물약·가루약·알약·연고 …). 모르면 null
    dose_text: str | None  # 확정한 1회 양 그대로 ('4mL', '1포'). 바르는 약은 '적당량'. 모르면 null
    times: list[str]  # 하루 중 먹는 때 (아침·점심·저녁·자기 전). 필요할 때 먹는 약은 []
    usage: str | None  # 처방전·약봉투에 적힌 용법 그대로
    as_needed: bool
    max_daily_count: int | None  # 필요할 때 먹는 약의 하루 최대 횟수
    storage: str | None  # 약봉투·용법에 인쇄된 보관 방법만. 없으면 null
    end_date: date | None  # 이 약을 마지막으로 먹는 날 (복용 기간이 없으면 null)
    at_daycare: bool  # 원에서 먹일 약으로 미리 골라 둘지 (점심에 먹는 약)


class MedicationRequestResponse(BaseModel):
    prescription_id: int
    suggested: bool  # 가이드 화면에 '투약의뢰서 만들기'를 보여 줄지 (만 7세 미만 + 원에서 먹일 약이 있음)
    request_date: date
    child: MedicationRequestChild
    guardian: MedicationRequestGuardian
    hospital_name: str | None
    prescription_date: date | None
    symptoms: str | None  # 보호자가 적은 증상 메모
    diagnosis: str | None  # 보호자가 적은 병명
    period: MedicationRequestPeriod
    medications: list[MedicationRequestItem]
