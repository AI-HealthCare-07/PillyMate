"""비밀번호 다시 정하기 (로그인 화면의 '비밀번호를 잊으셨나요?').

- 가입할 때 확인한 이메일로 6자리 번호를 보내고, 번호가 맞으면 1회용 토큰을 준다. 토큰으로 새 비밀번호를 저장한다.
- 번호와 토큰은 10분만 쓰고 버리는 값이라 DB가 아니라 Redis에 둔다. 번호, 토큰, 이메일 원문은 저장하지 않는다(해시만).
- 제한은 가입 인증번호와 같다: 1분에 한 번, 1시간에 5번 받고, 번호마다 5번까지 틀릴 수 있다.
- 가입하지 않은 이메일과 데모 계정에는 메일을 보내지 않지만 응답은 똑같이 준다. 번호도 똑같이 만들어 두어
  확인할 때의 응답(남은 횟수 등)으로도 구분되지 않게 한다. 메일 발송이 실패했을 때만 503으로 알린다.
- 로그인 횟수 제한과 달리 Redis에 닿지 않으면 멈춘다(503). 세지 못한 채 번호를 확인하면 안 된다.
- 이미 로그인한 기기의 토큰은 그대로다. 토큰에 비밀번호 정보가 없어서 만료(최대 12시간)될 때까지 쓸 수 있다.
"""

import hashlib
import hmac
import logging
import secrets

from fastapi import HTTPException, status
from redis.asyncio import Redis, from_url
from redis.exceptions import RedisError

from app.core import config
from app.core.config import Env
from app.core.utils.security import hash_password
from app.core.validators import is_valid_password_length
from app.dtos.auth import PasswordResetCodeSentResponse, PasswordResetCodeVerifiedResponse
from app.models.guardians import Guardian
from app.repositories.guardian_repository import GuardianRepository
from app.services.auth import PASSWORD_LENGTH_MESSAGE
from app.services.child_shares import hash_token
from app.services.email_codes import (
    CODE_EXPIRED_MESSAGE,
    CODE_LOCKED_MESSAGE,
    CODE_MAX_ATTEMPTS,
    CODE_RESEND_SECONDS,
    CODE_TOO_SOON_MESSAGE,
    CODE_WRONG_MESSAGE,
    MAIL_FAILED_MESSAGE,
    code_hash,
    mask_email,
    new_code,
    new_salt,
)
from app.services.login_attempts import clear_attempts
from app.services.mailer import MailNotConfiguredError, send_mail
from app.services.signup_verification import SEND_LIMIT_MESSAGE

logger = logging.getLogger(__name__)

CODE_EXPIRE_MINUTES = 10
TOKEN_EXPIRE_MINUTES = 10
SENDS_PER_HOUR = 5
CONNECT_SECONDS = 2
UNAVAILABLE_MESSAGE = "지금은 비밀번호를 바꿀 수 없어요. 잠시 뒤 다시 시도해 주세요."
# frontend/src/components/auth/PasswordResetForm.jsx는 이 오류(410)를 받으면 번호 받는 단계로 돌아간다
VERIFICATION_REQUIRED_MESSAGE = "인증한 지 오래됐어요. 인증번호를 다시 받아 주세요."
RESET_MAIL_SUBJECT = "[PillyMate] 비밀번호 다시 정하기 인증번호 {code}"


def _client() -> Redis:
    return from_url(
        config.REDIS_URL,
        decode_responses=True,
        socket_connect_timeout=CONNECT_SECONDS,
        socket_timeout=CONNECT_SECONDS,
    )


def _key(kind: str, email: str) -> str:
    return f"password-reset:{kind}:{hashlib.sha256(email.encode()).hexdigest()}"


def _unavailable(error: RedisError) -> HTTPException:
    logger.error("Redis에 닿지 않아 비밀번호를 다시 정할 수 없어요: %s", type(error).__name__)
    return HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=UNAVAILABLE_MESSAGE)


def _reset_mail_text(code: str) -> str:
    return (
        "PillyMate 비밀번호를 다시 정하는 인증번호예요. 아래 번호를 화면에 입력해 주세요.\n\n"
        f"인증번호: {code}\n"
        f"({CODE_EXPIRE_MINUTES}분 동안 쓸 수 있어요. {CODE_MAX_ATTEMPTS}번 틀리면 다시 받아야 해요.)\n\n"
        "직접 요청하지 않았다면 이 메일을 무시해 주세요. 번호를 입력하지 않으면 비밀번호는 바뀌지 않아요."
    )


async def _resettable_guardian(email: str) -> Guardian | None:
    """비밀번호를 바꿀 수 있는 보호자. 여러 사람이 함께 쓰는 데모 계정은 없는 계정으로 다룬다."""
    if email == config.DEMO_GUARDIAN_EMAIL.lower():
        return None
    return await GuardianRepository().get_by_email(email)


async def _mail_code(email: str, code: str) -> None:
    masked = mask_email(email)
    try:
        await send_mail(email, RESET_MAIL_SUBJECT.format(code=code), _reset_mail_text(code))
        return
    except MailNotConfiguredError:
        if config.ENV == Env.LOCAL:
            logger.warning("SMTP 설정이 없어 메일 대신 로그로 남겨요 (로컬 전용) email=%s 인증번호=%s", masked, code)
            return
        logger.error("SMTP 설정이 없어 비밀번호 인증번호를 보내지 못했어요 email=%s", masked)
    except Exception as error:  # noqa: BLE001 — SMTP 오류는 종류가 많다. 다시 받기로 회복한다
        logger.warning("비밀번호 인증번호 메일 발송 실패 email=%s: %s", masked, type(error).__name__)
    raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=MAIL_FAILED_MESSAGE)


