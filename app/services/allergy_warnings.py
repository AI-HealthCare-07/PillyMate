"""아이가 지금 쓰는 약이 아이 알레르기에 걸리는지 — 홈 화면의 약 목록 경고.

- 판정 규칙을 새로 만들지 않는다. 가이드와 같은 순서(normalize_medication → fill_missing_ingredients → attach_allergy_facts)로
  약을 준비하고 같은 규칙(generator.allergy_flags)으로 본다. 그래서 홈과 가이드의 이유 문장이 같다.
- 저장하지 않고 볼 때마다 지금 알레르기로 확인한다. 가이드를 만든 뒤 알레르기를 고쳐도 홈에는 바로 반영된다.
- 대상은 함께 먹는 약 확인(medication_interactions)과 같다: 오늘 복용 기간 안인 확정 처방의 약(필요할 때 먹는 약 포함)과 쓰는 중인 집 약.
- 식약처 조회가 필요한 약이 있으면 몇 초 걸릴 수 있어, 화면은 약 목록을 먼저 보이고 이 결과를 따로 받는다.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from starlette.concurrency import run_in_threadpool

from app.core import config
from app.dtos.allergy_warnings import AllergyWarning, AllergyWarningsResponse
from app.models.children import Child
from app.services.drug_search import find_by_item_seq
from app.services.guide.allergy_permit_facts import attach_allergy_facts
from app.services.guide.dur_combination import permit_items
from app.services.guide.generator import (
    allergy_flags,
    allergy_list,
    allergy_rule_medication_ids,
    unchecked_allergies,
)
from app.services.guide.service import fill_missing_ingredients, normalize_medication, references_and_guessed_ids
from app.services.home_medications import active_home_medications
from app.services.medication_interactions import active_prescriptions
from app.services.prescriptions import guide_inputs

UNKNOWN_MEDICINE = "어떤 약인지 정하지 못해 알레르기를 확인하지 못했어요. 약사에게 꼭 알려 주세요."


def _flags(allergies: list[str], medications: list[dict[str, Any]]) -> tuple[dict[int, str], set[int]]:
    """(약 → 이유, 그중 규칙에 걸린 약). 걸린 약에 없으면 '확인하지 못했다'는 안내다."""
    meds = [normalize_medication(m) for m in medications]
    # 약 정보 문서는 성분이 빈 약을 채우는 데만 쓴다. 성분을 아는 약까지 찾으면 식약처 조회로 늦어진다
    no_ingredient = [m for m in meds if not m.get("ingredient")]
    if no_ingredient:
        references, guessed_ids = references_and_guessed_ids(no_ingredient)
        meds = fill_missing_ingredients(meds, references, guessed_ids)
    meds = attach_allergy_facts(meds, allergies)
    reasons = allergy_flags(allergies, meds)
    for m in meds:  # 성분도 허가 품목도 모르는 약을 아무 말 없이 두면 '문제없음'으로 보인다
        if m["medication_id"] not in reasons and not m.get("ingredient") and not permit_items(m)[0]:
            reasons[m["medication_id"]] = UNKNOWN_MEDICINE
    return reasons, allergy_rule_medication_ids(allergies, meds)


async def _current_medicines(child: Child, today: date) -> list[tuple[dict[str, Any], dict[str, Any]]]:
    """(화면에 돌려줄 약 정보, 가이드 모양의 약). 처방 약 다음에 집 약."""
    out: list[tuple[dict[str, Any], dict[str, Any]]] = []
    for prescription, rows in await active_prescriptions(child, today):
        for med in guide_inputs(child, prescription, rows)[2]:
            out.append(({"source": "prescription", "medication_id": med["medication_id"], "name": med["name"]}, med))
    for h in await active_home_medications(child.id, today):
        picked = find_by_item_seq(h.item_seq) if h.item_seq else None
        med = {"name": h.name, "item_seq": h.item_seq, "picked_ingredient": picked.ingredient if picked else None}
        out.append(({"source": "home", "home_medication_id": h.id, "name": h.name}, med))
    return out


async def check_child_allergies(child: Child, today: date | None = None) -> AllergyWarningsResponse:
    allergies = allergy_list(child.allergies)
    if not allergies:
        return AllergyWarningsResponse(warnings=[], unchecked_allergies=[], checked_count=0)
    today = today or datetime.now(tz=config.TIMEZONE).date()
    current = await _current_medicines(child, today)
    if not current:
        return AllergyWarningsResponse(warnings=[], unchecked_allergies=[], checked_count=0)
    # 처방 약 번호와 집 약 번호가 겹칠 수 있어, 규칙에는 이 목록의 순서를 번호로 넘긴다
    meds = [{**med, "medication_id": i} for i, (_, med) in enumerate(current)]
    reasons, hit_ids = await run_in_threadpool(_flags, allergies, meds)
    return AllergyWarningsResponse(
        warnings=[
            AllergyWarning(**ref, level="warning" if i in hit_ids else "unchecked", reason=reasons[i])
            for i, (ref, _) in enumerate(current)
            if i in reasons
        ],
        unchecked_allergies=unchecked_allergies(allergies),
        checked_count=len(current),
    )
