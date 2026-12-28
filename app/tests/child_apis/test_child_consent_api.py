"""자녀 동의 — 항목별 기록, 건강정보 동의 철회·다시 동의, 만 14세 이상 아이 본인 동의 링크, 만 14세 알림."""

from datetime import date, datetime, timedelta
from unittest.mock import AsyncMock, patch

from httpx import ASGITransport, AsyncClient
from starlette import status
from tortoise.contrib.test import TestCase
from tortoise.timezone import now

from app.core import config
from app.core.config import Env
from app.core.validators.guardian_validators import international_age
from app.main import app
from app.models.child_consents import ChildConsent, ChildConsentLink, ConsentItem, ConsentSubject, GuardianConfirmCode
from app.models.children import Child
from app.models.medication_requests import MedicationRequest
from app.models.prescriptions import Prescription, PrescriptionStatus, SourceType
from app.services.child_consents import (
    CHILD_CONSENT_REQUIRED_MESSAGE,
    CODE_EXPIRED_MESSAGE,
    CODE_LOCKED_MESSAGE,
    CODE_WRONG_MESSAGE,
    GRACE_DAYS,
    GUARDIAN_CONFIRM_REQUIRED_MESSAGE,
    HEALTH_CONSENT_REQUIRED_MESSAGE,
    HEALTH_FIELDS_LOCKED_MESSAGE,
    PRE_CONSENT_VERSION,
    fourteenth_birthday,
    notify_turned_fourteen,
    state_of,
)
from app.services.child_shares import hash_token
from app.services.push import PushSendResult
from app.tests.auth_apis.helpers import BASE_URL, birth_date_years_ago, get, post
from app.tests.child_apis.test_child_api import child_payload, login, send
from app.tests.prescription_registration_apis.test_prescription_registration_api import PNG_BYTES, upload


async def register(headers: dict[str, str], **overrides: object) -> int:
    response = await post("/children", json=child_payload(consent_version="v-test", **overrides), headers=headers)
    assert response.status_code == status.HTTP_201_CREATED, response.text
    return int(response.json()["child_id"])


async def make_link(headers: dict[str, str], child_id: int) -> str:
    response = await post(f"/children/{child_id}/consent-links", headers=headers)
    assert response.status_code == status.HTTP_201_CREATED, response.text
    return str(response.json()["token"])


def accept_body(token: str, personal: bool = True, health: bool = True) -> dict[str, object]:
    return {"token": token, "version": "v-test", "personal": personal, "health": health}


