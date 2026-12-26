"""처방 약의 최초 OCR 값(medication.ocr_value_snapshot) 읽기 — DB 칸을 더하지 않고 스냅샷에서 꺼낸다.

1) 약 이름 자동 보정 확인 (name_review: none | notice | required)
   snapshot["name"]은 처음 저장한 이름(보정했으면 보정된 이름), snapshot["name_before_correction"]은 처음 인식한 이름.
   서버에 저장된 OCR 값(스냅샷·보험코드)만 보고 정한다. 화면이 보낸 값으로 정하지 않는다.
   - 보정한 약
       믿을 수 있는 보험코드가 허가정보에 있고, 그 코드 품목과 보정된 이름이 같은 제품(같은 품목·함량·제형) → notice (code_confirmed)
       믿을 수 있는 보험코드가 허가정보에 있는데 보정된 이름과 다른 제품                                  → required (code_conflict)
       코드로 확인할 수 없을 때(약봉투·코드 없음·허가정보에 없음·코드 신뢰도 낮음)는 아래를 모두 만족해야 notice:
         · 상표가 그대로이고 숫자(함량)가 바뀌지 않음 — 상표가 같다는 것만으로는 부족하다
         · 지금 OCR 보정 로직으로 다시 고쳐도 같은 이름이 나옴(보정 근거가 그대로 유효)
         · 보정된 이름이 허가정보의 공식 제품 하나로 정해짐(같은 이름·함량·제형의 품목이 있고, 함량·성분이 하나)
                                                                                                      → notice (product_confirmed)
       그 밖에는                                                                                      → required (name_only)
   - 보정하지 않은 약
       믿을 수 있는 보험코드 품목과 이름이 허가정보에서 각각 찾아지는데 서로 다른 제품                   → required (code_conflict)
       그 밖에는                                                                                      → none
   성분이 같거나 글자가 비슷하다는 것만으로 같은 약으로 보지 않는다(품목·함량·제형까지 같아야 한다).
   '믿을 수 있는 보험코드': field_confidence에 insurance_code 신뢰도가 있으면 0.8 이상일 때만. 항목별 신뢰도를 남긴
   데이터인데 코드 신뢰도가 빠졌으면 믿지 않는다. 항목별 신뢰도가 없는 예전 데이터는 지금까지처럼 코드를 본다.

2) 보험코드를 약 정보·약효 조회에 쓸지 (insurance_code_for_lookup)
   - 보정했거나 보호자가 이름을 바꾼 약: 지금 이름과 코드가 같은 제품일 때만 쓴다.
   - 손대지 않은 약: 코드와 이름이 서로 다른 제품으로 확인되면 쓰지 않고, 그 밖에는 지금까지처럼 쓴다.
   - 코드 신뢰도가 0.8 미만(또는 항목별 신뢰도는 있는데 코드 신뢰도가 없음)이면 쓰지 않는다.
   보호자가 '이름이 맞아요'로 확인해도 충돌한 코드는 쓰지 않는다(이름 그대로라 위 '손대지 않은 약' 규칙). DB 값은 바꾸지 않는다.

3) 항목별 신뢰도 (field_checks) — OCR이 스냅샷에 field_confidence·unit_source를 남긴 약만
   snapshot["field_confidence"] = {"name", "dose_per_time", "unit", "daily_count", "max_daily_count",
                                   "total_days", "usage"} → 0~1 (그 칸을 만든 글자 상자들의 CLOVA 신뢰도) 또는 None
   snapshot["unit_source"] = "read"(단위를 읽음) | "inferred"(이름·제형으로 짐작) | None(단위 없음)
   - 0.8 미만인 칸만 확인 필요. 정확히 0.8은 정상. 약 전체 평균 신뢰도(confidence)는 쓰지 않는다.
   - 약봉투는 같은 약의 영수증 숫자와 다르면 OCR이 1회 양·횟수·일수 칸을 0.79 이하로 낮춰 보낸다.
     글자가 흐린 것이 아니라 두 표가 다르다는 뜻이다.
   - 약봉투 1회 양을 일부만 읽었거나 번호와 구분하기 어려우면 OCR이 값은 그대로 두고 dose_per_time 칸의 신뢰도만 0.79 이하로 낮춰 보낸다.
   - 값을 읽었는데 그 칸 신뢰도가 없으면 정상으로 치지 않고 확인 필요로 둔다.
     예외: usage는 신뢰도가 없으면 묻지 않는다. 약봉투 맨 아래 '☑식후 30분' 체크 칸 글자로만 만든 용법은
     OCR이 신뢰도를 주지 않는다(체크 상자 신뢰도가 낮게 나와 봉투의 약 전부가 경고됐다, 2026-12-03 결정).
   - OCR이 읽지 못한 칸(값 없음)은 화면의 '비어 있음' 경고가 따로 맡는다.
   - 보호자가 고친 칸은 더 묻지 않는다(지금 값이 OCR 값과 다르면 뺀다).
   - 짐작한 단위는 신뢰도로 보지 않고 unit_inferred로 따로 알린다.
   - field_confidence가 없는 예전 데이터는 None을 돌려줘 화면이 예전 방식(약 한 줄 신뢰도)으로 경고하게 한다.
"""

