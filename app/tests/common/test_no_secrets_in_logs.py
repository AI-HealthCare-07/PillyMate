"""외부 API·저장소가 실패해도 로그에 키·AWS 계정 정보가 남지 않는다 (#247 리뷰)."""

import asyncio
import logging
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import httpx
import pytest
from botocore.exceptions import ClientError  # type: ignore[import-untyped]

from app.core import config
from app.services import (
    drug_efficacy,
    dur_api,
    medication_interactions,
    prescription_deletion,
    prescription_registration,
)

FAKE_KEY = "FAKE-service-key"
ACCESS_DENIED = ClientError(
    {"Error": {"Code": "AccessDenied", "Message": "arn:aws:sts::000000000000:assumed-role/FAKE on FAKE-bucket"}},
    "DeleteObject",
)


@pytest.fixture(autouse=True)
def app_logs_reach_caplog(monkeypatch: pytest.MonkeyPatch) -> None:
    """앱 로거는 위로 전달하지 않아(propagate=False) 그대로는 caplog에 잡히지 않는다."""
    monkeypatch.setattr(logging.getLogger("app"), "propagate", True)


def failing(status: int | None):
    """status로 답하거나, None이면 시간 초과가 나는 가짜 서버."""

    def handle(request: httpx.Request) -> httpx.Response:
        if status is None:
            raise httpx.ReadTimeout("timed out", request=request)
        return httpx.Response(status, text=f"bad key {FAKE_KEY}")

    return httpx.MockTransport(handle)


@pytest.mark.parametrize("status", [200, 403, 500, None], ids=["not_json", "forbidden", "server_error", "timeout"])
async def test_public_data_key_is_not_logged(
    status: int | None, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO)
    monkeypatch.setattr(config, "MFDS_API_KEY", FAKE_KEY)
    monkeypatch.setattr(dur_api, "_load_shared", lambda seqs: None)
    dur_api.clear_cache()
    real_client = httpx.Client
    with patch.object(dur_api.httpx, "Client", lambda **kw: real_client(transport=failing(status))):
        assert medication_interactions._fetch_dur({"999999999"}) is None
    dur_api.clear_cache()

    async with httpx.AsyncClient(transport=failing(status)) as client:
        await drug_efficacy.find_efficacy(client, asyncio.Semaphore(1), f"없는약{status}정")
    assert "DUR 병용금기 확인 실패" in caplog.text and "약효 조회 실패" in caplog.text
    assert FAKE_KEY not in caplog.text


async def test_failed_photo_delete_hides_aws_details(caplog: pytest.LogCaptureFixture) -> None:
    prescription = SimpleNamespace(image_storage_key="prescriptions/1/a.jpg", delete=AsyncMock())
    with (
        patch.object(prescription_registration, "delete_image", side_effect=ACCESS_DENIED),
        patch.object(prescription_deletion, "delete_image", side_effect=ACCESS_DENIED),
    ):
        await prescription_registration._delete_image_quietly("prescriptions/1/a.jpg")
        await prescription_deletion.delete_prescription(prescription)  # type: ignore[arg-type]
    assert caplog.text.count("처방 사진 삭제 실패") == 2 and "ClientError" in caplog.text
    assert "FAKE" not in caplog.text and "000000000000" not in caplog.text
