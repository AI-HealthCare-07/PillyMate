"""처방 확정(S-04) → 가이드 생성(S-05) 흐름의 규칙. API 명세서 v1.0 7·8·9번.

PUT  /prescriptions/{id}/confirm  보호자가 OCR 결과를 고쳐서 확정한다     → 상태 CONFIRMED
POST /prescriptions/{id}/guide    확정된 처방으로 가이드를 만든다(약 20초)  → 상태 GUIDE_DONE
GET  /prescriptions/{id}/guide    저장된 가이드를 돌려준다

규칙 검사와 에러 문구 (명세서 문구 그대로)
"""

import logging
from collections.abc import Mapping
from decimal import Decimal
from time import perf_counter
from typing import Any

import anyio
from fastapi import HTTPException, status
from tortoise.exceptions import IntegrityError
from tortoise.transactions import in_transaction

from app.core import config
from app.core.config import Env
from app.dtos.prescription_registration import MedicationEfficacy
from app.dtos.prescriptions import (
    DiagnosisUpdateRequest,
    EfficacyResponse,
    GuideResponse,
    MedicationConfirmItem,
    MedicationResponse,
    PrescriptionConfirmRequest,
    PrescriptionDetailResponse,
)
from app.models.children import Child
from app.models.guides import Guide
from app.models.medications import DosageForm, Medication, Route
from app.models.prescriptions import Prescription, PrescriptionStatus
from app.repositories.prescription_repository import PrescriptionRepository
from app.services import diagnosis_input
from app.services.diagnosis_code_names import diagnosis_codes_response
from app.services.drug_efficacy import Efficacy
from app.services.drug_lookup import efficacy_for, get_drug_index
from app.services.drug_search import find_by_item_seq
from app.services.guide.few_shot import copied_sentences, load_examples, with_examples
from app.services.guide.pharmacy_bag import pharmacy_fields, pharmacy_info_from_snapshot
from app.services.guide.reference_compare import SearchUnavailableError, build_compare_refs, compare_reference
from app.services.guide.service import generate_guide, warm_references
from app.services.guide.view import VIEW_SCHEMA_VERSION, to_view
from app.services.guide_turn import guide_turn
from app.services.medication_alarms import medication_slots, refit_changed_slots, scheduled_slots
from app.services.ocr_snapshot import asks_as_needed, field_checks, insurance_code_for_lookup, name_review
from app.services.pill_bag_attach import (
    dispensed_date_of,
    has_pill_bag,
    medication_mismatches,
    mismatch_reason,
    pill_bag_of,
)
from app.services.prescription_duplicates import DUPLICATE_CODE, duplicate_candidates, effective_date
from app.services.prescription_image import discard_prescription_image
from ocr.vaginal_medicine_names import is_vaginal_medicine

logger = logging.getLogger(__name__)

GUIDE_TIMEOUT_SECONDS = 60
HTTP_422 = 422  # starlette 버전마다 상수 이름이 달라 숫자로 쓴다
# is_user_edited를 계산할 때 OCR 값(ocr_value_snapshot)과 비교하는 칸
COMPARED_FIELDS = [
    "name",
    "dose_per_time",
    "unit",
    "daily_count",
    "total_days",
    "as_needed",
    "max_daily_count",
    "usage",
    "route",
    "dosage_form",
]

MSG_NOT_FOUND = "처방전을 찾을 수 없어요."
MSG_LOCKED = "가이드를 만든 처방은 수정할 수 없어요."
MSG_NO_MED = "약을 1개 이상 입력해 주세요."
MSG_AS_NEEDED = "필요할 때 쓰는 약은 하루 복용 횟수를 비워 주세요."
MSG_UNKNOWN_MED = "이 처방에 없는 약이 포함돼 있어요."
MSG_UNKNOWN_DRUG = "목록에 없는 약이 있어요. 약을 다시 골라 주세요."
MSG_NAME_UNCHECKED = "약 이름을 확인해 주세요"
MSG_AS_NEEDED_UNCHECKED = "필요할 때만 쓰는 약인지 확인해 주세요"
MSG_CODES_UNANSWERED = "처방전에 적힌 병이 이번 처방과 맞는지 골라 주세요."
MSG_NOT_CONFIRMED = "처방을 먼저 확정해 주세요."
MSG_GUIDE_FAILED = "가이드를 만들지 못했어요. 다시 시도해 주세요."
MSG_NO_GUIDE = "아직 만든 가이드가 없어요."
MSG_DIAGNOSIS_NOT_CONFIRMED = "확정한 처방만 병명을 고칠 수 있어요. 처방 확인 화면에서 확정해 주세요."
MSG_DIAGNOSIS_CHANGED = "가이드를 만드는 동안 병명이 바뀌었어요. 가이드를 다시 만들어 주세요."


def diagnosis_key(p: Prescription) -> tuple:
    """가이드에 들어가는 병명 입력(병명·기호 확인·증상). 가이드를 만드는 동안 이 값이 바뀌면 그 가이드는 저장하지 않는다."""
    return (p.diagnosis_user_input, bool(p.diagnosis_codes_checked), tuple(p.symptoms or ()))


def _same(a: Any, b: Any) -> bool:
    """OCR 값과 확정 값이 같은지. 숫자는 4.2와 "4.20"처럼 모양이 달라도 같은 값으로 본다."""
    if a is None or b is None:
        return a is None and b is None
    if isinstance(a, bool) or isinstance(b, bool):
        return bool(a) == bool(b)
    try:
        return Decimal(str(a)) == Decimal(str(b))
    except ArithmeticError:
        return str(a).strip() == str(b).strip()