class TestGuardianConsentAPI(TestCase):
    async def test_registration_records_three_items_separately(self) -> None:
        headers = await login("consent@example.com")
        child_id = await register(headers)

        rows = await ChildConsent.filter(child_id=child_id).order_by("id")
        # 건강정보(민감정보)는 다른 동의와 따로 기록한다 (제23조)
        assert [(r.item, r.subject, r.version) for r in rows] == [
            (ConsentItem.GUARDIAN, ConsentSubject.GUARDIAN, "v-test"),
            (ConsentItem.PERSONAL, ConsentSubject.GUARDIAN, "v-test"),
            (ConsentItem.HEALTH, ConsentSubject.GUARDIAN, "v-test"),
        ]

        body = (await get(f"/children/{child_id}/consents", headers=headers)).json()
        # 만 14세 미만: 법정대리인 확인 메일을 확인하기 전에는 새 처방을 올릴 수 없다
        assert body["state"] == {
            "health_agreed": True,
            "guardian_confirm_required": True,
            "guardian_confirmed": False,
            "child_consent_required": False,
            "child_agreed": False,
            "grace_until": None,
            "can_register_prescription": False,
        }
        assert len(body["records"]) == 3
        listed = (await get("/children", headers=headers)).json()
        assert listed[0]["consent"]["guardian_confirm_required"] is True

    async def test_other_guardian_cannot_read_consents(self) -> None:
        mine = await login("owner@example.com")
        other = await login("stranger@example.com")
        child_id = await register(mine)

        response = await get(f"/children/{child_id}/consents", headers=other)

        assert response.status_code == status.HTTP_404_NOT_FOUND

    async def test_withdraw_health_destroys_health_data_and_blocks_upload(self) -> None:
        headers = await login("withdraw@example.com")
        child_id = await register(headers)
        child = await Child.get(id=child_id)
        await Prescription.create(child=child, source_type=SourceType.PRESCRIPTION, status=PrescriptionStatus.CONFIRMED)
        await MedicationRequest.create(
            child=child,
            request_date=date(2026, 12, 8),
            symptom="기침",
            guardian_name="김보호",
            guardian_phone="01012345678",
            guardian_signature="data:image/png;base64,AAAA",
        )

        withdrawn = await post(f"/children/{child_id}/consents/health/withdraw", headers=headers)

        assert withdrawn.status_code == status.HTTP_200_OK
        assert withdrawn.json()["health_agreed"] is False
        assert await Prescription.filter(child_id=child_id).count() == 0
        assert await MedicationRequest.filter(child_id=child_id).count() == 0
        stored = await Child.get(id=child_id)
        assert (stored.allergies, stored.notes) == (None, None)
        assert stored.name == "민준"  # 기본 정보는 남긴다
        # 철회 기록은 지우지 않고 남긴다
        health = await ChildConsent.get(child_id=child_id, item=ConsentItem.HEALTH)
        assert health.withdrawn_at is not None

        blocked = await upload(headers, child_id)
        assert blocked.status_code == status.HTTP_403_FORBIDDEN
        assert blocked.json()["detail"] == HEALTH_CONSENT_REQUIRED_MESSAGE

        again = await post(f"/children/{child_id}/consents/health/withdraw", headers=headers)
        assert again.status_code == status.HTTP_409_CONFLICT

    async def test_pill_bag_is_blocked_without_health_consent(self) -> None:
        headers = await login("bag@example.com")
        child_id = await register(headers)
        prescription = await Prescription.create(
            child_id=child_id, source_type=SourceType.PRESCRIPTION, status=PrescriptionStatus.OCR_DONE
        )
        # 철회는 처방을 지우므로, 동의 줄만 철회 상태로 바꿔 약봉투 더하기가 막히는지 본다
        await ChildConsent.filter(child_id=child_id, item=ConsentItem.HEALTH).update(withdrawn_at=now())

        async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE_URL) as client:
            response = await client.post(
                f"/api/v1/prescriptions/{prescription.id}/pill-bag",
                headers=headers,
                files={"image": ("bag.png", PNG_BYTES, "image/png")},
            )

        assert response.status_code == status.HTTP_403_FORBIDDEN
        assert response.json()["detail"] == HEALTH_CONSENT_REQUIRED_MESSAGE

    async def test_allergies_and_notes_are_locked_while_withdrawn(self) -> None:
        headers = await login("locked@example.com")
        child_id = await register(headers)
        await post(f"/children/{child_id}/consents/health/withdraw", headers=headers)

        refilled = await send("PATCH", f"/children/{child_id}", json={"allergies": "땅콩"}, headers=headers)
        assert refilled.status_code == status.HTTP_403_FORBIDDEN
        assert refilled.json()["detail"] == HEALTH_FIELDS_LOCKED_MESSAGE
        # 비우기와 다른 항목 고치기는 된다 (편집 화면은 빈 알레르기·특이사항을 함께 보낸다)
        other = await send(
            "PATCH", f"/children/{child_id}", json={"weight_kg": 20, "allergies": None, "notes": ""}, headers=headers
        )
        assert other.status_code == status.HTTP_200_OK
        assert (await Child.get(id=child_id)).allergies is None

        await post(f"/children/{child_id}/consents/health", json={"version": "v2"}, headers=headers)
        again = await send("PATCH", f"/children/{child_id}", json={"notes": "시럽을 잘 안 먹어요"}, headers=headers)
        assert again.status_code == status.HTTP_200_OK

    async def test_agree_health_again(self) -> None:
        headers = await login("again@example.com")
        child_id = await register(headers)
        path = f"/children/{child_id}/consents/health"

        assert (await post(path, json={"version": "v2"}, headers=headers)).status_code == status.HTTP_409_CONFLICT
        await post(f"/children/{child_id}/consents/health/withdraw", headers=headers)
        agreed = await post(path, json={"version": "v2"}, headers=headers)

        assert agreed.status_code == status.HTTP_200_OK
        assert agreed.json()["health_agreed"] is True
        assert await ChildConsent.filter(child_id=child_id, item=ConsentItem.HEALTH).count() == 2


