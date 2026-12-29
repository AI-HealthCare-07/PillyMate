"""용법에 적힌 먹는 때(아침·점심·저녁·자기 전) 읽기. 가이드와 복약 알림·체크·투약의뢰서가 같이 쓴다.

가이드만 용법의 '점심'을 읽고 알림은 하루 횟수만 봐서, 점심 약의 알림이 아침에 갔다 (12/29). 규칙을 여기 한 곳에 둔다.
"""

import re

SLOT_ORDER = ["아침", "점심", "저녁", "자기 전"]
SLOT_WORDS = {
    "아침": "아침",
    "점심": "점심",
    "저녁": "저녁",
    "취침": "자기 전",
    "자기전": "자기 전",
    "잠들기전": "자기 전",
}


def slots_from_usage(usage: str | None, daily_count: int | None) -> list[str] | None:
    """용법 문구에 시간대 단어가 있고 그 개수가 하루 횟수와 맞으면 그 시간대를 쓴다. 아니면 None."""
    text = re.sub(r"\s", "", usage or "")
    found = {slot for word, slot in SLOT_WORDS.items() if word in text}
    slots = [s for s in SLOT_ORDER if s in found]
    return slots if slots and daily_count and len(slots) == daily_count else None