def is_user_edited(snapshot: dict | None, values: dict[str, Any]) -> bool:
    """OCR이 읽은 값과 하나라도 다르면 True. OCR 기록이 없는 약(사용자가 새로 넣은 약)도 True."""
    if not snapshot:
        return True
    return any(not _same(snapshot.get(k), values.get(k)) for k in COMPARED_FIELDS if k in snapshot)


def missing_fields(request: PrescriptionConfirmRequest) -> list[str]:
    """비어 있으면 안 되는 칸 이름 목록 (400 문구에 그대로 넣는다)."""
    # 병명은 필수가 아니다(2026-12-21): 병명을 몰라도 확정하고 가이드를 만든다. 가이드는 질환별 생활 안내만 줄인다.
    missing = []
    for i, m in enumerate(request.medications):
        # 명세 7번: 약마다 이름·경로·제형만 필수다. 경로가 있어야 외용제에 '한 번에 바를 양'을 안내하지 않는다.
        # 1회 양·단위·하루 횟수·기간은 OCR이 못 읽은 채로 보호자가 넘어갈 수 있어서 비워도 확정한다(가이드는 빈 칸을 '—'로 보여 준다).
        for key in ("name", "route", "dosage_form"):
            value = getattr(m, key)
            if value is None or (isinstance(value, str) and not value.strip()):
                missing.append(f"medications[{i}].{key}")
    return missing


def unchecked_corrected_names(
    p: Prescription, existing: dict[int, Medication], request: PrescriptionConfirmRequest
) -> list[str]:
    """이름 확인이 꼭 필요한데(name_review == required) 보호자가 확인하지 않은(name_checked=false) 약의 이름.

    확인이 필요한지는 서버에 저장된 OCR 값(스냅샷·보험코드)으로 정한다(ocr_snapshot.name_review). 화면이 보낸 값은
    '확인했는지'(name_checked)만 쓴다. 이미 확정한 처방을 다시 확정할 때와 새로 넣은 약은 보지 않는다.
    """
    if p.status == PrescriptionStatus.CONFIRMED:
        return []
    names = []
    for m in request.medications:
        if m.medication_id is None or m.name_checked:
            continue
        stored = existing[m.medication_id]
        if name_review(stored)[0] == "required":
            names.append((stored.ocr_value_snapshot or {}).get("name") or stored.name)
    return names


def unchecked_as_needed_names(
    p: Prescription, existing: dict[int, Medication], request: PrescriptionConfirmRequest
) -> list[str]:
    """첫 확정 때 필요시 여부를 묻는 약 중 아직 답하지 않은 약 이름."""
    if p.status == PrescriptionStatus.CONFIRMED:
        return []
    names = []
    for m in request.medications:
        if m.medication_id is None or m.as_needed or m.as_needed_checked:
            continue
        stored = existing[m.medication_id]
        if asks_as_needed(stored):
            names.append((m.name or "").strip() or stored.name)
    return names


def require_medication_answers(
    p: Prescription, existing: dict[int, Medication], request: PrescriptionConfirmRequest
) -> None:
    unchecked = unchecked_corrected_names(p, existing, request)
    if unchecked:
        raise HTTPException(status_code=HTTP_422, detail=f"{MSG_NAME_UNCHECKED}: {', '.join(unchecked)}")
    unanswered = unchecked_as_needed_names(p, existing, request)
    if unanswered:
        raise HTTPException(status_code=HTTP_422, detail=f"{MSG_AS_NEEDED_UNCHECKED}: {', '.join(unanswered)}")


def medication_values(m: MedicationConfirmItem) -> dict[str, Any]:
    data = m.model_dump(exclude={"medication_id", "name_checked", "as_needed_checked"})
    data["name"] = (m.name or "").strip()
    # 고른 제품의 성분은 보호자가 보낸 값이 아니라 허가정보에서 서버가 찾는다 (item_seq는 confirm()에서 이미 확인함)
    found = find_by_item_seq(m.item_seq) if m.item_seq else None
    data["item_seq"] = found.item_seq if found else None
    data["ingredient"] = found.ingredient if found else None
    # 허가 자료로 질에 넣는 약이 확실하면 먹는 약으로 저장하지 않는다 ('카네스텐질정'). 화면에는 허가 자료가 없어 서버가 정한다.
    # 반대로 보호자가 '먹는 약이 아니에요'를 고른 것은 바꾸지 않는다: 먹이라고 잘못 안내하는 쪽이 더 위험하다.
    if is_vaginal_medicine(found.official_name if found else data["name"]):
        data["route"], data["dosage_form"] = Route.EXTERNAL, DosageForm.ETC
    return data


def efficacy_of(m: Medication, *, use_printed: bool = True) -> EfficacyResponse | None:
    """약 1개의 약효 분류. 확실하지 않으면 None (화면은 '약효 정보 확인 중').

    약봉투 약은 약국이 인쇄한 분류·성상·효능(ocr_value_snapshot의 pharmacy_info)을 함께 넘긴다.
    보호자가 약 이름을 바꿨으면 pharmacy_info_from_snapshot이 None이라 넘기지 않는다.
    use_printed=False면 인쇄된 분류를 답으로 쓰지 않고 허가정보로만 찾는다 (화면 배지 낱말을 처방전과 맞추기).
    """
    bag = pharmacy_info_from_snapshot(getattr(m, "ocr_value_snapshot", None), m.name) or {}
    found = efficacy_for(
        {
            "name": m.name,
            # 보호자가 OCR이 읽은 줄과 다른 이름으로 바꿨으면 이전 약의 보험코드로 찾지 않는다 (ocr_snapshot)
            "insurance_code": insurance_code_for_lookup(m),
            "unit": str(m.unit) if m.unit else None,
            "printed_class": bag.get("category") if use_printed else None,
            "chart": bag.get("looks"),
            "efficacy_text": bag.get("efficacy"),
        },
        get_drug_index(),
    )
    return EfficacyResponse(**found.as_dict()) if found else None


