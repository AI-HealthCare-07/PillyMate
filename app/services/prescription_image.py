"""처방 원본 사진 정리 — 사진은 OCR부터 보호자의 처방 확인(7번 확정)까지만 보관한다.

- 확정이 DB에 저장된 직후 원본 사진을 지우고, 지운 뒤에만 image_storage_key를 NULL로 바꾼다.
- 확정이 실패하면 이 함수를 부르지 않으므로 사진은 그대로 남는다(보호자가 다시 확인할 수 있게).
- 사진 삭제가 실패하면 키를 그대로 두고, 다시 확정·가이드 생성 때와 자동 정리(아래)에서 다시 지운다.
  저장소 삭제는 이미 없는 사진에도 성공하므로(로컬 missing_ok, S3 delete_object) 여러 번 불러도 안전하다.
- 로컬 저장소·S3 모두 app.core.storage.delete_image 하나로 지운다.

자동 정리 (서버가 켜져 있는 동안 config.PRESCRIPTION_IMAGE_CLEANUP_INTERVAL_SECONDS마다, app.main의 lifespan)
- 확정했는데 키가 남은 처방(삭제 실패, 또는 이 기능 전에 확정·가이드 생성해 사진이 남은 처방) → 지운다.
- 확정하지 않은 처방(OCR_DONE)은 올린 지 7일이 지나면 사진을 지운다(동의 문구: 확인하지 않으면 7일 뒤 삭제).
- 올린 날짜와 관계없이(이 기능 전에 올린 기존 사진도) 같은 기준으로 지운다. 처방·약·가이드·복약 기록은 그대로 두고
  사진 파일과 image_storage_key만 비운다.
- 여러 서버 프로세스가 함께 돌면 Redis 잠금으로 한 번에 하나만 정리한다. Redis에 닿지 않으면 잠금 없이 정리한다(삭제는 여러 번 해도 같다).

고아 사진 정리 (같은 자동 정리 안에서 24시간마다, 잠금은 따로)
- 처방·자녀를 지운 뒤 사진 삭제가 실패했거나, 업로드 뒤 처방이 저장되기 전에 서버가 멈추면
  DB 어느 처방도 가리키지 않는 사진 파일이 남는다. DB 구조를 바꾸지 않고 저장소와 DB를 비교해 지운다.
- 처방 사진 경로(prescriptions/)에서 키 규칙에 맞는 파일만 보고, 저장한 지 24시간이 지난 것만 후보로 삼는다
  (업로드하고 OCR·처방 저장 중인 사진은 몇 초~몇 분이면 DB에 키가 생기므로 지우지 않는다).
- 후보마다 지우기 직전에 DB에서 그 키를 가리키는 처방이 있는지 다시 본다. DB 조회가 실패하면 이번 차례는 지우지 않는다.
- 삭제가 실패한 파일은 그대로 남으므로 다음 차례(24시간 뒤)에 다시 후보가 된다.
- 로컬 저장소와 S3 모두 정리한다(list_images). S3는 IAM에 s3:ListBucket(prefix prescriptions/)이 있어야 하고,
  없으면 목록 조회가 실패해 이번 차례는 로그만 남긴다. 목록 기능이 없는 저장소는 건너뛴다.
"""

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
from datetime import datetime, timedelta

from starlette.concurrency import run_in_threadpool
from tortoise.timezone import now

from app.core import config
from app.core.storage import delete_image, get_image_storage
from app.models.prescriptions import Prescription, PrescriptionStatus

logger = logging.getLogger(__name__)

# 확정하지 않은 처방의 사진 보관 기간 (개인정보 동의: 확인하지 않으면 7일 뒤 삭제)
UNCONFIRMED_RETENTION = timedelta(days=7)
CLEANUP_BATCH = 100  # 한 번에 정리하는 처방 수 (남은 것은 다음 차례에)
FIRST_CLEANUP_DELAY_SECONDS = 60  # 서버가 뜬 직후 바로 돌지 않게
LOCK_KEY = "pillymate:prescription-image-cleanup"
# 고아 사진 정리: 24시간마다, 저장한 지 24시간이 지난 파일만 (업로드·OCR 중인 사진 보호)
ORPHAN_CLEANUP_INTERVAL_SECONDS = 24 * 60 * 60
ORPHAN_MIN_AGE = timedelta(hours=24)
ORPHAN_LOCK_KEY = "pillymate:prescription-image-orphan-cleanup"


async def discard_prescription_image(prescription: Prescription) -> bool:
    """원본 사진을 지우고 키를 비운다. 지울 사진이 없거나 지웠으면 True, 삭제가 실패해 키를 남겼으면 False."""
    key = getattr(prescription, "image_storage_key", None)
    if not key:
        return True
    try:
        await run_in_threadpool(delete_image, key)
    except Exception as error:
        # 예외 문장에는 저장소 주소 등이 들어갈 수 있어서 종류만 남긴다. 키는 남겨 두고 다음에 다시 지운다.
        logger.warning(
            "처방 사진 삭제 실패, 다음에 다시 지워요 (prescription_id=%s): %s", prescription.id, type(error).__name__
        )
        return False
    # 그 사이 다른 요청이 키를 바꿨으면 건드리지 않는다(지운 그 키일 때만 비운다).
    await Prescription.filter(id=prescription.id, image_storage_key=key).update(image_storage_key=None)
    prescription.image_storage_key = None
    return True


