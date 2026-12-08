"""같은 보호자의 아이 중복 등록 방지 (이름 + 생년월일, 테스트용 MySQL DB 'test').

- 등록: 같은 이름(공백·영문 대소문자 무시)과 생년월일인 아이가 있으면 409, 아이가 늘지 않는다.
- 체중·성별·알레르기는 보지 않는다. 다른 보호자의 아이와는 겹쳐도 된다.
- 편집: 이름·생년월일을 다른 아이와 같게 바꾸면 409이고 값은 그대로. 자기 자신과는 비교하지 않는다.
- 이미 있는 중복(이 기능 전에 등록)은 그대로 두고, 체중·알레르기 같은 수정은 허용한다.
"""

from starlette import status
from tortoise.contrib.test import TestCase
from tortoise.timezone import now

from app.models.children import Child
from app.models.guardians import Guardian
from app.services.child_consents import record_guardian_consents
from app.tests.auth_apis.helpers import post
from app.tests.child_apis.test_child_api import child_payload, login, send

DUPLICATE = {"detail": "이미 등록된 아이가 있어요."}


class TestChildDuplicate(TestCase):
    async def test_same_name_and_birth_is_rejected(self) -> None:
        mine = await login("dup@example.com")
        first = await post("/children", json=child_payload(), headers=mine)
        # 체중·성별·알레르기가 달라도, 이름 공백만 달라도 같은 아이
        again = await post(
            "/children",
            json=child_payload(name=" 민 준 ", weight_kg=20, gender="MALE", allergies="우유"),
            headers=mine,
        )

        assert first.status_code == status.HTTP_201_CREATED
        assert again.status_code == status.HTTP_409_CONFLICT
        assert again.json() == DUPLICATE
        assert await Child.filter(guardian__email="dup@example.com").count() == 1

    async def test_english_name_ignores_case(self) -> None:
        mine = await login("case@example.com")
        await post("/children", json=child_payload(name="Liam"), headers=mine)
        again = await post("/children", json=child_payload(name="liam"), headers=mine)

        assert again.status_code == status.HTTP_409_CONFLICT

    async def test_name_or_birth_alone_and_other_guardian_are_allowed(self) -> None:
        mine = await login("allowed@example.com")
        other = await login("allowed-other@example.com")
        await post("/children", json=child_payload(), headers=mine)
        same_name = await post("/children", json=child_payload(birth_date="2022-05-01"), headers=mine)
        same_birth = await post("/children", json=child_payload(name="서아"), headers=mine)
        other_guardian = await post("/children", json=child_payload(), headers=other)

        assert same_name.status_code == status.HTTP_201_CREATED
        assert same_birth.status_code == status.HTTP_201_CREATED
        assert other_guardian.status_code == status.HTTP_201_CREATED

    async def test_edit_into_duplicate_is_rejected_and_keeps_values(self) -> None:
        mine = await login("edit@example.com")
        await post("/children", json=child_payload(), headers=mine)
        seoa = (await post("/children", json=child_payload(name="서아", birth_date="2022-05-01"), headers=mine)).json()
        cid = seoa["child_id"]

        both = await send("PATCH", f"/children/{cid}", json={"name": "민준", "birth_date": "2021-03-02"}, headers=mine)
        # 생년월일만 바꿔도 이름이 같은 아이와 겹치면 막는다 (먼저 이름만 '민준'으로: 생년월일이 달라 허용)
        name_only = await send("PATCH", f"/children/{cid}", json={"name": "민준"}, headers=mine)
        birth_only = await send("PATCH", f"/children/{cid}", json={"birth_date": "2021-03-02"}, headers=mine)
        stored = await Child.get(id=cid)

        assert both.status_code == status.HTTP_409_CONFLICT
        assert both.json() == DUPLICATE
        assert name_only.status_code == status.HTTP_200_OK
        assert birth_only.status_code == status.HTTP_409_CONFLICT
        assert (stored.name, stored.birth_date.isoformat()) == ("민준", "2022-05-01")

    async def test_saving_own_name_and_other_fields_is_allowed(self) -> None:
        mine = await login("self@example.com")
        child = (await post("/children", json=child_payload(), headers=mine)).json()
        same = await send(
            "PATCH",
            f"/children/{child['child_id']}",
            json={"name": "민준", "birth_date": "2021-03-02", "weight_kg": 19.2},
            headers=mine,
        )

        assert same.status_code == status.HTTP_200_OK
        assert same.json()["weight_kg"] == 19.2

    async def test_existing_duplicates_stay_and_can_be_edited(self) -> None:
        mine = await login("legacy@example.com")
        guardian = await Guardian.get(email="legacy@example.com")
        # 이 기능 전에 등록된 중복 (DB에 직접)
        twins = [
            await Child.create(guardian=guardian, name="민준", birth_date="2021-03-02", consent_agreed_at=now())
            for _ in range(2)
        ]
        for twin in twins:  # 마이그레이션 13이 기존 아이마다 동의 기록을 채운다
            await record_guardian_consents(twin, guardian, "draft-2026-11")

        weight = await send(
            "PATCH", f"/children/{twins[0].id}", json={"weight_kg": 17.0, "allergies": "땅콩"}, headers=mine
        )
        listed = await send("GET", "/children", headers=mine)

        assert weight.status_code == status.HTTP_200_OK
        assert len(listed.json()) == 2  # 지우거나 합치지 않음
