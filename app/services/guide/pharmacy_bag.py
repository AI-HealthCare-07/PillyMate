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

from app.services.drug_lookup import get_drug_index, parse_name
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


# 처방 용법이 약 모양(제형)과 맞지 않음: OCR·입력 실수로 점안액에 '복용', 패취에 '바름', 질정에 '식후 30분'이
# 들어오면 LLM·후처리가 어느 쪽을 따를지 정할 수 없다. 문장을 고치지 않고 약사 확인 이유만 켠다 (pill_bag_mismatch와 같은 자리)
USAGE_FORM_REASON = "처방 용법이 약의 모양과 맞지 않아 보여요"
_U_RUB = re.compile(r"바름|바르|도포")
_U_STICK = re.compile(r"붙임|붙이|부착")
_U_INGEST = re.compile(r"복용|먹|마시|씹|삼키|(?:물|음식|분유|우유|주스)[^,\s]{0,4}\s*(?:에\s*)?(?:섞|타)")
_U_OTHER_ROUTE = re.compile(r"점안|눈에|콧구멍|코에|분무|항문|질내|삽입")  # 먹는 약에 이 경로 낱말이면 어긋남


_ORAL_DOSAGE_FORMS = ("TABLET", "CAPSULE", "SYRUP", "DRY_SYRUP", "POWDER")
# 이름에서 제형으로 읽는 '겔'은 이름 끝의 것만 ('케프겔', '디비겔0.1%겔'). '겔포스'·'알마겔정'·'겔현탁액'·'사포겔SR정'의 겔은 상표·성분 글자다
_GEL_FORM = re.compile(r"겔(?![가-힣])(?!.*(?:정|캡슐|현탁))")


def _permit_atc(names: list[str]) -> set[str]:
    """같은 상표의 허가 품목(app/data/drug_permit.csv)이 가진 ATC 코드들. 이름을 찾지 못하면 빈 집합."""
    index = get_drug_index()
    for n in names if index else []:
        if records := index.by_stem.get(parse_name(n).stem or ""):
            return {r.atc_code or "" for r in records}
    return set()


def _med_kind(m: dict[str, Any]) -> str | None:  # noqa: C901
    """쓰는 길: eye·patch·insert·rub·oral. 이름 글자만으로 정할 수 없으면 None (경고를 켜지 않는다, #210 리뷰)."""
    n = f"{m.get('name') or ''} {m.get('name_on_prescription') or ''}"
    # 괄호 속 '겔'은 성분 이름이라 제형으로 읽지 않는다 ('겔포스현탁액(인산알루미늄겔)')
    names = [s for k in ("name", "name_on_prescription") if (s := re.split(r"[(\[（［]", m.get(k) or "")[0].strip())]
    brand = " ".join(names)
    is_oral = m.get("route") == "ORAL" or m.get("dosage_form") in _ORAL_DOSAGE_FORMS
    if re.search(r"점안|눈연고", n) or m.get("dosage_form") == "EYE_DROP":
        return "eye"
    if "안연고" in n:  # '박트리안연고'처럼 상표 끝 글자가 겹친 피부약(ATC D)은 바르는 약이다
        atc = _permit_atc(names)
        return "rub" if atc and all(a.startswith("D") for a in atc) else "eye"
    if re.search(r"패취|패치|첩부|플라스타|카타플라스마", n):
        return "patch"
    if re.search(r"좌제|좌약|관장", n):
        return "insert"
    if "질정" in brand:
        # '세프프로질정'·'도네페질정'은 성분 이름 끝 글자가 겹친 먹는 정제다. OCR은 진짜 질정도 ORAL·TABLET으로 넣으므로
        # 처방 경로로는 가릴 수 없어 허가 품목의 ATC 코드(G: 비뇨생식기)로 정하고, 찾지 못하면 판단하지 않는다
        atc = _permit_atc(names)
        if atc and all(a.startswith("G") for a in atc):
            return "insert"
        if not atc or any(a.startswith("G") or not a for a in atc):
            return None
    if re.search(r"크림|연고|로션|외용액|스프레이|에어로솔", n) or (_GEL_FORM.search(brand) and not is_oral):
        return "rub"
    return "oral" if is_oral else None


def usage_form_conflict_reason(m: dict[str, Any]) -> str | None:
    """약 이름·제형으로 본 쓰는 방법과 처방 용법의 낱말이 서로 다른 경로를 말하면 약사 확인 이유. 모르면 None."""
    # 처방전 양식의 두루 쓰는 말 '복용(사용)'은 먹는 약이라는 뜻이 아니다
    u = re.sub(r"복용\s*\(\s*사용\s*\)", "사용", m.get("usage") or "")
    # 식후·식전·공복처럼 때만 말하는 낱말은 먹는 길의 증거로 보지 않는다(약국이 모든 약에 찍기도 함)
    oral = _U_INGEST.search(u)
    kind = _med_kind(m)
    eye_ointment = bool(
        re.search(r"안연고|눈연고|안약연고", f"{m.get('name') or ''} {m.get('name_on_prescription') or ''}")
    )
    eye_word = re.search(r"눈|점안", u)
    bad = (
        (kind == "eye" and ((oral and not eye_word) or (_U_RUB.search(u) and not (eye_ointment and eye_word))))
        or (kind == "patch" and _U_RUB.search(u))
        or (kind == "insert" and (oral or _U_RUB.search(u)))
        or (kind == "rub" and oral and not _U_RUB.search(u))
        or (kind == "oral" and (_U_RUB.search(u) or _U_STICK.search(u) or _U_OTHER_ROUTE.search(u)))
    )
    return USAGE_FORM_REASON if bad else None
