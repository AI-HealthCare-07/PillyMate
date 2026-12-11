"""메일 보내기 (SMTP).

법정대리인 확인과 회원가입 인증번호 메일에 쓴다. 운영에서 SMTP_HOST가 비어 있으면 가입이 막힌다.
SMTP_HOST가 비어 있으면 MailNotConfiguredError를 던진다. 부르는 쪽이 어떻게 할지 정한다.
"""

import logging
import smtplib
from email.message import EmailMessage

from starlette.concurrency import run_in_threadpool

from app.core import config

logger = logging.getLogger(__name__)

SMTP_TIMEOUT_SECONDS = 10


class MailNotConfiguredError(RuntimeError):
    """SMTP 설정이 없어 메일을 보낼 수 없다."""


def _send(to: str, subject: str, text: str, html: str | None) -> None:
    message = EmailMessage()
    message["From"] = config.MAIL_FROM or config.SMTP_USER
    message["To"] = to
    message["Subject"] = subject
    message.set_content(text)
    if html:
        message.add_alternative(html, subtype="html")
    with smtplib.SMTP(config.SMTP_HOST, config.SMTP_PORT, timeout=SMTP_TIMEOUT_SECONDS) as smtp:
        smtp.starttls()
        if config.SMTP_USER:
            smtp.login(config.SMTP_USER, config.SMTP_PASSWORD)
        smtp.send_message(message)


async def send_mail(to: str, subject: str, text: str, html: str | None = None) -> None:
    if not config.SMTP_HOST:
        raise MailNotConfiguredError("SMTP_HOST가 비어 있어요")
    await run_in_threadpool(_send, to, subject, text, html)
