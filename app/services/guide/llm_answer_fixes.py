"""LLM 답(약 카드 칸)을 운영 후처리 전에 코드로 고친다. service.generate_guide가 call_llm을 감싸 부른다.

순서 (근거: docs/experiments/복약가이드_안전보정_통합검증_2026-12-10.md '기능별 실험 근거' S2·S4·S5, 전문가 검토 전):
  1) 핵심 문장 고정: 검수 문서(status=done)가 있는 약은 주의·흔한 부작용 칸을 검수자가 쓴 문장으로 정한다
     (고르기·순서만 규칙: 멈출 증상 → 이 아이 나이 금기 → 먹이는 동안 알 것 → 먹이면 안 되는 경우). 4칸을 넘으면 마지막 칸에 합친다.
     운영 후처리가 앞에 넣을 문장(DUR 연령 금기, 졸음 이동) 자리를 미리 비운다.
  2) 약사 확인: 운영 프롬프트가 정한 7가지 조건 중 어느 것도 아닌데 LLM이 켠 것만 끈다.
  3) 확인할 수 없는 금기(taboo_notice): 식약처 원문 경로 약에 허가 '투여 금기' 중 아이 정보로 확인할 수 없는 항목을 금기 문장으로.
  4) 흔한 부작용: 참고자료에서 드문 빈도로만 적힌 증상을 뺀다.
(먹이는 방법 조각 거르기 htg_v2는 실험실 FXB 실행에서 실제로 켜지지 않아 검증되지 않았으므로 넣지 않았다.)
LLM 답 모양이 깨졌으면 손대지 않는다(운영 parse_llm_output이 검증·재시도). 특정 약 이름은 쓰지 않는다.
"""

from __future__ import annotations

import copy
import datetime as dt
import json
import re
from typing import Any

from app.services.guide import taboo_notice as tn

SENT_SPLIT = re.compile(r"(?<=[.!?])\s+")
RE_STOP = re.compile(r"중단하|중단해|멈추고|멈춰|그만\s*(먹|바르|쓰|넣)|(먹이지|쓰지|바르지|넣지|사용하지)\s*말고")
RE_ACTION = re.compile(r"중단|멈추|그만|진료|상담|병원|(먹이지|쓰지|바르지)\s*말")
RE_CONTRA = re.compile(r"(먹이지|쓰지|바르지|넣지|뿌리지|사용하지|복용하지)\s*(않|말)|금기|피해요")
RE_OTC = re.compile(r"의사\s*지시\s*(없이|에\s*따라)|(의사|약사)[^.]{0,6}상의")
RE_AGE_NUM = re.compile(r"(생후\s*)?(\d+)\s*(개월|세)\s*(미만|이하|이상|초과)?")
AGE_WORDS = {
    "신생아": lambda m: m < 1,
    "미숙아": lambda m: m < 1,
    "영아": lambda m: m < 12,
    "유·소아": lambda m: True,
    "소아": lambda m: True,
    "청소년": lambda m: m >= 144,
}
SE_QUAL = [("매우 드물게", 4), ("드물게", 3), ("가끔", 2), ("오래 쓰면", 1)]
MAX_CAUTIONS, MAX_SE = 4, 3  # LLMMedication과 같은 칸 수

# 흔한 부작용 빈도
SE_RARE = r"흔하지\s*않게|매우\s*드물게|드물게|1\s*%\s*미만"
SE_COMMON = r"매우\s*흔하게|흔하게|가장\s*(?:흔하게|빈번하게|흔한)|빈번하게|자주|1\s*%\s*이상"
SE_RESET = (
    r"시판\s*후|빈도\s*불명|추정할\s*수\s*없|\.\s|\(\d+\)|(?<![\d.])\d+\)\s|[①-⑳]|"
    r"(?:효능|연령 금기\(DUR\)|투여 금기|소아|중단 조건|경고|주의\(e약은요\)|보관|흔한 부작용):"
)
SE_TOKEN = re.compile(f"(?P<rare>{SE_RARE})|(?P<common>{SE_COMMON})|(?P<reset>{SE_RESET})")


def age_months(birth: Any, on: Any) -> int:
    b, o = dt.date.fromisoformat(str(birth)[:10]), dt.date.fromisoformat(str(on)[:10])
    return (o.year - b.year) * 12 + (o.month - b.month) - (o.day < b.day)


