"""복약 알림 자동 발송 스케줄러 (app/services/push_scheduler.py). 실제 푸시는 보내지 않고 send_to_guardian을 바꿔 낀다."""

from datetime import date, datetime, time
from unittest.mock import AsyncMock, patch

from tortoise.contrib.test import TestCase

from app.core import config
from app.dtos.push import PushSendResult
from app.models.child_shares import ChildCaregiver
from app.models.children import Child
from app.models.guardians import Guardian
from app.models.medication_alarms import MedicationAlarm
from app.models.prescriptions import PrescriptionStatus
from app.services import push_scheduler
from app.services.push_scheduler import DoseMessage, is_due, run_once
from app.tests.auth_apis.helpers import post
from app.tests.child_apis.test_child_api import child_payload
from app.tests.medication_alarm_apis.test_medication_alarm_api import login, make_child, make_prescription
from app.tests.medication_alarm_apis.test_medication_alarm_api import send as request

SEND = "app.services.push_scheduler.push.send_to_guardian"
DAY = date(2026, 11, 21)  # make_prescription: 처방일 11/20, 세토펜 5일 → 11/20~11/24, 아침·점심·저녁


def kst(hh: int, mm: int, d: date = DAY) -> datetime:
    return datetime(d.year, d.month, d.day, hh, mm, tzinfo=config.TIMEZONE)


def ok(sent: int = 1) -> AsyncMock:
    return AsyncMock(return_value=PushSendResult(sent=sent, expired=0, failed=0))


