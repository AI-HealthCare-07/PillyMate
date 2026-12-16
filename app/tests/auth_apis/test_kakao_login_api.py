"""카카오 로그인 및 회원가입 API 테스트."""

from unittest.mock import patch
from urllib.parse import urlsplit

import httpx
from fastapi import HTTPException
from httpx import ASGITransport, AsyncClient
from tortoise.contrib.test import TestCase

from app.core import config
from app.dtos.auth import SignUpRequest
from app.main import app
from app.models.guardians import Guardian
from app.models.social_accounts import SocialAccount
from app.services.auth import KAKAO_LINKED_MESSAGE, AuthService
from app.services.kakao_auth import KakaoAuthService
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

    async def test_concurrent_kakao_signup_says_kakao_not_email(self):
        """같은 카카오 계정으로 동시에 가입해 늦은 쪽이 unique에 걸리면 이메일이 아니라 카카오 중복 문구로 409다.
        라우터의 exists() 확인을 둘 다 지난 상황이라 signup을 바로 부른다. 늦은 쪽 보호자는 남지 않는다."""
        redis = FakeRedis()
        redis.data["kakao:ticket:first"] = "10006"
        with patch("app.apis.v1.auth_routers.from_url", return_value=redis):
            response = await post(
                "/auth/kakao/signup",
                json=await verified_signup_payload(email="first@example.com"),
                headers=kakao_headers("first"),
            )
        assert response.status_code == 201

        late = SignUpRequest(**await verified_signup_payload(email="late@example.com"))
        try:
            await AuthService().signup(late, kakao_user_id="10006")
        except HTTPException as exc:
            assert exc.status_code == 409
            assert exc.detail == KAKAO_LINKED_MESSAGE
        else:
            raise AssertionError("409가 나야 해요")
        assert not await Guardian.filter(email="late@example.com").exists()

    async def test_kakao_start_error_goes_back_to_login(self):
        """카카오 키가 없으면 JSON 대신 로그인 화면 안내(/login?kakao=failed)로 돌려보낸다."""
        with patch.object(config, "KAKAO_REST_API_KEY", ""):
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                response = await client.get("/api/v1/auth/kakao/start")
        assert response.status_code == 303
        assert response.headers["location"] == "/login?kakao=failed"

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


def kakao_unlink_client(status_code, body):
    """카카오 unlink API 대신 정해진 응답을 돌려주는 httpx 클라이언트."""
    real_client = httpx.AsyncClient

    def handler(request):
        return httpx.Response(status_code, json=body)

    return lambda **kwargs: real_client(transport=httpx.MockTransport(handler), **kwargs)


class TestKakaoUnlink(TestCase):
    async def test_already_unlinked_user_counts_as_success(self):
        """카카오에서 이미 끊긴 사용자(-101)는 성공으로 본다. 웹훅을 놓쳐도 탈퇴할 수 있어야 한다."""
        client = kakao_unlink_client(400, {"code": -101, "msg": "NotRegisteredUserException"})

        with (
            patch.object(config, "KAKAO_ADMIN_KEY", "test-admin-key"),
            patch("app.services.kakao_auth.httpx.AsyncClient", client),
        ):
            await KakaoAuthService().unlink_user("10007")

    async def test_other_kakao_error_is_still_502(self):
        client = kakao_unlink_client(400, {"code": -2, "msg": "invalid argument"})

        with (
            patch.object(config, "KAKAO_ADMIN_KEY", "test-admin-key"),
            patch("app.services.kakao_auth.httpx.AsyncClient", client),
        ):
            try:
                await KakaoAuthService().unlink_user("10008")
            except HTTPException as exc:
                assert exc.status_code == 502
            else:
                raise AssertionError("502가 나야 해요")