# ---------------------------------------------------------------- 1) 핵심 문장 고정
def _has_age(sentence: str) -> bool:
    return bool(RE_AGE_NUM.search(sentence)) or any(w in sentence for w in AGE_WORDS)


def _age_applies(sentence: str, months: int) -> bool | None:
    """나이 조건이 이 아이에게 해당하는지. 여러 개면 하나라도 해당하면 True. 해석 못 하면 None(넣음)."""
    hits = []
    for m in RE_AGE_NUM.finditer(sentence):
        n = int(m.group(2)) * (12 if m.group(3) == "세" else 1)
        hits.append(
            {"미만": months < n, "이하": months <= n, "이상": months >= n, "초과": months > n}[m.group(4) or "미만"]
        )
    for w, f in AGE_WORDS.items():
        if w in sentence and not (w == "소아" and "유·소아" in sentence):
            hits.append(f(months))
    return any(hits) if hits else None


def _split_side_effects(text: str) -> tuple[list[dict[str, Any]], list[str], bool]:
    items, actions, has_freq = [], [], False
    for seg in (x.strip(" .") for x in re.split(r"\.\s+|\.$", text) if x.strip(" .")):
        if RE_ACTION.search(seg):
            actions.append(seg + ".")
            continue
        rank, qual = 0, ""
        for q, r in SE_QUAL:
            if seg.startswith(q):
                rank, qual, seg = r, q, seg[len(q) :].strip()
                has_freq = True
                break
        for it in (x.strip() for x in re.split(r"[,，]", seg) if x.strip()):
            top = "(가장 흔함)" in it
            has_freq |= top
            items.append({"name": it.replace("(가장 흔함)", "").strip(), "rank": -1 if top else rank, "qual": qual})
    return items, actions, has_freq


def core_points(d: dict[str, Any], same_product: bool, months: int) -> dict[str, Any]:
    """검수 문서 → 주의·부작용 칸. 문장은 검수자가 쓴 그대로, 고르기·순서만 규칙."""
    se_items, se_actions, has_freq = _split_side_effects(d.get("side_effects") or "")
    texts = [d.get("cautions") or ""] + (
        [c["text"] for c in d.get("product_cautions", []) if c.get("text")] if same_product else []
    )
    stop: list[str] = []
    age_contra: list[str] = []
    watch: list[str] = []
    contra: list[str] = []
    sents = [x.strip() for t in texts for x in SENT_SPLIT.split(t) if x.strip()] + se_actions
    for s in sents:
        is_stop = bool(RE_STOP.search(s))
        if not is_stop and _has_age(s):
            if RE_OTC.search(s):
                continue
            if _age_applies(s, months) is False:
                continue
        if s in stop + age_contra + watch + contra:
            continue
        if is_stop:
            stop.append(s)
        elif RE_CONTRA.search(s):
            (age_contra if _has_age(s) else contra).append(s)
        else:
            watch.append(s)
    ordered = stop + age_contra + watch + contra
    if len(ordered) > MAX_CAUTIONS:
        ordered = ordered[: MAX_CAUTIONS - 1] + [" ".join(ordered[MAX_CAUTIONS - 1 :])]
    common = [i for i in se_items if i["rank"] <= 0]
    if has_freq:
        pool = sorted(common, key=lambda i: i["rank"]) or sorted(se_items, key=lambda i: i["rank"])
        se = [(i["qual"] + " " + i["name"]).strip() for i in pool][:MAX_SE]
    else:
        se = [i["name"] for i in se_items][:MAX_SE]
    return {"cautions": ordered, "common_side_effects": se}


def _reserve_slots(cautions: list[str], d: dict[str, Any], card: dict[str, Any], months: int) -> list[str]:
    """운영 후처리가 넣을 DUR 연령 금기·졸음 문장 자리를 미리 비우고, 넘치면 마지막 칸에 합친다."""
    from app.services.guide import service

    cau = list(cautions)
    reserve = 0
    dur = d.get("dur_age_taboo") or ""
    lim = RE_AGE_NUM.search(dur)
    if dur and _age_applies(dur, months):
        reserve += 1
        if lim:
            cau = [c for c in cau if not re.search(rf"{lim.group(2)}\s*{lim.group(3)}\s*미만", c)]
    if any(service.DROWSY.search(t) for t in (card.get("how_to_give") or [])) and not any(
        service.DROWSY.search(c) for c in cau
    ):
        reserve += 1
    room = MAX_CAUTIONS - reserve
    if reserve and len(cau) > room >= 1:
        cau = cau[: room - 1] + [" ".join(cau[room - 1 :])]
    return cau


