"""챗봇 대화 저장·불러오기·지우기 API (테스트용 MySQL DB). 물어본 사람만 보고, 30일 뒤·연결 해제·동의 철회 때 지운다."""

from datetime import timedelta
from typing import Any
from unittest.mock import patch

from starlette import status
from tortoise.contrib.test import TestCase
from tortoise.timezone import now

from app.core import config
from app.dtos.chat import ChatRequest, ChatResponse, ChatTurn
from app.models.chat_messages import ChatMessage
from app.models.guardians import Guardian
from app.models.guides import Guide
from app.models.prescriptions import Prescription
from app.services.chat import history
from app.services.chat.crisis import CRISIS_NOTE
from app.services.guide.llm_client import LLMCallError
from app.tests.child_apis.test_child_api import login
from app.tests.child_share_apis.test_child_invite_api import add_child, link_caregiver
from app.tests.medication_alarm_apis.test_medication_alarm_api import make_child, make_prescription, send

QUESTION = "약은 어떻게 보관해요?"


def fake_llm(system: list[str], messages: list[dict[str, Any]]) -> dict[str, Any]:
    return {"answer": "냉장고에 넣어 보관해 주세요.", "category": "medication_use"}


def failing_llm(system: list[str], messages: list[dict[str, Any]]) -> dict[str, Any]:
    raise LLMCallError("LLM 호출 실패")


async def make_guide(child_id: int) -> Prescription:
    prescription = await make_prescription(child_id)
    await Guide.create(prescription_id=prescription.id, guide_content={"title": "감기"})
    return prescription


async def ask(prescription_id: int, headers: dict[str, str], message: str = QUESTION, llm: Any = fake_llm) -> Any:
    with patch("app.services.chat.bot.default_call_llm", llm):
        return await send("POST", f"/prescriptions/{prescription_id}/chat", {"message": message}, headers)


async def texts(prescription_id: int, headers: dict[str, str]) -> list[str]:
    res = await send("GET", f"/prescriptions/{prescription_id}/chat", headers=headers)
    assert res.status_code == status.HTTP_200_OK, res.text
    return [m["text"] for m in res.json()["messages"]]


