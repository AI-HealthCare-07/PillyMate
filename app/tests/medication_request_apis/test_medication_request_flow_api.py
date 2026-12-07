"""투약의뢰서 보내기 → 공유 링크 → 교사 투약확인서 → 보호자 결과 확인."""

from datetime import datetime, timedelta

from starlette import status
from tortoise.contrib.test import TestCase

from app.core import config
from app.models.medication_dose_logs import MedicationDoseLog
from app.models.medication_requests import MedicationRequest, MedicationRequestItem
from app.models.medications import DosageForm, Medication, Route
from app.models.prescriptions import Prescription, PrescriptionStatus
from app.tests.child_apis.test_child_api import login
from app.tests.medication_alarm_apis.test_medication_alarm_api import make_child, send
from app.tests.medication_dose_apis.test_medication_dose_api import TODAY, make_prescription, med_id

SIGN = "data:image/png;base64," + "A" * 64


def body(items: list[dict], **over: object) -> dict:
    data = {
        "request_date": TODAY.isoformat(),
        "daycare_name": "햇살어린이집",
        "class_name": "새싹반",
        "symptom": "콧물이 있어요",
        "allergy": "계란",
        "note": None,
        "guardian_name": "김보호",
        "guardian_phone": "010-1234-5678",
        "guardian_signature": SIGN,
        "items": items,
    }
    data.update(over)
    return data


def item(medication_id: int, slot: str, at: str = "12:30") -> dict:
    return {"medication_id": medication_id, "slot": slot, "request_time": at}


VIEW = "/shared/medication-requests/view"
RESULT = "/shared/medication-requests/result"


async def view(token: str):  # type: ignore[no-untyped-def]
    """교사 화면: 토큰은 URL이 아니라 본문으로 보낸다."""
    return await send("POST", VIEW, json={"token": token})


def result(item_id: int, value: str, **over: object) -> dict:
    data = {"item_id": item_id, "result": value, "given_time": "12:40", "given_amount": "4mL", "reason": None}
    data.update(over)
    return data


async def setup(email: str = "mr@example.com") -> tuple[dict[str, str], int, dict[str, int]]:
    headers = await login(email)
    child_id = await make_child(headers)
    prescription = await make_prescription(child_id)
    syrup = await med_id(prescription, "세토펜현탁액")
    await Medication.filter(id=syrup).update(route=Route.ORAL, dosage_form=DosageForm.SYRUP)
    meds = {
        "syrup": syrup,  # 하루 3번 (아침·점심·저녁), 4mL
        "bedtime": await med_id(prescription, "코대원시럽"),  # 자기 전, 3일
        "as_needed": await med_id(prescription, "부루펜시럽"),  # 필요시
        "prescription": prescription.id,
    }
    return headers, child_id, meds


