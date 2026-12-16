"""카카오 OAuth 2.0 인증 서비스."""

import secrets
from urllib.parse import urlencode

import httpx
from fastapi import HTTPException
from redis.asyncio import from_url

from app.core import config

KAKAO_AUTHORIZE_URL = "https://kauth.kakao.com/oauth/authorize"
KAKAO_TOKEN_URL = "https://kauth.kakao.com/oauth/token"
KAKAO_USER_INFO_URL = "https://kapi.kakao.com/v2/user/me"

STATE_TTL = 600
KAKAO_NOT_REGISTERED_USER = -101  # 앱과 연결되지 않은 사용자


def _already_unlinked(response: httpx.Response) -> bool:
    if response.status_code != 400:
        return False
    try:
        return response.json().get("code") == KAKAO_NOT_REGISTERED_USER
    except ValueError:
        return False


class KakaoAuthService:
    @staticmethod
    def validate_config() -> None:
        if not all(
            (
                config.KAKAO_REST_API_KEY,
                config.KAKAO_CLIENT_SECRET,
                config.KAKAO_REDIRECT_URI,
            )
        ):
            raise HTTPException(
                status_code=503,
                detail="카카오 로그인 설정을 확인해주세요.",
            )

    async def create_authorization_url(self, browser_nonce: str) -> str:
        self.validate_config()
        state = secrets.token_urlsafe(32)

        async with from_url(
            config.REDIS_URL,
            decode_responses=True,
        ) as redis:
            await redis.set(
                f"kakao:state:{state}",
                browser_nonce,
                ex=STATE_TTL,
            )

        params = {
            "client_id": config.KAKAO_REST_API_KEY,
            "redirect_uri": config.KAKAO_REDIRECT_URI,
            "response_type": "code",
            "prompt": "login",
            "state": state,
        }

        return f"{KAKAO_AUTHORIZE_URL}?{urlencode(params)}"

    async def validate_state(self, state: str, browser_nonce: str) -> None:
        if not state or not browser_nonce:
            raise HTTPException(
                status_code=400,
                detail="유효하지 않은 카카오 인증 요청입니다.",
            )

        async with from_url(
            config.REDIS_URL,
            decode_responses=True,
        ) as redis:
            saved_nonce = await redis.getdel(f"kakao:state:{state}")

        if not saved_nonce or not secrets.compare_digest(saved_nonce, browser_nonce):
            raise HTTPException(
                status_code=400,
                detail="카카오 인증이 만료되었거나 유효하지 않습니다.",
            )

    async def get_kakao_user_id(self, code: str) -> str:
        self.validate_config()

        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                token_response = await client.post(
                    KAKAO_TOKEN_URL,
                    data={
                        "grant_type": "authorization_code",
                        "client_id": config.KAKAO_REST_API_KEY,
                        "client_secret": config.KAKAO_CLIENT_SECRET,
                        "redirect_uri": config.KAKAO_REDIRECT_URI,
                        "code": code,
                    },
                )
                token_response.raise_for_status()
                access_token = token_response.json()["access_token"]

                user_response = await client.get(
                    KAKAO_USER_INFO_URL,
                    headers={
                        "Authorization": f"Bearer {access_token}",
                    },
                )
                user_response.raise_for_status()
                user_id = user_response.json()["id"]

                if type(user_id) is not int or user_id <= 0:
                    raise ValueError("Invalid Kakao user ID")

                return str(user_id)

        except (httpx.HTTPError, KeyError, ValueError) as exc:
            raise HTTPException(
                status_code=502,
                detail="카카오 인증에 실패했습니다. 다시 시도해주세요.",
            ) from exc

    async def unlink_user(self, kakao_user_id: str) -> None:
        """회원 탈퇴 시 카카오 서비스 연결을 해제한다."""
        if not config.KAKAO_ADMIN_KEY:
            raise HTTPException(
                status_code=503,
                detail="카카오 연결 해제 설정을 확인해주세요.",
            )

        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.post(
                    "https://kapi.kakao.com/v1/user/unlink",
                    headers={
                        "Authorization": f"KakaoAK {config.KAKAO_ADMIN_KEY}",
                    },
                    data={
                        "target_id_type": "user_id",
                        "target_id": kakao_user_id,
                    },
                )
                if _already_unlinked(response):
                    # 카카오 쪽에서 이미 끊긴 사용자(-101). 웹훅을 놓쳤거나, 해제 뒤 DB 삭제가 실패해
                    # 다시 탈퇴하는 경우라서 성공으로 본다. 실패로 보면 탈퇴를 영영 못 한다.
                    return
                response.raise_for_status()
        except httpx.HTTPError as exc:
            raise HTTPException(
                status_code=502,
                detail="카카오 연결 해제에 실패했어요. 다시 시도해주세요.",
            ) from exc
