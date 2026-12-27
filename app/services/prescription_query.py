"""6번 처방전 상세, 10번 자녀별 처방전 목록 조회.

소유권 확인은 라우터의 MyChild·MyPrescription 의존성이 한다 (남의 데이터는 404).
"""

import logging
from datetime import timedelta

from starlette.concurrency import run_in_threadpool
from tortoise.functions import Count
from tortoise.timezone import now

from app.dtos.prescription_query import PrescriptionDetailResponse, PrescriptionSummaryResponse
from app.dtos.prescription_registration import RegisteredMedication
from app.models.children import Child
from app.models.guides import Guide
from app.models.medications import Medication
from app.models.prescriptions import Prescription, PrescriptionStatus
from app.services.diagnosis_code_names import diagnosis_codes_response
from app.services.drug_efficacy import Efficacy, efficacy_for_medications
from app.services.drug_lookup import clean_printed_class
from app.services.drug_search import find_by_item_seq
from app.services.guide.pharmacy_bag import pharmacy_info_from_snapshot
from app.services.medication_alarms import scheduled_slots
from app.services.ocr_snapshot import asks_as_needed, corrected_names, field_checks, name_review
from app.services.pill_bag_attach import dispensed_date_of, has_pill_bag, medication_mismatches, pill_bag_of
from app.services.prescription_registration import image_url_of, low_confidence_of
from app.services.prescriptions import efficacy_of, to_efficacy_response

logger = logging.getLogger(__name__)

# 확정하지 않은 처방의 원본 사진 보관 기간. 실제 삭제는 서버의 사진 자동 정리(services/prescription_image)가
# 최대 정리 간격만큼 늦게 하므로, 조회는 키가 아니라 생성일로 판단해 7일이 지나면 바로 주소를 주지 않는다.
IMAGE_RETENTION = timedelta(days=7)


def to_registered_medication(
    medication: Medication, efficacy: Efficacy | None = None, confirmed: bool = False
) -> RegisteredMedication:
    corrected, before = corrected_names(medication.ocr_value_snapshot)
    review, reason = name_review(medication)
    low_fields, unit_inferred = field_checks(medication)
    snapshot = medication.ocr_value_snapshot if isinstance(medication.ocr_value_snapshot, dict) else {}
    mismatched = snapshot.get("number_mismatch_fields") or []
    bag = pill_bag_of(medication.ocr_value_snapshot, medication.name)
    ask = asks_as_needed(medication)
    question_fields = snapshot.get("as_needed_low_fields") or []
    max_daily_count = medication.max_daily_count
    # 보호자가 필요시 약으로 고를 때 쓸 최대 횟수만 미리 보여 준다. 저장된 횟수는 그대로 둔다.
    if not confirmed and ask and max_daily_count is None and bag:
        count = bag.get("max_daily_count")
        if isinstance(count, int) and not isinstance(count, bool) and 1 <= count <= 24:
            max_daily_count = count
            if bag.get("max_daily_count_low") is True and low_fields is not None:
                low_fields.append("max_daily_count")
    # 허가정보에서 빠진 품목을 그대로 주면 다시 확정할 때 422가 난다
    seq = getattr(medication, "item_seq", None)  # 칸이 없는 가짜 행을 쓰는 테스트도 있다
    picked = seq if seq and find_by_item_seq(seq) else None
    return RegisteredMedication(
        item_seq=picked,
        ingredient=medication.ingredient if picked else None,
        pill_bag_checked=bag is not None,
        pill_bag_filled=list(bag.get("filled") or []) if bag else [],
        pill_bag_mismatches=medication_mismatches(medication),
        ocr_corrected_name=corrected,
        name_before_correction=before,
        name_review=review,
        name_review_reason=reason,
        low_fields=low_fields,
        mismatch_low_fields=[key for key in low_fields or [] if key in mismatched],
        as_needed_check=ask,
        as_needed_low_fields=[key for key in low_fields or [] if ask and key in question_fields],
        unit_inferred=unit_inferred,
        medication_id=medication.id,
        name=medication.name,
        insurance_code=medication.insurance_code,
        dose_per_time=None if medication.dose_per_time is None else float(medication.dose_per_time),
        unit=medication.unit,
        daily_count=medication.daily_count,
        total_days=medication.total_days,
        as_needed=medication.as_needed,
        max_daily_count=max_daily_count,
        usage=medication.usage,
        route=medication.route,
        dosage_form=medication.dosage_form,
        confidence=None if medication.confidence is None else float(medication.confidence),
        low_confidence=low_confidence_of(medication),
        is_user_edited=medication.is_user_edited,
        slots=scheduled_slots(medication),
        efficacy=to_efficacy_response(efficacy),
    )


async def retained_image_url_of(prescription: Prescription) -> str | None:
    """확인 전(OCR_DONE) 처방의 원본 사진 주소. 확정했거나(사진은 확인 단계까지만 보관), 보관 기간(7일)이 지났거나,
    키를 지웠으면 None. 확정 뒤 사진 삭제가 실패해 키가 남아 있어도 주소를 주지 않는다."""
    if prescription.status != PrescriptionStatus.OCR_DONE:
        return None
    if now() - prescription.created_at >= IMAGE_RETENTION:
        return None
    return await run_in_threadpool(image_url_of, prescription)


