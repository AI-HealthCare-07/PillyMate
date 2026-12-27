"""집에서 함께 먹이는 약 — 적기·목록·그만 먹이기·지우기, 함께 먹는 약 확인에 들어가는지 (12/22)."""

from datetime import date, timedelta
from unittest.mock import patch

from starlette import status
from tortoise.contrib.test import TestCase
from tortoise.timezone import now

from app.models.child_consents import ChildConsent, ConsentItem
from app.models.children import Child
from app.models.home_medications import HomeMedication
from app.services import dur_api
from app.services.child_consents import (
    CHILD_CONSENT_REQUIRED_MESSAGE,
    HOME_MEDICATION_CONSENT_REQUIRED_MESSAGE,
    HOME_MEDICATION_GUARDIAN_CONFIRM_MESSAGE,
)
from app.services.home_medications import END_BEFORE_START_MESSAGE, FUTURE_START_MESSAGE, kst_today
from app.services.medication_interactions import check_child_interactions
from app.tests.child_apis.test_child_api import child_payload, login
from app.tests.child_share_apis.test_child_invite_api import link_caregiver
from app.tests.health_record_apis.test_health_record_api import make_ready_child
from app.tests.medication_alarm_apis.test_medication_alarm_api import make_child, send
from app.tests.medication_interaction_apis.test_medication_interaction_api import (
    CHAMP,
    CLARITH,
    DOMPERIDONE,
    QTC,
    SETOPEN,
    fake_fetch,
    rx,
)


def path(child_id: int, hid: int | None = None) -> str:
    return f"/children/{child_id}/home-medications" + (f"/{hid}" if hid else "")


