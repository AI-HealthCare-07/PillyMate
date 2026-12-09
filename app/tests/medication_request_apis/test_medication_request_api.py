"""투약의뢰서 조회 (REQ-MED-005). 확정한 처방 값을 그대로 옮기고, 모르는 값은 null로 둔다."""

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient, Response
from starlette import status
from tortoise.contrib.test import TestCase

from app.main import app
from app.models.children import Child
from app.models.medication_requests import MedicationRequest
from app.models.medications import DosageForm, Medication, Route
from app.models.prescriptions import Prescription, PrescriptionStatus, SourceType
from app.services.medication_request import build_item, dose_text
from app.tests.auth_apis.helpers import BASE_URL
from app.tests.prescription_registration_apis.test_prescription_registration_api import login, make_child

START = dt.date(2026, 12, 8)


def med(**overrides: Any) -> dict[str, Any]:
    """guide_inputs()가 만드는 약 dict 모양 (DB 코드값)."""
    data: dict[str, Any] = {
        "medication_id": 1,
        "name": "뮤코펙트시럽",
        "dose_per_time": 4.0,
        "unit": "mL",
        "daily_count": 3,
        "total_days": 3,
        "as_needed": False,
        "max_daily_count": None,
        "usage": "1일 3회 식후 30분",
        "route": "ORAL",
        "dosage_form": "SYRUP",
    }
    return data | overrides


# ---------------------------------------------------------------- 칸 채우는 규칙 (DB 없이)
@pytest.mark.parametrize(
    ("overrides", "expected"),
    [
        ({}, "4mL"),
        ({"dose_per_time": 0.5, "unit": "포", "dosage_form": "POWDER"}, "0.5포"),
        # 1회 양을 비워 확정한 먹는 약·안약은 짐작하지 않는다
        ({"dose_per_time": None, "unit": None}, None),
        ({"dose_per_time": None, "unit": None, "route": "EXTERNAL", "dosage_form": "EYE_DROP"}, None),
        # 피부에 바르는 약만 '적당량'
        ({"dose_per_time": None, "unit": None, "route": "EXTERNAL", "dosage_form": "CREAM"}, "적당량"),
        ({"dose_per_time": 1.0, "unit": None, "route": "EXTERNAL", "dosage_form": "OINTMENT"}, "적당량"),
    ],
)
def test_dose_text(overrides: dict[str, Any], expected: str | None) -> None:
    item = build_item(med(**overrides), START)
    assert item.dose_text == expected


def test_dose_text_keeps_unit_when_given() -> None:
    assert dose_text(med(dose_per_time=1.0, unit="g"), "크림", "외용") == "1g"


def test_lunch_medicine_is_for_daycare() -> None:
    item = build_item(med(), START)
    assert item.times == ["아침", "점심", "저녁"]
    assert item.at_daycare is True
    assert item.form_label == "물약"
    assert item.end_date == dt.date(2026, 12, 10)


def test_morning_evening_medicine_is_not_for_daycare() -> None:
    item = build_item(med(daily_count=2, usage="1일 2회 아침·저녁 식후"), START)
    assert item.times == ["아침", "저녁"]
    assert item.at_daycare is False


def test_as_needed_medicine_is_left_to_guardian() -> None:
    item = build_item(med(as_needed=True, daily_count=None, max_daily_count=4, usage="열날 때 4~6시간 간격"), START)
    assert item.times == []
    assert item.at_daycare is False
    assert item.max_daily_count == 4


def test_storage_only_from_printed_text() -> None:
    assert build_item(med(usage="1일 3회 식후, 냉장보관"), START).storage == "냉장보관"
    assert build_item(med(storage="실온 보관"), START).storage == "실온 보관"
    assert build_item(med(), START).storage is None
    # 교사에게 가는 의뢰서에 '냉장보관'으로 뜻이 반대로 나가지 않는다 (#127 리뷰)
    assert build_item(med(usage="1일 3회 식후, 냉장보관하지 마세요"), START).storage == "냉장 금지"


def test_unknown_form_and_days_stay_null() -> None:
    item = build_item(med(dosage_form="ETC", name="무슨약", total_days=None), START)
    assert item.form_label is None
    assert item.end_date is None


# ---------------------------------------------------------------- API
async def get(path: str, headers: dict[str, str]) -> Response:
    async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE_URL) as client:
        return await client.get(f"/api/v1{path}", headers=headers)