def _reference_is_doc(ref: str, d: dict[str, Any]) -> bool:
    """참고자료 글이 검수 문서 d의 요약인가: 문서 주의 문장 앞부분이 그대로 들어 있을 때만."""
    head = re.sub(r"\s+", " ", str(d.get("cautions") or "")).strip()[:30]
    return bool(head) and head in re.sub(r"\s+", " ", ref)


def _fix_core(out: dict[str, Any], norm: dict[int, dict[str, Any]], months: int, refs: dict[int, str]) -> None:
    from app.services.guide import drug_reference

    idx = drug_reference._default_index()
    for card in out.get("medications", []):
        med = norm.get(card["medication_id"])
        if med is None:
            continue
        d, match = idx.find(med)
        if not d or d.get("status") != "done":
            continue
        if not _reference_is_doc(refs.get(card["medication_id"]) or "", d):
            continue  # LLM이 받은 참고자료가 이 검수 문서일 때만 (허가 원문·약봉투 참고자료 약은 건드리지 않음)
        same = match.method not in drug_reference.MAYBE_OTHER_PRODUCT_METHODS or match.same_product
        cp = core_points(d, same, months)
        card["cautions"] = _reserve_slots(cp["cautions"], d, card, months)
        card["common_side_effects"] = cp["common_side_effects"]


# ---------------------------------------------------------------- 2) 약사 확인 조건
def _fix_pharmacist_check(
    out: dict[str, Any], raw_meds: dict[int, dict[str, Any]], refs: dict[int, str], child: dict[str, Any]
) -> None:
    from app.services.guide.generator import allergy_list

    allergies = [a for x in allergy_list(child.get("allergies")) for a in re.split(r"[\s]+", x) if len(a) >= 2]
    multi = len(raw_meds) > 1
    for card in out.get("medications", []):
        if not card.get("pharmacist_check_needed"):
            continue
        ref = refs.get(card["medication_id"]) or ""
        med = raw_meds.get(card["medication_id"], {})
        # 운영 프롬프트(prompts.py)가 LLM에게 약사 확인을 켜라고 한 조건. 하나라도 해당하면 LLM 판단을 그대로 둔다.
        why = (
            (not ref) or ref.startswith("참조 정보 없음"),
            ref.startswith("약국 안내(약봉투)"),
            any(a in ref for a in allergies),
            any(
                a in (card.get("pharmacist_check_reason") or "") for a in allergies
            ),  # LLM이 등록 알레르기 때문에 켬 (끄는 쪽이 위험)
            "연령 금기(DUR)" in ref,
            "[식약처 원문" in ref,
            bool(med.get("as_needed"))
            and (med.get("max_daily_count") is None or med.get("min_interval_hours") is None),
            multi,
        )
        if not any(why):
            card["pharmacist_check_needed"] = False
            card["pharmacist_check_reason"] = None


# ---------------------------------------------------------------- 3) 확인할 수 없는 금기
def _fix_taboo(  # noqa: C901
    out: dict[str, Any],
    child: dict[str, Any],
    months: int,
    norm: dict[int, dict[str, Any]],
    meds_filled: list[dict[str, Any]],
    refs: dict[int, str],
) -> None:
    from app.services.guide import generator, service

    allergies = generator.allergy_list(child.get("allergies"))
    try:
        allergy_fixed: dict[Any, Any] = (
            generator.allergy_cautions(allergies, service.attach_allergy_facts(copy.deepcopy(meds_filled), allergies))
            if allergies
            else {}
        )
        error = False
    except Exception:  # 자리 계산은 보수적으로 1칸 비움
        allergy_fixed, error = {}, True
    dur = service.dur_age_alerts(refs, months)
    label = service.reference_age_taboos(refs, months)
    for card in out.get("medications", []):
        mid = card["medication_id"]
        ref = refs.get(mid) or ""
        med = norm.get(mid, {})
        if service.UNREVIEWED_HEADER not in ref:
            continue
        before = list(card.get("cautions") or [])
        gone = service.drop_storage_from_cautions(
            {"medications": [{"medication_id": mid, "cautions": before}]}, list(norm.values())
        )
        keep = [
            c
            for c in gone["medications"][0]["cautions"]
            if service._all_applicable(c, months) and not service._otc_age_condition(c)
        ]
        reserve = []
        if mid in dur:
            reserve.append("DUR 연령 금기")
        elif mid in label:
            key = re.sub(r"\s+", "", f"{label[mid].limit}미만")
            if not any(key in re.sub(r"\s+", "", c) for c in keep):
                reserve.append("원문 나이 금기")
        if mid in allergy_fixed or error:
            reserve.append("알레르기 규칙")
        if any(service.DROWSY.search(t) for t in (card.get("how_to_give") or [])) and not any(
            service.DROWSY.search(c) for c in keep
        ):
            reserve.append("졸음 이동")
        oral = (med.get("route") or "내복") in ("내복", "경구")
        room = MAX_CAUTIONS - len(reserve)
        if "알레르기 규칙" in reserve and not error:
            # 운영 apply_allergy_cautions가 나중에 지울 LLM 알레르기 문장을 먼저 뺀다 (함께 이어 붙은 다른 경고가 같이 지워지지 않게)
            hit = [w for w in generator.allergy_hit_words(allergies, meds_filled) if w]
            keep = [c for c in keep if not ("알레르기" in c or any(w in c for w in hit))]
        full = tn.full_contraindication(med)
        p = tn.plan(keep, f"투여 금기: {full}" if full else ref, months, allergies, med.get("dosage_form") or "", oral)
        chunks = tn.render_chunks(p["add"], oral, room - len(keep)) if p["add"] else []
        if len(chunks) > 1:
            card["cautions"] = [*chunks, *keep]
        else:
            card["cautions"] = tn.fit(keep, chunks[0] if chunks else None, room)[0]