class TestHomeMedicationAPI(TestCase):
    async def test_add_list_end_and_delete(self) -> None:
        owner = await login("home-owner@example.com")
        child_id = await make_ready_child(owner)
        today = kst_today()

        added = await send(
            "POST", path(child_id), json={"name": "  비타민D  드롭스 ", "started_on": "2026-12-01"}, headers=owner
        )
        assert added.status_code == status.HTTP_201_CREATED, added.text
        body = added.json()
        assert (body["name"], body["item_seq"], body["started_on"], body["active"]) == (
            "비타민D 드롭스",
            None,
            "2026-12-01",
            True,
        )
        hid = body["home_medication_id"]
        second = await send(
            "POST",
            path(child_id),
            json={"name": "챔프시럽", "item_seq": CHAMP, "started_on": "2026-12-01"},
            headers=owner,
        )
        assert second.status_code == status.HTTP_201_CREATED

        ended = await send(
            "PATCH", path(child_id, hid), json={"ended_on": (today - timedelta(days=1)).isoformat()}, headers=owner
        )
        assert ended.status_code == status.HTTP_200_OK and ended.json()["active"] is False

        listed = (await send("GET", path(child_id), headers=owner)).json()
        assert [(m["name"], m["active"]) for m in listed] == [("챔프시럽", True), ("비타민D 드롭스", False)]

        assert (await send("DELETE", path(child_id, hid), headers=owner)).status_code == status.HTTP_204_NO_CONTENT
        assert [m["name"] for m in (await send("GET", path(child_id), headers=owner)).json()] == ["챔프시럽"]

    async def test_rejects_bad_input(self) -> None:
        owner = await login("home-bad@example.com")
        child_id = await make_ready_child(owner)
        tomorrow = (kst_today() + timedelta(days=1)).isoformat()

        assert (await send("POST", path(child_id), json={"name": "  "}, headers=owner)).status_code == 422
        assert (
            await send("POST", path(child_id), json={"name": "약", "item_seq": "abc"}, headers=owner)
        ).status_code == 422
        future = await send("POST", path(child_id), json={"name": "약", "started_on": tomorrow}, headers=owner)
        assert (
            future.status_code == 422 and future.json()["detail"] == "사용하기 시작한 날은 오늘이나 그 전이어야 해요."
        )
        hid = (
            await send("POST", path(child_id), json={"name": "약", "started_on": "2026-12-10"}, headers=owner)
        ).json()["home_medication_id"]
        before = await send("PATCH", path(child_id, hid), json={"ended_on": "2026-12-09"}, headers=owner)
        assert before.status_code == 422

    async def test_change_start_keeps_product_and_end(self) -> None:
        owner = await login("home-start@example.com")
        child_id = await make_ready_child(owner)
        today = kst_today()
        med = await HomeMedication.create(
            child_id=child_id, name="챔프시럽", item_seq=CHAMP, started_on=today - timedelta(days=2), ended_on=today
        )

        changed = await send("PATCH", path(child_id, med.id), json={"started_on": today.isoformat()}, headers=owner)
        assert changed.status_code == 200, changed.text
        assert changed.json()["started_on"] == today.isoformat()
        await med.refresh_from_db()
        assert (med.started_on, med.ended_on, med.name, med.item_seq) == (today, today, "챔프시럽", CHAMP)

    async def test_rejects_null_future_and_start_after_end(self) -> None:
        owner = await login("home-start-invalid@example.com")
        child_id = await make_ready_child(owner)
        today = kst_today()
        med = await HomeMedication.create(
            child_id=child_id, name="유산균", started_on=today - timedelta(days=2), ended_on=today - timedelta(days=1)
        )
        url = path(child_id, med.id)

        assert (await send("PATCH", url, json={"started_on": None}, headers=owner)).status_code == 422
        future = await send("PATCH", url, json={"started_on": (today + timedelta(days=1)).isoformat()}, headers=owner)
        assert future.status_code == 422 and future.json()["detail"] == FUTURE_START_MESSAGE
        late = await send("PATCH", url, json={"started_on": today.isoformat()}, headers=owner)
        assert late.status_code == 422 and late.json()["detail"] == END_BEFORE_START_MESSAGE

    async def test_change_both_dates_compares_the_new_values(self) -> None:
        owner = await login("home-dates@example.com")
        child_id = await make_ready_child(owner)
        today = kst_today()
        yesterday = today - timedelta(days=1)
        earlier = (today - timedelta(days=2)).isoformat()
        med = await HomeMedication.create(child_id=child_id, name="유산균", started_on=yesterday, ended_on=today)
        url = path(child_id, med.id)

        dates = {"started_on": today.isoformat(), "ended_on": yesterday.isoformat()}
        invalid = await send("PATCH", url, json=dates, headers=owner)
        assert invalid.status_code == 422 and invalid.json()["detail"] == END_BEFORE_START_MESSAGE
        moved = await send("PATCH", url, json={"started_on": earlier, "ended_on": earlier}, headers=owner)
        assert moved.status_code == 200, moved.text
        assert moved.json()["started_on"] == moved.json()["ended_on"] == earlier
        resumed = await send("PATCH", url, json={"started_on": today.isoformat(), "ended_on": None}, headers=owner)
        assert resumed.status_code == 200, resumed.text
        assert resumed.json()["started_on"] == today.isoformat() and resumed.json()["ended_on"] is None

    async def test_change_start_requires_consent_but_ending_does_not(self) -> None:
        owner = await login("home-start-consent@example.com")
        child_id = await make_child(owner)
        today = kst_today()
        med = await HomeMedication.create(child_id=child_id, name="유산균", started_on=today - timedelta(days=1))
        url = path(child_id, med.id)

        blocked = await send("PATCH", url, json={"started_on": today.isoformat()}, headers=owner)
        assert blocked.status_code == 403 and blocked.json()["detail"] == HOME_MEDICATION_GUARDIAN_CONFIRM_MESSAGE
        assert (await send("PATCH", url, json={"ended_on": today.isoformat()}, headers=owner)).status_code == 200

    async def test_caregiver_can_write_stranger_and_other_child_get_404(self) -> None:
        owner = await login("home-own2@example.com")
        helper = await login("home-helper@example.com")
        stranger = await login("home-stranger@example.com")
        child_id = await make_ready_child(owner)
        other_child = await make_child(stranger)  # 남의 아이 경로
        await link_caregiver(child_id, owner, helper)

        added = await send("POST", path(child_id), json={"name": "유산균"}, headers=helper)
        assert added.status_code == status.HTTP_201_CREATED
        hid = added.json()["home_medication_id"]

        assert (await send("GET", path(child_id), headers=stranger)).status_code == 404
        assert (await send("POST", path(child_id), json={"name": "약"}, headers=stranger)).status_code == 404
        change = {"started_on": kst_today().isoformat()}
        assert (await send("PATCH", path(child_id, hid), json=change, headers=stranger)).status_code == 404
        assert (await send("PATCH", path(other_child, hid), json=change, headers=stranger)).status_code == 404
        # 다른 아이 경로로는 이 약을 지울 수 없다
        assert (await send("DELETE", path(other_child, hid), headers=stranger)).status_code == 404
        assert (await send("DELETE", path(child_id, hid), headers=owner)).status_code == 204

    async def test_withdrawing_health_consent_deletes_and_blocks(self) -> None:
        owner = await login("home-withdraw@example.com")
        child_id = await make_ready_child(owner)
        await send("POST", path(child_id), json={"name": "유산균"}, headers=owner)

        withdrawn = await send("POST", f"/children/{child_id}/consents/health/withdraw", headers=owner)
        assert withdrawn.status_code == status.HTTP_200_OK, withdrawn.text
        assert not await HomeMedication.filter(child_id=child_id).exists()

        blocked = await send("POST", path(child_id), json={"name": "유산균"}, headers=owner)
        assert blocked.status_code == status.HTTP_403_FORBIDDEN
        assert blocked.json()["detail"] == HOME_MEDICATION_CONSENT_REQUIRED_MESSAGE

    async def test_blocked_until_consent_steps_are_done(self) -> None:
        # 처방 올리기·건강기록과 같은 조건: 메일 인증 전인 만 14세 미만, 본인 동의 전인 만 15세는 적지 못한다
        owner = await login("home-consent-steps@example.com")
        young = await make_child(owner)
        blocked = await send("POST", path(young), json={"name": "유산균"}, headers=owner)
        assert blocked.status_code == status.HTTP_403_FORBIDDEN
        assert blocked.json()["detail"] == HOME_MEDICATION_GUARDIAN_CONFIRM_MESSAGE

        today = kst_today()
        fifteen = today.replace(year=today.year - 15, day=min(today.day, 28)).isoformat()
        teen = await send("POST", "/children", json=child_payload(birth_date=fifteen), headers=owner)
        blocked = await send("POST", path(teen.json()["child_id"]), json={"name": "유산균"}, headers=owner)
        assert blocked.status_code == status.HTTP_403_FORBIDDEN
        assert blocked.json()["detail"] == CHILD_CONSENT_REQUIRED_MESSAGE

        # 확인을 마치면 적을 수 있다
        await ChildConsent.filter(child_id=young, item=ConsentItem.GUARDIAN).update(confirmed_at=now())
        added = await send("POST", path(young), json={"name": "유산균"}, headers=owner)
        assert added.status_code == status.HTTP_201_CREATED, added.text


