"""원본 사진은 OCR부터 처방 확인(7번 확정)까지만 보관한다.

- 확정이 저장된 직후 실제 사진을 지우고, 지운 뒤에만 image_storage_key를 NULL로 바꾼다.
- 확정이 실패하면 사진을 지우지 않는다.
- 사진 삭제가 실패하면 키를 남겨 두고, 다시 확정하거나 가이드를 만들 때 다시 지운다.
- 확정한 처방은 키가 남아 있어도 상세(6번)에서 사진 주소를 주지 않는다.
- 자동 정리: 삭제 실패 재시도, 확정하지 않은 사진 7일 뒤 삭제. 이 기능 전에 올린 기존 사진도 같은 기준으로 지우고,
  처방·약·가이드·복약 기록은 그대로 둔다.
- 고아 사진 정리: DB가 가리키지 않고 저장한 지 24시간이 지난 처방 사진만 지운다(지우기 직전 DB 재확인,
  DB 조회 실패 시 지우지 않음, 삭제 실패는 다음 정리에서 다시). S3도 목록으로 정리하고, 목록 기능이 없는 저장소는 건너뛴다.
로컬 저장소는 임시 폴더에 실제 파일을 만들어 지워지는지 보고, S3는 가짜 boto3 클라이언트로 delete_object 호출을 본다.
"""

import asyncio
import os
import tempfile
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, Mock, patch

import pytest
from botocore.exceptions import (  # type: ignore[import-untyped]
    ClientError,
    ConnectionClosedError,
    EndpointConnectionError,
    ReadTimeoutError,
)
from httpx import ASGITransport, AsyncClient
from starlette import status

from app.core.storage.local import LocalImageStorage
from app.core.storage.s3 import S3ImageStorage
from app.main import app
from app.models.guides import Guide
from app.models.medication_dose_logs import MedicationDoseLog
from app.models.medications import Medication
from app.models.prescriptions import Prescription, PrescriptionStatus
from app.scripts.seed_prescription import confirm_body_example
from app.services import prescription_image as image_module
from app.tests.prescription_apis.test_prescription_guide_apis import PrescriptionApiBase, offline_generate_guide

DELETE = "app.services.prescription_image.delete_image"
NOW = datetime.fromisoformat("2026-12-10T12:00:00+09:00")


def client() -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


class PhotoTestBase(PrescriptionApiBase):
    """임시 폴더 로컬 저장소에 실제 사진 파일을 두고 시험한다 (테스트가 없는 공통 준비)."""

    async def asyncSetUp(self) -> None:
        await super().asyncSetUp()
        self._dir = tempfile.TemporaryDirectory()
        self.storage = LocalImageStorage(base_dir=self._dir.name)

    async def asyncTearDown(self) -> None:
        self._dir.cleanup()
        await super().asyncTearDown()

    async def with_photo(self, p: Prescription) -> tuple[str, Path]:
        """임시 폴더에 실제 사진 파일을 만들고 처방에 그 키를 붙인다."""
        key = self.storage.upload_image(child_id=p.child_id, data=b"\x89PNG photo", content_type="image/png")
        await Prescription.filter(id=p.id).update(image_storage_key=key)
        path = Path(self._dir.name) / key
        assert path.exists()
        return key, path


