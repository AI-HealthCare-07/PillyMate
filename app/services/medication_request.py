"""투약의뢰서 (REQ-MED-005): 확정한 처방 값으로 어린이집·유치원 투약의뢰서 칸을 미리 채운다.
보호자가 보낸 의뢰서를 저장하고, 공유 링크로 교사가 투약확인서를 쓴다 (아래 '보내기·공유·투약확인서').

- LLM을 쓰지 않는다. 1회 양·시간은 보호자가 확정한 처방 값을 그대로 옮긴다 (용량을 짐작하거나 권하지 않는다).
- 먹는 때(times)는 가이드 복용표와 같은 규칙(guide.generator.schedule_of)으로 정한다. 점심에 먹는 약을 원에서 먹일 약으로 본다.
- 보관 방법은 약봉투·용법에 인쇄된 것만 쓴다. 모르는 값은 null로 두어 보호자가 적게 한다.
- 서버는 의뢰서를 만들거나 저장하지 않는다. 화면이 이 값으로 PDF·이미지를 만든다.
- 가이드가 이미 저장돼 있어도 매번 처방 값으로 계산한다 (예전 처방에도 쓸 수 있게).
"""

from __future__ import annotations

import datetime as dt
import hashlib
import logging
import secrets
from typing import Any

from fastapi import HTTPException, status
from tortoise.timezone import now
from tortoise.transactions import in_transaction

from app.core import config
from app.core.validators import normalize_phone_number
from app.dtos.medication_request import (
    CreatedRequestOut,
    GuardianRequestOut,
    ItemResultIn,
    MedicationRequestChild,
    MedicationRequestCreate,
    MedicationRequestGuardian,
    MedicationRequestItem,
    MedicationRequestPeriod,
    MedicationRequestResponse,
    RequestItemOut,
    RequestSummaryOut,
    ResultCounts,
    SentRequestOut,
    ShareOut,
    TeacherResultIn,
)
from app.models.children import Child
from app.models.guardians import Guardian
from app.models.medication_dose_logs import MedicationDoseLog
from app.models.medication_requests import DoseResult, MedicationRequest, MedicationRequestStatus
from app.models.medication_requests import MedicationRequestItem as SentItem
from app.models.medications import DosageForm, Medication, Route
from app.models.prescriptions import Prescription
from app.services import push
from app.services.guide.generator import SKIN_FORMS, age_text, prepare_child, schedule_of
from app.services.guide.permit_ingredient_index import form_word
from app.services.guide.service import DOSAGE_FORM_KO, FORM_FROM_NAME, ROUTE_KO, storage_printed_in_usage
from app.services.medication_alarms import ALARM_STATUSES, _as_time, course_start, scheduled_slots
from app.services.prescriptions import MSG_NOT_CONFIRMED, guide_inputs
from app.services.push_scheduler import is_topical

logger = logging.getLogger(__name__)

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
    """prescription은 소유권 확인을 마친 내 처방. 확정 전이면 409.

    가이드를 만든 처방(GUIDE_DONE)도 확정한 처방이라 그대로 채운다 (복약 알림·체크와 같은 기준).
    """
    if prescription.status not in ALARM_STATUSES:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=MSG_NOT_CONFIRMED)
    await prescription.fetch_related("child")
    child = prescription.child
    guardian = await Guardian.get(id=child.guardian_id)  # type: ignore[attr-defined]
    meds = await Medication.filter(prescription_id=prescription.id).order_by("id")

    on = request_date or dt.datetime.now(tz=config.TIMEZONE).date()
    child_d, _, meds_d = guide_inputs(child, prescription, meds)
    last = await MedicationRequest.filter(child_id=child.id).order_by("-id").first()
    age_months = prepare_child(child_d, on)["age_months"]
    start = prescription.prescription_date or on
    items = [build_item(m, start) for m in meds_d]
    return MedicationRequestResponse(
        prescription_id=prescription.id,
        suggested=age_months < DAYCARE_AGE_LIMIT_MONTHS and any(i.at_daycare for i in items),
        request_date=on,
        child=MedicationRequestChild(
            name=child.name,
            age_text=age_text(age_months),
            daycare_name=last.daycare_name if last else None,
            daycare_class=last.class_name if last else None,
        ),
        guardian=MedicationRequestGuardian(name=guardian.name, phone_number=guardian.phone_number),
        hospital_name=prescription.hospital_name,
        prescription_date=prescription.prescription_date,
        symptoms=prescription.symptom_notes,
        diagnosis=prescription.diagnosis_user_input,
        period=period_of(items, start),
        medications=items,
    )


