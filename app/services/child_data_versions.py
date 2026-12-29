"""보호자 화면 동기화용 버전 토큰 (GET /children/versions).

화면은 5초마다 이 토큰만 받고, 달라진 영역만 다시 받는다. 저장하는 곳마다 '바뀜' 표시를 올리지 않고
조회할 때 DB를 읽어 만든다. 그래서 마이그레이션이 없고, 쓰는 코드가 늘어도 빠뜨리지 않는다.
토큰은 '달라졌는지'만 본다(크기 비교 없음).

표마다 재료가 다른 이유
- 지우고 더하기만 하는 표: 건수와 가장 큰 번호.
- 고치는 표: 거기에 가장 늦은 updated_at(체크 기록은 checked_at). DATETIME(6)이라 같은 초의 변경도 구분된다.
- updated_at이 없거나 QuerySet.update()로 바꾸는 표(알림, 가이드, 아이, 동의): 보여 주는 값을 읽어 해시한다.
  알림의 last_sent_on은 매일 바뀌지만 화면에 없어 뺀다.
해시할 행은 번호 순서로 읽는다. GROUP_CONCAT은 길이에서 잘려 쓰지 않는다.
"""

import hashlib
from collections import defaultdict
from typing import Any

from app.models.child_shares import ChildCaregiver
from app.models.children import Child
from app.models.guardians import Guardian

# 영역별 조회. 모두 첫 칸이 child_id이고 {ids}에는 %s 자리표시자가 들어간다.
# 한 영역에 여러 조회가 있으면 조회 순서대로 이어 붙여 하나의 토큰을 만든다.
_CAREGIVERS = "SELECT child_id, caregiver_id FROM child_caregiver WHERE child_id IN ({ids}) ORDER BY caregiver_id"
_PRESCRIPTION_JOIN = "JOIN prescription p ON p.prescription_id = m.prescription_id WHERE p.child_id IN ({ids})"
_QUERIES: dict[str, tuple[str, ...]] = {
    "profile": (
        "SELECT child_id, name, birth_date, gender, weight_kg, allergies, notes, age14_notified_at"
        " FROM child WHERE child_id IN ({ids})",
        "SELECT child_id, item, subject, version, agreed_at, withdrawn_at, confirmed_at"
        " FROM child_consent WHERE child_id IN ({ids}) ORDER BY consent_id",
    ),
    "records": (
        "SELECT child_id, COUNT(*), MAX(prescription_id), MAX(updated_at)"
        " FROM prescription WHERE child_id IN ({ids}) GROUP BY child_id",
        "SELECT p.child_id, COUNT(*), MAX(m.medication_id), MAX(m.updated_at) FROM medication m "
        + _PRESCRIPTION_JOIN
        + " GROUP BY p.child_id",
        "SELECT p.child_id, a.medication_id, a.notify_time, a.is_enabled, a.start_date, a.end_date"
        " FROM medication_alarm a JOIN medication m ON m.medication_id = a.medication_id "
        + _PRESCRIPTION_JOIN
        + " ORDER BY a.alarm_id",
        "SELECT p.child_id, m.guide_id, MD5(m.guide_content) FROM guide m "
        + _PRESCRIPTION_JOIN
        + " ORDER BY m.guide_id",
        "SELECT child_id, COUNT(*), MAX(health_record_id) FROM health_record WHERE child_id IN ({ids})"
        " GROUP BY child_id",
    ),
    # 연결을 끊으면 '누가 먹였는지' 표시가 달라져서 부보호자 연결도 재료에 넣는다.
    "doses": (
        "SELECT p.child_id, COUNT(*), MAX(d.dose_log_id), MAX(d.checked_at)"
        " FROM medication_dose_log d JOIN medication m ON m.medication_id = d.medication_id "
        + _PRESCRIPTION_JOIN
        + " GROUP BY p.child_id",
        _CAREGIVERS,
    ),
    "as_needed": (
        "SELECT p.child_id, COUNT(*), MAX(n.as_needed_log_id)"
        " FROM medication_as_needed_log n JOIN medication m ON m.medication_id = n.medication_id "
        + _PRESCRIPTION_JOIN
        + " GROUP BY p.child_id",
        "SELECT h.child_id, COUNT(*), MAX(d.home_dose_log_id)"
        " FROM home_medication_dose_log d JOIN home_medication h ON h.home_medication_id = d.home_medication_id"
        " WHERE h.child_id IN ({ids}) GROUP BY h.child_id",
        _CAREGIVERS,
    ),
    "home_meds": (
        "SELECT child_id, COUNT(*), MAX(home_medication_id), MAX(updated_at)"
        " FROM home_medication WHERE child_id IN ({ids}) GROUP BY child_id",
    ),
    # 결과 저장은 QuerySet.update()라 updated_at이 바뀌지 않아 결과를 받은 시각을 본다. 공유 중단은 넣지 않는다.
    "requests": (
        "SELECT child_id, COUNT(*), MAX(request_id), COUNT(confirmed_at), MAX(confirmed_at)"
        " FROM medication_request WHERE child_id IN ({ids}) GROUP BY child_id",
    ),
}


async def _child_ids(guardian: Guardian) -> list[int]:
    """내 아이와 공유받은 아이 (ownership._shared_with와 같은 대상)."""
    owned = await Child.filter(guardian_id=guardian.id)
    shared = await ChildCaregiver.filter(guardian_id=guardian.id)
    return sorted({c.id for c in owned} | {row.child_id for row in shared})  # type: ignore[attr-defined]


async def _rows_by_child(sql: str, ids: list[int]) -> dict[int, list[tuple[Any, ...]]]:
    query = sql.format(ids=",".join(["%s"] * len(ids)))
    rows: dict[int, list[tuple[Any, ...]]] = defaultdict(list)
    for row in await Child._meta.db.execute_query_dict(query, ids):
        child_id, *values = row.values()
        rows[child_id].append(tuple(values))
    return rows


async def child_data_versions(guardian: Guardian) -> dict[str, dict[str, str]]:
    """{ "아이 번호": { "profile", "records", "doses", "as_needed", "home_meds", "requests" } }. 아이가 없으면 {}.

    아이 수와 상관없이 조회 수가 같다(child_id IN (...)로 묶어 읽는다).
    """
    ids = await _child_ids(guardian)
    if not ids:
        return {}
    cache: dict[str, dict[int, list[tuple[Any, ...]]]] = {}
    for sql in dict.fromkeys(sql for sqls in _QUERIES.values() for sql in sqls):
        cache[sql] = await _rows_by_child(sql, ids)
    return {
        str(child_id): {
            area: hashlib.sha256(repr([cache[sql].get(child_id, []) for sql in sqls]).encode()).hexdigest()[:16]
            for area, sqls in _QUERIES.items()
        }
        for child_id in ids
    }