from __future__ import annotations

import re
from decimal import Decimal
from enum import Enum
from typing import Any, Literal

from ocr import is_low_confidence
from ocr.drug_name_spelling_correction import (
    compare_key,
    correct_drug_name,
    digits_of,
    forms_agree,
    split_brand_and_rest,
)

NameReview = Literal["none", "notice", "required"]
# 화면 칸 확인에 쓰는 항목. 보험코드 신뢰도(field_confidence["insurance_code"])는 화면 칸이 아니라 코드를 믿을지에만 쓴다.
FIELD_KEYS = ("name", "dose_per_time", "unit", "daily_count", "max_daily_count", "total_days", "usage")


def _key(name: str | None) -> str:
    return "".join((name or "").split())


def corrected_names(snapshot: Any) -> tuple[str | None, str | None]:
    """(자동 보정된 이름, 처음 인식한 이름). 보정하지 않은 약·OCR 기록이 없는 약은 (None, None)."""
    if not isinstance(snapshot, dict):
        return None, None
    before = snapshot.get("name_before_correction")
    name = snapshot.get("name")
    if not before or not name or _key(before) == _key(name):
        return None, None
    return str(name), str(before)


def _index() -> Any:
    from app.services.guide.permit_ingredient_index import default_permit_index  # 가이드 색인을 처음 쓸 때 읽는다

    return default_permit_index()


def _code_items(code: str | None) -> list[Any]:
    digits = re.sub(r"\D", "", code or "")
    return list(_index().by_edi.get(digits, [])) if digits else []


def _name_items(name: str | None) -> list[Any]:
    from app.services.guide.permit_ingredient_index import name_key

    key = name_key(name)
    return list(_index().by_name.get(key, [])) if key else []


def _same_strength(name: str, item_name: str) -> bool:
    """약 이름과 허가 품목의 함량이 같은지. 이름에 함량이 없으면 True.

    함량은 가이드와 같은 기준(name_strength, 단위가 붙은 숫자)으로 읽는다: '비유피-4정20밀리그램'은 4가 아니라 20mg.
    단위 없는 숫자('타치온정50')는 name_key가 이름의 일부로 남겨 _name_items에서 이미 걸러진다.
    """
    from app.services.guide.permit_ingredient_index import name_strength

    read = name_strength(name)
    return read is None or read == name_strength(item_name)


def product_matches(code: str | None, name: str | None) -> list[Any]:
    """보험코드 품목과 이름이 가리키는 같은 제품(같은 품목기준코드, 이름에 함량이 있으면 함량도 같음). 없으면 []."""
    if not (name or "").strip():
        return []
    by_name = {item.item_seq for item in _name_items(name)}
    return [
        item
        for item in _code_items(code)
        if item.item_seq in by_name
        and _same_strength(name or "", item.item_name)
        and forms_agree(name or "", item.item_name)
    ]


def code_conflicts(code: str | None, name: str | None) -> bool:
    """코드 품목과 이름 품목이 허가정보에서 각각 찾아지는데 같은 제품이 아닌지. 어느 쪽이든 못 찾으면 False(판단 못 함)."""
    return bool(_code_items(code)) and bool(_name_items(name)) and not product_matches(code, name)


def code_matches_name(code: str | None, name: str | None) -> bool:
    """보험코드 품목과 약 이름이 같은 제품인지. 확인할 수 없으면 False."""
    return bool(product_matches(code, name))


def code_is_reliable(snapshot: Any) -> bool:
    """OCR이 읽은 보험코드를 믿을 수 있는지. 항목별 신뢰도가 없는 예전 데이터는 지금까지처럼 True."""
    confidence = snapshot.get("field_confidence") if isinstance(snapshot, dict) else None
    if not isinstance(confidence, dict):
        return True
    value = confidence.get("insurance_code")
    return isinstance(value, int | float) and not is_low_confidence(float(value))


def _reviewed_code(medication: Any) -> str | None:
    """확인 단계를 정할 때 쓰는 보험코드 — 믿을 수 없으면 None(코드 없는 약처럼 본다)."""
    code = getattr(medication, "insurance_code", None)
    return code if code and code_is_reliable(getattr(medication, "ocr_value_snapshot", None)) else None


