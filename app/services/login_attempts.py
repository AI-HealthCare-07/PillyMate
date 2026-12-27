"""로그인 비밀번호를 5번 틀리면 10분 동안 그 이메일의 로그인을 막는다 (Redis).

- 서버가 uvicorn --workers 3이라 프로세스 메모리로 세면 프로세스마다 따로 세진다. 그래서 Redis에 센다.
- 비밀번호를 확인하기 전에 먼저 한 번을 센다. 한꺼번에 많이 보내도 5번까지만 확인하게 하려는 것이다. 로그인하면 지운다.
- 가입하지 않은 이메일도 똑같이 센다. 다르게 답하면 가입한 이메일인지 알 수 있다.
- 이메일 원문은 Redis에 두지 않고 SHA-256만 키로 쓴다.
- Redis에 닿지 않으면 세지 않고 로그인하게 둔다(Redis가 멈췄다고 아무도 로그인하지 못하면 안 된다).
  닿지 않은 뒤 SKIP_SECONDS 동안은 다시 찾지 않아서 로그인이 매번 늦어지지 않는다.
"""

import hashlib
import logging
import time

from fastapi import HTTPException, status
from redis.asyncio import Redis, from_url
from redis.exceptions import RedisError

from app.core import config

logger = logging.getLogger(__name__)

MAX_FAILURES = 5
LOCK_SECONDS = 600
LOCKED_MESSAGE = (
    f"비밀번호를 {MAX_FAILURES}번 틀려서 {LOCK_SECONDS // 60}분 동안 로그인할 수 없어요. 잠시 후 다시 시도해 주세요."
)
CONNECT_SECONDS = 1
SKIP_SECONDS = 60
_skip_until = 0.0


def _client() -> Redis | None:
    if time.monotonic() < _skip_until:
        return None
    return from_url(config.REDIS_URL, socket_connect_timeout=CONNECT_SECONDS, socket_timeout=CONNECT_SECONDS)


def _key(email: str) -> str:
    return f"login:failures:{hashlib.sha256(email.strip().lower().encode()).hexdigest()}"


def _redis_failed(error: RedisError) -> None:
    global _skip_until
    _skip_until = time.monotonic() + SKIP_SECONDS
    logger.warning("Redis에 닿지 않아 로그인 시도 횟수를 세지 못했어요: %s", type(error).__name__)


def _locked() -> HTTPException:
    return HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=LOCKED_MESSAGE)


async def count_attempt(email: str) -> int:
    """비밀번호를 확인하기 전에 부른다. 이번이 몇 번째인지 돌려주고, 이미 5번 틀렸으면 429. 세지 못했으면 0."""
    client = _client()
    if client is None:
        return 0
    try:
        async with client, client.pipeline(transaction=True) as pipe:
            # 처음 셀 때만 만료를 건다(nx). 막힌 뒤에 계속 눌러도 막히는 시간이 늘어나지 않는다
            pipe.incr(_key(email))
            pipe.expire(_key(email), LOCK_SECONDS, nx=True)
            attempt = int((await pipe.execute())[0])
    except RedisError as error:
        _redis_failed(error)
        return 0
    if attempt > MAX_FAILURES:
        raise _locked()
    return attempt


async def lock_if_last(email: str, attempt: int) -> None:
    """틀린 뒤에 부른다. 5번째로 틀렸으면 지금부터 10분을 다시 재고 429."""
    if attempt < MAX_FAILURES:
        return
    client = _client()
    if client is not None:
        try:
            async with client:
                await client.expire(_key(email), LOCK_SECONDS)
        except RedisError as error:
            _redis_failed(error)
    raise _locked()


async def clear_attempts(email: str) -> None:
    """로그인에 성공하면 센 횟수를 지운다."""
    client = _client()
    if client is None:
        return
    try:
        async with client:
            await client.delete(_key(email))
    except RedisError as error:
        _redis_failed(error)