# ---------------------------------------------------------------- 보내기·공유·투약확인서
# 원칙
# - 약 정보는 요청으로 받지 않는다. 약 번호·먹는 때만 받고 약 종류·1회 양·보관 방법은 위 칸 채우기(build_item)와
#   같은 규칙으로, 투약 방법은 처방의 경로·용법으로 남긴다. 모르는 값은 NULL(화면은 '확인 필요').
# - 맡길 수 있는 약: 확정한 처방의 약 중 그날 그 먹는 때에 먹는 약 (복약 체크와 같은 scheduled_slots 기준).
#   필요할 때 먹는 약, 이미 먹였다고 체크한 칸, 1회 양·투약 방법이 처방에 없는 약은 넣을 수 없다.
# - 같은 아이·날짜·약·먹는 때는 의뢰서 하나에만 들어간다 (두 번 눌러도 하나).
# - 의뢰서를 만들거나 교사가 결과를 보내도 복약 기록(medication_dose_log)은 바꾸지 않는다.
# - 공유 링크: 무작위 토큰은 만들 때 한 번만 돌려주고 DB에는 SHA-256만 남긴다. 투약일 다음 날 끝(KST)까지 쓸 수 있다.
#   교사에게는 아이 이름과 의뢰서 내용만 보인다 (생년월일·체중·병명·다른 처방은 없음).

SHARE_VALID_DAYS_AFTER = 1
LIST_LIMIT = 20
SIGNATURE_PREFIX = "data:image/png;base64,"
SLOT_ORDER = ("아침", "점심", "저녁", "자기 전")
ROUTE_WORD = {"ORAL": "먹는 약", "EXTERNAL": "바르는 약"}
NOT_ORAL_WORD = "먹지 않는 약"  # 외용·기타인데 바르는 약 이름이 아닌 것(주사약·흡입약 등)

NOT_FOUND_MESSAGE = "투약의뢰서를 찾을 수 없어요."
LINK_NOT_FOUND_MESSAGE = "링크를 찾을 수 없어요. 보호자에게 링크를 다시 받아 주세요."
LINK_EXPIRED_MESSAGE = "링크 사용 기간이 지났어요. 보호자에게 링크를 다시 받아 주세요."
ALREADY_CONFIRMED_MESSAGE = "이미 투약확인서를 보냈어요."
RENEW_CONFIRMED_MESSAGE = "선생님이 이미 투약확인서를 보내서 새 링크를 만들 수 없어요."
RESULT_PUSH_TITLE = "PillyMate 투약확인서"
DELETE_CONFIRMED_MESSAGE = "선생님이 이미 투약확인서를 보내서 지울 수 없어요. 공유는 멈출 수 있어요."
RENEW_CLOSED_MESSAGE = "투약일 다음 날이 지나 새 링크를 만들 수 없어요."
NOT_YET_MESSAGE = "투약일({month}월 {day}일)부터 결과를 보낼 수 있어요. 지금은 의뢰서만 볼 수 있어요."
FUTURE_TIME_MESSAGE = "{label} 투약 시간이 지금보다 늦어요. 실제로 먹인 시간을 적어 주세요."
DUPLICATE_MESSAGE = "이미 보낸 투약의뢰서에 같은 날 같은 때로 들어 있는 약이에요: {name} {slot}"


def _bad(message: str, code: int = status.HTTP_422_UNPROCESSABLE_CONTENT) -> HTTPException:
    return HTTPException(status_code=code, detail=message)


def _missing(field: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"필수 항목을 입력해 주세요: {field}")