class TestChatHistoryAPI(TestCase):
    async def asyncSetUp(self) -> None:
        await super().asyncSetUp()
        self.owner = await login("chat-owner@example.com")
        self.child_id = await make_child(self.owner)
        self.rx = await make_guide(self.child_id)

    async def test_saves_question_and_answer_in_order(self) -> None:
        empty = await send("GET", f"/prescriptions/{self.rx.id}/chat", headers=self.owner)
        assert empty.json() == {"messages": [], "keep_days": 30}
        answer = (await ask(self.rx.id, self.owner)).json()
        body = (await send("GET", f"/prescriptions/{self.rx.id}/chat", headers=self.owner)).json()
        assert [(m["role"], m["text"]) for m in body["messages"]] == [
            ("user", QUESTION),
            ("assistant", answer["reply"]),
        ]
        assert body["messages"][1]["needs_professional"] is False and body["messages"][1]["sources"] == []

    async def test_owner_and_caregiver_see_only_their_own(self) -> None:
        helper = await login("chat-helper@example.com")
        assert (await send("GET", f"/prescriptions/{self.rx.id}/chat", headers=helper)).status_code == 404
        assert (await send("DELETE", f"/children/{self.child_id}/chat", headers=helper)).status_code == 404
        await link_caregiver(self.child_id, self.owner, helper)
        await ask(self.rx.id, self.owner, "주보호자 질문이에요")
        await ask(self.rx.id, helper, "부보호자 질문이에요")
        assert (await texts(self.rx.id, self.owner))[0] == "주보호자 질문이에요"
        assert (await texts(self.rx.id, helper))[0] == "부보호자 질문이에요"
        assert len(await texts(self.rx.id, self.owner)) == len(await texts(self.rx.id, helper)) == 2

        # 지우기도 내 것만
        assert (await send("DELETE", f"/children/{self.child_id}/chat", headers=self.owner)).status_code == 204
        assert await texts(self.rx.id, self.owner) == []
        assert len(await texts(self.rx.id, helper)) == 2

    async def test_unlinking_caregiver_deletes_only_their_chat(self) -> None:
        helper = await login("chat-unlink@example.com")
        helper_id = 0
        for url in ("/caregivers/{helper}", "/children/{child}/caregivers/{helper}"):
            helper_id = await link_caregiver(self.child_id, self.owner, helper)
            await ask(self.rx.id, helper)
            await ask(self.rx.id, self.owner)
            path = url.format(child=self.child_id, helper=helper_id)
            assert (await send("DELETE", path, headers=self.owner)).status_code == 204
            assert not await ChatMessage.filter(guardian_id=helper_id).exists()
        assert len(await texts(self.rx.id, self.owner)) == 4

        # 두 아이 중 한 아이만 빼면 그 아이의 대화만 지운다
        second = await add_child(self.owner, "둘째")
        second_rx = await make_guide(second)
        await link_caregiver([self.child_id, second], self.owner, helper)
        await ask(self.rx.id, helper)
        await ask(second_rx.id, helper)
        res = await send("PUT", f"/caregivers/{helper_id}/children", {"child_ids": [second]}, self.owner)
        assert res.status_code == status.HTTP_200_OK, res.text
        left = await ChatMessage.filter(guardian_id=helper_id).values_list("prescription_id", flat=True)
        assert set(left) == {second_rx.id}

    async def test_delete_covers_past_prescriptions_of_this_child(self) -> None:
        past = await make_guide(self.child_id)
        await ask(self.rx.id, self.owner)
        await ask(past.id, self.owner)
        assert (await send("DELETE", f"/children/{self.child_id}/chat", headers=self.owner)).status_code == 204
        assert not await ChatMessage.exists()
        assert (await send("DELETE", f"/children/{self.child_id}/chat", headers=self.owner)).status_code == 204

    async def test_removed_after_keep_days(self) -> None:
        await ask(self.rx.id, self.owner, "오래된 질문이에요")
        await ChatMessage.all().update(created_at=now() - timedelta(days=config.CHAT_HISTORY_DAYS, minutes=1))
        await ask(self.rx.id, self.owner, "오늘 질문이에요")
        assert (await texts(self.rx.id, self.owner))[0] == "오늘 질문이에요"  # 정리 전에도 보이지 않는다
        assert await history.cleanup_chat_messages() == 2
        assert await ChatMessage.all().count() == 2

    async def test_withdrawing_health_consent_and_deleting_prescription_remove_chat(self) -> None:
        await ask(self.rx.id, self.owner)
        assert (await send("DELETE", f"/prescriptions/{self.rx.id}", headers=self.owner)).status_code == 204
        assert not await ChatMessage.exists()
        again = await make_guide(self.child_id)
        await ask(again.id, self.owner)
        res = await send("POST", f"/children/{self.child_id}/consents/health/withdraw", headers=self.owner)
        assert res.status_code == status.HTTP_200_OK, res.text
        assert not await ChatMessage.exists()

    async def test_does_not_save_crisis_failed_answer_or_demo(self) -> None:
        crisis = await ask(self.rx.id, self.owner, "죽고 싶어요")
        assert "109" in crisis.json()["reply"]
        assert (await ask(self.rx.id, self.owner, llm=failing_llm)).status_code == status.HTTP_502_BAD_GATEWAY
        with patch.object(config, "DEMO_GUARDIAN_EMAIL", "chat-owner@example.com"):
            assert (await ask(self.rx.id, self.owner)).status_code == status.HTTP_200_OK
        assert not await ChatMessage.exists()

    async def test_does_not_save_when_only_the_answer_has_crisis_note(self) -> None:
        """질문에는 정해 둔 말이 없어도 답에 109 안내가 나갔으면, 그 대화와 이어진 대화를 남기지 않는다."""
        owner = await Guardian.get(email="chat-owner@example.com")
        reply = f"많이 힘드셨겠어요.\n\n{CRISIS_NOTE}"
        first = ChatResponse(reply=reply, category="home_care", needs_professional=True)
        await history.save_turn(owner, self.rx.id, ChatRequest(message="다 놓고 싶어요", history=[]), first)
        turns = [ChatTurn(role="user", text="다 놓고 싶어요"), ChatTurn(role="assistant", text=reply)]
        after = ChatResponse(reply="네.", category="small_talk", needs_professional=False)
        await history.save_turn(owner, self.rx.id, ChatRequest(message="알겠어요", history=turns), after)
        assert not await ChatMessage.exists()

    async def test_answer_is_returned_even_if_saving_fails(self) -> None:
        with patch.object(ChatMessage, "bulk_create", side_effect=RuntimeError("DB 오류")):
            res = await ask(self.rx.id, self.owner)
        assert res.status_code == status.HTTP_200_OK and "냉장고" in res.json()["reply"]
        assert not await ChatMessage.exists()

    async def test_not_saved_when_unlinked_while_answering(self) -> None:
        await login("chat-stranger@example.com")
        guardian = await Guardian.get(email="chat-stranger@example.com")
        answer = ChatResponse(reply="답", category="home_care", needs_professional=False)
        await history.save_turn(guardian, self.rx.id, ChatRequest(message="질문", history=[]), answer)
        assert not await ChatMessage.exists()
