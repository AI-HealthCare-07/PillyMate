"""등록한 '약 계열' 알레르기·기저질환을 그 약의 식약처 허가 문장으로만 연결한다 (계열이 같다는 이유만으로는 걸지 않음).

generator._allergy_hits 끝에서 add_label_hits를 부른다 (운영 규칙 → 같은 성분 → 허가정보 첨가제 → [여기]).
  - 같은 성분: 허가 품목 성분 이름(한글)과 알레르기 입력이 염 낱말을 뺀 뒤 같을 때만 (포함 아님 — 레보세티리진 ≠ 세티리진).
  - 계열: 낱말표 CLASS_WORDS(보호자 입력 → 허가 문장에서 찾을 낱말, 약사 검토 대상)의 낱말과 과민·알레르기 낱말이 함께 든
    허가 금기·경고 항목이 있을 때만. '…와 병용 시' 조건 항목은 이 약 단독 금기가 아니라 쓰지 않는다.
    문장은 허가 원문 인용 + '먹이기 전에 확인'.
service.generate_guide는 apply_allergy_cautions 뒤에 apply_label_followups를 부른다.
  - 무관 알레르기: 어떤 규칙에도 판단할 수 없고 그 약 허가 문장에도 없는 입력이 든 LLM 알레르기 문장은 뺀다 (예: 우유).
  - 기저질환: 처방 메모 '기저질환: …'의 질환이 그 약 허가 금기·주의 항목에 있을 때만 허가 문장 인용 + 약사 확인.
근거: docs/experiments/복약가이드_안전보정_통합검증_2026-12-10.md '기능별 실험 근거' (S8, 전문가 검토 전).
"""

from __future__ import annotations

import re
from functools import lru_cache
from typing import Any

from app.services.guide import taboo_notice as tn

CLASS_WORDS = {  # 입력 낱말 → 허가 문장에서 찾을 계열 낱말 (약사 검토 전 초안)
    "세팔로스포린": ("세팔로스포린", "세펨"),
    "세펨": ("세팔로스포린", "세펨"),
    "페니실린": ("페니실린",),
    "베타락탐": ("베타락탐", "β-락탐", "페니실린", "세펨", "세팔로스포린"),
    "퀴놀론": ("퀴놀론",),
    "마크로라이드": ("마크로라이드", "마크롤라이드"),
    "마크롤라이드": ("마크로라이드", "마크롤라이드"),
    "설파": ("설폰아미드", "설파"),
    "설폰아미드": ("설폰아미드", "설파"),
    "아스피린": ("아스피린", "살리실산"),
    "소염진통제": ("비스테로이드", "NSAID", "소염진통제"),
    "NSAID": ("비스테로이드", "NSAID", "소염진통제"),
    "아졸": ("아졸계",),
    "테트라사이클린": ("테트라사이클린",),
}
ALLERGY_CTX = re.compile(r"과민|알레르기|알러지|쇽|쇼크|아나필락시스|두드러기")
DZ = {
    "천식": r"천식",
    "간 질환": r"간\s*(?:질환|장애|기능\s*(?:장애|이상))|(?:중증의?|심한)\s*간(?=\s*[·,]|\s*질환|\s*장애)",
    "신장 질환": r"신\s*(?:장애|부전|기능\s*(?:장애|저하))|신장\s*(?:질환|장애)",
    "경련": r"경련|뇌전증|간질",
    "심장 질환": r"심장\s*(?:질환|장애)|부정맥|심부전",
}
CLASS_CAUTION = "등록한 {a} 알레르기와 관련된 금기가 식약처 허가정보에 있어요: “{quote}”. 먹이기 전에 처방한 의사나 약사에게 꼭 확인해 주세요."
DZ_TAIL = "{src}: “{q}” — 아이의 {dz}이 이 경우에 해당하는지 먹이기 전에 약사에게 확인해 주세요."
PATIENT = re.compile(r"환자|있으면|있었거나|있는\s*경우|병력|사람")
SALT = ("염산염", "말레산염", "황산염", "수화물", "나트륨", "칼륨", "악세틸", "무수물")
SAME_INGREDIENT_HOWS = ("seq", "code", "name", "name_strength_unknown", "bracket")
HEAD_RE = re.compile(r"^\s*다음[^:]*말\s*것\.?\s*:\s*")
MAX_CAUTIONS = 4


