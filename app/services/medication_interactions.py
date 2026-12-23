"""아이가 지금 함께 먹는 약끼리 확인 — 같은 성분 중복, 식약처 DUR 병용금기, DUR 효능군 중복 (12-04 개선사항 REQ-GUIDE-001).

- 대상: 확정한 처방(CONFIRMED·GUIDE_DONE) 중 오늘이 복용 기간 안인 것. 기간은 복약 알림과 같다
  (시작 = medication_alarms.course_start, 길이 = 그 처방 약 중 가장 긴 total_days, 없으면 1일). 필요할 때 먹는 약도 넣는다.
- 집에서 함께 먹이는 약(home_medications)도 오늘 먹이는 중이면 넣는다. 집 약은 하나하나가 따로라 처방 약·다른 집 약과 모두 비교한다.
- 서로 다른 처방의 약끼리만 본다. 같은 처방 안 약끼리는 처방할 때 확인하고, 가이드가 따로 본다(combination_notice).
- 약 → 허가 품목: 가이드 DUR과 같은 규칙(dur_combination.permit_items: 고른 품목 → 보험코드 → 이름).
  성분이 정해지지 않은 약(이름만으로 후보가 갈림 등)은 확인하지 못한 약(unchecked)으로 돌려준다. '문제없음'으로 보지 않는다.
  비교할 다른 처방·집 약이 없으면 확인할 것도 없으므로 unchecked를 비운다.
- 같은 성분: 허가 성분 집합이 하나라도 겹치면 (복합 감기약 + 해열제의 아세트아미노펜 등).
- DUR 병용금기: 식약처 DUR API(dur_api). 조건(REMARK)은 가이드와 같은 규칙(dur_combination.rule_verdict)으로 본다.
  아이 나이에 해당하지 않는 조건은 빼고, 위급상황 제외 조건(응급약)은 보호자 안내를 만들지 않고 로그만 남긴다.
  시간·용량·질환 조건은 판단하지 않고 조건 원문을 함께 돌려준다.
- DUR 효능군 중복: 성분이 다른데 DUR 효능군(예: 해열진통소염제)이 같으면.
- DUR API가 실패하면 dur_checked=false로 알리고, 같은 성분 확인 결과는 그대로 돌려준다.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from starlette.concurrency import run_in_threadpool

from app.core import config
from app.dtos.medication_interactions import (
    InteractionMedication,
    MedicationInteraction,
    MedicationInteractionsResponse,
)
from app.models.children import Child
from app.models.medications import Medication
from app.models.prescriptions import Prescription
from app.services import dur_api
from app.services.guide import dur_combination as dur
from app.services.guide.mfds_drug_info_api import MfdsApiError
from app.services.home_medications import active_home_medications
from app.services.medication_alarms import ALARM_STATUSES, course_start
from app.services.ocr_snapshot import insurance_code_for_lookup

logger = logging.getLogger(__name__)

SAME_INGREDIENT = "same_ingredient"
DUR_TABOO = "dur_taboo"
EFFICACY_DUPLICATE = "efficacy_duplicate"
_KIND_ORDER = (DUR_TABOO, SAME_INGREDIENT, EFFICACY_DUPLICATE)


@dataclass
class _Med:
    ref: InteractionMedication
    group: str  # 같은 처방이면 같은 값 (같은 처방 안 약끼리는 비교하지 않는다)
    ingredients: frozenset[str]
    item_seq: str


def _age_months(birth: date, today: date) -> int:
    months = (today.year - birth.year) * 12 + today.month - birth.month
    return months - (1 if today.day < birth.day else 0)


def _course_days(meds: list[Medication]) -> int:
    return max([int(m.total_days) for m in meds if m.total_days] or [1])


async def _active_prescriptions(child: Child, today: date) -> list[tuple[Prescription, list[Medication]]]:
    prescriptions = await Prescription.filter(child_id=child.id, status__in=ALARM_STATUSES).order_by("id")
    out = []
    for p in prescriptions:
        meds = await Medication.filter(prescription_id=p.id).order_by("id")
        start = course_start(p)
        if meds and start <= today < start + timedelta(days=_course_days(meds)):
            out.append((p, meds))
    return out


def _identify(ref: InteractionMedication, group: str, med: dict) -> _Med | None:
    """허가 품목을 정하면 비교용 약, 정하지 못하면 None. med: item_seq·insurance_code·name."""
    items, _unsettled = dur.permit_items(med)
    if not items:
        return None
    seq = str(med.get("item_seq") or "")
    seq = seq if seq and any(it.item_seq == seq for it in items) else items[0].item_seq
    return _Med(ref=ref, group=group, ingredients=frozenset(items[0].ingredients), item_seq=seq)


async def _current_medicines(child: Child, today: date) -> list[tuple[InteractionMedication, str, dict]]:
    """(화면에 보일 약, 비교 묶음, 허가 품목을 찾을 정보). 처방 약 다음에 집 약."""
    out = []
    for p, rows in await _active_prescriptions(child, today):
        for m in rows:
            ref = InteractionMedication(
                source="prescription",
                prescription_id=p.id,
                medication_id=m.id,
                name=m.name,
                hospital_name=p.hospital_name,
                title=p.diagnosis_user_input,
            )
            med = {"item_seq": m.item_seq, "insurance_code": insurance_code_for_lookup(m), "name": m.name}
            out.append((ref, f"rx{p.id}", med))
    for h in await active_home_medications(child.id, today):
        ref = InteractionMedication(source="home", home_medication_id=h.id, name=h.name)
        out.append((ref, f"home{h.id}", {"item_seq": h.item_seq, "insurance_code": None, "name": h.name}))
    return out


async def prescription_medicine_ingredients(child: Child, today: date) -> list[dict]:
    """집 약과 비교하는 처방 약의 이름과 허가 성분 (챗봇이 무엇과 비교했는지 말하게). 성분을 정하지 못하면 빈 목록."""
    out = []
    for ref, group, info in await _current_medicines(child, today):
        if ref.source == "prescription":
            med = _identify(ref, group, info)
            out.append({"name": ref.name, "ingredients": sorted(med.ingredients) if med else []})
    return out


def _fetch_dur(seqs: set[str]) -> dict[str, dur_api.DurItemInfo] | None:
    try:
        return dur_api.fetch_items(seqs)
    except MfdsApiError as e:
        logger.warning("DUR 병용금기 확인 실패: %s", e)
        return None


def _pair_findings(
    a: _Med, b: _Med, infos: dict[str, dur_api.DurItemInfo] | None, age: int | None
) -> list[MedicationInteraction]:
    """서로 다른 처방의 약 한 쌍: 같은 성분 → DUR 병용금기 → DUR 효능군 중복 (같은 성분이면 효능군 중복은 따로 알리지 않는다)."""
    out: list[MedicationInteraction] = []
    shared = sorted(a.ingredients & b.ingredients)
    if shared:
        out.append(MedicationInteraction(kind=SAME_INGREDIENT, a=a.ref, b=b.ref, ingredients=shared))
    if not infos:
        return out
    ia, ib = infos[a.item_seq], infos[b.item_seq]
    for rule in dur_api.taboo_between(ia, ib):
        verdict = dur.rule_verdict(rule.condition, age)
        if verdict == dur.NOT_MET:  # 아이에게 해당하지 않는 조건 (75세 이상 등)
            continue
        if verdict == dur.EMERGENCY:  # 위급상황 제외 조건: 가이드와 같이 보호자 안내를 만들지 않는다
            logger.info("DUR 병용금기 위급상황 예외라 보호자 안내를 만들지 않음: %s + %s", a.ref.name, b.ref.name)
            continue
        out.append(
            MedicationInteraction(
                kind=DUR_TABOO, a=a.ref, b=b.ref, reason=rule.reason or None, condition=rule.condition or None
            )
        )
    effects = sorted(ia.effect_names & ib.effect_names)
    if effects and not shared:
        out.append(MedicationInteraction(kind=EFFICACY_DUPLICATE, a=a.ref, b=b.ref, effect_name=effects[0]))
    return out


def _order(m: InteractionMedication) -> tuple[int, int, int]:
    """처방 약(처방·약 순서) 다음에 집 약."""
    if m.source == "home":
        return (1, m.home_medication_id or 0, 0)
    return (0, m.prescription_id or 0, m.medication_id or 0)


async def check_child_interactions(
    child: Child, today: date | None = None, *, dur_cached_only: bool = False
) -> MedicationInteractionsResponse:
    """dur_cached_only: DUR API를 기다리지 않고 받아 둔 정보만 쓴다. 없으면 dur_checked=false (챗봇)."""
    today = today or datetime.now(tz=config.TIMEZONE).date()
    meds: list[_Med] = []
    unchecked: list[InteractionMedication] = []
    current = await _current_medicines(child, today)
    for ref, group, info in current:
        med = _identify(ref, group, info)
        if med is None:
            unchecked.append(ref)
        else:
            meds.append(med)

    if len({group for _ref, group, _info in current}) < 2:  # 처방 하나(또는 집 약 하나)뿐이면 비교할 약이 없다
        unchecked = []
    groups = {m.group for m in meds}
    pairs = [(a, b) for i, a in enumerate(meds) for b in meds[i + 1 :] if a.group != b.group]
    infos: dict[str, dur_api.DurItemInfo] | None = {}
    if pairs and len(groups) > 1:
        fetch = dur_api.cached_items if dur_cached_only else _fetch_dur
        infos = await run_in_threadpool(fetch, {m.item_seq for m in meds})
    age = _age_months(child.birth_date, today) if child.birth_date else None

    found = [x for a, b in pairs for x in _pair_findings(a, b, infos, age)]
    found.sort(key=lambda x: (_KIND_ORDER.index(x.kind), _order(x.a), _order(x.b)))
    return MedicationInteractionsResponse(
        interactions=found,
        unchecked=unchecked,
        dur_checked=infos is not None,
        checked_count=len(meds),
    )


async def warm_interactions(child_id: int) -> None:
    """처방을 확정한 뒤 뒤에서 미리 확인해 DUR 결과를 받아 둔다(가이드를 열 때 기다리지 않게). 실패해도 화면이 다시 확인한다."""
    try:
        if child := await Child.get_or_none(id=child_id):
            await check_child_interactions(child)
    except Exception:  # noqa: BLE001 — 미리 받기 실패로 확정 응답이 영향을 받지 않게
        logger.exception("함께 먹는 약 미리 확인 실패")
