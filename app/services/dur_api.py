"""식약처 DUR 품목정보 API(DURPrdlstInfoService03)로 약 1개(품목기준코드)의 병용금기·효능군중복 정보를 받는다.

- 공공데이터포털 '식품의약품안전처_의약품안전사용서비스(DUR)품목정보'(15059486)는 이용허락범위 '제한 없음'이다.
  같은 내용의 CSV(한국의약품안전관리원_병용금기약물, 공공누리 제2유형·상업적 이용금지)와 달리 표를 Git·이미지에 넣지 않고
  필요할 때 품목별로 물어본다. 키는 MFDS_API_KEY(연령 금기와 같은 서비스)이고 로그·오류 문장에 남기지 않는다.
- 병용금기(getUsjntTabooInfoList03): 이 품목과 함께 쓰면 안 되는 상대 성분·품목과 금기 사유(PROHBT_CONTENT)·조건(REMARK) 원문.
- 효능군중복(getEfcyDplctInfoList03): 이 품목의 효능군(EFFECT_NAME, 예: 해열진통소염제)과 계열(SERS_NAME).
- 같은 품목은 CACHE_SECONDS 동안 다시 묻지 않는다. 실패는 저장하지 않는다(다음에 다시 묻는다).
- 응답이 느려서(수 초에서 수십 초) 여러 품목은 fetch_items로 동시에 묻는다.
"""

from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

import httpx

from app.core import config
from app.services.guide.mfds_drug_info_api import MfdsApiError, MfdsTemporaryError, permit_key

TABOO_OP = "getUsjntTabooInfoList03"
EFFICACY_OP = "getEfcyDplctInfoList03"
PAGE_SIZE = 500  # 이 API가 한 번에 주는 최대 개수
MAX_PAGES = 4  # 품목 하나의 병용금기가 2,000건을 넘는 일은 없다고 보고 끊는다
CACHE_SECONDS = 24 * 60 * 60  # DUR 고시는 자주 바뀌지 않는다
# 응답이 3초에서 37초까지 걸렸다 (12-21 실측, 클래리시드 262건). 요청 하나의 제한이고, 넘으면 '확인하지 못함'으로 알린다.
# 품목 하나에 병용금기·효능군을 차례로 묻는데 nginx 대기 시간은 기본 60초라, 더 늘리면 안내 대신 504가 날 수 있다.
TIMEOUT_SECONDS = 30.0
MAX_WORKERS = 6
FAILURE_COOLDOWN_SECONDS = (
    60  # 실패한 뒤 이 시간 동안은 다시 묻지 않고 바로 실패로 본다 (가이드·홈이 시간 초과를 거듭 기다리지 않게)
)


@dataclass(frozen=True)
class TabooRule:
    """이 품목과 함께 쓰면 안 되는 상대 하나. 문장은 DUR 원문 그대로다."""

    partner_ingredient_code: str  # DUR 성분코드 (예: D000719)
    partner_ingredient_name: str  # 한글 성분 이름 (예: 미졸라스틴)
    partner_item_seq: str
    reason: str  # PROHBT_CONTENT
    condition: str  # REMARK ('' 이면 조건 없음)


@dataclass(frozen=True)
class DurItemInfo:
    item_seq: str
    ingredient_codes: frozenset[str]  # 이 품목의 DUR 성분코드 (병용금기·효능군중복 응답의 INGR_CODE)
    taboo: tuple[TabooRule, ...]
    effect_names: frozenset[str]  # 효능군 (예: 해열진통소염제)


_cache: dict[str, tuple[float, DurItemInfo]] = {}
_last_failure: list[float] = []  # 마지막 실패 시각 (monotonic), 0개 또는 1개


def clear_cache() -> None:
    _cache.clear()
    _last_failure.clear()


def _page(client: httpx.Client, op: str, item_seq: str, page: int) -> tuple[list[dict], int]:
    res = client.get(
        f"{config.MFDS_DUR_URL}/{op}",
        params={
            "serviceKey": permit_key(),
            "type": "json",
            "pageNo": page,
            "numOfRows": PAGE_SIZE,
            "itemSeq": item_seq,
        },
    )
    if res.status_code != 200:
        error = MfdsTemporaryError if res.is_server_error else MfdsApiError
        raise error(f"식약처 DUR API {res.status_code}")
    try:
        payload = res.json()
    except ValueError as e:
        raise MfdsTemporaryError("식약처 DUR API 응답이 JSON이 아니에요") from e
    if not isinstance(payload, dict):
        raise MfdsTemporaryError("식약처 DUR API 응답이 JSON이 아니에요")
    header = payload.get("header") or {}
    if str(header.get("resultCode", "00")) != "00":
        raise MfdsApiError(f"식약처 DUR API 결과 코드 {header.get('resultCode')}")
    body = payload.get("body") or {}
    items = body.get("items") or []
    if isinstance(items, dict):  # 결과가 1건이면 dict로 올 때가 있다
        items = items.get("item") or []
    rows = items if isinstance(items, list) else [items]
    try:
        total = int(body.get("totalCount") or len(rows))
    except (TypeError, ValueError):
        total = len(rows)
    return [r for r in rows if isinstance(r, dict)], total