class TestHomeMedicationInInteractions(TestCase):
    async def asyncSetUp(self) -> None:
        await super().asyncSetUp()
        dur_api.clear_cache()
        self.fetch = patch("app.services.medication_interactions.dur_api.fetch_items", side_effect=fake_fetch)
        self.fetch.start()

    async def asyncTearDown(self) -> None:
        self.fetch.stop()
        await super().asyncTearDown()

    async def test_home_medicine_is_checked_against_prescription_and_each_other(self) -> None:
        owner = await login("home-dur@example.com")
        child_id = await make_ready_child(owner)
        today = kst_today()
        await rx(child_id, "소아과", [("클래리시드건조시럽", CLARITH)], start=today)
        for body in (
            {"name": "돔페리돈정", "item_seq": DOMPERIDONE},
            {"name": "세토펜현탁액", "item_seq": SETOPEN},
            {"name": "챔프시럽"},  # 품목 없이 이름만
            {"name": "아무도모르는영양제"},
        ):
            assert (await send("POST", path(child_id), json=body, headers=owner)).status_code == 201
        ended = await send(
            "POST",
            path(child_id),
            json={"name": "돔페리돈정", "item_seq": DOMPERIDONE, "started_on": "2026-11-01"},
            headers=owner,
        )
        await send(
            "PATCH", path(child_id, ended.json()["home_medication_id"]), json={"ended_on": "2026-11-05"}, headers=owner
        )

        with patch("app.services.medication_interactions.config.DUR_COMBINATION_ENABLED", False):
            result = await check_child_interactions(await Child.get(id=child_id), today)

        got = [(x.kind, x.a.name, x.a.source, x.b.name, x.b.source) for x in result.interactions]
        assert got == [
            ("dur_taboo", "클래리시드건조시럽", "prescription", "돔페리돈정", "home"),
            ("same_ingredient", "세토펜현탁액", "home", "챔프시럽", "home"),
        ]
        assert result.interactions[0].reason == QTC
        assert [m.name for m in result.unchecked] == ["아무도모르는영양제"]
        assert result.checked_count == 4  # 그만 먹인 돔페리돈은 넣지 않는다

    async def test_api_response_has_home_source(self) -> None:
        owner = await login("home-dur-api@example.com")
        child_id = await make_ready_child(owner)
        await rx(child_id, "소아과", [("클래리시드건조시럽", CLARITH)], start=date.today())
        await send("POST", path(child_id), json={"name": "돔페리돈정", "item_seq": DOMPERIDONE}, headers=owner)

        body = (await send("GET", f"/children/{child_id}/medication-interactions", headers=owner)).json()
        b = body["interactions"][0]["b"]
        assert (b["source"], b["name"], b["prescription_id"], b["medication_id"]) == ("home", "돔페리돈정", None, None)
        assert b["home_medication_id"] > 0
