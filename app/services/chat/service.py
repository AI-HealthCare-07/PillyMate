"""챗봇 API의 규칙: 내 처방인지, 가이드가 있는지 확인하고 bot.answer_chat을 부른다."""

import datetime as dt
import logging

import anyio
from fastapi import HTTPException, status

from app.core import config
from app.dtos.chat import ChatRequest, ChatResponse
from app.models.children import Child
from app.models.home_medications import HomeMedication
from app.models.prescriptions import Prescription
from app.repositories.prescription_repository import PrescriptionRepository
from app.services.chat.bot import MAX_PAST_PRESCRIPTIONS, answer_chat, current_child_info
from app.services.chat.rag import Passage, collect_passages
from app.services.chat.rx_history import (
    HISTORY_RULE,
    RxRecord,
    asked_records,
    find_period,
    mentions_records,
    records_reply,
)
from app.services.chat.signs import Kid, named_child
from app.services.diagnosis_input import clean_diagnosis
from app.services.guide.generator import age_months_on, allergy_list
from app.services.home_medication_tips import home_medication_tips
from app.services.home_medications import active_home_medications, kst_today
from app.services.medication_alarms import course_start
from app.services.medication_interactions import (
    SAME_INGREDIENT,
    check_child_interactions,
    prescription_medicine_ingredients,
)
from app.services.ocr_snapshot import insurance_code_for_lookup

logger = logging.getLogger(__name__)

CHAT_TIMEOUT_SECONDS = 30  # LLM 1번(25초 제한) + 여유

# 함께 먹는 약 확인 결과의 종류 → 챗봇에 넘기는 말
INTERACTION_LABELS = {
    "dur_taboo": "식약처 DUR 병용금기",
    "same_ingredient": "같은 성분이 들어 있음",
    "efficacy_duplicate": "식약처 DUR 효능군 중복",
}

MSG_NOT_FOUND = "처방전을 찾을 수 없어요."
MSG_NO_GUIDE = "가이드를 먼저 만들어 주세요."
MSG_FAILED = "답변을 만들지 못했어요. 잠시 후 다시 물어봐 주세요."


def _kid(child: Child) -> Kid:
    return Kid(child.name, child.birth_date)


async def home_medication_context(child: Child, rows: list[HomeMedication]) -> dict | None:
    """집에서 지금 먹이는 약과, 그 약이 든 '함께 먹는 약 확인' 결과. 적은 약이 없으면 None.

    질문할 때마다 읽어서 가이드를 만든 뒤 적은 약도 바로 들어간다. DUR API는 느려서(수 초에서 수십 초) 부르지 않고,
    홈·가이드 화면이 받아 둔 결과만 쓴다. 없으면 dur_checked=false로 넘겨 확인하지 못했다고 답하게 한다."""
    if not rows:
        return None
    today = kst_today()
    found = await check_child_interactions(child, today, dur_cached_only=True)
    compared = [m for m in await prescription_medicine_ingredients(child, today) if m["ingredients"]]
    age_months = age_months_on(child.birth_date, today) if child.birth_date else None
    medications = []
    for r in rows:
        tips = home_medication_tips(r.name, r.item_seq, age_months)
        medications.append(
            {
                "name": r.name,
                "ingredients": tips.ingredients,
                "started_on": r.started_on.isoformat(),
                "cautions": [t.text for t in tips.tips],
            }
        )
    # 집 약과 오늘 먹는 처방 약을 정말로 비교했는지. 비교할 짝이 없으면 DUR도 조회하지 않는다 (#241 리뷰)
    unknown = {m.home_medication_id for m in found.unchecked if m.source == "home"}
    did_compare = bool(compared) and any(
        m["ingredients"] and r.id not in unknown for r, m in zip(rows, medications, strict=True)
    )
    overlap = any(
        x.kind == SAME_INGREDIENT and {"home", "prescription"} == {x.a.source, x.b.source} for x in found.interactions
    )
    if overlap:
        same_ingredient = "겹치는 성분이 있음"
    elif did_compare:
        same_ingredient = "겹치는 성분을 찾지 못함"
    else:  # 오늘 먹는 처방이 없거나 성분을 알 수 없는 약뿐
        same_ingredient = "비교하지 못함"
    return {
        "medications": medications,
        "same_ingredient_check": {"result": same_ingredient, "compared_with": compared},
        "checks": [
            {
                "result": INTERACTION_LABELS[x.kind],
                "medicines": [x.a.name, x.b.name],
                "ingredients": x.ingredients,
                "effect_name": x.effect_name,
                "reason": x.reason,
                "condition": x.condition,
            }
            for x in found.interactions
            if "home" in (x.a.source, x.b.source)
        ],
        "unchecked": [m.name for m in found.unchecked],
        "dur_checked": found.dur_checked and did_compare,
    }


