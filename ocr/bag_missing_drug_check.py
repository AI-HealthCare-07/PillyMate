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


def printed_drug_names(texts: list[str]) -> set[str]:
    """글자 상자 문자열 중 허가 사전의 3글자 이상 상표와 일치하는 상표 키 집합."""
    known = permit_brand_keys()
    found: set[str] = set()
    for text in texts:
        key = brand_key(text)
        if len(key) >= MIN_BRAND_LEN and key in known:
            found.add(key)
    return found


def missing_drug_names(printed: set[str], medications: list[dict[str, Any]]) -> set[str]:
    """인쇄된 상표 중 파싱/정리 결과(name, name_before_correction, 명칭)에 없는 상표 키 집합."""
    if not printed:
        return set()
    extracted: set[str] = set()
    for med in medications:
        for field in ("name", "name_before_correction", "명칭"):
            key = brand_key(med.get(field))
            if key:
                extracted.add(key)
    return printed - extracted
