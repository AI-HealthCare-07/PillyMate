"""웹 푸시 한 건을 보내는 규칙 (app/services/push.py). pywebpush의 webpush를 바꿔 끼워 넘긴 값을 본다."""

import json
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock, patch

import requests
from pywebpush import WebPushException
from tortoise.contrib.test import TestCase

from app.core import config
from app.models.guardians import Guardian
from app.models.push_tokens import PushToken
from app.services.push import send_test_push, send_to_guardian
from app.tests.child_apis.test_child_api import login

ENDPOINT = "https://fcm.googleapis.com/fcm/send/secret-address"


class TestPushSend(TestCase):
    async def asyncSetUp(self) -> None:
        await super().asyncSetUp()
        for name in ("VAPID_PUBLIC_KEY", "VAPID_PRIVATE_KEY", "VAPID_SUBJECT"):
            patcher = patch.object(config, name, "test")
            patcher.start()
            self.addCleanup(patcher.stop)

    async def guardian(self, devices: int = 1) -> Guardian:
        await login("push@example.com")
        guardian = await Guardian.get(email="push@example.com")
        for n in range(devices):
            await PushToken.create(guardian=guardian, token=f"{ENDPOINT}-{n}", p256dh="p", auth="a")
        return guardian

    @staticmethod
    def sent_kwargs(webpush: MagicMock) -> dict[str, Any]:
        return dict(webpush.call_args.kwargs)

    async def test_dose_push_is_urgent_and_carries_child_id(self) -> None:
        guardian = await self.guardian()
        with patch("app.services.push.webpush") as webpush:
            await send_to_guardian(
                guardian, "제목", "내용", tag="dose-1-1852", child_id=7, summary="요약", view="daycare", urgent=True
            )
        kwargs = self.sent_kwargs(webpush)
        assert kwargs["headers"] == {"Urgency": "high"}
        assert kwargs["timeout"] == 10
        assert json.loads(kwargs["data"]) == {
            "title": "제목",
            "body": "내용",
            "tag": "dose-1-1852",
            "child_id": 7,
            "summary": "요약",
            "view": "daycare",
        }

    async def test_other_push_keeps_old_shape(self) -> None:
        guardian = await self.guardian()
        with patch("app.services.push.webpush") as webpush:
            await send_to_guardian(guardian, "제목", "내용")
        kwargs = self.sent_kwargs(webpush)
        assert "Urgency" not in kwargs["headers"]
        assert json.loads(kwargs["data"]) == {"title": "제목", "body": "내용"}

    async def test_test_push_is_urgent(self) -> None:
        guardian = await self.guardian()
        with patch("app.services.push.webpush") as webpush:
            await send_test_push(guardian)
        assert self.sent_kwargs(webpush)["headers"] == {"Urgency": "high"}

    async def test_timeout_moves_on_to_next_device_without_retry(self) -> None:
        guardian = await self.guardian(devices=2)
        webpush = MagicMock(side_effect=[requests.Timeout(f"{ENDPOINT} 시간 초과"), None])
        with patch("app.services.push.webpush", webpush), self.assertLogs("app.services.push") as logs:
            result = await send_to_guardian(guardian, "제목", "내용")
        assert (result.sent, result.failed, result.expired) == (1, 1, 0)
        assert webpush.call_count == 2  # 기기마다 한 번. 시간을 넘긴 기기에 다시 보내지 않는다
        assert "Timeout" in logs.output[0] and "secret-address" not in "".join(logs.output)

    async def test_expired_subscription_is_turned_off_and_logged(self) -> None:
        guardian = await self.guardian()
        gone = WebPushException("gone", response=SimpleNamespace(status_code=410, text=""))
        with (
            patch("app.services.push.webpush", side_effect=gone),
            self.assertLogs("app.services.push", "WARNING") as logs,
        ):
            result = await send_to_guardian(guardian, "제목", "내용")
        token = await PushToken.get(guardian=guardian)
        assert (result.expired, token.is_active) == (1, False)
        assert str(token.id) in logs.output[0] and "410" in logs.output[0] and "secret-address" not in logs.output[0]
