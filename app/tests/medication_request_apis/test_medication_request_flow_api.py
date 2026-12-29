"""투약의뢰서 보내기 → 공유 링크 → 교사 투약확인서 → 보호자 결과 확인."""

from datetime import date, datetime, time, timedelta
from unittest.mock import AsyncMock, patch

import pytest
from fastapi import HTTPException
from starlette import status
from tortoise.contrib.test import TestCase

from app.core import config
from app.dtos.medication_request import TeacherResultIn
from app.models.children import Child
from app.models.medication_dose_logs import MedicationDoseLog
from app.models.medication_requests import MedicationRequest, MedicationRequestItem
from app.models.medications import DosageForm, Medication, Route
from app.models.prescriptions import Prescription, PrescriptionStatus
from app.services.medication_request import delete_request, get_by_token, renew_share, submit_result
from app.tests.child_apis.test_child_api import login
from app.tests.child_share_apis.test_child_invite_api import link_caregiver
from app.tests.medication_alarm_apis.test_medication_alarm_api import make_child, send
from app.tests.medication_dose_apis.test_medication_dose_api import TODAY, make_prescription, med_id

SIGN = "data:image/png;base64," + "A" * 64
PUSH = "app.services.push.send_to_guardian"
KST_NOW = "app.services.medication_request._kst_now"


def kst(day: date, hour: int, minute: int = 0):  # type: ignore[no-untyped-def]
    """서버가 보는 '지금'(KST)을 고정한다. 투약일·투약 시간 검사가 테스트 시각에 따라 달라지지 않게."""
    at = datetime.combine(day, time(hour, minute), tzinfo=config.TIMEZONE)
    return patch(KST_NOW, new=lambda: at)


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