def _clean(text: str | None) -> str | None:
    return (text or "").strip() or None


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def share_ends_at(request_date: dt.date) -> dt.datetime:
    """공유 링크를 쓸 수 있는 마지막 시각: 투약일 다음 날 23:59:59 (KST). 새 링크를 만들어도 이 시각은 그대로다."""
    last_day = request_date + dt.timedelta(days=SHARE_VALID_DAYS_AFTER)
    return dt.datetime.combine(last_day, dt.time(23, 59, 59), tzinfo=config.TIMEZONE)


def _new_share(request_date: dt.date) -> tuple[str, str, dt.datetime]:
    """(토큰 원문, 해시, 만료 시각)."""
    token = secrets.token_urlsafe(32)
    return token, _hash(token), share_ends_at(request_date)


def _kst_now() -> dt.datetime:
    return dt.datetime.now(tz=config.TIMEZONE)


def _check_signature(value: str) -> None:
    if not value.startswith(SIGNATURE_PREFIX):
        raise _bad("서명을 다시 해 주세요.")


def method_text(medication: Medication) -> str | None:
    """투약 방법 '먹는 약 · 식후 30분'. 경로도 용법도 없으면 None."""
    route = ROUTE_WORD.get(str(medication.route)) if medication.route else None
    if medication.route == Route.EXTERNAL and medication.dosage_form == DosageForm.ETC and not is_topical(medication):
        route = NOT_ORAL_WORD
    text = " · ".join(p for p in (route, (medication.usage or "").strip()) if p)
    return text or None


def sent_facts(child: Child, medication: Medication) -> dict[str, str | None]:
    """의뢰서에 남길 약 정보. 약 종류·1회 양·보관은 칸 채우기(build_item)와 같은 값이다."""
    prescription = medication.prescription
    _, _, meds_d = guide_inputs(child, prescription, [medication])
    item = build_item(meds_d[0], course_start(prescription))
    return {
        "dosage_kind": item.form_label,
        "dose_text": item.dose_text,
        "method_text": method_text(medication),
        "storage_text": item.storage,
    }


def _hhmm(value: Any) -> str | None:
    if value is None:
        return None
    t = _as_time(value)
    return f"{t.hour:02d}:{t.minute:02d}"


def _item_out(item: SentItem) -> RequestItemOut:
    return RequestItemOut(
        item_id=item.id,
        medication_id=item.medication_id,  # type: ignore[attr-defined]
        prescription_id=item.prescription_id,
        hospital_name=item.hospital_name,
        prescription_date=item.prescription_date,
        source_type=item.source_type,
        slot=item.slot,
        request_time=_hhmm(item.request_time) or "",
        medication_name=item.medication_name,
        dosage_kind=item.dosage_kind,
        dose_text=item.dose_text,
        method_text=item.method_text,
        storage_text=item.storage_text,
        result=item.result.value if item.result else None,
        given_time=_hhmm(item.given_time),
        given_amount=item.given_amount,
        result_reason=item.result_reason,
    )


async def _body(request: MedicationRequest) -> dict[str, Any]:
    items = await SentItem.filter(request_id=request.id).order_by("id")
    child = await Child.get(id=request.child_id)  # type: ignore[attr-defined]
    return {
        "request_id": request.id,
        "child_name": child.name,
        "request_date": request.request_date,
        "daycare_name": request.daycare_name,
        "class_name": request.class_name,
        "symptom": request.symptom,
        "allergy": request.allergy,
        "note": request.note,
        "guardian_name": request.guardian_name,
        "guardian_phone": request.guardian_phone,
        "guardian_signature": request.guardian_signature,
        "status": request.status.value,
        "teacher_name": request.teacher_name,
        "teacher_signature": request.teacher_signature,
        "teacher_note": request.teacher_note,
        "confirmed_at": request.confirmed_at,
        "created_at": request.created_at,
        "share_expires_at": request.share_expires_at,
        "items": [_item_out(i) for i in items],
    }


async def guardian_view(request: MedicationRequest) -> GuardianRequestOut:
    return GuardianRequestOut(
        **await _body(request),
        child_id=request.child_id,  # type: ignore[attr-defined]
        share_active=request.share_token_hash is not None,
    )


