"""처방전으로 등록한 처방에 같은 처방의 약봉투 1장을 더한다 (처방 1건 = 처방전 최대 1장 + 약봉투 최대 1장).

흐름 (POST /prescriptions/{id}/pill-bag)
  1. 처방전으로 올린, 아직 확인 전(OCR_DONE)인 처방이고 약봉투를 더한 적이 없어야 한다.
  2. PDF면 첫 장을 JPG로 바꿔 run_ocr(PILL_BAG)로 읽는다. 약봉투 파일은 저장하지 않는다. 신뢰도가 낮으면 다시 찍기.
  3. 약봉투 약을 처방전 약과 확실히 같은 약끼리만 짝짓는다(pair_medications, match_kind). 확실한 짝이 하나도 없으면
     같은 처방이 아니라고 보고 거절한다.
     - OCR 오독일 수도 있는 짝(한 글자 다름·앞부분만 같음)은 값을 채우지 않고 '확인 필요'(needs_check)로만 알린다.
     - 이름이 비슷하기만 한 다른 약은 '처방전에 없는 약'(unmatched_bag_names)으로 알린다.
  4. 짝이 된 처방전 약의 OCR 기록(ocr_value_snapshot)에 약봉투 값을 더한다. DB 칸은 더하지 않는다.
     - pharmacy_info: 약국이 인쇄한 분류·효능·성상·주의·보관 → 지금처럼 가이드가 약국 안내로 쓴다 (pharmacy_bag.py)
     - pill_bag: 약봉투에서 읽은 숫자 (교차 확인용)
  5. 처방전에서 비어 있던 칸을 약봉투 값으로 채운다. 단위는 비었거나 짐작한 경우에만 약봉투에서 읽은 값으로 채운다.
     처방전과 약봉투 값이 둘 다 있는데 다르면 바꾸지 않고 '다른 칸'으로 알려 준다(보호자가 확인 화면에서 고른다).
     처방전에서 1일 투여횟수를 옮긴 하루 최대 횟수는 약봉투 값과 같을 때만 신뢰도를 확정한다(pill_bag.confirmed).

처방전 OCR 값은 '최초 OCR 값'(ERD: 불변 스냅샷)이다. 약봉투로 채운 칸은 스냅샷에도 같은 값을 넣어
보호자가 고치지 않은 칸이 '고친 칸'(is_user_edited)으로 잡히지 않게 하고, 무엇을 채웠는지 pill_bag.filled에 남긴다.
"""

from __future__ import annotations

import datetime as dt
import difflib
import os
import re
import unicodedata
from dataclasses import dataclass, field
from decimal import Decimal
from enum import StrEnum
from typing import Any

from starlette.concurrency import run_in_threadpool
from tortoise.transactions import in_transaction

from app.models.medications import Medication
from app.models.prescriptions import Prescription, PrescriptionStatus, SourceType
from app.services.guide.merge import _norm_name
from app.services.ocr_snapshot import field_checks
from app.services.prescription_registration import (
    IMAGE_TYPE_MESSAGE,
    OCR_FAILED_MESSAGE,
    OcrFailedError,
    OcrLowConfidenceError,
    PrescriptionImageError,
    log_retake,
    medication_fields_from_ocr,
    prepare_upload,
)
from ocr import RETAKE, OcrError, OcrInputError, is_low_confidence, judge_ocr_confidence, run_ocr
from ocr.drug_name_spelling_correction import STRENGTH_PATTERN, forms_agree, parse_strength
from ocr.ocr_result_formatter import find_max_daily_count

MSG_NOT_PRESCRIPTION = "약봉투로 올린 처방에는 약봉투를 더할 수 없어요. 처방전으로 올린 처방에서 더해 주세요."
MSG_NOT_OCR_DONE = "확인을 마친 처방에는 약봉투를 더할 수 없어요."
MSG_ALREADY = "이 처방에는 약봉투를 이미 더했어요."
MSG_NO_MATCH = "약봉투의 약을 처방전에서 하나도 찾지 못했어요. 같은 처방으로 받은 약봉투인지 확인해 주세요."

