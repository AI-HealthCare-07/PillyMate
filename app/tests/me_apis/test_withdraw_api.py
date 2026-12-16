"""DELETE /me 회원 탈퇴 (테스트용 MySQL DB 'test', 사진은 임시 폴더 로컬 저장소).

- 비밀번호를 다시 확인하고, 보호자·자녀·처방·약·가이드·복약 알림·복약 기록·푸시 구독과 원본 사진을 모두 지운다.
- 다른 보호자의 데이터는 그대로. 비밀번호가 틀리면 400이고 아무것도 지우지 않는다(401이면 화면이 로그아웃시킨다).
- 탈퇴 뒤 기존 토큰은 401, 같은 이메일로 새로 가입하면 빈 새 계정.
- DB 삭제 중 오류가 나면 트랜잭션으로 모두 그대로 남는다. 사진 삭제가 실패해도 탈퇴는 되고, 고아 사진 정리가 지운다.
- 시연용 데모 계정은 탈퇴할 수 없다(403).
"""

import os
import tempfile
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import Mock, patch

import pytest
from httpx import ASGITransport, AsyncClient
from starlette import status
from tortoise.timezone import now as tz_now

from app.core import config
from app.core.storage.local import LocalImageStorage
from app.main import app
from app.models.children import Child
from app.models.guardian_consents import GuardianConsent
from app.models.guardians import Guardian
from app.models.guides import Guide
from app.models.medication_alarms import MedicationAlarm
from app.models.medication_dose_logs import MedicationDoseLog
from app.models.medications import Medication
from app.models.prescriptions import Prescription
from app.models.push_tokens import PushToken
from app.models.signup_email_codes import SignupEmailCode
from app.scripts.seed_prescription import confirm_body_example
from app.services import prescription_image
from app.services.guardians import withdraw_guardian
from app.tests.auth_apis.helpers import verified_signup_payload
from app.tests.prescription_apis.test_prescription_guide_apis import (
    PASSWORD,
    PrescriptionApiBase,
    offline_generate_guide,
)

DELETE_IMAGE = "app.services.children.delete_image"


def client() -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


async def leftover_code(email: str) -> None:
    """가입 직전에 보낸 인증번호 줄이 가입 뒤에 남은 경우 (가입은 그 이메일 줄을 지우므로 직접 만든다)."""
    await SignupEmailCode.create(email=email, salt="s", code_hash="h", expires_at=tz_now())


