"""집 약 복용 기록과 최근 24시간의 해열 성분 경고. 허가 품목은 drug_permit.csv에서 찾는다."""

import asyncio
from datetime import datetime, timedelta
from unittest.mock import patch

import pytest
from httpx import Response
from tortoise.contrib.test import TestCase, TruncationTestCase

from app.core import config
from app.models.home_medication_dose_logs import HomeMedicationDoseLog
from app.models.home_medications import HomeMedication
from app.models.medication_as_needed_logs import MedicationAsNeededLog
from app.models.medication_dose_logs import MedicationDoseLog
from app.models.medications import DosageForm, Medication, Route
from app.services.antipyretic_ingredients import home_ingredients, prescription_families
from app.tests.child_apis.test_child_api import login
from app.tests.child_apis.test_child_versions_api import changed_areas, versions
from app.tests.child_share_apis.test_child_invite_api import link_caregiver
from app.tests.health_record_apis.test_health_record_api import make_ready_child
from app.tests.home_medication_apis.test_home_medication_api import path
from app.tests.medication_alarm_apis.test_medication_alarm_api import make_child, send
from app.tests.medication_as_needed_apis.test_medication_as_needed_api import give
from app.tests.medication_dose_apis.test_medication_dose_api import TODAY, make_prescription, med_id
from app.tests.medication_interaction_apis.test_medication_interaction_api import BRUFEN, CHAMP, SETOPEN, rx

TYLENOL = "202200525"  # 어린이타이레놀현탁액
MAXIBUPEN = "200608160"  # 맥시부펜시럽
CHAMP_COLD = "202204272"  # 챔프콜드시럽
SUPPOSITORY = "199102142"  # 복합써스펜좌약
PLASTER = "202006761"  # 이부스타플라스타
APAP = "아세트아미노펜"
IBU = "이부프로펜 계열"


def doses(child_id: int) -> str:
    return f"/children/{child_id}/home-medication-doses"


