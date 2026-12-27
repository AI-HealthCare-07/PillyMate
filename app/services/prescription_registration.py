"""5번 처방전 등록: PDF면 첫 장을 JPG로 바꾼 뒤 사진 저장 → run_ocr() → 신뢰도 판정 → 정리된 결과만 DB 저장.

신뢰도 판정 (ocr/ocr_confidence_policy.py, 11/24 멘토링 3절):
- RETAKE (가장 낮은 약 신뢰도 0.6 미만, 또는 약을 하나도 못 읽음): 처방 행을 만들지 않고 사진을 지운 뒤
  OcrLowConfidenceError. 프론트는 다시 찍기 모달을 띄운다.
- REVIEW (0.6 이상 0.8 미만 포함) / OK (모두 0.8 이상): prescription(OCR_DONE)과 medication 행을 저장한다.

OCR 원문과 마스킹 원문은 저장하지 않는다 (11/24 멘토링 4절). run_ocr()도 원문을 돌려주지 않는다.
OCR 결과 내용은 로그에 남기지 않는다 (명세 5번).
"""

import logging
from datetime import date
from decimal import Decimal
from enum import StrEnum
from typing import Any

from starlette.concurrency import run_in_threadpool
from tortoise.transactions import in_transaction

from app.core.storage import delete_image, get_presigned_url, upload_image
from app.models.children import Child
from app.models.medications import DosageForm, Medication, MedicationUnit, Route
from app.models.prescriptions import Prescription, PrescriptionStatus, SourceType
from app.services.diagnosis_input import clean_diagnosis, clean_symptoms
from app.services.ocr_snapshot import corrected_names
from app.services.pdf_first_page_to_jpeg import PdfOpenError, first_page_jpeg, is_pdf
from app.services.prescription_duplicates import duplicate_candidates, effective_date
from ocr import RETAKE, OcrError, OcrInputError, is_low_confidence, judge_ocr_confidence, run_ocr

logger = logging.getLogger(__name__)

MAX_IMAGE_BYTES = 10 * 1024 * 1024  # 명세 5번: 10MB 이하

IMAGE_TYPE_MESSAGE = "jpg, png 사진이나 PDF만 올릴 수 있어요."
IMAGE_SIZE_MESSAGE = "10MB 이하 파일만 올릴 수 있어요."
PDF_OPEN_MESSAGE = "PDF를 열지 못했어요. 비밀번호가 없는 PDF인지 확인해 주세요."
OCR_FAILED_MESSAGE = "처방전을 읽지 못했어요. 다시 찍어 주세요."
OCR_LOW_CONFIDENCE_MESSAGE = (
    "사진이 흐릿해서 약 정보를 정확히 읽지 못했어요. 밝은 곳에서 처방전이나 약봉투 전체가 나오게 다시 찍어 주세요."
)


class PrescriptionImageError(Exception):
    """422: 파일 형식·용량 오류 또는 PDF 열기 실패"""


class OcrFailedError(Exception):
    """502: OCR 실패·시간 초과. 처방 행은 만들지 않았다."""


class OcrLowConfidenceError(Exception):
    """422 + code OCR_LOW_CONFIDENCE: 신뢰도가 낮아 다시 찍어야 한다. 처방 행은 만들지 않았다."""

    def __init__(self, judgement: dict[str, Any]) -> None:
        super().__init__(OCR_LOW_CONFIDENCE_MESSAGE)
        self.judgement = judgement


def log_retake(source_type: str, medication_count: int, judgement: dict[str, Any]) -> None:
    """약 표를 못 찾은 것과 글자가 흐린 것을 로그로 구분한다. 약·병원·아이 정보와 사진 키는 남기지 않는다."""
    if medication_count == 0:
        logger.warning("OCR 다시 찍기 (%s): 약 표를 찾지 못함", source_type)
        return
    logger.warning(
        "OCR 다시 찍기 (%s): 신뢰도 낮음 (약 %d개, 최저 %s)", source_type, medication_count, judgement["min_confidence"]
    )


