import secrets
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import JSONResponse, RedirectResponse
from redis.asyncio import from_url
from tortoise.exceptions import IntegrityError

from app.core import config
from app.dtos.auth import (
    LoginRequest,
    LoginResponse,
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
from app.services.signup_verification import send_signup_code, verify_signup_code

auth_router = APIRouter(prefix="/auth", tags=["auth"])

AuthServiceDep = Annotated[AuthService, Depends(AuthService)]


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


@auth_router.post("/demo-login", response_model=LoginResponse, status_code=status.HTTP_200_OK)
async def demo_login(auth_service: AuthServiceDep) -> LoginResponse:
    """A1. 시연용 데모 계정 로그인 (DEMO_LOGIN_ENABLED=false면 404)"""
    guardian = await auth_service.demo_guardian()
    return await auth_service.login(guardian)


@auth_router.get("/kakao/start")
async def kakao_login_start() -> RedirectResponse:
    """카카오 로그인 시작."""
    browser_nonce = secrets.token_urlsafe(32)
    service = KakaoAuthService()
    url = await service.create_authorization_url(browser_nonce)

    response = RedirectResponse(url=url, status_code=302)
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

            async with from_url(
                config.REDIS_URL,
                decode_responses=True,
            ) as redis:
                await redis.set(
                    f"kakao:ticket:{ticket}",
                    kakao_user_id,
                    ex=300,
                )

            result = "linked" if account else "signup_required"

            response = RedirectResponse(
                url=f"/login?kakao={result}",
                status_code=303,
            )
            response.set_cookie(
                key="kakao_login_ticket",
                value=ticket,
                max_age=300,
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
    return response


@auth_router.post("/kakao/exchange")
async def kakao_login_exchange(
    request: Request,
    auth_service: AuthServiceDep,
) -> JSONResponse:
    """카카오 인증 정보를 PillyMate 로그인으로 교환."""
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

        consumed = await redis.getdel(key)

        if consumed != kakao_user_id:
            raise HTTPException(
                status_code=401,
                detail="이미 사용되었거나 만료된 인증입니다.",
            )

        guardian = await auth_service.signup(
            data,
            kakao_user_id=kakao_user_id,
        )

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
