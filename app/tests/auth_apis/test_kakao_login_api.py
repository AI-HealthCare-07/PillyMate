"""카카오 로그인 및 회원가입 API 테스트."""

from unittest.mock import patch
from urllib.parse import urlsplit

from tortoise.contrib.test import TestCase

from app.core import config
from app.models.social_accounts import SocialAccount
from app.tests.auth_apis.helpers import (
    birth_date_years_ago,
    post,
    verified_signup_payload,
)


def kakao_headers(ticket=None):
    redirect = urlsplit(config.KAKAO_REDIRECT_URI)
    headers = {"Origin": f"{redirect.scheme}://{redirect.netloc}"}
    if ticket:
        headers["Cookie"] = f"kakao_login_ticket={ticket}"
    return headers


class FakeLock:
    def __init__(self, redis, key):
        self.redis = redis
        self.key = key

    async def acquire(self):
        if self.key in self.redis.locks:
            return False
        self.redis.locks.add(self.key)
        return True

    async def release(self):
        self.redis.locks.remove(self.key)


class FakeRedis:
    """실제 Redis 데이터를 변경하지 않는 테스트용 객체."""

    def __init__(self):
        self.data = {}
        self.locks = set()

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return None

    def lock(self, key, **kwargs):
        return FakeLock(self, key)

    async def get(self, key):
        return self.data.get(key)

    async def getdel(self, key):
        return self.data.pop(key, None)

    async def delete(self, key):
        return int(self.data.pop(key, None) is not None)


class TestKakaoLoginAPI(TestCase):
    async def test_missing_ticket(self):
        response = await post("/auth/kakao/exchange", headers=kakao_headers())
        assert response.status_code == 401

    async def test_expired_ticket(self):
        redis = FakeRedis()
        with patch("app.apis.v1.auth_routers.from_url", return_value=redis):
            response = await post(
                "/auth/kakao/exchange",
                headers=kakao_headers("expired"),
            )
        assert response.status_code == 401

    async def test_signup_and_ticket_reuse(self):
        redis = FakeRedis()
        redis.data["kakao:ticket:test"] = "10001"
        headers = kakao_headers("test")
        payload = await verified_signup_payload()

        with patch("app.apis.v1.auth_routers.from_url", return_value=redis):
            response = await post("/auth/kakao/signup", json=payload, headers=headers)
            assert response.status_code == 201, response.text
            assert response.json()["access_token"]

            reused = await post("/auth/kakao/exchange", headers=headers)
            assert reused.status_code == 401

        assert await SocialAccount.filter(provider="kakao", provider_user_id="10001").exists()

    async def test_underage_and_retry(self):
        redis = FakeRedis()
        redis.data["kakao:ticket:test"] = "10002"
        headers = kakao_headers("test")
        payload = await verified_signup_payload(birth_date=birth_date_years_ago(18))

        with patch("app.apis.v1.auth_routers.from_url", return_value=redis):
            response = await post("/auth/kakao/signup", json=payload, headers=headers)
            assert response.status_code == 422
            assert redis.data["kakao:ticket:test"] == "10002"

            payload["birth_date"] = birth_date_years_ago(19)
            response = await post("/auth/kakao/signup", json=payload, headers=headers)
            assert response.status_code == 201, response.text

    async def test_link_and_login(self):
        payload = await verified_signup_payload()
        response = await post("/auth/signup", json=payload)
        assert response.status_code == 201

        redis = FakeRedis()
        redis.data["kakao:ticket:test"] = "10003"
        headers = kakao_headers("test")

        with patch("app.apis.v1.auth_routers.from_url", return_value=redis):
            response = await post(
                "/auth/kakao/link",
                json={
                    "email": payload["email"],
                    "password": "wrong-password",
                },
                headers=headers,
            )
            assert response.status_code == 401

            response = await post(
                "/auth/kakao/link",
                json={
                    "email": payload["email"],
                    "password": payload["password"],
                },
                headers=headers,
            )
            assert response.status_code == 200, response.text

            redis.data["kakao:ticket:login"] = "10003"
            response = await post(
                "/auth/kakao/exchange",
                headers=kakao_headers("login"),
            )
            assert response.status_code == 200
            assert response.json()["access_token"]

    async def test_duplicate_kakao_signup(self):
        redis = FakeRedis()
        redis.data["kakao:ticket:first"] = "10004"

        with patch("app.apis.v1.auth_routers.from_url", return_value=redis):
            response = await post(
                "/auth/kakao/signup",
                json=await verified_signup_payload(),
                headers=kakao_headers("first"),
            )
            assert response.status_code == 201

            redis.data["kakao:ticket:second"] = "10004"
            response = await post(
                "/auth/kakao/signup",
                json=await verified_signup_payload(email="another@example.com"),
                headers=kakao_headers("second"),
            )
            assert response.status_code == 409

    async def test_invalid_origin(self):
        response = await post(
            "/auth/kakao/exchange",
            headers={"Origin": "https://example.invalid"},
        )
        assert response.status_code == 403

    async def test_missing_origin(self):
        response = await post("/auth/kakao/exchange")
        assert response.status_code == 403

    async def test_ticket_already_processing(self):
        redis = FakeRedis()
        redis.data["kakao:ticket:busy"] = "10005"
        redis.locks.add("kakao:ticket:busy:lock")

        with patch("app.apis.v1.auth_routers.from_url", return_value=redis):
            response = await post(
                "/auth/kakao/exchange",
                headers=kakao_headers("busy"),
            )
            assert response.status_code == 409
            assert redis.data["kakao:ticket:busy"] == "10005"

            redis.locks.clear()

            response = await post(
                "/auth/kakao/exchange",
                headers=kakao_headers("busy"),
            )
            assert response.status_code == 200
            assert response.json()["status"] == "signup_required"
            assert not redis.locks
