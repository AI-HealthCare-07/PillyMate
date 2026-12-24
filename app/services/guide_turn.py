"""같은 처방의 가이드를 한 요청만 만들게 하는 잠금 (Redis).

버튼을 여러 번 누르거나 두 기기에서 함께 누르면 요청마다 LLM을 불렀다. 저장은 UNIQUE가 한 줄로 막지만 비용은 막지 못한다.
- 잠금을 잡은 요청만 만들고, 나머지는 끝날 때까지 기다렸다가 저장된 가이드를 그대로 받는다.
- 잠금은 처방마다 따로라 다른 처방은 기다리지 않는다. 기다리는 동안 DB 연결을 잡고 있지 않는다.
- 잠금은 TURN_SECONDS만 잡고 만드는 동안 계속 늘린다. 만들던 서버가 멈추면 TURN_SECONDS 안에 풀린다.
- Redis에 닿지 않으면 잠금 없이 만든다(저장은 UNIQUE가 지킨다).
  닿지 않은 뒤 SKIP_SECONDS 동안은 Redis를 찾지 않는다: 없는 이름을 찾는 조회(약 4초)가 몰리면 MySQL 연결까지 늦어져 500이 났다.
"""

import asyncio
import logging
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from redis.asyncio import from_url
from redis.asyncio.lock import Lock
from redis.exceptions import LockError, RedisError

from app.core import config

logger = logging.getLogger(__name__)

TURN_SECONDS = 15  # 만들던 서버가 멈췄을 때 잠금이 남는 시간
RENEW_SECONDS = 4
WAIT_SECONDS = 75  # 가이드 생성 제한(60초)보다 조금 길게
POLL_SECONDS = 0.3
CONNECT_SECONDS = 1
SKIP_SECONDS = 60
_skip_until = 0.0
_acquiring = asyncio.Lock()  # 서버 프로세스마다 Redis 조회를 한 번에 하나만 한다 (끊긴 순간 조회가 몰리지 않게)


@asynccontextmanager
async def guide_turn(prescription_id: int) -> AsyncIterator[bool]:
    """True면 이 요청이 만들 차례. 다른 요청이 만들고 있으면 끝날 때까지 기다린 뒤 False."""
    global _skip_until
    if time.monotonic() < _skip_until:
        yield True
        return
    client = from_url(config.REDIS_URL, socket_connect_timeout=CONNECT_SECONDS, socket_timeout=CONNECT_SECONDS)
    lock = client.lock(f"guide:turn:{prescription_id}", timeout=TURN_SECONDS, blocking=False)
    held = False
    renewing = None
    try:
        try:
            async with _acquiring:
                try:
                    held = mine = time.monotonic() < _skip_until or await lock.acquire()
                except RedisError:
                    _skip_until = time.monotonic() + SKIP_SECONDS  # 기다리던 요청도 바로 알게 잠금 안에서 적는다
                    raise
            if lock.local.token:
                renewing = asyncio.create_task(_keep(lock))
            if not mine:
                await _wait_until_free(lock)
        except RedisError as error:
            logger.warning("Redis 잠금 없이 가이드를 만들어요: %s", type(error).__name__)
            mine = True
        yield mine
    finally:
        if renewing:
            renewing.cancel()
            await asyncio.gather(renewing, return_exceptions=True)
        try:
            if held and lock.local.token:
                await lock.release()
        except RedisError as error:  # 이미 풀렸거나 닿지 않음: 시간이 지나면 풀린다
            logger.warning("가이드 잠금 풀기 실패: %s", type(error).__name__)
        await client.aclose()


async def _keep(lock: Lock) -> None:
    """만드는 동안 잠금 시간을 계속 늘린다. Redis가 잠깐 멈춰 한 번 못 늘려도 다음 차례에 다시 늘린다.

    이미 풀린 잠금은 되살리지 않는다(그때는 두 번 만들어도 저장은 한 줄).
    """
    while True:
        await asyncio.sleep(RENEW_SECONDS)
        try:
            await lock.extend(TURN_SECONDS, replace_ttl=True)
        except LockError:
            logger.warning("가이드 잠금이 만드는 동안 풀렸어요")
            return
        except RedisError as error:
            logger.warning("가이드 잠금 늘리기 실패, 다시 시도해요: %s", type(error).__name__)


async def _wait_until_free(lock: Lock) -> None:
    for _ in range(int(WAIT_SECONDS / POLL_SECONDS)):
        if not await lock.locked():
            return
        await asyncio.sleep(POLL_SECONDS)