def _checked_codes(p: Prescription) -> list[str]:
    """보호자가 확인 화면에서 맞다고 확인한 질병분류기호 (가이드와 같은 규칙, prescriptions.codes_for_guide).

    확인하지 않았으면 빈 목록이고, 보호자가 적은 병명(diagnosis_user_input)으로만 원문을 찾는다."""
    raw = p.diagnosis_extracted if p.diagnosis_codes_checked else None
    return [c.strip() for c in (raw or "").split(",") if c.strip()]


def _past_summary(p: Prescription) -> dict:
    """지난 처방 하나를 LLM에 넘기는 모양. 복용량은 넣지 않는다."""
    return {
        "prescription_date": p.prescription_date.isoformat() if p.prescription_date else None,
        "diagnosis": clean_diagnosis(p.diagnosis_user_input),  # '모름'·'없음'은 병명이 아님
        "medications": [{"name": m.name, "ingredient": m.ingredient} for m in p.medications],
    }


def _record(p: Prescription) -> RxRecord:
    return RxRecord(
        id=p.id,
        on=course_start(p),
        dated=p.prescription_date is not None,
        diagnosis=clean_diagnosis(p.diagnosis_user_input),
        medications=tuple(m.name for m in p.medications),
    )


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

        return [_past_summary(p) for p in previous]

    async def get_asked_history(
        self, current: Prescription, question: str, past: list[dict], other_child: bool
    ) -> tuple[list[dict], dict]:
        """(LLM에 넘길 지난 처방, prescription에 더할 값). 기간을 말하면 그 기간의 처방을 서버가 찾는다.

        history_reply: 처방 기록만 묻는 질문이면 서버가 만든 목록. LLM을 부르지 않고 이 답을 쓴다.
        asked_period: 물은 기간의 처방(지금 처방도). LLM이 날짜를 골라내다 빠뜨리지 않게 서버가 골라 준다.
        past_prescriptions_note: 넘기지 못한 지난 처방이 있으면 LLM이 전부인 것처럼 말하지 않게 알린다."""
        rows = await self.repo.get_confirmed_prescriptions(current.child_id)
        records = [_record(p) for p in rows]
        today = kst_today()
        extra: dict = {}
        if not other_child:
            asked = asked_records(question, records, current.id, current.child.name, today)
            if asked is not None:
                extra["history_reply"] = records_reply(*asked)
        period = find_period(question, today)
        about_records = mentions_records(question, period)
        if about_records:
            extra["history_rule"] = HISTORY_RULE
        if period and about_records:
            asked_rows = [p for p, r in zip(rows, records, strict=True) if period.has(r.on)]
            asked_rows.sort(key=lambda p: (course_start(p), p.id), reverse=True)
            shown = asked_rows[:MAX_PAST_PRESCRIPTIONS]
            extra["asked_period"] = {
                "period": period.label,
                "count": len(asked_rows),
                "prescriptions": [{**_past_summary(p), "is_current_prescription": p.id == current.id} for p in shown],
            }
            found = [_past_summary(p) for p in shown if p.id != current.id]
            past = [*found, *(x for x in past if x not in found)][:MAX_PAST_PRESCRIPTIONS]
        total = sum(p.id != current.id for p in rows)
        if total > len(past):
            extra["past_prescriptions_note"] = (
                f"이 아이의 다른 처방은 모두 {total}건인데 여기에는 {len(past)}건만 있어. "
                "지난 처방을 물으면 전부라고 하지 말고, 나머지는 '기록' 화면에서 볼 수 있다고 알려 줘"
            )
        return past, extra

    async def get_reference_passages(
        self, current: Prescription, home_rows: list[HomeMedication] | None = None
    ) -> list[Passage]:
        """RAG에 쓸 지금 처방 관련 공공 원문 문단 (질병분류기호·진단명·약). 파일 읽기는 스레드에서."""
        await current.fetch_related("medications")
        codes = _checked_codes(current)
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
        # 집에서 먹이는 약의 효능·부작용·보관도 찾게 한다 (미리 받은 원문이 있는 약만 나온다)
        meds += [
            {"name": h.name, "insurance_code": None, "item_seq": h.item_seq, "route": None, "dosage_form": None}
            for h in home_rows or []
        ]
        allergies = allergy_list(current.child.allergies)  # 지금 값 (가이드를 만든 뒤 바뀌었어도)
        return await anyio.to_thread.run_sync(
            # '모름'·'없음'으로 저장된 예전 병명으로 원문을 찾지 않는다 (diagnosis_input.clean_diagnosis)
            lambda: collect_passages(codes, age_months, clean_diagnosis(current.diagnosis_user_input), meds, allergies)
        )

    async def ask(self, prescription_id: int, guardian_id: int, request: ChatRequest) -> ChatResponse:
        """가이드 보기와 같이 주보호자와 부보호자 모두 물을 수 있다 (REQ-UX-001)."""
        p = await self.repo.get_shared_for_guardian(prescription_id, guardian_id)
        if p is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=MSG_NOT_FOUND)
        asker_id = guardian_id
        guardian_id = p.child.guardian_id  # 부보호자가 물어도 이 아이의 지난 처방을 찾게 주보호자 기준으로 본다
        guide = await self.repo.get_guide(p.id)
        if guide is None:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=MSG_NO_GUIDE)

        content: dict = guide.guide_content  # type: ignore[assignment]
        prescription = {
            "prescription_date": p.prescription_date.isoformat() if p.prescription_date else None,
            # 오늘 날짜 질문과, 며칠째인지·처방받은 기간이 끝났는지 볼 때 쓴다. 시작일은 알림·달력과 같은 기준(처방일, 없으면 올린 날)
            "course_start": course_start(p).isoformat(),
            "today": dt.datetime.now(config.TIMEZONE).date().isoformat(),
            "diagnosis_codes": _checked_codes(p),
        }
        # 가이드를 만든 뒤 아이 정보(체중·알레르기·생년월일)를 고쳤을 수 있어서, 챗봇은 지금 DB 값을 쓴다.
        # 나이는 가이드와 같은 처방일 기준 (처방일이 없으면 오늘)
        child = p.child
        current_child = current_child_info(
            {"birth_date": child.birth_date.isoformat(), "weight_kg": child.weight_kg, "allergies": child.allergies},
            on=p.prescription_date,
        )
        # 생후 3개월 미만의 열은 처방일이 아니라 오늘 나이로 본다 (visit.py). LLM에는 넘기지 않는다
        current_child["months_today"] = age_months_on(child.birth_date, kst_today())
        # 이름과 몇째인지는 LLM에 넘기지 않고, 누구를 말하는지만 알린다 (규칙 18)
        others, siblings = await self.repo.get_family(child, asker_id)
        current_child["named_child"] = named_child(
            request.message, _kid(child), [_kid(c) for c in others], [_kid(c) for c in siblings]
        )
        past_prescriptions, asked_history = await self.get_asked_history(
            p,
            request.message,
            await self.get_previous_prescription_context(p, guardian_id),
            other_child=current_child["named_child"] not in (None, "this"),
        )
        prescription.update(asked_history)
        home_rows = await active_home_medications(child.id, kst_today())
        home_medications = await home_medication_context(child, home_rows)
        passages = await self.get_reference_passages(p, home_rows) if config.CHAT_RAG_ENABLED else []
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
                        home_medications=home_medications,
                    ),
                    abandon_on_cancel=True,
                )
        except (ValueError, TimeoutError) as e:  # LLMCallError·형식 오류·시간 초과
            logger.warning("챗봇 답변 실패: prescription_id=%s (%s)", p.id, type(e).__name__)
            raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=MSG_FAILED) from e
        return ChatResponse(**result)
