from datetime import timedelta

from httpx import Response
from starlette import status
from tortoise.contrib.test import TestCase
from tortoise.timezone import now

from app.models.child_shares import ChildCaregiver, ChildInvite
from app.models.children import Child
from app.services.child_shares import hash_token
from app.tests.child_apis.test_child_api import login
from app.tests.medication_alarm_apis.test_medication_alarm_api import make_child, send


async def make_invite(child_id: int, headers: dict[str, str]) -> str:
    response = await send("POST", f"/children/{child_id}/invites", headers=headers)
    assert response.status_code == status.HTTP_201_CREATED, response.text
    return str(response.json()["token"])


async def accept(token: str, headers: dict[str, str] | None) -> Response:
    return await send("POST", "/invites/accept", json={"token": token}, headers=headers)


async def preview(token: str, headers: dict[str, str] | None) -> Response:
    return await send("POST", "/invites/preview", json={"token": token}, headers=headers)


async def link_caregiver(child_id: int, owner: dict[str, str], helper: dict[str, str]) -> int:
    """초대를 만들고 helper가 수락해 부보호자로 연결한 뒤, helper의 guardian_id를 돌려준다."""
    response = await accept(await make_invite(child_id, owner), helper)
    assert response.status_code == status.HTTP_200_OK, response.text
    row = await ChildCaregiver.filter(child_id=child_id).order_by("-id").first()
    assert row is not None
    return int(row.guardian_id)  # type: ignore[attr-defined]


