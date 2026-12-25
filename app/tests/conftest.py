import asyncio
from collections.abc import Generator
from pathlib import Path
from typing import Any
from unittest.mock import Mock, patch

import pytest
import pytest_asyncio
from _pytest.fixtures import FixtureRequest
from tortoise import generate_config
from tortoise.contrib.test import finalizer, initializer

from app.core import config
from app.core.db.databases import TORTOISE_APP_MODELS

TEST_BASE_URL = "http://test"
TEST_DB_LABEL = "models"
TEST_DB_TZ = "Asia/Seoul"


def get_test_db_config() -> dict[str, Any]:
    tortoise_config = generate_config(
        db_url=f"mysql://{config.DB_USER}:{config.DB_PASSWORD}@{config.DB_HOST}:{config.DB_PORT}/test",
        app_modules={TEST_DB_LABEL: TORTOISE_APP_MODELS},
        connection_label=TEST_DB_LABEL,
        testing=True,
    )
    tortoise_config["timezone"] = TEST_DB_TZ

    return tortoise_config


@pytest.fixture(scope="session", autouse=True)
def initialize(request: FixtureRequest) -> Generator[None, None]:
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    with patch("tortoise.contrib.test.getDBConfig", Mock(return_value=get_test_db_config())):
        initializer(modules=TORTOISE_APP_MODELS)
    yield
    finalizer()
    loop.close()


@pytest_asyncio.fixture(autouse=True, scope="session")  # type: ignore[type-var]
def event_loop() -> None:
    pass


@pytest.fixture(autouse=True)
def no_real_mail(monkeypatch: pytest.MonkeyPatch) -> None:
    """로컬 .env에 SMTP가 있어도 테스트가 실제 메일을 보내지 않게 한다(CI와 같은 조건).

    메일 내용을 보는 테스트는 patch("app.services.<모듈>.send_mail", ...)을 따로 쓴다.
    """
    from app.services import mailer

    monkeypatch.setattr(config, "SMTP_HOST", "")
    monkeypatch.setattr(mailer, "_send", Mock())  # 만일을 위한 이중 차단


@pytest.fixture(autouse=True)
def no_prefetched_mfds_sources(monkeypatch: pytest.MonkeyPatch) -> None:
    """app/data의 미리 받은 식약처 원문 파일이 있어도 테스트 결과가 그 파일에 따라 바뀌지 않게, 기본은 빈 파일로 본다.

    미리 받은 파일을 시험하는 테스트는 unreviewed_references(prefetched=...)·load_prefetched(path)로 직접 넣는다.
    """
    from app.services.guide import unreviewed_drug_reference

    monkeypatch.setattr(unreviewed_drug_reference, "default_prefetched", unreviewed_drug_reference.PrefetchedSources)


@pytest.fixture(autouse=True)
def no_dur_redis(monkeypatch: pytest.MonkeyPatch) -> None:
    """DUR 결과를 로컬 Redis에 쓰거나 읽지 않는다. Redis를 시험하는 테스트는 _redis를 가짜로 바꾼다."""
    from app.services import dur_api

    monkeypatch.setattr(dur_api, "_redis", lambda: None)


@pytest.fixture(autouse=True)
def no_login_attempts_redis(monkeypatch: pytest.MonkeyPatch) -> None:
    """로그인 시도 횟수를 실제 Redis에 남기지 않는다. 제한을 시험하는 테스트는 _client를 가짜로 바꾼다."""
    from app.services import login_attempts

    monkeypatch.setattr(login_attempts, "_client", lambda: None)


@pytest.fixture(autouse=True)
def no_dur_combination_table(monkeypatch: pytest.MonkeyPatch) -> None:
    """app/data의 DUR 병용금기 표(Git에 넣지 않음)가 로컬에 있어도 테스트가 그 파일에 따라 바뀌지 않게, 기본은 표 없음으로 본다.

    DUR을 시험하는 테스트는 작은 표를 dur_combination.load_table(path)로 만들어 default_table에 직접 넣는다.
    """
    from app.services.guide import dur_combination

    monkeypatch.setattr(dur_combination, "default_table", lambda: None)


@pytest.fixture(autouse=True)
def no_real_mfds_lookup(monkeypatch: pytest.MonkeyPatch) -> None:
    """config가 .env를 읽어 MFDS_API_KEY가 있어도, 테스트에서는 식약처 API를 부르지 않는다."""
    from app.services.guide import unreviewed_drug_reference

    monkeypatch.setattr(unreviewed_drug_reference, "lookup_enabled", lambda: False)


@pytest.fixture(autouse=True)
def isolated_mfds_source_cache(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """워커가 공유하는 식약처 원문 파일을 테스트마다 따로 둔다."""
    from app.services.guide import unreviewed_drug_reference

    monkeypatch.setattr(unreviewed_drug_reference, "SOURCE_CACHE_DIR", tmp_path / "pillymate_mfds_sources")