# 처방전·약봉투에서 함께 읽는 숫자 칸. 둘 다 있는데 다르면 보호자에게 알린다.
COMPARED = ("dose_per_time", "daily_count", "total_days", "as_needed", "max_daily_count")
# 처방전에서 비어 있으면 약봉투 값으로 채우는 칸
FILLABLE = ("dose_per_time", "daily_count", "total_days", "max_daily_count", "usage")
FIELD_LABELS = {
    "dose_per_time": "1회 용량",
    "unit": "단위",
    "daily_count": "하루 횟수",
    "total_days": "일수",
    "as_needed": "필요시 여부",
    "max_daily_count": "하루 최대 횟수",
    "usage": "용법",
}
# 같은 약 판단(same_medicine)에서 OCR 오독으로 보고 허용하는 범위: 앞부분이 이만큼 같아야 한다
SAME_START_MIN = 5
SAME_START_RATIO = 0.7
_TRAILING_UNIT = re.compile(r"(mg|mcg|ml|g|%|iu)+$")
# 조제일이 처방일보다 앞서거나 이만큼 넘게 뒤면 같은 처방인지 확인하라고 알린다 (거절하지는 않는다)
DATE_GAP_DAYS = 7


class MatchKind(StrEnum):
    SAME = "same"  # 같은 약 → 값을 채운다
    CHECK = "check"  # OCR 오독일 수도 있음 → 채우지 않고 확인 필요


class PillBagConflictError(Exception):
    """409: 약봉투를 더할 수 없는 처방"""


class PillBagNoMatchError(Exception):
    """422: 약봉투 약을 처방전에서 하나도 찾지 못함"""