def to_efficacy_response(found: Efficacy | None) -> MedicationEfficacy | None:
    """약효 분류 → 응답 모양 { label, atc_code, source }. 확정(7번)·상세(6번)·돌보미 화면이 같이 쓴다."""
    if found is None:
        return None
    return MedicationEfficacy(label=found.label, atc_code=found.atc_code, source=found.source)


def prescription_detail(
    p: Prescription,
    meds: list[Medication],
    has_guide: bool,
    efficacies: Mapping[int, Efficacy] | None = None,
) -> PrescriptionDetailResponse:
    """efficacies: { medication_id: 약효 } (prescription_query.efficacies_of). 없는 약은 efficacy가 null."""
    efficacies = efficacies or {}
    return PrescriptionDetailResponse(
        prescription_id=p.id,
        child_id=p.child_id,  # type: ignore[attr-defined]
        source_type=p.source_type,
        status=p.status,
        prescription_date=p.prescription_date,
        hospital_name=p.hospital_name,
        diagnosis_extracted=p.diagnosis_extracted,
        diagnosis_codes=diagnosis_codes_response(p.diagnosis_extracted),
        diagnosis_codes_checked=bool(getattr(p, "diagnosis_codes_checked", False)),
        diagnosis_user_input=p.diagnosis_user_input,
        symptom_notes=p.symptom_notes,
        symptoms=getattr(p, "symptoms", None) or [],
        image_url=None,  # 이미지 주소 발급(서명 URL)은 업로드 API 담당 쪽에서 붙인다
        has_guide=has_guide,
        created_at=p.created_at,
        medications=[
            MedicationResponse(
                medication_id=m.id,
                name=m.name,
                insurance_code=m.insurance_code,
                dose_per_time=float(m.dose_per_time) if m.dose_per_time is not None else None,
                unit=m.unit,
                daily_count=m.daily_count,
                total_days=m.total_days,
                as_needed=m.as_needed,
                max_daily_count=m.max_daily_count,
                usage=m.usage,
                route=m.route,
                dosage_form=m.dosage_form,
                confidence=float(m.confidence) if m.confidence is not None else None,
                is_user_edited=m.is_user_edited,
                item_seq=m.item_seq,
                ingredient=m.ingredient,
                efficacy=to_efficacy_response(efficacies.get(m.id)),
                slots=scheduled_slots(m),
            )
            for m in meds
        ],
    )


def name_on_prescription_of(m: Medication) -> str | None:
    """OCR이 읽은 처방전 원래 이름(괄호 속 성분 포함). 성분 찾기·알레르기 확인에만 쓴다.

    보호자가 확정 단계에서 약 이름을 바꿨으면 다른 약일 수 있으니 쓰지 않는다 (예전 약의 성분이 붙지 않게).
    보호자가 새로 넣은 약·약봉투 약·이 칸이 생기기 전에 등록한 약은 None.
    """
    snapshot = getattr(m, "ocr_value_snapshot", None)
    if not isinstance(snapshot, dict) or snapshot.get("name") != m.name:
        return None
    return snapshot.get("name_on_prescription")


def pill_bag_record(meds: list[Medication]) -> dict[str, Any] | None:
    """약봉투를 더한 처방이면 {date: 조제일, checked: 맞춰 본 약 수, mismatch_count: 값이 다른 약 수}. 아니면 None."""
    if not has_pill_bag(meds):
        return None
    dispensed = dispensed_date_of(meds)
    checked = [m for m in meds if pill_bag_of(getattr(m, "ocr_value_snapshot", None), m.name) is not None]
    return {
        "date": dispensed.isoformat() if dispensed else None,
        "checked": len(checked),
        "mismatch_count": sum(bool(medication_mismatches(m)) for m in checked),
    }


def require_codes_answer(p: Prescription, request: PrescriptionConfirmRequest) -> bool:
    """처방전에 질병분류기호가 있는지. 있으면 보호자가 맞아요/달라요 중 하나를 골라야 확정한다(NFR-SAFE-002), 안 골랐으면 422."""
    has_codes = bool(diagnosis_codes_response(p.diagnosis_extracted))
    if has_codes and request.diagnosis_codes_checked is None:
        raise HTTPException(status_code=HTTP_422, detail=MSG_CODES_UNANSWERED)
    return has_codes


def codes_for_guide(p: Prescription) -> str | None:
    """가이드·챗봇이 쓸 질병분류기호. 보호자가 확인 화면에서 맞다고 확인한 처방만 기호를 돌려준다."""
    return getattr(p, "diagnosis_extracted", None) if getattr(p, "diagnosis_codes_checked", False) else None


