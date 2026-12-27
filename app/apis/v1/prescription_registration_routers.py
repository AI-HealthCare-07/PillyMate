from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, File, Form, HTTPException, UploadFile, status
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from app.dependencies.ownership import MyPrescription, get_my_child_or_404
from app.dependencies.security import CurrentGuardian
from app.dtos.prescription_query import PillBagAttachResponse, PillBagMatch, PillBagNeedsCheck
from app.dtos.prescription_registration import (
    OcrConfidenceJudgement,
    PrescriptionRegistrationResponse,
)
from app.models.children import Child
from app.models.prescriptions import SourceType
from app.services.child_consents import ensure_can_register_prescription
from app.services.diagnosis_code_names import diagnosis_codes_response
from app.services.pill_bag_attach import PillBagConflictError, PillBagNoMatchError, attach_pill_bag
from app.services.prescription_query import get_prescription_detail, to_registered_medication
from app.services.prescription_registration import (
    MAX_IMAGE_BYTES,
    OcrFailedError,
    OcrLowConfidenceError,
    PrescriptionImageError,
    image_url_of,
    register_prescription,
)
from app.services.prescriptions import warm_guide_sources

prescription_registration_router = APIRouter(prefix="/prescriptions", tags=["prescriptions"])

OCR_LOW_CONFIDENCE_CODE = "OCR_LOW_CONFIDENCE"


@prescription_registration_router.post(
    "",
    response_model=PrescriptionRegistrationResponse,
    status_code=status.HTTP_201_CREATED,
    responses={
        403: {"description": "건강정보 동의 철회, 만 14세 이상 아이 본인 동의 없음"},
        422: {
            "description": "사진·PDF 형식·용량 오류 또는 PDF 열기 실패, 또는 신뢰도가 낮아 다시 찍어야 함 (code: OCR_LOW_CONFIDENCE)"
        },
        502: {"description": "OCR 실패·시간 초과"},
    },
)
async def create_prescription(
    background: BackgroundTasks,
    guardian: CurrentGuardian,
    child_id: Annotated[int, Form()],
    source_type: Annotated[SourceType, Form()],
    image: Annotated[UploadFile, File()],
    diagnosis_user_input: Annotated[str | None, Form()] = None,
    symptom_notes: Annotated[str | None, Form()] = None,
    # 증상 버튼 값. 여러 개면 같은 이름(symptoms)으로 여러 번 보낸다. 버튼에 없는 값은 버린다 (diagnosis_input.SYMPTOM_CHOICES)
    symptoms: Annotated[list[str] | None, Form()] = None,
) -> PrescriptionRegistrationResponse | JSONResponse:
    """5. 처방전 등록 + OCR

    PDF는 첫 장만 JPG로 바꿔 저장하고 읽는다.
    가장 낮은 약 신뢰도가 0.6 미만이거나 약을 하나도 읽지 못하면 저장하지 않고
    `422 {"detail": ..., "code": "OCR_LOW_CONFIDENCE"}`로 다시 찍기를 요청한다.
    """
    child = await get_my_child_or_404(child_id, guardian)
    # 건강정보 동의(철회 안 함)와 만 14세 이상 아이 본인 동의가 있어야 새 처방을 올린다 — 사진을 읽기 전에 막는다
    await ensure_can_register_prescription(child)
    data = await image.read(MAX_IMAGE_BYTES + 1)

    try:
        prescription, medications, judgement, duplicate_ids = await register_prescription(
            child=child,
            source_type=source_type,
            image=data,
            content_type=image.content_type or "",
            diagnosis_user_input=diagnosis_user_input,
            symptom_notes=symptom_notes,
            symptoms=symptoms,
        )
    except PrescriptionImageError as error:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(error)) from error
    except OcrLowConfidenceError as error:
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content={"detail": str(error), "code": OCR_LOW_CONFIDENCE_CODE},
        )
    except OcrFailedError as error:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(error)) from error

    response = PrescriptionRegistrationResponse(
        prescription_id=prescription.id,
        child_id=child.id,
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
        image_url=await run_in_threadpool(image_url_of, prescription),
        has_guide=False,
        created_at=prescription.created_at,
        duplicate_candidate_ids=duplicate_ids,
        ocr_confidence=OcrConfidenceJudgement(**judgement),
        medications=[to_registered_medication(medication) for medication in medications],
    )
    background.add_task(warm_guide_sources, child, prescription, medications)
    return response


@prescription_registration_router.post(
    "/{prescription_id}/pill-bag",
    response_model=PillBagAttachResponse,
    status_code=status.HTTP_200_OK,
    responses={
        403: {"description": "건강정보 동의 철회, 만 14세 이상 아이 본인 동의 없음"},
        404: {"description": "없거나 내 처방전이 아님"},
        409: {"description": "약봉투로 올린 처방, 확인을 마친 처방, 약봉투를 이미 더한 처방"},
        422: {
            "description": "사진·PDF 형식·용량 오류 또는 PDF 열기 실패, 다시 찍기(code: OCR_LOW_CONFIDENCE), 처방전과 같은 약이 하나도 없음"
        },
        502: {"description": "OCR 실패·시간 초과"},
    },
)
async def add_pill_bag(
    prescription: MyPrescription, image: Annotated[UploadFile, File()]
) -> PillBagAttachResponse | JSONResponse:
    """5-1. 처방전에 같은 처방의 약봉투 더하기 (처방 1건 = 처방전 최대 1장 + 약봉투 최대 1장)

    처방전으로 올린 확인 전(OCR_DONE) 처방에만 한 번 더할 수 있다. 약봉투 파일은 읽고 저장하지 않는다. PDF는 첫 장만 읽는다.
    약봉투 약을 처방전 약과 확실히 같은 약끼리만 짝지어 약국 안내(보관·주의)를 붙이고, 처방전에서 비어 있던 칸을 채운다.
    1회 양·일수는 짝짓는 순서만 정한다. 두 문서 값이 다르면 바꾸지 않고 `matched[].mismatched`로 알려 준다.
    OCR 오독일 수도 있는 짝은 채우지 않고 `needs_check`로, 처방전에 없는 약은 `unmatched_bag_names`로 알려 준다.
    """
    # 약봉투도 새 건강정보라 처방 올리기와 같은 동의 확인을 한다
    await ensure_can_register_prescription(await Child.get(id=prescription.child_id))  # type: ignore[attr-defined]
    data = await image.read(MAX_IMAGE_BYTES + 1)
    try:
        result = await attach_pill_bag(prescription, data, image.content_type or "")
    except PrescriptionImageError as error:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(error)) from error
    except OcrLowConfidenceError as error:
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content={"detail": str(error), "code": OCR_LOW_CONFIDENCE_CODE},
        )
    except OcrFailedError as error:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(error)) from error
    except PillBagConflictError as error:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(error)) from error
    except PillBagNoMatchError as error:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(error)) from error

    return PillBagAttachResponse(
        prescription=await get_prescription_detail(result.prescription),
        dispensed_date=result.dispensed_date,
        matched=[PillBagMatch(**m) for m in result.matched],
        unmatched_bag_names=result.unmatched_bag_names,
        needs_check=[PillBagNeedsCheck(**c) for c in result.needs_check],
        notes=result.notes,
    )