async def _ready(value):  # type: ignore[no-untyped-def]
    return value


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
                    json={"name": "서연", "birth_date": "2022-05-05", "gender": "FEMALE", "consent_agreed": True},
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
        # 링크 마감은 투약일 다음 날 23:59:59 (KST) — 화면이 '링크 만료'를 확인 대기와 나눠 보이는 데 쓴다
        assert listed[0]["share_expires_at"] == f"{TODAY + timedelta(days=1)}T23:59:59+09:00"
        assert created["items"][0]["medication_id"] == meds["syrup"]

        detail = await send("GET", f"/medication-requests/{created['request_id']}", headers=headers)
        assert detail.status_code == status.HTTP_200_OK and detail.json()["child_id"] == child_id
        assert "share_token" not in detail.json()

        sibling = int(
            (
                await send(
                    "POST",
                    "/children",
                    json={"name": "서연", "birth_date": "2022-05-05", "gender": "FEMALE", "consent_agreed": True},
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

    async def test_caregiver_cannot_use_any_guardian_endpoint(self) -> None:
        """투약의뢰서는 주보호자만 — 부보호자는 아이를 볼 수 있어도 쓰기·목록·상세·재발급이 모두 404."""
        headers, child_id, meds = await setup()
        created = (
            await send(
                "POST",
                f"/children/{child_id}/medication-requests",
                json=body([item(meds["syrup"], "점심")]),
                headers=headers,
            )
        ).json()
        helper = await login("mr-helper@example.com")
        await link_caregiver(child_id, headers, helper)
        rx = (await Medication.get(id=meds["syrup"])).prescription_id  # type: ignore[attr-defined]
        calls = [
            ("GET", f"/children/{child_id}/medication-requests", None),
            ("POST", f"/children/{child_id}/medication-requests", body([item(meds["bedtime"], "자기 전", "21:00")])),
            ("GET", f"/medication-requests/{created['request_id']}", None),
            ("POST", f"/medication-requests/{created['request_id']}/share", None),
            ("DELETE", f"/medication-requests/{created['request_id']}/share", None),
            ("DELETE", f"/medication-requests/{created['request_id']}", None),
            ("GET", f"/prescriptions/{rx}/medication-request?request_date={TODAY.isoformat()}", None),
        ]
        for method, path, payload in calls:
            response = await send(method, path, json=payload, headers=helper)
            assert response.status_code == status.HTTP_404_NOT_FOUND, (path, response.status_code)
        assert await MedicationRequest.filter(child_id=child_id).count() == 1

    async def test_list_is_by_request_date_and_pages_with_offset(self) -> None:
        headers, child_id, meds = await setup()
        path = f"/children/{child_id}/medication-requests"
        ids = []
        for day, slot in ((TODAY, "점심"), (TODAY + timedelta(days=1), "점심"), (TODAY, "저녁")):
            payload = body([item(meds["syrup"], slot)], request_date=day.isoformat())
            created = await send("POST", path, json=payload, headers=headers)
            assert created.status_code == status.HTTP_201_CREATED, created.text
            ids.append(created.json()["request_id"])
        today_lunch, tomorrow, today_dinner = ids
        # 투약일 최신순, 같은 날은 늦게 만든 것부터
        listed = (await send("GET", path, headers=headers)).json()
        assert [r["request_id"] for r in listed] == [tomorrow, today_dinner, today_lunch]
        first = (await send("GET", f"{path}?limit=2", headers=headers)).json()
        rest = (await send("GET", f"{path}?limit=2&offset=2", headers=headers)).json()
        assert [r["request_id"] for r in first + rest] == [tomorrow, today_dinner, today_lunch]
        same_day = (await send("GET", f"{path}?request_date={TODAY.isoformat()}", headers=headers)).json()
        assert {r["request_id"] for r in same_day} == {today_lunch, today_dinner}
        assert (await send("GET", f"{path}?limit=51", headers=headers)).status_code == 422


# 결과 제출은 투약일 당일부터, 실제 투약 시간은 '지금'보다 늦을 수 없다 → 테스트에서는 투약일 밤으로 고정
@patch(KST_NOW, new=lambda: datetime.combine(TODAY, time(23, 30), tzinfo=config.TIMEZONE))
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
        assert shared.headers["cache-control"] == "no-store"  # 아이 정보가 캐시에 남지 않게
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

    async def test_result_push_goes_to_owner_once_without_medicine(self) -> None:
        headers, created, _ = await self._created()
        helper = await login("mr-push-helper@example.com")
        await link_caregiver(created["child_id"], headers, helper)
        data = {
            "token": created["share_token"],
            "teacher_name": "이선생",
            "teacher_signature": SIGN,
            "items": [result(i["item_id"], "GIVEN") for i in created["items"]],
        }
        with patch(PUSH, new_callable=AsyncMock) as push:
            bad = await send("POST", RESULT, json={**data, "items": []})
            assert bad.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
            push.assert_not_awaited()  # 저장하지 못한 결과는 알리지 않는다
            assert (await send("POST", RESULT, json=data)).status_code == status.HTTP_200_OK
            assert (await send("POST", RESULT, json=data)).status_code == status.HTTP_409_CONFLICT
        push.assert_awaited_once()
        guardian, _title, text = push.await_args.args
        owner = await Child.get(id=created["child_id"]).prefetch_related("guardian")
        assert guardian.id == owner.guardian.id
        assert text == "📋 민준 투약확인서가 도착했어요"
        assert push.await_args.kwargs == {
            "tag": f"request-{created['request_id']}",
            "child_id": created["child_id"],
            "summary": text,
            "view": "daycare",
            "urgent": True,
        }

    async def test_result_is_saved_even_if_push_fails(self) -> None:
        headers, created, _ = await self._created()
        data = {
            "token": created["share_token"],
            "teacher_name": "이선생",
            "teacher_signature": SIGN,
            "items": [result(i["item_id"], "GIVEN") for i in created["items"]],
        }
        with patch(PUSH, AsyncMock(side_effect=RuntimeError("VAPID 없음"))):
            assert (await send("POST", RESULT, json=data)).status_code == status.HTTP_200_OK
        saved = await send("GET", f"/medication-requests/{created['request_id']}", headers=headers)
        assert saved.json()["status"] == "CONFIRMED"

    async def test_versions_change_when_request_changes(self) -> None:
        headers, created, _ = await self._created()
        request_path = f"/medication-requests/{created['request_id']}"

        async def token() -> str:
            return (await send("GET", "/children/versions", headers=headers)).json()[str(created["child_id"])][
                "requests"
            ]

        first = await token()
        assert await token() == first  # 읽기만 하면 그대로
        assert (await send("DELETE", f"{request_path}/share", headers=headers)).status_code < 300
        assert await token() == first  # 공유 중단은 보던 화면을 새로 받게 하지 않는다
        renewed = (await send("POST", f"{request_path}/share", headers=headers)).json()
        data = {
            "token": renewed["share_token"],
            "teacher_name": "이선생",
            "teacher_signature": SIGN,
            "items": [result(i["item_id"], "GIVEN") for i in created["items"]],
        }
        with patch(PUSH, new_callable=AsyncMock):
            assert (await send("POST", RESULT, json=data)).status_code == status.HTTP_200_OK
        assert await token() != first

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


class TestMedicationRequestDeadlines(TestCase):
    """링크 재발급 마감, 투약일 전 결과 제출 막기, 실제 투약 시간 (모두 KST 기준)."""

    async def _created(self, day: date) -> tuple[dict[str, str], dict]:
        headers, child_id, meds = await setup()
        created = (
            await send(
                "POST",
                f"/children/{child_id}/medication-requests",
                json=body([item(meds["syrup"], "점심")], request_date=day.isoformat()),
                headers=headers,
            )
        ).json()
        return headers, created

    async def test_result_is_closed_before_request_date_but_view_is_open(self) -> None:
        tomorrow = TODAY + timedelta(days=1)
        _, created = await self._created(tomorrow)
        token = created["share_token"]
        payload = {
            "token": token,
            "teacher_name": "이선생",
            "teacher_signature": SIGN,
            "items": [result(created["items"][0]["item_id"], "GIVEN")],
        }
        with kst(TODAY, 23, 59):
            assert (await view(token)).status_code == status.HTTP_200_OK  # 미리 보기는 된다
            early = await send("POST", RESULT, json=payload)
        assert early.status_code == status.HTTP_409_CONFLICT
        assert early.json()["detail"].startswith(f"투약일({tomorrow.month}월 {tomorrow.day}일)부터")
        assert (await MedicationRequest.get(id=created["request_id"])).status == "REQUESTED"
        with kst(tomorrow, 13, 0):
            on_day = await send("POST", RESULT, json=payload)
        assert on_day.status_code == status.HTTP_200_OK, on_day.text

    async def test_given_time_cannot_be_later_than_now_on_request_date(self) -> None:
        _, created = await self._created(TODAY)
        item_id = created["items"][0]["item_id"]
        payload = {"token": created["share_token"], "teacher_name": "이선생", "teacher_signature": SIGN}
        with kst(TODAY, 12, 30):
            late = await send("POST", RESULT, json={**payload, "items": [result(item_id, "GIVEN", given_time="12:40")]})
            assert late.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
            assert "투약 시간이 지금보다 늦어요" in late.json()["detail"]
            # 미투약은 시간을 남기지 않으므로 막지 않는다
            ok = await send(
                "POST",
                RESULT,
                json={**payload, "items": [result(item_id, "NOT_GIVEN", given_time="12:40", reason="결석")]},
            )
        assert ok.status_code == status.HTTP_200_OK, ok.text
        saved = ok.json()
        assert saved["items"][0]["given_time"] is None and saved["confirmed_at"]  # 제출 시각은 따로 남는다

    async def test_next_day_submission_keeps_given_time_from_request_date(self) -> None:
        _, created = await self._created(TODAY)
        payload = {
            "token": created["share_token"],
            "teacher_name": "이선생",
            "teacher_signature": SIGN,
            "items": [result(created["items"][0]["item_id"], "GIVEN", given_time="21:00")],
        }
        with kst(TODAY + timedelta(days=1), 9, 0):  # 다음 날 아침에 어제 일을 적는다
            response = await send("POST", RESULT, json=payload)
        assert response.status_code == status.HTTP_200_OK, response.text
        assert response.json()["items"][0]["given_time"] == "21:00"

    async def test_renew_is_closed_after_link_deadline(self) -> None:
        headers, created = await self._created(TODAY)
        path = f"/medication-requests/{created['request_id']}/share"
        with kst(TODAY + timedelta(days=1), 23, 59):
            assert (await send("POST", path, headers=headers)).status_code == status.HTTP_200_OK
        with kst(TODAY + timedelta(days=2), 0, 0):
            closed = await send("POST", path, headers=headers)
        assert closed.status_code == status.HTTP_409_CONFLICT
        assert closed.json()["detail"] == "투약일 다음 날이 지나 새 링크를 만들 수 없어요."

    async def test_renew_is_closed_after_result_and_given_drops_reason(self) -> None:
        headers, created = await self._created(TODAY)
        payload = {
            "token": created["share_token"],
            "teacher_name": "이선생",
            "teacher_signature": SIGN,
            # 먹였음인데 사유가 남아 있어도(부분→완료로 바꾼 경우) 저장하지 않는다
            "items": [result(created["items"][0]["item_id"], "GIVEN", given_time="12:00", reason="남은 사유")],
        }
        with kst(TODAY, 13, 0):
            done = await send("POST", RESULT, json=payload)
            assert done.status_code == status.HTTP_200_OK, done.text
            assert done.json()["items"][0]["result_reason"] is None
            path = f"/medication-requests/{created['request_id']}/share"
            closed = await send("POST", path, headers=headers)
        assert closed.status_code == status.HTTP_409_CONFLICT
        assert "이미 투약확인서를 보내서" in closed.json()["detail"]
        # 기존 링크로는 결과를 계속 볼 수 있다
        assert (await view(created["share_token"])).status_code == status.HTTP_200_OK

    async def test_renew_and_submit_racing_do_not_mix(self) -> None:
        """재발급과 결과 제출이 겹칠 때 — 확인된 의뢰서는 링크가 안 바뀌고, 바뀐 링크 이전 토큰으로는 저장되지 않는다."""
        headers, created = await self._created(TODAY)
        token = created["share_token"]
        payload = {
            "token": token,
            "teacher_name": "이선생",
            "teacher_signature": SIGN,
            "items": [result(created["items"][0]["item_id"], "GIVEN", given_time="12:00")],
        }
        with kst(TODAY, 13, 0):
            # 1) 교사가 링크를 연 뒤(요청 객체를 읽은 뒤) 보호자가 재발급 → 이전 토큰으로 읽은 요청은 저장되지 않는다
            stale = await get_by_token(token)
            renewed = await send("POST", f"/medication-requests/{created['request_id']}/share", headers=headers)
            assert renewed.status_code == status.HTTP_200_OK
            with pytest.raises(HTTPException) as caught:
                await submit_result(stale, TeacherResultIn(**payload))
            assert caught.value.status_code == status.HTTP_404_NOT_FOUND
            assert (await MedicationRequest.get(id=created["request_id"])).status == "REQUESTED"

            # 2) 보호자가 재발급 화면을 연 사이(요청 객체를 읽은 뒤) 교사가 새 링크로 결과를 보냄 → 재발급은 409, 링크는 그대로
            new_token = renewed.json()["share_token"]
            before = await MedicationRequest.get(id=created["request_id"])
            done = await send("POST", RESULT, json={**payload, "token": new_token})
            assert done.status_code == status.HTTP_200_OK, done.text
            with pytest.raises(HTTPException) as caught:
                await renew_share(before)
            assert caught.value.status_code == status.HTTP_409_CONFLICT
        after = await MedicationRequest.get(id=created["request_id"])
        assert after.share_token_hash == before.share_token_hash and after.status == "CONFIRMED"
        assert (await view(new_token)).status_code == status.HTTP_200_OK

    async def test_share_token_opens_nothing_else(self) -> None:
        """투약의뢰서 토큰은 그 의뢰서 보기·결과 보내기에만 — 로그인 토큰이나 부보호자 초대 토큰으로 쓸 수 없다."""
        _, created = await self._created(TODAY)
        token = created["share_token"]
        bearer = {"Authorization": f"Bearer {token}"}
        assert (await send("GET", "/children", headers=bearer)).status_code == status.HTTP_401_UNAUTHORIZED
        assert (await send("GET", f"/medication-requests/{created['request_id']}", headers=bearer)).status_code == 401
        for path in ("/invites/preview", "/invites/accept"):
            response = await send("POST", path, json={"token": token}, headers=bearer)
            assert response.status_code in (401, 404), (path, response.status_code)
        # 형식이 틀리거나 없는 토큰
        assert (await view("short")).status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
        assert (await view("a" * 43)).status_code == status.HTTP_404_NOT_FOUND
        assert (await view(token + "x")).status_code == status.HTTP_404_NOT_FOUND

    async def test_stop_share_blocks_only_the_link_and_keeps_request_and_result(self) -> None:
        headers, created = await self._created(TODAY)
        rid, token = created["request_id"], created["share_token"]
        share = f"/medication-requests/{rid}/share"
        item_id = created["items"][0]["item_id"]
        payload = {
            "teacher_name": "이선생",
            "teacher_signature": SIGN,
            "items": [result(item_id, "GIVEN", given_time="12:00")],
        }
        with kst(TODAY, 13, 0):
            # 다른 보호자는 멈출 수 없다
            other = await login("mr-other@example.com")
            assert (await send("DELETE", share, headers=other)).status_code == status.HTTP_404_NOT_FOUND
            assert (await view(token)).status_code == status.HTTP_200_OK

            # 교사가 링크를 연 뒤 보호자가 공유를 멈춤 → 그 링크로는 보기·저장 모두 안 된다
            stale = await get_by_token(token)
            assert (await send("DELETE", share, headers=headers)).status_code == status.HTTP_204_NO_CONTENT
            assert (
                await send("DELETE", share, headers=headers)
            ).status_code == status.HTTP_204_NO_CONTENT  # 두 번 눌러도 같다
            assert (await view(token)).status_code == status.HTTP_404_NOT_FOUND
            with pytest.raises(HTTPException) as caught:
                await submit_result(stale, TeacherResultIn(token=token, **payload))
            assert caught.value.status_code == status.HTTP_404_NOT_FOUND
            detail = (await send("GET", f"/medication-requests/{rid}", headers=headers)).json()
            assert detail["share_active"] is False and detail["status"] == "REQUESTED" and len(detail["items"]) == 1
            listed = (await send("GET", f"/children/{created['child_id']}/medication-requests", headers=headers)).json()
            assert listed[0]["share_active"] is False and listed[0]["share_expires_at"]

            # 결과를 받기 전·마감 전이면 새 링크를 만들 수 있다
            renewed = await send("POST", share, headers=headers)
            assert renewed.status_code == status.HTTP_200_OK
            new_token = renewed.json()["share_token"]
            done = await send("POST", RESULT, json={**payload, "token": new_token})
            assert done.status_code == status.HTTP_200_OK, done.text

            # 결과를 받은 뒤에도 멈출 수 있고, 결과는 그대로 남는다 (재발급은 409)
            assert (await send("DELETE", share, headers=headers)).status_code == status.HTTP_204_NO_CONTENT
            assert (await view(new_token)).status_code == status.HTTP_404_NOT_FOUND
            assert (await send("POST", share, headers=headers)).status_code == status.HTTP_409_CONFLICT
        kept = (await send("GET", f"/medication-requests/{rid}", headers=headers)).json()
        assert kept["status"] == "CONFIRMED" and kept["teacher_name"] == "이선생" and kept["share_active"] is False
        assert kept["items"][0]["result"] == "GIVEN" and kept["items"][0]["given_time"] == "12:00"

    async def test_delete_removes_request_and_link_and_allows_same_medicine_again(self) -> None:
        headers, created = await self._created(TODAY)
        rid, token = created["request_id"], created["share_token"]
        path = f"/medication-requests/{rid}"
        listing = f"/children/{created['child_id']}/medication-requests"
        medication_id = (await MedicationRequestItem.get(id=created["items"][0]["item_id"])).medication_id  # type: ignore[attr-defined]
        payload = body([item(medication_id, created["items"][0]["slot"])])
        # 지우기 전에는 같은 날·약·때로 또 만들 수 없다
        with kst(TODAY, 9, 0):
            assert (await send("POST", listing, json=payload, headers=headers)).status_code == status.HTTP_409_CONFLICT

        # 다른 보호자는 지울 수 없다
        other = await login("mr-delete-other@example.com")
        assert (await send("DELETE", path, headers=other)).status_code == status.HTTP_404_NOT_FOUND
        assert await MedicationRequest.filter(id=rid).exists()

        assert (await send("DELETE", path, headers=headers)).status_code == status.HTTP_204_NO_CONTENT
        assert not await MedicationRequest.filter(id=rid).exists()
        assert not await MedicationRequestItem.filter(request_id=rid).exists()
        assert (await send("GET", path, headers=headers)).status_code == status.HTTP_404_NOT_FOUND
        assert (await send("DELETE", path, headers=headers)).status_code == status.HTTP_404_NOT_FOUND
        assert (await view(token)).status_code == status.HTTP_404_NOT_FOUND
        assert (await send("GET", listing, headers=headers)).json() == []

        with kst(TODAY, 9, 0):
            again = await send("POST", listing, json=payload, headers=headers)
        assert again.status_code == status.HTTP_201_CREATED, again.text

    async def test_delete_is_closed_after_result(self) -> None:
        """교사 결과를 받은 의뢰서는 지울 수 없다 — 지우기 화면을 연 사이에 결과가 와도 같다."""
        headers, created = await self._created(TODAY)
        rid = created["request_id"]
        before = await MedicationRequest.get(id=rid)
        payload = {
            "token": created["share_token"],
            "teacher_name": "이선생",
            "teacher_signature": SIGN,
            "items": [result(created["items"][0]["item_id"], "GIVEN", given_time="12:00")],
        }
        with kst(TODAY, 13, 0):
            done = await send("POST", RESULT, json=payload)
            assert done.status_code == status.HTTP_200_OK, done.text
        with pytest.raises(HTTPException) as caught:
            await delete_request(before)
        assert caught.value.status_code == status.HTTP_409_CONFLICT
        response = await send("DELETE", f"/medication-requests/{rid}", headers=headers)
        assert response.status_code == status.HTTP_409_CONFLICT
        assert "투약확인서를 보내서" in response.json()["detail"]
        kept = (await send("GET", f"/medication-requests/{rid}", headers=headers)).json()
        assert kept["status"] == "CONFIRMED" and kept["items"][0]["result"] == "GIVEN"

    async def test_renew_after_delete_is_404(self) -> None:
        """링크를 새로 만드는 사이 다른 화면에서 지우면, '이미 확인서를 보냈다'(409)가 아니라 '없음'(404)이다."""
        headers, created = await self._created(TODAY)
        stale = await MedicationRequest.get(id=created["request_id"])
        response = await send("DELETE", f"/medication-requests/{created['request_id']}", headers=headers)
        assert response.status_code == status.HTTP_204_NO_CONTENT
        with kst(TODAY, 13, 0), pytest.raises(HTTPException) as caught:
            await renew_share(stale)
        assert caught.value.status_code == status.HTTP_404_NOT_FOUND
        assert caught.value.detail == "투약의뢰서를 찾을 수 없어요."

    async def test_result_after_delete_is_404(self) -> None:
        """교사가 링크를 연 뒤 보호자가 지우면, 결과 보내기는 서버 오류가 아니라 '링크 없음'이다."""
        headers, created = await self._created(TODAY)
        token = created["share_token"]
        data = TeacherResultIn(
            token=token,
            teacher_name="이선생",
            teacher_signature=SIGN,
            items=[result(created["items"][0]["item_id"], "GIVEN", given_time="12:00")],  # type: ignore[list-item]
        )
        stale = await get_by_token(token)
        items = [i async for i in MedicationRequestItem.filter(request_id=stale.id)]
        response = await send("DELETE", f"/medication-requests/{created['request_id']}", headers=headers)
        assert response.status_code == status.HTTP_204_NO_CONTENT
        # 약 줄까지 읽은 뒤에 지워진 때를 만든다 (저장하는 순간에 의뢰서가 없다)
        with kst(TODAY, 13, 0), patch.object(MedicationRequestItem, "filter", side_effect=[_ready(items)]):
            with pytest.raises(HTTPException) as caught:
                await submit_result(stale, data)
        assert caught.value.status_code == status.HTTP_404_NOT_FOUND
