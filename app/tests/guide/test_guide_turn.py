"""같은 처방의 가이드는 한 요청만 만든다 (guide_turn). Redis는 가짜로 바꿔 순서만 본다."""

import asyncio
from types import SimpleNamespace

import pytest
from redis.exceptions import ConnectionError as RedisConnectionError
from redis.exceptions import LockNotOwnedError
from redis.exceptions import TimeoutError as RedisTimeoutError

from app.services import guide_turn as turn


class FakeRedis:
    held: set[str] = set()
    extended = 0
    down = False
    lookups = 0
    extend_errors: list[Exception] = []

    def lock(self, name, **_):
        return FakeLock(name)

    async def aclose(self):
        pass


class FakeLock:
    def __init__(self, name):
        self.name, self.local = name, SimpleNamespace(token=None)

    async def acquire(self):
        FakeRedis.lookups += 1
        await asyncio.sleep(0)
        if FakeRedis.down:
            raise RedisConnectionError
        if self.name in FakeRedis.held:
            return False
        FakeRedis.held.add(self.name)
        self.local.token = b"mine"
        return True

    async def locked(self):
        return self.name in FakeRedis.held

    async def extend(self, _seconds, replace_ttl=False):
        if FakeRedis.extend_errors:
            raise FakeRedis.extend_errors.pop(0)
        FakeRedis.extended += 1

    async def release(self):
        FakeRedis.held.discard(self.name)


@pytest.fixture(autouse=True)
def fake_redis(monkeypatch):
    FakeRedis.held, FakeRedis.down, FakeRedis.lookups, FakeRedis.extended = set(), False, 0, 0
    FakeRedis.extend_errors = []
    monkeypatch.setattr(turn, "from_url", lambda *_, **__: FakeRedis())
    monkeypatch.setattr(turn, "POLL_SECONDS", 0.005)
    monkeypatch.setattr(turn, "_skip_until", 0.0)
    monkeypatch.setattr(turn, "_acquiring", asyncio.Lock())


async def _run(prescription_id, made, seconds=0.03, fail=False):
    async with turn.guide_turn(prescription_id) as mine:
        if mine:
            made.append(prescription_id)
            await asyncio.sleep(seconds)
            if fail:
                raise RuntimeError
        return mine


def test_only_one_of_ten_requests_makes_the_guide():
    async def run():
        made = []
        results = await asyncio.gather(*(_run(1, made) for _ in range(10)))
        assert made == [1]
        assert results.count(True) == 1

    asyncio.run(run())


def test_other_prescription_does_not_wait():
    async def run():
        made = []
        slow = asyncio.create_task(_run(1, made, seconds=5))
        await asyncio.sleep(0.01)
        assert await asyncio.wait_for(_run(2, made), 1) is True
        slow.cancel()

    asyncio.run(run())


def test_failure_releases_the_turn():
    async def run():
        made = []
        with pytest.raises(RuntimeError):
            await _run(1, made, fail=True)
        assert FakeRedis.held == set()
        assert await _run(1, made) is True

    asyncio.run(run())


def test_without_redis_everyone_makes_and_redis_is_asked_once():
    async def run():
        FakeRedis.down = True
        made = []
        assert all(await asyncio.gather(*(_run(1, made) for _ in range(5))))
        assert FakeRedis.lookups == 1  # 닿지 않은 뒤에는 잠깐 Redis를 찾지 않는다

    asyncio.run(run())


def test_turn_is_extended_only_while_making(monkeypatch):
    """만들던 서버가 멈추면 짧게 풀리도록 잠금은 짧고, 만드는 동안만 늘린다."""
    monkeypatch.setattr(turn, "RENEW_SECONDS", 0.01)

    async def run():
        await _run(1, [], seconds=0.1)
        extended = FakeRedis.extended
        assert extended >= 2
        await asyncio.sleep(0.05)
        assert FakeRedis.extended == extended

    asyncio.run(run())


@pytest.mark.parametrize(("error", "keeps_going"), [(RedisTimeoutError(), True), (LockNotOwnedError("gone"), False)])
def test_one_failed_extension_does_not_give_up_the_turn(monkeypatch, error, keeps_going):
    """Redis가 잠깐 멈추면 다시 늘린다. 예전에는 한 번 실패하면 그만둬, 생성 중에 잠금이 풀려 다음 요청이 502를 받았다."""
    monkeypatch.setattr(turn, "RENEW_SECONDS", 0.01)
    FakeRedis.extend_errors = [error]

    asyncio.run(_run(1, [], seconds=0.1))

    assert (FakeRedis.extended > 0) is keeps_going