async def make_confirmed(child: Child, status_: PrescriptionStatus = PrescriptionStatus.CONFIRMED) -> Prescription:
    prescription = await Prescription.create(
        child=child,
        source_type=SourceType.PRESCRIPTION,
        status=status_,
        prescription_date="2026-12-08",
        hospital_name="해솔소아청소년과의원",
        diagnosis_user_input="감기",
        symptom_notes="기침, 콧물",
    )
    await Medication.create(
        prescription=prescription,
        name="뮤코펙트시럽",
        dose_per_time=Decimal("4"),
        unit="mL",
        daily_count=3,
        total_days=3,
        usage="1일 3회 식후 30분",
        route=Route.ORAL,
        dosage_form=DosageForm.SYRUP,
    )
    await Medication.create(
        prescription=prescription,
        name="세토펜현탁액",
        dose_per_time=Decimal("5"),
        unit="mL",
        as_needed=True,
        max_daily_count=4,
        total_days=3,
        usage="열날 때 4시간 간격",
        route=Route.ORAL,
        dosage_form=DosageForm.SYRUP,
    )
    return prescription


class TestMedicationRequestAPI(TestCase):
    async def test_fills_form_from_confirmed_prescription(self) -> None:
        headers = await login("request@example.com")
        child = await make_child("request@example.com")  # 2023-05-12생
        prescription = await make_confirmed(child)
        url = f"/prescriptions/{prescription.id}/medication-request?request_date=2026-12-08"

        first = (await get(url, headers)).json()
        # 반 이름은 아이 정보에 저장하지 않는다. 처음 쓰는 의뢰서는 빈칸
        assert (first["child"]["daycare_name"], first["child"]["daycare_class"]) == (None, None)

        # 지난번에 보낸 의뢰서의 어린이집·반을 미리 채운다
        await MedicationRequest.create(
            child=child,
            request_date=START,
            daycare_name="해님어린이집",
            class_name="햇살반",
            symptom="기침",
            guardian_name="김보호",
            guardian_phone="01012345678",
            guardian_signature="data:image/png;base64,AAAA",
        )
        response = await get(url, headers)

        assert response.status_code == status.HTTP_200_OK
        body = response.json()
        assert body["suggested"] is True
        assert body["child"] == {
            "name": "하윤",
            "age_text": "3세 6개월",
            "daycare_name": "해님어린이집",
            "daycare_class": "햇살반",
        }
        assert body["guardian"]["name"] == "김보호"
        assert body["symptoms"] == "기침, 콧물"
        assert body["period"] == {"start": "2026-12-08", "end": "2026-12-10"}
        syrup, fever = body["medications"]
        assert (syrup["dose_text"], syrup["times"], syrup["at_daycare"]) == ("4mL", ["아침", "점심", "저녁"], True)
        assert (fever["as_needed"], fever["times"], fever["at_daycare"]) == (True, [], False)

    async def test_not_suggested_for_school_age(self) -> None:
        headers = await login("school@example.com")
        child = await make_child("school@example.com")
        child.birth_date = dt.date(2018, 1, 1)
        await child.save()
        prescription = await make_confirmed(child)

        body = (
            await get(f"/prescriptions/{prescription.id}/medication-request?request_date=2026-12-08", headers)
        ).json()

        assert body["suggested"] is False
        assert body["medications"][0]["at_daycare"] is True  # 칸은 그대로 채운다. 버튼만 보이지 않는다

    async def test_unconfirmed_prescription_is_409(self) -> None:
        headers = await login("ocrdone@example.com")
        prescription = await make_confirmed(await make_child("ocrdone@example.com"), PrescriptionStatus.OCR_DONE)

        response = await get(f"/prescriptions/{prescription.id}/medication-request", headers)

        assert response.status_code == status.HTTP_409_CONFLICT

    async def test_guide_done_prescription_is_filled(self) -> None:
        """가이드를 만든 처방(GUIDE_DONE)도 확정한 처방이라 칸을 채운다."""
        headers = await login("guidedone@example.com")
        prescription = await make_confirmed(await make_child("guidedone@example.com"), PrescriptionStatus.GUIDE_DONE)

        response = await get(f"/prescriptions/{prescription.id}/medication-request?request_date=2026-12-08", headers)

        assert response.status_code == status.HTTP_200_OK
        assert response.json()["medications"][0]["dose_text"] == "4mL"

    async def test_other_guardians_prescription_is_404(self) -> None:
        await login("owner@example.com")
        prescription = await make_confirmed(await make_child("owner@example.com"))
        intruder = await login("intruder@example.com")

        response = await get(f"/prescriptions/{prescription.id}/medication-request", intruder)

        assert response.status_code == status.HTTP_404_NOT_FOUND