async def shared_view(request: MedicationRequest) -> SentRequestOut:
    return SentRequestOut(**await _body(request))


def _check_form(data: MedicationRequestCreate) -> tuple[str, str, str]:
    """(증상, 보호자 이름, 숫자만 남긴 연락처). 약 항목은 _check_item이 본다."""
    symptom, guardian_name = _clean(data.symptom), _clean(data.guardian_name)
    if not symptom:
        raise _missing("symptom")
    if not guardian_name:
        raise _missing("guardian_name")
    phone = normalize_phone_number(data.guardian_phone)
    if phone is None:
        raise _bad("휴대전화 번호 형식이 맞지 않아요.")
    _check_signature(data.guardian_signature)
    if not data.items:
        raise _bad("맡길 약을 1개 이상 골라 주세요.")
    if data.request_date < dt.datetime.now(tz=config.TIMEZONE).date():
        raise _bad("지난 날짜로는 투약의뢰서를 만들 수 없어요.")
    if len({(i.medication_id, i.slot) for i in data.items}) != len(data.items):
        raise _bad("같은 약·먹는 때가 두 번 들어 있어요.")
    return symptom, guardian_name, phone


def _check_item(
    med: Medication, slot: str, day: dt.date, taken: set[tuple[int, str]], facts: dict[str, str | None]
) -> None:
    """그날 그 먹는 때에 맡길 수 있는 약인지 (확정한 처방, 정해진 먹는 때, 복용 기간 안, 아직 안 먹임, 1회 양·방법 있음)."""
    prescription = med.prescription
    if prescription.status not in ALARM_STATUSES:
        raise _bad(f"확정하지 않은 처방의 약은 맡길 수 없어요: {med.name}")
    slots = scheduled_slots(med)
    if not slots:
        raise _bad(f"정해진 먹는 때가 없는 약(필요할 때 쓰는 약 등)은 넣을 수 없어요: {med.name}")
    if slot not in slots:
        raise _bad(f"이 약을 먹이는 때가 아니에요: {med.name} {slot}")
    start = course_start(prescription)
    if not start <= day <= start + dt.timedelta(days=int(med.total_days or 0) - 1):
        raise _bad(f"복용 기간이 아닌 날이에요: {med.name}")
    if (med.id, slot) in taken:
        raise _bad(f"이미 먹였다고 체크한 약이에요: {med.name} {slot}", status.HTTP_409_CONFLICT)
    # 교사가 볼 1회 양·투약 방법을 지어내지 않는다 — 처방에 없으면 의뢰서에 넣지 않는다.
    if facts["dose_text"] is None:
        raise _bad(f"1회 용량이 처방에 없어 의뢰서에 넣을 수 없어요: {med.name}")
    if facts["method_text"] is None:
        raise _bad(f"투약 방법이 처방에 없어 의뢰서에 넣을 수 없어요: {med.name}")


async def _check_not_requested(child: Child, data: MedicationRequestCreate, meds: dict[int, Medication]) -> None:
    """같은 아이·날짜·약·먹는 때가 이미 다른 의뢰서에 있으면 409. 트랜잭션 안에서 아이 행을 잠그고 확인한다."""
    await Child.filter(id=child.id).select_for_update().first()
    existing = set(
        await SentItem.filter(
            request__child_id=child.id, request__request_date=data.request_date, medication_id__in=list(meds)
        ).values_list("medication_id", "slot")
    )
    for item in data.items:
        if (item.medication_id, item.slot) in existing:
            name = meds[item.medication_id].name
            raise _bad(DUPLICATE_MESSAGE.format(name=name, slot=item.slot), status.HTTP_409_CONFLICT)


