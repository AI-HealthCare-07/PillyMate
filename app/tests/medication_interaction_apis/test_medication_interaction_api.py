"""지금 함께 먹는 처방끼리 확인 — 같은 성분, 식약처 DUR 병용금기, DUR 효능군 중복 (12/21).

식약처 DUR API는 부르지 않는다. dur_api.fetch_items를 작은 가짜 결과로 바꿔 끼운다.
약 → 허가 품목은 저장소의 허가정보 CSV(drug_permit.csv)로 찾는다.
"""

from datetime import date, timedelta
from unittest.mock import patch

from starlette import status
from tortoise.contrib.test import TestCase

from app.models.medications import Medication
from app.models.prescriptions import Prescription, PrescriptionStatus, SourceType
from app.services import dur_api
from app.services.dur_api import DurItemInfo, TabooRule
from app.services.guide.mfds_drug_info_api import MfdsTemporaryError
from app.services.medication_interactions import check_child_interactions
from app.tests.child_apis.test_child_api import login
from app.tests.child_share_apis.test_child_invite_api import link_caregiver
from app.tests.medication_alarm_apis.test_medication_alarm_api import make_child, send

TODAY = date(2026, 12, 21)
CLARITH = "200008815"  # 클래리시드건조시럽 (클래리트로마이신)
DOMPERIDONE = "198900817"  # 돔페리돈정
SETOPEN = "199800888"  # 세토펜현탁액 (아세트아미노펜)
CHAMP = "201206715"  # 챔프시럽 (아세트아미노펜)
BRUFEN = "198601920"  # 부루펜시럽 (이부프로펜)
QTC = "QTc 연장 효과 증대로 심각한 위험"

FAKE = {
    CLARITH: DurItemInfo(
        CLARITH,
        frozenset({"D000373"}),
        (TabooRule("D000297", "돔페리돈", "", QTC, ""), TabooRule("D000999", "가상성분", "", "가상 사유", "75세 이상")),
        frozenset(),
    ),
    DOMPERIDONE: DurItemInfo(DOMPERIDONE, frozenset({"D000297"}), (), frozenset()),
    SETOPEN: DurItemInfo(SETOPEN, frozenset({"D000147"}), (), frozenset({"해열진통소염제"})),
    CHAMP: DurItemInfo(CHAMP, frozenset({"D000147"}), (), frozenset({"해열진통소염제"})),
    BRUFEN: DurItemInfo(BRUFEN, frozenset({"D000200"}), (), frozenset({"해열진통소염제"})),
}


def fake_fetch(seqs: set[str]) -> dict[str, DurItemInfo]:
    return {s: FAKE.get(s, DurItemInfo(s, frozenset(), (), frozenset())) for s in seqs}


def failing_fetch(seqs: set[str]) -> dict[str, DurItemInfo]:
    raise MfdsTemporaryError("식약처 DUR API에 연결하지 못했어요")


async def rx(
    child_id: int, hospital: str, meds: list[tuple[str, str | None]], start: date = TODAY, days: int = 5
) -> Prescription:
    p = await Prescription.create(
        child_id=child_id,
        source_type=SourceType.PRESCRIPTION,
        status=PrescriptionStatus.CONFIRMED,
        prescription_date=start,
        hospital_name=hospital,
        diagnosis_user_input=f"{hospital} 처방",
    )
    for name, item_seq in meds:
        await Medication.create(prescription=p, name=name, item_seq=item_seq, daily_count=3, total_days=days)
    return p


