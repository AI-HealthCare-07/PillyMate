from typing import Any
from unittest.mock import Mock, patch

import pytest
from httpx import ASGITransport, AsyncClient, Response
from starlette import status
from tortoise.contrib.test import TestCase
from tortoise.timezone import now

from app.main import app
from app.models.children import Child
from app.models.medications import Medication
from app.models.prescriptions import Prescription
from app.services.prescription_registration import log_retake
from app.tests.auth_apis.helpers import BASE_URL, post, verified_signup_payload
from app.tests.prescription_registration_apis.test_pdf_first_page_to_jpeg import make_pdf
from ocr import OcrRequestError, judge_ocr_confidence

SERVICE = "app.services.prescription_registration"
PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"0" * 32
IMAGE_KEY = "prescriptions/1/abc.png"


def ocr_result(*confidences: float | None) -> dict[str, Any]:
    return {
        "prescription_date": "2026-11-12",
        "hospital_name": "해솔소아청소년과의원",
        "diagnosis_extracted": "J00",
        "medications": [
            {
                "name": f"세토펜현탁액{i}",
                "insurance_code": "643901230",
                "dose_per_time": 4.2,
                "unit": "mL",
                "daily_count": 3,
                "total_days": 5,
                "max_daily_count": None,
                "as_needed": False,
                "usage": "식후 30분",
                "route": "ORAL",
                "dosage_form": "SYRUP",
                "confidence": confidence,
            }
            for i, confidence in enumerate(confidences)
        ],
    }


def retake_message(logger: Mock) -> str:
    logger.warning.assert_called_once()
    message, *args = logger.warning.call_args.args
    return message % tuple(args)


@pytest.mark.parametrize(
    ("source_type", "confidences", "reason"),
    [
        ("PRESCRIPTION", (), "약 표를 찾지 못함"),
        ("PILL_BAG", (), "약 표를 찾지 못함"),
        ("PRESCRIPTION", (0.95, 0.59), "신뢰도 낮음 (약 2개, 최저 0.59)"),
        ("PILL_BAG", (0.4,), "신뢰도 낮음 (약 1개, 최저 0.4)"),
    ],
)
def test_log_retake(source_type, confidences, reason):
    judgement = judge_ocr_confidence(ocr_result(*confidences))
    with patch(f"{SERVICE}.logger") as logger:
        log_retake(source_type, len(confidences), judgement)

    assert retake_message(logger) == f"OCR 다시 찍기 ({source_type}): {reason}"


async def login(email: str) -> dict[str, str]:
    await post("/auth/signup", json=await verified_signup_payload(email=email))
    response = await post("/auth/login", json={"email": email, "password": "pilly1234!"})
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


async def make_child(email: str) -> Child:
    from app.models.guardians import Guardian
    from app.services.child_consents import record_guardian_consents

    guardian = await Guardian.get(email=email)
    child = await Child.create(guardian=guardian, name="하윤", birth_date="2023-05-12", consent_agreed_at=now())
    # 등록 API와 같이 동의 기록을 남기고, 법정대리인 확인 메일도 확인한 것으로 둔다 (없으면 처방 올리기 403)
    await record_guardian_consents(child, guardian, "test", confirmed=True)
    return child


async def upload(
    headers: dict[str, str], child_id: int, image: bytes = PNG_BYTES, content_type: str = "image/png"
) -> Response:
    async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE_URL) as client:
        return await client.post(
            "/api/v1/prescriptions",
            headers=headers,
            data={"child_id": str(child_id), "source_type": "PRESCRIPTION", "symptom_notes": "열이 나요"},
            files={"image": ("rx.png", image, content_type)},
        )


