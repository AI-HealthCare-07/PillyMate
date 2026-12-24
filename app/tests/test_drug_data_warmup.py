"""서버가 켜질 때 약 허가정보를 미리 읽는지 (첫 홈 화면이 4~5초 기다리던 문제)."""

import pytest

from app import main
from app.services import drug_data_warmup as warmup


def _loader(name: str, calls: list[str], error: Exception | None = None):
    def load() -> None:
        calls.append(name)
        if error:
            raise error

    load.__name__ = name
    return load


@pytest.mark.asyncio
async def test_app_startup_reads_both_files_before_serving(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []
    monkeypatch.setattr(warmup, "get_drug_index", _loader("drug", calls))
    monkeypatch.setattr(warmup, "default_permit_index", _loader("permit", calls))
    monkeypatch.setattr(main.config, "PRESCRIPTION_IMAGE_CLEANUP_INTERVAL_SECONDS", 0)
    monkeypatch.setattr(main.config, "SIGNUP_CODE_CLEANUP_INTERVAL_SECONDS", 0)

    async with main.cleanup_lifespan(main.app):
        assert calls == ["drug", "permit"]


@pytest.mark.asyncio
async def test_failed_read_does_not_stop_startup(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []
    monkeypatch.setattr(warmup, "get_drug_index", _loader("drug", calls, ValueError("깨진 파일")))
    monkeypatch.setattr(warmup, "default_permit_index", _loader("permit", calls))

    async with warmup.drug_data_warmup_lifespan(None):
        assert calls == ["drug", "permit"]  # 하나가 실패해도 나머지는 읽는다