async def create_request(child: Child, data: MedicationRequestCreate) -> CreatedRequestOut:
    symptom, guardian_name, phone = _check_form(data)
    ids = {i.medication_id for i in data.items}
    meds = {
        m.id: m
        for m in await Medication.filter(id__in=ids, prescription__child_id=child.id).prefetch_related("prescription")
    }
    if set(meds) != ids:
        raise _bad("이 아이의 처방에 없는 약이 포함돼 있어요.")
    taken = {
        (log.medication_id, log.slot)  # type: ignore[attr-defined]
        for log in await MedicationDoseLog.filter(medication_id__in=ids, dose_date=data.request_date, is_taken=True)
    }
    facts = {med_id: sent_facts(child, med) for med_id, med in meds.items()}
    for item in data.items:
        _check_item(meds[item.medication_id], item.slot, data.request_date, taken, facts[item.medication_id])

    token, token_hash, expires = _new_share(data.request_date)
    async with in_transaction():
        await _check_not_requested(child, data, meds)
        request = await MedicationRequest.create(
            child=child,
            request_date=data.request_date,
            daycare_name=_clean(data.daycare_name),
            class_name=_clean(data.class_name),
            symptom=symptom,
            allergy=_clean(data.allergy),
            note=_clean(data.note),
            guardian_name=guardian_name,
            guardian_phone=phone,
            guardian_signature=data.guardian_signature,
            share_token_hash=token_hash,
            share_expires_at=expires,
        )
        for item in data.items:
            med = meds[item.medication_id]
            p: Prescription = med.prescription
            await SentItem.create(
                request=request,
                medication=med,
                prescription_id=p.id,
                hospital_name=p.hospital_name,
                prescription_date=p.prescription_date,
                source_type=str(p.source_type),
                slot=item.slot,
                request_time=dt.time.fromisoformat(item.request_time),
                medication_name=med.name,
                **facts[med.id],
            )
    view = await guardian_view(request)
    return CreatedRequestOut(**view.model_dump(), share_token=token)


async def list_requests(
    child: Child, offset: int = 0, limit: int = LIST_LIMIT, request_date: dt.date | None = None
) -> list[RequestSummaryOut]:
    """아이의 의뢰서 (투약일 최신순, 같은 날은 늦게 만든 것부터). 교사 확인 결과 수를 함께 준다."""
    query = MedicationRequest.filter(child_id=child.id)
    if request_date is not None:
        query = query.filter(request_date=request_date)
    requests = await query.order_by("-request_date", "-created_at", "-id").offset(offset).limit(limit)
    out = []
    for r in requests:
        items = await SentItem.filter(request_id=r.id).order_by("id")
        results = None
        if r.status == MedicationRequestStatus.CONFIRMED:
            results = ResultCounts(
                given=sum(i.result == DoseResult.GIVEN for i in items),
                partial=sum(i.result == DoseResult.PARTIAL for i in items),
                not_given=sum(i.result == DoseResult.NOT_GIVEN for i in items),
            )
        out.append(
            RequestSummaryOut(
                request_id=r.id,
                request_date=r.request_date,
                daycare_name=r.daycare_name,
                status=r.status.value,
                slots=[s for s in SLOT_ORDER if any(i.slot == s for i in items)],
                item_count=len(items),
                results=results,
                share_active=r.share_token_hash is not None,
                share_expires_at=r.share_expires_at,
                created_at=r.created_at,
            )
        )
    return out


async def get_for_guardian(request_id: int, guardian: Guardian) -> MedicationRequest:
    request = await MedicationRequest.get_or_none(id=request_id, child__guardian_id=guardian.id)
    if request is None:
        raise _bad(NOT_FOUND_MESSAGE, status.HTTP_404_NOT_FOUND)
    return request


