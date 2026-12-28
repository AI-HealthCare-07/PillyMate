"""복약 알림 자동 발송 (웹 푸시 4단계). 매분 run_once()를 불러 '보낼 시각이 지났는데 아직 안 보낸' 알림을 보낸다.

실행: FastAPI 서버 안이 아니라 별도 프로세스 하나에서만 돌린다 (app/scripts/push_scheduler.py).
서버는 uvicorn --workers 3이라 서버 안에 넣으면 같은 알림이 3번 간다.

규칙
- 보낼 알림: 켜져 있고(is_enabled), 오늘(KST)이 복용 기간(start_date~end_date) 안이고, 알림 시각이 지났지만
  CATCH_UP 안이고, 오늘 아직 안 보낸(last_sent_on이 오늘이 아님) 알림.
  · '지금 시각과 같은 알림'으로 찾으면 서버 재시작·몇 초 지연만으로 그 분의 알림이 빠진다 → '지났는데 안 보낸 것'
  · CATCH_UP을 두는 이유: 서버가 저녁에 다시 켜졌을 때 아침 알림이 뒤늦게 가지 않게
- 묶음: 같은 처방의 같은 시각 알림(약 여러 개)은 푸시 한 번으로 보낸다. "💊 지우 아침 약 먹일 시간이에요 (챔프시럽 5mL 외 1개)"
- 문구(제형별): 바르는 약만 있으면 '바를', 먹는 약만 있으면 '먹일', 안약·좌약·흡입제 등이나 섞여 있으면 '챙길'.
  먹는 약은 첫 약 이름 뒤에 1회 양(5mL, 1포)을 붙인다. 바르는 약·외용제는 양을 숫자로 안내하지 않는다(NFR-SAFE-004).
- 중복 방지: 보내기 전에 last_sent_on을 오늘로 바꾸는 UPDATE를 '아직 안 보낸 행만' 조건으로 한 번에 한다(찜하기).
  찜한 행이 하나라도 있을 때만 보낸다 → 스케줄러가 실수로 두 개 떠 있어도 한쪽만 보낸다.
  구독이 없거나 발송이 실패해도 찜은 유지한다 (매분 다시 시도해 같은 알림이 여러 번 가는 것보다 한 번 놓치는 게 낫다).
- 알림 행 만들기: 알림 행은 원래 알림 화면을 처음 열 때 만든다(medication_alarms.py). 화면을 안 연 보호자도 받게,
  최근 확정된 처방 중 알림 행이 없는 처방은 스케줄러가 같은 규칙(_synced)으로 먼저 만든다. 10분마다(시작 때는 바로).
"""

from __future__ import annotations

import logging
import re
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from tortoise.expressions import Q

from app.core import config
from app.models.child_shares import ChildCaregiver
from app.models.medication_alarms import MedicationAlarm
from app.models.medications import DosageForm, Medication, Route
from app.models.prescriptions import Prescription
from app.services import push
from app.services.child_consents import notify_turned_fourteen
from app.services.medication_alarms import ALARM_STATUSES, _as_time, _synced, medication_slots

logger = logging.getLogger(__name__)

CATCH_UP = timedelta(minutes=30)  # 알림 시각이 이만큼 지났으면 보내지 않는다
SYNC_LOOKBACK_DAYS = 60  # 알림 행을 만들어 줄 처방: 처방일(없으면 올린 날)이 이 기간 안
SYNC_EVERY_MINUTES = 10  # 알림 행 만들기는 매분이 아니라 10분마다 (스케줄러 시작 때는 바로 한 번)
TITLE = "PillyMate 복약 알림"


@dataclass(frozen=True)
class DoseMessage:
    """복약 알림의 글. 기기 설정(sw.js)에 따라 둘 중 하나를 보이거나 둘 다 숨긴다."""

    summary: str  # 약 이름과 양이 없는 글 (기기에서 '이름만'을 고르면 보임)
    body: str  # 약 이름과 양까지


@dataclass
class TickResult:
    """run_once 한 번의 결과 (로그·테스트용)."""

    synced: int = 0  # 알림 행을 새로 만든 처방 수
    age14_notified: int = 0  # 만 14세가 되어 본인 동의를 알린 아이 수 (10분마다 확인)
    sent: int = 0  # 보낸 묶음 수 (처방 × 시각)
    skipped_no_subscription: int = 0  # 구독 없는 보호자 수
    failed: int = 0  # 실패한 보호자 또는 발송 준비에 실패한 묶음 수
    messages: list[str] = field(default_factory=list)


def now_kst() -> datetime:
    return datetime.now(config.TIMEZONE)


def is_due(notify_time: time, now: datetime) -> bool:
    """알림 시각이 오늘 이미 지났고, 지난 지 CATCH_UP 안인지. (자정을 넘기는 경우는 없다: 알림은 08:00~21:00대)"""
    at = datetime.combine(now.date(), notify_time, tzinfo=now.tzinfo)
    return at <= now < at + CATCH_UP