class TestPrescriptionRegistrationAPI(TestCase):
    async def asyncSetUp(self) -> None:
        await super().asyncSetUp()
        self.storage = {
            "upload_image": Mock(return_value=IMAGE_KEY),
            "delete_image": Mock(),
            "get_presigned_url": Mock(return_value="https://example.com/rx.png"),
        }
        self.patches = [patch(f"{SERVICE}.{name}", mock) for name, mock in self.storage.items()]
        for patcher in self.patches:
            patcher.start()

    async def asyncTearDown(self) -> None:
        for patcher in self.patches:
            patcher.stop()
        await super().asyncTearDown()

    async def register(self, email: str, result: Any) -> tuple[Response, Child]:
        headers = await login(email)
        child = await make_child(email)
        run_ocr = Mock(side_effect=result) if isinstance(result, Exception) else Mock(return_value=result)
        with patch(f"{SERVICE}.run_ocr", run_ocr):
            return await upload(headers, child.id), child

    async def test_duplicate_upload_returns_candidate_without_confirming(self):
        headers = await login("duplicate@example.com")
        child = await make_child("duplicate@example.com")
        with patch(f"{SERVICE}.run_ocr", return_value=ocr_result(0.95)):
            first = await upload(headers, child.id)
            second = await upload(headers, child.id)
        assert first.status_code == second.status_code == 201
        assert first.json()["duplicate_candidate_ids"] == []
        assert second.json()["duplicate_candidate_ids"] == [first.json()["prescription_id"]]
        assert second.json()["status"] == "OCR_DONE"

    async def test_confident_result_is_saved_without_raw_text(self) -> None:
        response, child = await self.register("ok@example.com", ocr_result(0.95, 0.8))

        assert response.status_code == status.HTTP_201_CREATED
        body = response.json()
        assert body["status"] == "OCR_DONE"
        assert body["ocr_confidence"] == {"level": "OK", "min_confidence": 0.8, "low_confidence_count": 0}
        assert [m["low_confidence"] for m in body["medications"]] == [False, False]
        assert "raw_text_masked" not in body

        prescription = await Prescription.get(id=body["prescription_id"], child_id=child.id)
        assert prescription.hospital_name == "해솔소아청소년과의원"
        assert prescription.symptom_notes == "열이 나요"
        assert prescription.image_storage_key == IMAGE_KEY
        assert "raw_text_masked" not in Prescription._meta.fields_map
        medications = await Medication.filter(prescription_id=prescription.id).order_by("id")
        assert [float(m.dose_per_time or 0) for m in medications] == [4.2, 4.2]
        assert medications[0].ocr_value_snapshot is not None
        assert medications[0].ocr_value_snapshot["name"] == "세토펜현탁액0"
        self.storage["delete_image"].assert_not_called()

    async def test_medium_confidence_is_saved_and_low_medications_are_flagged(self) -> None:
        response, _ = await self.register("review@example.com", ocr_result(0.95, 0.65))

        assert response.status_code == status.HTTP_201_CREATED
        body = response.json()
        assert body["ocr_confidence"]["level"] == "REVIEW"
        assert [m["low_confidence"] for m in body["medications"]] == [False, True]

    async def test_low_confidence_asks_for_retake_and_saves_nothing(self) -> None:
        result = ocr_result(0.95, 0.59)
        with patch(f"{SERVICE}.logger") as logger:
            response, child = await self.register("retake@example.com", result)

        assert retake_message(logger) == "OCR 다시 찍기 (PRESCRIPTION): 신뢰도 낮음 (약 2개, 최저 0.59)"
        logged = str(logger.mock_calls)
        assert result["medications"][1]["name"] not in logged
        assert result["hospital_name"] not in logged and child.name not in logged and IMAGE_KEY not in logged
        assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
        assert response.json()["code"] == "OCR_LOW_CONFIDENCE"
        assert await Prescription.filter(child_id=child.id).count() == 0
        self.storage["delete_image"].assert_called_once_with(IMAGE_KEY)

    async def test_no_medications_asks_for_retake(self) -> None:
        with patch(f"{SERVICE}.logger") as logger:
            response, child = await self.register("empty@example.com", ocr_result())

        assert retake_message(logger) == "OCR 다시 찍기 (PRESCRIPTION): 약 표를 찾지 못함"
        assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
        assert response.json()["code"] == "OCR_LOW_CONFIDENCE"
        assert await Prescription.filter(child_id=child.id).count() == 0

    async def test_ocr_failure_is_502_and_saves_nothing(self) -> None:
        response, child = await self.register("fail@example.com", OcrRequestError("timeout"))

        assert response.status_code == status.HTTP_502_BAD_GATEWAY
        assert response.json() == {"detail": "처방전을 읽지 못했어요. 다시 찍어 주세요."}
        assert await Prescription.filter(child_id=child.id).count() == 0
        self.storage["delete_image"].assert_called_once_with(IMAGE_KEY)

    async def test_non_image_file_is_422_before_ocr(self) -> None:
        headers = await login("type@example.com")
        child = await make_child("type@example.com")
        run_ocr = Mock()
        with patch(f"{SERVICE}.run_ocr", run_ocr):
            response = await upload(headers, child.id, image=b"GIF89a", content_type="image/gif")

        assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
        assert response.json() == {"detail": "jpg, png 사진이나 PDF만 올릴 수 있어요."}
        run_ocr.assert_not_called()
        self.storage["upload_image"].assert_not_called()

    async def test_pdf_is_read_as_jpeg(self) -> None:
        headers = await login("pdf@example.com")
        child = await make_child("pdf@example.com")
        with patch(f"{SERVICE}.run_ocr", return_value=ocr_result(0.95)) as run_ocr:
            response = await upload(headers, child.id, image=make_pdf((595, 842)), content_type="application/pdf")

        assert response.status_code == status.HTTP_201_CREATED
        jpeg = run_ocr.call_args.args[0]
        assert jpeg.startswith(b"\xff\xd8\xff")
        self.storage["upload_image"].assert_called_once_with(child_id=child.id, data=jpeg, content_type="image/jpeg")

    async def test_fake_pdf_is_422_before_ocr(self) -> None:
        headers = await login("fake-pdf@example.com")
        child = await make_child("fake-pdf@example.com")
        with patch(f"{SERVICE}.run_ocr") as run_ocr:
            response = await upload(headers, child.id, image=b"not a pdf", content_type="application/pdf")

        assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
        assert response.json() == {"detail": "jpg, png 사진이나 PDF만 올릴 수 있어요."}
        run_ocr.assert_not_called()
        self.storage["upload_image"].assert_not_called()

    async def test_unreadable_pdf_is_422(self) -> None:
        headers = await login("broken-pdf@example.com")
        child = await make_child("broken-pdf@example.com")
        with patch(f"{SERVICE}.run_ocr") as run_ocr:
            response = await upload(headers, child.id, image=b"%PDF-1.7 garbage", content_type="application/pdf")

        assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
        assert response.json() == {"detail": "PDF를 열지 못했어요. 비밀번호가 없는 PDF인지 확인해 주세요."}
        run_ocr.assert_not_called()
        self.storage["upload_image"].assert_not_called()

    async def test_oversized_pdf_is_rejected_before_conversion(self) -> None:
        headers = await login("large-pdf@example.com")
        child = await make_child("large-pdf@example.com")
        data = b"%PDF-" + bytes(10 * 1024 * 1024 - 4)
        with patch(f"{SERVICE}.first_page_jpeg") as convert, patch(f"{SERVICE}.run_ocr") as run_ocr:
            response = await upload(headers, child.id, image=data, content_type="application/pdf")

        assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
        assert response.json() == {"detail": "10MB 이하 파일만 올릴 수 있어요."}
        convert.assert_not_called()
        run_ocr.assert_not_called()
        self.storage["upload_image"].assert_not_called()

    async def test_other_guardians_child_is_404(self) -> None:
        await login("owner@example.com")
        child = await make_child("owner@example.com")
        stranger = await login("stranger@example.com")

        response = await upload(stranger, child.id)

        assert response.status_code == status.HTTP_404_NOT_FOUND
        assert response.json() == {"detail": "자녀 정보를 찾을 수 없어요."}