async def cleanup_prescription_images(current: datetime | None = None) -> int:
    """삭제 실패로 남은 확정 처방 사진과, 7일 지난 미확정 사진을 지운다. 지운 처방 수."""
    current = current or now()
    uploaded = Prescription.filter(image_storage_key__isnull=False)
    left_after_confirm = await uploaded.filter(
        status__in=[PrescriptionStatus.CONFIRMED, PrescriptionStatus.GUIDE_DONE]
    ).limit(CLEANUP_BATCH)
    expired = await uploaded.filter(
        status=PrescriptionStatus.OCR_DONE, created_at__lt=current - UNCONFIRMED_RETENTION
    ).limit(CLEANUP_BATCH)
    deleted = 0
    for prescription in [*left_after_confirm, *expired]:
        if await discard_prescription_image(prescription):
            deleted += 1
    return deleted


async def cleanup_orphan_images(current: datetime | None = None) -> int:
    """DB 어느 처방도 가리키지 않고 저장한 지 24시간이 지난 사진 파일을 지운다. 지운 파일 수."""
    storage = get_image_storage()
    list_images = getattr(storage, "list_images", None)
    if list_images is None:  # 목록 기능이 없는 저장소는 건너뛴다
        return 0
    current = current or now()
    candidates: list[str] = await run_in_threadpool(list_images, current - ORPHAN_MIN_AGE)
    deleted = 0
    for key in candidates:
        try:
            # 지우기 직전에 다시 본다. 조회가 실패하면 그 사진이 쓰이는지 모르므로 이번 차례는 멈춘다.
            if await Prescription.filter(image_storage_key=key).exists():
                continue
        except Exception as error:
            logger.warning("고아 사진 정리 중 DB 조회 실패, 이번에는 지우지 않아요: %s", type(error).__name__)
            break
        try:
            await run_in_threadpool(storage.delete_image, key)
        except Exception as error:
            logger.warning("고아 사진 삭제 실패, 다음 정리에서 다시 지워요: %s", type(error).__name__)
            continue
        deleted += 1
    return deleted


async def _take_turn(lock_key: str, seconds: int) -> bool:
    """이번 차례에 정리할지. Redis 잠금(seconds보다 조금 짧게 유지)을 잡았거나 Redis에 닿지 않으면 True."""
    try:
        from redis.asyncio import from_url

        client = from_url(config.REDIS_URL, socket_connect_timeout=2, socket_timeout=2)
        try:
            return bool(await client.set(lock_key, "1", nx=True, ex=max(seconds - 5, 1)))
        finally:
            await client.aclose()
    except Exception as error:
        logger.debug("Redis 잠금 없이 사진을 정리해요: %s", type(error).__name__)
        return True


async def _cleanup_loop(interval: int) -> None:
    await asyncio.sleep(FIRST_CLEANUP_DELAY_SECONDS)
    clock = asyncio.get_running_loop()
    next_orphan_check = clock.time()  # 프로세스마다 24시간에 한 번 잠금을 시도한다
    while True:
        try:
            if await _take_turn(LOCK_KEY, interval):
                deleted = await cleanup_prescription_images()
                if deleted:
                    logger.info("처방 원본 사진 %s건을 정리했어요", deleted)
        except Exception:
            logger.exception("처방 원본 사진 자동 정리 실패, 다음 차례에 다시 해요")
        if clock.time() >= next_orphan_check:
            next_orphan_check = clock.time() + ORPHAN_CLEANUP_INTERVAL_SECONDS
            try:
                if await _take_turn(ORPHAN_LOCK_KEY, ORPHAN_CLEANUP_INTERVAL_SECONDS):
                    orphans = await cleanup_orphan_images()
                    if orphans:
                        logger.info("처방이 없는 사진 파일 %s개를 정리했어요", orphans)
            except Exception as error:
                # AWS 오류 문장에는 계정 ID·버킷 이름이 들어 있어서 종류와 코드(AccessDenied 등)만 남긴다.
                # 연결 끊김·시간 초과 오류는 response가 None이라, 빈 값으로 바꿔 읽어야 정리 루프가 멈추지 않는다.
                code = (getattr(error, "response", None) or {}).get("Error", {}).get("Code", "")
                logger.warning("고아 사진 정리 실패, 다음 차례에 다시 해요: %s %s", type(error).__name__, code)
        await asyncio.sleep(interval)


@asynccontextmanager
async def image_cleanup_lifespan(_app: object) -> AsyncIterator[None]:
    """서버가 켜져 있는 동안 사진 자동 정리를 돌린다(DB 연결 뒤, register_tortoise lifespan 안에서)."""
    interval = config.PRESCRIPTION_IMAGE_CLEANUP_INTERVAL_SECONDS
    task = asyncio.create_task(_cleanup_loop(interval)) if interval > 0 else None
    try:
        yield
    finally:
        if task:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task
