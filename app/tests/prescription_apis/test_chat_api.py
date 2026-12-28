"""챗봇 API 테스트 (테스트용 MySQL DB). LLM은 가짜 함수로 바꿔 비용 없이 돈다."""

from datetime import date
from typing import Any
from unittest.mock import AsyncMock, patch

from httpx import ASGITransport, AsyncClient
from starlette import status
from tortoise.timezone import now

from app.main import app
from app.models.child_shares import ChildCaregiver
from app.models.children import Child
from app.models.guardians import Guardian
from app.models.prescriptions import Prescription
from app.scripts.seed_prescription import confirm_body_example
from app.services.chat.bot import COURSE_ENDED_HEAD, EMERGENCY_REPLY, SAFETY_NOTES
from app.services.chat.signs import OTHER_CHILD_REPLY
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

    async def test_question_with_other_child_name(self):
        """보호자의 다른 아이 이름이 질문에 있으면 이 처방으로 답하지 않는다. LLM에는 이름 목록을 보내지 않는다."""
        seen: list[str] = []

        def llm(system: list[str], messages: list[dict[str, Any]]) -> dict[str, Any]:
            seen.append(system[1])
            return {"answer": "하루 3번이에요.", "category": "medication_use"}

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            headers, base = await self.make_guide(client)
            mine = await Prescription.get(id=int(base.split("/")[-1])).prefetch_related("child")
            await Child.create(
                guardian_id=mine.child.guardian_id, name="박도윤", birth_date=date(2022, 3, 1), consent_agreed_at=now()
            )
            with patch("app.services.chat.bot.default_call_llm", llm):
                other = await client.post(
                    f"{base}/chat", json={"message": "도윤이 약은 몇 번 먹여요?"}, headers=headers
                )
                this = await client.post(f"{base}/chat", json={"message": "약은 몇 번 먹여요?"}, headers=headers)
        assert other.json()["reply"] == OTHER_CHILD_REPLY
        assert "하루 3번이에요." in this.json()["reply"]
        assert "도윤" not in seen[0] and "named_in_question" not in seen[1]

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

    async def test_caregiver_can_ask_like_owner(self):
        """함께 돌보는 부보호자도 물을 수 있고, 지난 처방까지 주보호자와 같은 정보로 답한다. 공유받지 않은 아이와 연결을 끊은 뒤는 404."""
        from datetime import timedelta

        from app.models.children import Child
        from app.models.guides import Guide
        from app.models.prescriptions import Prescription, PrescriptionStatus, SourceType

        seen: list[str] = []

        def recording_llm(system: list[str], messages: list[dict[str, Any]]) -> dict[str, Any]:
            seen.append(system[1])
            return {"answer": "세토펜은 열이 날 때만 먹여요.", "category": "medication_use"}

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            owner, base = await self.make_guide(client)
            current = await Prescription.get(id=int(base.rsplit("/", 1)[1]))
            await Prescription.create(
                child_id=current.child_id,
                source_type=SourceType.PRESCRIPTION,
                status=PrescriptionStatus.CONFIRMED,
                prescription_date=current.prescription_date - timedelta(days=9),
                diagnosis_user_input="이전감기",
            )
            helper = await self.login(client, "chat-helper@example.com")
            body = {"message": "해열제는 언제 먹여요?"}
            before = await client.post(f"{base}/chat", json=body, headers=helper)
            helper_guardian = await Guardian.get(email="chat-helper@example.com")
            link = await ChildCaregiver.create(child_id=current.child_id, guardian=helper_guardian)
            with patch("app.services.chat.bot.default_call_llm", recording_llm):
                by_owner = await client.post(f"{base}/chat", json=body, headers=owner)
                by_helper = await client.post(f"{base}/chat", json=body, headers=helper)
            # 같은 주보호자의 아이지만 공유받지 않은 둘째 (가이드가 있어 주보호자는 물을 수 있다)
            first = await Child.get(id=current.child_id)
            sibling = await Child.create(
                guardian_id=first.guardian_id,  # type: ignore[attr-defined]
                name="둘째",
                birth_date=first.birth_date,
                consent_agreed_at=first.consent_agreed_at,
            )
            other = await Prescription.create(
                child=sibling,
                source_type=SourceType.PRESCRIPTION,
                status=PrescriptionStatus.GUIDE_DONE,
                prescription_date=current.prescription_date,
            )
            await Guide.create(prescription=other, guide_content={})
            other_url = f"/api/v1/prescriptions/{other.id}/chat"
            sibling_by_owner = await client.post(other_url, json=body, headers=owner)
            sibling_by_helper = await client.post(other_url, json=body, headers=helper)
            await link.delete()
            after = await client.post(f"{base}/chat", json=body, headers=helper)
        assert sibling_by_owner.status_code == status.HTTP_200_OK, sibling_by_owner.text
        assert sibling_by_helper.status_code == status.HTTP_404_NOT_FOUND
        assert before.status_code == after.status_code == status.HTTP_404_NOT_FOUND
        assert by_helper.status_code == status.HTTP_200_OK, by_helper.text
        assert by_helper.json() == by_owner.json()
        assert "이전감기" in seen[1] and seen[0] == seen[1]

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

    async def test_chat_lists_every_prescription_in_period(self):
        """기간을 정해 처방 기록을 물으면 3건이 넘어도 서버가 모두 찾아 답하고, 다른 것도 물으면 LLM에 그 기간의 처방을 넘긴다."""
        from app.models.medications import Medication
        from app.models.prescriptions import PrescriptionStatus, SourceType

        seen: list[str] = []

        def recording_llm(system: list[str], messages: list[dict[str, Any]]) -> dict[str, Any]:
            seen.append(system[1])
            return {"answer": "졸릴 수 있어요.", "category": "side_effect"}

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            headers, base = await self.make_guide(client)
            current = await Prescription.get(id=int(base.rsplit("/", 1)[1])).prefetch_related("child")
            sibling = await Child.create(
                guardian_id=current.child.guardian_id,
                name="박도윤",
                birth_date=date(2022, 3, 1),
                consent_agreed_at=now(),
            )

            async def add(child_id: int, on: date, name: str, state=PrescriptionStatus.CONFIRMED) -> None:
                rx = await Prescription.create(
                    child_id=child_id,
                    source_type=SourceType.PRESCRIPTION,
                    status=state,
                    prescription_date=on,
                    diagnosis_user_input="장염",
                )
                await Medication.create(prescription_id=rx.id, name=name, dose_per_time=99)

            for day in range(1, 6):
                await add(current.child_id, date(2025, 3, day), f"봄약{day}")
            await add(current.child_id, date(2025, 4, 1), "사월약")
            await add(current.child_id, date(2025, 3, 9), "확인전약", PrescriptionStatus.OCR_DONE)
            await add(sibling.id, date(2025, 3, 9), "동생약")

            async def ask(message: str) -> dict[str, Any]:
                with patch("app.services.chat.bot.default_call_llm", recording_llm):
                    res = await client.post(f"{base}/chat", json={"message": message}, headers=headers)
                assert res.status_code == status.HTTP_200_OK, res.text
                return res.json()

            listed = await ask("2025년 3월에 처방받은 약 알려줘")
            empty = await ask("2025년 1월에 처방받은 약 알려줘")
            assert seen == []  # 목록은 LLM 없이 답한다
            await ask("2025년 3월에 처방받은 약 중에 졸린 약 있어요?")

        assert all(f"봄약{day}" in listed["reply"] for day in range(1, 6))
        assert "5건" in listed["reply"] and "장염" in listed["reply"]
        assert not any(x in listed["reply"] for x in ("사월약", "확인전약", "동생약", "99"))
        assert "등록된 처방이 없어요" in empty["reply"]
        assert all(f"봄약{day}" in seen[0] for day in range(1, 6))
        assert "history_rule" in seen[0] and '"count": 5' in seen[0] and '"period": "2025년 3월"' in seen[0]
        assert "past_prescriptions_note" not in seen[0]  # 사월약까지 모두 넘겼다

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

    async def test_chat_uses_home_medications_added_after_guide(self):
        """가이드를 만든 뒤 적은 집 약도 다음 질문부터 챗봇에 들어간다. DUR API는 기다리지 않는다."""
        from datetime import timedelta

        from app.models.home_medications import HomeMedication
        from app.models.prescriptions import Prescription
        from app.services import dur_api
        from app.services.home_medications import kst_today

        dur_api.clear_cache()
        seen: list[str] = []

        def recording_llm(system, messages):
            seen.append(system[1])
            return {"answer": "집에서 먹이는 약도 있어요.", "category": "medication_use"}

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            headers, base = await self.make_guide(client)
            child_id = (await Prescription.get(id=int(base.rsplit("/", 1)[1]))).child_id
            body = {"message": "지금 먹는 약이 뭐예요?"}
            with (
                patch("app.services.chat.bot.default_call_llm", recording_llm),
                patch("app.services.dur_api.fetch_items", side_effect=AssertionError("챗봇이 DUR API를 불렀어요")),
            ):
                before = await client.post(f"{base}/chat", json=body, headers=headers)
                today = kst_today()
                await HomeMedication.create(
                    child_id=child_id, name="콜대원키즈펜시럽", item_seq="201702784", started_on=today
                )
                await HomeMedication.create(
                    child_id=child_id,
                    name="그만먹인시험약",
                    started_on=today - timedelta(days=9),
                    ended_on=today - timedelta(days=5),
                )
                after = await client.post(f"{base}/chat", json=body, headers=headers)

        assert before.status_code == after.status_code == status.HTTP_200_OK, after.text
        assert "home_medications" not in seen[0]
        assert "콜대원키즈펜시럽" in seen[1] and "아세트아미노펜" in seen[1]
        assert "그만먹인시험약" not in seen[1]
        assert "처방받은 약에 해열제 성분이 들어 있는지" in seen[1]  # 집 약의 주의점

    async def test_chat_says_what_was_compared_for_shared_ingredients(self):
        """'겹치는 성분 있어?'에 답할 수 있게, 비교한 처방 약·성분과 결과를 함께 넘긴다 (빈 checks만으로는 답하지 못했다)."""
        from types import SimpleNamespace

        from app.models.home_medications import HomeMedication
        from app.services import dur_api
        from app.services.chat import service as chat_service
        from app.services.home_medications import kst_today

        dur_api.clear_cache()
        child = SimpleNamespace(id=987654, birth_date=kst_today().replace(year=kst_today().year - 4, day=1))
        rows = [HomeMedication(name="비판텐연고", item_seq="200510975", started_on=kst_today())]
        clean = SimpleNamespace(interactions=[], unchecked=[], dur_checked=True)
        rx = [{"name": "세토펜현탁액", "ingredients": ["아세트아미노펜"]}, {"name": "모르는약", "ingredients": []}]
        for compared, expected in ((rx, "겹치는 성분을 찾지 못함"), (rx[1:], "비교하지 못함")):
            with (
                patch.object(chat_service, "check_child_interactions", AsyncMock(return_value=clean)),
                patch.object(chat_service, "prescription_medicine_ingredients", AsyncMock(return_value=compared)),
            ):
                got = await chat_service.home_medication_context(child, rows)
            assert got["same_ingredient_check"]["result"] == expected
            assert got["same_ingredient_check"]["compared_with"] == [m for m in compared if m["ingredients"]]
            # 비교하지 못했으면 DUR도 조회하지 않은 것이라 '확인함'으로 넘기지 않는다 (#241 리뷰)
            assert got["dur_checked"] is (expected != "비교하지 못함")
            assert got["medications"][0]["ingredients"] == ["덱스판테놀"]
