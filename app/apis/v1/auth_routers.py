import logging
import secrets
from contextlib import asynccontextmanager
from typing import Annotated
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import JSONResponse, RedirectResponse
from redis.asyncio import from_url
from redis.exceptions import LockError
from tortoise.exceptions import IntegrityError

from app.core import config
from app.dtos.auth import (
    LoginRequest,
    LoginResponse,
    PasswordResetCodeRequest,
    PasswordResetCodeSentResponse,
    PasswordResetCodeVerifiedResponse,
    PasswordResetCodeVerifyRequest,
    PasswordResetRequest,
    SignupCodeRequest,
    SignupCodeSentResponse,
    SignupCodeVerifiedResponse,
    SignupCodeVerifyRequest,
    SignUpRequest,
    SignUpResponse,
)
from app.models.social_accounts import SocialAccount
from app.services.auth import AuthService
from app.services.kakao_auth import KakaoAuthService
from app.services.password_reset import reset_password, send_reset_code, verify_reset_code
from app.services.signup_verification import send_signup_code, verify_signup_code

auth_router = APIRouter(prefix="/auth", tags=["auth"])

AuthServiceDep = Annotated[AuthService, Depends(AuthService)]
logger = logging.getLogger(__name__)


@auth_router.post("/signup", response_model=SignUpResponse, status_code=status.HTTP_201_CREATED)
async def signup(request: SignUpRequest, auth_service: AuthServiceDep) -> SignUpResponse:
    """1. 회원가입"""
    guardian = await auth_service.signup(request)
    return SignUpResponse(
        guardian_id=guardian.id,
        email=guardian.email,
        name=guardian.name,
        birth_date=guardian.birth_date,
        gender=guardian.gender,
        phone_number=guardian.phone_number,
    )


@auth_router.post("/signup/email-code", response_model=SignupCodeSentResponse, status_code=status.HTTP_200_OK)
async def send_signup_email_code(request: SignupCodeRequest) -> SignupCodeSentResponse:
    """1-1. 회원가입 이메일 인증번호 보내기"""
    return await send_signup_code(request.email)


@auth_router.post(
    "/signup/email-code/verify", response_model=SignupCodeVerifiedResponse, status_code=status.HTTP_200_OK
)
async def verify_signup_email_code(request: SignupCodeVerifyRequest) -> SignupCodeVerifiedResponse:
    """1-2. 회원가입 이메일 인증번호 확인, 가입 토큰 발급"""
    return await verify_signup_code(request.email, request.code)


@auth_router.post("/login", response_model=LoginResponse, status_code=status.HTTP_200_OK)
async def login(request: LoginRequest, auth_service: AuthServiceDep) -> LoginResponse:
    """2. 로그인, 토큰 발급"""
    guardian = await auth_service.authenticate(request)
    return await auth_service.login(guardian)


@auth_router.post(
    "/password-reset/email-code", response_model=PasswordResetCodeSentResponse, status_code=status.HTTP_200_OK
)
async def send_password_reset_code(request: PasswordResetCodeRequest) -> PasswordResetCodeSentResponse:
    """2-1. 비밀번호 다시 정하기: 이메일 인증번호 보내기 (가입하지 않은 이메일도 응답이 같다)"""
    return await send_reset_code(request.email)


@auth_router.post(
    "/password-reset/email-code/verify",
    response_model=PasswordResetCodeVerifiedResponse,
    status_code=status.HTTP_200_OK,
)
async def verify_password_reset_code(request: PasswordResetCodeVerifyRequest) -> PasswordResetCodeVerifiedResponse:
    """2-2. 비밀번호 다시 정하기: 인증번호 확인, 1회용 토큰 발급"""
    return await verify_reset_code(request.email, request.code)


@auth_router.post("/password-reset", status_code=status.HTTP_204_NO_CONTENT)
async def confirm_password_reset(request: PasswordResetRequest) -> None:
    """2-3. 비밀번호 다시 정하기: 새 비밀번호 저장"""
    await reset_password(request.email, request.reset_token, request.new_password)


@auth_router.post("/demo-login", response_model=LoginResponse, status_code=status.HTTP_200_OK)
async def demo_login(auth_service: AuthServiceDep) -> LoginResponse:
    """A1. 시연용 데모 계정 로그인 (DEMO_LOGIN_ENABLED=false면 404)"""
    guardian = await auth_service.demo_guardian()
    return await auth_service.login(guardian)