def mailed_code(send: AsyncMock) -> str:
    """보낸 메일 본문에서 6자리 인증번호를 꺼낸다."""
    text = send.await_args.args[2]  # type: ignore[union-attr]
    return text.split("인증번호: ", 1)[1][:6]


async def allow_resend(child_id: int) -> None:
    """1분 제한을 건너뛰려고 마지막 번호의 발급 시각을 2분 전으로 돌린다."""
    await GuardianConfirmCode.filter(child_id=child_id).update(created_at=now() - timedelta(minutes=2))


class TestGuardianEmailCodeAPI(TestCase):
    async def test_under_14_registration_mails_code_and_right_code_unblocks_upload(self) -> None:
        headers = await login("mailconfirm@example.com")
        send = AsyncMock()
        with patch("app.services.child_consents.send_mail", send):
            child_id = await register(headers)

        send.assert_awaited_once()
        assert send.await_args.args[0] == "mailconfirm@example.com"  # type: ignore[union-attr]
        code = mailed_code(send)
        assert code.isdigit() and code in send.await_args.args[1]  # type: ignore[union-attr]
        stored = await GuardianConfirmCode.get(child_id=child_id)
        assert code not in (stored.code_hash, stored.salt)  # 번호 원문은 저장하지 않는다

        blocked = await upload(headers, child_id)
        assert blocked.status_code == status.HTTP_403_FORBIDDEN
        assert blocked.json()["detail"] == GUARDIAN_CONFIRM_REQUIRED_MESSAGE

        confirmed = await post(f"/children/{child_id}/guardian-code/confirm", json={"code": code}, headers=headers)
        assert confirmed.status_code == status.HTTP_200_OK
        assert (confirmed.json()["guardian_confirmed"], confirmed.json()["can_register_prescription"]) == (True, True)
        records = (await get(f"/children/{child_id}/consents", headers=headers)).json()["records"]
        assert next(r for r in records if r["item"] == "GUARDIAN")["confirmed_at"] is not None

        again = await post(f"/children/{child_id}/guardian-code/confirm", json={"code": code}, headers=headers)
        assert again.status_code == status.HTTP_409_CONFLICT  # 이미 확인함

    async def test_demo_account_can_upload_for_both_ages_without_mail_or_link(self) -> None:
        headers = await login(config.DEMO_GUARDIAN_EMAIL)
        send = AsyncMock()
        with patch("app.services.child_consents.send_mail", send):
            baby = await register(headers, name="데모아기", birth_date=birth_date_years_ago(1))
            teen = await register(headers, name="데모청소년", birth_date=birth_date_years_ago(15))

        send.assert_not_awaited()
        state = (await get(f"/children/{baby}/consents", headers=headers)).json()["state"]
        assert (state["guardian_confirm_required"], state["guardian_confirmed"]) == (False, True)
        assert state["can_register_prescription"] is True
        body = (await get(f"/children/{teen}/consents", headers=headers)).json()
        state = body["state"]
        assert (state["child_consent_required"], state["child_agreed"]) == (True, True)
        assert state["can_register_prescription"] is True
        # 자동으로 채운 본인 동의는 버전으로 구분한다. 만 14세 미만에는 남기지 않는다
        assert [(r["item"], r["version"]) for r in body["records"] if r["subject"] == "CHILD"] == [
            ("PERSONAL", "demo"),
            ("HEALTH", "demo"),
        ]
        assert not await ChildConsent.filter(child_id=baby, subject=ConsentSubject.CHILD).exists()
        for child_id in (baby, teen):
            assert (await upload(headers, child_id)).status_code != status.HTTP_403_FORBIDDEN

    async def test_other_account_still_needs_child_consent(self) -> None:
        headers = await login("notdemo@example.com")
        teen = await register(headers, birth_date=birth_date_years_ago(15))

        blocked = await upload(headers, teen)

        assert blocked.status_code == status.HTTP_403_FORBIDDEN
        assert blocked.json()["detail"] == CHILD_CONSENT_REQUIRED_MESSAGE

    async def test_wrong_code_five_times_locks_and_other_guardian_cannot_confirm(self) -> None:
        headers = await login("wrongcode@example.com")
        stranger = await login("strangercode@example.com")
        send = AsyncMock()
        with patch("app.services.child_consents.send_mail", send):
            child_id = await register(headers)
        code = mailed_code(send)
        wrong = "000000" if code != "000000" else "111111"
        path = f"/children/{child_id}/guardian-code/confirm"

        assert (await post(path, json={"code": code}, headers=stranger)).status_code == status.HTTP_404_NOT_FOUND
        assert (await post(path, json={"code": "12ab"}, headers=headers)).status_code == 422
        first = await post(path, json={"code": wrong}, headers=headers)
        assert first.status_code == status.HTTP_400_BAD_REQUEST
        assert first.json()["detail"] == CODE_WRONG_MESSAGE.format(left=4)
        for _ in range(3):
            await post(path, json={"code": wrong}, headers=headers)
        fifth = await post(path, json={"code": wrong}, headers=headers)
        assert (fifth.status_code, fifth.json()["detail"]) == (status.HTTP_410_GONE, CODE_LOCKED_MESSAGE)
        # 5번 틀린 뒤에는 맞는 번호도 받지 않는다
        right = await post(path, json={"code": code}, headers=headers)
        assert (right.status_code, right.json()["detail"]) == (status.HTTP_410_GONE, CODE_LOCKED_MESSAGE)

    async def test_expired_code_and_resend_rules(self) -> None:
        headers = await login("resend@example.com")
        send = AsyncMock()
        with patch("app.services.child_consents.send_mail", send):
            child_id = await register(headers)
            old = mailed_code(send)
            too_soon = await post(f"/children/{child_id}/guardian-code", headers=headers)
            assert too_soon.status_code == status.HTTP_429_TOO_MANY_REQUESTS
            await allow_resend(child_id)
            resent = await post(f"/children/{child_id}/guardian-code", headers=headers)
            new = mailed_code(send)

        assert resent.status_code == status.HTTP_200_OK
        assert resent.json()["sent_to"] == "re***@example.com"
        path = f"/children/{child_id}/guardian-code/confirm"
        if old != new:  # 다시 받으면 예전 번호는 무효 (같은 번호가 다시 나올 확률은 무시)
            stale = await post(path, json={"code": old}, headers=headers)
            assert stale.status_code == status.HTTP_400_BAD_REQUEST
        await GuardianConfirmCode.filter(child_id=child_id).update(expires_at=now() - timedelta(seconds=1))
        expired = await post(path, json={"code": new}, headers=headers)
        assert (expired.status_code, expired.json()["detail"]) == (status.HTTP_410_GONE, CODE_EXPIRED_MESSAGE)

    async def test_14_or_older_needs_no_guardian_code(self) -> None:
        headers = await login("teenmail@example.com")
        send = AsyncMock()
        with patch("app.services.child_consents.send_mail", send):
            child_id = await register(headers, birth_date=birth_date_years_ago(15))
            response = await post(f"/children/{child_id}/guardian-code", headers=headers)

        send.assert_not_awaited()  # 만 14세 이상은 아이 본인 동의로 대신한다
        assert response.status_code == status.HTTP_409_CONFLICT

    async def test_mail_failure_is_503_outside_local(self) -> None:
        headers = await login("nosmtp@example.com")
        with patch("app.services.child_consents.send_mail", AsyncMock()):
            child_id = await register(headers)

        await allow_resend(child_id)
        with patch.object(config, "SMTP_HOST", ""), patch.object(config, "ENV", Env.PROD):
            response = await post(f"/children/{child_id}/guardian-code", headers=headers)
        assert response.status_code == status.HTTP_503_SERVICE_UNAVAILABLE

        await allow_resend(child_id)
        with patch("app.services.child_consents.send_mail", AsyncMock(side_effect=OSError("smtp down"))):
            failed = await post(f"/children/{child_id}/guardian-code", headers=headers)
        assert failed.status_code == status.HTTP_503_SERVICE_UNAVAILABLE

    async def test_mail_failure_keeps_previous_code(self) -> None:
        headers = await login("keepcode@example.com")
        send = AsyncMock()
        with patch("app.services.child_consents.send_mail", send):
            child_id = await register(headers)
        previous = mailed_code(send)
        await allow_resend(child_id)
        with patch("app.services.child_consents.send_mail", AsyncMock(side_effect=OSError("smtp down"))):
            failed = await post(f"/children/{child_id}/guardian-code", headers=headers)
        assert failed.status_code == status.HTTP_503_SERVICE_UNAVAILABLE

        # 새 메일이 나가지 않았으니 전에 받은 번호를 그대로 쓸 수 있다
        path = f"/children/{child_id}/guardian-code/confirm"
        confirmed = await post(path, json={"code": previous}, headers=headers)
        assert confirmed.status_code == status.HTTP_200_OK
        assert confirmed.json()["guardian_confirmed"] is True

    async def test_mail_failure_then_immediate_retry(self) -> None:
        headers = await login("retrycode@example.com")
        # 등록 직후 백그라운드 발송이 실패해도 번호 줄이 남지 않는다
        with patch("app.services.child_consents.send_mail", AsyncMock(side_effect=OSError("smtp down"))):
            child_id = await register(headers)
        assert await GuardianConfirmCode.filter(child_id=child_id).count() == 0

        # SMTP 설정이 없는 운영 환경도 같다
        with patch.object(config, "SMTP_HOST", ""), patch.object(config, "ENV", Env.PROD):
            failed = await post(f"/children/{child_id}/guardian-code", headers=headers)
        assert failed.status_code == status.HTTP_503_SERVICE_UNAVAILABLE

        send = AsyncMock()
        with patch("app.services.child_consents.send_mail", send):
            retried = await post(f"/children/{child_id}/guardian-code", headers=headers)
        assert retried.status_code == status.HTTP_200_OK  # 1분을 기다리지 않는다
        path = f"/children/{child_id}/guardian-code/confirm"
        confirmed = await post(path, json={"code": mailed_code(send)}, headers=headers)
        assert confirmed.status_code == status.HTTP_200_OK

    async def test_child_registered_before_consent_records_is_not_blocked(self) -> None:
        headers = await login("legacymail@example.com")
        with patch("app.services.child_consents.send_mail", AsyncMock()):
            child_id = await register(headers)
        await ChildConsent.filter(child_id=child_id).update(version=PRE_CONSENT_VERSION)

        state = (await get(f"/children/{child_id}/consents", headers=headers)).json()["state"]
        # 확인이 필요하다고 보여 주되, 배포하자마자 막지는 않는다
        assert (state["guardian_confirm_required"], state["can_register_prescription"]) == (True, True)