async def sync_missing_alarms(today: date) -> int:
    """최근 확정된 처방 중 알림 행이 하나도 없는 처방에 알림 행을 만든다 (알림 화면을 안 연 보호자).

    처방·알림·약을 처방마다가 아니라 한 번에 읽는다 (#106 리뷰: 매분 처방마다 조회하던 것)."""
    since = today - timedelta(days=SYNC_LOOKBACK_DAYS)
    candidates = await Prescription.filter(status__in=ALARM_STATUSES).filter(
        Q(prescription_date__gte=since) | Q(prescription_date__isnull=True, created_at__gte=since)
    )
    if not candidates:
        return 0
    ids = [p.id for p in candidates]
    has_alarms = set(
        await MedicationAlarm.filter(medication__prescription_id__in=ids).values_list(
            "medication__prescription_id", flat=True
        )
    )
    missing = [p for p in candidates if p.id not in has_alarms]
    if not missing:
        return 0
    with_slots = {
        m.prescription_id  # type: ignore[attr-defined]
        for m in await Medication.filter(prescription_id__in=[p.id for p in missing])
        if medication_slots(m)
    }
    synced = 0
    for prescription in missing:
        if prescription.id not in with_slots:
            continue  # 알림 대상 약이 없는 처방 (필요시 약만 등)
        try:
            if await _synced(prescription):
                synced += 1
        except Exception:  # noqa: BLE001 — 한 처방이 실패해도 다른 처방 알림은 보낸다
            logger.exception("알림 행을 만들지 못했어요 prescription_id=%s", prescription.id)
    return synced


async def due_groups(now: datetime) -> dict[tuple[int, time], list[MedicationAlarm]]:
    """보낼 알림을 (처방, 시각)으로 묶는다. 시각 비교는 KST."""
    today = now.date()
    alarms = (
        await MedicationAlarm.filter(is_enabled=True, start_date__lte=today, end_date__gte=today)
        .filter(Q(last_sent_on__isnull=True) | Q(last_sent_on__lt=today))
        .prefetch_related("medication")
    )
    groups: dict[tuple[int, time], list[MedicationAlarm]] = defaultdict(list)
    for alarm in alarms:
        notify = _as_time(alarm.notify_time)
        if is_due(notify, now):
            groups[(alarm.medication.prescription_id, notify)].append(alarm)  # type: ignore[attr-defined]
    return groups


async def claim(alarms: list[MedicationAlarm], today: date) -> int:
    """아직 오늘 안 보낸 행만 오늘 보낸 것으로 바꾼다 (찜하기). 바뀐 행 수를 돌려준다."""
    return (
        await MedicationAlarm.filter(id__in=[a.id for a in alarms])
        .filter(Q(last_sent_on__isnull=True) | Q(last_sent_on__lt=today))
        .update(last_sent_on=today)
    )


async def slot_name(alarm: MedicationAlarm) -> str | None:
    """알림 행의 먹는 때 (아침·점심·저녁). 약 하나의 알림 행은 먹는 때 순서대로 만든다(medication_alarms.py)."""
    medication: Medication = alarm.medication  # type: ignore[assignment]
    slots = medication_slots(medication)
    ids = [a.id for a in await MedicationAlarm.filter(medication_id=medication.id).order_by("id")]
    return slots[ids.index(alarm.id)] if alarm.id in ids and len(ids) == len(slots) else None


def alarm_tag(prescription_id: int, notify: time) -> str:
    """알림창 tag. 처방 × 시각마다 달라서, 아이 둘의 같은 시각 알림이나 아침·점심 알림이 서로 덮어쓰지 않는다 (#120 리뷰)."""
    return f"dose-{prescription_id}-{notify:%H%M}"


def short_name(name: str) -> str:
    """'챔프시럽(아세트아미노펜)' → '챔프시럽'"""
    return name.split("(")[0].strip() or name


# 바르는 약: 확인 화면·상단 알림(frontend/src/api/prescriptionConfirm.js isTopical)의 기준에서, 먹는 약은 이름을 보지 않는다.
# 이름의 '겔'만 보면 포타겔현탁액(설사약)·알마겔현탁액(위장약)이 '바를'로 나갔다 (#212 리뷰). 겔포스(먹는 위장약)도 뺀다.
TOPICAL_FORMS = {DosageForm.OINTMENT, DosageForm.CREAM}
TOPICAL_NAME = re.compile(r"연고|크림|로션|겔(?!포스)|외용액|바르는")
# 먹는 제형: 경로가 비어 있는 예전 데이터도 제형이 먹는 약이면 이름으로 바르는 약이라 하지 않는다
ORAL_FORMS = {DosageForm.SYRUP, DosageForm.DRY_SYRUP, DosageForm.POWDER, DosageForm.TABLET, DosageForm.CAPSULE}


def is_topical(m: Medication) -> bool:
    if m.dosage_form in TOPICAL_FORMS:
        return True
    if m.route == Route.ORAL or m.dosage_form in ORAL_FORMS:
        return False
    return bool(TOPICAL_NAME.search(m.name or ""))