def validate_kakao_origin(request: Request) -> None:
    redirect = urlsplit(config.KAKAO_REDIRECT_URI)
    allowed_origin = f"{redirect.scheme}://{redirect.netloc}"

    if not redirect.netloc or request.headers.get("origin") != allowed_origin:
        raise HTTPException(
            status_code=403,
            detail="허용되지 않은 인증 요청입니다.",
        )


async def clear_kakao_ticket(request: Request) -> None:
    ticket = request.cookies.get("kakao_login_ticket", "")
    if ticket:
        async with from_url(
            config.REDIS_URL,
            decode_responses=True,
        ) as redis:
            await redis.delete(f"kakao:ticket:{ticket}")


def delete_kakao_ticket_cookie(response: RedirectResponse) -> None:
    response.delete_cookie(
        "kakao_login_ticket",
        path="/api/v1/auth/kakao",
        secure=config.KAKAO_REDIRECT_URI.startswith("https://"),
        httponly=True,
        samesite="lax",
    )


@asynccontextmanager
async def kakao_ticket_lock(redis, ticket: str):
    lock = redis.lock(
        f"kakao:ticket:{ticket}:lock",
        timeout=120,
        blocking=False,
    )

    if not await lock.acquire():
        raise HTTPException(
            status_code=409,
            detail="인증 요청을 처리 중입니다. 잠시 후 다시 시도해주세요.",
        )

    try:
        yield
    finally:
        try:
            await lock.release()
        except LockError:
            pass


@auth_router.get("/kakao/start")
async def kakao_login_start(request: Request) -> RedirectResponse:
    """카카오 로그인 시작."""
    # 버튼이 화면을 통째로 이 주소로 옮기므로, 오류(카카오 키 없음, Redis 연결 실패 등)를 JSON으로 주면
    # 브라우저에 글자만 보인다. 콜백처럼 /login?kakao=failed로 돌려보내 로그인 화면의 안내 문구를 쓴다.
    try:
        await clear_kakao_ticket(request)
        browser_nonce = secrets.token_urlsafe(32)
        service = KakaoAuthService()
        url = await service.create_authorization_url(browser_nonce)
    except Exception:
        logger.exception("카카오 로그인을 시작하지 못했어요")
        failed = RedirectResponse(url="/login?kakao=failed", status_code=303)
        failed.headers["Cache-Control"] = "no-store"
        return failed

    response = RedirectResponse(url=url, status_code=302)
    delete_kakao_ticket_cookie(response)
    response.set_cookie(
        key="kakao_browser_nonce",
        value=browser_nonce,
        max_age=600,
        httponly=True,
        secure=config.KAKAO_REDIRECT_URI.startswith("https://"),
        samesite="lax",
        path="/api/v1/auth/kakao",
    )
    response.headers["Cache-Control"] = "no-store"
    return response


@auth_router.get("/kakao/callback")
async def kakao_login_callback(request: Request) -> RedirectResponse:
    """카카오 인증 결과 처리."""
    service = KakaoAuthService()
    state = request.query_params.get("state", "")
    code = request.query_params.get("code", "")
    nonce = request.cookies.get("kakao_browser_nonce", "")

    try:
        await service.validate_state(state, nonce)

        if request.query_params.get("error") or not code:
            result = "cancelled"
        else:
            kakao_user_id = await service.get_kakao_user_id(code)

            account = await SocialAccount.get_or_none(
                provider="kakao",
                provider_user_id=kakao_user_id,
            )

            ticket = secrets.token_urlsafe(32)
            ticket_ttl = 300 if account else 1800

            async with from_url(
                config.REDIS_URL,
                decode_responses=True,
            ) as redis:
                await redis.set(
                    f"kakao:ticket:{ticket}",
                    kakao_user_id,
                    ex=ticket_ttl,
                )

            result = "linked" if account else "signup_required"

            response = RedirectResponse(
                url=f"/login?kakao={result}",
                status_code=303,
            )
            response.set_cookie(
                key="kakao_login_ticket",
                value=ticket,
                max_age=ticket_ttl,
                httponly=True,
                secure=config.KAKAO_REDIRECT_URI.startswith("https://"),
                samesite="lax",
                path="/api/v1/auth/kakao",
            )
            response.delete_cookie(
                "kakao_browser_nonce",
                path="/api/v1/auth/kakao",
            )
            response.headers["Cache-Control"] = "no-store"
            response.headers["Referrer-Policy"] = "no-referrer"
            return response

    except HTTPException:
        result = "failed"
    except Exception:  # Redis 연결 실패 등도 JSON 대신 로그인 화면 안내로 보낸다
        logger.exception("카카오 콜백을 처리하지 못했어요")
        result = "failed"

    try:
        await clear_kakao_ticket(request)
    except Exception:  # 티켓은 만료 시간이 지나면 Redis에서 사라진다
        logger.warning("카카오 티켓을 지우지 못했어요")

    response = RedirectResponse(
        url=f"/login?kakao={result}",
        status_code=303,
    )
    response.delete_cookie(
        "kakao_browser_nonce",
        path="/api/v1/auth/kakao",
    )
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "no-referrer"
    delete_kakao_ticket_cookie(response)
    return response


