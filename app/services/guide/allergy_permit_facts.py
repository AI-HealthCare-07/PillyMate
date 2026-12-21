"""처방 약마다 알레르기 확인에 쓸 식약처 허가정보(PermitFacts)를 찾아 약 dict의 'allergy_facts'에 붙인다.

- 아이 알레르기 입력 중 허가정보로 확인하는 분류(allergy_label_rules.ALLERGY_CATEGORIES)가 있을 때만 찾는다.
  알레르기가 없거나 약 성분 알레르기(이부프로펜 등)뿐이면 API를 부르지 않는다 (가이드 시간을 쓰지 않게).
- 첨가제는 제품마다 다르다 (같은 클래리트로마이신 건조시럽이라도 아스파탐이 든 것과 안 든 것이 있다).
  그래서 처방된 그 제품으로 확인된 품목(S-04에서 고른 품목기준코드, 보험코드, 이름 정확히 일치)만 쓴다.
  같은 성분의 다른 제품 문서는 쓰지 않는다 → 'allergy_facts'가 None → '앱이 확인하지 못했어요' 안내.
- 식약처 API(허가 상세 1번)로 받는다. 결과는 품목기준코드별로 메모리에 캐시한다 (찾음 7일, 못 찾음 1시간, 오류 2분).
  API를 못 쓰면 미리 받은 원문 파일의 주의사항 단락만 쓴다 (첨가제 칸이 없어 excipients=None).
- 약끼리 동시에 찾고 LOOKUP_BUDGET_SECONDS 안에 끝난 것만 쓴다. 늦은 약은 '확인 못 함'이 된다.
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, wait
from typing import Any

import httpx

from app.services.guide import unreviewed_drug_reference
from app.services.guide.allergy_label_rules import PermitFacts, categories_of, permit_facts, split_items
from app.services.guide.mfds_drug_info_api import MfdsApiError, fetch_permit_document
from app.services.guide.permit_ingredient_index import PermitIngredientIndex, default_permit_index

logger = logging.getLogger(__name__)

ALLERGY_FACTS_KEY = "allergy_facts"  # 약 dict에 붙이는 칸. 없으면 '찾지 않음', None이면 '찾았지만 없음'
LOOKUP_BUDGET_SECONDS = 4.0
REQUEST_TIMEOUT_SECONDS = 4.0
FOUND_TTL = 7 * 24 * 3600
MISS_TTL = 3600
ERROR_TTL = 120
MAX_WORKERS = 6
_PREFETCHED_SKIP_SECTIONS = ("side_effects", "storage", "careful")  # 신중 투여는 첨가제 분류 확인에 아직 쓰지 않음

FetchFacts = Callable[[str], "PermitFacts | None"]  # 품목기준코드 → 허가정보 (없으면 None)

_cache: dict[str, tuple[float, PermitFacts | None]] = {}
_cache_lock = threading.Lock()


def needs_permit_facts(allergies: list[str]) -> bool:
    return any(categories_of(a) for a in allergies)


def _prefetched_facts(item_seq: str) -> PermitFacts | None:
    """미리 받은 원문 파일의 주의사항 단락으로 만든 허가정보. 첨가제·주성분 칸은 파일에 없어 모른다."""
    _, src = unreviewed_drug_reference.default_prefetched().lookup(item_seq)
    if not src:
        return None
    items = [
        it for cat, text in src.doc.sections.items() if cat not in _PREFETCHED_SKIP_SECTIONS for it in split_items(text)
    ]
    return PermitFacts(item_seq, src.doc.item_name, (), None, tuple(items))


def fetch_facts(item_seq: str) -> PermitFacts | None:
    """품목 1개의 허가정보. 캐시 → 식약처 API → 미리 받은 파일 순서."""
    now = time.monotonic()
    with _cache_lock:
        hit = _cache.get(item_seq)
    if hit and hit[0] > now:
        return hit[1]
    result: PermitFacts | None = None
    ttl = MISS_TTL
    if unreviewed_drug_reference.lookup_enabled():
        try:
            with httpx.Client(timeout=REQUEST_TIMEOUT_SECONDS) as c:
                _, item = fetch_permit_document(c, item_seq)
            if item:
                result, ttl = permit_facts(item), FOUND_TTL
        except (MfdsApiError, httpx.HTTPError) as e:
            ttl = ERROR_TTL
            logger.warning("알레르기 확인용 식약처 허가정보 조회 실패: %s", type(e).__name__)
    if result is None:
        result = _prefetched_facts(item_seq)
    with _cache_lock:
        _cache[item_seq] = (time.monotonic() + ttl, result)
    return result


def same_product_item_seq(med: dict[str, Any], permit: PermitIngredientIndex) -> str | None:
    """처방된 그 제품의 품목기준코드. 같은 제품인지 확인되지 않으면 None (첨가제가 다를 수 있다)."""
    item, same = unreviewed_drug_reference.target_item(med, permit)
    return item.item_seq if item and same else None


def attach_allergy_facts(
    medications: list[dict[str, Any]],
    allergies: list[str],
    fetch: FetchFacts | None = None,
    permit: PermitIngredientIndex | None = None,
    budget_seconds: float = LOOKUP_BUDGET_SECONDS,
) -> list[dict[str, Any]]:
    """허가정보로 확인할 알레르기가 있으면 약마다 'allergy_facts'(PermitFacts 또는 None)를 붙인 새 목록. 없으면 그대로."""
    if not needs_permit_facts(allergies):
        return medications
    fetch = fetch or fetch_facts
    permit = permit or default_permit_index()
    seqs = {m["medication_id"]: same_product_item_seq(m, permit) for m in medications}
    found: dict[int, PermitFacts | None] = {}
    wanted = {seq for seq in seqs.values() if seq}
    if wanted:
        pool = ThreadPoolExecutor(max_workers=MAX_WORKERS)
        futures = {pool.submit(fetch, seq): seq for seq in wanted}
        done, not_done = wait(futures, timeout=budget_seconds)
        pool.shutdown(wait=False, cancel_futures=True)
        if not_done:
            logger.warning(
                "알레르기 확인용 허가정보 %d개가 %.0f초 안에 오지 않아 '확인 못 함'으로 둬요",
                len(not_done),
                budget_seconds,
            )
        by_seq: dict[str, PermitFacts | None] = {}
        for fut in done:
            try:
                by_seq[futures[fut]] = fut.result()
            except Exception as e:  # 조회 함수 밖 오류도 가이드를 막지 않는다
                logger.warning("알레르기 확인용 허가정보 만들기 실패: %s", type(e).__name__)
        found = {mid: by_seq.get(seq) if seq else None for mid, seq in seqs.items()}
    return [{**m, ALLERGY_FACTS_KEY: found.get(m["medication_id"])} for m in medications]