class TestRegistrationDiagnosisAndSymptoms(TestCase):
    """처방 올리기의 병명·증상 버튼 (2026-12-21): '잘 모르겠어요'는 병명으로 저장하지 않고, 증상은 버튼 값만 저장한다."""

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

    async def test_unknown_word_and_symptom_buttons(self) -> None:
        headers = await login("dx-buttons@example.com")
        child = await make_child("dx-buttons@example.com")
        with patch(f"{SERVICE}.run_ocr", Mock(return_value=ocr_result(0.95))):
            async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE_URL) as client:
                response = await client.post(
                    "/api/v1/prescriptions",
                    headers=headers,
                    data={
                        "child_id": str(child.id),
                        "source_type": "PILL_BAG",
                        "diagnosis_user_input": "잘 모르겠어요",
                        "symptoms": ["구토", "열", "장염"],
                    },
                    files={"image": ("rx.png", PNG_BYTES, "image/png")},
                )

        assert response.status_code == status.HTTP_201_CREATED, response.text
        body = response.json()
        assert body["diagnosis_user_input"] is None
        assert body["symptoms"] == ["열", "구토"]
        stored = await Prescription.get(id=body["prescription_id"])
        assert stored.diagnosis_user_input is None and stored.symptoms == ["열", "구토"]

    async def test_pdf_with_unknown_diagnosis_and_symptoms_reaches_guide(self) -> None:
        """#226 PDF 올리기와 #227 병명 모름·증상 버튼을 함께: PDF 첫 장으로 읽고, 병명 없이 확정하고, 가이드를 만든다."""
        from app.scripts.seed_prescription import confirm_body_example
        from app.tests.prescription_apis.test_prescription_guide_apis import offline_generate_guide

        headers = await login("pdf-dx@example.com")
        child = await make_child("pdf-dx@example.com")
        with patch(f"{SERVICE}.run_ocr", Mock(return_value=ocr_result(0.95))) as run_ocr:
            async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE_URL) as client:
                response = await client.post(
                    "/api/v1/prescriptions",
                    headers=headers,
                    data={
                        "child_id": str(child.id),
                        "source_type": "PRESCRIPTION",
                        "diagnosis_user_input": "잘 모르겠어요",
                        "symptoms": ["열"],
                    },
                    files={"image": ("rx.pdf", make_pdf((595, 842)), "application/pdf")},
                )
                assert response.status_code == status.HTTP_201_CREATED, response.text
                assert run_ocr.call_args.args[0].startswith(b"\xff\xd8\xff")  # PDF 첫 장을 JPG로 바꿔 읽었다
                body = response.json()
                assert body["diagnosis_user_input"] is None and body["symptoms"] == ["열"]

                p_id = body["prescription_id"]
                meds = await Medication.filter(prescription_id=p_id).order_by("id")
                confirm = confirm_body_example(meds) | {"diagnosis_user_input": None, "diagnosis_codes_checked": False}
                confirmed = await client.put(f"/api/v1/prescriptions/{p_id}/confirm", json=confirm, headers=headers)
                assert confirmed.status_code == status.HTTP_200_OK, confirmed.text

                with patch("app.services.prescriptions.generate_guide", offline_generate_guide):
                    guide = await client.post(f"/api/v1/prescriptions/{p_id}/guide", headers=headers)

        assert guide.status_code == status.HTTP_201_CREATED, guide.text
        content = guide.json()["guide_content"]
        assert content["title"] is None and content["lifeScope"] == "symptom"
        assert content["detail"]["symptoms"] == ["열"]
        stored = await Prescription.get(id=p_id)
        assert stored.diagnosis_user_input is None and stored.diagnosis_codes_checked is False