@auth_router.post("/kakao/exchange")
async def kakao_login_exchange(
    request: Request,
    auth_service: AuthServiceDep,
) -> JSONResponse:
    """카카오 인증 정보를 PillyMate 로그인으로 교환."""
    validate_kakao_origin(request)
    ticket = request.cookies.get("kakao_login_ticket", "")

    if not ticket:
        raise HTTPException(
            status_code=401,
            detail="카카오 인증을 다시 진행해주세요.",
        )

    async with from_url(
        config.REDIS_URL,
        decode_responses=True,
    ) as redis:
        async with kakao_ticket_lock(redis, ticket):
            kakao_user_id = await redis.get(f"kakao:ticket:{ticket}")

            if not kakao_user_id:
                raise HTTPException(
                    status_code=401,
                    detail="카카오 인증이 만료되었습니다.",
                )

            account = await SocialAccount.get_or_none(
                provider="kakao",
                provider_user_id=kakao_user_id,
            ).prefetch_related("guardian")

            if account is None:
                return JSONResponse(
                    content={"status": "signup_required"},
                    headers={"Cache-Control": "no-store"},
                )

            consumed = await redis.getdel(f"kakao:ticket:{ticket}")

            if consumed != kakao_user_id:
                raise HTTPException(
                    status_code=401,
                    detail="이미 사용되었거나 만료된 인증입니다.",
                )

    login_result = await auth_service.login(account.guardian)

    response = JSONResponse(
        content={
            "status": "authenticated",
            **login_result.model_dump(mode="json"),
        },
        headers={"Cache-Control": "no-store"},
    )

    response.delete_cookie(
        "kakao_login_ticket",
        path="/api/v1/auth/kakao",
        secure=config.KAKAO_REDIRECT_URI.startswith("https://"),
        httponly=True,
        samesite="lax",
    )

    return response


@auth_router.post("/kakao/link")
async def kakao_link_account(
    request: Request,
    credentials: LoginRequest,
    auth_service: AuthServiceDep,
) -> JSONResponse:
    """기존 이메일 회원과 카카오 계정 연결."""
    validate_kakao_origin(request)
    ticket = request.cookies.get("kakao_login_ticket", "")

    if not ticket:
        raise HTTPException(
            status_code=401,
            detail="카카오 인증을 다시 진행해주세요.",
        )

    async with from_url(
        config.REDIS_URL,
        decode_responses=True,
    ) as redis:
        async with kakao_ticket_lock(redis, ticket):
            key = f"kakao:ticket:{ticket}"
            kakao_user_id = await redis.get(key)

            if not kakao_user_id:
                raise HTTPException(
                    status_code=401,
                    detail="카카오 인증이 만료되었습니다.",
                )

            guardian = await auth_service.authenticate(credentials)

            if await SocialAccount.filter(
                provider="kakao",
                provider_user_id=kakao_user_id,
            ).exists():
                raise HTTPException(
                    status_code=409,
                    detail="이미 연결된 카카오 계정입니다.",
                )

            if await SocialAccount.filter(
                guardian_id=guardian.id,
                provider="kakao",
            ).exists():
                raise HTTPException(
                    status_code=409,
                    detail="이미 카카오 계정이 연결된 회원입니다.",
                )

            consumed = await redis.getdel(key)

            if consumed != kakao_user_id:
                raise HTTPException(
                    status_code=401,
                    detail="이미 사용되었거나 만료된 인증입니다.",
                )

            try:
                await SocialAccount.create(
                    guardian=guardian,
                    provider="kakao",
                    provider_user_id=kakao_user_id,
                )
            except IntegrityError as exc:
                raise HTTPException(
                    status_code=409,
                    detail="이미 연결된 계정입니다.",
                ) from exc

    login_result = await auth_service.login(guardian)

    response = JSONResponse(
        content={
            "status": "authenticated",
            **login_result.model_dump(mode="json"),
        },
        headers={"Cache-Control": "no-store"},
    )

    response.delete_cookie(
        "kakao_login_ticket",
        path="/api/v1/auth/kakao",
        secure=config.KAKAO_REDIRECT_URI.startswith("https://"),
        httponly=True,
        samesite="lax",
    )

    return response


