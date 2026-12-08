"""약봉투에 약국이 인쇄한 약 정보(분류·효능·성상·주의·보관)를 가이드에 쓰기.

흐름
  OCR(medicine_bag_parser) → ocr_result_formatter가 약마다 pharmacy_info로 담음
  → 처방 등록 때 medication.ocr_value_snapshot(JSON)에 그대로 저장 (DB 칸 추가 없음)
  → 가이드 만들 때 guide_inputs()가 snapshot에서 꺼냄 (pharmacy_info_from_snapshot)
  → references 맨 앞에 '약국 안내(약봉투): …'로 넣음 (with_pharmacy_references)
     prompts.py: '약국 안내(약봉투)'로 시작하는 reference는 조제 약사 안내라 반대되는 말을 쓰지 않는다
  → 보관법·주의 표시도 약봉투 값을 먼저 쓴다 (generator.assemble이 m['storage']를 우선)
     주의 칸에만 인쇄된 '냉장 금지'·'차광'은 보관 칸 뒤에 붙인다 (storage_with_caution)

약봉투 정보는 그 약을 실제로 조제한 약국이 쓴 것이라, 같은 성분의 다른 제품 문서보다 이 약에 정확하다.
(예: 세파클러건조시럽 — 다른 제품 문서는 '실온', 이 약봉투는 '냉장보관·흔들어서 복용')

보호자가 확정 화면에서 약 이름을 바꿨으면 다른 약일 수 있으니 쓰지 않는다.
"""

from __future__ import annotations

import re
from typing import Any

from app.services.guide.storage_wording import bag_storage_words

PHARMACY_PREFIX = "약국 안내(약봉투): "  # prompts.py·merge.py와 같은 머리말
SEPARATOR = " / 추가 참고: "
INFO_KEYS = ("category", "efficacy", "looks", "caution", "storage")


def _same_name(a: str | None, b: str | None) -> bool:
    return "".join((a or "").split()) == "".join((b or "").split())


def pharmacy_info_from_snapshot(snapshot: dict[str, Any] | None, current_name: str | None) -> dict[str, str] | None:
    """medication.ocr_value_snapshot → 약봉투 정보. 없거나, 보호자가 약 이름을 바꿨으면 None."""
    if not isinstance(snapshot, dict):
        return None
    info = snapshot.get("pharmacy_info")
    if not isinstance(info, dict) or not _same_name(snapshot.get("name"), current_name):
        return None
    cleaned = {k: str(info[k]).strip() for k in INFO_KEYS if info.get(k) and str(info[k]).strip()}
    return cleaned or None


def pharmacy_reference(info: dict[str, str] | None) -> str | None:
    """약봉투 정보 → LLM 참조 문장. '약국 안내(약봉투): [항생연고] 피부 세균 감염을 … / 주의: … / 보관: …'"""
    if not info:
        return None
    head = " ".join(p for p in (f"[{info['category']}]" if info.get("category") else "", info.get("efficacy", "")) if p)
    parts = [
        head,
        f"생김새: {info['looks']}" if info.get("looks") else "",
        f"주의: {info['caution']}" if info.get("caution") else "",
        f"보관: {info['storage']}" if info.get("storage") else "",
    ]
    text = " / ".join(p for p in parts if p)
    return PHARMACY_PREFIX + text if text else None


# 주의 칸에서 보관 칸 뒤에 붙이는 낱말 → 표기. 이것만 붙인다 (허용 목록, 이 순서로).
# 냉장·실온·냉동은 붙이지 않는다: '냉장고에 넣지 마세요'·'냉동하지 마세요'는 낱말만 보면 뜻이 뒤집히고,
# '개봉 후 냉장보관'은 보관 칸의 '실온보관'과 엇갈린다. 부정어 목록을 늘려 막지 않는다 (Task 3 리뷰, 2026-12-08).
CAUTION_STORAGE_LABELS = {"냉장 금지": "냉장 금지", "차광": "차광보관"}
# '차광(보관)하지 않아도 됩니다'처럼 '차광' 뒤에 '하지'가 오면 뜻을 확신할 수 없어 '차광'을 붙이지 않는다 (재리뷰)
_LIGHT_WITH_HAJI = re.compile(r"차\s*광\s*(?:보\s*관\s*)?하\s*지")