class TestPrescriptionImageCleanup(PhotoTestBase):
    async def test_confirm_deletes_local_photo_then_clears_key(self) -> None:
        async with client() as c:
            headers, p, meds = await self.prepare(c, "img-ok@example.com")
            _, path = await self.with_photo(p)
            with patch(DELETE, self.storage.delete_image):
                res = await c.put(
                    f"/api/v1/prescriptions/{p.id}/confirm", json=confirm_body_example(meds), headers=headers
                )
                detail = await c.get(f"/api/v1/prescriptions/{p.id}", headers=headers)

        assert res.status_code == status.HTTP_200_OK, res.text
        assert not path.exists()  # 실제 파일이 지워짐
        assert (await Prescription.get(id=p.id)).image_storage_key is None
        assert detail.json()["image_url"] is None

    async def test_failed_confirm_keeps_photo(self) -> None:
        async with client() as c:
            headers, p, meds = await self.prepare(c, "img-fail@example.com")
            key, path = await self.with_photo(p)
            with patch(DELETE, self.storage.delete_image):
                # 병명은 필수가 아니라서(2026-12-21) 약 이름을 비워 400을 낸다
                no_name = confirm_body_example(meds)
                no_name["medications"] = [{**no_name["medications"][0], "name": " "}, *no_name["medications"][1:]]
                missing = await c.put(f"/api/v1/prescriptions/{p.id}/confirm", json=no_name, headers=headers)
                empty = await c.put(
                    f"/api/v1/prescriptions/{p.id}/confirm",
                    json=confirm_body_example(meds) | {"medications": []},
                    headers=headers,
                )

        assert missing.status_code == status.HTTP_400_BAD_REQUEST
        assert empty.status_code == 422
        stored = await Prescription.get(id=p.id)
        assert stored.status == PrescriptionStatus.OCR_DONE
        assert stored.image_storage_key == key and path.exists()

    async def test_delete_failure_keeps_key_and_guide_creation_retries(self) -> None:
        async with client() as c:
            headers, p, meds = await self.prepare(c, "img-retry@example.com")
            key, path = await self.with_photo(p)
            base = f"/api/v1/prescriptions/{p.id}"
            with patch(DELETE, Mock(side_effect=RuntimeError("storage down"))):
                confirmed = await c.put(f"{base}/confirm", json=confirm_body_example(meds), headers=headers)
                detail = await c.get(base, headers=headers)
            kept = (await Prescription.get(id=p.id)).image_storage_key

            with (
                patch(DELETE, self.storage.delete_image),
                patch("app.services.prescriptions.generate_guide", offline_generate_guide),
            ):
                guide = await c.post(f"{base}/guide", headers=headers)

        assert confirmed.status_code == status.HTTP_200_OK, confirmed.text  # 사진 삭제 실패는 확정을 막지 않음
        assert kept == key  # 다시 지울 수 있게 경로를 남김
        assert detail.json()["image_url"] is None  # 확정한 처방은 남은 사진도 보여 주지 않음
        assert guide.status_code == status.HTTP_201_CREATED, guide.text  # 사진 없이 가이드 생성
        assert not path.exists()
        assert (await Prescription.get(id=p.id)).image_storage_key is None
        assert await Guide.filter(prescription_id=p.id).exists()

    async def test_reconfirm_retries_delete(self) -> None:
        async with client() as c:
            headers, p, meds = await self.prepare(c, "img-reconfirm@example.com")
            _, path = await self.with_photo(p)
            url = f"/api/v1/prescriptions/{p.id}/confirm"
            with patch(DELETE, Mock(side_effect=RuntimeError("storage down"))):
                await c.put(url, json=confirm_body_example(meds), headers=headers)
            with patch(DELETE, self.storage.delete_image):
                again = await c.put(url, json=confirm_body_example(meds), headers=headers)

        assert again.status_code == status.HTTP_200_OK, again.text
        assert not path.exists()
        assert (await Prescription.get(id=p.id)).image_storage_key is None

    async def test_guide_retry_after_failure_without_photo(self) -> None:
        def boom(*_args, **_kwargs):
            raise RuntimeError("guide down")

        async with client() as c:
            headers, p, meds = await self.prepare(c, "img-guide@example.com")
            _, path = await self.with_photo(p)
            base = f"/api/v1/prescriptions/{p.id}"
            with patch(DELETE, self.storage.delete_image):
                await c.put(f"{base}/confirm", json=confirm_body_example(meds), headers=headers)
                with patch("app.services.prescriptions.generate_guide", boom):
                    failed = await c.post(f"{base}/guide", headers=headers)
                with patch("app.services.prescriptions.generate_guide", offline_generate_guide):
                    retried = await c.post(f"{base}/guide", headers=headers)

        assert not path.exists()
        assert failed.status_code == status.HTTP_502_BAD_GATEWAY
        assert retried.status_code == status.HTTP_201_CREATED, retried.text

    async def test_s3_delete_object_then_clear_key(self) -> None:
        s3 = MagicMock()
        storage = S3ImageStorage(bucket="pillymate-test", region="ap-northeast-2", default_expires_in=600, client=s3)
        async with client() as c:
            headers, p, meds = await self.prepare(c, "img-s3@example.com")
            await Prescription.filter(id=p.id).update(image_storage_key="prescriptions/9/abc.png")
            with patch(DELETE, storage.delete_image):
                res = await c.put(
                    f"/api/v1/prescriptions/{p.id}/confirm", json=confirm_body_example(meds), headers=headers
                )

        assert res.status_code == status.HTTP_200_OK, res.text
        s3.delete_object.assert_called_once_with(Bucket="pillymate-test", Key="prescriptions/9/abc.png")
        assert (await Prescription.get(id=p.id)).image_storage_key is None

    async def test_s3_delete_error_keeps_key(self) -> None:
        s3 = MagicMock()
        s3.delete_object.side_effect = RuntimeError("AccessDenied")
        storage = S3ImageStorage(bucket="pillymate-test", region="ap-northeast-2", default_expires_in=600, client=s3)
        async with client() as c:
            headers, p, meds = await self.prepare(c, "img-s3-fail@example.com")
            await Prescription.filter(id=p.id).update(image_storage_key="prescriptions/9/def.png")
            with patch(DELETE, storage.delete_image):
                res = await c.put(
                    f"/api/v1/prescriptions/{p.id}/confirm", json=confirm_body_example(meds), headers=headers
                )

        assert res.status_code == status.HTTP_200_OK, res.text
        assert (await Prescription.get(id=p.id)).image_storage_key == "prescriptions/9/def.png"