class TestWithdrawApi(PrescriptionApiBase):
    async def asyncSetUp(self) -> None:
        await super().asyncSetUp()
        self._dir = tempfile.TemporaryDirectory()
        self.storage = LocalImageStorage(base_dir=self._dir.name)

    async def asyncTearDown(self) -> None:
        self._dir.cleanup()
        await super().asyncTearDown()

    async def full_account(self, c: AsyncClient, email: str) -> tuple[dict[str, str], Guardian, Prescription, Path]:
        """처방 확정 + 가이드 + 복약 알림·기록 + 푸시 구독 + 원본 사진이 있는 보호자."""
        headers, p, meds = await self.prepare(c, email)
        base = f"/api/v1/prescriptions/{p.id}"
        assert (await c.put(f"{base}/confirm", json=confirm_body_example(meds), headers=headers)).status_code == 200
        with patch("app.services.prescriptions.generate_guide", offline_generate_guide):
            assert (await c.post(f"{base}/guide", headers=headers)).status_code == 201
        assert (await c.get(f"/api/v1/children/{p.child_id}/alarms", headers=headers)).status_code == 200
        today = datetime.now(tz=config.TIMEZONE).date()
        await MedicationDoseLog.create(medication_id=meds[0].id, dose_date=today, slot="아침", is_taken=True)
        guardian = await Guardian.get(email=email)
        await PushToken.create(guardian=guardian, token=f"https://push.example/{email}", p256dh="k", auth="a")
        key = self.storage.upload_image(child_id=p.child_id, data=b"photo", content_type="image/png")
        await Prescription.filter(id=p.id).update(image_storage_key=key)
        await leftover_code(email)
        return headers, guardian, p, Path(self._dir.name) / key

    async def counts(self, guardian_id: int, email: str) -> dict[str, int]:
        return {
            "guardian": await Guardian.filter(id=guardian_id).count(),
            "child": await Child.filter(guardian_id=guardian_id).count(),
            "prescription": await Prescription.filter(child__guardian_id=guardian_id).count(),
            "medication": await Medication.filter(prescription__child__guardian_id=guardian_id).count(),
            "guide": await Guide.filter(prescription__child__guardian_id=guardian_id).count(),
            "alarm": await MedicationAlarm.filter(medication__prescription__child__guardian_id=guardian_id).count(),
            "dose_log": await MedicationDoseLog.filter(
                medication__prescription__child__guardian_id=guardian_id
            ).count(),
            "push_token": await PushToken.filter(guardian_id=guardian_id).count(),
            "guardian_consent": await GuardianConsent.filter(guardian_id=guardian_id).count(),
            "signup_email_code": await SignupEmailCode.filter(email=email).count(),
        }

    async def test_withdraw_deletes_everything_and_keeps_others(self) -> None:
        async with client() as c:
            headers, me, _, photo = await self.full_account(c, "leave@example.com")
            _, other, _, other_photo = await self.full_account(c, "stay@example.com")
            before = await self.counts(me.id, me.email)
            other_before = await self.counts(other.id, other.email)
            with patch(DELETE_IMAGE, self.storage.delete_image):
                res = await c.request("DELETE", "/api/v1/me", json={"password": PASSWORD}, headers=headers)

        assert res.status_code == status.HTTP_204_NO_CONTENT, res.text
        assert all(before.values()), before  # 지울 데이터가 실제로 있었는지
        assert set((await self.counts(me.id, me.email)).values()) == {0}
        assert not photo.exists()
        assert await self.counts(other.id, other.email) == other_before
        assert other_photo.exists()

    async def test_wrong_or_missing_password_deletes_nothing(self) -> None:
        async with client() as c:
            headers, me, _, photo = await self.full_account(c, "wrong@example.com")
            before = await self.counts(me.id, me.email)
            wrong = await c.request("DELETE", "/api/v1/me", json={"password": "not-my-password"}, headers=headers)
            missing = await c.request("DELETE", "/api/v1/me", json={}, headers=headers)
            no_token = await c.request("DELETE", "/api/v1/me", json={"password": PASSWORD})
            still = await c.get("/api/v1/me", headers=headers)

        assert wrong.status_code == status.HTTP_400_BAD_REQUEST
        assert wrong.json() == {"detail": "비밀번호가 맞지 않아요."}
        assert missing.status_code == status.HTTP_400_BAD_REQUEST
        assert no_token.status_code == status.HTTP_401_UNAUTHORIZED
        assert still.status_code == status.HTTP_200_OK  # 틀려도 로그아웃되지 않음
        assert await self.counts(me.id, me.email) == before
        assert photo.exists()

    async def test_old_token_is_rejected_and_same_email_can_join_again(self) -> None:
        async with client() as c:
            headers, me, p, _ = await self.full_account(c, "again@example.com")
            with patch(DELETE_IMAGE, self.storage.delete_image):
                await c.request("DELETE", "/api/v1/me", json={"password": PASSWORD}, headers=headers)
            old = [
                (await c.get(path, headers=headers)).status_code
                for path in ("/api/v1/me", "/api/v1/children", f"/api/v1/prescriptions/{p.id}")
            ]
            joined = await c.post(
                "/api/v1/auth/signup", json=await verified_signup_payload(email="again@example.com", password=PASSWORD)
            )
            login = await c.post("/api/v1/auth/login", json={"email": "again@example.com", "password": PASSWORD})
            new_headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
            children = await c.get("/api/v1/children", headers=new_headers)

        assert old == [status.HTTP_401_UNAUTHORIZED] * 3
        assert joined.status_code == status.HTTP_201_CREATED, joined.text
        assert joined.json()["guardian_id"] != me.id
        assert children.json() == []

    async def test_photo_delete_failure_still_withdraws_and_orphan_cleanup_removes_it(self) -> None:
        async with client() as c:
            headers, me, _, photo = await self.full_account(c, "photo-fail@example.com")
            with patch(DELETE_IMAGE, Mock(side_effect=RuntimeError("storage down"))):
                res = await c.request("DELETE", "/api/v1/me", json={"password": PASSWORD}, headers=headers)

        assert res.status_code == status.HTTP_204_NO_CONTENT
        assert await Guardian.filter(id=me.id).count() == 0
        assert photo.exists()  # 지우지 못한 사진은 남고
        old = (datetime.now() - timedelta(days=2)).timestamp()
        os.utime(photo, (old, old))
        with patch.object(prescription_image, "get_image_storage", return_value=self.storage):
            assert await prescription_image.cleanup_orphan_images() == 1  # 고아 사진 정리가 지운다
        assert not photo.exists()

    async def test_db_failure_rolls_back_everything(self) -> None:
        async with client() as c:
            _, me, _, photo = await self.full_account(c, "rollback@example.com")
        before = await self.counts(me.id, me.email)

        async def fail_midway(guardian: Guardian, *args, **kwargs) -> None:
            await Child.filter(guardian_id=guardian.id).delete()  # 일부를 지운 뒤 실패
            raise RuntimeError("db down")

        delete = Mock()
        with patch.object(Guardian, "delete", fail_midway), patch(DELETE_IMAGE, delete):
            with pytest.raises(RuntimeError):
                await withdraw_guardian(await Guardian.get(id=me.id), PASSWORD)

        assert await self.counts(me.id, me.email) == before
        assert photo.exists()
        delete.assert_not_called()  # DB가 실패하면 사진도 지우지 않음

    async def test_withdraw_removes_signup_codes(self) -> None:
        async with client() as c:
            headers = await self.login(c, "codes@example.com")
            await self.login(c, "keep@example.com")
            await leftover_code("codes@example.com")
            await leftover_code("keep@example.com")
            assert await SignupEmailCode.filter(email="codes@example.com").count() == 1
            res = await c.request("DELETE", "/api/v1/me", json={"password": PASSWORD}, headers=headers)

        assert res.status_code == status.HTTP_204_NO_CONTENT, res.text
        assert await SignupEmailCode.filter(email="codes@example.com").count() == 0
        assert await SignupEmailCode.filter(email="keep@example.com").count() == 1

    async def test_demo_account_cannot_withdraw(self) -> None:
        async with client() as c:
            headers = await self.login(c, config.DEMO_GUARDIAN_EMAIL)
            res = await c.request("DELETE", "/api/v1/me", json={"password": PASSWORD}, headers=headers)

        assert res.status_code == status.HTTP_403_FORBIDDEN
        assert await Guardian.filter(email=config.DEMO_GUARDIAN_EMAIL.lower()).exists()

    async def test_kakao_withdraw_success(self):
        from unittest.mock import AsyncMock

        from app.models.social_accounts import SocialAccount

        async with client() as c:
            headers, me, _, _ = await self.full_account(c, "kakao-leave@example.com")
            await SocialAccount.create(
                guardian=me,
                provider="kakao",
                provider_user_id="90001",
            )

            with patch(
                "app.services.guardians.KakaoAuthService.unlink_user",
                new_callable=AsyncMock,
            ) as unlink:
                with patch(DELETE_IMAGE, self.storage.delete_image):
                    res = await c.request(
                        "DELETE",
                        "/api/v1/me",
                        json={"password": PASSWORD},
                        headers=headers,
                    )
                unlink.assert_awaited_once_with("90001")

            assert res.status_code == 204
            assert not await Guardian.filter(id=me.id).exists()
            assert not await SocialAccount.filter(provider_user_id="90001").exists()

    async def test_kakao_withdraw_failure(self):
        from unittest.mock import AsyncMock

        from fastapi import HTTPException

        from app.models.social_accounts import SocialAccount

        async with client() as c:
            headers, me, _, _ = await self.full_account(c, "kakao-fail@example.com")
            await SocialAccount.create(
                guardian=me,
                provider="kakao",
                provider_user_id="90002",
            )

            with patch(
                "app.services.guardians.KakaoAuthService.unlink_user",
                new_callable=AsyncMock,
            ) as unlink:
                unlink.side_effect = HTTPException(status_code=502)
                res = await c.request(
                    "DELETE",
                    "/api/v1/me",
                    json={"password": PASSWORD},
                    headers=headers,
                )

            assert res.status_code == 502
            assert await Guardian.filter(id=me.id).exists()
            assert await SocialAccount.filter(provider_user_id="90002").exists()

    async def test_kakao_withdraw_wrong_password(self):
        from unittest.mock import AsyncMock

        from app.models.social_accounts import SocialAccount

        async with client() as c:
            headers, me, _, _ = await self.full_account(c, "kakao-wrong@example.com")
            await SocialAccount.create(
                guardian=me,
                provider="kakao",
                provider_user_id="90003",
            )

            with patch(
                "app.services.guardians.KakaoAuthService.unlink_user",
                new_callable=AsyncMock,
            ) as unlink:
                res = await c.request(
                    "DELETE",
                    "/api/v1/me",
                    json={"password": "wrong-password"},
                    headers=headers,
                )
                unlink.assert_not_awaited()

            assert res.status_code == 400
            assert await Guardian.filter(id=me.id).exists()
            assert await SocialAccount.filter(provider_user_id="90003").exists()
