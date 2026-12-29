import asyncio
import json
import logging

from fastapi import HTTPException, status
from pywebpush import WebPushException, webpush

from app.core import config
from app.dtos.push import PushSendResult, PushSubscriptionRequest
from app.models.guardians import Guardian
from app.models.push_tokens import PushToken

logger = logging.getLogger(__name__)

# 기기가 꺼져 있을 때 푸시 서비스가 보관해 주는 시간(초). 기본값 0이면 바로 못 받을 때 버려진다
PUSH_TTL_SECONDS = 60 * 60
EXPIRED_STATUS_CODES = {404, 410}
# 푸시 서비스가 답하지 않을 때 기다리는 시간(초). 없으면 스케줄러가 멈춰 다음 아이의 알림이 늦거나 빠진다.
# 시간을 넘겨도 다시 보내지 않는다: 이미 도착했을 수 있어, 같은 약 알림이 두 번 가면 두 번 먹일 위험이 있다
PUSH_TIMEOUT_SECONDS = 10


def _check_vapid_config() -> None:
    if not (config.VAPID_PUBLIC_KEY and config.VAPID_PRIVATE_KEY and config.VAPID_SUBJECT):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="알림 설정이 아직 준비되지 않았어요.",
        )


def get_vapid_public_key() -> str:
    _check_vapid_config()
    return config.VAPID_PUBLIC_KEY


async def save_subscription(guardian: Guardian, data: PushSubscriptionRequest) -> None:
    """같은 브라우저(endpoint)로 다시 구독하면 새로 만들지 않고 키·보호자·활성 여부만 갱신한다."""
    await PushToken.update_or_create(
        token=data.endpoint,
        defaults={
            "guardian": guardian,
            "p256dh": data.keys.p256dh,
            "auth": data.keys.auth,
            "is_active": True,
        },
    )


async def delete_subscription(guardian: Guardian, endpoint: str) -> None:
    """내 구독만 지운다. 없으면 아무것도 안 한다."""
    await PushToken.filter(guardian=guardian, token=endpoint).delete()


def _send(token: PushToken, payload: str, urgent: bool) -> None:
    webpush(
        subscription_info={"endpoint": token.token, "keys": {"p256dh": token.p256dh, "auth": token.auth}},
        data=payload,
        vapid_private_key=config.VAPID_PRIVATE_KEY,
        vapid_claims={"sub": config.VAPID_SUBJECT},  # 매번 새 dict로 (pywebpush가 안에 aud·exp를 써 넣음)
        ttl=PUSH_TTL_SECONDS,
        timeout=PUSH_TIMEOUT_SECONDS,
        # 지정하지 않으면 normal이라 절전 중인 휴대폰에서 늦을 수 있다 (RFC 8030 5.3)
        headers={"Urgency": "high"} if urgent else {},
    )


async def send_to_guardian(
    guardian: Guardian,
    title: str,
    body: str,
    tag: str | None = None,
    *,
    child_id: int | None = None,
    summary: str | None = None,
    view: str | None = None,
    urgent: bool = False,
) -> PushSendResult:
    """보호자의 활성 구독 전체에 보낸다. 404/410이면 만료된 구독이라 is_active=False.

    tag: 알림창에서 같은 tag의 알림만 새 알림으로 바뀐다. 없으면 알림이 각각 따로 쌓인다.
    child_id: 알림을 누르면 열 아이. summary: 약 이름을 뺀 글 (알림창에 무엇을 보일지는 기기 설정에 따라 sw.js가 고른다).
    view: 알림을 누르면 그 아이의 홈 대신 열 화면 ("daycare": 기록의 어린이집 탭). 없으면 홈.
    urgent: 제때 울려야 하는 알림 (복약 알림, 투약확인서 도착, 테스트 알림).
    """
    _check_vapid_config()
    tokens = await PushToken.filter(guardian=guardian, is_active=True)
    message: dict[str, str | int] = {"title": title, "body": body}
    if tag:
        message["tag"] = tag
    if child_id is not None:
        message["child_id"] = child_id
    if summary:
        message["summary"] = summary
    if view:
        message["view"] = view
    payload = json.dumps(message, ensure_ascii=False)
    result = PushSendResult(sent=0, expired=0, failed=0)

    for token in tokens:
        try:
            # pywebpush는 동기 라이브러리라 서버가 멈추지 않게 별도 스레드에서 실행
            await asyncio.to_thread(_send, token, payload, urgent)
            result.sent += 1
        except WebPushException as err:
            status_code = err.response.status_code if err.response is not None else None
            if status_code in EXPIRED_STATUS_CODES:
                token.is_active = False
                await token.save(update_fields=["is_active", "updated_at"])
                logger.warning("만료된 웹 푸시 구독을 껐어요 push_token_id=%s status=%s", token.id, status_code)
                result.expired += 1
            else:
                logger.warning("웹 푸시 발송 실패 push_token_id=%s status=%s", token.id, status_code)
                result.failed += 1
        except Exception as err:  # noqa: BLE001 — 한 기기가 실패해도 다음 기기로 보낸다
            # 오류 문장에는 구독 주소가 들어 있을 수 있어 종류만 남긴다
            logger.error("웹 푸시 발송 중 오류 push_token_id=%s error=%s", token.id, type(err).__name__)
            result.failed += 1

    return result


async def send_test_push(guardian: Guardian) -> PushSendResult:
    if not await PushToken.exists(guardian=guardian, is_active=True):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="알림 받기를 먼저 켜 주세요.")
    return await send_to_guardian(
        guardian, "PillyMate", "💊 테스트 알림이에요. 복약 시간이 되면 이렇게 알려 드릴게요.", urgent=True
    )
