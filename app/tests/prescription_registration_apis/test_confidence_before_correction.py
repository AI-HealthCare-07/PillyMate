"""low_confidence_of — 약 이름을 자동 보정한 약은 보정 전 신뢰도(confidence_before_correction)로 경고 여부를 정한다.

- 보정했고 유효한(0~1 숫자) 보정 전 신뢰도가 있을 때만 그 값을 쓴다.
- 값이 없거나(예전 OCR 결과) 유효하지 않으면 지금처럼 confidence(보정 상한 0.79가 걸린 값)를 쓴다.
- OCR 판정(OK·REVIEW·RETAKE), 저장된 confidence는 바뀌지 않는다.
실제 OCR 호출 없이 run_ocr를 가짜 결과로 바꿔 등록 API를 부른다.
"""

import math
from decimal import Decimal
from types import SimpleNamespace
from typing import Any
from unittest.mock import Mock, patch

import pytest
from httpx import ASGITransport, AsyncClient, Response
from starlette import status
from tortoise.contrib.test import TestCase

from app.main import app
from app.models.medications import Medication
from app.services.prescription_registration import low_confidence_of
from app.tests.auth_apis.helpers import BASE_URL
from app.tests.prescription_registration_apis.test_prescription_registration_api import (
    IMAGE_KEY,
    SERVICE,
    login,
    make_child,
    ocr_result,
    upload,
)

CORRECTED = {"name": "토브렉스0.3%점안액", "name_before_correction": "토브렉스0.3%점인액"}


def med(confidence: float | None, snapshot: dict[str, Any] | None) -> SimpleNamespace:
    return SimpleNamespace(
        confidence=None if confidence is None else Decimal(str(confidence)), ocr_value_snapshot=snapshot
    )


# ------------------------------------------------------------------ 함수


@pytest.mark.parametrize(
    ("before", "expected"),
    [
        (0.95, False),  # 보정 전에는 잘 읽음 → 칸 경고 없음
        (0.8, False),  # 정확히 0.8은 정상
        (0.78, True),  # 보정 전에도 낮음 → 경고 유지
        (0.5, True),
    ],
)
def test_corrected_medication_uses_confidence_before_correction(before, expected):
    assert low_confidence_of(med(0.79, {**CORRECTED, "confidence_before_correction": before})) is expected


@pytest.mark.parametrize(
    "before",
    [None, "0.95", True, False, -0.1, 1.5, math.nan, math.inf, [0.95]],
    ids=["None", "str", "True", "False", "negative", "over1", "nan", "inf", "list"],
)
def test_invalid_value_keeps_old_rule(before):
    assert low_confidence_of(med(0.79, {**CORRECTED, "confidence_before_correction": before})) is True


def test_old_ocr_result_without_key_keeps_old_rule():
    assert low_confidence_of(med(0.79, dict(CORRECTED))) is True
    assert low_confidence_of(med(0.95, dict(CORRECTED))) is False


def test_uncorrected_medication_ignores_confidence_before_correction():
    snapshot = {"name": "맥시부펜시럽", "name_before_correction": None, "confidence_before_correction": 0.95}
    assert low_confidence_of(med(0.65, snapshot)) is True
    same_name = {"name": "맥시부펜시럽", "name_before_correction": "맥시부펜시럽", "confidence_before_correction": 0.95}
    assert low_confidence_of(med(0.65, same_name)) is True


def test_no_snapshot_or_no_confidence_keeps_old_rule():
    assert low_confidence_of(med(0.65, None)) is True
    assert low_confidence_of(med(0.95, None)) is False
    assert low_confidence_of(med(None, None)) is False  # 신뢰도를 모르면 강조하지 않는다(기존 규칙)
    assert low_confidence_of(med(None, {**CORRECTED, "confidence_before_correction": 0.95})) is False


# ------------------------------------------------------------------ 등록(5번)·상세(6번) API


