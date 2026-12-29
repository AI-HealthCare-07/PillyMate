"""용법에 적힌 먹는 때로 저장된 알림 시각과 복약 체크를 옮긴다 (표 구조는 그대로).

예전에는 하루 횟수만 보고 먹는 때를 정해서, '점심 식후' 하루 1번 약의 알림이 아침 시각으로, 체크가 '아침'으로 저장됐다.
알림 표에는 먹는 때가 없어 규칙만 바꾸면 옛 시각이 '점심' 시각으로 남는다. 규칙이 나중에 바뀌어도 이 파일의 결과가
같도록 app 코드를 부르지 않고 그때의 규칙을 여기 적는다. 켜기/끄기와 오늘 보낸 기록은 그대로 둔다(또 보내지 않게).
"""

import re
from collections import defaultdict
from datetime import time, timedelta
from typing import Any

from tortoise import BaseDBAsyncClient

RUN_IN_TRANSACTION = True

OLD_SLOTS = {1: ["아침"], 2: ["아침", "저녁"], 3: ["아침", "점심", "저녁"]}
WORDS = {"아침": "아침", "점심": "점심", "저녁": "저녁", "취침": "자기 전", "자기전": "자기 전", "잠들기전": "자기 전"}
ORDER = ["아침", "점심", "저녁", "자기 전"]
DEFAULTS = {"아침": time(8, 0), "점심": time(12, 30), "저녁": time(18, 30)}


def old_and_new(count: int, usage: str) -> tuple[list[str], list[str]]:
    """(예전 먹는 때, 새 먹는 때)"""
    old = ["자기 전"] if count == 1 and re.search(r"자기\s*전|취침", usage) else OLD_SLOTS.get(count, ORDER)
    text = re.sub(r"\s", "", usage)
    found = {slot for word, slot in WORDS.items() if word in text}
    # 적힌 때가 없으면 예전 때 그대로. OCR이 저장한 하루 횟수 0과 개수(0)가 같다고 보면 새 때가 비어 옮기다 멈춘다
    return old, [s for s in ORDER if s in found] if found and len(found) == count else old


def as_time(value: Any) -> time:
    if isinstance(value, timedelta):
        seconds = int(value.total_seconds())
        return time(seconds // 3600, seconds % 3600 // 60)
    return value  # type: ignore[no-any-return]


def rung(slots: list[str]) -> list[str]:
    return [s for s in slots if s in DEFAULTS]  # 자기 전은 알림이 없다


async def move_logs(db: BaseDBAsyncClient, medication_id: int, old: list[str], new: list[str]) -> None:
    # 뒤에서부터 옮겨야 (약, 날짜, 먹는 때) unique에 걸리지 않는다: 아침·저녁 → 저녁·자기 전
    for before, after in reversed(list(zip(old, new, strict=True))):
        if before != after:
            await db.execute_query(
                "UPDATE IGNORE `medication_dose_log` SET `slot` = %s WHERE `medication_id` = %s AND `slot` = %s",
                [after, medication_id, before],
            )


async def move_alarms(
    db: BaseDBAsyncClient, alarms: list[dict[str, Any]], old: list[str], new: list[str], times: dict[str, time]
) -> None:
    before, after = rung(old), rung(new)
    if before == after or len(alarms) != len(before):
        return  # 개수가 다른 행은 다음 조회 때 앱이 다시 만든다
    kept = {slot: as_time(a["notify_time"]) for slot, a in zip(before, alarms, strict=True)}
    wanted = [times.get(slot) or kept.get(slot) or DEFAULTS[slot] for slot in after]
    if len(set(wanted)) != len(wanted):
        wanted = [DEFAULTS[slot] for slot in after]
    for alarm in alarms[len(after) :]:
        await db.execute_query("DELETE FROM `medication_alarm` WHERE `alarm_id` = %s", [alarm["alarm_id"]])
    # 한 번에 바꾸면 (약, 시각, 시작일) unique에 걸릴 수 있어, 겹치지 않는 임시 시각을 거친다
    for values in ([time(0, 0, i + 1) for i in range(len(after))], wanted):
        for alarm, value in zip(alarms, values, strict=False):
            await db.execute_query(
                "UPDATE `medication_alarm` SET `notify_time` = %s WHERE `alarm_id` = %s", [value, alarm["alarm_id"]]
            )


async def upgrade(db: BaseDBAsyncClient) -> str:
    medications = await db.execute_query_dict(
        "SELECT `medication_id`, `prescription_id`, `daily_count`, `usage` FROM `medication` "
        "WHERE `as_needed` = 0 AND `daily_count` IS NOT NULL AND `total_days` IS NOT NULL"
    )
    slots = {m["medication_id"]: old_and_new(int(m["daily_count"]), m["usage"] or "") for m in medications}
    prescription_of = {m["medication_id"]: m["prescription_id"] for m in medications}
    if not any(old != new for old, new in slots.values()):
        return "SELECT 1;"
    alarms_of: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for alarm in await db.execute_query_dict(
        "SELECT `alarm_id`, `medication_id`, `notify_time` FROM `medication_alarm` ORDER BY `alarm_id`"
    ):
        alarms_of[alarm["medication_id"]].append(alarm)
    # 같은 처방의 다른 약이 이미 쓰는 시각을 따른다 (화면은 처방마다 먹는 때별 시각 하나를 보여 준다)
    times: dict[int, dict[str, time]] = defaultdict(dict)
    for medication_id, (old, new) in slots.items():
        alarms = alarms_of[medication_id]
        if old == new and len(alarms) == len(rung(old)):
            for slot, alarm in zip(rung(old), alarms, strict=True):
                times[prescription_of[medication_id]].setdefault(slot, as_time(alarm["notify_time"]))
    for medication_id, (old, new) in slots.items():
        if old != new:
            await move_logs(db, medication_id, old, new)
            await move_alarms(db, alarms_of[medication_id], old, new, times[prescription_of[medication_id]])
    return "SELECT 1;"


async def downgrade(db: BaseDBAsyncClient) -> str:
    # 옮기기 전 값을 따로 남기지 않는다. 표 구조가 같아 예전 코드도 그대로 돈다
    return "SELECT 1;"


MODELS_STATE = (
    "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"
)
