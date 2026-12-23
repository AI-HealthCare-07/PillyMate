"""식약처 DUR 품목정보 API(DURPrdlstInfoService03)로 약 1개(품목기준코드)의 병용금기·효능군중복 정보를 받는다.

- 공공데이터포털 '식품의약품안전처_의약품안전사용서비스(DUR)품목정보'(15059486)는 이용허락범위 '제한 없음'이다.
  같은 내용의 CSV(한국의약품안전관리원_병용금기약물, 공공누리 제2유형·상업적 이용금지)와 달리 표를 Git·이미지에 넣지 않고
  필요할 때 품목별로 물어본다. 키는 MFDS_API_KEY(연령 금기와 같은 서비스)이고 로그·오류 문장에 남기지 않는다.
- 병용금기(getUsjntTabooInfoList03): 이 품목과 함께 쓰면 안 되는 상대 성분·품목과 금기 사유(PROHBT_CONTENT)·조건(REMARK) 원문.
- 효능군중복(getEfcyDplctInfoList03): 이 품목의 효능군(EFFECT_NAME, 예: 해열진통소염제)과 계열(SERS_NAME).
- 같은 품목은 CACHE_SECONDS 동안 다시 묻지 않는다. 실패는 저장하지 않는다(다음에 다시 묻는다).
- 응답이 느려서(수 초에서 수십 초) 여러 품목은 fetch_items로 동시에 묻고, 한 품목의 두 표도 동시에 묻는다.
  같은 품목을 동시에 물으면 한 번만 묻고 나머지는 그 결과를 기다린다.
- 받은 결과는 Redis에도 둔다. 서버 프로세스가 여러 개이거나 다시 시작해도 다시 기다리지 않게 하려는 것이다.
  약 품목의 공개 정보만 넣고 아이·처방 정보는 넣지 않는다. Redis에 닿지 않으면 프로세스 메모리만 쓴다.
"""

from __future__ import annotations

import json
import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from functools import cache
from typing import cast

import httpx
import redis

from app.core import config
from app.services.guide.mfds_drug_info_api import MfdsApiError, MfdsTemporaryError, permit_key

logger = logging.getLogger(__name__)

TABOO_OP = "getUsjntTabooInfoList03"
EFFICACY_OP = "getEfcyDplctInfoList03"
PAGE_SIZE = 500  # 이 API가 한 번에 주는 최대 개수
MAX_PAGES = 4  # 품목 하나의 병용금기가 2,000건을 넘는 일은 없다고 보고 끊는다
CACHE_SECONDS = 24 * 60 * 60  # DUR 고시는 자주 바뀌지 않는다
# 응답이 3초에서 37초까지 걸렸다 (12-21 실측, 클래리시드 262건). 요청 하나의 제한이고, 넘으면 '확인하지 못함'으로 알린다.
# nginx 대기 시간이 90초(infra/nginx의 proxy_read_timeout)라, 더 늘리면 안내 대신 504가 날 수 있다.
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


_item_locks: dict[str, threading.Lock] = {}
REDIS_KEY = "dur:item:v1:{}"  # DurItemInfo 모양을 바꾸면 v를 올린다
REDIS_TIMEOUT_SECONDS = 1.0
REDIS_RETRY_SECONDS = 60  # Redis에 닿지 않으면 이 시간 동안 다시 시도하지 않는다
_redis_down: list[float] = []


def clear_cache() -> None:
    """이 프로세스의 메모리만 비운다 (Redis는 그대로)."""
    _cache.clear()
    _last_failure.clear()


@cache
def _redis_client() -> redis.Redis | None:
    return redis.Redis.from_url(
        config.REDIS_URL,
        decode_responses=True,
        socket_timeout=REDIS_TIMEOUT_SECONDS,
        socket_connect_timeout=REDIS_TIMEOUT_SECONDS,
    )


def _redis() -> redis.Redis | None:
    if _redis_down and time.monotonic() - _redis_down[0] < REDIS_RETRY_SECONDS:
        return None
    return _redis_client()


def _redis_failed(e: Exception) -> None:
    _redis_down[:] = [time.monotonic()]
    logger.warning("DUR 결과를 Redis에 두지 못해 메모리만 써요: %s", type(e).__name__)


