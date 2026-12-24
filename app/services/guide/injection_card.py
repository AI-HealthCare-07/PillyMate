"""주사약 카드에 '먹여요'가 나가지 않게 한다 (5차 멘토링 AI 02 교차 판정 13·26번).

처방 경로에는 먹는 약(ORAL)과 외용(EXTERNAL)만 있다. 확인 화면이 먹는 약인지 묻기 전에 등록한 처방이나 잘못 고른 처방은
주사약도 ORAL이라 LLM이 '식후 30분에 먹여요'를 쓴다. 이름만으로 주사약이라고 정하지 않고(경로 값은 그대로),
놓는 방법도 지어내지 않고 병원·약사에게 묻게 한다.
"""

import re
from typing import Any

# 품목명의 '…주', '…주12mg', '…주사액'과 펜·주사기 이름. 괄호 속 성분·수출명은 보지 않는다.
# '프리필드'만으로는 정하지 않는다: 로타릭스프리필드는 먹는 백신이다
INJECTION_NAME = re.compile(
    r"주사|주(?=[\d./]|$)|펜주|프리필드(?:펜|시린지|카트리지)|주프리필드|퀵펜|플렉스펜|플렉스터치|솔로스타"
)
INJECTION_HOW = (
    "약 이름으로 보면 주사약일 수 있어요. 쓰는 방법을 처방한 병원이나 약사에게 확인하기 전에는 먹이지 마세요."
)
INJECTION_REASON = (
    "약 이름으로 보면 주사약일 수 있어요. 쓰는 방법을 처방한 병원이나 약사에게 확인해 주세요."  # 80자 이내
)
_BRACKET = re.compile(r"[(\[（［][^)\]）］]*[)\]）］]?")  # '(급여)지노트로핀주'처럼 앞에 붙은 괄호도 뺀다
_INGEST = re.compile(r"먹|복용|삼키|삼켜|마시|시럽|가루약|알약")
_SENTENCE = re.compile(r"(?<=[.!?])\s+")


def is_injection(med: dict[str, Any]) -> bool:
    names = (med.get("name"), med.get("name_on_prescription"))
    return any(INJECTION_NAME.search(_BRACKET.sub("", re.sub(r"\s", "", n))) for n in names if n)


def fix_injection_cards(guide: dict[str, Any], medications: list[dict[str, Any]]) -> dict[str, Any]:
    from app.services.guide.service import EXTERNAL_VERB_FIXES, UNREVIEWED_REASON, _replace_all

    ids = {m["medication_id"] for m in medications if is_injection(m)}
    if not ids:
        return guide
    for card in guide.get("medications") or []:
        if card.get("medication_id") not in ids:
            continue
        for key in ("cautions", "common_side_effects"):
            card[key] = [_replace_all(t, EXTERNAL_VERB_FIXES) for t in card.get(key) or []]
        for key in ("purpose", "storage"):
            if card.get(key):
                card[key] = _replace_all(card[key], EXTERNAL_VERB_FIXES)
        card["how_to_give"] = [INJECTION_HOW]
        reason = (card.get("pharmacist_check") or {}).get("reason")
        if not reason or reason == UNREVIEWED_REASON:
            reason = INJECTION_REASON
        card["pharmacist_check"] = {"needed": True, "reason": _replace_all(reason, EXTERNAL_VERB_FIXES)}
    if all(m["medication_id"] in ids for m in medications):  # 먹는 약이 함께 있으면 그 약 이야기일 수 있어 그대로 둔다
        kept = [s for s in _SENTENCE.split(guide.get("summary") or "") if not _INGEST.search(s)]
        guide["summary"] = " ".join(kept) or INJECTION_HOW
        guide["with_this_medicine"] = [
            t for t in guide.get("with_this_medicine") or [] if not _INGEST.search(t.get("text") or "")
        ]
    return guide