# ------------------------------------------------------------------ 짝짓기·비교 (DB 없이 테스트한다)
def _num(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _same_number(a: Any, b: Any) -> bool:
    x, y = _num(a), _num(b)
    return x is not None and y is not None and abs(x - y) < 1e-3


def _name_key(name: str | None) -> str:
    """이름 비교용: merge._norm_name에 더해 'img'(mg 오독)를 mg로 맞춘다."""
    return _norm_name(name or "").replace("img", "mg")


def _base_name(key: str) -> str:
    """함량을 뺀 이름. '세티리진시럽1mg' → '세티리진시럽', '동페리돈현탁액mg'('img' 오독) → '동페리돈현탁액'"""
    base = STRENGTH_PATTERN.sub("", key)
    return _TRAILING_UNIT.sub("", base)


def _permit_seqs(name: str | None) -> set[str]:
    """이름이 가리키는 식약처 허가 품목(품목기준코드). 못 찾으면 빈 집합."""
    from app.services.guide.permit_ingredient_index import default_permit_index, name_key  # 색인은 처음 쓸 때 읽는다

    key = name_key(name)
    return {item.item_seq for item in default_permit_index().by_name.get(key, [])} if key else set()


# 복합제 함량 '500/2.5mg', '500mg/2.5mg', '10/5/25'. 뒤가 부피('228mg/5ml')면 농도라 복합제로 보지 않는다
_COMBO = re.compile(
    r"\d+(?:\.\d+)?\s*(?:mg|밀리그[램람])?(?:\s*/\s*\d+(?:\.\d+)?(?![\d.]|\s*(?:ml|밀리리터))\s*(?:mg|밀리그[램람])?)+",
    re.IGNORECASE,
)


def _combo_numbers(name: str) -> list[float] | None:
    """'글루코반스정500/2.5' → [500, 2.5]. 복합제 함량이 없으면 None."""
    found = _COMBO.search(re.sub(r"(?<=\d),(?=\d{3})", "", unicodedata.normalize("NFKC", name)))  # 1,000 → 1000
    return [float(x) for x in re.findall(r"\d+(?:\.\d+)?", found.group())] if found else None


def _strengths_conflict(a: str, b: str) -> bool:
    """두 이름에 함량이 모두 적혀 있는데 다르면 True ('타이레놀정160mg' ↔ '타이레놀정80mg').

    둘 다 단위가 있으면 이름 확인·가이드와 같은 name_strength로 본다 ('타세놀8시간이알서방정650mg' ↔ '…325mg'은 다른 약).
    한쪽에 단위가 없으면 첫 숫자를 비교하되, 소수점 아래만 빠진 것은 다르다고 단정하지 않는다 (_decimal_dropped).
    둘 다 복합제면 단위가 어디에 붙었는지와 관계없이 '/'로 나눈 숫자를 모두 비교한다 (#295 리뷰).
    """
    from app.services.guide.permit_ingredient_index import name_strength  # 색인 모듈은 처음 쓸 때 읽는다

    combo_a, combo_b = _combo_numbers(a), _combo_numbers(b)
    if combo_a and combo_b:
        return combo_a != combo_b
    x, y = name_strength(a), name_strength(b)
    if x is not None and y is not None:
        return x != y
    p, q = parse_strength(a), parse_strength(b)
    if p is None or q is None:
        return False
    return p[0] != q[0] and not _decimal_dropped(a, b)


def _decimal_dropped(a: str, b: str) -> bool:
    """단위 없는 숫자가 다른 쪽 함량에서 소수점 아래만 뺀 값인지 ('시럽228' ↔ '시럽228.5mg').
    OCR이 뒤를 놓쳤을 수도, '정2'와 '정2.5mg'처럼 다른 약일 수도 있어 확인 필요로만 알린다."""
    p, q = parse_strength(a), parse_strength(b)
    if p is None or q is None or (p[1] is None) == (q[1] is None):
        return False
    bare, full = (p[0], q[0]) if p[1] is None else (q[0], p[0])
    return bare != full and bare == int(full)


def _one_letter_typo(a: str, b: str) -> bool:
    """길이가 같고 한 글자만 다름 ('동페리돈현탁액' ↔ '돔페리돈현탁액')."""
    return len(a) == len(b) and sum(x != y for x, y in zip(a, b, strict=True)) == 1


def _same_start(a: str, b: str) -> bool:
    """앞부분(상표·제형 시작)이 길게 같음. 한쪽이 제형 낱말을 빼거나('풀미코트레스퓰분무용현탁액' ↔ '풀미코트레스퓰')
    끝 글자를 잘못 읽은 경우('클래리시드건조사립' ↔ '클래리시드건조시럽')."""
    common = len(os.path.commonprefix([a, b]))
    return common >= SAME_START_MIN and common >= SAME_START_RATIO * min(len(a), len(b))


def match_kind(rx_name: str | None, bag_name: str | None) -> MatchKind | None:
    """처방전 약과 약봉투 약의 관계. SAME(같은 약), CHECK(OCR 오독일 수도 있어 확인 필요), None(다른 약).

    SAME — 값을 채우고 약국 안내를 붙인다.
      1. 이름이 같다.
      3. 두 이름이 모두 식약처 허가 품목으로 찾아지고 같은 품목이 있다.
      4. 함량을 뺀 이름이 같다 ('세티리진시럽1mg' ↔ '세티리진시럽').
    다른 약 —
      2. 함량이 둘 다 적혀 있는데 다르거나, 제형이 다르다.
      3. 두 이름이 모두 허가 품목으로 찾아지는데 같은 품목이 없다.
    CHECK — 값을 채우지 않고 보호자에게 확인을 부탁한다.
      5. 한 글자만 다르거나(5글자 이상), 앞 5글자 이상·70% 이상이 같다. OCR 오독('동페리돈'↔'돔페리돈')일 수도 있지만
         같은 상표의 다른 제품('아모크라네오'↔'아모크라듀오', '클래리시드정'↔'클래리시드엑스엘정')과 글자로 구분할 수 없다.
      6. 함량을 뺀 이름이 같고, 단위 없는 숫자가 소수점 아래만 빠졌다 ('시럽228' ↔ '시럽228.5mg').
    이름이 비슷하기만 한 다른 약('코푸시럽' ↔ '코대원시럽')은 어느 쪽도 아니다. 용량·일수가 같아도 마찬가지다.
    """
    a, b = rx_name or "", bag_name or ""
    key_a, key_b = _name_key(a), _name_key(b)
    if not key_a or not key_b:
        return None
    if _strengths_conflict(a, b):  # 이름 열쇠는 '/' 뒤를 버려 '500/2.5mg'과 '500/5mg'이 같아지므로 먼저 본다
        return None
    if key_a == key_b:
        return MatchKind.SAME
    if not forms_agree(a, b):
        return None
    if _decimal_dropped(a, b):
        return MatchKind.CHECK if _base_name(key_a) == _base_name(key_b) else None
    seqs_a, seqs_b = _permit_seqs(a), _permit_seqs(b)
    if seqs_a and seqs_b:
        return MatchKind.SAME if seqs_a & seqs_b else None
    base_a, base_b = _base_name(key_a), _base_name(key_b)
    if base_a == base_b:
        return MatchKind.SAME
    if min(len(base_a), len(base_b)) < SAME_START_MIN:
        return None
    return MatchKind.CHECK if _one_letter_typo(base_a, base_b) or _same_start(base_a, base_b) else None


def same_medicine(rx_name: str | None, bag_name: str | None) -> bool:
    """확실히 같은 약인지 (값을 채워도 되는지)."""
    return match_kind(rx_name, bag_name) == MatchKind.SAME


def _greedy_pairs(
    rx_meds: list[dict[str, Any]], bag_meds: list[dict[str, Any]], kind: MatchKind, taken: dict[int, int]
) -> dict[int, int]:
    """kind 관계인 약끼리 짝짓는다 (taken에 이미 짝지은 약은 빼고). 후보가 여럿이면 이름이 더 비슷하고
    용량·일수가 같은 쪽을 먼저 고른다. 용량·일수는 순서만 정하고, 다른 약을 같은 약으로 만들지는 않는다."""
    used = set(taken.values())
    scores = []
    for i, r in enumerate(rx_meds):
        for j, b in enumerate(bag_meds):
            if i in taken or j in used or match_kind(r.get("name"), b.get("name")) != kind:
                continue
            score = difflib.SequenceMatcher(None, _name_key(r.get("name")), _name_key(b.get("name"))).ratio()
            if _same_number(r.get("dose_per_time"), b.get("dose_per_time")):
                score += 0.2
            if _same_number(r.get("total_days"), b.get("total_days")):
                score += 0.1
            scores.append((score, i, j))
    pairs: dict[int, int] = {}
    for _score, i, j in sorted(scores, key=lambda s: (-s[0], s[1], s[2])):
        if i in pairs or j in used:
            continue
        pairs[i] = j
        used.add(j)
    return pairs


def pair_medications(rx_meds: list[dict[str, Any]], bag_meds: list[dict[str, Any]]) -> dict[int, int]:
    """처방전 약 index → 약봉투 약 index. 확실히 같은 약(SAME)끼리만 짝짓는다. 이 짝에만 값을 채운다."""
    return _greedy_pairs(rx_meds, bag_meds, MatchKind.SAME, {})


def check_pairs(rx_meds: list[dict[str, Any]], bag_meds: list[dict[str, Any]], sure: dict[int, int]) -> dict[int, int]:
    """확실한 짝(sure)에 들지 않은 약 중 OCR 오독일 수도 있는 짝 (CHECK). 값을 채우지 않고 확인 필요로만 알린다."""
    return _greedy_pairs(rx_meds, bag_meds, MatchKind.CHECK, sure)


def _plain(value: Any) -> Any:
    if hasattr(value, "value"):  # 열거형
        value = value.value
    if isinstance(value, Decimal):
        return float(value)
    return value


def mismatched_fields(current: dict[str, Any], bag: dict[str, Any]) -> list[str]:
    """처방전(지금 값)과 약봉투 값이 둘 다 있는데 다른 칸."""
    out = []
    for key in COMPARED:
        a, b = _plain(current.get(key)), bag.get(key)
        if key == "as_needed":
            # 약봉투 용법이 필요시인지 불확실하면(OCR이 보호자에게 물으라고 한 약) 다르다고 하지 않는다
            if not bag.get("as_needed_check") and bool(a) != bool(b):
                out.append(key)
        elif a is not None and b is not None and not _same_number(a, b):
            out.append(key)
    if current.get("unit") and bag.get("unit") and bag.get("unit_source") == "read":
        if _plain(current.get("unit")) != bag["unit"]:
            out.append("unit")
    return out


def mismatch_reason(fields: list[str]) -> str | None:
    """'처방전과 약봉투의 1회 용량·일수가 달라요' — 약사 확인 이유로 쓴다."""
    if not fields:
        return None
    words = "·".join(FIELD_LABELS[f] for f in fields)
    last = ord(words[-1]) - 0xAC00
    particle = "이" if 0 <= last < 11172 and last % 28 else "가"  # 받침이 있으면 '이'
    return f"처방전과 약봉투의 {words}{particle} 달라요"


def bag_values(bag_med: dict[str, Any]) -> dict[str, Any]:
    """처방전 기록에 남길 약봉투 값과 하루 최대 횟수의 확인 표시."""
    keys = ("name", "unit", "unit_source", *FILLABLE, "as_needed", "as_needed_check")
    values = {k: bag_med.get(k) for k in keys}
    confidence = bag_med.get("field_confidence")
    if values["max_daily_count"] not in (None, "") and isinstance(confidence, dict):
        score = confidence.get("max_daily_count")
        if not isinstance(score, int | float) or isinstance(score, bool) or is_low_confidence(score):
            values["max_daily_count_low"] = True
    return values


def _clean_bag_med(bag_med: dict[str, Any]) -> dict[str, Any]:
    """약봉투 OCR 값을 DB 칸 범위로 자른 값 (처방 등록과 같은 규칙)."""
    cleaned = medication_fields_from_ocr(bag_med)
    return {**bag_med, **{k: _plain(cleaned.get(k)) for k in (*FILLABLE, "unit")}}


def is_moved_max_daily_count(med: Medication) -> bool:
    """처방전 용법에 '1일 최대 N회'가 없어 1일 투여횟수를 옮겨 놓은 값이고, 보호자가 아직 고치지 않았는지."""
    if not getattr(med, "as_needed", False):
        return False
    low, _ = field_checks(med)
    if "max_daily_count" not in (low or []):
        return False
    snapshot = med.ocr_value_snapshot if isinstance(med.ocr_value_snapshot, dict) else {}
    return find_max_daily_count(snapshot.get("usage")) is None


def confirm_plan(med: Medication, bag_med: dict[str, Any]) -> list[str]:
    """값은 그대로 두고 신뢰도만 약봉투 값으로 확정할 칸.

    처방전에서 1일 투여횟수를 옮긴 하루 최대 횟수가 약봉투에 인쇄된 값과 같으면 '확인 필요'를 푼다.
    다르면 덮어쓰지 않는다 — 처방전 값은 그대로 남고 mismatched_fields가 '다른 칸'으로 알려 약사 확인이 켜진다.
    """
    bag = _clean_bag_med(bag_med)
    if is_moved_max_daily_count(med) and _same_number(med.max_daily_count, bag.get("max_daily_count")):
        return ["max_daily_count"]
    return []


def fill_plan(med: Medication, bag_med: dict[str, Any]) -> dict[str, Any]:
    """처방전에서 비어 있던 칸(과 짐작한 단위) 중 약봉투 값으로 채울 칸 {칸: 값}."""
    bag = _clean_bag_med(bag_med)
    plan: dict[str, Any] = {}
    for key in FILLABLE:
        if getattr(med, key) not in (None, "") or bag.get(key) in (None, ""):
            continue
        if key == "daily_count" and med.as_needed:
            continue  # 필요시 약은 하루 횟수 대신 하루 최대 횟수 (확정 규칙)
        if key == "max_daily_count" and not med.as_needed:
            continue  # 정기약에는 하루 최대 횟수가 없다 (확정할 때 null로 보낸다). 필요시 여부가 다르면 '다른 칸'으로 알린다
        plan[key] = bag[key]
    snapshot = med.ocr_value_snapshot if isinstance(med.ocr_value_snapshot, dict) else {}
    unit = bag.get("unit")
    if unit and bag_med.get("unit_source") == "read" and snapshot.get("unit_source") != "read":
        if _plain(med.unit) != unit:
            plan["unit"] = unit
    return plan


def _date(text: Any) -> dt.date | None:
    try:
        return dt.date.fromisoformat(str(text)) if text else None
    except ValueError:
        return None


def date_note(prescription_date: dt.date | None, dispensed: dt.date | None) -> str | None:
    if prescription_date is None or dispensed is None:
        return None
    gap = (dispensed - prescription_date).days
    if gap < 0 or gap > DATE_GAP_DAYS:
        return "약봉투 조제일이 처방일과 많이 달라요. 같은 처방으로 받은 약봉투인지 확인해 주세요."
    return None


# ------------------------------------------------------------------ 처방 상세·가이드에서 읽기
def pill_bag_of(snapshot: dict[str, Any] | None, current_name: str | None) -> dict[str, Any] | None:
    """약 스냅샷 → 더한 약봉투 값. 없거나 보호자가 약 이름을 바꿨으면 None (약국 안내와 같은 규칙)."""
    if not isinstance(snapshot, dict) or not isinstance(snapshot.get("pill_bag"), dict):
        return None
    if re.sub(r"\s", "", snapshot.get("name") or "") != re.sub(r"\s", "", current_name or ""):
        return None
    return snapshot["pill_bag"]


def has_pill_bag(medications: list[Any]) -> bool:
    """약봉투를 더한 처방인지 — 약 하나라도 스냅샷에 pill_bag이 있으면 더한 것이다 (이름을 바꿔도 더한 사실은 남는다)."""
    return any(
        isinstance(getattr(m, "ocr_value_snapshot", None), dict) and "pill_bag" in m.ocr_value_snapshot
        for m in medications
    )


def dispensed_date_of(medications: list[Any]) -> dt.date | None:
    for m in medications:
        snapshot = getattr(m, "ocr_value_snapshot", None)
        if isinstance(snapshot, dict) and isinstance(snapshot.get("pill_bag"), dict):
            return _date(snapshot["pill_bag"].get("dispensed_date"))
    return None


def medication_mismatches(medication: Any) -> list[str]:
    bag = pill_bag_of(getattr(medication, "ocr_value_snapshot", None), getattr(medication, "name", None))
    if bag is None:
        return []
    current = {k: getattr(medication, k, None) for k in (*COMPARED, "unit")}
    return mismatched_fields(current, bag)


# ------------------------------------------------------------------ API 본체
@dataclass
class AttachResult:
    prescription: Prescription
    dispensed_date: dt.date | None
    matched: list[dict[str, Any]] = field(default_factory=list)  # [{medication_id, name, filled, mismatched}]
    unmatched_bag_names: list[str] = field(default_factory=list)
    # 오독일 수도 있어 채우지 않은 짝 [{medication_id, name(처방전), bag_name(약봉투)}]
    needs_check: list[dict[str, Any]] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


async def _read_pill_bag(image: bytes) -> dict[str, Any]:
    try:
        result = await run_in_threadpool(run_ocr, image, SourceType.PILL_BAG.value)
    except OcrInputError as error:
        raise PrescriptionImageError(IMAGE_TYPE_MESSAGE) from error
    except OcrError as error:
        raise OcrFailedError(OCR_FAILED_MESSAGE) from error
    judgement = judge_ocr_confidence(result)
    if judgement["level"] == RETAKE:
        log_retake(SourceType.PILL_BAG.value, len(result.get("medications") or []), judgement)
        raise OcrLowConfidenceError(judgement)
    return result


def _check_can_attach(prescription: Prescription, medications: list[Medication]) -> None:
    if prescription.source_type != SourceType.PRESCRIPTION:
        raise PillBagConflictError(MSG_NOT_PRESCRIPTION)
    if prescription.status != PrescriptionStatus.OCR_DONE:
        raise PillBagConflictError(MSG_NOT_OCR_DONE)
    if has_pill_bag(medications):
        raise PillBagConflictError(MSG_ALREADY)


def _kept_field_confidence(snapshot: dict, bag_med: dict, skipped: set[str]) -> dict[str, float]:
    """처방전 값을 그대로 쓰는 칸도 약봉투에서 흐리게 읽었으면 확인한다. 원래 더 낮은 신뢰도는 올리지 않는다."""
    confidence = snapshot.get("field_confidence")
    if not isinstance(confidence, dict):
        return {}
    bag_confidence = bag_med.get("field_confidence") or {}
    kept = {}
    for key in ("dose_per_time", "unit", "daily_count", "total_days", "max_daily_count"):
        if key in skipped or snapshot.get(key) in (None, "") or bag_med.get(key) in (None, ""):
            continue
        score = bag_confidence.get(key)
        if not isinstance(score, int | float) or isinstance(score, bool) or not is_low_confidence(score):
            continue
        previous = confidence.get(key)
        kept[key] = (
            min(previous, score) if isinstance(previous, int | float) and not isinstance(previous, bool) else score
        )
    return kept


def _updated_snapshot(
    med: Medication,
    bag_med: dict[str, Any],
    plan: dict[str, Any],
    dispensed: str | None,
    confirmed: list[str] | None = None,
) -> dict:
    snapshot = dict(med.ocr_value_snapshot) if isinstance(med.ocr_value_snapshot, dict) else {"name": med.name}
    # 채운 칸의 신뢰도는 약봉투에서 읽은 신뢰도로 바꾼다 → 확인 화면의 '확인 필요'(low_fields)가 약봉투 값 기준이 된다
    keeps_confidence = isinstance(snapshot.get("field_confidence"), dict) or isinstance(
        bag_med.get("field_confidence"), dict
    )
    confidence = dict(snapshot.get("field_confidence") or {})
    bag_confidence = bag_med.get("field_confidence") or {}
    kept = _kept_field_confidence(snapshot, bag_med, set(plan).union(confirmed or []))
    confidence.update(kept)
    changed = plan.keys() | kept.keys()
    if snapshot.get("as_needed_low_fields"):
        snapshot["as_needed_low_fields"] = [key for key in snapshot["as_needed_low_fields"] if key not in changed]
    mismatched = changed.intersection(bag_med.get("number_mismatch_fields") or [])
    if mismatched:
        snapshot["number_mismatch_fields"] = sorted(mismatched.union(snapshot.get("number_mismatch_fields") or []))
    if bag_med.get("as_needed_check") is True:
        snapshot["as_needed_check"] = True
    for key, value in plan.items():
        snapshot[key] = value
        confidence[key] = bag_confidence.get(key)
    # 값이 같아 신뢰도만 확정한 칸 (채운 칸 filled와 따로 남긴다)
    for key in confirmed or []:
        confidence[key] = bag_confidence.get(key)
    if "unit" in plan:
        snapshot["unit_source"] = "read"
    if keeps_confidence:
        snapshot["field_confidence"] = confidence
    if bag_med.get("pharmacy_info"):
        snapshot["pharmacy_info"] = bag_med["pharmacy_info"]
    snapshot["pill_bag"] = {**bag_values(bag_med), "dispensed_date": dispensed, "filled": sorted(plan)}
    if confirmed:
        snapshot["pill_bag"]["confirmed"] = sorted(confirmed)
    return snapshot


async def attach_pill_bag(prescription: Prescription, image: bytes, content_type: str) -> AttachResult:
    """약봉투 사진·PDF를 읽어 처방전 약에 더한다. 실패하면 아무것도 바꾸지 않는다."""
    image, _ = await prepare_upload(image, content_type)
    _check_can_attach(prescription, await Medication.filter(prescription_id=prescription.id).order_by("id"))
    bag = await _read_pill_bag(image)

    async with in_transaction():
        # 같은 처방에 약봉투를 동시에 두 번 더하지 않게 처방 행을 잠그고 다시 확인한다
        locked = await Prescription.filter(id=prescription.id).select_for_update().get()
        medications = await Medication.filter(prescription_id=locked.id).order_by("id").select_for_update()
        _check_can_attach(locked, medications)
        bag_meds = bag.get("medications") or []
        rx_meds = [{"name": m.name, "dose_per_time": m.dose_per_time, "total_days": m.total_days} for m in medications]
        pairs = pair_medications(rx_meds, bag_meds)
        if not pairs:
            raise PillBagNoMatchError(MSG_NO_MATCH)
        dispensed = bag.get("prescription_date")  # 약봉투는 조제일자가 이 칸에 온다 (ocr_result_formatter)
        result = AttachResult(prescription=locked, dispensed_date=_date(dispensed))
        for i, j in sorted(pairs.items()):
            med, bag_med = medications[i], bag_meds[j]
            plan = fill_plan(med, bag_med)
            confirmed = confirm_plan(med, bag_med)
            db_values = medication_fields_from_ocr(bag_med)  # DB 칸 형식 (Decimal·열거형)
            for key in plan:
                setattr(med, key, db_values[key])
            med.ocr_value_snapshot = _updated_snapshot(med, bag_med, plan, dispensed, confirmed)
            # updated_at도 올려야 함께 돌보는 보호자 화면이 바뀐 약을 다시 받는다 (child_data_versions)
            await med.save(update_fields=[*plan, "ocr_value_snapshot", "updated_at"])
            result.matched.append(
                {
                    "medication_id": med.id,
                    "name": med.name,
                    "filled": sorted(plan),
                    "mismatched": medication_mismatches(med),
                }
            )
        maybe = check_pairs(rx_meds, bag_meds, pairs)
        result.needs_check = [
            {"medication_id": medications[i].id, "name": medications[i].name, "bag_name": bag_meds[j].get("name") or ""}
            for i, j in sorted(maybe.items())
        ]
        seen = {*pairs.values(), *maybe.values()}
        result.unmatched_bag_names = [b.get("name") or "" for j, b in enumerate(bag_meds) if j not in seen]
        note = date_note(locked.prescription_date, result.dispensed_date)
        if note:
            result.notes.append(note)
    return result