class TestAutomaticImageCleanup(PhotoTestBase):
    """서버가 주기적으로 도는 자동 정리 — 삭제 실패 재시도, 확정하지 않은 사진 7일 뒤 삭제(기존 사진도 같은 기준)."""

    async def photo_prescription(self, c: AsyncClient, email: str, created_at: datetime, state: PrescriptionStatus):
        _, p, _ = await self.prepare(c, email)
        key, path = await self.with_photo(p)
        await Prescription.filter(id=p.id).update(created_at=created_at, status=state)
        return p, key, path

    async def run_cleanup(self, current: datetime, delete=None) -> int:
        with patch(DELETE, delete or self.storage.delete_image):
            return await image_module.cleanup_prescription_images(current)

    async def test_retries_confirmed_photo_left_after_failed_delete(self) -> None:
        async with client() as c:
            p, _, path = await self.photo_prescription(c, "auto-retry@example.com", NOW, PrescriptionStatus.CONFIRMED)
        assert await self.run_cleanup(NOW) == 1
        assert not path.exists()
        assert (await Prescription.get(id=p.id)).image_storage_key is None

    async def test_unconfirmed_photo_deleted_after_seven_days_only(self) -> None:
        async with client() as c:
            old, _, old_path = await self.photo_prescription(
                c, "auto-old@example.com", NOW - timedelta(days=7, minutes=1), PrescriptionStatus.OCR_DONE
            )
            fresh, fresh_key, fresh_path = await self.photo_prescription(
                c, "auto-fresh@example.com", NOW - timedelta(days=6, hours=23), PrescriptionStatus.OCR_DONE
            )
        assert await self.run_cleanup(NOW) == 1
        assert not old_path.exists()
        assert (await Prescription.get(id=old.id)).image_storage_key is None
        assert fresh_path.exists()  # 아직 확인할 수 있는 기간
        assert (await Prescription.get(id=fresh.id)).image_storage_key == fresh_key

    async def test_existing_photos_follow_same_policy_and_keep_records(self) -> None:
        """이 기능 전에 올린 오래된 사진도 지운다. 처방·약·가이드·복약 기록은 그대로, 사진과 키만 비운다."""
        long_ago = NOW - timedelta(days=60)
        async with client() as c:
            headers, done, meds = await self.prepare(c, "legacy-guide@example.com")
            base = f"/api/v1/prescriptions/{done.id}"
            with patch("app.services.prescriptions.generate_guide", offline_generate_guide):
                await c.put(f"{base}/confirm", json=confirm_body_example(meds), headers=headers)
                await c.post(f"{base}/guide", headers=headers)
            _, done_path = await self.with_photo(done)  # 정책 전, 가이드를 만든 뒤에도 남아 있던 사진
            await Prescription.filter(id=done.id).update(created_at=long_ago)
            await MedicationDoseLog.create(
                medication_id=meds[0].id, dose_date=long_ago.date(), slot="아침", is_taken=True
            )
            pending, _, pending_path = await self.photo_prescription(
                c, "legacy-pending@example.com", long_ago, PrescriptionStatus.OCR_DONE
            )
        before = await Prescription.get(id=done.id)

        assert await self.run_cleanup(NOW) == 2
        assert not done_path.exists() and not pending_path.exists()
        after = await Prescription.get(id=done.id)
        assert after.image_storage_key is None
        assert (await Prescription.get(id=pending.id)).image_storage_key is None
        assert (after.status, after.diagnosis_user_input) == (
            PrescriptionStatus.GUIDE_DONE,
            before.diagnosis_user_input,
        )
        assert await Medication.filter(prescription_id=done.id).count() == len(meds)
        assert await Guide.filter(prescription_id=done.id).exists()
        assert await MedicationDoseLog.filter(medication_id=meds[0].id).count() == 1
        assert (await Prescription.get(id=pending.id)).status == PrescriptionStatus.OCR_DONE

    async def test_failed_automatic_delete_keeps_key_for_next_turn(self) -> None:
        async with client() as c:
            p, key, path = await self.photo_prescription(c, "auto-fail@example.com", NOW, PrescriptionStatus.CONFIRMED)
        assert await self.run_cleanup(NOW, Mock(side_effect=RuntimeError("storage down"))) == 0
        assert path.exists() and (await Prescription.get(id=p.id)).image_storage_key == key
        assert await self.run_cleanup(NOW) == 1  # 다음 차례에 지움
        assert not path.exists()