class TestChildSelfConsentAPI(TestCase):
    async def test_under_14_needs_no_child_consent(self) -> None:
        headers = await login("young@example.com")
        child_id = await register(headers, birth_date=birth_date_years_ago(13))

        response = await post(f"/children/{child_id}/consent-links", headers=headers)

        assert response.status_code == status.HTTP_409_CONFLICT

    async def test_child_registered_at_14_or_older_consents_by_link(self) -> None:
        headers = await login("teen@example.com")
        child_id = await register(headers, birth_date=birth_date_years_ago(15))

        state = (await get(f"/children/{child_id}/consents", headers=headers)).json()["state"]
        assert (state["child_consent_required"], state["grace_until"], state["can_register_prescription"]) == (
            True,
            None,  # 처음부터 만 14세 이상이면 유예 없음
            False,
        )
        blocked = await upload(headers, child_id)
        assert blocked.status_code == status.HTTP_403_FORBIDDEN
        assert blocked.json()["detail"] == CHILD_CONSENT_REQUIRED_MESSAGE

        link = await post(f"/children/{child_id}/consent-links", headers=headers)
        assert link.status_code == status.HTTP_201_CREATED
        token = link.json()["token"]
        assert link.json()["consent_url"].endswith(f"/child-consent#{token}")
        assert await ChildConsentLink.filter(token_hash=token).count() == 0  # 토큰 원문은 저장하지 않는다

        preview = await post("/child-consents/preview", json={"token": token})
        assert preview.status_code == status.HTTP_200_OK
        assert (preview.json()["child_name"], preview.json()["guardian_name"]) == ("민준", "김보호")

        # 두 항목을 따로 체크한다. 하나라도 빠지면 422
        partial = await post("/child-consents/accept", json=accept_body(token, health=False))
        assert partial.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT

        accepted = await post("/child-consents/accept", json=accept_body(token))
        assert accepted.status_code == status.HTTP_204_NO_CONTENT
        child_rows = await ChildConsent.filter(child_id=child_id, subject=ConsentSubject.CHILD)
        assert sorted(r.item for r in child_rows) == [ConsentItem.HEALTH, ConsentItem.PERSONAL]
        assert all(r.guardian_id is None for r in child_rows)  # type: ignore[attr-defined]

        state = (await get(f"/children/{child_id}/consents", headers=headers)).json()["state"]
        assert (state["child_agreed"], state["can_register_prescription"]) == (True, True)
        reused = await post("/child-consents/accept", json=accept_body(token))
        assert reused.status_code == status.HTTP_410_GONE
        again = await post(f"/children/{child_id}/consent-links", headers=headers)
        assert again.status_code == status.HTTP_409_CONFLICT

    async def test_unknown_expired_and_replaced_links(self) -> None:
        headers = await login("links@example.com")
        child_id = await register(headers, birth_date=birth_date_years_ago(16))

        unknown = await post("/child-consents/preview", json={"token": "nope"})
        assert unknown.status_code == status.HTTP_404_NOT_FOUND

        old = await make_link(headers, child_id)
        new = await make_link(headers, child_id)
        # 새 링크를 만들면 예전 링크는 바로 만료된다
        assert (await post("/child-consents/preview", json={"token": old})).status_code == status.HTTP_410_GONE
        assert (await post("/child-consents/preview", json={"token": new})).status_code == status.HTTP_200_OK

        await ChildConsentLink.filter(token_hash=hash_token(new)).update(expires_at=now() - timedelta(minutes=1))
        expired = await post("/child-consents/accept", json=accept_body(new))
        assert expired.status_code == status.HTTP_410_GONE

    async def test_withdraw_expires_open_link_and_child_consent(self) -> None:
        headers = await login("linkwithdraw@example.com")
        child_id = await register(headers, birth_date=birth_date_years_ago(15))
        token = await make_link(headers, child_id)

        await post(f"/children/{child_id}/consents/health/withdraw", headers=headers)

        # 철회 전에 만든 링크로 아이가 동의해 건강정보 처리가 다시 시작되면 안 된다
        late = await post("/child-consents/accept", json=accept_body(token))
        assert late.status_code == status.HTTP_410_GONE
        state = (await get(f"/children/{child_id}/consents", headers=headers)).json()["state"]
        assert state["health_agreed"] is False

    async def test_withdraw_also_withdraws_child_self_consent(self) -> None:
        headers = await login("bothwithdraw@example.com")
        child_id = await register(headers, birth_date=birth_date_years_ago(15))
        await post("/child-consents/accept", json=accept_body(await make_link(headers, child_id)))

        await post(f"/children/{child_id}/consents/health/withdraw", headers=headers)

        active = await ChildConsent.filter(child_id=child_id, item=ConsentItem.HEALTH, withdrawn_at__isnull=True)
        assert active == []


