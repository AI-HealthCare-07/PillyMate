"""처방 응답(5번 등록·6번 상세·7번 확정)의 질병분류기호별 병명 칸(diagnosis_codes) API 테스트 (테스트용 MySQL DB에서 돈다).

변환 규칙 자체는 app/tests/guide/test_diagnosis_codes_response.py (DB 없음).
"""

from unittest.mock import Mock, patch

from httpx import ASGITransport, AsyncClient
from starlette import status

from app.main import app
from app.models.prescriptions import Prescription, PrescriptionStatus, SourceType
from app.scripts.seed_prescription import confirm_body_example
from app.tests.auth_apis.helpers import BASE_URL
from app.tests.prescription_apis.test_prescription_guide_apis import PrescriptionApiBase
from app.tests.prescription_registration_apis.test_prescription_registration_api import (
    IMAGE_KEY,
    login,
    make_child,
    ocr_result,
    upload,
)

J00 = {
    "code": "J00",
    "easy_name": "감기(급성 비인두염)",
    "official_name": "급성 비인두염[감기]",
    "official_name_code": "J00",
    "known": True,
}
J209 = {
    "code": "J209",
    "easy_name": "급성 기관지염",
    "official_name": "상세불명의 급성 기관지염",
    "official_name_code": "J209",
    "known": True,
}
UNKNOWN = {"code": "J0G9", "easy_name": None, "official_name": None, "official_name_code": None, "known": False}
REGISTRATION = "app.services.prescription_registration"


class TestDiagnosisCodesResponseApi(PrescriptionApiBase):
    async def detail(self, email: str) -> dict:
        headers = await login(email)
        child = await make_child(email)
        prescription = await Prescription.create(
            child=child,
            source_type=SourceType.PRESCRIPTION,
            status=PrescriptionStatus.OCR_DONE,
            diagnosis_extracted="J00,J0G9",
        )
        async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE_URL) as client:
            response = await client.get(f"/api/v1/prescriptions/{prescription.id}", headers=headers)
        assert response.status_code == status.HTTP_200_OK, response.text
        return response.json()

    async def test_detail_has_diagnosis_codes(self) -> None:
        body = await self.detail("codes-detail@example.com")

        assert body["diagnosis_extracted"] == "J00,J0G9"  # 기존 칸은 그대로
        assert body["diagnosis_codes"] == [J00, UNKNOWN]

    async def test_detail_works_without_master_file(self) -> None:
        with patch("app.services.diagnosis_code_names.load_master", return_value={}):
            body = await self.detail("codes-no-master@example.com")

        assert [c["known"] for c in body["diagnosis_codes"]] == [None, None]
        assert [c["official_name"] for c in body["diagnosis_codes"]] == [None, None]
        assert [c["official_name_code"] for c in body["diagnosis_codes"]] == [None, None]

    async def test_confirm_response_has_diagnosis_codes(self) -> None:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            headers, p, meds = await self.prepare(client, "codes-confirm@example.com")  # 시드 처방: J00,J209
            res = await client.put(
                f"/api/v1/prescriptions/{p.id}/confirm", json=confirm_body_example(meds), headers=headers
            )

        assert res.status_code == status.HTTP_200_OK, res.text
        assert res.json()["diagnosis_codes"] == [J00, J209]

    async def test_registration_response_has_diagnosis_codes(self) -> None:
        email = "codes-register@example.com"
        headers = await login(email)
        child = await make_child(email)
        storage = {
            "upload_image": Mock(return_value=IMAGE_KEY),
            "delete_image": Mock(),
            "get_presigned_url": Mock(return_value="https://example.com/rx.png"),
            "run_ocr": Mock(return_value=ocr_result(0.95)),  # OCR 결과 질병분류기호: J00
        }
        patches = [patch(f"{REGISTRATION}.{name}", mock) for name, mock in storage.items()]
        for patcher in patches:
            patcher.start()
        try:
            response = await upload(headers, child.id)
        finally:
            for patcher in patches:
                patcher.stop()

        assert response.status_code == status.HTTP_201_CREATED, response.text
        assert response.json()["diagnosis_codes"] == [J00]
