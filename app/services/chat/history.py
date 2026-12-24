"""챗봇 대화 저장·불러오기·지우기.

- 물어본 사람만 본다. 주보호자·부보호자가 같은 처방에 물어도 서로의 대화는 보이지 않는다.
- CHAT_HISTORY_DAYS일 동안만 둔다. 지난 것은 조회에서 바로 빼고, 하루에 한 번 지운다(chat_history_cleanup_lifespan).
- 저장은 답을 만든 뒤에 한다. 저장이 실패해도 답은 그대로 돌려준다(안전 안내가 저장 오류 때문에 막히지 않게).
- 저장하지 않는 것
  · 답을 만들지 못한 질문
  · 자해·자살 말이 있거나 109 안내가 나간 질문과 답 (crisis.py). 가족이 함께 쓰는 계정일 수 있어, 도움을 구한 말이 남지 않게 한다
  · 데모 계정의 대화 (여러 사람이 함께 쓰는 계정)
- 서버가 답을 만들 때 쓰는 앞 대화는 지금처럼 화면이 보낸 history다. 저장된 대화를 서버가 몰래 LLM에 넣지 않는다.
"""

import asyncio
import logging
from collections.abc import AsyncIterator, Iterable
from contextlib import asynccontextmanager, suppress
from datetime import datetime, timedelta

from fastapi import HTTPException, status
from tortoise.timezone import now

from app.core import config
from app.dependencies.ownership import PRESCRIPTION_NOT_FOUND_MESSAGE
from app.dtos.chat import ChatRequest, ChatResponse
from app.dtos.chat_history import ChatHistoryResponse, ChatMessageItem
from app.models.chat_messages import ChatMessage
from app.models.children import Child
from app.models.guardians import Guardian
from app.models.prescriptions import Prescription
from app.repositories.prescription_repository import PrescriptionRepository
from app.services.chat.crisis import CRISIS_NOTE, mentions_crisis

logger = logging.getLogger(__name__)

HISTORY_LIMIT = 200  # 한 번에 돌려주는 메시지 수 (최근 것부터 세고, 오래된 순서로 준다)
FIRST_CLEANUP_DELAY_SECONDS = 60


def _keep_from() -> datetime:
    return now() - timedelta(days=config.CHAT_HISTORY_DAYS)


def _can_save(guardian: Guardian, request: ChatRequest, response: ChatResponse) -> bool:
    if guardian.email == config.DEMO_GUARDIAN_EMAIL.lower():
        return False
    # 정해 둔 말로는 못 잡고 LLM만 자해 신호를 고른 대화와 그 뒤에 이어진 대화 (#267). 답에 109 안내가 있는지로 본다
    if any(
        CRISIS_NOTE in reply for reply in [response.reply, *(t.text for t in request.history if t.role == "assistant")]
    ):
        return False
    return not mentions_crisis(request.message, [t.text for t in request.history if t.role == "user"])


async def save_turn(guardian: Guardian, prescription_id: int, request: ChatRequest, response: ChatResponse) -> None:
    """질문과 답을 함께 저장한다. 실패해도 예외를 내지 않는다."""
    try:
        if not _can_save(guardian, request, response):
            return
        # 답을 만드는 동안 연결이 끊겼거나 처방이 지워졌으면 남기지 않는다
        if await PrescriptionRepository().get_shared_for_guardian(prescription_id, guardian.id) is None:
            return
        ids = {"guardian_id": guardian.id, "prescription_id": prescription_id}
        await ChatMessage.bulk_create(
            [
                ChatMessage(**ids, is_user=True, text=request.message),
                ChatMessage(
                    **ids,
                    is_user=False,
                    text=response.reply,
                    needs_professional=response.needs_professional,
                    sources=[s.model_dump() for s in response.sources],
                ),
            ]
        )
    except Exception as error:  # noqa: BLE001 — 답은 이미 만들었다. 대화 내용은 로그에 남기지 않는다
        logger.warning("챗봇 대화 저장 실패: prescription_id=%s (%s)", prescription_id, type(error).__name__)


async def list_messages(guardian: Guardian, prescription_id: int) -> ChatHistoryResponse:
    """이 처방에 내가 물어본 대화 (오래된 것부터). 볼 수 없는 처방은 404."""
    if await PrescriptionRepository().get_shared_for_guardian(prescription_id, guardian.id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=PRESCRIPTION_NOT_FOUND_MESSAGE)
    rows = (
        await ChatMessage.filter(guardian_id=guardian.id, prescription_id=prescription_id, created_at__gte=_keep_from())
        .order_by("-id")
        .limit(HISTORY_LIMIT)
    )
    return ChatHistoryResponse(
        messages=[
            ChatMessageItem(
                id=r.id,
                role="user" if r.is_user else "assistant",
                text=r.text,
                needs_professional=r.needs_professional,
                sources=r.sources,
                created_at=r.created_at,
            )
            for r in reversed(rows)
        ],
        keep_days=config.CHAT_HISTORY_DAYS,
    )


async def delete_my_messages(child: Child, guardian: Guardian) -> None:
    """이 아이의 모든 처방에 내가 물어본 대화를 지운다. 지난 처방의 대화는 화면에서 볼 수 없어 함께 지운다."""
    await delete_messages_of(guardian.id, [child.id])


async def delete_messages_of(guardian_id: int, child_ids: Iterable[int]) -> None:
    prescription_ids = await Prescription.filter(child_id__in=list(child_ids)).values_list("id", flat=True)
    if prescription_ids:
        await ChatMessage.filter(guardian_id=guardian_id, prescription_id__in=list(prescription_ids)).delete()


# ------------------------------------------------------------------ 보관 기간이 지난 대화 지우기


async def cleanup_chat_messages() -> int:
    return await ChatMessage.filter(created_at__lt=_keep_from()).delete()


async def _cleanup_loop(interval: int) -> None:
    # 여러 프로세스가 같이 돌아도 같은 줄을 지울 뿐이라 잠금 없이 돌린다
    await asyncio.sleep(FIRST_CLEANUP_DELAY_SECONDS)
    while True:
        try:
            deleted = await cleanup_chat_messages()
            if deleted:
                logger.info("보관 기간이 지난 챗봇 대화 %s건을 지웠어요", deleted)
        except Exception:
            logger.exception("챗봇 대화 정리 실패, 다음 차례에 다시 해요")
        await asyncio.sleep(interval)


@asynccontextmanager
async def chat_history_cleanup_lifespan(_app: object) -> AsyncIterator[None]:
    """서버가 켜져 있는 동안 config.CHAT_HISTORY_CLEANUP_INTERVAL_SECONDS마다 지난 대화를 지운다."""
    interval = config.CHAT_HISTORY_CLEANUP_INTERVAL_SECONDS
    task = asyncio.create_task(_cleanup_loop(interval)) if interval > 0 else None
    try:
        yield
    finally:
        if task:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task