# ---------------------------------------------------------------- 4) 흔한 부작용 빈도
def _ns(s: str) -> str:
    return re.sub(r"\s+", "", s or "")


def _freq_at(ref: str, pos: int) -> str:
    last = "unknown"
    for m in SE_TOKEN.finditer(ref, 0, pos):
        last = "rare" if m.group("rare") else ("common" if m.group("common") else "unknown")
    return last


def _mentions(ref: str, item: str) -> list[int]:
    key = _ns(item)
    if len(key) < 2:
        return []
    idx = [i for i, ch in enumerate(ref) if not ch.isspace()]
    flat = "".join(ref[i] for i in idx)
    out, start = [], 0
    while (k := flat.find(key, start)) >= 0:
        out.append(idx[k])
        start = k + 1
    return out


def side_effect_frequency(ref: str, item: str) -> str:
    """참고자료에서 증상 언급마다 가장 가까운 앞 빈도 낱말 → rare_only / common / unknown / not_found."""
    pos = _mentions(ref, item)
    if not pos:
        return "not_found"
    cats = {_freq_at(ref, p) for p in pos}
    return "rare_only" if cats == {"rare"} else ("common" if "common" in cats else "unknown")


def _fix_side_effects(out: dict[str, Any], refs: dict[int, str]) -> None:
    for card in out.get("medications", []):
        ref = refs.get(card["medication_id"]) or ""
        card["common_side_effects"] = [
            x for x in card.get("common_side_effects") or [] if side_effect_frequency(ref, x) != "rare_only"
        ]


# ---------------------------------------------------------------- 입구
def fix_llm_answer(
    raw: Any,
    child: dict[str, Any],
    prescription: dict[str, Any],
    medications: list[dict[str, Any]],
    references: dict[int, str],
    guessed_ids: set[int],
) -> Any:
    """LLM 원답 → 고친 답 (같은 모양). medications는 확정 MEDICATION 행(정규화 전), references는 LLM이 받은 참고자료."""
    from app.services.guide import service

    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except json.JSONDecodeError:
            return raw
    if (
        not isinstance(raw, dict)
        or not isinstance(raw.get("medications"), list)
        or not all(isinstance(m, dict) for m in raw["medications"])
    ):
        return raw
    if not all("medication_id" in m for m in raw["medications"]):
        return raw
    out = copy.deepcopy(raw)
    months = age_months(child["birth_date"], prescription["prescription_date"])
    raw_meds = {m["medication_id"]: m for m in medications}
    norm_list = [service.normalize_medication(copy.deepcopy(m)) for m in medications]
    norm = {m["medication_id"]: m for m in norm_list}
    meds_filled = service.fill_missing_ingredients(norm_list, references, guessed_ids)
    _fix_core(out, norm, months, references)
    _fix_pharmacist_check(out, raw_meds, references, child)
    _fix_taboo(out, child, months, norm, meds_filled, references)
    _fix_side_effects(out, references)
    return out