def guide_inputs(child: Child, p: Prescription, meds: list[Medication]) -> tuple[dict, dict, list[dict]]:
    """DB 행 → 가이드 모듈(generate_guide)이 받는 dict 3개."""
    child_d = {
        "birth_date": child.birth_date.isoformat(),
        "weight_kg": float(child.weight_kg) if child.weight_kg is not None else None,
        "allergies": child.allergies,
        # 임신예방프로그램 약의 주의 문장에만 쓴다 (pregnancy_program_notice). LLM에는 보내지 않는다
        "gender": getattr(child, "gender", None),
    }
    prescription_d = {
        "prescription_id": p.id,
        "prescription_date": p.prescription_date.isoformat() if p.prescription_date else None,
        "hospital_name": p.hospital_name,
        # 예전에 '모름'·'없음'으로 저장된 병명도 병명으로 쓰지 않는다 (질환 템플릿·문서 검색·제목)
        "diagnosis_user_input": diagnosis_input.clean_diagnosis(p.diagnosis_user_input),
        "symptom_notes": p.symptom_notes,
        # 증상 버튼 값. 병명을 짐작하는 데 쓰지 않고, 질병관리청 증상 안내와 관리 포인트 순서에만 쓴다
        "symptoms": diagnosis_input.clean_symptoms(getattr(p, "symptoms", None)),
        # 아래 둘은 가이드 하단 '생성 근거'에만 쓴다 (guide.service.record_of). LLM에는 보내지 않는다.
        # 없어도 가이드는 만들어지므로 getattr로 읽는다 (칸이 없는 가짜 행을 쓰는 테스트도 그대로 돈다).
        "source_type": getattr(source_type, "value", source_type)
        if (source_type := getattr(p, "source_type", None))
        else None,
        # 질병분류기호는 보호자가 맞다고 확인했을 때만 가이드에 넘긴다 (질환군·위험 신호·질병관리청 원문·덧붙임 질문).
        # OCR이 잘못 읽었거나 진료받은 병과 다른 청구용 기호(부상병 등)가 적혀 있을 수 있어서다 (NFR-SAFE-002).
        # 확인하지 않은 기호는 '생성 근거'에 보여 주기만 한다 (guide.service.record_of).
        "diagnosis_extracted": codes_for_guide(p),
        "diagnosis_extracted_unchecked": None if codes_for_guide(p) else getattr(p, "diagnosis_extracted", None),
        # 처방전에 약봉투를 더했으면 생성 근거에 두 문서와 교차 확인 결과를 적는다 (guide.service.record_of)
        "pill_bag": pill_bag_record(meds),
    }
    meds_d = [
        {
            "medication_id": m.id,
            "name": m.name,
            "name_on_prescription": name_on_prescription_of(m),
            # 약 정보(reference)를 허가정보 성분 코드로 찾을 때 쓴다.
            # 보호자가 OCR이 읽은 줄과 다른 이름으로 바꿨으면 None (이전 약을 가리키지 않게, ocr_snapshot)
            "insurance_code": insurance_code_for_lookup(m),
            # S-04에서 보호자가 고른 제품. 있으면 가이드가 이름으로 짐작하지 않고 이 제품으로 약 정보를 찾는다
            "item_seq": getattr(m, "item_seq", None),
            "picked_ingredient": getattr(m, "ingredient", None),
            "dose_per_time": float(m.dose_per_time) if m.dose_per_time is not None else None,
            "unit": m.unit,
            "daily_count": m.daily_count,
            "total_days": m.total_days,
            "as_needed": m.as_needed,
            "max_daily_count": m.max_daily_count,
            "usage": m.usage,
            "route": m.route.value if m.route else None,
            "dosage_form": m.dosage_form.value if m.dosage_form else None,
            **pharmacy_fields(pharmacy_info_from_snapshot(getattr(m, "ocr_value_snapshot", None), m.name)),
            # 확정한 값이 약봉투와 다르면 약사 확인을 켠다 (generate_guide가 rule_flags로 넘긴다)
            "pill_bag_mismatch": mismatch_reason(medication_mismatches(m)),
            # 필요시 약의 하루 최대 횟수 신뢰도가 0.8 미만(field_checks의 확인 필요 칸)인데 보호자가 고치지 않은 경우.
            # 처방전에서 1일 투여횟수를 옮긴 값이나 약봉투와 달라 확정하지 못한 값이 여기에 걸린다
            "max_count_unsure": bool(m.as_needed and "max_daily_count" in (field_checks(m)[0] or [])),
        }
        for m in meds
    ]
    return child_d, prescription_d, meds_d


def warm_guide_sources(child: Child, p: Prescription, meds: list[Medication]) -> None:
    """등록 응답 뒤 별도 스레드에서 가이드 원문을 준비한다. 입력 변환 실패도 등록에 영향을 주지 않는다."""
    try:
        warm_references(guide_inputs(child, p, meds)[2])
    except Exception as e:
        logger.warning("가이드 원문 미리 조회 실패: %s", type(e).__name__)


def current_view(content: dict[str, Any]) -> dict[str, Any]:
    """예전 화면 형식으로 저장된 가이드는 원본(detail)으로 다시 만든다. LLM을 다시 부르지 않고 DB도 바꾸지 않는다."""
    detail = content.get("detail")
    if content.get("schema_version") == VIEW_SCHEMA_VERSION or not isinstance(detail, dict):
        return content
    try:
        return to_view(detail)
    except (KeyError, TypeError, AttributeError):
        logger.warning("예전 가이드를 새 화면 형식으로 바꾸지 못해 그대로 보냄", exc_info=True)
        return content


def guide_response(guide: Guide) -> GuideResponse:
    return GuideResponse(
        guide_id=guide.id,
        prescription_id=guide.prescription_id,  # type: ignore[attr-defined]
        created_at=guide.created_at,
        guide_content=current_view(guide.guide_content),  # type: ignore[arg-type]
    )