def _load_shared(item_seqs: list[str]) -> None:
    """Redis에 있는 결과를 이 프로세스 메모리로 가져온다. 없거나 읽지 못하면 그대로 둔다."""
    client = _redis() if item_seqs else None
    if client is None:
        return
    try:
        rows = cast(list[str | None], client.mget([REDIS_KEY.format(s) for s in item_seqs]))
    except redis.RedisError as e:
        _redis_failed(e)
        return
    for seq, raw in zip(item_seqs, rows, strict=True):
        if not raw:
            continue
        try:
            d = json.loads(raw)
            info = DurItemInfo(
                item_seq=seq,
                ingredient_codes=frozenset(d["ingredient_codes"]),
                taboo=tuple(TabooRule(**t) for t in d["taboo"]),
                effect_names=frozenset(d["effect_names"]),
            )
            # 받은 때부터 24시간이 지나면 다시 묻는다 (Redis에서 가져온 때부터가 아니라)
            age = max(0.0, time.time() - float(d["fetched_at"]))
        except (ValueError, KeyError, TypeError):
            continue
        _cache[seq] = (time.monotonic() - age, info)


def _save_shared(info: DurItemInfo) -> None:
    client = _redis()
    if client is None:
        return
    body = {
        "ingredient_codes": sorted(info.ingredient_codes),
        "taboo": [asdict(t) for t in info.taboo],
        "effect_names": sorted(info.effect_names),
        "fetched_at": time.time(),
    }
    try:
        client.set(REDIS_KEY.format(info.item_seq), json.dumps(body, ensure_ascii=False), ex=CACHE_SECONDS)
    except redis.RedisError as e:
        _redis_failed(e)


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
    started = time.monotonic()
    with _item_locks.setdefault(item_seq, threading.Lock()):
        if _fresh(item_seq):  # 기다리는 동안 다른 요청이 받아 왔다
            return _cache[item_seq][1]
        if _last_failure and _last_failure[0] >= started:  # 기다리는 동안 실패했으면 또 기다리지 않는다
            raise MfdsTemporaryError("식약처 DUR API가 조금 전에 실패해 다시 묻지 않아요")
        try:
            info = _request_item(item_seq, client)
        except MfdsApiError:
            _last_failure[:] = [time.monotonic()]
            raise
        _cache[item_seq] = (time.monotonic(), info)
    _save_shared(info)
    return info


def _request_item(item_seq: str, client: httpx.Client | None) -> DurItemInfo:
    own = client is None
    client = client or httpx.Client(timeout=TIMEOUT_SECONDS)
    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            taboo = pool.submit(_all_rows, client, TABOO_OP, item_seq)
            efficacy = pool.submit(_all_rows, client, EFFICACY_OP, item_seq)
            taboo_rows, efficacy_rows = taboo.result(), efficacy.result()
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
    return DurItemInfo(
        item_seq=item_seq,
        ingredient_codes=frozenset(c for r in taboo_rows + efficacy_rows if (c := _text(r.get("INGR_CODE")))),
        taboo=tuple(
            sorted(rules, key=lambda t: (t.partner_ingredient_code, t.partner_item_seq, t.reason, t.condition))
        ),
        effect_names=frozenset(e for r in efficacy_rows if (e := _text(r.get("EFFECT_NAME")))),
    )


def fetch_items(item_seqs: set[str]) -> dict[str, DurItemInfo]:
    """여러 품목을 동시에 묻는다. 하나라도 실패하면 MfdsApiError를 올린다(일부만 확인한 결과를 '확인함'으로 쓰지 않게)."""
    seqs = sorted(item_seqs)
    if not seqs:
        return {}
    _load_shared([s for s in seqs if not _fresh(s)])
    missing = [s for s in seqs if not _fresh(s)]
    if missing and _last_failure and time.monotonic() - _last_failure[0] < FAILURE_COOLDOWN_SECONDS:
        raise MfdsTemporaryError("식약처 DUR API가 조금 전에 실패해 잠시 묻지 않아요")
    try:
        with ThreadPoolExecutor(max_workers=min(MAX_WORKERS, len(seqs))) as pool:
            return dict(zip(seqs, pool.map(fetch_item, seqs), strict=True))
    except MfdsApiError:
        _last_failure[:] = [time.monotonic()]
        raise


def cached_items(item_seqs: set[str]) -> dict[str, DurItemInfo] | None:
    """이미 받아 둔 정보만 (API를 부르지 않는다). 하나라도 없으면 None = '확인하지 못함'. 챗봇처럼 기다릴 수 없는 곳에서 쓴다."""
    _load_shared([s for s in sorted(item_seqs) if not _fresh(s)])
    if not all(_fresh(s) for s in item_seqs):
        return None
    return {s: _cache[s][1] for s in item_seqs}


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
