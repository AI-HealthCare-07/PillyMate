"""
주소 POST /api/v1/prescriptions/{id}/chat (묻기), GET 같은 주소 (저장된 대화), DELETE /api/v1/children/{id}/chat (내 대화 지우기)
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Response, status

from app.dependencies.ownership import SharedChild
from app.dependencies.security import CurrentGuardian
from app.dtos.chat import ChatRequest, ChatResponse
from app.dtos.chat_history import ChatHistoryResponse
from app.services.chat.history import delete_my_messages, list_messages, save_turn
from app.services.chat.service import ChatService

chat_router = APIRouter(tags=["chat"])

PrescriptionId = Annotated[int, Path(ge=1, description="처방 id")]


@chat_router.post("/prescriptions/{prescription_id}/chat", response_model=ChatResponse, status_code=status.HTTP_200_OK)
async def chat(
    prescription_id: PrescriptionId,
    request: ChatRequest,
    guardian: CurrentGuardian,
    service: Annotated[ChatService, Depends(ChatService)],
) -> ChatResponse:
    """S-06 챗봇. 이 처방의 가이드를 근거로 보호자 질문에 답한다. 주보호자·부보호자 모두 쓴다. 질문과 답은 30일 동안 저장한다."""
    response = await service.ask(prescription_id, guardian.id, request)
    await save_turn(guardian, prescription_id, request, response)
    return response


@chat_router.get(
    "/prescriptions/{prescription_id}/chat", response_model=ChatHistoryResponse, status_code=status.HTTP_200_OK
)
async def get_chat(prescription_id: PrescriptionId, guardian: CurrentGuardian) -> ChatHistoryResponse:
    """이 처방에 내가 물어본 대화. 다른 보호자의 대화는 나오지 않는다. 볼 수 없는 처방은 404."""
    return await list_messages(guardian, prescription_id)


@chat_router.delete("/children/{child_id}/chat", status_code=status.HTTP_204_NO_CONTENT)
async def remove_chat(child: SharedChild, guardian: CurrentGuardian) -> Response:
    """이 아이에 대해 내가 물어본 대화를 모두 지운다 (지난 처방 것도). 지울 것이 없어도 204."""
    await delete_my_messages(child, guardian)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