class TestMedicationInteractions(TestCase):
    async def asyncSetUp(self) -> None:
        await super().asyncSetUp()
        dur_api.clear_cache()
        self.fetch = patch("app.services.medication_interactions.dur_api.fetch_items", side_effect=fake_fetch)
        self.fetch.start()

    async def asyncTearDown(self) -> None:
        self.fetch.stop()
        await super().asyncTearDown()

    async def _child(self, email: str):
        from app.models.children import Child

        headers = await login(email)
        child_id = await make_child(headers)
        return headers, child_id, await Child.get(id=child_id)

    async def test_dur_taboo_between_two_clinics(self) -> None:
        _, child_id, child = await self._child("dur-taboo@example.com")
        await rx(child_id, "소아과", [("클래리시드건조시럽", CLARITH)])
        await rx(child_id, "이비인후과", [("돔페리돈정", DOMPERIDONE)])

        with patch("app.services.medication_interactions.config.DUR_COMBINATION_ENABLED", False):
            result = await check_child_interactions(child, TODAY)

        assert result.dur_checked is True
        assert [(x.kind, x.a.name, x.b.name, x.reason, x.condition) for x in result.interactions] == [
            ("dur_taboo", "클래리시드건조시럽", "돔페리돈정", QTC, None)
        ]
        assert result.interactions[0].a.hospital_name == "소아과"

    async def test_same_ingredient_and_efficacy_duplicate(self) -> None:
        _, child_id, child = await self._child("dur-dup@example.com")
        await rx(child_id, "소아과", [("세토펜현탁액", SETOPEN)])
        await rx(child_id, "이비인후과", [("챔프시럽", CHAMP), ("부루펜시럽", BRUFEN)])

        result = await check_child_interactions(child, TODAY)

        got = [(x.kind, x.a.name, x.b.name, x.ingredients, x.effect_name) for x in result.interactions]
        # 같은 성분이면 효능군 중복은 따로 알리지 않는다. 같은 처방 안(챔프+부루펜)은 비교하지 않는다
        assert got == [
            ("same_ingredient", "세토펜현탁액", "챔프시럽", ["아세트아미노펜"], None),
            ("efficacy_duplicate", "세토펜현탁액", "부루펜시럽", [], "해열진통소염제"),
        ]

    async def test_same_prescription_and_finished_course_are_not_compared(self) -> None:
        _, child_id, child = await self._child("dur-scope@example.com")
        await rx(child_id, "소아과", [("클래리시드건조시럽", CLARITH), ("돔페리돈정", DOMPERIDONE)])
        await rx(child_id, "지난 처방", [("돔페리돈정", DOMPERIDONE)], start=TODAY - timedelta(days=10), days=3)

        with patch("app.services.medication_interactions.dur_api.fetch_items") as fetch:
            result = await check_child_interactions(child, TODAY)
        fetch.assert_not_called()

        assert result.interactions == []
        assert result.checked_count == 2  # 기간이 끝난 처방은 넣지 않는다

    async def test_dur_failure_keeps_same_ingredient_result(self) -> None:
        _, child_id, child = await self._child("dur-fail@example.com")
        await rx(child_id, "소아과", [("세토펜현탁액", SETOPEN)])
        await rx(child_id, "이비인후과", [("챔프시럽", CHAMP)])

        with patch("app.services.medication_interactions.dur_api.fetch_items", side_effect=failing_fetch):
            result = await check_child_interactions(child, TODAY)

        assert result.dur_checked is False
        assert [x.kind for x in result.interactions] == ["same_ingredient"]

    async def test_unknown_medicine_is_reported_as_unchecked(self) -> None:
        _, child_id, child = await self._child("dur-unknown@example.com")
        await rx(child_id, "소아과", [("세토펜현탁액", SETOPEN)])
        await rx(child_id, "한의원", [("아무도모르는약물", None)])

        result = await check_child_interactions(child, TODAY)

        assert [m.name for m in result.unchecked] == ["아무도모르는약물"]
        assert result.checked_count == 1

    async def test_unknown_medicine_is_not_reported_without_other_prescription(self) -> None:
        _, child_id, child = await self._child("dur-unknown-one@example.com")
        await rx(child_id, "소아과", [("세토펜현탁액", SETOPEN), ("아무도모르는약물", None)])

        result = await check_child_interactions(child, TODAY)

        assert result.unchecked == []  # 처방이 하나뿐이면 비교할 약이 없다

    async def test_api_owner_and_caregiver_can_read_stranger_gets_404(self) -> None:
        owner, child_id, _ = await self._child("dur-owner@example.com")
        helper = await login("dur-helper@example.com")
        stranger = await login("dur-stranger@example.com")
        await rx(child_id, "소아과", [("클래리시드건조시럽", CLARITH)], start=date.today())
        await rx(child_id, "이비인후과", [("돔페리돈정", DOMPERIDONE)], start=date.today())
        await link_caregiver(child_id, owner, helper)

        for headers in (owner, helper):
            response = await send("GET", f"/children/{child_id}/medication-interactions", headers=headers)
            assert response.status_code == status.HTTP_200_OK
            assert [x["kind"] for x in response.json()["interactions"]] == ["dur_taboo"]
        response = await send("GET", f"/children/{child_id}/medication-interactions", headers=stranger)
        assert response.status_code == status.HTTP_404_NOT_FOUND