def validate_image(data: bytes, content_type: str | None) -> str:
    if not data:
        raise PrescriptionImageError(IMAGE_TYPE_MESSAGE)
    if len(data) > MAX_IMAGE_BYTES:
        raise PrescriptionImageError(IMAGE_SIZE_MESSAGE)
    if content_type not in ("image/jpeg", "image/png", "application/pdf"):
        raise PrescriptionImageError(IMAGE_TYPE_MESSAGE)
    return content_type


async def prepare_upload(data: bytes, content_type: str | None) -> tuple[bytes, str]:
    """원본 용량을 먼저 확인하고 PDF만 첫 장 JPG로 바꾼다."""
    content_type = validate_image(data, content_type)
    if content_type != "application/pdf":
        return data, content_type
    if not is_pdf(data):
        raise PrescriptionImageError(IMAGE_TYPE_MESSAGE)
    try:
        return await run_in_threadpool(first_page_jpeg, data), "image/jpeg"
    except PdfOpenError as error:
        raise PrescriptionImageError(PDF_OPEN_MESSAGE) from error


def _clip(text: str | None, max_length: int) -> str | None:
    return text[:max_length] if text else None


def _parse_date(text: str | None) -> date | None:
    try:
        return date.fromisoformat(text) if text else None
    except ValueError:
        return None


def _int_within(value: int | None, low: int, high: int) -> int | None:
    return value if isinstance(value, int) and low <= value <= high else None


def _dose(value: float | None) -> Decimal | None:
    # DECIMAL(8,4): 0 ~ 9999.9999. 그 밖의 값은 잘못 읽은 숫자로 보고 비워서 보호자가 채우게 한다.
    if value is None or not 0 <= value < 10_000:
        return None
    return Decimal(str(value)).quantize(Decimal("0.0001"))


def _confidence(value: float | None) -> Decimal | None:
    return None if value is None else Decimal(str(value)).quantize(Decimal("0.01"))


def _enum_value(enum_type: type[StrEnum], value: str | None) -> Any:
    if value is None or value not in enum_type.__members__.values():
        return None
    return enum_type(value)


def medication_fields_from_ocr(medication: dict[str, Any]) -> dict[str, Any]:
    """run_ocr() 약 dict → Medication 컬럼. 컬럼 범위를 벗어나는 값은 None으로 둔다."""
    return {
        "name": _clip(medication.get("name"), 100) or "",
        "insurance_code": _clip(medication.get("insurance_code"), 20),
        "dose_per_time": _dose(medication.get("dose_per_time")),
        "unit": _enum_value(MedicationUnit, medication.get("unit")),
        "daily_count": _int_within(medication.get("daily_count"), 0, 127),
        "total_days": _int_within(medication.get("total_days"), 0, 32_767),
        "as_needed": bool(medication.get("as_needed")),
        "max_daily_count": _int_within(medication.get("max_daily_count"), 0, 127),
        "usage": _clip(medication.get("usage"), 100),
        "route": _enum_value(Route, medication.get("route")),
        "dosage_form": _enum_value(DosageForm, medication.get("dosage_form")),
        "confidence": _confidence(medication.get("confidence")),
        # 보호자가 고치기 전 최초 OCR 값 (ERD: 불변 스냅샷). 정리된 항목만 있고 원문은 없다.
        "ocr_value_snapshot": medication,
    }


async def _delete_image_quietly(key: str) -> None:
    try:
        await run_in_threadpool(delete_image, key)
    except Exception as error:
        # AWS 오류 문장에는 계정 ID·버킷 이름이 들어 있어서 종류만 남긴다
        logger.warning("처방 사진 삭제 실패 (key=%s): %s", key, type(error).__name__)