async def renew_share(request: MedicationRequest) -> ShareOut:
    """공유 링크를 새로 만든다. 이전 링크는 바로 쓸 수 없게 된다.

    결과를 받은 의뢰서와, 링크 마감(투약일 다음 날 23:59, KST)이 지난 의뢰서는 만들지 않는다.
    """
    if request.status == MedicationRequestStatus.CONFIRMED:
        raise _bad(RENEW_CONFIRMED_MESSAGE, status.HTTP_409_CONFLICT)
    if _kst_now() > share_ends_at(request.request_date):
        raise _bad(RENEW_CLOSED_MESSAGE, status.HTTP_409_CONFLICT)
    token, token_hash, expires = _new_share(request.request_date)
    # 교사가 결과를 보내는 중에 재발급이 겹쳐도, 이미 확인된 의뢰서의 링크는 바꾸지 않는다 (아직 확인 전인 행만 바꿈)
    changed = await MedicationRequest.filter(id=request.id, status=MedicationRequestStatus.REQUESTED).update(
        share_token_hash=token_hash, share_expires_at=expires, updated_at=now()
    )
    if not changed:
        # 그 사이 다른 화면에서 의뢰서를 지웠으면 행이 없다 (404)
        if not await MedicationRequest.filter(id=request.id).exists():
            raise _bad(NOT_FOUND_MESSAGE, status.HTTP_404_NOT_FOUND)
        raise _bad(RENEW_CONFIRMED_MESSAGE, status.HTTP_409_CONFLICT)
    return ShareOut(share_token=token, share_expires_at=expires)


async def stop_share(request: MedicationRequest) -> None:
    """공유를 멈춘다 — 지금 링크만 바로 막고, 의뢰서와 교사 결과는 그대로 둔다. 이미 멈췄으면 아무것도 하지 않는다.

    토큰 해시만 지운다(마감 시각은 남겨 '링크 만료'와 나눠 보인다). 결과를 받은 뒤에도 멈출 수 있다 —
    잘못 보낸 링크로 아이 정보를 계속 볼 수 없게. 결과를 받기 전이고 마감 전이면 재발급으로 새 링크를 만들 수 있다.
    교사가 링크를 연 뒤 멈추면 결과 저장은 토큰 해시가 그대로인 행만 바꾸므로 저장되지 않는다(404).
    """
    await MedicationRequest.filter(id=request.id).update(share_token_hash=None, updated_at=now())


async def delete_request(request: MedicationRequest) -> None:
    """의뢰서를 지운다. 약 줄과 공유 링크도 함께 없어지고, 같은 날·약·때로 다시 만들 수 있다.

    교사 결과(투약확인서)를 받은 의뢰서는 약을 먹인 기록이라 지우지 않는다(409).
    결과 제출과 겹쳐도 확인된 의뢰서가 지워지지 않게, 아직 확인 전인 행만 지운다.
    """
    deleted = await MedicationRequest.filter(id=request.id, status=MedicationRequestStatus.REQUESTED).delete()
    if not deleted and await MedicationRequest.filter(id=request.id).exists():
        raise _bad(DELETE_CONFIRMED_MESSAGE, status.HTTP_409_CONFLICT)


async def get_by_token(token: str) -> MedicationRequest:
    request = await MedicationRequest.get_or_none(share_token_hash=_hash(token))
    if request is None:
        raise _bad(LINK_NOT_FOUND_MESSAGE, status.HTTP_404_NOT_FOUND)
    if request.share_expires_at is None or request.share_expires_at <= now():
        raise _bad(LINK_EXPIRED_MESSAGE, status.HTTP_410_GONE)
    return request


def _result_values(item: SentItem, r: ItemResultIn, request_date: dt.date, kst_now: dt.datetime) -> dict[str, Any]:
    """교사가 보낸 약 한 줄의 결과 → 저장할 값. 규칙에 맞지 않으면 422."""
    label = f"{item.medication_name}({item.slot})"
    amount, reason = _clean(r.given_amount), _clean(r.reason)
    if r.result != "NOT_GIVEN" and (not r.given_time or not amount):
        raise _bad(f"{label} 투약 시간과 용량을 적어 주세요.")
    if r.result != "GIVEN" and not reason:
        raise _bad(f"{label} {'미투약' if r.result == 'NOT_GIVEN' else '일부 투약'} 사유를 적어 주세요.")
    given = r.result != "NOT_GIVEN"
    given_time = dt.time.fromisoformat(r.given_time) if given and r.given_time else None
    # 투약일 당일에 보내면 실제 투약 시간은 지금보다 늦을 수 없다 (제출 시각은 confirmed_at에 따로 남는다)
    if given_time and kst_now.date() == request_date and given_time > kst_now.time().replace(second=0, microsecond=0):
        raise _bad(FUTURE_TIME_MESSAGE.format(label=label))
    return {
        "result": DoseResult(r.result),
        "given_time": given_time,
        "given_amount": amount if given else None,
        "result_reason": reason if r.result != "GIVEN" else None,
    }