def printed_bag_efficacy(medication: Medication) -> Efficacy | None:
    """약봉투에 약국이 인쇄한 분류('[항생제]' → '항생제'). 약봉투 약이 아니거나 보호자가 약 이름을 바꿨으면 None."""
    bag = pharmacy_info_from_snapshot(medication.ocr_value_snapshot, medication.name) or {}
    label = clean_printed_class(bag.get("category"))
    return Efficacy(label=label, atc_code=None, source="pharmacy_bag") if label else None


def csv_efficacy(medication: Medication) -> Efficacy | None:
    """내부 허가정보 CSV(app/data/drug_permit.csv)로 찾은 분류. 약봉투에 인쇄된 분류는 여기서 쓰지 않는다.

    CSV를 읽거나 찾다가 실패하면 None이다(그 약은 식약처 API로 넘어간다). 약효 때문에 처방 조회가 실패하지 않게.
    """
    try:
        found = efficacy_of(medication, use_printed=False)
    except Exception:  # noqa: BLE001 — 약효는 배지일 뿐이라 조회 응답을 막지 않는다
        logger.exception("내부 CSV 약효 조회 실패 (medication_id=%s)", medication.id)
        return None
    return Efficacy(label=found.label, atc_code=None, source=found.source) if found else None  # type: ignore[arg-type]


async def efficacies_of(medications: list[Medication]) -> dict[int, Efficacy]:
    """약효 분류 { medication_id: Efficacy }. 찾는 순서: 내부 CSV → 식약처 API → 약봉투에 인쇄된 분류.

    인쇄된 분류는 약국마다 낱말이 달라, 먼저 쓰면 같은 약이 처방전으로 올릴 때와 다른 배지로 보인다
    (벤토린: 처방전 '기관지·천식약', 약봉투 '기관지확장제'). 그래서 앞의 둘에서 못 찾은 약에만 쓴다.
    화면에 보이는 낱말만 정한다. 가이드의 약국 안내(pharmacy_info)와 DUR·알레르기 확인은 이 값을 쓰지 않는다.

    식약처 API는 CSV에서 못 찾은 약만 묻는다. 조회 때마다 약마다 API를 부르면 5초 안에 답이 없을 때(ReadTimeout)
    홈 배지가 비어서다. API가 실패하거나 키가 없어도 응답은 그대로 나간다(그 약만 빠진다).
    """
    found = {m.id: e for m in medications if (e := csv_efficacy(m))}
    rest = [m for m in medications if m.id not in found]
    if rest:
        # 확정·상세·돌보미 화면이 모두 이 함수를 써서, 낯선 응답 모양 등 예상 못 한 오류도 여기서 막는다 (#219 리뷰)
        try:
            found |= await efficacy_for_medications(rest)
        except Exception:  # noqa: BLE001 — 약효는 배지일 뿐이라 확정·조회 응답을 막지 않는다
            logger.exception("식약처 약효 조회 실패 (약 %d개)", len(rest))
        found |= {m.id: e for m in rest if m.id not in found and (e := printed_bag_efficacy(m))}
    return found


async def get_prescription_detail(prescription: Prescription, include_image: bool = True) -> PrescriptionDetailResponse:
    """include_image=False(부보호자)면 원본 사진 주소를 내려 주지 않는다. 처방전 사진에는 주민번호 등 개인정보가 있어서다."""
    medications = await Medication.filter(prescription_id=prescription.id).order_by("id")
    efficacies = await efficacies_of(medications)
    confirmed = prescription.status != PrescriptionStatus.OCR_DONE
    return PrescriptionDetailResponse(
        prescription_id=prescription.id,
        child_id=prescription.child_id,  # type: ignore[attr-defined]
        source_type=prescription.source_type,
        status=prescription.status,
        prescription_date=prescription.prescription_date,
        hospital_name=prescription.hospital_name,
        diagnosis_extracted=prescription.diagnosis_extracted,
        diagnosis_codes=diagnosis_codes_response(prescription.diagnosis_extracted),
        diagnosis_codes_checked=prescription.diagnosis_codes_checked,
        diagnosis_user_input=prescription.diagnosis_user_input,
        symptom_notes=prescription.symptom_notes,
        symptoms=prescription.symptoms or [],
        image_url=await retained_image_url_of(prescription) if include_image else None,
        has_guide=await Guide.exists(prescription_id=prescription.id),
        created_at=prescription.created_at,
        medications=[to_registered_medication(m, efficacies.get(m.id), confirmed=confirmed) for m in medications],
        pill_bag_attached=has_pill_bag(medications),
        pill_bag_dispensed_date=dispensed_date_of(medications),
    )


async def list_child_prescriptions(child: Child) -> list[PrescriptionSummaryResponse]:
    """최신 등록순. 없으면 []."""
    prescriptions = (
        await Prescription.filter(child_id=child.id)
        .annotate(medication_count=Count("medications"))
        .order_by("-created_at", "-id")
    )
    return [
        PrescriptionSummaryResponse(
            prescription_id=prescription.id,
            source_type=prescription.source_type,
            status=prescription.status,
            prescription_date=prescription.prescription_date,
            diagnosis_user_input=prescription.diagnosis_user_input,
            hospital_name=prescription.hospital_name,
            medication_count=prescription.medication_count,  # type: ignore[attr-defined]
            created_at=prescription.created_at,
        )
        for prescription in prescriptions
    ]
