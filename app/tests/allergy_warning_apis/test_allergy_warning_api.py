"""홈 약 목록의 알레르기 경고 — 가이드와 같은 규칙으로, 지금 쓰는 처방 약과 집 약을 확인한다 (12/24).

식약처 API는 부르지 않는다(이부프로펜·페니실린은 저장소의 성분 표와 허가정보만 본다).
"""

from datetime import date, timedelta

from starlette import status
from tortoise.contrib.test import TestCase

from app.models.children import Child
from app.models.home_medications import HomeMedication
from app.models.medications import Medication
from app.models.prescriptions import PrescriptionStatus
from app.services.allergy_warnings import UNKNOWN_MEDICINE, check_child_allergies
from app.services.guide.generator import allergy_flags
from app.services.guide.service import normalize_medication
from app.tests.child_apis.test_child_api import login
from app.tests.child_share_apis.test_child_invite_api import link_caregiver
from app.tests.medication_alarm_apis.test_medication_alarm_api import make_child, send
from app.tests.medication_interaction_apis.test_medication_interaction_api import BRUFEN, SETOPEN, rx

TODAY = date(2026, 12, 21)


class TestAllergyWarnings(TestCase):
    async def _child(self, email: str, allergies: str | None) -> tuple[dict, int, Child]:
        headers = await login(email)
        child_id = await make_child(headers)
        await Child.filter(id=child_id).update(allergies=allergies)
        return headers, child_id, await Child.get(id=child_id)

    async def test_hit_medicine_has_same_reason_as_guide(self) -> None:
        _, child_id, child = await self._child("allergy-hit@example.com", "이부프로펜")
        p = await rx(child_id, "소아과", [("부루펜시럽", BRUFEN), ("세토펜현탁액", SETOPEN)])
        result = await check_child_allergies(child, TODAY)
        med = await Medication.get(prescription_id=p.id, name="부루펜시럽")
        assert [(w.medication_id, w.source, w.level) for w in result.warnings] == [(med.id, "prescription", "warning")]
        guide_med = normalize_medication({"medication_id": 1, "name": "부루펜시럽"})
        assert result.warnings[0].reason == allergy_flags(["이부프로펜"], [guide_med])[1]
        assert result.checked_count == 2

    async def test_as_needed_and_home_medicines_are_checked(self) -> None:
        _, child_id, child = await self._child("allergy-home@example.com", "이부프로펜")
        p = await rx(child_id, "소아과", [("부루펜시럽", BRUFEN)])
        await Medication.filter(prescription_id=p.id).update(as_needed=True, daily_count=None)
        home = await HomeMedication.create(child_id=child_id, name="부루펜시럽", item_seq=BRUFEN, started_on=TODAY)
        result = await check_child_allergies(child, TODAY)
        assert [w.source for w in result.warnings] == ["prescription", "home"]
        assert result.warnings[1].home_medication_id == home.id
        assert result.warnings[1].medication_id is None

    async def test_only_current_confirmed_medicines(self) -> None:
        _, child_id, child = await self._child("allergy-old@example.com", "이부프로펜")
        await rx(child_id, "끝난 처방", [("부루펜시럽", BRUFEN)], start=TODAY - timedelta(days=5), days=5)
        waiting = await rx(child_id, "확정 전", [("부루펜시럽", BRUFEN)])
        waiting.status = PrescriptionStatus.OCR_DONE
        await waiting.save()
        await HomeMedication.create(
            child_id=child_id,
            name="부루펜시럽",
            item_seq=BRUFEN,
            started_on=TODAY - timedelta(days=3),
            ended_on=TODAY - timedelta(days=1),
        )
        result = await check_child_allergies(child, TODAY)
        assert result.warnings == []
        assert result.checked_count == 0

    async def test_allergy_change_applies_without_new_guide(self) -> None:
        _, child_id, child = await self._child("allergy-change@example.com", None)
        await rx(child_id, "소아과", [("부루펜시럽", BRUFEN)])
        assert (await check_child_allergies(child, TODAY)).warnings == []
        child.allergies = "이부프로펜"
        await child.save()
        assert len((await check_child_allergies(child, TODAY)).warnings) == 1

    async def test_unknown_allergy_and_medicine_are_not_silent(self) -> None:
        _, child_id, child = await self._child("allergy-unknown@example.com", "우유")
        await rx(child_id, "소아과", [("세토펜현탁액", SETOPEN), ("없는약이름", None)])
        result = await check_child_allergies(child, TODAY)
        assert result.unchecked_allergies == ["우유"]
        assert [(w.name, w.level, w.reason) for w in result.warnings] == [("없는약이름", "unchecked", UNKNOWN_MEDICINE)]

    async def test_caregiver_can_read_and_stranger_cannot(self) -> None:
        headers, child_id, _ = await self._child("allergy-owner@example.com", "이부프로펜")
        url = f"/children/{child_id}/allergy-warnings"
        stranger = await login("allergy-stranger@example.com")
        assert (await send("GET", url, headers=headers)).status_code == status.HTTP_200_OK
        assert (await send("GET", url, headers=stranger)).status_code == status.HTTP_404_NOT_FOUND
        caregiver = await login("allergy-caregiver@example.com")
        await link_caregiver(child_id, headers, caregiver)
        assert (await send("GET", url, headers=caregiver)).status_code == status.HTTP_200_OK