def same_product_without_code(original: str, corrected: str, ocr_code: str | None) -> bool:
    """코드 없이 고친 이름이 같은 제품을 가리킨다고 볼 근거가 충분한지 (상표만 같다고 되지 않는다)."""
    from app.services.guide.permit_ingredient_index import name_strength

    same_brand = compare_key(split_brand_and_rest(original)[0]) == compare_key(split_brand_and_rest(corrected)[0])
    if not same_brand or digits_of(original) != digits_of(corrected):
        return False
    # OCR 보정 근거가 지금 사전으로도 그대로인지 (같은 입력 → 같은 보정 결과)
    if correct_drug_name(original, ocr_code).name != corrected:
        return False
    # 공식 제품 정보: 같은 이름·함량·제형의 허가 품목이 있고, 그 품목들의 함량과 성분이 하나로 정해지는지
    items = [
        item
        for item in _name_items(corrected)
        if _same_strength(corrected, item.item_name) and forms_agree(corrected, item.item_name)
    ]
    return (
        bool(items)
        and len({name_strength(item.item_name) for item in items}) == 1
        and len({item.ingredients for item in items}) == 1
    )


def asks_as_needed(medication: Any) -> bool:
    """OCR이 필요시 여부를 묻는 약 중 이미 필요시이거나 보호자가 고친 약은 뺀다."""
    snapshot = medication.ocr_value_snapshot
    return (
        isinstance(snapshot, dict)
        and snapshot.get("as_needed_check") is True
        and not medication.as_needed
        and not medication.is_user_edited
    )


def name_review(medication: Any) -> tuple[NameReview, str | None]:
    """(확인 단계, 이유). 서버에 저장된 OCR 값(스냅샷·보험코드)으로만 정한다."""
    snapshot = getattr(medication, "ocr_value_snapshot", None)
    if not isinstance(snapshot, dict):
        return "none", None
    code = _reviewed_code(medication)
    corrected, original = corrected_names(snapshot)
    if corrected is None:
        return ("required", "code_conflict") if code_conflicts(code, snapshot.get("name")) else ("none", None)
    if _code_items(code):
        return ("notice", "code_confirmed") if product_matches(code, corrected) else ("required", "code_conflict")
    if same_product_without_code(original, corrected, getattr(medication, "insurance_code", None)):
        return "notice", "product_confirmed"
    return "required", "name_only"


def insurance_code_for_lookup(medication: Any) -> str | None:
    """약 정보·약효를 찾을 때 쓸 보험코드. 이름과 다른 제품을 가리키면 None."""
    code = getattr(medication, "insurance_code", None)
    snapshot = getattr(medication, "ocr_value_snapshot", None)
    if not code or not isinstance(snapshot, dict):
        return code
    if not code_is_reliable(snapshot):
        return None
    name = getattr(medication, "name", None)
    auto_corrected = corrected_names(snapshot) != (None, None)
    renamed = _key(name) != _key(snapshot.get("name"))
    if auto_corrected or renamed:
        return code if code_matches_name(code, name) else None
    return None if code_conflicts(code, name) else code


def _plain(value: Any) -> Any:
    """DB 값·스냅샷 값 비교용 (Decimal 4.00 ↔ 4.0, 열거형 ↔ 글자)."""
    if isinstance(value, Enum):
        value = value.value
    if isinstance(value, bool) or value is None:
        return value
    if isinstance(value, int | float | Decimal):
        return float(value)
    return str(value).strip()


def field_checks(medication: Any) -> tuple[list[str] | None, bool | None]:
    """(확인 필요한 칸 목록, 단위를 짐작했는지). field_confidence가 없는 예전 데이터는 (None, None)."""
    snapshot = getattr(medication, "ocr_value_snapshot", None)
    if not isinstance(snapshot, dict):
        return None, None
    source = snapshot.get("unit_source")
    unit_inferred = None if source is None else source == "inferred"
    confidence = snapshot.get("field_confidence")
    if not isinstance(confidence, dict):
        return None, unit_inferred
    low = []
    for key in FIELD_KEYS:
        if key == "unit" and unit_inferred:
            continue
        if key == "name" and corrected_names(snapshot) != (None, None):
            continue  # 보정한 이름은 name_review가 따로 확인한다
        read = snapshot.get(key)
        if read is None or read == "":
            continue  # 읽지 못한 칸 — 화면의 '비어 있음'이 맡는다
        if _plain(getattr(medication, key, None)) != _plain(read):
            continue  # 보호자가 고친 칸
        value = confidence.get(key)
        if key == "usage" and value is None:
            continue  # 약봉투 체크 칸 글자로만 만든 용법 — 읽은 상자가 없어 신뢰도가 없다
        if not isinstance(value, int | float) or is_low_confidence(float(value)):
            low.append(key)
    return low, unit_inferred
