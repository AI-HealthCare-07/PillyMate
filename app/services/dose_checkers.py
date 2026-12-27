"""복약 기록을 누가 체크했는지 보여 줄 말 — 복약 체크와 필요시 약 기록이 함께 쓴다.

- 돌보미 링크로 체크한 기록: 저장해 둔 링크 이름(checked_by_label) 그대로
- 로그인한 보호자: '주보호자 이름' 또는 '부보호자 이름'. 저장하지 않고 응답을 만들 때 찾아서, 예전 기록에도 이름이 나온다.
- 지금 이 아이와 연결된 보호자가 아니면(연결 해제, 탈퇴, 체크한 사람을 남기지 않던 때의 기록): 이름 없이 '보호자'

이 말에는 보호자 이름이 들어가므로 로그인한 보호자에게 주는 응답에만 쓴다.
돌보미 링크 화면(temporary_shares.get_shared_detail)은 지금처럼 '보호자'로만 보낸다.
"""

from collections.abc import Sequence

from fastapi import HTTPException, status

from app.models.child_shares import ChildCaregiver
from app.models.guardians import Guardian
from app.models.home_medication_dose_logs import HomeMedicationDoseLog
from app.models.medication_as_needed_logs import MedicationAsNeededLog
from app.models.medication_dose_logs import MedicationDoseLog

DoseLog = MedicationDoseLog | MedicationAsNeededLog | HomeMedicationDoseLog

UNKNOWN_CHECKER = "보호자"
OWNER_ROLE = "주보호자"
CAREGIVER_ROLE = "부보호자"


async def checker_names(child_id: int, logs: Sequence[DoseLog]) -> dict[int, str]:
    """기록에 나온 보호자들의 {guardian_id: '부보호자 김OO'}. 기록이 몇 개든 조회는 두 번까지만 한다."""
    ids = {log.checked_by_guardian_id for log in logs} - {None}  # type: ignore[union-attr]
    if not ids:
        return {}
    caregivers = await ChildCaregiver.filter(child_id=child_id, guardian_id__in=ids).values_list(
        "guardian_id", "guardian__name"
    )
    owners = await Guardian.filter(children__id=child_id, id__in=ids).values_list("id", "name")
    return {
        guardian_id: f"{role} {name or ''}".strip()
        for role, rows in ((CAREGIVER_ROLE, caregivers), (OWNER_ROLE, owners))
        for guardian_id, name in rows
    }


def checker_label(log: DoseLog, names: dict[int, str]) -> str:
    return getattr(log, "checked_by_label", None) or names.get(log.checked_by_guardian_id, UNKNOWN_CHECKER)  # type: ignore[union-attr]


NOT_MY_RECORD_MESSAGE = "본인이 남긴 복약 기록만 취소하거나 삭제할 수 있어요."


def can_change_record(log: DoseLog, guardian_id: int | None, owner_id: int | None) -> bool:
    """공유 접근 권한을 확인한 로그인 보호자 기준. 이름표가 아닌 저장된 보호자 ID로 판단한다."""
    if guardian_id is None:
        return False
    return guardian_id == owner_id or (
        log.checked_by_guardian_id == guardian_id and getattr(log, "checked_by_share_id", None) is None
    )


def ensure_can_change_record(log: DoseLog, guardian_id: int, owner_id: int | None) -> None:
    if not can_change_record(log, guardian_id, owner_id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=NOT_MY_RECORD_MESSAGE)