async def send_reset_code(email: str) -> PasswordResetCodeSentResponse:
    guardian = await _resettable_guardian(email)
    cooldown, sends = _key("cooldown", email), _key("sends", email)
    try:
        async with _client() as redis:
            if not await redis.set(cooldown, "1", nx=True, ex=CODE_RESEND_SECONDS):
                raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=CODE_TOO_SOON_MESSAGE)
            async with redis.pipeline(transaction=True) as pipe:
                pipe.incr(sends)
                pipe.expire(sends, 3600, nx=True)
                sent = int((await pipe.execute())[0])
            if sent > SENDS_PER_HOUR:
                logger.warning("비밀번호 인증번호 1시간 발송 한도를 넘었어요 email=%s", mask_email(email))
                raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=SEND_LIMIT_MESSAGE)

            code, salt = new_code(), new_salt()
            if guardian is not None:
                try:
                    await _mail_code(email, code)
                except HTTPException:
                    # 받지 못한 번호는 세지 않는다. 바로 다시 누를 수 있고, 먼저 받은 번호도 그대로 쓴다
                    await redis.delete(cooldown)
                    await redis.decr(sends)
                    raise
            async with redis.pipeline(transaction=True) as pipe:
                pipe.set(_key("code", email), f"{salt}:{code_hash(salt, code)}", ex=CODE_EXPIRE_MINUTES * 60)
                pipe.delete(_key("tries", email))
                await pipe.execute()
    except RedisError as error:
        raise _unavailable(error) from error
    return PasswordResetCodeSentResponse(resend_after_seconds=CODE_RESEND_SECONDS)


async def _use_code(email: str, code: str) -> None:
    """번호가 맞으면 지우고 돌아온다(한 번만 쓴다). 아니면 400 또는 410."""
    code_key, tries_key = _key("code", email), _key("tries", email)
    async with _client() as redis:
        # 비교하기 전에 먼저 센다. 한꺼번에 많이 보내도 5번까지만 확인하게 하려는 것이다
        async with redis.pipeline(transaction=True) as pipe:
            pipe.get(code_key)
            pipe.incr(tries_key)
            pipe.expire(tries_key, CODE_EXPIRE_MINUTES * 60)
            saved, tries, _ = await pipe.execute()
        if saved is None:
            raise HTTPException(status_code=status.HTTP_410_GONE, detail=CODE_EXPIRED_MESSAGE)
        if tries > CODE_MAX_ATTEMPTS:
            raise HTTPException(status_code=status.HTTP_410_GONE, detail=CODE_LOCKED_MESSAGE)
        salt, _, saved_hash = saved.partition(":")
        if not hmac.compare_digest(saved_hash, code_hash(salt, code)):
            left = CODE_MAX_ATTEMPTS - tries
            if left <= 0:
                raise HTTPException(status_code=status.HTTP_410_GONE, detail=CODE_LOCKED_MESSAGE)
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=CODE_WRONG_MESSAGE.format(left=left))
        if await redis.delete(code_key) != 1:  # 같은 번호로 동시에 온 다른 요청이 먼저 썼다
            raise HTTPException(status_code=status.HTTP_410_GONE, detail=CODE_EXPIRED_MESSAGE)


async def verify_reset_code(email: str, code: str) -> PasswordResetCodeVerifiedResponse:
    """번호가 맞으면 새 비밀번호를 저장할 때 쓸 1회용 토큰을 준다."""
    token = secrets.token_urlsafe(32)
    try:
        await _use_code(email, code)
        async with _client() as redis:
            await redis.set(_key("token", email), hash_token(token), ex=TOKEN_EXPIRE_MINUTES * 60)
    except RedisError as error:
        raise _unavailable(error) from error
    return PasswordResetCodeVerifiedResponse(reset_token=token)


async def _use_token(email: str, token: str) -> None:
    async with _client() as redis:
        saved = await redis.get(_key("token", email))
        # 지운 요청 하나만 통과한다. 같은 토큰을 동시에 보내도 한 번만 바뀐다
        if (
            saved is None
            or not hmac.compare_digest(saved, hash_token(token))
            or await redis.delete(_key("token", email)) != 1
        ):
            raise HTTPException(status_code=status.HTTP_410_GONE, detail=VERIFICATION_REQUIRED_MESSAGE)


async def reset_password(email: str, token: str, new_password: str) -> None:
    if not is_valid_password_length(new_password):  # 토큰을 쓰기 전에 확인해야 다시 인증하지 않아도 된다
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=PASSWORD_LENGTH_MESSAGE)
    try:
        await _use_token(email, token)
    except RedisError as error:
        raise _unavailable(error) from error
    guardian = await _resettable_guardian(email)
    if guardian is None:
        raise HTTPException(status_code=status.HTTP_410_GONE, detail=VERIFICATION_REQUIRED_MESSAGE)
    guardian.password_hash = hash_password(new_password)
    await guardian.save(update_fields=["password_hash", "updated_at"])
    await clear_attempts(email)  # 비밀번호를 5번 틀려 막혀 있었으면 바로 로그인할 수 있게 푼다
    logger.info("비밀번호를 다시 정했어요 guardian_id=%s", guardian.id)