@auth_router.post("/kakao/signup")
async def kakao_signup(
    request: Request,
    data: SignUpRequest,
    auth_service: AuthServiceDep,
) -> JSONResponse:
    """카카오 신규 회원가입."""
    validate_kakao_origin(request)
    ticket = request.cookies.get("kakao_login_ticket", "")

    if not ticket:
        raise HTTPException(
            status_code=401,
            detail="카카오 인증을 다시 진행해주세요.",
        )

    async with from_url(
        config.REDIS_URL,
        decode_responses=True,
    ) as redis:
        async with kakao_ticket_lock(redis, ticket):
            key = f"kakao:ticket:{ticket}"
            kakao_user_id = await redis.get(key)

            if not kakao_user_id:
                raise HTTPException(
                    status_code=401,
                    detail="카카오 인증이 만료되었습니다.",
                )

            if await SocialAccount.filter(
                provider="kakao",
                provider_user_id=kakao_user_id,
            ).exists():
                raise HTTPException(
                    status_code=409,
                    detail="이미 연결된 카카오 계정입니다.",
                )

            # 동시에 같은 카카오 계정으로 가입해 위 확인을 둘 다 지나면 signup이 409(KAKAO_LINKED_MESSAGE)를 준다
            guardian = await auth_service.signup(
                data,
                kakao_user_id=kakao_user_id,
            )

            await redis.delete(key)

    login_result = await auth_service.login(guardian)

    response = JSONResponse(
        content={
            "status": "authenticated",
            **login_result.model_dump(mode="json"),
        },
        status_code=201,
        headers={"Cache-Control": "no-store"},
    )

    response.delete_cookie(
        "kakao_login_ticket",
        path="/api/v1/auth/kakao",
        secure=config.KAKAO_REDIRECT_URI.startswith("https://"),
        httponly=True,
        samesite="lax",
    )

    return response


@auth_router.post("/kakao/unlink-webhook")
async def kakao_unlink_webhook(request: Request):
    """카카오 연결만 해제하고 기존 보호자 계정은 유지한다."""
    import logging

    from fastapi import Response

    if not config.KAKAO_ADMIN_KEY or not config.KAKAO_APP_ID:
        raise HTTPException(status_code=503, detail="카카오 웹훅 설정 오류")

    authorization = request.headers.get("Authorization", "")
    expected = f"KakaoAK {config.KAKAO_ADMIN_KEY}"

    if not secrets.compare_digest(authorization.encode(), expected.encode()):
        raise HTTPException(status_code=401, detail="인증 실패")

    form = await request.form()
    app_id = form.get("app_id")
    user_id = form.get("user_id")
    referrer_type = form.get("referrer_type")

    if app_id != config.KAKAO_APP_ID:
        raise HTTPException(status_code=403, detail="앱 정보 불일치")

    if (
        not isinstance(user_id, str)
        or not user_id.isascii()
        or not user_id.isdecimal()
        or not 1 <= len(user_id) <= 20
        or referrer_type
        not in (
            "ACCOUNT_DELETE",
            "FORCED_ACCOUNT_DELETE",
            "UNLINK_FROM_ADMIN",
            "UNLINK_FROM_APPS",
            "INCOMPLETE_SIGN_UP",
        )
    ):
        raise HTTPException(status_code=400, detail="잘못된 웹훅 요청")

    try:
        await SocialAccount.filter(
            provider="kakao",
            provider_user_id=user_id,
        ).delete()
    except Exception:
        logging.getLogger(__name__).exception("카카오 연결 해제 웹훅 DB 처리 실패")
        raise HTTPException(
            status_code=500,
            detail="카카오 연결 해제 처리 실패",
        ) from None

    return Response(status_code=200)