async def add(headers: dict, child_id: int, name: str = "어린이타이레놀현탁액", seq: str | None = TYLENOL) -> int:
    body = {"name": name, "item_seq": seq, "started_on": str(TODAY - timedelta(days=3))}
    with patch("app.apis.v1.home_medication_routers.warm_interactions"):
        response = await send("POST", path(child_id), json=body, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()["home_medication_id"]


async def record(headers: dict, child_id: int, hid: int, **body) -> Response:
    return await send("POST", f"{path(child_id, hid)}/doses", json=body, headers=headers)


async def prepare(email: str):
    owner = await login(email)
    child_id = await make_ready_child(owner)
    prescription = await rx(child_id, "소아과", [("세토펜현탁액", SETOPEN)], start=TODAY)
    mid = await med_id(prescription, "세토펜현탁액")
    await Medication.filter(id=mid).update(as_needed=True, daily_count=None, max_daily_count=4)
    hid = await add(owner, child_id)
    return owner, child_id, prescription.id, mid, hid


def warning(response: Response) -> dict:
    assert response.status_code == 409, response.text
    detail = response.json()["detail"]
    assert detail["code"] == "SAME_INGREDIENT"
    return detail


class TestHomeMedicationDoseAPI(TestCase):
    async def test_prescription_then_home_and_reverse(self) -> None:
        owner, child, pid, mid, hid = await prepare("home-prn@example.com")
        helper = await login("home-prn-helper@example.com")
        await link_caregiver(child, owner, helper)
        first = await give(owner, pid, mid, check_limits=True)
        assert first.status_code == 201
        detail = warning(await record(helper, child, hid))
        assert detail["message"] == ""
        assert detail["confirm_overlap"] == f"n{first.json()['log_id']}"
        assert detail["overlaps"] == [
            {
                "source": "prescription",
                "name": "세토펜현탁액",
                "ingredients": [APAP],
                "taken_at": datetime.fromisoformat(first.json()["taken_at"])
                .astimezone(config.TIMEZONE)
                .isoformat(timespec="seconds"),
                "checked_by_label": "주보호자 김보호",
                "slot": None,
                "dose_date": None,
            }
        ]
        second = await record(helper, child, hid, confirm_overlap=detail["confirm_overlap"])
        assert second.status_code == 201
        assert second.json()["checked_by_label"].startswith("부보호자")
        assert (await send("DELETE", f"/as-needed-doses/{first.json()['log_id']}", headers=owner)).status_code == 204
        reverse = warning(await give(owner, pid, mid, check_limits=True))
        assert reverse["confirm_overlap"] == f"h{second.json()['log_id']}"
        assert reverse["overlaps"][0]["source"] == "home"
        assert reverse["overlaps"][0]["checked_by_label"] == second.json()["checked_by_label"]
        assert "last_log_id" not in reverse

    async def test_ibuprofen_and_dexibuprofen_but_not_acetaminophen_or_plaster(self) -> None:
        owner = await login("home-ibu@example.com")
        child = await make_ready_child(owner)
        prescription = await make_prescription(child)
        mid = await med_id(prescription, "부루펜시럽")
        await Medication.filter(id=mid).update(item_seq=BRUFEN)
        assert (await give(owner, prescription.id, mid, check_limits=True)).status_code == 201
        for name, seq in (("챔프시럽", CHAMP), ("이부스타플라스타", PLASTER), ("우리집비타민영양제", None)):
            hid = await add(owner, child, name, seq)
            assert (await record(owner, child, hid)).status_code == 201
        dex = await add(owner, child, "맥시부펜시럽", MAXIBUPEN)
        detail = warning(await record(owner, child, dex))
        assert [(o["name"], o["ingredients"]) for o in detail["overlaps"]] == [("부루펜시럽", [IBU])]

    async def test_scheduled_combination_and_ignored_checks(self) -> None:
        owner = await login("home-cold@example.com")
        child = await make_ready_child(owner)
        prescription = await rx(child, "소아과", [("챔프콜드시럽", CHAMP_COLD)], start=TODAY - timedelta(days=2))
        mid = await med_id(prescription, "챔프콜드시럽")
        hid = await add(owner, child)
        for days, slot, taken in ((2, "아침", True), (0, "아침", False), (0, "점심", True)):
            item = {"medication_id": mid, "slot": slot, "is_taken": taken}
            body = {"dose_date": str(TODAY - timedelta(days=days)), "items": [item]}
            result = await send("PUT", f"/prescriptions/{prescription.id}/doses", json=body, headers=owner)
            assert result.status_code == 200, result.text
        checked = await MedicationDoseLog.get(medication_id=mid, slot="점심")
        detail = warning(await record(owner, child, hid))
        key = f"d{checked.id}-{int(checked.checked_at.timestamp())}"
        assert detail["confirm_overlap"] == key
        # 취소했다가 다시 체크하면 같은 행이어도 새 기록이라 다시 묻는다
        await MedicationDoseLog.filter(id=checked.id).update(checked_at=checked.checked_at + timedelta(seconds=2))
        again = warning(await record(owner, child, hid, confirm_overlap=key))
        assert again["confirm_overlap"] != key
        await MedicationDoseLog.filter(id=checked.id).update(checked_at=checked.checked_at)
        detail = warning(await record(owner, child, hid))
        assert detail["overlaps"] == [
            {
                "source": "scheduled",
                "name": "챔프콜드시럽",
                "ingredients": [APAP],
                "taken_at": checked.checked_at.astimezone(config.TIMEZONE).isoformat(timespec="seconds"),
                "checked_by_label": "주보호자 김보호",
                "slot": "점심",
                "dose_date": str(TODAY),
            }
        ]

    async def test_boundary_and_newest_first(self) -> None:
        owner, child, _, mid, hid = await prepare("home-boundary@example.com")
        now = datetime.now(tz=config.TIMEZONE)
        since = now - timedelta(hours=24)
        await HomeMedicationDoseLog.create(home_medication_id=hid, taken_at=since - timedelta(seconds=1))
        at = await MedicationAsNeededLog.create(medication_id=mid, taken_at=since)
        after = await HomeMedicationDoseLog.create(home_medication_id=hid, taken_at=since + timedelta(seconds=1))
        with patch("app.services.same_ingredient_warning.datetime") as clock:
            clock.now.return_value = now
            detail = warning(await record(owner, child, hid))
        assert detail["confirm_overlap"] == f"h{after.id}.n{at.id}"
        assert [o["source"] for o in detail["overlaps"]] == ["home", "prescription"]

    async def test_confirmations_are_independent(self) -> None:
        owner, _, pid, mid, _ = await prepare("home-both@example.com")
        await Medication.filter(id=mid).update(max_daily_count=1, usage="4~6시간 간격")
        first = await give(owner, pid, mid, check_limits=True)
        last = first.json()["log_id"]
        token = f"n{last}"
        for confirmed in ({}, {"confirmed_last_log_id": last}, {"confirm_overlap": token}):
            detail = warning(await give(owner, pid, mid, check_limits=True, **confirmed))
            assert "하루 최대 횟수" in detail["message"] and "4~6시간" in detail["message"]
            assert detail["last_log_id"] == last and detail["confirm_overlap"] == token
            assert detail["last_checked_by_label"] == "주보호자 김보호"
        saved = await give(owner, pid, mid, check_limits=True, confirmed_last_log_id=last, confirm_overlap=token)
        assert saved.status_code == 201

    async def test_removed_keys_are_fine_but_new_keys_need_confirmation(self) -> None:
        owner, child, _, _, hid = await prepare("home-keys@example.com")
        first = await record(owner, child, hid)
        old = warning(await record(owner, child, hid))["confirm_overlap"]
        second = await record(owner, child, hid, check_limits=False)
        new = warning(await record(owner, child, hid, confirm_overlap=old))["confirm_overlap"]
        assert set(new.split(".")) == {old, f"h{second.json()['log_id']}"}
        removed = await send("DELETE", f"{doses(child)}/{first.json()['log_id']}", headers=owner)
        assert removed.status_code == 204
        assert (await record(owner, child, hid, confirm_overlap=new)).status_code == 201

    async def test_unknown_reselect_and_delete(self) -> None:
        owner = await login("home-reselect@example.com")
        child = await make_ready_child(owner)
        hid = await add(owner, child, "우리집에서만쓰는약", None)
        url = path(child, hid)
        row = (await send("GET", path(child), headers=owner)).json()[0]
        assert not row["ingredient_known"] and not row["external"]
        for invalid in ({}, {"item_seq": CHAMP}, {"name": None}, {"name": " "}, {"name": "약", "item_seq": "abc"}):
            assert (await send("PATCH", url, json=invalid, headers=owner)).status_code == 422
        yesterday = str(TODAY - timedelta(days=1))
        await send("PATCH", url, json={"ended_on": yesterday}, headers=owner)
        assert (await record(owner, child, hid)).status_code == 422
        await send("PATCH", url, json={"ended_on": str(TODAY)}, headers=owner)
        saved = await record(owner, child, hid)
        assert saved.status_code == 201
        with patch("app.apis.v1.home_medication_routers.warm_interactions") as warm:
            changed = await send("PATCH", url, json={"name": " 챔프시럽 ", "item_seq": CHAMP}, headers=owner)
            warm.assert_called_once_with(child)
        assert changed.json()["ingredient_known"] and changed.json()["ended_on"] == str(TODAY)
        listed = await send("GET", f"{doses(child)}?from={TODAY}&to={TODAY}", headers=owner)
        assert listed.json() == [saved.json() | {"medication_name": "챔프시럽"}]
        assert (await send("GET", f"{doses(child)}?to={yesterday}", headers=owner)).json() == []
        warning(await record(owner, child, hid))
        renamed = await send("PATCH", url, json={"name": "다시적은약"}, headers=owner)
        assert renamed.json()["item_seq"] is None and renamed.json()["ended_on"] == str(TODAY)
        blocked = await send("DELETE", url, headers=owner)
        assert blocked.status_code == 409 and blocked.json()["detail"]["code"] == "HOME_MEDICATION_HAS_DOSES"
        assert (await send("DELETE", f"{doses(child)}/{saved.json()['log_id']}", headers=owner)).status_code == 204
        assert (await send("DELETE", url, headers=owner)).status_code == 204

    async def test_ownership_withdrawal_and_consent(self) -> None:
        owner, child, _, _, hid = await prepare("home-access@example.com")
        stranger = await login("home-other@example.com")
        other = await make_ready_child(stranger)
        log_id = (await record(owner, child, hid)).json()["log_id"]
        assert (await record(stranger, child, hid)).status_code == 404
        assert (await record(stranger, other, hid)).status_code == 404
        assert (await send("GET", doses(child), headers=stranger)).status_code == 404
        assert (await send("DELETE", f"{doses(other)}/{log_id}", headers=stranger)).status_code == 404
        assert await HomeMedicationDoseLog.filter(id=log_id).exists()
        withdrawn = await send("POST", f"/children/{child}/consents/health/withdraw", headers=owner)
        assert withdrawn.status_code == 200
        assert not await HomeMedicationDoseLog.filter(id=log_id).exists()
        assert (await record(owner, child, hid)).status_code == 403

    async def test_unconfirmed_guardian_cannot_record_or_reselect(self) -> None:
        owner = await login("home-unconfirmed@example.com")
        child = await make_child(owner)
        med = await HomeMedication.create(child_id=child, name="집 약", started_on=TODAY)
        assert (await record(owner, child, med.id, check_limits=False)).status_code == 403
        url = path(child, med.id)
        assert (await send("PATCH", url, json={"name": "챔프시럽"}, headers=owner)).status_code == 403
        assert (await send("PATCH", url, json={"ended_on": str(TODAY)}, headers=owner)).status_code == 200

    async def test_only_as_needed_version_changes(self) -> None:
        owner = await login("home-version@example.com")
        child = await make_ready_child(owner)
        hid = await add(owner, child, "우리집영양제", None)
        before = await versions(owner)
        log_id = (await record(owner, child, hid)).json()["log_id"]
        assert await changed_areas(owner, child, before) == {"as_needed"}
        before = await versions(owner)
        await send("DELETE", f"{doses(child)}/{log_id}", headers=owner)
        assert await changed_areas(owner, child, before) == {"as_needed"}

    async def test_unchecked_home_doses_for_antipyretics(self) -> None:
        owner, child, _, mid, hid = await prepare("home-unchecked@example.com")
        vitamin = await add(owner, child, "우리집비타민영양제", None)
        cream = await add(owner, child, "우리집보습크림", None)
        url = f"/children/{child}/unchecked-home-doses"

        async def names(query: str) -> list[str]:
            response = await send("GET", f"{url}?{query}", headers=owner)
            assert response.status_code == 200, response.text
            return response.json()["names"]

        assert await names(f"home_medication_id={hid}") == []
        for target in (vitamin, cream):
            assert (await record(owner, child, target)).status_code == 201
        # 바르는 약은 빼고, 처방 해열제와 집 해열제를 기록할 때 모두 알린다
        assert await names(f"home_medication_id={hid}") == ["우리집비타민영양제"]
        assert await names(f"medication_id={mid}") == ["우리집비타민영양제"]
        # 해열 성분이 없는 약을 기록할 때는 알리지 않는다
        assert await names(f"home_medication_id={vitamin}") == []
        await HomeMedicationDoseLog.filter(home_medication_id=vitamin).update(
            taken_at=datetime.now(tz=config.TIMEZONE) - timedelta(hours=25)
        )
        assert await names(f"medication_id={mid}") == []
        for query in ("", f"medication_id={mid}&home_medication_id={hid}"):
            assert (await send("GET", f"{url}?{query}", headers=owner)).status_code == 422
        stranger = await login("home-unchecked-stranger@example.com")
        assert (await send("GET", f"{url}?medication_id={mid}", headers=stranger)).status_code == 404
        other = await make_ready_child(stranger)
        other_url = f"/children/{other}/unchecked-home-doses?medication_id={mid}"
        assert (await send("GET", other_url, headers=stranger)).status_code == 404


class TestHomeDoseRace(TruncationTestCase):
    async def test_two_guardians_record_different_medicines_at_once(self) -> None:
        owner, child, pid, mid, hid = await prepare("home-race@example.com")
        helper = await login("home-race-helper@example.com")
        await link_caregiver(child, owner, helper)
        written = asyncio.Event()
        create = MedicationAsNeededLog.create

        async def slow_create(**kwargs):
            log = await create(**kwargs)
            written.set()
            await asyncio.sleep(0.5)  # 처방 기록을 커밋하기 전에 부보호자가 집 약을 기록한다.
            return log

        with patch.object(MedicationAsNeededLog, "create", slow_create):
            first = asyncio.create_task(give(owner, pid, mid, check_limits=True))
            await asyncio.wait_for(written.wait(), timeout=5)
            second = await record(helper, child, hid)
            assert (await first).status_code == 201
        assert warning(second)["overlaps"][0]["source"] == "prescription"
        needed = await MedicationAsNeededLog.filter(medication_id=mid).count()
        home = await HomeMedicationDoseLog.filter(home_medication_id=hid).count()
        assert needed + home == 1


def test_permit_ingredients_and_external_forms() -> None:
    for name, seq in (("덱스핀정", "200101683"), ("캐롤에프정", "200703429")):
        # 덱시부프로펜디.씨, 이부프로펜아르기닌
        assert home_ingredients(name, seq).families == {IBU}
    skin = home_ingredients("이부스타플라스타", PLASTER)
    assert skin.external and skin.ingredient_known and not skin.families
    rectal = home_ingredients("복합써스펜좌약", SUPPOSITORY)
    assert rectal.external and rectal.families == {APAP}
    med = Medication(
        name="복합써스펜좌약", item_seq=SUPPOSITORY, route=Route.EXTERNAL, dosage_form=DosageForm.SUPPOSITORY
    )
    assert prescription_families(med) == {APAP}
    med.dosage_form = DosageForm.ETC
    assert not prescription_families(med)
    assert not prescription_families(Medication(name="이부스타플라스타", item_seq=PLASTER))
    for form in (DosageForm.CREAM, DosageForm.OINTMENT, DosageForm.EYE_DROP):
        assert not prescription_families(Medication(name="외용약", item_seq=BRUFEN, dosage_form=form))


def test_fallback_checks_every_ingredient_but_not_unknown_home_names() -> None:
    med = Medication(name="허가목록에없는복합약", ingredient="구아이페네신 + 아세트아미노펜 + 이부프로펜")
    assert prescription_families(med) == {APAP, IBU}
    assert not home_ingredients("허가목록에없는타이레놀제품", None).families


@pytest.mark.parametrize(
    ("name", "families", "external"),
    [
        ("부루펜크림", set(), True),  # 첫 후보가 부루펜정이어도 적은 이름이 바르는 약
        ("부루펜연고", set(), True),
        ("타이레놀좌약", {APAP}, True),
        ("타이레놀", {APAP}, False),
        ("부루펜시럽", {IBU}, False),
    ],
)
def test_typed_name_decides_the_form_when_no_product_was_picked(name: str, families: set, external: bool) -> None:
    found = home_ingredients(name, None)
    assert (found.families, found.external) == (families, external)


def test_ingredient_in_the_printed_name_is_used() -> None:
    med = Medication(
        name="허가목록에없는시럽",
        ocr_value_snapshot={"name": "허가목록에없는시럽", "name_on_prescription": "허가목록에없는시럽(아세트아미노펜)"},
    )
    assert prescription_families(med) == {APAP}