def is_fallback_guide(guide: Any) -> bool:
    """LLM 답 없이 코드만으로 만든 기본 가이드(generate_guide status='fallback')인지. to_view가 status를 그대로 옮긴다."""
    return isinstance(guide.guide_content, dict) and guide.guide_content.get("status") == "fallback"


class PrescriptionService:
    def __init__(self) -> None:
        self.repo = PrescriptionRepository()

    async def _get(self, prescription_id: int, guardian_id: int) -> Prescription:
        p = await self.repo.get_for_guardian(prescription_id, guardian_id)
        if p is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=MSG_NOT_FOUND)
        return p

    async def _lock_for_confirm(self, p: Prescription, guardian_id: int) -> Prescription:
        # 같은 아이의 등록·확정은 순서대로 처리한다. 잠금 뒤 최신 처방과 약을 다시 읽는다.
        child = await Child.filter(id=p.child_id, guardian_id=guardian_id).select_for_update().first()
        if child is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=MSG_NOT_FOUND)
        current = await self.repo.lock_prescription(p.id)
        if current is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=MSG_NOT_FOUND)
        return current

    async def _check_duplicate_candidates(self, p: Prescription, request: PrescriptionConfirmRequest) -> None:
        candidates = await duplicate_candidates(
            p,
            request.prescription_date or effective_date(p),
            request.hospital_name or p.hospital_name,
            [m.name for m in request.medications],
        )
        if any(c["prescription_id"] not in request.acknowledged_duplicate_ids for c in candidates):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": DUPLICATE_CODE,
                    "message": "비슷한 처방이 이미 있어요. 별도 처방인지 확인해 주세요.",
                    "candidates": candidates,
                },
            )

    # ------------------------------------------------------------------ 7. 처방 확정
    async def confirm(
        self, prescription_id: int, guardian_id: int, request: PrescriptionConfirmRequest
    ) -> PrescriptionDetailResponse:
        p = await self._get(prescription_id, guardian_id)
        async with in_transaction():
            p = await self._lock_for_confirm(p, guardian_id)
            if p.status == PrescriptionStatus.GUIDE_DONE or await self.repo.has_guide(p.id):
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=MSG_LOCKED)
            if not request.medications:
                raise HTTPException(status_code=HTTP_422, detail=MSG_NO_MED)
            if any(m.as_needed and m.daily_count is not None for m in request.medications):
                raise HTTPException(status_code=HTTP_422, detail=MSG_AS_NEEDED)
            missing = missing_fields(request)
            if missing:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST, detail=f"필수 항목을 입력해 주세요: {', '.join(missing)}"
                )

            existing = {m.id: m for m in await self.repo.get_medications(p.id)}
            sent_ids = [m.medication_id for m in request.medications if m.medication_id is not None]
            if any(i not in existing for i in sent_ids) or len(sent_ids) != len(set(sent_ids)):
                raise HTTPException(status_code=HTTP_422, detail=MSG_UNKNOWN_MED)
            if any(m.item_seq and find_by_item_seq(m.item_seq) is None for m in request.medications):
                raise HTTPException(status_code=HTTP_422, detail=MSG_UNKNOWN_DRUG)
            require_medication_answers(p, existing, request)
            has_codes = require_codes_answer(p, request)
            await self._check_duplicate_candidates(p, request)
            await self.repo.update_prescription(
                p,
                {
                    "prescription_date": request.prescription_date or p.prescription_date,
                    "hospital_name": request.hospital_name or p.hospital_name,
                    # 비었거나 '모름'·'잘 모르겠어요'면 NULL(병명 모름). 그런 말을 병명으로 저장하지 않는다
                    "diagnosis_user_input": diagnosis_input.clean_diagnosis(request.diagnosis_user_input),
                    # 기호가 없는 처방(약봉투 등)은 확인할 것이 없으므로 true를 받아도 false로 둔다
                    "diagnosis_codes_checked": bool(request.diagnosis_codes_checked and has_codes),
                    "symptom_notes": request.symptom_notes if request.symptom_notes is not None else p.symptom_notes,
                    "symptoms": (diagnosis_input.clean_symptoms(request.symptoms) or None)
                    if request.symptoms is not None
                    else getattr(p, "symptoms", None),
                    "status": PrescriptionStatus.CONFIRMED,
                },
            )
            slots_before = {i: medication_slots(m) for i, m in existing.items()}
            for item in request.medications:
                values = medication_values(item)
                if item.medication_id is None:
                    values["is_user_edited"] = True
                    await self.repo.create_medication(p.id, values)
                else:
                    med = existing[item.medication_id]
                    values["is_user_edited"] = is_user_edited(med.ocr_value_snapshot, values)  # type: ignore[arg-type]
                    await self.repo.update_medication(med, values)
            # 확정 목록에서 빠진 약은 보호자가 지운 것
            await self.repo.delete_medications([i for i in existing if i not in sent_ids])
            await refit_changed_slots(p, [existing[i] for i in sent_ids], slots_before)

        # 확정이 저장된 뒤에만 원본 사진을 지운다(확인 단계까지만 보관). 삭제가 실패해도 확정은 그대로 성공이고,
        # 키가 남아 다시 확정하거나 가이드를 만들 때 다시 지운다.
        await discard_prescription_image(p)
        # 약효는 6번 상세·돌보미 화면과 같은 순서(약봉투 인쇄 → 내부 CSV → 식약처 API)로 찾는다
        from app.services.prescription_query import efficacies_of

        meds = await self.repo.get_medications(p.id)
        return prescription_detail(p, meds, has_guide=False, efficacies=await efficacies_of(meds))

    # ------------------------------------------------------------------ 8. 가이드 생성
    async def create_guide(self, prescription_id: int, guardian_id: int) -> tuple[GuideResponse, bool]:
        """(가이드, 새로 만들었는지). 이미 있으면 다시 만들지 않고 그대로 돌려준다(LLM 비용 아끼기).

        단, 저장된 가이드가 기본 가이드(LLM 실패 때 코드만으로 만든 status='fallback')면 다시 만든다.
        이번에도 실패하면 저장된 가이드를 그대로 돌려주고(False), 성공하면 같은 가이드를 고쳐 쓴다(True).
        """
        p = await self._get(prescription_id, guardian_id)
        guide = await self.repo.get_guide(p.id)
        # 저장된 가이드가 기본 가이드(LLM 실패 때 코드만으로 만든 것)면 다시 만들 수 있게 한다. 그 밖에는 그대로 돌려준다(LLM 비용 아끼기).
        if guide and not is_fallback_guide(guide):
            return guide_response(guide), False
        if guide is None and p.status != PrescriptionStatus.CONFIRMED:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=MSG_NOT_CONFIRMED)
        async with guide_turn(p.id) as mine:
            if mine:
                # 차례를 잡기 직전에 다른 요청이 끝냈을 수 있어 다시 본다
                guide = await self.repo.get_guide(p.id)
                if guide is None or is_fallback_guide(guide):
                    return await self._make_guide(p, guide)
            # 다른 요청이 만들었다: 저장된 것을 그대로 돌려준다. 저장된 것이 없으면 그 요청이 실패한 것이다 (LLM을 줄줄이 다시 부르지 않는다)
            if saved := await self.repo.get_guide(p.id):
                return guide_response(saved), False
            raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=MSG_GUIDE_FAILED)

    async def _make_guide(self, p: Prescription, guide: Guide | None) -> tuple[GuideResponse, bool]:
        """가이드를 만들어 저장한다. guide는 다시 만들 기본 가이드(없으면 None). 같은 처방은 한 번에 한 요청만 부른다."""
        # 확정 때 사진 삭제가 실패해 키가 남아 있으면 다시 지운다. 가이드는 사진을 쓰지 않으므로 실패해도 그대로 만든다.
        await discard_prescription_image(p)

        made_for = diagnosis_key(p)  # 어느 병명·증상으로 만든 가이드인지 (기다리는 동안 병명을 고치면 저장하지 않는다)
        try:
            content = await self._generate_content(p)
        except Exception as e:  # LLM 실패는 모듈 안에서 fallback으로 처리되므로, 여기 오는 건 예상 못 한 오류
            logger.exception("가이드 생성 실패: prescription_id=%s", p.id)
            # 저장된 가이드(다시 만들던 기본 가이드, 기다리는 동안 다른 요청이 저장한 것)가 있으면 오류 대신 그것을 보여 준다
            if saved := await self.repo.get_guide(p.id):
                return guide_response(saved), False
            # 상태는 CONFIRMED 그대로 둔다 → 보호자가 같은 버튼으로 다시 시도할 수 있다
            raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=MSG_GUIDE_FAILED) from e

        if guide is None:
            try:
                async with in_transaction():
                    now = await self.repo.lock_prescription(p.id)
                    if now is None:  # 기다리는 동안 처방이 지워짐
                        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=MSG_NOT_FOUND)
                    if diagnosis_key(now) != made_for:
                        # 만드는 동안 병명·증상이 바뀌었다: 이전 병명의 가이드를 저장하지 않는다
                        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=MSG_DIAGNOSIS_CHANGED)
                    guide = await self.repo.create_guide(p.id, content)
                    await self.repo.update_prescription(p, {"status": PrescriptionStatus.GUIDE_DONE})
                return guide_response(guide), True
            except IntegrityError:
                # 버튼을 두 번 눌러 동시에 만들어진 경우: 먼저 저장된 것과 견준다
                if await self.repo.get_guide(p.id) is None:
                    raise
        return await self._replace_fallback(p.id, content, made_for)

    async def _generate_content(self, p: Prescription) -> dict[str, Any]:
        """가이드 내용(화면 형식)을 새로 만든다. LLM 실패는 가이드 모듈이 기본 가이드(status 'fallback')로 처리한다."""
        meds = await self.repo.get_medications(p.id)
        child_d, prescription_d, meds_d = guide_inputs(p.child, p, meds)
        with anyio.fail_after(GUIDE_TIMEOUT_SECONDS):
            raw = await anyio.to_thread.run_sync(
                lambda: generate_guide(child_d, prescription_d, meds_d), abandon_on_cancel=True
            )
        return to_view(raw)

    # ------------------------------------------------------------------ 8-1. 병명·증상 고치기 (가이드를 만든 뒤에도)
    async def update_diagnosis(
        self, prescription_id: int, guardian_id: int, request: DiagnosisUpdateRequest
    ) -> tuple[PrescriptionDetailResponse, GuideResponse | None]:
        """확정한 처방의 병명·기호 확인·증상만 바꾼다. 약·복용 일정·알림은 그대로다(일정·알림은 약 줄에서 계산한다).

        가이드가 이미 있으면 새 병명으로 바로 다시 만들어 같은 가이드 행을 고쳐 쓴다(이전 병명의 가이드가 남지 않게).
        LLM이 실패하면 새 병명으로 만든 기본 가이드가 저장되고, 가이드 만들기(`POST /guide`)를 다시 부르면 다시 시도한다.
        가이드를 만드는 중 예상 못 한 오류가 나면 병명도 바꾸지 않는다(502) — 병명과 가이드가 어긋나지 않게.
        정리한 병명·기호 확인·증상이 지금 값과 같으면 아무것도 저장하지 않고 지금 처방·가이드를 그대로 돌려준다.
        금기·용량·약사 확인 같은 안전 문장은 LLM이 아니라 코드가 약 정보로 다시 붙이므로 새 가이드에도 그대로 있다.
        """
        p = await self._get(prescription_id, guardian_id)
        if p.status not in (PrescriptionStatus.CONFIRMED, PrescriptionStatus.GUIDE_DONE):
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=MSG_DIAGNOSIS_NOT_CONFIRMED)
        has_codes = bool(diagnosis_codes_response(p.diagnosis_extracted))
        values: dict[str, Any] = {"diagnosis_user_input": diagnosis_input.clean_diagnosis(request.diagnosis_user_input)}
        if has_codes and request.diagnosis_codes_checked is not None:
            values["diagnosis_codes_checked"] = bool(request.diagnosis_codes_checked)
        if request.symptoms is not None:
            values["symptoms"] = diagnosis_input.clean_symptoms(request.symptoms) or None
        before = diagnosis_key(p)
        for key, value in values.items():  # 새 값으로 가이드를 만들기 위해 행에만 먼저 넣는다 (저장은 아래에서)
            setattr(p, key, value)

        if diagnosis_key(p) == before:
            # 정리한 값이 지금과 같으면(병명·기호 확인·증상 모두 그대로) 저장도 LLM 호출도 하지 않는다.
            # 다시 만들면 LLM이 실패했을 때 멀쩡한 가이드가 기본 가이드로 바뀔 수 있다 (#227 리뷰). 가이드가 없으면 null.
            guide = await self.repo.get_guide(p.id)
        else:
            guide = await self._save_diagnosis(p, values)
        meds = await self.repo.get_medications(p.id)
        return prescription_detail(p, meds, has_guide=guide is not None or await self.repo.has_guide(p.id)), (
            guide_response(guide) if guide else None
        )

    async def _save_diagnosis(self, p: Prescription, values: dict[str, Any]) -> Guide | None:
        """병명 값을 저장하고, 가이드가 있으면 새 병명으로 다시 만든 내용을 같은 행에 저장한다(한 트랜잭션)."""
        guide = None
        # 두 번까지: 처음에 가이드가 없었는데 저장하는 사이 '가이드 만들기'가 이전 병명으로 저장했으면 새 병명으로 다시 만든다
        for _ in range(2):
            content = None
            if await self.repo.has_guide(p.id):
                try:
                    content = await self._generate_content(p)
                except Exception as e:
                    logger.exception("병명 고친 뒤 가이드 다시 만들기 실패: prescription_id=%s", p.id)
                    raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=MSG_GUIDE_FAILED) from e
            async with in_transaction():
                # 처방 행을 먼저 잠근다: 같은 처방의 가이드 만들기·다시 만들기가 저장 전에 병명을 견줄 때 이 저장을 기다린다
                if await self.repo.lock_prescription(p.id) is None:
                    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=MSG_NOT_FOUND)
                await self.repo.update_prescription(p, values)
                saved = await self.repo.get_guide_for_update(p.id)
                if saved is not None and content is not None:
                    guide = await self.repo.update_guide_content(saved, content)
            if saved is None or content is not None:
                break
        return guide

    async def _replace_fallback(
        self, prescription_id: int, content: dict, made_for: tuple | None = None
    ) -> tuple[GuideResponse, bool]:
        """저장된 가이드가 아직 기본 가이드이고 새 것이 정상일 때만 고쳐 쓴다. LLM을 기다리는 동안 다른 요청이 저장했을 수
        있으므로 행을 잠그고 다시 읽는다 (늦게 끝난 요청이 정상 가이드를 덮거나 예전 기본 가이드를 돌려주지 않게).
        made_for(만들 때의 병명·증상)가 지금 처방과 다르면 고쳐 쓰지 않는다: 그사이 병명 고치기가 새 병명으로 저장했다."""
        async with in_transaction():
            now = await self.repo.lock_prescription(prescription_id)
            saved = await self.repo.get_guide_for_update(prescription_id)
            if now is None or saved is None:  # 기다리는 동안 처방이 지워짐
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=MSG_NOT_FOUND)
            same_diagnosis = made_for is None or diagnosis_key(now) == made_for
            replace = same_diagnosis and is_fallback_guide(saved) and content.get("status") != "fallback"
            if replace:
                await self.repo.update_guide_content(saved, content)
        return guide_response(saved), replace

    # ------------------------------------------------------------------ 9. 가이드 조회
    async def get_guide(self, prescription_id: int, guardian_id: int) -> GuideResponse:
        """주보호자와 부보호자 모두 볼 수 있다 (REQ-UX-001). 만들기(8번)는 주보호자만."""
        p = await self.repo.get_shared_for_guardian(prescription_id, guardian_id)
        if p is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=MSG_NOT_FOUND)
        guide = await self.repo.get_guide(p.id)
        if guide is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=MSG_NO_GUIDE)
        return guide_response(guide)

    # ------------------------------------------------------------------ 10. 가이드 chroma DB 넣어서 비교
    async def compare_guide_references(
        self, prescription_id: int, guardian_id: int, medication_id: int, query: str, embedding_model: str = "e5"
    ) -> dict:
        if config.ENV != Env.LOCAL:
            raise HTTPException(status_code=404, detail="찾을 수 없습니다.")
        p = await self._get(prescription_id, guardian_id)
        if p.status not in (PrescriptionStatus.CONFIRMED, PrescriptionStatus.GUIDE_DONE):
            raise HTTPException(status_code=409, detail="처방을 먼저 확정해 주세요.")
        meds = await self.repo.get_medications(p.id)
        _, _, meds_d = guide_inputs(p.child, p, meds)
        med = next((m for m in meds_d if m["medication_id"] == medication_id), None)
        if med is None:
            raise HTTPException(status_code=404, detail="처방에 해당 약이 없습니다.")
        try:
            return await anyio.to_thread.run_sync(lambda: compare_reference(med, query, embedding_model))
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except SearchUnavailableError as exc:  # 검색 패키지·키·동의 설정이 없는 환경 (500이 아니라 안내)
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    # ------------------------------------------------------------------ 11. 두 참고정보로 가이드까지 비교
    async def compare_guides(
        self,
        prescription_id: int,
        guardian_id: int,
        medication_id: int,
        query: str,
        embedding_model: str = "e5",
        mode: str = "vector",
    ) -> dict:
        """같은 처방 입력으로 generate_guide()를 두 번 부른다. 가이드 저장·처방 상태 변경은 하지 않는다."""
        if config.ENV != Env.LOCAL:
            raise HTTPException(status_code=404, detail="찾을 수 없습니다.")
        p = await self._get(prescription_id, guardian_id)
        if p.status not in (PrescriptionStatus.CONFIRMED, PrescriptionStatus.GUIDE_DONE):
            raise HTTPException(status_code=409, detail="처방을 먼저 확정해 주세요.")
        meds = await self.repo.get_medications(p.id)
        # 기존 guide_inputs()로 같은 처방 입력을 한 번만 준비
        child_d, prescription_d, meds_d = guide_inputs(p.child, p, meds)
        try:
            refs = await anyio.to_thread.run_sync(
                lambda: build_compare_refs(child_d, prescription_d, meds_d, medication_id, query, embedding_model, mode)
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except SearchUnavailableError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

        async def run(references: dict[int, str]) -> dict:
            started = perf_counter()
            guide = await anyio.to_thread.run_sync(
                lambda: generate_guide(child_d, prescription_d, meds_d, references=references)
            )
            return {
                "reference": references.get(medication_id),
                "guide": guide,
                "elapsed_ms": (perf_counter() - started) * 1000,
            }

        return {
            "item_seq": refs["item_seq"],
            "query": query,
            "embedding_model": refs["embedding_model"],
            "mode": refs["mode"],
            "search_ms": refs["search_ms"],
            "selected": refs["selected"],
            "rules": await run(refs["rules_refs"]),
            "vector": await run(refs["vector_refs"]),
        }

    # ------------------------------------------------------------------ 12. few-shot 예시 전후 가이드 비교 (로컬 전용)
    async def compare_few_shot(self, prescription_id: int, guardian_id: int) -> dict[str, Any]:
        """같은 처방 입력으로 generate_guide()를 두 번 부른다: 예시 없음과 좋은 답 예시를 붙인 것 (서비스는 GUIDE_FEW_SHOT_ENABLED면 예시를 붙인다).

        가이드 저장·처방 상태 변경은 하지 않는다. Haiku를 2번 부른다 (평가 evals/guide/run.py --few-shot과 같은 방식).
        """
        if config.ENV != Env.LOCAL:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="찾을 수 없습니다.")
        p = await self._get(prescription_id, guardian_id)
        if p.status not in (PrescriptionStatus.CONFIRMED, PrescriptionStatus.GUIDE_DONE):
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="처방을 먼저 확정해 주세요.")
        meds = await self.repo.get_medications(p.id)
        child_d, prescription_d, meds_d = guide_inputs(p.child, p, meds)
        from app.services.guide.llm_client import call_haiku  # 키가 필요할 때만 불러온다

        out: dict[str, dict[str, Any]] = {}

        def run(name: str, few_shot: bool) -> None:
            answers: list[dict[str, Any]] = []

            def call_llm(system: str, user: str) -> dict[str, Any]:
                answer = call_haiku(with_examples(system) if few_shot else system, user)
                answers.append(answer)
                return answer

            started = perf_counter()
            guide = generate_guide(child_d, prescription_d, meds_d, call_llm=call_llm)
            out[name] = {
                "guide": guide,
                "llm_answer": answers[-1]
                if answers
                else None,  # 후처리 전 LLM 답 (실패해 기본 가이드가 나오면 마지막 시도)
                "copied_example_sentences": copied_sentences(answers[-1]) if answers else [],
                "elapsed_ms": (perf_counter() - started) * 1000,
            }

        try:
            async with anyio.create_task_group() as tg:  # 두 번을 동시에 불러 기다리는 시간을 줄인다
                tg.start_soon(anyio.to_thread.run_sync, lambda: run("base", False))
                tg.start_soon(anyio.to_thread.run_sync, lambda: run("few_shot", True))
        except Exception as e:  # API 키가 없거나 Haiku 호출이 실패하면 500 대신 가이드 만들기와 같은 502
            logger.exception("few-shot 비교 실패: prescription_id=%s", p.id)
            raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=MSG_GUIDE_FAILED) from e
        return {"examples": [ex["title"] for ex in load_examples()], "base": out["base"], "few_shot": out["few_shot"]}
