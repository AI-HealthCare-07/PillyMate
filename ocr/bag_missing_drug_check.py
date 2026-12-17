"""약봉투 글자 상자에 인쇄된 약 이름이 결과 목록에서 빠졌는지 허가 사전으로 확인한다.

기존 a 양식은 [분류] 대괄호 하나만 못 읽어도 그 약이 통째로 빠지는데 판정이 OK로 남았다.
식약처 허가 사전(permit_drug_names.csv)의 3글자 이상 상표로 빠진 약을 보조 감지해,
누락이 의심되면 RETAKE(다시 찍기)로 막거나 새 레이아웃 파서를 호출하는 근거로 쓴다.
"""

from __future__ import annotations

import re
from functools import lru_cache
from typing import Any

from ocr.drug_name_spelling_correction import compare_key, load_permit_drug_names
from ocr.text_layout_utils import build_rows, compact

_NAME_HEAD = re.compile(r"[(\[/（［／]")
_FIRST_DIGIT = re.compile(r"\d")
MIN_BRAND_LEN = 3


def brand_key(name: str | None) -> str:
    """약 이름 → 괄호·'/'·'_(성상)'·첫 숫자 앞의 정규화 상표 키."""
    head = _NAME_HEAD.split(name or "", maxsplit=1)[0].strip().rstrip("_….")
    key = compare_key(head)
    return _FIRST_DIGIT.split(key, maxsplit=1)[0]


@lru_cache(maxsize=1)
def permit_brand_keys() -> frozenset[str]:
    """허가 사전의 3글자 이상 상표 키 집합."""
    return frozenset(key for entry in load_permit_drug_names() if len(key := brand_key(entry.name)) >= MIN_BRAND_LEN)


# 상표 바로 뒤에 이어지면 '다른 약을 예로 든 안내 문장'으로 보는 말 ('타이레놀 등과 함께 복용금지', '부루펜 및 …')
_MENTION_FOLLOWERS = re.compile(r"^(?:등|과|와|및|또는|이나|나|성분|계열|류|같은|처럼|[,·/、])")
# 상표 뒤 같은 문구 안에 나오면 주의·병용금지·상담 안내로 보는 말 ('타이레놀 복용 중이면 의사와 상담')
_MENTION_CONTEXT = re.compile(r"함께|병용|동시|중복|금지|상담|복용\s*중|드시지|먹이지|피하|성분")
# 상표 바로 앞 문구가 이렇게 끝나면 예시로 든 다른 약이다 ('다른 해열제(예: 타이레놀)')
_MENTION_PRECEDERS = re.compile(r"(?:함께|병용|중복|다른|예\s*[:)]?)$")
# 상자 사이 빈틈이 글자 높이의 이 배수 이하이면 같은 문구로 본다 (표의 다른 열은 이보다 멀다)
_PHRASE_GAP_RATIO = 1.2
_PHRASE_MAX_BOXES = 4


def _known_brand(text: str) -> str | None:
    key = brand_key(text)
    return key if len(key) >= MIN_BRAND_LEN and key in permit_brand_keys() else None


def _phrase(row: list[Any], index: int, step: int) -> str:
    """row[index]에서 step(+1 뒤 / -1 앞) 방향으로 붙어 있는 상자들의 문구."""
    parts: list[str] = []
    current = row[index]
    j = index + step
    while 0 <= j < len(row) and len(parts) < _PHRASE_MAX_BOXES:
        nxt = row[j]
        gap = nxt.x0 - current.x1 if step > 0 else current.x0 - nxt.x1
        if gap > _PHRASE_GAP_RATIO * max(current.h, nxt.h):
            break
        parts.append(nxt.text.strip())
        current = nxt
        j += step
    return " ".join(parts if step > 0 else reversed(parts))


def _is_mention(row: list[Any], start: int, end: int) -> bool:
    """인쇄된 상표(row[start..end])가 약 이름 칸이 아니라 주의·효능 문장 속에서 예로 든 다른 약인지."""
    after = compact(_phrase(row, end, +1))
    before = compact(_phrase(row, start, -1))
    return bool(_MENTION_FOLLOWERS.match(after) or _MENTION_CONTEXT.search(after) or _MENTION_PRECEDERS.search(before))


def _adjacent_brand(row: list[Any], start: int) -> tuple[str, int] | None:
    """row[start]부터 같은 행에 바로 붙어 있는 상자(최대 3개)를 이어 가장 긴 허가 상표를 찾는다.

    예: '세토펜' | '현탁액'이 두 상자로 나뉘어 읽혀도 합쳐서 '세토펜현탁액'으로 잡는다.
    """
    best: tuple[str, int] | None = None
    joined = row[start].text.strip()
    if key := _known_brand(joined):
        best = (key, start)
    current = row[start]
    for end in range(start + 1, min(len(row), start + 3)):
        nxt = row[end]
        if nxt.x0 - current.x1 > _PHRASE_GAP_RATIO * max(current.h, nxt.h):
            break
        nxt_text = nxt.text.strip()
        if not nxt_text or _NAME_HEAD.match(nxt_text) or _FIRST_DIGIT.match(nxt_text):
            break
        joined += nxt_text
        if (key := _known_brand(joined)) and (best is None or len(key) > len(best[0])):
            best = (key, end)
        current = nxt
    return best


def printed_drug_names(items: list[Any]) -> set[str]:
    """글자 상자 중 허가 사전의 3글자 이상 상표와 일치하는 상표 키 집합.

    items가 좌표 있는 글자 상자면 같은 행의 붙은 상자를 이어 상표를 찾고,
    '타이레놀 등과 함께 복용금지'처럼 주의·효능 문장 속에서 예로 든 다른 약 상표는 뺀다.
    문자열 목록이면 문구를 볼 수 없어 상자 글자만 본다.
    """
    found: set[str] = set()
    if items and all(hasattr(item, "x0") for item in items):
        for row in build_rows(items):
            i = 0
            while i < len(row):
                match = _adjacent_brand(row, i)
                if match:
                    key, end = match
                    if not _is_mention(row, i, end):
                        found.add(key)
                    i = end + 1
                else:
                    i += 1
        return found
    for text in items:
        key = _known_brand(text)
        if key:
            found.add(key)
    return found


def missing_drug_names(printed: set[str] | list[str], medications: list[dict[str, Any]]) -> set[str]:
    """인쇄된 상표 중 파싱/정리 결과(name, name_before_correction, 명칭)에 없는 상표 키 집합.

    이름이 여러 상자로 쪼개지거나 영수증에서 말줄임표로 잘려 앞부분 상표(3글자 이상)만 잡힌 경우
    결과 약 이름 상표의 접두사(`ext.startswith(p)`)이면 찾은 것으로 본다.
    """
    if not printed:
        return set()
    extracted: set[str] = set()
    for med in medications:
        for field in ("name", "name_before_correction", "명칭"):
            key = brand_key(med.get(field))
            if key:
                extracted.add(key)
    return {
        p for p in printed if not any(ext == p or (len(p) >= MIN_BRAND_LEN and ext.startswith(p)) for ext in extracted)
    }
