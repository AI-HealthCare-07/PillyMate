"""부보호자 초대 — 보호자 단위로 한 번 초대하고, 볼 아이는 주보호자가 고른다 (12/8 팀 결정)."""

from datetime import timedelta

from httpx import Response
from starlette import status
from tortoise.contrib.test import TestCase
from tortoise.timezone import now

from app.models.child_shares import ChildCaregiver, ChildInvite, ChildInviteChild
from app.services.child_shares import MAX_PIN_ATTEMPTS, hash_pin, hash_token
from app.tests.child_apis.test_child_api import child_payload, login
from app.tests.medication_alarm_apis.test_medication_alarm_api import make_child, send


async def add_child(headers: dict[str, str], name: str) -> int:
    response = await send("POST", "/children", json=child_payload() | {"name": name}, headers=headers)
    assert response.status_code == status.HTTP_201_CREATED, response.text
    return int(response.json()["child_id"])


PINS: dict[str, str] = {}  # 테스트에서 만든 초대의 토큰 → PIN (accept가 맞는 PIN을 자동으로 넣는다)


async def create_invite(child_ids: int | list[int], headers: dict[str, str]) -> Response:
    ids = [child_ids] if isinstance(child_ids, int) else child_ids
    response = await send("POST", "/caregivers/invites", json={"child_ids": ids}, headers=headers)
    if response.status_code == status.HTTP_201_CREATED:
        PINS[response.json()["token"]] = response.json()["pin"]
    return response


async def make_invite(child_ids: int | list[int], headers: dict[str, str]) -> str:
    response = await create_invite(child_ids, headers)
    assert response.status_code == status.HTTP_201_CREATED, response.text
    return str(response.json()["token"])


async def accept(token: str, headers: dict[str, str] | None, pin: str | None = None) -> Response:
    """pin을 생략하면 그 초대를 만들 때 받은 맞는 PIN을 쓴다."""
    body = {"token": token, "pin": pin if pin is not None else PINS.get(token, "000000")}
    return await send("POST", "/invites/accept", json=body, headers=headers)


async def preview(token: str, headers: dict[str, str] | None) -> Response:
    return await send("POST", "/invites/preview", json={"token": token}, headers=headers)


async def link_caregiver(child_ids: int | list[int], owner: dict[str, str], helper: dict[str, str]) -> int:
    """초대를 만들고 helper가 수락해 부보호자로 연결한 뒤, helper의 guardian_id를 돌려준다."""
    response = await accept(await make_invite(child_ids, owner), helper)
    assert response.status_code == status.HTTP_200_OK, response.text
    row = await ChildCaregiver.filter().order_by("-id").first()
    assert row is not None
    return int(row.guardian_id)  # type: ignore[attr-defined]


async def shared_ids(helper: dict[str, str]) -> list[int]:
    children = (await send("GET", "/children", headers=helper)).json()
    return [c["child_id"] for c in children if c["role"] == "CAREGIVER"]