async def notify_result(request_id: int) -> None:
    """투약확인서가 도착했다고 주보호자에게 푸시로 알린다. 실패해도 저장된 결과는 그대로다(응답을 보낸 뒤에 부른다).

    약 이름과 먹였는지는 넣지 않는다. 기기 설정에 따라 아이 이름도 sw.js가 숨긴다.
    """
    request = await MedicationRequest.get_or_none(id=request_id).prefetch_related("child__guardian")
    if request is None:
        return  # 보내는 사이 아이가 삭제됨
    text = f"📋 {request.child.name} 투약확인서가 도착했어요"
    try:
        await push.send_to_guardian(
            request.child.guardian,
            RESULT_PUSH_TITLE,
            text,
            tag=f"request-{request.id}",
            child_id=request.child.id,
            summary=text,
            view="daycare",
            urgent=True,
        )
    except Exception:  # noqa: BLE001 — VAPID 설정 없음 등. 결과는 앱의 어린이집 기록에서 볼 수 있다
        logger.exception("투약확인서 도착 알림을 보내지 못했어요 request_id=%s", request.id)


async def submit_result(request: MedicationRequest, data: TeacherResultIn) -> SentRequestOut:
    """교사의 투약확인서. 한 번만 보낼 수 있다(이미 보냈으면 409). 복약 기록은 바꾸지 않는다."""
    if request.status == MedicationRequestStatus.CONFIRMED:
        raise _bad(ALREADY_CONFIRMED_MESSAGE, status.HTTP_409_CONFLICT)
    # 투약일 전에는 보기만 할 수 있다 (KST). 링크 마감은 get_by_token이 이미 본다.
    kst_now = _kst_now()
    if kst_now.date() < request.request_date:
        day = request.request_date
        raise _bad(NOT_YET_MESSAGE.format(month=day.month, day=day.day), status.HTTP_409_CONFLICT)
    teacher = _clean(data.teacher_name)
    if not teacher:
        raise _missing("teacher_name")
    _check_signature(data.teacher_signature)

    items = {i.id: i for i in await SentItem.filter(request_id=request.id)}
    sent = [r.item_id for r in data.items]
    if sorted(sent) != sorted(items) or len(set(sent)) != len(sent):
        raise _bad("의뢰서의 약마다 결과를 하나씩 골라 주세요.")
    updates = {r.item_id: _result_values(items[r.item_id], r, request.request_date, kst_now) for r in data.items}

    async with in_transaction():
        # 두 번 눌러도, 두 사람이 동시에 보내도 한 번만 저장된다 (아직 확인 전인 행만 바꿈).
        # 링크를 연 뒤 보호자가 재발급했으면 그 사이 토큰 해시가 바뀌어 이전 링크로는 저장되지 않는다.
        changed = await MedicationRequest.filter(
            id=request.id, status=MedicationRequestStatus.REQUESTED, share_token_hash=request.share_token_hash
        ).update(
            status=MedicationRequestStatus.CONFIRMED,
            teacher_name=teacher,
            teacher_signature=data.teacher_signature,
            teacher_note=_clean(data.teacher_note),
            confirmed_at=now(),
        )
        if not changed:
            # 링크를 연 뒤 보호자가 의뢰서를 지웠으면 행이 없다 (링크 없음 404)
            latest = await MedicationRequest.get_or_none(id=request.id)
            if latest is not None and latest.status == MedicationRequestStatus.CONFIRMED:
                raise _bad(ALREADY_CONFIRMED_MESSAGE, status.HTTP_409_CONFLICT)
            raise _bad(LINK_NOT_FOUND_MESSAGE, status.HTTP_404_NOT_FOUND)
        for item_id, values in updates.items():
            await SentItem.filter(id=item_id).update(**values)
    await request.refresh_from_db()
    return await shared_view(request)
