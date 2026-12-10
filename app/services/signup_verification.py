"""회원가입 이메일 인증 (인증번호 보내기·확인, 가입할 때 토큰 쓰기).

- 가입 전이라 보호자 id가 없다. 이메일을 소문자로 바꿔 줄(SignupEmailCode)을 묶고, 로그에는 mask_email 값만 남긴다.
- 새 번호는 메일이 나간 뒤에야 예전 번호를 만료시킨다. 메일이 실패하면 방금 만든 줄만 지워서,
  받지 못한 번호가 남지 않고(바로 다시 눌러도 429가 아님) 이미 받아 둔 번호도 살아 있다.
- 한 이메일은 1분에 한 번, 1시간에 config.SIGNUP_CODE_SENDS_PER_HOUR번까지 받는다. 번호마다 5번씩 틀릴 수 있어서
  1분 간격만 있으면 하루 7,200번 맞혀 볼 수 있었다 (#140 리뷰). 1시간에 5번이면 하루 600번이다.
- 가입하면 그 이메일 줄을 가입 트랜잭션에서 지운다(AuthService.signup). 가입하지 않은 이메일 줄은
  signup_code_cleanup_lifespan이 하루 지난 것부터 지운다. 탈퇴할 때도 지운다(guardians.py).
"""

import asyncio
import hmac
import logging
import secrets
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
from datetime import timedelta

from fastapi import HTTPException, status
from tortoise.timezone import now
from tortoise.transactions import in_transaction

from app.core import config
from app.core.config import Env
from app.dtos.auth import SignupCodeSentResponse, SignupCodeVerifiedResponse
from app.models.signup_email_codes import SignupEmailCode
from app.repositories.guardian_repository import GuardianRepository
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
from app.services.mailer import MailNotConfiguredError, send_mail

logger = logging.getLogger(__name__)

# 명세서 12절 에러 메시지 문구
EMAIL_TAKEN_MESSAGE = "이미 가입된 이메일이에요."
# frontend/src/screens/auth.jsx가 이 문구와 똑같은지 비교해 인증 단계로 돌려요. 바꾸면 프론트도 같이 바꿔야 해요.
SIGNUP_VERIFICATION_REQUIRED_MESSAGE = "이메일 인증을 다시 해 주세요."
TERMS_CHANGED_MESSAGE = "약관이 바뀌었어요. 새로고침해 주세요."
SEND_LIMIT_MESSAGE = "인증번호를 너무 여러 번 받았어요. 1시간 뒤에 다시 받아 주세요."
SIGNUP_MAIL_SUBJECT = "[PillyMate] 회원가입 인증번호 {code}"
SEND_LIMIT_WINDOW = timedelta(hours=1)
# 하루 지난 줄을 지운다. 번호(10분)·토큰(인증 뒤 30분)·1시간 발송 수 세기보다 길어야 한다
KEEP_ROWS_FOR = timedelta(hours=24)
FIRST_CLEANUP_DELAY_SECONDS = 60  # 서버가 뜬 직후 바로 돌지 않게


def _signup_mail_text(code: str) -> str:
    return (
        "PillyMate 회원가입 인증번호예요. 아래 번호를 가입 화면에 입력해 주세요.\n\n"
        f"인증번호: {code}\n"
        f"({config.SIGNUP_CODE_EXPIRE_MINUTES}분 동안 쓸 수 있어요. {CODE_MAX_ATTEMPTS}번 틀리면 다시 받아야 해요.)\n\n"
        "직접 요청하지 않았다면 이 메일을 무시해 주세요."
    )


async def send_signup_code(email: str) -> SignupCodeSentResponse:
    """가입하려는 이메일로 6자리 인증번호를 보낸다. 같은 이메일은 1분에 한 번."""
    if await GuardianRepository().exists_by_email(email):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=EMAIL_TAKEN_MESSAGE)
    current = now()
    latest = await SignupEmailCode.filter(email=email).order_by("-created_at", "-id").first()
    if latest is not None and (current - latest.created_at).total_seconds() < CODE_RESEND_SECONDS:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=CODE_TOO_SOON_MESSAGE)
    # 메일이 실패한 줄은 지우므로 실제로 나간 번호만 센다
    sent_last_hour = await SignupEmailCode.filter(email=email, created_at__gt=current - SEND_LIMIT_WINDOW).count()
    if sent_last_hour >= config.SIGNUP_CODE_SENDS_PER_HOUR:
        logger.warning("가입 인증번호 1시간 발송 한도를 넘었어요 email=%s", mask_email(email))
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=SEND_LIMIT_MESSAGE)
    code = new_code()
    salt = new_salt()
    row = await SignupEmailCode.create(
        email=email,
        salt=salt,
        code_hash=code_hash(salt, code),
        expires_at=current + timedelta(minutes=config.SIGNUP_CODE_EXPIRE_MINUTES),
    )
    masked = mask_email(email)
    try:
        await send_mail(email, SIGNUP_MAIL_SUBJECT.format(code=code), _signup_mail_text(code))
    except MailNotConfiguredError:
        if config.ENV != Env.LOCAL:
            logger.error("SMTP 설정이 없어 가입 인증번호를 보내지 못했어요 email=%s", masked)
            await row.delete()
            raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=MAIL_FAILED_MESSAGE) from None
        # 로컬 개발: 메일 대신 번호를 로그에 남겨 입력해 볼 수 있게 한다
        logger.warning("SMTP 설정이 없어 메일 대신 로그로 남겨요 (로컬 전용) email=%s 인증번호=%s", masked, code)
    except Exception as error:  # noqa: BLE001 — SMTP 오류는 종류가 많다. 다시 받기로 회복한다
        logger.warning("가입 인증번호 메일 발송 실패 email=%s: %s", masked, type(error).__name__)
        await row.delete()
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=MAIL_FAILED_MESSAGE) from None
    await SignupEmailCode.filter(email=email, verified_at__isnull=True, id__lt=row.id, expires_at__gt=current).update(
        expires_at=current
    )
    return SignupCodeSentResponse(expires_at=row.expires_at, resend_after_seconds=CODE_RESEND_SECONDS)