class TestPushScheduler(TestCase):
    async def make(self, email: str = "sched@example.com", status_=PrescriptionStatus.CONFIRMED):
        headers = await login(email)
        child_id = await make_child(headers)
        return await make_prescription(child_id, status_), child_id

    def test_is_due_window(self) -> None:
        assert is_due(time(8, 0), kst(8, 0))
        assert is_due(time(8, 0), kst(8, 29))
        assert not is_due(time(8, 0), kst(7, 59))  # 아직
        assert not is_due(time(8, 0), kst(8, 30))  # 30분 지남 → 뒤늦게 보내지 않음
        assert not is_due(time(8, 0), kst(18, 40))  # 저녁에 서버가 다시 켜져도 아침 알림은 안 감

    async def test_creates_alarms_for_unopened_prescription_and_sends_once(self) -> None:
        prescription, child_id = await self.make()
        assert not await MedicationAlarm.exists(medication__prescription_id=prescription.id)  # 알림 화면을 안 염
        send = ok()
        with patch(SEND, send):
            first = await run_once(kst(8, 1), sync=True)
            again = await run_once(kst(8, 2))  # 다음 분: 이미 보냄
        assert first.synced == 1 and first.sent == 1 and again.sent == 0
        send.assert_awaited_once()
        child = await Child.get(id=child_id)
        _guardian, title, body = send.await_args.args
        assert title == "PillyMate 복약 알림"
        assert body == f"💊 {child.name} 아침 약 먹일 시간이에요 (세토펜현탁액 4mL)"
        sent = await MedicationAlarm.filter(medication__prescription_id=prescription.id, last_sent_on=DAY)
        assert len(sent) == 1  # 아침 알림 행만 보냄 표시

    async def test_each_slot_once_per_day_and_again_next_day(self) -> None:
        await self.make()
        send = ok()
        with patch(SEND, send):
            await run_once(kst(8, 0))
            await run_once(kst(12, 31))
            await run_once(kst(18, 45))
            await run_once(kst(8, 5, date(2026, 11, 22)))  # 다음 날 아침
        bodies = [c.args[2] for c in send.await_args_list]
        assert [b.split(" ")[2] for b in bodies] == ["아침", "점심", "저녁", "아침"]

    async def test_outside_course_or_disabled_or_unconfirmed_not_sent(self) -> None:
        prescription, _ = await self.make()
        await self.make("draft@example.com", PrescriptionStatus.OCR_DONE)  # 확정 전 처방
        send = ok()
        with patch(SEND, send):
            await run_once(kst(8, 1, date(2026, 11, 25)), sync=True)  # 복용 기간(11/24까지) 끝남
            await MedicationAlarm.filter(medication__prescription_id=prescription.id).update(is_enabled=False)
            await run_once(kst(8, 1))  # 알림 끔
        send.assert_not_awaited()

    async def test_claim_prevents_duplicate_when_two_schedulers_run(self) -> None:
        """스케줄러가 두 개 떠 있어도 먼저 찜한 쪽만 보낸다."""
        await self.make()
        send = ok()
        with patch(SEND, send):
            await run_once(kst(7, 0))  # 알림 행만 만들어 둠 (아직 시각 전)
            groups = await push_scheduler.due_groups(kst(8, 1))
            alarms = next(iter(groups.values()))
            assert await push_scheduler.claim(alarms, DAY) == 1  # 다른 스케줄러가 먼저 찜함
            result = await run_once(kst(8, 1))
        assert result.sent == 0
        send.assert_not_awaited()

    async def test_no_subscription_or_send_error_does_not_retry_every_minute(self) -> None:
        await self.make()
        none = AsyncMock(return_value=PushSendResult(sent=0, expired=0, failed=0))
        with patch(SEND, none):
            result = await run_once(kst(8, 1), sync=True)
        assert result.skipped_no_subscription == 1
        boom = AsyncMock(side_effect=RuntimeError("VAPID 없음"))
        with patch(SEND, boom):
            later = await run_once(kst(8, 2))
        assert later.failed == 0 and later.sent == 0  # 이미 찜해서 다시 보내지 않음
        boom.assert_not_awaited()

    async def test_send_error_is_counted_and_next_group_continues(self) -> None:
        """VAPID 설정이 없거나 발송 중 오류가 나도 스케줄러는 멈추지 않는다."""
        await self.make()
        with patch(SEND, AsyncMock(side_effect=RuntimeError("VAPID 없음"))):
            result = await run_once(kst(8, 1), sync=True)
        assert result.failed == 1 and result.sent == 0

    async def test_alarm_rows_are_made_every_10_minutes_by_default(self) -> None:
        """알림 행 만들기는 매분이 아니라 10분마다 (#106 리뷰). 시각을 놓쳐도 30분 안이면 그때 보낸다."""
        prescription, _ = await self.make()
        send = ok()
        with patch(SEND, send):
            at_8_01 = await run_once(kst(8, 1))
            assert at_8_01.synced == 0 and not await MedicationAlarm.exists(medication__prescription_id=prescription.id)
            at_8_10 = await run_once(kst(8, 10))
        assert at_8_10.synced == 1 and at_8_10.sent == 1

    async def test_error_while_making_message_does_not_stop_other_groups(self) -> None:
        """찜한 뒤 메시지 만들기·보호자 조회에서 오류가 나도 같은 분의 다른 처방 알림은 보낸다 (#106 리뷰)."""
        await self.make()
        await self.make("sched2@example.com")
        send = ok()
        failing_first = AsyncMock(
            side_effect=[RuntimeError("메시지 실패"), DoseMessage("💊 다른 아이 아침 약", "💊 다른 아이 아침 약 (약)")]
        )
        with patch(SEND, send), patch("app.services.push_scheduler.message_for", failing_first):
            result = await run_once(kst(8, 1), sync=True)
        assert result.failed == 1 and result.sent == 1
        send.assert_awaited_once()

    async def test_each_prescription_and_time_gets_its_own_notification_tag(self) -> None:
        """알림창 tag가 처방 × 시각마다 달라서 아이 둘의 08:00 알림, 아침·점심 알림이 서로 덮어쓰지 않는다 (#120 리뷰)."""
        first, _ = await self.make()
        second, _ = await self.make("sched2@example.com")
        send = ok()
        with patch(SEND, send):
            await run_once(kst(8, 1), sync=True)
            await run_once(kst(12, 31))
        tags = [c.kwargs["tag"] for c in send.await_args_list]
        assert sorted(tags[:2]) == sorted([f"dose-{first.id}-0800", f"dose-{second.id}-0800"])
        assert len(set(tags)) == 4  # 08:00 두 아이 + 12:30 두 아이 모두 다른 tag

    async def test_sends_to_owner_and_only_current_linked_caregivers(self) -> None:
        prescription, child_id = await self.make()
        child = await Child.get(id=child_id)
        for email in ("helper@example.com", "other-helper@example.com", "revoked@example.com", "stranger@example.com"):
            await login(email)
        helpers = [await Guardian.get(email=email) for email in ("helper@example.com", "other-helper@example.com")]
        revoked = await Guardian.get(email="revoked@example.com")
        for guardian in [*helpers, revoked]:
            await ChildCaregiver.create(child_id=child_id, guardian=guardian)
        await ChildCaregiver.filter(child_id=child_id, guardian=revoked).delete()

        send = ok()
        with patch(SEND, send):
            first = await run_once(kst(8, 1), sync=True)
            again = await run_once(kst(8, 2))
        assert first.sent == 1 and len(first.messages) == 1 and again.sent == 0
        assert send.await_count == 3
        assert {call.args[0].id for call in send.await_args_list} == {child.guardian_id, *(g.id for g in helpers)}
        assert {call.kwargs["tag"] for call in send.await_args_list} == {f"dose-{prescription.id}-0800"}

    async def test_one_guardian_failure_or_no_subscription_does_not_block_others(self) -> None:
        _, child_id = await self.make()
        for email in ("no-push@example.com", "active-push@example.com"):
            await login(email)
            await ChildCaregiver.create(child_id=child_id, guardian=await Guardian.get(email=email))
        child = await Child.get(id=child_id)
        active = await Guardian.get(email="active-push@example.com")

        async def deliver(guardian, *_args, **_kwargs):
            if guardian.id == child.guardian_id:
                raise RuntimeError("owner push failed")
            return PushSendResult(sent=int(guardian.id == active.id), expired=0, failed=0)

        send = AsyncMock(side_effect=deliver)
        with patch(SEND, send):
            result = await run_once(kst(8, 1), sync=True)
        assert result.sent == 1 and result.failed == 1 and result.skipped_no_subscription == 1
        assert send.await_count == 3


