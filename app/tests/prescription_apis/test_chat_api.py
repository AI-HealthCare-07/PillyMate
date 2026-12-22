"""챗봇 API 테스트 (테스트용 MySQL DB). LLM은 가짜 함수로 바꿔 비용 없이 돈다."""

from typing import Any
from unittest.mock import patch

from httpx import ASGITransport, AsyncClient
from starlette import status

from app.main import app
from app.scripts.seed_prescription import confirm_body_example
from app.services.chat.bot import COURSE_ENDED_HEAD, EMERGENCY_REPLY, SAFETY_NOTES
from app.services.guide.llm_client import LLMCallError
from app.tests.prescription_apis.test_prescription_guide_apis import PrescriptionApiBase, offline_generate_guide


def fake_llm(system: list[str], messages: list[dict[str, Any]]) -> dict[str, Any]:
    question = messages[-1]["content"]
    if "늘려" in question:
        return {"answer": "처방은 1회 5mL예요.", "category": "dose_change"}
    return {"answer": "세토펜은 열이 날 때만 먹여요.", "category": "medication_use"}


def failing_llm(system: list[str], messages: list[dict[str, Any]]) -> dict[str, Any]:
    raise LLMCallError("LLM 호출 실패: APITimeoutError")


@patch("app.services.prescriptions.generate_guide", offline_generate_guide)
@patch("app.services.chat.bot.default_call_llm", fake_llm)
class TestChatApi(PrescriptionApiBase):
    async def make_guide(self, client: AsyncClient) -> tuple[dict[str, str], str]:
        headers, p, meds = await self.prepare(client)
        base = f"/api/v1/prescriptions/{p.id}"
        await client.put(f"{base}/confirm", json=confirm_body_example(meds), headers=headers)
        await client.post(f"{base}/guide", headers=headers)
        return headers, base

    async def test_chat_answer(self):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            headers, base = await self.make_guide(client)
            body = {
                "message": "해열제는 언제 먹여요?",
                "history": [{"role": "assistant", "text": "궁금한 걸 물어보세요."}],
            }
            res = await client.post(f"{base}/chat", json=body, headers=headers)
        assert res.status_code == status.HTTP_200_OK, res.text
        # 테스트 처방(11월 12일, 5일)은 기간이 끝나서 안내가 앞에 붙는다
        assert res.json() == {
            "reply": f"{COURSE_ENDED_HEAD} 11월 16일까지였어요. 남은 약을 다시 쓰려면 먼저 의사나 약사에게 확인해 주세요."
            "\n\n세토펜은 열이 날 때만 먹여요.",
            "category": "medication_use",
            "needs_professional": False,
            "sources": [],  # RAG 원문 인용이 없으면 빈 목록
        }

    async def test_chat_safety(self):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            headers, base = await self.make_guide(client)
            dose = await client.post(f"{base}/chat", json={"message": "두 배로 늘려도 돼요?"}, headers=headers)
            er = await client.post(f"{base}/chat", json={"message": "아이가 경련을 해요"}, headers=headers)
        assert dose.json()["reply"].endswith(SAFETY_NOTES["dose_change"])
        assert dose.json()["needs_professional"] is True
        assert er.json()["reply"] == EMERGENCY_REPLY

    async def test_chat_before_guide_409(self):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            headers, p, _ = await self.prepare(client)
            res = await client.post(
                f"/api/v1/prescriptions/{p.id}/chat", json={"message": "보관은요?"}, headers=headers
            )
        assert res.status_code == status.HTTP_409_CONFLICT
        assert res.json()["detail"] == "가이드를 먼저 만들어 주세요."

    async def test_chat_errors(self):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            headers, base = await self.make_guide(client)
            other = await self.login(client, "chat-other@example.com")
            res_other = await client.post(f"{base}/chat", json={"message": "보관은요?"}, headers=other)
            res_anon = await client.post(f"{base}/chat", json={"message": "보관은요?"})
            with patch("app.services.chat.bot.default_call_llm", failing_llm):
                res_fail = await client.post(f"{base}/chat", json={"message": "보관은요?"}, headers=headers)
        assert res_other.status_code == status.HTTP_404_NOT_FOUND
        assert res_anon.status_code == status.HTTP_401_UNAUTHORIZED
        assert res_fail.status_code == status.HTTP_502_BAD_GATEWAY
        assert res_fail.json()["detail"] == "답변을 만들지 못했어요. 잠시 후 다시 물어봐 주세요."

    async def test_chat_uses_current_child_info(self):
        """가이드를 만든 뒤 아이 체중·알레르기를 고치면 챗봇은 고친 값을 쓴다 (챗봇 문제 목록 7번)."""
        seen: list[str] = []

        def recording_llm(system: list[str], messages: list[dict[str, Any]]) -> dict[str, Any]:
            seen.append(system[1])
            return {"answer": "약사에게 확인해 주세요.", "category": "side_effect"}

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            headers, base = await self.make_guide(client)
            p_res = await client.get(base, headers=headers)
            child_id = p_res.json()["child_id"]
            res_patch = await client.patch(
                f"/api/v1/children/{child_id}",
                json={"weight_kg": 21.5, "allergies": "땅콩, 새우"},
                headers=headers,
            )
            with patch("app.services.chat.bot.default_call_llm", recording_llm):
                res = await client.post(f"{base}/chat", json={"message": "땅콩 알레르기가 있어요"}, headers=headers)

        assert res_patch.status_code == status.HTTP_200_OK, res_patch.text
        assert res.status_code == status.HTTP_200_OK, res.text
        context = seen[0]
        assert "21.5" in context and "땅콩" in context and "새우" in context
        assert "changed_since_guide" in context

    async def test_chat_uses_previous_prescriptions(self):
        from datetime import timedelta

        from app.models.medications import Medication
        from app.models.prescriptions import (
            Prescription,
            PrescriptionStatus,
            SourceType,
        )

        seen = []

        def recording_llm(system, messages):
            seen.append(system[1])
            return {
                "answer": "지난 처방 정보를 확인했어요.",
                "category": "medication_use",
            }

        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            headers, base = await self.make_guide(client)
            current = await Prescription.get(id=int(base.rsplit("/", 1)[1]))

            for days in range(1, 5):
                previous = await Prescription.create(
                    child_id=current.child_id,
                    source_type=SourceType.PRESCRIPTION,
                    status=PrescriptionStatus.CONFIRMED,
                    prescription_date=current.prescription_date - timedelta(days=days),
                    diagnosis_user_input="이전감기",
                )
                await Prescription.filter(id=previous.id).update(created_at=current.created_at - timedelta(days=days))
                await Medication.create(
                    prescription_id=previous.id,
                    name=f"이전테스트약{days}",
                    ingredient="테스트성분",
                    dose_per_time=99,
                    usage="과거용량테스트",
                )

            with patch(
                "app.services.chat.bot.default_call_llm",
                recording_llm,
            ):
                res = await client.post(
                    f"{base}/chat",
                    json={"message": "지난번에 무슨 약을 먹었나요?"},
                    headers=headers,
                )

        assert res.status_code == status.HTTP_200_OK, res.text
        assert len(seen) == 1

        context = seen[0]
        assert "past_prescriptions" in context
        assert "이전감기" in context

        for days in range(1, 4):
            assert f"이전테스트약{days}" in context

        assert "이전테스트약4" not in context
        assert "과거용량테스트" not in context

    async def test_chat_rag_adds_public_references(self):
        """RAG: 질병분류기호(J01 비부비동염)에 맞는 질병관리청 원문 문단이 질문 앞에 붙고, LLM이 고른 문단은 원문 그대로 인용된다."""
        from app.core import config
        from app.models.prescriptions import Prescription

        seen: list[str] = []

        def recording_llm(system, messages):
            seen.append(messages[-1]["content"])
            first_id = (
                messages[-1]["content"].split("[", 2)[1].split("]", 1)[0]
                if "<참고_자료>" in messages[-1]["content"]
                else ""
            )
            return {"answer": "아래 안내를 참고해 주세요.", "category": "home_care", "quote_ids": [first_id]}

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            headers, base = await self.make_guide(client)
            await Prescription.filter(id=int(base.rsplit("/", 1)[1])).update(
                diagnosis_extracted="J01", diagnosis_user_input="부비동염", diagnosis_codes_checked=True
            )
            with patch("app.services.chat.bot.default_call_llm", recording_llm):
                res = await client.post(f"{base}/chat", json={"message": "코 세척은 어떻게 해요?"}, headers=headers)
                with patch.object(config, "CHAT_RAG_ENABLED", False):
                    off = await client.post(f"{base}/chat", json={"message": "코 세척은 어떻게 해요?"}, headers=headers)

        assert res.status_code == status.HTTP_200_OK, res.text
        assert seen[0].startswith("<참고_자료>") and seen[0].endswith("코 세척은 어떻게 해요?")
        body = res.json()
        assert "출처: 질병관리청 국가건강정보포털 「비부비동염」" in body["reply"]
        assert body["sources"] and body["sources"][0]["title"] == "비부비동염"
        # RAG를 끄면 질문만 간다
        assert off.status_code == status.HTTP_200_OK and seen[1] == "코 세척은 어떻게 해요?"