async def verify_signup_code(email: str, code: str) -> SignupCodeVerifiedResponse:
    """받은 번호가 맞으면 가입에 쓸 1회용 토큰을 발급한다. 토큰 원문은 이 응답에만 있고 DB에는 SHA-256만 남는다.

    틀린 횟수는 오류를 돌려줘도 남아야 해서, 트랜잭션을 끝낸 뒤에 오류를 던진다.
    """
    error: HTTPException | None = None
    result: SignupCodeVerifiedResponse | None = None
    async with in_transaction():
        current = now()
        row = (
            await SignupEmailCode.filter(email=email, verified_at__isnull=True)
            .order_by("-id")
            .select_for_update()
            .first()
        )
        if row is None or row.expires_at <= current:
            error = HTTPException(status_code=status.HTTP_410_GONE, detail=CODE_EXPIRED_MESSAGE)
        elif row.attempts >= CODE_MAX_ATTEMPTS:
            error = HTTPException(status_code=status.HTTP_410_GONE, detail=CODE_LOCKED_MESSAGE)
        elif not hmac.compare_digest(row.code_hash, code_hash(row.salt, code)):
            row.attempts += 1
            await row.save(update_fields=["attempts"])
            left = CODE_MAX_ATTEMPTS - row.attempts
            error = (
                HTTPException(status_code=status.HTTP_410_GONE, detail=CODE_LOCKED_MESSAGE)
                if left <= 0
                else HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=CODE_WRONG_MESSAGE.format(left=left))
            )
        else:
            token = secrets.token_urlsafe(32)
            row.verified_at = current
            row.token_hash = hash_token(token)
            row.token_expires_at = current + timedelta(minutes=config.SIGNUP_TOKEN_EXPIRE_MINUTES)
            await row.save(update_fields=["verified_at", "token_hash", "token_expires_at"])
            result = SignupCodeVerifiedResponse(verification_token=token, expires_at=row.token_expires_at)
    if error is not None:
        raise error
    if result is None:
        raise RuntimeError("인증번호 확인 결과가 비었어요.")
    return result


async def use_signup_token(email: str, token: str) -> None:
    """가입 트랜잭션 안에서 인증 토큰을 한 번 쓴다. 쓸 수 없으면 422.

    토큰이 없거나, 다른 이메일 것이거나, 만료됐거나(token_expires_at), 이미 쓴 경우를 구분해서 알려 주지 않는다.
    동시에 같은 토큰으로 가입해도 token_used_at이 비어 있을 때만 바꾸는 update라서 한 요청만 성공한다.
    """
    current = now()
    row = await SignupEmailCode.get_or_none(token_hash=hash_token(token))
    if (
        row is None
        or row.email != email
        or row.token_expires_at is None
        or row.token_expires_at <= current
        or row.token_used_at is not None
    ):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=SIGNUP_VERIFICATION_REQUIRED_MESSAGE
        )
    updated = await SignupEmailCode.filter(id=row.id, token_used_at__isnull=True).update(token_used_at=current)
    if updated != 1:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=SIGNUP_VERIFICATION_REQUIRED_MESSAGE
        )


async def cleanup_signup_email_codes() -> int:
    """만든 지 하루 지난 가입 인증 줄을 지우고 지운 수를 돌려준다. 가입하지 않은 사람의 이메일을 오래 두지 않으려고."""
    return await SignupEmailCode.filter(created_at__lt=now() - KEEP_ROWS_FOR).delete()


async def _cleanup_loop(interval: int) -> None:
    # 여러 프로세스가 같이 돌아도 같은 줄을 지울 뿐이라 잠금 없이 돌린다
    await asyncio.sleep(FIRST_CLEANUP_DELAY_SECONDS)
    while True:
        try:
            deleted = await cleanup_signup_email_codes()
            if deleted:
                logger.info("하루 지난 가입 인증 기록 %s건을 지웠어요", deleted)
        except Exception:
            logger.exception("가입 인증 기록 정리 실패, 다음 차례에 다시 해요")
        await asyncio.sleep(interval)


@asynccontextmanager
async def signup_code_cleanup_lifespan(_app: object) -> AsyncIterator[None]:
    """서버가 켜져 있는 동안 config.SIGNUP_CODE_CLEANUP_INTERVAL_SECONDS마다 가입 인증 줄을 정리한다."""
    interval = config.SIGNUP_CODE_CLEANUP_INTERVAL_SECONDS
    task = asyncio.create_task(_cleanup_loop(interval)) if interval > 0 else None
    try:
        yield
    finally:
        if task:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task
