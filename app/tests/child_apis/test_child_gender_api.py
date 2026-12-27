from starlette import status
from tortoise.contrib.test import TestCase

from app.models.children import Child
from app.models.guardians import Guardian
from app.tests.auth_apis.helpers import get, post
from app.tests.child_apis.test_child_api import child_payload, login, send


class TestChildGenderAPI(TestCase):
    async def test_gender_is_required_to_register(self) -> None:
        headers = await login("gender@example.com")

        boy = await post("/children", json=child_payload(gender="MALE"), headers=headers)
        payload = child_payload(name="서아")
        del payload["gender"]
        missing = await post("/children", json=payload, headers=headers)
        null = await post("/children", json=payload | {"gender": None}, headers=headers)

        assert (boy.status_code, boy.json()["gender"]) == (status.HTTP_201_CREATED, "MALE")
        assert missing.status_code == status.HTTP_400_BAD_REQUEST
        assert "gender" in missing.json()["detail"]
        assert null.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
        listed = (await get("/children", headers=headers)).json()
        assert [(c["name"], c["gender"]) for c in listed] == [("민준", "MALE")]

    async def test_invalid_gender_is_422(self) -> None:
        headers = await login("badgender@example.com")
        for value in ("OTHER", "male", ""):
            response = await post("/children", json=child_payload(gender=value), headers=headers)
            assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT, value
        child_id = (await post("/children", json=child_payload(), headers=headers)).json()["child_id"]
        response = await send("PATCH", f"/children/{child_id}", json={"gender": "OTHER"}, headers=headers)
        assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
        assert not await Child.filter(gender="OTHER").exists()

    async def test_patch_keeps_and_changes_but_cannot_clear_gender(self) -> None:
        headers = await login("patchgender@example.com")
        child_id = (await post("/children", json=child_payload(gender="FEMALE"), headers=headers)).json()["child_id"]
        path = f"/children/{child_id}"

        # 보내지 않으면 그대로
        kept = await send("PATCH", path, json={"name": "민서"}, headers=headers)
        assert (kept.json()["name"], kept.json()["gender"]) == ("민서", "FEMALE")
        # 바꾸기
        changed = await send("PATCH", path, json={"gender": "MALE"}, headers=headers)
        assert changed.json()["gender"] == "MALE"
        assert (await get("/children", headers=headers)).json()[0]["gender"] == "MALE"
        # 비울 수 없다
        cleared = await send("PATCH", path, json={"gender": None}, headers=headers)
        assert cleared.status_code == status.HTTP_400_BAD_REQUEST
        assert cleared.json() == {"detail": "필수 항목을 입력해 주세요: gender"}
        assert (await Child.get(id=child_id)).gender == "MALE"

    async def test_children_and_guardian_genders_are_independent(self) -> None:
        headers = await login("family@example.com")
        first = (await post("/children", json=child_payload(name="첫째", gender="MALE"), headers=headers)).json()
        second = (await post("/children", json=child_payload(name="둘째", gender="FEMALE"), headers=headers)).json()

        await send("PATCH", f"/children/{first['child_id']}", json={"gender": "FEMALE"}, headers=headers)

        assert (await Child.get(id=second["child_id"])).gender == "FEMALE"
        assert (await Child.get(id=first["child_id"])).gender == "FEMALE"
        await send("PATCH", f"/children/{second['child_id']}", json={"gender": "MALE"}, headers=headers)
        assert (await Child.get(id=first["child_id"])).gender == "FEMALE"
        # 보호자 성별은 자녀 변경과 무관하게 가입 값 그대로
        assert (await Guardian.get(email="family@example.com")).gender == "FEMALE"
        assert (await get("/me", headers=headers)).json()["gender"] == "FEMALE"

    async def test_existing_child_without_gender_still_works(self) -> None:
        headers = await login("legacy@example.com")
        child_id = (await post("/children", json=child_payload(), headers=headers)).json()["child_id"]
        # 성별이 필수가 되기 전에 고르지 않고 등록한 아이처럼 NULL
        await Child.filter(id=child_id).update(gender=None)

        assert (await get("/children", headers=headers)).json()[0]["gender"] is None
        edited = await send("PATCH", f"/children/{child_id}", json={"weight_kg": 20}, headers=headers)
        assert (edited.status_code, edited.json()["gender"], edited.json()["weight_kg"]) == (200, None, 20.0)
        picked = await send("PATCH", f"/children/{child_id}", json={"gender": "FEMALE"}, headers=headers)
        assert (picked.status_code, picked.json()["gender"]) == (200, "FEMALE")