class TestTurnedFourteen(TestCase):
    async def test_grace_period_after_turning_14(self) -> None:
        birthday_14 = date(2026, 12, 1)
        child = Child(
            name="서아",
            birth_date=date(2012, 12, 1),
            created_at=datetime(2025, 3, 1, tzinfo=config.TIMEZONE),  # 만 12세에 등록
        )
        guardian_health = ChildConsent(item=ConsentItem.HEALTH, subject=ConsentSubject.GUARDIAN, withdrawn_at=None)
        confirmed = ChildConsent(
            item=ConsentItem.GUARDIAN, subject=ConsentSubject.GUARDIAN, withdrawn_at=None, confirmed_at=now()
        )
        assert fourteenth_birthday(child.birth_date) == birthday_14

        before = state_of(child, [guardian_health, confirmed], today=birthday_14 - timedelta(days=1))
        assert (before.child_consent_required, before.can_register_prescription) == (False, True)

        within = state_of(child, [guardian_health], today=birthday_14 + timedelta(days=GRACE_DAYS))
        assert within.grace_until == birthday_14 + timedelta(days=GRACE_DAYS)
        assert within.can_register_prescription is True

        after = state_of(child, [guardian_health], today=birthday_14 + timedelta(days=GRACE_DAYS + 1))
        assert after.can_register_prescription is False  # 새 처방 올리기만 막는다

        child_health = ChildConsent(item=ConsentItem.HEALTH, subject=ConsentSubject.CHILD, withdrawn_at=None)
        agreed = state_of(child, [guardian_health, child_health], today=birthday_14 + timedelta(days=90))
        assert (agreed.child_agreed, agreed.grace_until, agreed.can_register_prescription) == (True, None, True)

    async def test_child_registered_before_consent_records_gets_grace(self) -> None:
        # 마이그레이션 13이 채운 아이: 만 15세에 등록했어도 만 14세 안내를 본 적이 없으니 바로 막지 않는다
        today = date(2026, 12, 9)
        child = Child(
            name="하준",
            birth_date=date(2010, 5, 1),
            created_at=datetime(2026, 11, 20, tzinfo=config.TIMEZONE),
        )
        legacy = [
            ChildConsent(item=item, subject=ConsentSubject.GUARDIAN, version=PRE_CONSENT_VERSION, withdrawn_at=None)
            for item in ConsentItem
        ]

        not_yet = state_of(child, legacy, today=today)
        assert (not_yet.grace_until, not_yet.can_register_prescription) == (
            today + timedelta(days=GRACE_DAYS),
            True,
        )

        # 알림을 보낸 날부터 유예를 센다
        child.age14_notified_at = datetime(2026, 12, 9, 9, 0, tzinfo=config.TIMEZONE)
        later = today + timedelta(days=GRACE_DAYS + 1)
        assert state_of(child, legacy, today=later).can_register_prescription is False

        # 같은 아이를 새 화면으로 등록했다면 유예가 없다
        fresh = [
            ChildConsent(item=item, subject=ConsentSubject.GUARDIAN, version="v-test", withdrawn_at=None)
            for item in ConsentItem
        ]
        assert state_of(child, fresh, today=today).can_register_prescription is False

    async def test_notifies_guardian_of_child_registered_before_consent_records(self) -> None:
        headers = await login("legacy14@example.com")
        child_id = await register(headers, name="기존", birth_date=birth_date_years_ago(15))
        await ChildConsent.filter(child_id=child_id).update(version=PRE_CONSENT_VERSION)
        today = date.fromisoformat(birth_date_years_ago(0))

        send = AsyncMock(return_value=PushSendResult(sent=1, expired=0, failed=0))
        with patch("app.services.push.send_to_guardian", send):
            assert await notify_turned_fourteen(today) == 1

        grace_until = today + timedelta(days=GRACE_DAYS)
        assert f"{grace_until.month}월 {grace_until.day}일까지" in send.await_args.args[2]  # type: ignore[union-attr]
        state = (await get(f"/children/{child_id}/consents", headers=headers)).json()["state"]
        assert (state["grace_until"], state["can_register_prescription"]) == (grace_until.isoformat(), True)

    async def test_fourteenth_birthday_matches_age_rule(self) -> None:
        # 나이 계산(international_age)과 같은 날 만 14세가 된다. 2월 29일생도 하루 어긋나지 않는다
        for born in (date(2012, 2, 29), date(2012, 3, 1), date(2011, 12, 31)):
            day = fourteenth_birthday(born)
            assert international_age(born, day) == 14
            assert international_age(born, day - timedelta(days=1)) == 13

    async def test_notifies_guardian_once_when_child_turns_14(self) -> None:
        headers = await login("birthday@example.com")
        today = date.fromisoformat(birth_date_years_ago(0))
        turned = await register(headers, name="생일", birth_date=birth_date_years_ago(14))
        from_start = await register(headers, name="처음부터", birth_date=birth_date_years_ago(15))
        await register(headers, name="어린", birth_date=birth_date_years_ago(10))
        # '생일'은 만 13세일 때 등록한 것으로 둔다
        await Child.filter(id=turned).update(created_at=now() - timedelta(days=400))

        send = AsyncMock(return_value=PushSendResult(sent=1, expired=0, failed=0))
        with patch("app.services.push.send_to_guardian", send):
            first = await notify_turned_fourteen(today)
            second = await notify_turned_fourteen(today)

        assert (first, second) == (1, 0)
        send.assert_awaited_once()
        assert "생일 만 14세가 됐어요" in send.await_args.args[2]  # type: ignore[union-attr]
        assert (await Child.get(id=turned)).age14_notified_at is not None
        # 처음부터 만 14세 이상으로 등록한 아이는 알리지 않고 표시만 한다
        assert (await Child.get(id=from_start)).age14_notified_at is not None
