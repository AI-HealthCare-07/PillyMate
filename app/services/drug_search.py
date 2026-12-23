"""S-04 약 검색: 약 이름 일부 → 허가 품목 후보. 보호자가 하나를 골라 제품을 확정한다.

데이터는 가이드가 쓰는 허가정보 색인(permit_ingredient_index.default_permit_index)을 그대로 쓴다.
- 이름 비교는 가이드와 같은 규칙(name_key)으로 한다: 띄어쓰기·함량·괄호·포장 규격을 무시한다.
- 성분 이름으로 찾아도 나온다 (예: '돔페리돈'). 이름이 맞는 후보가 먼저다.
- 수출용 품목은 국내 처방에 나오지 않으므로 뺀다.
- 성분은 가이드와 같은 비교용 이름으로 돌려준다: '[M223098]아목시실린수화물' → '아목시실린'.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.services.guide.permit_ingredient_index import PermitItem, default_permit_index, ingredient_key, name_key

# 허가 품목명에서 이름 뒤 꼬리표(성분·수출명)가 시작하는 곳: '듀오넥스건조시럽[(아목시실린.클라불란산칼륨(7:1)]'.
# OCR 화면 이름(ocr_result_formatter.main_drug_name)과 달리 '/'에서는 자르지 않는다. '글루코반스정500/2.5밀리그램'과
# '500/5밀리그램'이 모두 '글루코반스정500'으로 보여 보호자가 고를 수 없다.
NAME_TAIL = re.compile(r"[(\[（［]")
MIN_QUERY_LEN = 2  # 한 글자로는 후보가 너무 많다
DEFAULT_LIMIT = 10
MAX_LIMIT = 20


@dataclass(frozen=True)
class DrugCandidate:
    item_seq: str  # 품목기준코드 → medication.item_seq
    name: str  # 화면용 짧은 이름 (괄호·대괄호 앞까지)
    official_name: str  # 허가 품목명 그대로
    ingredient: str  # 비교용 성분 이름. 여러 성분이면 '+'로 잇는다 → medication.ingredient


def to_candidate(item: PermitItem) -> DrugCandidate:
    return DrugCandidate(
        item_seq=item.item_seq,
        name=NAME_TAIL.split(item.item_name, maxsplit=1)[0].strip() or item.item_name,
        official_name=item.item_name,
        ingredient="+".join(sorted(item.ingredients)),
    )


def search_drugs(query: str, limit: int = DEFAULT_LIMIT) -> list[DrugCandidate]:
    """이름이 query로 시작하는 품목 → 이름에 query가 든 품목 → 성분에 query가 든 품목 순서로 limit개까지."""
    key = name_key(query)
    if len(key) < MIN_QUERY_LEN:
        return []
    limit = max(1, min(limit, MAX_LIMIT))
    index = default_permit_index()

    starts: list[PermitItem] = []
    contains: list[PermitItem] = []
    for name, items in index.by_name.items():
        if name.startswith(key):
            starts.extend(items)
        elif key in name:
            contains.extend(items)
    ingr = ingredient_key(query)
    by_ingredient = [it for s, its in index.by_ingredients.items() if ingr and any(ingr in x for x in s) for it in its]

    found: list[DrugCandidate] = []
    seen: set[str] = set()
    for group in (starts, contains, by_ingredient):
        for item in sorted(group, key=lambda it: len(it.item_name)):  # 같은 묶음 안에서는 짧은(기본) 이름이 먼저
            if item.item_seq in seen or "수출용" in item.item_name:
                continue
            seen.add(item.item_seq)
            found.append(to_candidate(item))
            if len(found) >= limit:
                return found
    return found


def find_by_item_seq(item_seq: str) -> DrugCandidate | None:
    """품목기준코드 → 제품 1개. 허가정보에 없는 번호면 None (확정 API가 422로 막는다)."""
    item = default_permit_index().by_seq.get(item_seq.strip())
    return to_candidate(item) if item else None
