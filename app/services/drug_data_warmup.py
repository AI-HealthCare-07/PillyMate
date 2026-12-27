"""서버가 켜질 때 약 허가정보 파일(app/data/drug_permit.csv)을 미리 읽어 둔다.

약효 조회(drug_lookup)와 허가 성분 색인(permit_ingredient_index)은 처음 쓸 때 파일을 한 번 읽고 기억한다.
운영 서버에서는 이 첫 읽기가 합쳐서 4~5초 걸려, 서버를 다시 켠 뒤 프로세스(uvicorn worker)마다 처음 홈을 연 보호자가 기다렸다.
요청을 받기 전에 읽으면 그 시간이 서버를 켜는 때로 옮겨진다. 어차피 쓰면서 모두 읽는 파일이라 메모리는 더 쓰지 않는다.
"""

from __future__ import annotations

import logging
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from starlette.concurrency import run_in_threadpool

from app.services.drug_lookup import get_drug_index
from app.services.guide.permit_ingredient_index import default_permit_index

logger = logging.getLogger(__name__)


def warm_drug_data() -> None:
    """실패해도 서버는 켜진다. 그때는 예전처럼 처음 쓸 때 다시 읽는다."""
    started = time.monotonic()
    for load in (get_drug_index, default_permit_index):
        try:
            load()
        except Exception:  # noqa: BLE001 — 미리 읽기일 뿐이라 서버가 켜지는 것을 막지 않는다
            logger.exception("약 허가정보 미리 읽기 실패 (%s)", load.__name__)
    logger.info("약 허가정보를 미리 읽었어요 (%.1f초)", time.monotonic() - started)


@asynccontextmanager
async def drug_data_warmup_lifespan(_app: object) -> AsyncIterator[None]:
    await run_in_threadpool(warm_drug_data)
    yield