class TestMedicationRequestCreate(TestCase):
    async def test_create_takes_medicine_facts_from_prescription(self) -> None:
        headers, child_id, meds = await setup()
        await Medication.filter(id=meds["syrup"]).update(usage="식후 30분, 냉장보관")
        response = await send(
            "POST",
            f"/children/{child_id}/medication-requests",
            json=body([item(meds["syrup"], "점심"), item(meds["bedtime"], "자기 전", "21:00")]),
            headers=headers,
        )
        assert response.status_code == status.HTTP_201_CREATED, response.text
        data = response.json()
        assert data["status"] == "REQUESTED" and data["child_name"] == "민준"
        assert len(data["share_token"]) >= 40 and data["share_expires_at"]
        assert data["guardian_phone"] == "01012345678"
        syrup, bedtime = data["items"]
        assert (
            syrup["medication_name"] == "세토펜현탁액" and syrup["slot"] == "점심" and syrup["request_time"] == "12:30"
        )
        # 약 종류·1회 양·보관은 칸 채우기(GET .../medication-request)와 같은 규칙
        assert syrup["dose_text"] == "4mL"
        assert syrup["dosage_kind"] == "물약"
        assert syrup["method_text"] == "먹는 약 · 식후 30분, 냉장보관"
        assert syrup["storage_text"] == "냉장보관"  # 용법에 인쇄된 보관만
        # 처방에 제형·경로가 없고 인쇄된 보관도 없으면 비워 둔다 (확인 필요)
        assert bedtime["dosage_kind"] is None and bedtime["storage_text"] is None
        assert bedtime["method_text"] == "자기 전"
        # 토큰은 해시만 저장한다
        saved = await MedicationRequest.get(id=data["request_id"])
        assert saved.share_token_hash and saved.share_token_hash != data["share_token"]
        # 의뢰서를 만들어도 복약 기록은 바뀌지 않는다
        assert await MedicationDoseLog.all().count() == 0

    async def test_guide_done_prescription_can_be_requested(self) -> None:
        headers, child_id, meds = await setup()
        await Prescription.filter(id=meds["prescription"]).update(status=PrescriptionStatus.GUIDE_DONE)
        filled = await send(
            "GET", f"/prescriptions/{meds['prescription']}/medication-request?request_date={TODAY}", headers=headers
        )
        assert filled.status_code == status.HTTP_200_OK, filled.text
        created = await send(
            "POST",
            f"/children/{child_id}/medication-requests",
            json=body([item(meds["syrup"], "점심")]),
            headers=headers,
        )
        assert created.status_code == status.HTTP_201_CREATED, created.text

    async def test_rejects_as_needed_wrong_slot_and_out_of_course(self) -> None:
        headers, child_id, meds = await setup()
        path = f"/children/{child_id}/medication-requests"
        cases = [
            ([item(meds["as_needed"], "아침")], {}, "정해진 먹는 때가 없는 약"),
            ([item(meds["bedtime"], "아침")], {}, "이 약을 먹이는 때가 아니에요"),
            (
                [item(meds["syrup"], "점심")],
                {"request_date": (TODAY + timedelta(days=10)).isoformat()},
                "복용 기간이 아닌 날",
            ),
            ([item(meds["syrup"], "점심")], {"request_date": (TODAY - timedelta(days=1)).isoformat()}, "지난 날짜"),
            ([], {}, "맡길 약을 1개 이상"),
            ([item(meds["syrup"], "점심"), item(meds["syrup"], "점심")], {}, "두 번"),
            ([item(meds["syrup"], "점심")], {"guardian_phone": "02-123-4567"}, "휴대전화"),
            ([item(meds["syrup"], "점심")], {"guardian_signature": "x" * 40}, "서명"),
        ]
        for items, over, message in cases:
            response = await send("POST", path, json=body(items, **over), headers=headers)
            assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT, (message, response.text)
            assert message in response.json()["detail"], response.text
        blank = await send("POST", path, json=body([item(meds["syrup"], "점심")], symptom="  "), headers=headers)
        assert blank.status_code == status.HTTP_400_BAD_REQUEST
        assert await MedicationRequest.all().count() == 0

    async def test_rejects_dose_already_given(self) -> None:
        headers, child_id, meds = await setup()
        await MedicationDoseLog.create(medication_id=meds["syrup"], dose_date=TODAY, slot="아침", is_taken=True)
        response = await send(
            "POST",
            f"/children/{child_id}/medication-requests",
            json=body([item(meds["syrup"], "아침")]),
            headers=headers,
        )
        assert response.status_code == status.HTTP_409_CONFLICT
        assert "이미 먹였다고" in response.json()["detail"]
        # '안 먹임'으로 남긴 칸은 맡길 수 있다
        await MedicationDoseLog.filter(medication_id=meds["syrup"]).update(is_taken=False)
        ok = await send(
            "POST",
            f"/children/{child_id}/medication-requests",
            json=body([item(meds["syrup"], "아침")]),
            headers=headers,
        )
        assert ok.status_code == status.HTTP_201_CREATED

    async def test_rejects_unconfirmed_prescription_and_other_childs_medicine(self) -> None:
        headers, child_id, meds = await setup()
        draft = await make_prescription(child_id, PrescriptionStatus.OCR_DONE)
        draft_med = await med_id(draft, "세토펜현탁액")
        response = await send(
            "POST", f"/children/{child_id}/medication-requests", json=body([item(draft_med, "점심")]), headers=headers
        )
        assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
        assert "확정하지 않은" in response.json()["detail"]

        sibling = int(
            (
                await send(
                    "POST",
                    "/children",
                    json={"name": "서연", "birth_date": "2022-05-05", "consent_agreed": True},
                    headers=headers,
                )
            ).json()["child_id"]
        )
        response = await send(
            "POST",
            f"/children/{sibling}/medication-requests",
            json=body([item(meds["syrup"], "점심")]),
            headers=headers,
        )
        assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
        assert "이 아이의 처방에 없는 약" in response.json()["detail"]

    async def test_rejects_medicine_without_dose_or_method(self) -> None:
        headers, child_id, meds = await setup()
        path = f"/children/{child_id}/medication-requests"
        await Medication.filter(id=meds["syrup"]).update(dose_per_time=None)
        response = await send("POST", path, json=body([item(meds["syrup"], "점심")]), headers=headers)
        assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
        assert response.json()["detail"] == "1회 용량이 처방에 없어 의뢰서에 넣을 수 없어요: 세토펜현탁액"

        await Medication.filter(id=meds["syrup"]).update(dose_per_time=4, route=None, usage="")
        response = await send("POST", path, json=body([item(meds["syrup"], "점심")]), headers=headers)
        assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
        assert response.json()["detail"] == "투약 방법이 처방에 없어 의뢰서에 넣을 수 없어요: 세토펜현탁액"
        assert await MedicationRequest.all().count() == 0

    async def test_rejects_same_medicine_and_slot_already_requested(self) -> None:
        headers, child_id, meds = await setup()
        path = f"/children/{child_id}/medication-requests"
        first = await send("POST", path, json=body([item(meds["syrup"], "점심")]), headers=headers)
        assert first.status_code == status.HTTP_201_CREATED

        again = await send(
            "POST", path, json=body([item(meds["syrup"], "저녁"), item(meds["syrup"], "점심")]), headers=headers
        )
        assert again.status_code == status.HTTP_409_CONFLICT
        assert (
            again.json()["detail"] == "이미 보낸 투약의뢰서에 같은 날 같은 때로 들어 있는 약이에요: 세토펜현탁액 점심"
        )
        assert await MedicationRequest.all().count() == 1  # 막힌 요청은 아무것도 남기지 않는다

        other_slot = await send("POST", path, json=body([item(meds["syrup"], "저녁")]), headers=headers)
        assert other_slot.status_code == status.HTTP_201_CREATED
        next_day = await send(
            "POST",
            path,
            json=body([item(meds["syrup"], "점심")], request_date=(TODAY + timedelta(days=1)).isoformat()),
            headers=headers,
        )
        assert next_day.status_code == status.HTTP_201_CREATED