def cut(q: str, n: int = 120) -> str:
    q = q.strip()
    if len(q) <= n:
        return q
    k = max(q.rfind(" ", 0, n), q.rfind(",", 0, n), q.rfind(")", 0, n))
    return q[: k if k > n // 2 else n].rstrip(" ,") + "…"


def class_words(entry: str) -> tuple[str, ...]:
    e = re.sub(r"\s+", "", entry or "")
    out: list[str] = []
    for k, ws in CLASS_WORDS.items():
        if k in e:
            out += ws
    return tuple(dict.fromkeys(out))


def label_items(m: dict[str, Any]) -> list[dict[str, Any]]:
    """그 약의 허가 문장 항목 [{text, kind: 금기|주의, source, field?}]."""
    return [dict(x) for x in _label_items(_med_key(m))]


def _med_key(m: dict[str, Any]) -> tuple[tuple[str, str], ...]:
    keep = (
        "medication_id",
        "name",
        "ingredient",
        "item_seq",
        "insurance_code",
        "route",
        "dosage_form",
        "name_on_prescription",
    )
    return tuple((k, str(m.get(k))) for k in keep if m.get(k) is not None)


@lru_cache(maxsize=1024)
def _label_items(med_key: tuple[tuple[str, str], ...]) -> tuple[dict[str, Any], ...]:  # noqa: C901
    from app.services.guide import drug_reference as dr
    from app.services.guide import unreviewed_drug_reference as ur

    m: dict[str, Any] = dict(med_key)
    if "medication_id" in m:
        m["medication_id"] = int(m["medication_id"]) if str(m["medication_id"]).isdigit() else m["medication_id"]
    items: list[dict[str, Any]] = []
    idx = dr._default_index()
    doc, mt = idx.find(m)
    if doc is not None and mt.method != "none" and doc.get("status") == "done":
        for fld in ("cautions", "product_cautions"):
            v = doc.get(fld) or []
            for t in re.split(r"(?<=[.다요])\s+", v) if isinstance(v, str) else v:
                if str(t).strip():
                    items.append({"text": str(t).strip(), "kind": "주의", "source": f"검수 문서 {doc['key']}"})
    elif idx.permit is not None:
        pre = ur.default_prefetched().items
        _, cands, _ = idx.permit.lookup(m)
        seqs = [str(m.get("item_seq") or "")] + [c.item_seq for c in cands]
        seq = next((s for s in seqs if s and s in pre), None)
        if seq:
            secs = pre[seq].doc.sections or {}
            contra = secs.get("contraindication") or ""
            for it in tn.split_items(contra) if contra else []:
                items.append(
                    {
                        "text": it["text"],
                        "kind": "주의" if "신중" in it["text"] else "금기",
                        "source": f"허가 원문 {seq}",
                    }
                )
            for fld in ("warning", "general"):
                for s in re.split(r"(?<=[.다])\s+", secs.get(fld) or ""):
                    if s.strip():
                        items.append(
                            {"text": s.strip(), "kind": "주의", "source": f"허가 원문 {seq}", "field": "general"}
                        )
    return tuple(items)


def _bare(x: str) -> str:
    x = re.sub(r"\s+", "", x or "")
    for w in SALT:
        x = x.replace(w, "")
    return x


def same_ingredient_hit(entry: str, m: dict[str, Any]) -> str | None:
    from app.services.guide import drug_reference as dr

    permit = dr._default_index().permit
    if permit is None:
        return None
    ing, _, how = permit.lookup(m)
    if not ing or how not in SAME_INGREDIENT_HOWS:
        return None
    e = _bare(entry)
    return next((x for x in ing if len(e) >= 2 and _bare(x) == e), None)


def related(entry: str, m: dict[str, Any]) -> bool:
    """이 약과 관계를 판단할 수 있거나 관계가 있을 수 있는 입력인가 (무관 문장 정리는 False일 때만)."""
    from app.services.guide.allergy_label_rules import categories_of
    from app.services.guide.merge import allergy_ingredients

    if allergy_ingredients(entry) or class_words(entry) or categories_of(entry) or same_ingredient_hit(entry, m):
        return True
    w = _bare(entry)
    return any(w and w in _bare(it["text"]) for it in label_items(m))


def class_hit(entry: str, m: dict[str, Any]) -> dict[str, Any] | None:
    ws = class_words(entry)
    if not ws:
        return None
    for it in label_items(m):
        t = it["text"]
        if it.get("field") == "general":  # 일반 주의 문장은 병용 요법 설명 등 무관한 계열 문장이 많아 쓰지 않음
            continue
        if not str(it.get("source", "")).startswith("허가 원문"):
            continue  # 안내 문장이 '식약처 허가정보'라고 인용하므로 허가 원문 문장만 (검수 문서 문장은 핵심 문장 고정으로 이미 카드에 들어감)
        if any(w in t for w in ws) and ALLERGY_CTX.search(t) and "병용" not in re.sub(r"\s+", "", t):
            return it
    return None


def dz_hit(dz: str, m: dict[str, Any]) -> dict[str, Any] | None:
    rx = DZ.get(dz)
    if not rx:
        return None
    items = label_items(m)
    for it in items:
        if it["kind"] == "금기" and re.search(rx, it["text"]) and PATIENT.search(it["text"]):
            return it
    for it in items:
        if it.get("field") == "general":
            continue
        if (
            re.search(rx, it["text"])
            and PATIENT.search(it["text"])
            and re.search(
                r"투여하지\s*말|신중히\s*투여|금기|먹이지\s*(?:않|말|마)|쓰지\s*(?:않|말|마)|사용하지\s*(?:않|말|마)",
                it["text"],
            )
        ):
            return it
    return None


def diseases(prescription: dict[str, Any]) -> list[str]:
    """처방 메모(symptom_notes)의 '기저질환: …' → DZ 이름들."""
    t = prescription.get("symptom_notes") or ""
    m = re.search(r"기저질환\s*[:：]\s*([^\n.]+)", t)
    if not m:
        return []
    return [k for k in DZ if k.replace(" 질환", "") in m.group(1) or k in m.group(1)]


def add_label_hits(out: dict[int, Any], allergies: list[str], medications: list[dict[str, Any]]) -> dict[int, Any]:
    """generator._allergy_hits 결과에 같은 성분(허가 품목)·계열(허가 문장) 연결을 더한다. 운영 규칙이 이미 건 약은 그대로."""
    from app.services.guide import generator as gen

    for m in medications:
        prev = out.get(m["medication_id"])
        if prev and not prev[1].notice_only:
            continue
        for a in allergies:
            if same_ingredient_hit(a, m):
                out[m["medication_id"]] = ([a], gen.SAME_INGREDIENT_RULE)
                break
            it = class_hit(a, m)
            if it:
                quote = cut(tn.SECTION_HEAD.sub("", HEAD_RE.sub("", it["text"])))
                sent = CLASS_CAUTION.format(a=a, quote=quote)
                why = gen.LABEL_WHY if it["kind"] == "금기" else "식약처 허가정보에 주의로 적혀 있어요"
                out[m["medication_id"]] = (
                    [a],
                    gen.AllergyRule((), frozenset(), (), why, sent.replace("{", "{{").replace("}", "}}")),
                )
                break
    return out


def apply_label_followups(  # noqa: C901
    guide: dict[str, Any],
    hit_ids: set[int],
    allergies: list[str],
    medications: list[dict[str, Any]],
    prescription: dict[str, Any],
) -> dict[str, Any]:
    """apply_allergy_cautions 뒤: 무관 알레르기 LLM 문장 정리 + 기저질환 허가 문장 연결."""
    from app.services.guide import generator as gen

    by = {m["medication_id"]: m for m in medications}
    for card in guide.get("medications") or []:
        mid = card.get("medication_id")
        if mid in hit_ids:
            continue
        mm = by.get(mid)
        unrel = [a for a in allergies if mm is not None and label_items(mm) and not related(a, mm)]
        keep = []
        for c in card.get("cautions") or []:
            if ALLERGY_CTX.search(c) and any(
                re.sub(r"\s+", "", a) and re.sub(r"\s+", "", a) in re.sub(r"\s+", "", c) for a in unrel
            ):
                continue
            keep.append(c)
        if keep or not card.get("cautions"):
            card["cautions"] = keep
    for dz in diseases(prescription):
        for card in guide.get("medications") or []:
            m = by.get(card.get("medication_id"))
            if not m:
                continue
            it = dz_hit(dz, m)
            if not it:
                continue
            src = "식약처 허가정보" if it["source"].startswith("허가 원문") else "허가정보 요약(검수 문서)"
            sent = DZ_TAIL.format(q=cut(HEAD_RE.sub("", it["text"])), dz=dz, src=src)
            if sent not in (card.get("cautions") or []):
                card["cautions"] = [sent, *(card.get("cautions") or [])][:MAX_CAUTIONS]
            pc = card.setdefault("pharmacist_check", {})
            pc["needed"] = True
            pc["reason"] = "; ".join(r for r in dict.fromkeys([f"{dz}: {gen.LABEL_WHY}", pc.get("reason")]) if r)
    return guide
