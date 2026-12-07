"""투약의뢰서 (REQ-MED-005): 확정한 처방 값으로 어린이집·유치원 투약의뢰서 칸을 미리 채운다.

- LLM을 쓰지 않는다. 1회 양·시간은 보호자가 확정한 처방 값을 그대로 옮긴다 (용량을 짐작하거나 권하지 않는다).
- 먹는 때(times)는 가이드 복용표와 같은 규칙(guide.generator.schedule_of)으로 정한다. 점심에 먹는 약을 원에서 먹일 약으로 본다.
- 보관 방법은 약봉투·용법에 인쇄된 것만 쓴다. 모르는 값은 null로 두어 보호자가 적게 한다.
- 서버는 의뢰서를 만들거나 저장하지 않는다. 화면이 이 값으로 PDF·이미지를 만든다.
- 가이드가 이미 저장돼 있어도 매번 처방 값으로 계산한다 (예전 처방에도 쓸 수 있게).
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from fastapi import HTTPException, status

from app.core import config
from app.dtos.medication_request import (
    MedicationRequestChild,
    MedicationRequestGuardian,
    MedicationRequestItem,
    MedicationRequestPeriod,
    MedicationRequestResponse,
)
from app.models.guardians import Guardian
from app.models.medications import Medication
from app.models.prescriptions import Prescription, PrescriptionStatus
from app.services.guide.generator import SKIN_FORMS, age_text, prepare_child, schedule_of
from app.services.guide.permit_ingredient_index import form_word
from app.services.guide.service import DOSAGE_FORM_KO, FORM_FROM_NAME, ROUTE_KO, storage_printed_in_usage
from app.services.prescriptions import MSG_NOT_CONFIRMED, guide_inputs

# 어린이집(0~5세반)·유치원에 다니는 나이: 만 7세 미만이면 의뢰서 만들기를 권한다 (영아도 0세반이 있다)
DAYCARE_AGE_LIMIT_MONTHS = 84
DAYCARE_SLOT = "점심"
TOPICAL_AMOUNT = "적당량"

# 가이드 스키마의 제형 → 교사가 읽기 쉬운 이름. 목록에 없거나 '기타'면 null (짐작하지 않는다)
FORM_LABEL = {
    "시럽": "물약",
    "현탁액": "물약",
    "액제": "물약",
    "건조시럽": "건조시럽",
    "산제": "가루약",
    "정제": "알약",
    "캡슐": "캡슐",
    "연고": "연고",
    "크림": "크림",
    "로션": "로션",
    "점안액": "안약",
    "점이액": "귀약",
    "비강분무제": "코 스프레이",
    "흡입제": "흡입약",
    "좌제": "좌약",
}


def _fmt(value: float) -> str:
    return str(int(value)) if float(value).is_integer() else f"{value:g}"


def korean_form_and_route(m: dict[str, Any]) -> tuple[str | None, str | None]:
    """DB 코드값(SYRUP·ORAL …) → 가이드 스키마의 한글 값. 제형이 기타면 약 이름의 제형 낱말로 본다 (guide.service와 같은 규칙)."""
    route = ROUTE_KO.get(m.get("route") or "", m.get("route"))
    form = DOSAGE_FORM_KO.get(m.get("dosage_form") or "", m.get("dosage_form"))
    if form in (None, "기타"):
        form = FORM_FROM_NAME.get(form_word(m.get("name")) or "", form)
    return form, route


def dose_text(m: dict[str, Any], form: str | None, route: str | None) -> str | None:
    """1회 양. 확정한 값 그대로, 피부에 바르는 약은 '적당량', 모르면 None."""
    skin = route == "외용" and form in SKIN_FORMS
    if m.get("dose_per_time") is None or (skin and not m.get("unit")):
        return TOPICAL_AMOUNT if skin else None
    return f"{_fmt(m['dose_per_time'])}{m.get('unit') or ''}"


def build_item(m: dict[str, Any], start: dt.date) -> MedicationRequestItem:
    """guide_inputs()가 만든 약 dict 1개 → 의뢰서 한 줄."""
    form, route = korean_form_and_route(m)
    schedule = schedule_of({**m, "dosage_form": form, "route": route})
    as_needed = bool(m.get("as_needed"))
    times = [] if as_needed else list(schedule["slots"])
    days = m.get("total_days")
    return MedicationRequestItem(
        medication_id=m["medication_id"],
        name=m["name"],
        form_label=FORM_LABEL.get(form or ""),
        dose_text=dose_text(m, form, route),
        times=times,
        usage=m.get("usage"),
        as_needed=as_needed,
        max_daily_count=m.get("max_daily_count") if as_needed else None,
        # 약봉투에 약국이 인쇄한 보관 → 용법에 인쇄된 보관(냉장보관 등). LLM이 쓴 보관 문장은 쓰지 않는다
        storage=m.get("storage") or storage_printed_in_usage(m.get("usage")),
        end_date=start + dt.timedelta(days=days - 1) if days else None,
        at_daycare=not as_needed and DAYCARE_SLOT in times,
    )


def period_of(items: list[MedicationRequestItem], start: dt.date) -> MedicationRequestPeriod:
    """원에서 먹일 약의 기간 (없으면 모든 약). 끝나는 날을 모르는 약만 있으면 end는 null."""
    chosen = [i for i in items if i.at_daycare] or items
    ends = [i.end_date for i in chosen if i.end_date]
    return MedicationRequestPeriod(start=start, end=max(ends) if ends else None)


async def get_medication_request(
    prescription: Prescription, request_date: dt.date | None = None
) -> MedicationRequestResponse:
    """prescription은 소유권 확인을 마친 내 처방. 확정 전이면 409 (가이드 만들기와 같은 기준)."""
    if prescription.status != PrescriptionStatus.CONFIRMED:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=MSG_NOT_CONFIRMED)
    await prescription.fetch_related("child")
    child = prescription.child
    guardian = await Guardian.get(id=child.guardian_id)  # type: ignore[attr-defined]
    meds = await Medication.filter(prescription_id=prescription.id).order_by("id")

    on = request_date or dt.datetime.now(tz=config.TIMEZONE).date()
    child_d, _, meds_d = guide_inputs(child, prescription, meds)
    age_months = prepare_child(child_d, on)["age_months"]
    start = prescription.prescription_date or on
    items = [build_item(m, start) for m in meds_d]
    return MedicationRequestResponse(
        prescription_id=prescription.id,
        suggested=age_months < DAYCARE_AGE_LIMIT_MONTHS and any(i.at_daycare for i in items),
        request_date=on,
        child=MedicationRequestChild(name=child.name, age_text=age_text(age_months), daycare_class=child.daycare_class),
        guardian=MedicationRequestGuardian(name=guardian.name, phone_number=guardian.phone_number),
        hospital_name=prescription.hospital_name,
        prescription_date=prescription.prescription_date,
        symptoms=prescription.symptom_notes,
        diagnosis=prescription.diagnosis_user_input,
        period=period_of(items, start),
        medications=items,
    )