def storage_with_caution(storage: str | None, caution: str | None) -> str | None:
    """약봉투 보관 칸 + 주의 칸에만 있는 '냉장 금지'·'차광'. '실온보관' + 주의 '냉장 금지' → '실온보관 (냉장 금지)'.

    소아 5차 bag5_18·3차 bag3_08·bag3_21 클래리트로마이신: 보관 칸은 '실온보관', '냉장 금지'는 주의 칸에만 있어
    보관 카드에서 빠졌다. 주의 칸의 인쇄 글자는 쓰지 않고 낱말(bag_storage_words)로 판단해 정해진 표기로 붙인다
    ('냉장보관하지 마세요'를 글자째 꺼내면 '냉장보관'이 되어 뜻이 뒤집힌다).
    - 보관 칸이 비면 붙이지 않는다: 카드는 예전처럼 문서 보관법을 쓰고, 약봉투 보관 카드로 취급되지 않는다.
    - 보관 칸이 '냉장'인데 주의 칸이 '냉장 금지'면 서로 반대라 합치지 않고 보관 칸을 그대로 둔다
      (약사 확인은 pharmacy_fields가 storage_conflicts_with_caution으로 켠다).
    - 주의 칸에 '차광(보관)하지'가 있으면 '차광'을 붙이지 않는다.
    """
    if not storage:
        return storage
    have = bag_storage_words(storage)
    extra = (bag_storage_words(caution) & CAUTION_STORAGE_LABELS.keys()) - have
    if "냉장" in have:  # 냉장 약에 '냉장 금지'를 붙이면 서로 반대가 된다
        extra.discard("냉장 금지")
    if _LIGHT_WITH_HAJI.search(caution or ""):
        extra.discard("차광")
    if not extra:
        return storage
    return f"{storage} ({', '.join(label for word, label in CAUTION_STORAGE_LABELS.items() if word in extra)})"


# 약사 확인 이유는 30자 안팎으로 짧게 (다른 코드 이유와 80자 안에서 이어 붙여도 남도록, generator.ALLERGY_RULES와 같은 기준)
STORAGE_CONFLICT_REASON = "약봉투의 냉장 보관 안내가 서로 달라요"


def storage_conflicts_with_caution(storage: str | None, caution: str | None) -> bool:
    """약봉투 보관 칸과 주의 칸이 냉장을 서로 반대로 말하나. '냉장보관' + '냉장 금지', '실온보관, 냉장 금지' + '냉장 보관'.

    storage_with_caution은 이때 합치지 않고 보관 칸을 그대로 두는데, 어느 쪽이 맞는지 모르니 약사 확인을 켠다 (#127 리뷰).
    낱말은 bag_storage_words(좁게)로 읽어, 금지가 확실하지 않은 문장('냉장보관하지 않아도 됩니다')은 반대로 보지 않는다.
    """
    have, said = bag_storage_words(storage), bag_storage_words(caution)
    return ("냉장" in have and "냉장 금지" in said) or ("냉장 금지" in have and "냉장" in said)


def pharmacy_fields(info: dict[str, str] | None) -> dict[str, Any]:
    """guide_inputs()의 약 dict에 더할 칸. generator가 storage·pharmacy_caution·has_pharmacy_info를 이미 읽는다.

    pharmacy_storage_conflict: 보관 칸과 주의 칸이 서로 반대면 약사 확인 이유. service.generate_guide가 rule_flags로 넘긴다.
    """
    if not info:
        return {"pharmacy_info": None, "has_pharmacy_info": False}
    conflict = storage_conflicts_with_caution(info.get("storage"), info.get("caution"))
    return {
        "pharmacy_info": info,
        "has_pharmacy_info": True,
        "storage": storage_with_caution(info.get("storage"), info.get("caution")),  # 카드의 보관법: 약봉투 값이 우선
        "pharmacy_caution": info.get("caution"),  # 제형 요령(흔들어 등)의 근거, LLM 실패 시 주의
        "pharmacy_storage_conflict": STORAGE_CONFLICT_REASON if conflict else None,
    }


def with_pharmacy_references(references: dict[int, str], medications: list[dict[str, Any]]) -> dict[int, str]:
    """약봉투 정보가 있는 약은 그 안내를 reference 맨 앞에 둔다. 다른 문서(검수·검수 전)는 뒤에 '추가 참고'로 남긴다."""
    out = dict(references)
    for m in medications:
        bag = pharmacy_reference(m.get("pharmacy_info"))
        if not bag:
            continue
        mid = m["medication_id"]
        out[mid] = f"{bag}{SEPARATOR}{out[mid]}" if out.get(mid) else bag
    return out