class TestOrphanImageCleanup(PhotoTestBase):
    """처방·자녀 삭제 뒤 사진 삭제 실패 등으로 DB 어느 처방도 가리키지 않는 사진 파일 정리 (24시간마다)."""

    def stored(self, child_id: int, age: timedelta) -> tuple[str, Path]:
        """처방 없이 저장소에만 있는 사진 파일. 저장 시각을 age만큼 전으로 둔다."""
        key = self.storage.upload_image(child_id=child_id, data=b"orphan photo", content_type="image/png")
        path = Path(self._dir.name) / key
        stamp = (NOW - age).timestamp()
        os.utime(path, (stamp, stamp))
        return key, path

    async def run_orphan_cleanup(self) -> int:
        with patch("app.services.prescription_image.get_image_storage", return_value=self.storage):
            return await image_module.cleanup_orphan_images(NOW)

    async def test_keeps_referenced_photo_and_deletes_orphan(self) -> None:
        async with client() as c:
            _, p, _ = await self.prepare(c, "orphan-keep@example.com")
            key, kept_path = await self.with_photo(p)
        stamp = (NOW - timedelta(days=3)).timestamp()
        os.utime(kept_path, (stamp, stamp))  # 오래됐지만 처방이 가리키는 정상 사진
        _, orphan_path = self.stored(999, timedelta(hours=25))
        other = Path(self._dir.name) / "prescriptions" / "999" / "memo.txt"  # 키 규칙에 맞지 않는 파일
        other.write_text("x")
        os.utime(other, (stamp, stamp))

        assert await self.run_orphan_cleanup() == 1
        assert not orphan_path.exists()
        assert kept_path.exists() and (await Prescription.get(id=p.id)).image_storage_key == key
        assert other.exists()

    async def test_recent_upload_is_protected(self) -> None:
        """업로드 뒤 OCR·처방 저장 중이라 아직 DB에 키가 없는 사진은 24시간 전에는 지우지 않는다."""
        _, recent_path = self.stored(999, timedelta(hours=23))
        assert await self.run_orphan_cleanup() == 0
        assert recent_path.exists()

    async def test_db_lookup_failure_deletes_nothing(self) -> None:
        _, orphan_path = self.stored(999, timedelta(days=2))
        with patch.object(image_module.Prescription, "filter", side_effect=RuntimeError("db down")):
            assert await self.run_orphan_cleanup() == 0
        assert orphan_path.exists()

    async def test_failed_delete_is_retried_next_run(self) -> None:
        _, orphan_path = self.stored(999, timedelta(days=2))
        with patch.object(self.storage, "delete_image", side_effect=RuntimeError("storage down")):
            assert await self.run_orphan_cleanup() == 0
        assert orphan_path.exists()
        assert await self.run_orphan_cleanup() == 1  # 다음 정리에서 지움
        assert not orphan_path.exists()

    async def test_s3_orphan_is_deleted_and_referenced_photo_kept(self) -> None:
        """S3도 목록(list_objects_v2)으로 고아 사진을 찾아 지운다. 처방이 가리키는 사진은 그대로 둔다."""
        async with client() as c:
            _, p, _ = await self.prepare(c, "orphan-s3@example.com")
        kept = "prescriptions/9/" + "a" * 32 + ".png"
        orphan = "prescriptions/9/" + "b" * 32 + ".png"
        await Prescription.filter(id=p.id).update(image_storage_key=kept)
        old = NOW - timedelta(days=2)
        s3 = MagicMock()
        s3.get_paginator.return_value.paginate.return_value = [
            {"Contents": [{"Key": kept, "LastModified": old}, {"Key": orphan, "LastModified": old}]}
        ]
        storage = S3ImageStorage(bucket="pillymate-test", region="ap-northeast-2", default_expires_in=600, client=s3)
        with patch("app.services.prescription_image.get_image_storage", return_value=storage):
            assert await image_module.cleanup_orphan_images(NOW) == 1
        s3.delete_object.assert_called_once_with(Bucket="pillymate-test", Key=orphan)

    async def test_storage_without_listing_is_skipped(self) -> None:
        """목록 기능이 없는 저장소는 건너뛴다."""
        storage = MagicMock(spec=["upload_image", "get_presigned_url", "delete_image"])
        with patch("app.services.prescription_image.get_image_storage", return_value=storage):
            assert await image_module.cleanup_orphan_images(NOW) == 0
        storage.delete_image.assert_not_called()


