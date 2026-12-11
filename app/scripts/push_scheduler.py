"""복약 알림 자동 발송 스케줄러 (웹 푸시 4단계). 매분 '보낼 시각이 지났는데 안 보낸' 알림을 보낸다.

FastAPI 서버와 따로, 프로세스 하나에서만 실행한다 (서버는 워커 3개라 서버 안에 넣으면 알림이 3번 간다).
규칙은 app/services/push_scheduler.py 참고.

로컬 (서버와 다른 터미널에서):
    uv run --env-file .env python -m app.scripts.push_scheduler
    uv run --env-file .env python -m app.scripts.push_scheduler --once   # 한 번만 돌고 끝 (확인용)
Docker: docker-compose.yml의 push-scheduler 서비스
"""

import argparse
import asyncio
import logging
import signal

from tortoise import Tortoise

from app.core.db.databases import TORTOISE_ORM
from app.services.push_scheduler import now_kst, run_once

logger = logging.getLogger("push_scheduler")


async def tick(first: bool = False) -> None:
    try:
        result = await run_once(sync=True if first else None)  # 시작하자마자 알림 행부터 맞춘다
    except Exception:  # noqa: BLE001 — 한 번 실패해도 다음 분에 다시 돈다 (DB 잠깐 끊김 등)
        logger.exception("복약 알림 스케줄러 실행 중 오류")
        return
    if result.synced or result.sent or result.failed or result.skipped_no_subscription or result.age14_notified:
        logger.info(
            "알림 행 생성 %d, 보냄 %d, 구독 없음 %d, 실패 %d, 만 14세 동의 알림 %d",
            result.synced,
            result.sent,
            result.skipped_no_subscription,
            result.failed,
            result.age14_notified,
        )


async def main(once: bool) -> None:
    await Tortoise.init(config=TORTOISE_ORM)
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, stop.set)  # Ctrl+C·docker stop이면 지금 분을 마치고 끝낸다
    logger.info("복약 알림 스케줄러 시작 (매분, KST)")
    first = True
    try:
        while True:
            await tick(first)
            first = False
            if once:
                break
            wait = 60 - now_kst().second + 1  # 다음 분 1초에 깨어난다
            try:
                await asyncio.wait_for(stop.wait(), timeout=wait)
                break
            except TimeoutError:
                continue
    finally:
        await Tortoise.close_connections()
        logger.info("복약 알림 스케줄러 종료")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="[%(asctime)s] [%(levelname)s] [%(name)s] %(message)s")
    parser = argparse.ArgumentParser(description="복약 알림 자동 발송 스케줄러")
    parser.add_argument("--once", action="store_true", help="한 번만 실행하고 끝낸다")
    asyncio.run(main(parser.parse_args().once))