class TestChildInviteAPI(TestCase):
    async def test_one_invite_shares_the_children_owner_chose(self) -> None:
        owner = await login("pick-owner@example.com")
        helper = await login("pick-grandma@example.com")
        first = await make_child(owner)
        second = await add_child(owner, "서윤")
        third = await add_child(owner, "하준")

        created = await create_invite([first, third], owner)
        assert created.status_code == status.HTTP_201_CREATED
        body = created.json()
        token = body["token"]
        assert body["invite_url"].endswith(f"/invite#{token}")
        assert [c["child_id"] for c in body["children"]] == [first, third]
        # PIN은 6자리 숫자이고 링크에는 들어가지 않는다
        pin = body["pin"]
        assert len(pin) == 6 and pin.isdigit() and pin not in body["invite_url"]
        # DB에는 원문 토큰·PIN이 아니라 해시만 남는다
        invite = await ChildInvite.get(id=body["invite_id"])
        assert invite.token_hash == hash_token(token) and token not in invite.token_hash
        assert invite.pin_hash == hash_pin(invite.token_hash, pin) and pin not in invite.pin_hash

        shown = await preview(token, helper)
        assert shown.status_code == status.HTTP_200_OK
        assert shown.json()["inviter_name"] == "김보호"
        # PIN 확인 전에는 아이 이름을 알려 주지 않는다 (아이 수만)
        assert shown.json()["child_count"] == 2 and "children" not in shown.json()
        assert "민준" not in shown.text and "하준" not in shown.text

        accepted = await accept(token, helper)
        assert accepted.status_code == status.HTTP_200_OK
        assert [c["child_id"] for c in accepted.json()["children"]] == [first, third]
        # 고른 아이만 보인다 (서윤은 안 보임)
        assert await shared_ids(helper) == [first, third]
        assert second not in await shared_ids(helper)

        caregivers = (await send("GET", "/caregivers", headers=owner)).json()
        assert len(caregivers) == 1
        assert [c["child_id"] for c in caregivers[0]["children"]] == [first, third]

    async def test_owner_changes_children_later(self) -> None:
        owner = await login("change-owner@example.com")
        helper = await login("change-helper@example.com")
        first = await make_child(owner)
        helper_id = await link_caregiver(first, owner, helper)

        # 나중에 등록한 아이는 자동으로 보이지 않는다
        later = await add_child(owner, "서윤")
        assert await shared_ids(helper) == [first]

        # 주보호자가 보여 줄 아이를 바꾼다 (더하기)
        path = f"/caregivers/{helper_id}/children"
        changed = await send("PUT", path, json={"child_ids": [first, later]}, headers=owner)
        assert changed.status_code == status.HTTP_200_OK
        assert [c["child_id"] for c in changed.json()["children"]] == [first, later]
        assert await shared_ids(helper) == [first, later]

        # 빼기
        assert (await send("PUT", path, json={"child_ids": [later]}, headers=owner)).status_code == 200
        assert await shared_ids(helper) == [later]

        # 빈 목록은 받지 않는다 (모두 끊기는 DELETE)
        assert (await send("PUT", path, json={"child_ids": []}, headers=owner)).status_code == 422

        # 모두 끊기
        assert (await send("DELETE", f"/caregivers/{helper_id}", headers=owner)).status_code == 204
        assert await shared_ids(helper) == []
        assert (await send("GET", "/caregivers", headers=owner)).json() == []
        assert (await send("PUT", path, json={"child_ids": [first]}, headers=owner)).status_code == 404

    async def test_link_is_one_time_and_checks_state(self) -> None:
        owner = await login("once-owner@example.com")
        first = await login("once-first@example.com")
        second = await login("once-second@example.com")
        child_id = await make_child(owner)
        other_child = await add_child(owner, "서윤")

        token = await make_invite(child_id, owner)
        assert (await accept(token, owner)).status_code == 400  # 내 링크
        assert (await accept(token, first)).status_code == 200
        used = await accept(token, second)
        assert used.status_code == status.HTTP_410_GONE
        assert "이미 사용된" in used.json()["detail"]
        assert (await preview(token, second)).status_code == 410

        # 이미 다 보고 있는 아이들만 담긴 초대는 409, 새 아이가 하나라도 있으면 그 아이만 더해진다
        assert (await accept(await make_invite(child_id, owner), first)).status_code == 409
        assert (await accept(await make_invite([child_id, other_child], owner), first)).status_code == 200
        assert await shared_ids(first) == [child_id, other_child]

        # 만료
        expired = await make_invite(child_id, owner)
        await ChildInvite.filter(token_hash=hash_token(expired)).update(expires_at=now() - timedelta(minutes=1))
        response = await accept(expired, second)
        assert response.status_code == 410 and "만료" in response.json()["detail"]

        # 취소
        revoked = await create_invite(child_id, owner)
        invite_id = revoked.json()["invite_id"]
        assert (await send("DELETE", f"/caregivers/invites/{invite_id}", headers=owner)).status_code == 204
        response = await accept(revoked.json()["token"], second)
        assert response.status_code == 410 and "취소" in response.json()["detail"]

        # 없는 링크, 로그인 없이 보기
        assert (await preview("not-a-real-token", second)).status_code == 404
        live = await make_invite(child_id, owner)
        assert (await preview(live, None)).status_code == 401

        # 보낸 초대 목록에는 아직 쓸 수 있는 것만, 고른 아이와 함께 (사용·만료·취소된 것은 빠짐).
        # 409로 거절된 초대는 쓰이지 않았으니 남는다 (다른 사람이 수락할 수 있음)
        pending = (await send("GET", "/caregivers/invites", headers=owner)).json()
        assert [[c["child_id"] for c in p["children"]] for p in pending] == [[child_id], [child_id]]

    async def test_limit_is_five_people_per_owner(self) -> None:
        owner = await login("limit-owner@example.com")
        first = await make_child(owner)
        second = await add_child(owner, "서윤")
        helpers = [await login(f"limit-{i}@example.com") for i in range(5)]
        # 아이가 달라도 같은 주보호자의 부보호자로 센다
        ids = [await link_caregiver(first if i % 2 else second, owner, h) for i, h in enumerate(helpers)]
        assert len((await send("GET", "/caregivers", headers=owner)).json()) == 5

        # 꽉 차면 초대 만들기 409
        full = await send("POST", "/caregivers/invites", json={"child_ids": [first]}, headers=owner)
        assert full.status_code == 409 and "5명" in full.json()["detail"]

        # 한 명을 끊고 링크 두 개를 만든 뒤 차례로 수락 → 두 번째 새 사람은 409
        assert (await send("DELETE", f"/caregivers/{ids[4]}", headers=owner)).status_code == 204
        tokens = [await make_invite(first, owner), await make_invite(first, owner)]
        assert (await accept(tokens[0], await login("limit-x@example.com"))).status_code == 200
        assert (await accept(tokens[1], await login("limit-y@example.com"))).status_code == 409

        # 이미 부보호자인 사람에게 아이를 더 보여 주는 건 수 제한과 상관없다
        put = await send("PUT", f"/caregivers/{ids[1]}/children", json={"child_ids": [first, second]}, headers=owner)
        assert put.status_code == 200

    async def test_only_owner_manages(self) -> None:
        owner = await login("manage-owner@example.com")
        helper = await login("manage-helper@example.com")
        stranger = await login("manage-stranger@example.com")
        child_id = await make_child(owner)
        helper_id = await link_caregiver(child_id, owner, helper)

        # 부보호자·남은 남의 아이로 초대를 만들거나, 남의 부보호자를 바꾸거나 끊을 수 없다 (404)
        for headers in (helper, stranger):
            invite = await send("POST", "/caregivers/invites", json={"child_ids": [child_id]}, headers=headers)
            assert invite.status_code == 404
            put = await send(
                "PUT", f"/caregivers/{helper_id}/children", json={"child_ids": [child_id]}, headers=headers
            )
            assert put.status_code == 404
            assert (await send("DELETE", f"/caregivers/{helper_id}", headers=headers)).status_code == 404
            assert (await send("GET", "/caregivers", headers=headers)).json() == []
        # 부보호자는 아이 정보를 바꾸거나 지울 수 없다
        assert (await send("PATCH", f"/children/{child_id}", json={"name": "바꿈"}, headers=helper)).status_code == 404
        assert (await send("DELETE", f"/children/{child_id}", headers=helper)).status_code == 404
        # 내 아이와 남의 아이를 섞어 초대하면 404
        mine = await make_child(stranger)
        mixed = await send("POST", "/caregivers/invites", json={"child_ids": [mine, child_id]}, headers=stranger)
        assert mixed.status_code == 404

        # 부보호자가 아이 하나씩 스스로 공유 그만 받기
        leave = await send("DELETE", f"/children/{child_id}/caregivers/{helper_id}", headers=helper)
        assert leave.status_code == 204
        assert await shared_ids(helper) == []

    async def test_deleted_children_drop_out_of_invites(self) -> None:
        owner = await login("cascade-owner@example.com")
        helper = await login("cascade-helper@example.com")
        child_id = await make_child(owner)
        other = await add_child(owner, "서윤")
        both = await make_invite([child_id, other], owner)
        only_first = await make_invite(child_id, owner)

        assert (await send("DELETE", f"/children/{child_id}", headers=owner)).status_code == 204
        assert not await ChildInviteChild.exists(child_id=child_id)
        # 남은 아이만 보여 준다
        assert (await preview(both, helper)).json()["child_count"] == 1
        # 고른 아이가 모두 삭제된 초대는 410
        gone = await preview(only_first, helper)
        assert gone.status_code == 410 and "공유할 아이" in gone.json()["detail"]

    async def test_pin_is_required_and_locks_after_five_wrong_tries(self) -> None:
        """링크가 다른 사람에게 넘어가도 PIN 없이는 수락할 수 없다. 5번 틀리면 그 초대는 못 쓴다 (12/8 멘토링)."""
        owner = await login("pin-owner@example.com")
        helper = await login("pin-grandma@example.com")
        child_id = await make_child(owner)
        token = await make_invite(child_id, owner)
        pin = PINS[token]
        wrong = f"{(int(pin) + 1) % 10**6:06d}"

        # PIN 빠짐(400)·형식 틀림(422), 내 링크(PIN 확인 전에 거절)는 틀린 횟수에 안 들어간다
        assert (await send("POST", "/invites/accept", json={"token": token}, headers=helper)).status_code == 400
        assert (await accept(token, helper, "12ab56")).status_code == 422
        assert (await accept(token, owner, wrong)).status_code == 400
        assert (await ChildInvite.get(token_hash=hash_token(token))).pin_failed_count == 0

        for left in range(MAX_PIN_ATTEMPTS - 1, 0, -1):
            response = await accept(token, helper, wrong)
            assert response.status_code == 400 and f"{left}번 더" in response.json()["detail"]
        assert (await ChildInvite.get(token_hash=hash_token(token))).pin_failed_count == MAX_PIN_ATTEMPTS - 1
        assert await shared_ids(helper) == []

        last = await accept(token, helper, wrong)  # 5번째
        assert last.status_code == 410 and "PIN" in last.json()["detail"]
        # 잠긴 뒤에는 맞는 PIN도, 미리보기도 안 된다
        assert (await accept(token, helper, pin)).status_code == 410
        assert (await preview(token, helper)).status_code == 410
        assert await shared_ids(helper) == []
        # 잠긴 초대는 보낸 초대 목록에 안 나오고, 대기 초대 수(5개)도 차지하지 않는다 (#125 리뷰)
        assert (await send("GET", "/caregivers/invites", headers=owner)).json() == []
        for _ in range(5):
            await make_invite(child_id, owner)
        assert (await create_invite(child_id, owner)).status_code == 409  # 쓸 수 있는 초대 5개가 다 참
        # 다음 확인을 위해 방금 만든 5개는 치운다
        await ChildInvite.filter(accepted_at__isnull=True, revoked_at__isnull=True).update(revoked_at=now())

        # 새 초대는 새 PIN으로 바로 된다
        assert (await accept(await make_invite(child_id, owner), helper)).status_code == 200
        assert await shared_ids(helper) == [child_id]

    async def test_wrong_pin_then_right_pin_works(self) -> None:
        owner = await login("pin2-owner@example.com")
        helper = await login("pin2-grandma@example.com")
        child_id = await make_child(owner)
        token = await make_invite(child_id, owner)
        wrong = f"{(int(PINS[token]) + 1) % 10**6:06d}"
        assert (await accept(token, helper, wrong)).status_code == 400
        assert (await accept(token, helper)).status_code == 200
        assert await shared_ids(helper) == [child_id]

    async def test_link_and_pin_last_ten_minutes(self) -> None:
        """링크와 PIN은 함께 10분만 쓸 수 있다 (12/8)."""
        owner = await login("ten-owner@example.com")
        created = await create_invite(await make_child(owner), owner)
        body = created.json()
        invite = await ChildInvite.get(id=body["invite_id"])
        left = invite.expires_at - invite.created_at
        assert timedelta(minutes=9) < left <= timedelta(minutes=10)

    async def test_reissue_cancels_old_link_and_gives_new_link_and_pin(self) -> None:
        """링크 바꾸기 — 이전 링크·PIN은 바로 못 쓰고, 새 링크·PIN으로 수락한다. 만료된 초대도 바꿀 수 있다."""
        owner = await login("reissue-owner@example.com")
        helper = await login("reissue-grandma@example.com")
        first = await make_child(owner)
        second = await add_child(owner, "서윤")
        old = (await create_invite(first, owner)).json()

        # 10분이 지나 만료된 초대도 바꿀 수 있고, 바꿀 때 아이를 다시 고를 수 있다
        await ChildInvite.filter(id=old["invite_id"]).update(expires_at=now() - timedelta(minutes=1))
        response = await send(
            "POST",
            f"/caregivers/invites/{old['invite_id']}/reissue",
            json={"child_ids": [first, second]},
            headers=owner,
        )
        assert response.status_code == status.HTTP_201_CREATED, response.text
        new = response.json()
        PINS[new["token"]] = new["pin"]
        assert new["token"] != old["token"] and new["invite_id"] != old["invite_id"]
        assert [c["child_id"] for c in new["children"]] == [first, second]

        # 이전 링크는 취소됨, 보낸 초대 목록에는 새 초대만
        assert (await accept(old["token"], helper, old["pin"])).status_code == 410
        pending = (await send("GET", "/caregivers/invites", headers=owner)).json()
        assert [p["invite_id"] for p in pending] == [new["invite_id"]]
        # 새 링크·PIN으로 수락
        assert (await accept(new["token"], helper)).status_code == 200
        assert await shared_ids(helper) == [first, second]

        # 이미 수락된 초대, 남의 초대는 바꿀 수 없다 (404)
        again = await send(
            "POST", f"/caregivers/invites/{new['invite_id']}/reissue", json={"child_ids": [first]}, headers=owner
        )
        assert again.status_code == 404
        stranger = await login("reissue-stranger@example.com")
        mine = (await create_invite(first, owner)).json()
        other = await send(
            "POST", f"/caregivers/invites/{mine['invite_id']}/reissue", json={"child_ids": [first]}, headers=stranger
        )
        assert other.status_code == 404
