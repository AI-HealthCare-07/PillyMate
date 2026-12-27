"""처방 등록 응답 뒤에만 식약처 원문을 미리 조회한다. DB·OCR·식약처는 호출하지 않는다."""

import inspect
from collections.abc import Iterator
from datetime import date
from unittest.mock import AsyncMock, Mock, patch

import pytest
from starlette import status
from tortoise.timezone import now

from app.apis.v1 import prescription_registration_routers as router
from app.dependencies.security import get_request_user
from app.main import app
from app.models.children import Child
from app.models.medications import Medication
from app.models.prescriptions import Prescription, PrescriptionStatus, SourceType
from app.services import prescriptions
from app.services.prescription_registration import OcrLowConfidenceError, medication_fields_from_ocr
from app.tests.prescription_registration_apis.test_prescription_registration_api import ocr_result, upload
from ocr import judge_ocr_confidence


@pytest.fixture(scope="session", autouse=True)
def initialize() -> None:
    """이 파일에서는 등록 서비스의 반환값을 직접 넣으므로 DB를 초기화하지 않는다."""


@pytest.fixture
def registration(monkeypatch: pytest.MonkeyPatch) -> Iterator[AsyncMock]:
    child = Child(id=1, birth_date=date(2023, 5, 12))
    prescription = Prescription(
        id=2, source_type=SourceType.PRESCRIPTION, status=PrescriptionStatus.OCR_DONE, created_at=now()
    )
    result = ocr_result(0.95)
    med = Medication(id=3, **medication_fields_from_ocr(result["medications"][0]))
    register = AsyncMock(return_value=(prescription, [med], judge_ocr_confidence(result), []))
    monkeypatch.setattr(router, "get_my_child_or_404", AsyncMock(return_value=child))
    monkeypatch.setattr(router, "ensure_can_register_prescription", AsyncMock())
    monkeypatch.setattr(router, "register_prescription", register)
    with patch.dict(app.dependency_overrides, {get_request_user: lambda: Mock()}):
        yield register


async def test_registration_warms_sources_once(registration: AsyncMock) -> None:
    with patch.object(router, "warm_guide_sources") as warm:
        response = await upload({}, 1)
    assert response.status_code == status.HTTP_201_CREATED
    prescription, meds, _, _ = registration.return_value
    warm.assert_called_once_with(registration.call_args.kwargs["child"], prescription, meds)


async def test_retake_skips_warmup(registration: AsyncMock) -> None:
    registration.side_effect = OcrLowConfidenceError(judge_ocr_confidence(ocr_result(0.59)))
    with patch.object(router, "warm_guide_sources") as warm:
        response = await upload({}, 1)
    assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
    assert response.json()["code"] == "OCR_LOW_CONFIDENCE"
    warm.assert_not_called()


async def test_failed_warmup_does_not_fail_registration(
    registration: AsyncMock, caplog: pytest.LogCaptureFixture
) -> None:
    with patch.object(prescriptions, "warm_references", side_effect=RuntimeError("비공개 정보")) as warm:
        response = await upload({}, 1)
    assert response.status_code == status.HTTP_201_CREATED
    warm.assert_called_once()
    assert warm.call_args.args[0][0]["medication_id"] == 3
    assert "비공개 정보" not in caplog.text


async def test_input_conversion_failure_does_not_fail_registration(registration: AsyncMock) -> None:
    with patch.object(prescriptions, "guide_inputs", side_effect=ValueError) as inputs:
        response = await upload({}, 1)
    assert response.status_code == status.HTTP_201_CREATED
    inputs.assert_called_once()


def test_warm_guide_sources_runs_in_threadpool() -> None:
    assert not inspect.iscoroutinefunction(prescriptions.warm_guide_sources)
