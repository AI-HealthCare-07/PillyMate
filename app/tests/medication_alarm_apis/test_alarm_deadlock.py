"""알림 행 만들기 교착(1213) 대비.

아이 여러 명의 알림을 동시에 처음 만들 때 '지울 행이 없는 DELETE'가 빈 구간 잠금(gap lock)을 걸어 교착이 났다.
- 지울 행이 없으면 DELETE하지 않는다 (원인 제거)
- 그래도 교착이 나면 트랜잭션을 처음부터 다시 한다 (안전장치)

동시 실행 자체는 테스트 DB 연결이 하나라 여기서 재현하지 않고, 실제 커넥션 풀로 따로 측정했다 (트러블슈팅 기록).
"""

from datetime import date

from tortoise.contrib.test import TestCase
from tortoise.exceptions import OperationalError

from app.models.medication_alarms import MedicationAlarm
from app.services import medication_alarms
from app.services.medication_alarms import DEADLOCK_RETRIES, _is_deadlock, _retry_on_deadlock, list_child_alarms
from app.tests.child_apis.test_child_api import login
from app.tests.medication_alarm_apis.test_medication_alarm_api import make_child
from app.tests.medication_dose_apis.test_medication_dose_api import make_prescription


class _DriverError(Exception):
    """드라이버(asyncmy·pymysql) 오류처럼 args[0]에 MySQL 오류 번호가 있다."""


def _deadlock() -> OperationalError:
    return OperationalError(_DriverError(1213, "Deadlock found when trying to get lock; try restarting transaction"))


class TestAlarmDeadlock(TestCase):
    async def test_detects_only_deadlock(self) -> None:
        assert _is_deadlock(_deadlock())
        assert not _is_deadlock(OperationalError(_DriverError(1205, "Lock wait timeout exceeded")))
        assert not _is_deadlock(OperationalError("other"))

    async def test_retries_deadlock_then_succeeds(self) -> None:
        calls = 0

        async def work() -> str:
            nonlocal calls
            calls += 1
            if calls < DEADLOCK_RETRIES:
                raise _deadlock()
            return "ok"

        assert await _retry_on_deadlock(work) == "ok"
        assert calls == DEADLOCK_RETRIES

    async def test_gives_up_after_retries_and_does_not_retry_other_errors(self) -> None:
        calls = 0

        async def always_deadlock() -> None:
            nonlocal calls
            calls += 1
            raise _deadlock()

        with self.assertRaises(OperationalError):
            await _retry_on_deadlock(always_deadlock)
        assert calls == DEADLOCK_RETRIES

        calls = 0

        async def other_error() -> None:
            nonlocal calls
            calls += 1
            raise OperationalError(_DriverError(1146, "Table doesn't exist"))

        with self.assertRaises(OperationalError):
            await _retry_on_deadlock(other_error)
        assert calls == 1

    async def test_first_sync_does_not_delete_when_nothing_to_delete(self) -> None:
        """처음 만들 때(알림 행 0개)는 DELETE를 하지 않는다 — 빈 구간 잠금이 교착의 원인이었다."""
        headers = await login("alarm-deadlock@example.com")
        child_id = await make_child(headers)
        await make_prescription(child_id)

        deletes = 0
        original = medication_alarms.MedicationAlarm.filter

        def counting_filter(*args, **kwargs):  # type: ignore[no-untyped-def]
            query = original(*args, **kwargs)
            if "medication_id" in kwargs:
                real_delete = query.delete

                def delete():  # type: ignore[no-untyped-def]
                    nonlocal deletes
                    deletes += 1
                    return real_delete()

                query.delete = delete  # type: ignore[method-assign]
            return query

        medication_alarms.MedicationAlarm.filter = counting_filter  # type: ignore[method-assign]
        try:
            from app.models.children import Child

            responses = await list_child_alarms(await Child.get(id=child_id))
        finally:
            medication_alarms.MedicationAlarm.filter = original  # type: ignore[method-assign]

        assert deletes == 0
        assert responses and responses[0].times  # 알림 행은 그대로 만들어진다
        assert await MedicationAlarm.filter(start_date__gte=date(2000, 1, 1)).count() > 0