async def register_prescription(
    *,
    child: Child,
    source_type: SourceType,
    image: bytes,
    content_type: str,
    diagnosis_user_input: str | None,
    symptom_notes: str | None,
    symptoms: list[str] | None = None,
) -> tuple[Prescription, list[Medication], dict[str, Any], list[int]]:
    """저장한 처방, 약 목록, 신뢰도 판정, 중복 후보 번호를 돌려준다. 실패하면 처방 행을 만들지 않고 사진도 지운다."""
    image, content_type = await prepare_upload(image, content_type)
    image_key = await run_in_threadpool(upload_image, child_id=child.id, data=image, content_type=content_type)

    try:
        result = await run_in_threadpool(run_ocr, image, source_type.value)
    except OcrInputError as error:
        await _delete_image_quietly(image_key)
        raise PrescriptionImageError(IMAGE_TYPE_MESSAGE) from error
    except OcrError as error:
        await _delete_image_quietly(image_key)
        logger.warning("OCR 실패 (child_id=%s): %s", child.id, type(error).__name__)
        raise OcrFailedError(OCR_FAILED_MESSAGE) from error

    judgement = judge_ocr_confidence(result)
    if judgement["level"] == RETAKE:
        log_retake(source_type.value, len(result.get("medications") or []), judgement)
        await _delete_image_quietly(image_key)
        raise OcrLowConfidenceError(judgement)

    try:
        async with in_transaction():
            await Child.filter(id=child.id).select_for_update().get()
            prescription = await Prescription.create(
                child=child,
                source_type=source_type,
                status=PrescriptionStatus.OCR_DONE,
                prescription_date=_parse_date(result.get("prescription_date")),
                hospital_name=_clip(result.get("hospital_name"), 100),
                diagnosis_extracted=_clip(result.get("diagnosis_extracted"), 50),
                # '모름'·'없음'·'잘 모르겠어요'는 병명으로 저장하지 않는다 (diagnosis_input.clean_diagnosis)
                diagnosis_user_input=_clip(clean_diagnosis(diagnosis_user_input), 200),
                symptom_notes=(symptom_notes or "").strip() or None,
                symptoms=clean_symptoms(symptoms) or None,
                image_storage_key=image_key,
            )
            medications = [
                await Medication.create(prescription=prescription, **medication_fields_from_ocr(medication))
                for medication in result["medications"]
            ]
            candidates = await duplicate_candidates(
                prescription, effective_date(prescription), prescription.hospital_name, [m.name for m in medications]
            )
    except Exception:
        await _delete_image_quietly(image_key)
        raise
    return prescription, medications, judgement, [candidate["prescription_id"] for candidate in candidates]


def image_url_of(prescription: Prescription) -> str | None:
    if not prescription.image_storage_key:
        return None
    return get_presigned_url(prescription.image_storage_key)


def low_confidence_of(medication: Medication) -> bool:
    """S-04 약 한 줄 경고(low_confidence).

    약 이름을 자동 보정한 약은 OCR이 신뢰도를 0.79로 낮춰 두어서, 잘 읽은 칸까지 모두 '확인 필요'가 된다.
    그래서 보정한 약이고 스냅샷에 유효한 confidence_before_correction(0~1 숫자)이 있을 때만 그 값으로 판단한다.
    이름은 name_review가 따로 확인한다. 값이 없거나 유효하지 않으면(예전 OCR 결과 포함) 지금처럼 confidence를 쓴다.
    OCR 판정(OK·REVIEW·RETAKE)과 저장된 confidence는 바꾸지 않는다.
    """
    confidence = None if medication.confidence is None else float(medication.confidence)
    snapshot = medication.ocr_value_snapshot
    if corrected_names(snapshot) != (None, None):
        before = snapshot.get("confidence_before_correction")  # type: ignore[union-attr]
        if isinstance(before, int | float) and not isinstance(before, bool) and 0 <= before <= 1:
            confidence = float(before)
    return is_low_confidence(confidence)