def _all_rows(client: httpx.Client, op: str, item_seq: str) -> list[dict]:
    rows: list[dict] = []
    for page in range(1, MAX_PAGES + 1):
        got, total = _page(client, op, item_seq, page)
        rows += got
        if not got or len(rows) >= total:
            break
    # 다른 품목 행이 섞여 오지 않게 이 품목 것만 쓴다
    return [r for r in rows if str(r.get("ITEM_SEQ") or "") == item_seq]


def _text(value: object) -> str:
    return " ".join(str(value or "").split())


def fetch_item(item_seq: str, client: httpx.Client | None = None) -> DurItemInfo:
    """품목 하나의 DUR 병용금기·효능군 정보. 식약처 API 실패는 MfdsApiError로 올린다."""
    cached = _cache.get(item_seq)
    if cached and time.monotonic() - cached[0] < CACHE_SECONDS:
        return cached[1]
    own = client is None
    client = client or httpx.Client(timeout=TIMEOUT_SECONDS)
    try:
        taboo_rows = _all_rows(client, TABOO_OP, item_seq)
        efficacy_rows = _all_rows(client, EFFICACY_OP, item_seq)
    except httpx.HTTPError as e:
        raise MfdsTemporaryError("식약처 DUR API에 연결하지 못했어요") from e
    finally:
        if own:
            client.close()
    rules = {
        TabooRule(
            partner_ingredient_code=_text(r.get("MIXTURE_INGR_CODE")),
            partner_ingredient_name=_text(r.get("MIXTURE_INGR_KOR_NAME")),
            partner_item_seq=_text(r.get("MIXTURE_ITEM_SEQ")),
            reason=_text(r.get("PROHBT_CONTENT")),
            condition=_text(r.get("REMARK")),
        )
        for r in taboo_rows
    }
    info = DurItemInfo(
        item_seq=item_seq,
        ingredient_codes=frozenset(c for r in taboo_rows + efficacy_rows if (c := _text(r.get("INGR_CODE")))),
        taboo=tuple(
            sorted(rules, key=lambda t: (t.partner_ingredient_code, t.partner_item_seq, t.reason, t.condition))
        ),
        effect_names=frozenset(e for r in efficacy_rows if (e := _text(r.get("EFFECT_NAME")))),
    )
    _cache[item_seq] = (time.monotonic(), info)
    return info


def fetch_items(item_seqs: set[str]) -> dict[str, DurItemInfo]:
    """여러 품목을 동시에 묻는다. 하나라도 실패하면 MfdsApiError를 올린다(일부만 확인한 결과를 '확인함'으로 쓰지 않게)."""
    seqs = sorted(item_seqs)
    if not seqs:
        return {}
    missing = [s for s in seqs if not _fresh(s)]
    if missing and _last_failure and time.monotonic() - _last_failure[0] < FAILURE_COOLDOWN_SECONDS:
        raise MfdsTemporaryError("식약처 DUR API가 조금 전에 실패해 잠시 묻지 않아요")
    try:
        with ThreadPoolExecutor(max_workers=min(MAX_WORKERS, len(seqs))) as pool:
            return dict(zip(seqs, pool.map(fetch_item, seqs), strict=True))
    except MfdsApiError:
        _last_failure[:] = [time.monotonic()]
        raise


def _fresh(item_seq: str) -> bool:
    cached = _cache.get(item_seq)
    return bool(cached and time.monotonic() - cached[0] < CACHE_SECONDS)


def taboo_between(a: DurItemInfo, b: DurItemInfo) -> tuple[TabooRule, ...]:
    """a와 b가 DUR 병용금기 조합이면 그 규칙들(a 쪽 목록 + b 쪽 목록, 같은 사유·조건은 한 번). 아니면 ()."""

    def hits(x: DurItemInfo, y: DurItemInfo) -> list[TabooRule]:
        return [
            t
            for t in x.taboo
            if (t.partner_ingredient_code and t.partner_ingredient_code in y.ingredient_codes)
            or (t.partner_item_seq and t.partner_item_seq == y.item_seq)
        ]

    seen: set[tuple[str, str]] = set()
    out: list[TabooRule] = []
    for t in hits(a, b) + hits(b, a):
        if (t.reason, t.condition) not in seen:
            seen.add((t.reason, t.condition))
            out.append(t)
    return tuple(out)