class TestChildInviteAPI(TestCase):
    async def test_create_preview_accept(self) -> None:
        owner = await login("invite-owner@example.com")
        helper = await login("invite-grandma@example.com")
        child_id = await make_child(owner)

        created = await send("POST", f"/children/{child_id}/invites", headers=owner)
        assert created.status_code == status.HTTP_201_CREATED
        body = created.json()
        token = body["token"]
        # 토큰은 '#' 뒤에 붙여 서버 접속 기록에 남지 않게 한다
        assert body["invite_url"].endswith(f"/invite#{token}")
        # DB에는 원문 토큰이 아니라 해시만 남는다
        invite = await ChildInvite.get(id=body["invite_id"])
        assert invite.token_hash == hash_token(token) and token not in invite.token_hash

        shown = await preview(token, helper)
        assert shown.status_code == status.HTTP_200_OK
        assert shown.json()["child_name"] == "민준"
        assert shown.json()["inviter_name"] == "김보호"

        accepted = await accept(token, helper)
        assert accepted.status_code == status.HTTP_200_OK
        assert accepted.json() == {"child_id": child_id, "child_name": "민준"}

        helper_id = (await ChildCaregiver.get(child_id=child_id)).guardian_id  # type: ignore[attr-defined]
        caregivers = (await send("GET", f"/children/{child_id}/caregivers", headers=owner)).json()
        assert [c["guardian_id"] for c in caregivers] == [helper_id]

    async def test_link_is_one_time_and_checks_state(self) -> None:
        owner = await login("once-owner@example.com")
        first = await login("once-first@example.com")
        second = await login("once-second@example.com")
        child_id = await make_child(owner)

        token = await make_invite(child_id, owner)
        assert (await accept(token, owner)).status_code == 400  # 내 아이
        assert (await accept(token, first)).status_code == 200
        used = await accept(token, second)
        assert used.status_code == status.HTTP_410_GONE
        assert "이미 사용된" in used.json()["detail"]
        assert (await preview(token, second)).status_code == 410

        # 이미 연결된 사람이 새 링크를 또 수락하면 409
        again = await make_invite(child_id, owner)
        assert (await accept(again, first)).status_code == 409

        # 만료
        expired = await make_invite(child_id, owner)
        await ChildInvite.filter(token_hash=hash_token(expired)).update(expires_at=now() - timedelta(minutes=1))
        response = await accept(expired, second)
        assert response.status_code == 410 and "만료" in response.json()["detail"]

        # 취소
        revoked = await send("POST", f"/children/{child_id}/invites", headers=owner)
        invite_id = revoked.json()["invite_id"]
        assert (await send("DELETE", f"/children/{child_id}/invites/{invite_id}", headers=owner)).status_code == 204
        response = await accept(revoked.json()["token"], second)
        assert response.status_code == 410 and "취소" in response.json()["detail"]

        # 없는 링크, 로그인 없이 보기
        assert (await preview("not-a-real-token", second)).status_code == 404
        assert (await preview(again, None)).status_code == 401

        # 보낸 초대 목록에는 아직 쓸 수 있는 것만 (again 하나)
        pending = (await send("GET", f"/children/{child_id}/invites", headers=owner)).json()
        assert len(pending) == 1

    async def test_only_owner_manages_and_caregiver_can_leave(self) -> None:
        owner = await login("manage-owner@example.com")
        helper = await login("manage-helper@example.com")
        stranger = await login("manage-stranger@example.com")
        child_id = await make_child(owner)
        helper_id = await link_caregiver(child_id, owner, helper)

        # 부보호자는 아이 수정·삭제, 다시 공유하기, 연결 목록 보기가 안 된다 (주보호자 전용 → 404)
        assert (await send("PATCH", f"/children/{child_id}", json={"name": "바꿈"}, headers=helper)).status_code == 404
        assert (await send("DELETE", f"/children/{child_id}", headers=helper)).status_code == 404
        assert (await send("POST", f"/children/{child_id}/invites", headers=helper)).status_code == 404
        assert (await send("GET", f"/children/{child_id}/caregivers", headers=helper)).status_code == 404
        # 남이 연결을 끊을 수 없다
        assert (
            await send("DELETE", f"/children/{child_id}/caregivers/{helper_id}", headers=stranger)
        ).status_code == 404

        # 부보호자가 스스로 연결 끊기
        assert (await send("DELETE", f"/children/{child_id}/caregivers/{helper_id}", headers=helper)).status_code == 204
        assert not await ChildCaregiver.exists(child_id=child_id)

        # 다시 연결한 뒤 주보호자가 해제
        await link_caregiver(child_id, owner, helper)
        assert (await send("DELETE", f"/children/{child_id}/caregivers/{helper_id}", headers=owner)).status_code == 204
        assert not await ChildCaregiver.exists(child_id=child_id)

    async def test_caregiver_limit(self) -> None:
        owner = await login("limit-owner@example.com")
        child_id = await make_child(owner)
        for i in range(4):
            await link_caregiver(child_id, owner, await login(f"limit-{i}@example.com"))
        # 남은 자리 1개에 링크 두 개를 만들어 두고 차례로 수락 → 두 번째는 409
        # (동시 수락은 아이 행 잠금으로 막는다. 테스트 DB는 연결이 하나라 동시 실행은 여기서 재현하지 않는다)
        tokens = [await make_invite(child_id, owner), await make_invite(child_id, owner)]
        assert (await accept(tokens[0], await login("limit-x@example.com"))).status_code == 200
        assert (await accept(tokens[1], await login("limit-y@example.com"))).status_code == 409
        assert await ChildCaregiver.filter(child_id=child_id).count() == 5
        # 꽉 차면 초대 만들기도 409
        assert (await send("POST", f"/children/{child_id}/invites", headers=owner)).status_code == 409

    async def test_deleting_child_removes_shares(self) -> None:
        owner = await login("cascade-owner@example.com")
        helper = await login("cascade-helper@example.com")
        child_id = await make_child(owner)
        await link_caregiver(child_id, owner, helper)
        await make_invite(child_id, owner)

        assert (await send("DELETE", f"/children/{child_id}", headers=owner)).status_code == 204
        assert not await Child.exists(id=child_id)
        assert not await ChildCaregiver.exists(child_id=child_id)
        assert not await ChildInvite.exists(child_id=child_id)
