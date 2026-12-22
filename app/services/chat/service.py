"""챗봇 API의 규칙: 내 처방인지, 가이드가 있는지 확인하고 bot.answer_chat을 부른다."""

import datetime as dt
import logging

import anyio
from fastapi import HTTPException, status

from app.core import config
from app.dtos.chat import ChatRequest, ChatResponse
from app.models.prescriptions import Prescription
from app.repositories.prescription_repository import PrescriptionRepository
from app.services.chat.bot import answer_chat, current_child_info
from app.services.chat.rag import Passage, collect_passages
from app.services.diagnosis_input import clean_diagnosis
from app.services.guide.generator import age_months_on, allergy_list
from app.services.medication_alarms import course_start
from app.services.ocr_snapshot import insurance_code_for_lookup

logger = logging.getLogger(__name__)

CHAT_TIMEOUT_SECONDS = 30  # LLM 1번(25초 제한) + 여유

MSG_NOT_FOUND = "처방전을 찾을 수 없어요."
MSG_NO_GUIDE = "가이드를 먼저 만들어 주세요."
MSG_FAILED = "답변을 만들지 못했어요. 잠시 후 다시 물어봐 주세요."


class ChatService:
    def __init__(self) -> None:
        self.repo = PrescriptionRepository()

    async def get_previous_prescription_context(
        self,
        current: Prescription,
        guardian_id: int,
    ) -> list[dict]:
        """지난 처방의 참고 정보를 정리한다. 복용량은 포함하지 않는다."""
        previous = await self.repo.get_previous_prescriptions(current, guardian_id, limit=3)

        return [
            {
                "prescription_date": (p.prescription_date.isoformat() if p.prescription_date else None),
                "diagnosis": clean_diagnosis(p.diagnosis_user_input),  # '모름'·'없음'은 병명이 아님
                "medications": [
                    {
                        "name": m.name,
                        "ingredient": m.ingredient,
                    }
                    for m in p.medications
                ],
            }
            for p in previous
        ]

    async def get_reference_passages(self, current: Prescription) -> list[Passage]:
        """RAG에 쓸 지금 처방 관련 공공 원문 문단 (질병분류기호·진단명·약). 파일 읽기는 스레드에서."""
        await current.fetch_related("medications")
        # 보호자가 확인 화면에서 맞다고 확인한 기호만 쓴다 (가이드와 같은 규칙, prescriptions.codes_for_guide).
        # 확인하지 않았으면 보호자가 적은 병명(diagnosis_user_input)으로만 원문을 찾는다
        raw = current.diagnosis_extracted if current.diagnosis_codes_checked else None
        codes = [c.strip() for c in (raw or "").split(",") if c.strip()]
        on = current.prescription_date or dt.date.today()
        age_months = age_months_on(current.child.birth_date, on) if current.child.birth_date else None
        meds = [
            # 보험코드는 이름과 다른 제품을 가리킬 수 있어 insurance_code_for_lookup으로 (가이드·약효 조회와 같음)
            {
                "name": m.name,
                "insurance_code": insurance_code_for_lookup(m),
                "item_seq": m.item_seq,
                "route": m.route,
                "dosage_form": m.dosage_form,  # 식약처 금기의 '(주사제에 한함)' 같은 제형 한정 (가이드와 같음)
            }
            for m in current.medications
        ]
        allergies = allergy_list(current.child.allergies)  # 지금 값 (가이드를 만든 뒤 바뀌었어도)
        return await anyio.to_thread.run_sync(
            # '모름'·'없음'으로 저장된 예전 병명으로 원문을 찾지 않는다 (diagnosis_input.clean_diagnosis)
            lambda: collect_passages(codes, age_months, clean_diagnosis(current.diagnosis_user_input), meds, allergies)
        )

    async def ask(self, prescription_id: int, guardian_id: int, request: ChatRequest) -> ChatResponse:
        p = await self.repo.get_for_guardian(prescription_id, guardian_id)
        if p is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=MSG_NOT_FOUND)
        guide = await self.repo.get_guide(p.id)
        if guide is None:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=MSG_NO_GUIDE)

        content: dict = guide.guide_content  # type: ignore[assignment]
        prescription = {
            "prescription_date": p.prescription_date.isoformat() if p.prescription_date else None,
            # 오늘 날짜 질문과, 며칠째인지·처방받은 기간이 끝났는지 볼 때 쓴다. 시작일은 알림·달력과 같은 기준(처방일, 없으면 올린 날)
            "course_start": course_start(p).isoformat(),
            "today": dt.datetime.now(config.TIMEZONE).date().isoformat(),
        }
        # 가이드를 만든 뒤 아이 정보(체중·알레르기·생년월일)를 고쳤을 수 있어서, 챗봇은 지금 DB 값을 쓴다.
        # 나이는 가이드와 같은 처방일 기준 (처방일이 없으면 오늘)
        child = p.child
        current_child = current_child_info(
            {"birth_date": child.birth_date.isoformat(), "weight_kg": child.weight_kg, "allergies": child.allergies},
            on=p.prescription_date,
        )
        past_prescriptions = await self.get_previous_prescription_context(p, guardian_id)
        passages = await self.get_reference_passages(p) if config.CHAT_RAG_ENABLED else []
        try:
            with anyio.fail_after(CHAT_TIMEOUT_SECONDS):
                result = await anyio.to_thread.run_sync(
                    lambda: answer_chat(
                        content,
                        prescription,
                        request.message,
                        request.history,
                        current_child=current_child,
                        past_prescriptions=past_prescriptions,
                        passages=passages,
                    ),
                    abandon_on_cancel=True,
                )
        except (ValueError, TimeoutError) as e:  # LLMCallError·형식 오류·시간 초과
            logger.warning("챗봇 답변 실패: prescription_id=%s (%s)", p.id, type(e).__name__)
            raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=MSG_FAILED) from e
        return ChatResponse(**result)