def corrected_result(confidence: float, before: float | None = None, *, with_key: bool = True) -> dict[str, Any]:
    result = ocr_result(0.95, confidence)
    medication = result["medications"][1]
    medication.update(CORRECTED, insurance_code=None)
    if with_key:
        medication["confidence_before_correction"] = before
    return result


class TestConfidenceBeforeCorrectionAPI(TestCase):
    async def asyncSetUp(self) -> None:
        await super().asyncSetUp()
        storage = {
            "upload_image": Mock(return_value=IMAGE_KEY),
            "delete_image": Mock(),
            "get_presigned_url": Mock(return_value="https://example.com/rx.png"),
        }
        self.patches = [patch(f"{SERVICE}.{name}", mock) for name, mock in storage.items()]
        for patcher in self.patches:
            patcher.start()

    async def asyncTearDown(self) -> None:
        for patcher in self.patches:
            patcher.stop()
        await super().asyncTearDown()

    async def register(self, email: str, result: dict[str, Any]) -> tuple[Response, dict[str, str]]:
        headers = await login(email)
        child = await make_child(email)
        with patch(f"{SERVICE}.run_ocr", Mock(return_value=result)):
            return await upload(headers, child.id), headers

    async def detail(self, headers: dict[str, str], prescription_id: int) -> dict[str, Any]:
        async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE_URL) as client:
            return (await client.get(f"/api/v1/prescriptions/{prescription_id}", headers=headers)).json()

    async def test_new_ocr_result_clears_row_warning_but_keeps_review_and_stored_confidence(self) -> None:
        response, headers = await self.register("new@example.com", corrected_result(0.79, 0.95))

        assert response.status_code == status.HTTP_201_CREATED
        body = response.json()
        # OCR 판정은 그대로(보정한 약 0.79 → REVIEW)
        assert body["ocr_confidence"] == {"level": "REVIEW", "min_confidence": 0.79, "low_confidence_count": 1}
        assert [m["low_confidence"] for m in body["medications"]] == [False, False]
        assert [m["confidence"] for m in body["medications"]] == [0.95, 0.79]
        # 이름 확인은 그대로 따로 나온다
        assert body["medications"][1]["name_before_correction"] == "토브렉스0.3%점인액"

        stored = await Medication.filter(prescription_id=body["prescription_id"]).order_by("id")
        assert float(stored[1].confidence or 0) == 0.79
        assert stored[1].ocr_value_snapshot["confidence_before_correction"] == 0.95

        detail = await self.detail(headers, body["prescription_id"])
        assert [m["low_confidence"] for m in detail["medications"]] == [False, False]

    async def test_new_ocr_result_with_low_original_confidence_keeps_warning(self) -> None:
        response, _ = await self.register("low@example.com", corrected_result(0.78, 0.78))

        assert response.status_code == status.HTTP_201_CREATED
        assert [m["low_confidence"] for m in response.json()["medications"]] == [False, True]

    async def test_old_ocr_result_keeps_old_behavior(self) -> None:
        response, headers = await self.register("old@example.com", corrected_result(0.79, with_key=False))

        assert response.status_code == status.HTTP_201_CREATED
        body = response.json()
        assert body["ocr_confidence"]["level"] == "REVIEW"
        assert [m["low_confidence"] for m in body["medications"]] == [False, True]
        detail = await self.detail(headers, body["prescription_id"])
        assert [m["low_confidence"] for m in detail["medications"]] == [False, True]

    async def test_invalid_value_keeps_old_behavior(self) -> None:
        result = corrected_result(0.79)
        result["medications"][1]["confidence_before_correction"] = "0.95"
        response, _ = await self.register("invalid@example.com", result)

        assert response.status_code == status.HTTP_201_CREATED
        assert [m["low_confidence"] for m in response.json()["medications"]] == [False, True]

    async def test_retake_judgement_is_unchanged(self) -> None:
        response, _ = await self.register("retake@example.com", corrected_result(0.5, 0.95))

        assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
        assert response.json()["code"] == "OCR_LOW_CONFIDENCE"
        assert await Medication.all().count() == 0