async def test_cleanup_runs_without_redis_lock_when_redis_is_unreachable() -> None:
    with patch.object(image_module.config, "REDIS_URL", "redis://127.0.0.1:1/0"):
        assert await image_module._take_turn(image_module.LOCK_KEY, 600) is True


async def test_lifespan_does_not_start_cleanup_when_interval_is_zero() -> None:
    with (
        patch.object(image_module.config, "PRESCRIPTION_IMAGE_CLEANUP_INTERVAL_SECONDS", 0),
        patch.object(image_module, "_cleanup_loop") as loop,
    ):
        async with image_module.image_cleanup_lifespan(None):
            pass
    loop.assert_not_called()


@pytest.mark.parametrize(
    "error",
    [
        ConnectionClosedError(endpoint_url="https://s3.test"),
        ReadTimeoutError(endpoint_url="https://s3.test"),
        EndpointConnectionError(endpoint_url="https://s3.test"),
        ClientError({"Error": {"Code": "AccessDenied"}}, "ListObjectsV2"),
        RuntimeError("storage down"),
    ],
    ids=lambda error: type(error).__name__,
)
async def test_cleanup_loop_keeps_running_after_listing_error(error: Exception) -> None:
    """S3 목록 조회가 어떤 오류로 실패해도 정리 루프는 다음 차례에 다시 돈다 (연결이 끊기면 멈추던 문제, #247 리뷰)."""
    ran_again = asyncio.Event()
    turns = 0

    async def clean_photos() -> int:
        nonlocal turns
        turns += 1
        if turns == 2:
            ran_again.set()
        return 0

    orphans = AsyncMock(side_effect=error)
    with (
        patch.object(image_module, "FIRST_CLEANUP_DELAY_SECONDS", 0),
        patch.object(image_module, "_take_turn", AsyncMock(return_value=True)),
        patch.object(image_module, "cleanup_prescription_images", clean_photos),
        patch.object(image_module, "cleanup_orphan_images", orphans),
    ):
        loop = asyncio.create_task(image_module._cleanup_loop(0))
        try:
            await asyncio.wait_for(ran_again.wait(), timeout=2)
        finally:
            loop.cancel()
            await asyncio.gather(loop, return_exceptions=True)
    orphans.assert_awaited_once()