def is_oral(m: Medication) -> bool:
    """먹는 약. 경로가 비어 있으면(예전 데이터) 바르는 약이 아닐 때 먹는 약으로 본다."""
    return m.route != Route.EXTERNAL and not is_topical(m)


def care_verb(meds: list[Medication]) -> str:
    """'바를'(바르는 약만) · '먹일'(먹는 약만) · '챙길'(안약·좌약·흡입제 등이나 섞임)."""
    if all(is_topical(m) for m in meds):
        return "바를"
    if all(is_oral(m) for m in meds):
        return "먹일"
    return "챙길"


def dose_text(m: Medication) -> str:
    """먹는 약의 1회 양 '5mL'·'1포'·'0.5정'. 양이나 단위가 없거나 먹는 약이 아니면 빈 글자."""
    if not is_oral(m) or m.dose_per_time is None or not m.unit:
        return ""
    amount = Decimal(str(m.dose_per_time)).normalize()
    return f"{amount:f}{m.unit}"


def med_label(m: Medication) -> str:
    """'세토펜현탁액 5mL' (양이 없으면 이름만)"""
    return " ".join(part for part in (short_name(m.name), dose_text(m)) if part)


async def message_for(alarms: list[MedicationAlarm]) -> DoseMessage:
    """'💊 지우 아침 약 먹일 시간이에요 (챔프시럽 5mL 외 1개)'와 괄호를 뺀 글. 동사는 제형별(care_verb)."""
    first: Medication = alarms[0].medication  # type: ignore[assignment]
    prescription = await Prescription.get(id=first.prescription_id).prefetch_related("child")  # type: ignore[attr-defined]
    child = prescription.child.name if prescription.child else "아이"
    slot = await slot_name(alarms[0])
    meds: list[Medication] = list({short_name(a.medication.name): a.medication for a in alarms}.values())  # type: ignore[attr-defined]
    listed = med_label(meds[0]) + (f" 외 {len(meds) - 1}개" if len(meds) > 1 else "")
    when = f"{slot} " if slot else ""
    summary = f"💊 {child} {when}약 {care_verb(meds)} 시간이에요"
    return DoseMessage(summary=summary, body=f"{summary} ({listed})")


async def _send_to_recipients(recipients, message, tag, prescription_id, child_id, result):
    any_sent = False
    for guardian in recipients:
        try:
            sent = await push.send_to_guardian(
                guardian, TITLE, message.body, tag=tag, child_id=child_id, summary=message.summary, urgent=True
            )
        except Exception:  # noqa: BLE001 — 한 보호자가 실패해도 나머지에게 발송
            logger.exception("복약 알림 발송 실패 prescription_id=%s", prescription_id)
            result.failed += 1
            continue
        if sent.sent:
            any_sent = True
        elif not (sent.expired or sent.failed):
            result.skipped_no_subscription += 1
        else:
            result.failed += 1
    if any_sent:
        result.sent += 1
        result.messages.append(message.body)


async def run_once(now: datetime | None = None, sync: bool | None = None) -> TickResult:
    """매분 한 번. 알림 행이 없는 처방은 만들고(sync: 기본은 10분마다), 보낼 알림을 묶어서 보낸다."""
    now = now or now_kst()
    if sync is None:
        sync = now.minute % SYNC_EVERY_MINUTES == 0
    result = TickResult()
    if sync:
        result.synced = await sync_missing_alarms(now.date())
        try:
            result.age14_notified = await notify_turned_fourteen(now.date())
        except Exception:  # noqa: BLE001 — 동의 알림이 실패해도 복약 알림은 보낸다
            logger.exception("만 14세 동의 알림 확인 중 오류")
    for (prescription_id, notify), alarms in sorted((await due_groups(now)).items(), key=lambda kv: kv[0]):
        if not await claim(alarms, now.date()):
            continue  # 다른 스케줄러가 먼저 보냄
        # 찜한 뒤의 일은 모두 try 안에서: 한 묶음이 실패해도 그 분의 남은 묶음은 계속 보낸다 (#106 리뷰)
        try:
            message = await message_for(alarms)
            prescription = await Prescription.get(id=prescription_id).prefetch_related("child__guardian")
            links = await ChildCaregiver.filter(child_id=prescription.child_id).prefetch_related("guardian")
            owner = prescription.child.guardian
            recipients = {owner.id: owner}
            recipients.update({link.guardian.id: link.guardian for link in links})
        except Exception:  # noqa: BLE001 — VAPID 설정 없음·메시지 만들기·보호자 조회·발송 중 오류
            logger.exception("복약 알림을 보내지 못했어요 prescription_id=%s", prescription_id)
            result.failed += 1
            continue
        await _send_to_recipients(
            recipients.values(),
            message,
            alarm_tag(prescription_id, notify),
            prescription_id,
            prescription.child_id,
            result,
        )
    return result