class TestMedicationRequestGuardian(TestCase):
    async def test_list_detail_ownership_and_child_separation(self) -> None:
        headers, child_id, meds = await setup()
        created = (
            await send(
                "POST",
                f"/children/{child_id}/medication-requests",
                json=body([item(meds["syrup"], "점심")]),
                headers=headers,
            )
        ).json()
        listed = (await send("GET", f"/children/{child_id}/medication-requests", headers=headers)).json()
        assert [r["request_id"] for r in listed] == [created["request_id"]]
        assert listed[0]["slots"] == ["점심"] and listed[0]["item_count"] == 1 and listed[0]["results"] is None

        detail = await send("GET", f"/medication-requests/{created['request_id']}", headers=headers)
        assert detail.status_code == status.HTTP_200_OK and detail.json()["child_id"] == child_id
        assert "share_token" not in detail.json()

        sibling = int(
            (
                await send(
                    "POST",
                    "/children",
                    json={"name": "서연", "birth_date": "2022-05-05", "consent_agreed": True},
                    headers=headers,
                )
            ).json()["child_id"]
        )
        assert (await send("GET", f"/children/{sibling}/medication-requests", headers=headers)).json() == []

        other = await login("other-mr@example.com")
        assert (await send("GET", f"/medication-requests/{created['request_id']}", headers=other)).status_code == 404
        assert (await send("GET", f"/children/{child_id}/medication-requests", headers=other)).status_code == 404
        assert (
            await send("POST", f"/medication-requests/{created['request_id']}/share", headers=other)
        ).status_code == 404
        assert (await send("GET", f"/children/{child_id}/medication-requests")).status_code == 401

    async def test_child_delete_removes_requests_and_prescription_delete_keeps_snapshot(self) -> None:
        headers, child_id, meds = await setup()
        created = (
            await send(
                "POST",
                f"/children/{child_id}/medication-requests",
                json=body([item(meds["syrup"], "점심")]),
                headers=headers,
            )
        ).json()
        assert (await send("DELETE", f"/prescriptions/{meds['prescription']}", headers=headers)).status_code == 204
        detail = (await send("GET", f"/medication-requests/{created['request_id']}", headers=headers)).json()
        assert detail["items"][0]["medication_name"] == "세토펜현탁액"
        assert (await MedicationRequestItem.get(request_id=created["request_id"])).medication_id is None  # type: ignore[attr-defined]

        assert (await send("DELETE", f"/children/{child_id}", headers=headers)).status_code == 204
        assert await MedicationRequest.all().count() == 0
        assert await MedicationRequestItem.all().count() == 0


