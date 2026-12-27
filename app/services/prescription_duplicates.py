"""확정 화면의 중복 후보 기준을 서버에서도 적용한다 (#95)."""

import re
from datetime import date, datetime, time, timedelta
from typing import TYPE_CHECKING, Any
from zoneinfo import ZoneInfo

if TYPE_CHECKING:
    from app.models.prescriptions import Prescription

KST = ZoneInfo("Asia/Seoul")
NEAR_DAYS = 3
DUPLICATE_CODE = "DUPLICATE_PRESCRIPTION"


def med_key(name: str) -> str:
    return re.sub(r"\s", "", re.split(r"[(/]", name)[0])


def same_med_name(a: str, b: str) -> bool:
    a, b = med_key(a), med_key(b)
    if not a or not b:
        return False
    if a == b:
        return True
    if min(len(a), len(b)) >= 4 and (a.startswith(b) or b.startswith(a)):
        return True
    if min(len(a), len(b)) < 5 or abs(len(a) - len(b)) > 1:
        return False
    if len(a) == len(b):
        return sum(x != y for x, y in zip(a, b, strict=True)) <= 1
    short, long = sorted((a, b), key=len)
    i = next((i for i, (x, y) in enumerate(zip(short, long, strict=False)) if x != y), len(short))
    return short[i:] == long[i + 1 :]


def hospital_key(name: str | None) -> str:
    value = (name or "").strip()
    return "" if value in {"병원 이름 없음", "병원 이름을 읽지 못했어요"} else value


def overlaps(
    date_a: date,
    hospital_a: str | None,
    names_a: list[str],
    date_b: date,
    hospital_b: str | None,
    names_b: list[str],
) -> bool:
    if abs((date_a - date_b).days) > NEAR_DAYS:
        return False
    mine = [name for name in names_a if med_key(name)]
    theirs = [name for name in names_b if med_key(name)]
    if not mine or not theirs:
        return False
    used: set[int] = set()
    for name in mine:
        for i, other in enumerate(theirs):
            if i not in used and same_med_name(name, other):
                used.add(i)
                break
    total = max(len(mine), len(theirs))
    hospital = hospital_key(hospital_a)
    return len(used) == total or (2 * len(used) >= total and bool(hospital) and hospital == hospital_key(hospital_b))


def effective_date(prescription: "Prescription") -> date:
    if prescription.prescription_date is not None:
        return prescription.prescription_date
    created = prescription.created_at
    if created.tzinfo is None:
        created = created.replace(tzinfo=KST)
    return created.astimezone(KST).date()


async def duplicate_candidates(
    prescription: "Prescription", day: date, hospital: str | None, names: list[str]
) -> list[dict[str, Any]]:
    """같은 아이의 후보(확정 전 포함). 호출자는 아이 행 잠금을 먼저 잡는다."""
    from tortoise.expressions import Q

    from app.models.prescriptions import Prescription

    start, end = day - timedelta(days=NEAR_DAYS), day + timedelta(days=NEAR_DAYS)
    candidates = await (
        Prescription.filter(child_id=prescription.child_id)
        .exclude(id=prescription.id)
        .filter(
            Q(prescription_date__range=(start, end))
            | Q(
                prescription_date__isnull=True,
                created_at__gte=datetime.combine(start, time.min, KST),
                created_at__lt=datetime.combine(end + timedelta(days=1), time.min, KST),
            )
        )
        .prefetch_related("medications")
        .order_by("-created_at", "-id")
    )
    return [
        {
            "prescription_id": candidate.id,
            "prescription_date": effective_date(candidate).isoformat(),
            "hospital_name": candidate.hospital_name,
            "diagnosis_user_input": candidate.diagnosis_user_input,
            "source_type": candidate.source_type.value,
            "status": candidate.status.value,
        }
        for candidate in candidates
        if overlaps(
            day,
            hospital,
            names,
            effective_date(candidate),
            candidate.hospital_name,
            [med.name for med in sorted(candidate.medications, key=lambda med: med.id)],
        )
    ]
