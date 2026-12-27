"""로그인 5번 제한 (app/services/login_attempts.py). Redis는 가짜로 바꿔서 만료 시간까지 확인한다."""

from typing import Any
from unittest.mock import patch

from redis.exceptions import ConnectionError as RedisConnectionError
from starlette import status
from tortoise.contrib.test import TestCase

from app.services import login_attempts
from app.services.login_attempts import LOCK_SECONDS, LOCKED_MESSAGE
from app.tests.auth_apis.helpers import post, verified_signup_payload

PASSWORD = "pilly1234!"
WRONG = "nope12345"


class FakeRedis:
    def __init__(self) -> None:
        self.counts: dict[str, int] = {}
        self.ttl: dict[str, int] = {}

    async def __aenter__(self) -> "FakeRedis":
        return self

    async def __aexit__(self, *_: Any) -> None:
        return None

    def pipeline(self, transaction: bool = True) -> "FakePipeline":
        return FakePipeline(self)

    async def expire(self, key: str, seconds: int) -> None:
        self.ttl[key] = seconds

    async def delete(self, key: str) -> None:
        self.counts.pop(key, None)
        self.ttl.pop(key, None)


class FakePipeline:
    def __init__(self, redis: FakeRedis) -> None:
        self.redis = redis
        self.results: list[int] = []

    async def __aenter__(self) -> "FakePipeline":
        return self

    async def __aexit__(self, *_: Any) -> None:
        return None

    def incr(self, key: str) -> "FakePipeline":
        self.redis.counts[key] = self.redis.counts.get(key, 0) + 1
        self.results.append(self.redis.counts[key])
        return self

    def expire(self, key: str, seconds: int, nx: bool = False) -> "FakePipeline":
        if not (nx and key in self.redis.ttl):
            self.redis.ttl[key] = seconds
        return self

    async def execute(self) -> list[int]:
        return self.results


async def try_login(email: str, password: str) -> Any:
    return await post("/auth/login", json={"email": email, "password": password})


class TestLoginAttemptsAPI(TestCase):
    async def test_fifth_wrong_password_locks_even_the_right_one(self) -> None:
        await post("/auth/signup", json=await verified_signup_payload(email="lock@example.com"))
        await post("/auth/signup", json=await verified_signup_payload(email="other@example.com"))
        redis = FakeRedis()
        with patch.object(login_attempts, "_client", lambda: redis):
            codes = [(await try_login("lock@example.com", WRONG)).status_code for _ in range(4)]
            for key in redis.ttl:
                redis.ttl[key] = 1  # 첫 시도 뒤 시간이 거의 다 지남
            fifth = await try_login("LOCK@example.com", WRONG)  # 대소문자를 바꿔도 같은 이메일로 센다
            ttl_after_fifth = list(redis.ttl.values())
            right = await try_login("lock@example.com", PASSWORD)
            other = await try_login("other@example.com", PASSWORD)

        assert codes == [status.HTTP_401_UNAUTHORIZED] * 4
        assert (fifth.status_code, fifth.json()) == (status.HTTP_429_TOO_MANY_REQUESTS, {"detail": LOCKED_MESSAGE})
        assert ttl_after_fifth == [LOCK_SECONDS]  # 막히는 시간은 5번째로 틀린 때부터 잰다
        assert right.status_code == status.HTTP_429_TOO_MANY_REQUESTS
        assert other.status_code == status.HTTP_200_OK  # 다른 계정은 그대로 로그인한다
        assert all("example.com" not in key for key in redis.counts)

    async def test_locked_account_stays_locked_for_lookalike_emails(self) -> None:
        # DB(utf8mb4_0900_ai_ci)는 아래 글자를 모두 lock@example.com과 같다고 본다. 글자마다 따로 세면 5번 제한이 풀린다
        await post("/auth/signup", json=await verified_signup_payload(email="lock@example.com"))
        redis = FakeRedis()
        with patch.object(login_attempts, "_client", lambda: redis):
            for _ in range(5):
                await try_login("lock@example.com", WRONG)
            accented = [
                (await try_login(email, PASSWORD)).status_code
                for email in ("l\u00f3ck@example.com", "lock@ex\u00e1mple.com", "\uff4cock@example.com")
            ]
            # 영문이 아닌 글자 검사에 걸리지 않는 제어 문자도 DB는 무시한다
            control = await try_login("lo\x01ck@example.com", PASSWORD)

        assert accented == [status.HTTP_401_UNAUTHORIZED] * 3
        assert control.status_code == status.HTTP_429_TOO_MANY_REQUESTS

    async def test_success_resets_count(self) -> None:
        await post("/auth/signup", json=await verified_signup_payload(email="reset@example.com"))
        redis = FakeRedis()
        with patch.object(login_attempts, "_client", lambda: redis):
            for _ in range(2):
                for _ in range(4):
                    assert (await try_login("reset@example.com", WRONG)).status_code == status.HTTP_401_UNAUTHORIZED
                assert (await try_login("reset@example.com", PASSWORD)).status_code == status.HTTP_200_OK
        assert redis.counts == {}

    async def test_unknown_email_is_locked_the_same_way(self) -> None:
        redis = FakeRedis()
        with patch.object(login_attempts, "_client", lambda: redis):
            codes = [(await try_login("nobody@example.com", WRONG)).status_code for _ in range(6)]
        assert codes == [status.HTTP_401_UNAUTHORIZED] * 4 + [status.HTTP_429_TOO_MANY_REQUESTS] * 2

    async def test_login_works_when_redis_is_down(self) -> None:
        await post("/auth/signup", json=await verified_signup_payload(email="noredis@example.com"))

        class Down(FakeRedis):
            def pipeline(self, transaction: bool = True) -> FakePipeline:
                raise RedisConnectionError("down")

        with patch.object(login_attempts, "_client", Down), patch.object(login_attempts, "_skip_until", 0.0):
            response = await try_login("noredis@example.com", PASSWORD)
        assert response.status_code == status.HTTP_200_OK