class TestTwoChildren(TestCase):
    """한 보호자의 두 아이. 1분 차이나 같은 시각이어도 둘 다, 맞는 아이 번호로 간다."""

    async def make_two(self, gaon_time: str, narae_time: str) -> tuple[int, int]:
        headers = await login("two@example.com")
        ids = []
        for name, evening in (("가온", gaon_time), ("나래", narae_time)):
            created = await post("/children", json=child_payload() | {"name": name}, headers=headers)
            child_id = int(created.json()["child_id"])
            prescription = await make_prescription(child_id)
            saved = await request(
                "PATCH", f"/prescriptions/{prescription.id}/alarms", json={"times": {"저녁": evening}}, headers=headers
            )
            assert saved.status_code == 200, saved.text
            ids.append(child_id)
        return ids[0], ids[1]

    async def test_one_minute_apart_each_sent_at_own_time(self) -> None:
        gaon_id, narae_id = await self.make_two("18:53", "18:52")
        send = ok()
        with patch(SEND, send):
            assert (await run_once(kst(18, 52))).sent == 1
            assert [c.kwargs["child_id"] for c in send.await_args_list] == [narae_id]
            assert (await run_once(kst(18, 53))).sent == 1
        assert [c.kwargs["child_id"] for c in send.await_args_list] == [narae_id, gaon_id]
        assert len({c.kwargs["tag"] for c in send.await_args_list}) == 2
        assert all(c.kwargs["urgent"] for c in send.await_args_list)

    async def test_same_time_both_sent_with_own_name(self) -> None:
        gaon_id, narae_id = await self.make_two("18:52", "18:52")
        send = ok()
        with patch(SEND, send):
            assert (await run_once(kst(18, 52))).sent == 2
        sent = {c.kwargs["child_id"]: (c.args[2], c.kwargs["summary"]) for c in send.await_args_list}
        assert sent == {
            child_id: (
                f"💊 {name} 저녁 약 먹일 시간이에요 (세토펜현탁액 4mL)",
                f"💊 {name} 저녁 약 먹일 시간이에요",  # 약 이름과 양이 없다
            )
            for child_id, name in ((gaon_id, "가온"), (narae_id, "나래"))
        }
        assert len({c.kwargs["tag"] for c in send.await_args_list}) == 2


class TestNoRepeatAfterTimeChange(TestCase):
    """알림 시각을 바꾸면 알림 행을 다시 만든다. 이미 보낸 알림이 또 가면 약을 두 번 먹일 수 있다."""

    async def change_after_morning(self, times: dict[str, str]) -> AsyncMock:
        """08:00 아침 알림을 보낸 뒤 08:10에 times로 바꾼다. 그 뒤에 쓸 새 send를 돌려준다."""
        headers = await login("again@example.com")
        prescription = await make_prescription(await make_child(headers))
        with patch(SEND, ok()):
            assert (await run_once(kst(8, 0), sync=True)).sent == 1
        with patch("app.services.medication_alarms._now", return_value=kst(8, 10)):
            saved = await request(
                "PATCH", f"/prescriptions/{prescription.id}/alarms", json={"times": times}, headers=headers
            )
        assert saved.status_code == 200, saved.text
        return ok()

    async def test_changing_evening_does_not_resend_morning(self) -> None:
        send = await self.change_after_morning({"저녁": "19:00"})
        with patch(SEND, send):
            assert (await run_once(kst(8, 11))).sent == 0
            assert (await run_once(kst(19, 0))).sent == 1  # 바꾼 저녁은 새 시각에 간다
            assert (await run_once(kst(8, 0, date(2026, 11, 22)))).sent == 1  # 다음 날 아침은 그대로 간다

    async def test_sent_slot_moved_to_past_time_is_not_resent_today(self) -> None:
        send = await self.change_after_morning({"아침": "08:05"})
        with patch(SEND, send):
            assert (await run_once(kst(8, 11))).sent == 0
            assert (await run_once(kst(8, 5, date(2026, 11, 22)))).sent == 1

    async def test_sent_slot_moved_to_later_time_is_sent_then(self) -> None:
        send = await self.change_after_morning({"아침": "08:30"})
        with patch(SEND, send):
            assert (await run_once(kst(8, 11))).sent == 0
            assert (await run_once(kst(8, 30))).sent == 1