class TestMedicationRequestShared(TestCase):
    async def _created(self) -> tuple[dict[str, str], dict, dict[str, int]]:
        headers, child_id, meds = await setup()
        created = (
            await send(
                "POST",
                f"/children/{child_id}/medication-requests",
                json=body(
                    [
                        item(meds["syrup"], "점심"),
                        item(meds["syrup"], "저녁", "18:30"),
                        item(meds["bedtime"], "자기 전", "21:00"),
                    ]
                ),
                headers=headers,
            )
        ).json()
        return headers, created, meds

    async def test_teacher_sees_request_only_with_limited_fields(self) -> None:
        _, created, _ = await self._created()
        shared = await view(created["share_token"])
        assert shared.status_code == status.HTTP_200_OK
        data = shared.json()
        assert data["child_name"] == "민준" and len(data["items"]) == 3
        for hidden in ("child_id", "share_token", "birth_date", "weight_kg", "diagnosis_user_input"):
            assert hidden not in data
        assert (await view("x" * 43)).status_code == 404
        assert (await view("short")).status_code == 422
        assert (await send("POST", VIEW, json={})).status_code == 400  # 토큰 빠짐

    async def test_token_is_not_accepted_in_the_url(self) -> None:
        """예전 주소(/shared/medication-requests/{token})로는 열리지 않는다 — 토큰이 접속 기록에 남지 않게."""
        _, created, _ = await self._created()
        token = created["share_token"]
        assert (await send("GET", f"/shared/medication-requests/{token}")).status_code in (404, 405)
        assert (await send("POST", f"/shared/medication-requests/{token}/result", json={})).status_code in (404, 405)

    async def test_teacher_result_rules_once_only_and_no_dose_log_change(self) -> None:
        headers, created, _ = await self._created()
        token = created["share_token"]
        lunch, dinner, bedtime = (i["item_id"] for i in created["items"])
        path = RESULT
        base = {"token": token, "teacher_name": "이선생", "teacher_signature": SIGN, "teacher_note": "잘 먹었어요"}

        bad_cases = [
            ([result(lunch, "GIVEN"), result(dinner, "GIVEN")], "하나씩"),  # 빠진 약
            (
                [result(lunch, "GIVEN", given_time=None), result(dinner, "GIVEN"), result(bedtime, "GIVEN")],
                "시간과 용량",
            ),
            ([result(lunch, "GIVEN"), result(dinner, "NOT_GIVEN"), result(bedtime, "GIVEN")], "미투약 사유"),
            ([result(lunch, "PARTIAL"), result(dinner, "GIVEN"), result(bedtime, "GIVEN")], "일부 투약 사유"),
        ]
        for items, message in bad_cases:
            response = await send("POST", path, json={**base, "items": items})
            assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT, response.text
            assert message in response.json()["detail"]

        good = [
            result(lunch, "GIVEN"),
            result(dinner, "PARTIAL", given_amount="2mL", reason="절반쯤 뱉었어요"),
            result(bedtime, "NOT_GIVEN", given_time="21:00", given_amount="3mL", reason="일찍 하원했어요"),
        ]
        response = await send("POST", path, json={**base, "items": good})
        assert response.status_code == status.HTTP_200_OK, response.text
        data = response.json()
        assert data["status"] == "CONFIRMED" and data["teacher_name"] == "이선생" and data["confirmed_at"]
        by_id = {i["item_id"]: i for i in data["items"]}
        assert by_id[lunch]["result"] == "GIVEN" and by_id[lunch]["given_time"] == "12:40"
        assert by_id[dinner]["result"] == "PARTIAL" and by_id[dinner]["given_amount"] == "2mL"
        # 미투약은 시간·용량을 남기지 않는다
        assert by_id[bedtime]["given_time"] is None and by_id[bedtime]["given_amount"] is None

        again = await send("POST", path, json={**base, "items": good})
        assert again.status_code == status.HTTP_409_CONFLICT
        assert await MedicationDoseLog.all().count() == 0

        summary = (await send("GET", f"/children/{created['child_id']}/medication-requests", headers=headers)).json()[0]
        assert summary["status"] == "CONFIRMED"
        assert summary["results"] == {"given": 1, "partial": 1, "not_given": 1}

    async def test_renewed_link_replaces_old_and_expired_link_is_gone(self) -> None:
        headers, created, _ = await self._created()
        old = created["share_token"]
        renewed = await send("POST", f"/medication-requests/{created['request_id']}/share", headers=headers)
        assert renewed.status_code == status.HTTP_200_OK
        new = renewed.json()["share_token"]
        assert new != old
        assert (await view(old)).status_code == 404
        assert (await view(new)).status_code == 200

        await MedicationRequest.filter(id=created["request_id"]).update(
            share_expires_at=datetime.now(tz=config.TIMEZONE) - timedelta(minutes=1)
        )
        expired = await view(new)
        assert expired.status_code == status.HTTP_410_GONE
        assert "기간이 지났어요" in expired.json()["detail"]
        late = await send(
            "POST", RESULT, json={"token": new, "teacher_name": "이선생", "teacher_signature": SIGN, "items": []}
        )
        assert late.status_code == status.HTTP_410_GONE
