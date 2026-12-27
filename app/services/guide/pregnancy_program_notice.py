"""임신예방프로그램으로 관리하는 약의 주의 문장 (만 13세 이상, 남자아이 제외).

- 약: 식약처가 임신예방프로그램을 운영하는 먹는 레티노이드 3성분(이소트레티노인·알리트레티노인·아시트레틴)과
  허가 원문에 임신예방프로그램 요건이 적힌 발프로산 계열. 바르는 약은 빼고, 다른 약의 임부 문장은 지금처럼 넣지 않는다.
- 나이: 질병관리청 국가건강정보포털 「성장 장애」(6767) '한국 여아의 초경 평균 연령은 만 13세'.
- 남자아이에게는 넣지 않는다. 성별이 필수가 되기 전에 등록해 성별이 없는 아이(None)는 여자아이일 수 있어 넣는다. 성별은 여기서만 쓰고 LLM 입력과 저장하는 가이드에는 넣지 않는다.
- 문장: 보호자와 아이가 같은 화면을 볼 수 있어 '임신'을 직접 쓰지 않는다
  (docs/discussions/2026-12-22_청소년_안내_팀_결정_JR1121-oss.md 1번 B안). 허가 원문 인용이 아니라 코드로 만든 문장이다.
"""

from __future__ import annotations

import logging
from typing import Any

from app.services.guide import taboo_notice as tn
from app.services.guide.injection_card import is_injection

logger = logging.getLogger(__name__)

MENARCHE_MEAN_AGE_MONTHS = 13 * 12
PROGRAM_INGREDIENTS = ("이소트레티노인", "알리트레티노인", "아시트레틴", "발프로산", "디발프로엑스")
NOTICE = (
    "이 약은 처방받을 때 따로 안내받는 주의사항이 있어요. "
    "설명서를 꼭 읽고, 궁금한 점은 의사나 약사에게 직접 물어보세요."
)
MAX_CAUTIONS = 4


def _ingredient_text(med: dict[str, Any]) -> str:
    """약 이름·성분 + 허가 품목에서 찾은 성분 ('니메겐연질캡슐'처럼 이름에 성분이 없는 약)."""
    words = [str(med.get(k) or "") for k in ("name", "name_on_prescription", "ingredient", "picked_ingredient")]
    try:
        from app.services.guide import drug_reference

        permit = drug_reference._default_index().permit
        if permit is not None:
            words += sorted(permit.lookup(med)[0] or ())
    except Exception:  # noqa: BLE001 — 허가 품목을 못 읽으면 이름·성분 글자로만 본다
        logger.warning("임신예방프로그램 약 확인: 허가 품목을 읽지 못해 이름으로만 봐요")
    return " ".join(words)


def is_program_drug(med: dict[str, Any]) -> bool:
    # 주사약은 확인 화면에서 외용·기타로 등록되므로 바르는 약과 달리 빼지 않는다
    skin = med.get("route") == "외용" and not is_injection(med)
    return not skin and any(w in _ingredient_text(med) for w in PROGRAM_INGREDIENTS)


def add_pregnancy_program_notice(
    guide: dict[str, Any], medications: list[dict[str, Any]], gender: str | None, age_months: int
) -> dict[str, Any]:
    """해당하는 약 카드의 주의 칸 맨 앞에 NOTICE를 넣는다. 4칸을 넘으면 끝 문장을 이어 붙인다(버리지 않음)."""
    if gender == "MALE" or age_months < MENARCHE_MEAN_AGE_MONTHS:
        return guide
    ids = {m.get("medication_id") for m in medications if is_program_drug(m)}
    for card in guide.get("medications") or []:
        if card.get("medication_id") in ids and NOTICE not in (card.get("cautions") or []):
            card["cautions"] = tn.fit(list(card.get("cautions") or []), NOTICE, MAX_CAUTIONS)[0]
    return guide
