"""이메일 인증번호 공통 함수 (법정대리인 확인·가입 이메일 인증이 같이 쓴다).

메일을 보내는 일(send_mail)과, SMTP가 없을 때 로컬에서 번호를 로그로 남기는 처리는 각 서비스에 둔다.
"""

import hashlib
import secrets

CODE_DIGITS = 6
CODE_MAX_ATTEMPTS = 5
CODE_RESEND_SECONDS = 60

MAIL_FAILED_MESSAGE = "인증번호 메일을 보내지 못했어요. 잠시 뒤 다시 시도해 주세요."
CODE_TOO_SOON_MESSAGE = "인증번호는 1분에 한 번만 다시 받을 수 있어요. 잠시 뒤 다시 시도해 주세요."
CODE_EXPIRED_MESSAGE = "인증번호가 만료됐어요. 인증번호를 다시 받아 주세요."
CODE_LOCKED_MESSAGE = "인증번호를 5번 틀렸어요. 인증번호를 다시 받아 주세요."
CODE_WRONG_MESSAGE = "인증번호가 맞지 않아요. {left}번 더 입력할 수 있어요."


def new_code() -> str:
    return f"{secrets.randbelow(10**CODE_DIGITS):0{CODE_DIGITS}d}"


def new_salt() -> str:
    return secrets.token_hex(16)


def code_hash(salt: str, code: str) -> str:
    return hashlib.sha256(f"{salt}:{code}".encode()).hexdigest()


def mask_email(email: str) -> str:
    """ab***@naver.com — 화면에 어디로 보냈는지만 알려 준다."""
    local, _, domain = email.partition("@")
    return f"{local[:2]}***@{domain}" if domain else "***"
