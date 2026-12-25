"""LLM 답(약 카드 칸)을 운영 후처리 전에 코드로 고친다. service.generate_guide가 call_llm을 감싸 부른다.

순서 (근거: docs/medication-guide/experiments/2026-12-10_복약가이드_안전보정_검증_egod8514-hash.md '기능별 실험 근거' S2·S4·S5, 전문가 검토 전):
  1) 핵심 문장 고정: 검수 문서(status=done)가 있는 약은 주의·흔한 부작용 칸을 검수자가 쓴 문장으로 정한다
     (고르기·순서만 규칙: 멈출 증상 → 이 아이 나이 금기 → 먹이는 동안 알 것 → 먹이면 안 되는 경우). 4칸을 넘으면 마지막 칸에 합친다.
     운영 후처리가 앞에 넣을 문장(DUR 연령 금기, 졸음 이동) 자리를 미리 비운다.
  2) 약사 확인: 켤지는 코드 조건으로만 정한다 (LLM이 켰는지와 상관없이 같은 처방이면 같은 결과).
     조건: 참조 정보 없음 · 약봉투 안내만 있음 · 식약처 원문(검수 전) · 등록 알레르기가 참고자료에 있음 · 아이 나이에 해당하는 DUR 연령 금기 ·
     필요할 때 먹는 약의 횟수·간격 없음 · 다른 약과 같은 성분. 이유는 LLM이 알레르기·같은 성분을 구체적으로 쓴 경우만 두고,
     아니면 조건마다 정해진 문장을 쓴다. (예전: 여러 약이 처방되면 LLM 판단을 그대로 둬서 같은 처방에서도 켜졌다 꺼졌다 했다)
  5) 먹이는 방법: 근거 없는 생활 팁(어린이집·칭찬·달력 등)과, 처방 용법에 없는 복용 시점(식전·식후·취침 등)을 지어낸 문장을 뺀다.
     '끝까지 먹여요'는 참고자료·용법에 그 근거(끝까지·임의로 중단하지 말 것)가 있거나 처방에 복용 일수가 있을 때만 둔다.
     주의 칸에 이미 있으면, 다른 안내가 섞이지 않은 '끝까지' 문장만 먹이는 방법에서 뺀다 (한 번만 보이게).
  3) 확인할 수 없는 금기(taboo_notice): 식약처 원문 경로 약에 허가 '투여 금기' 중 아이 정보로 확인할 수 없는 항목을 금기 문장으로.
     금기 문장은 LLM 답과 상관없이 같은 모양이다: 확인할 수 없는 항목을 모두 넣고(LLM이 이미 썼어도), 길면 늘 같은 수(2)로 나눈다.
     대신 금기 항목을 다시 말하기만 하는 LLM 문장은 뺀다 (같은 처방을 다시 만들 때 금기 문장 모양이 달라지던 문제).
     보관 이야기만 하는 LLM 주의 문장('손이 닿지 않는 곳에 보관')은 보관 칸 몫이라 뺀다.
  4) 흔한 부작용: 참고자료에서 드문 빈도로만 적힌 증상을 뺀다. 중대한 이상반응(경련·호흡곤란 등)은 흔한 부작용에 두지 않는다.
     검수 문서가 아닌 약(식약처 원문 경로)은 LLM이 쓴 증상을 허가 원문 전체와 대조한다: 원문 어디에도 없으면 뺀다(근거 없는 생성),
     원문에 있지만 빈도가 '흔하게·자주' 등으로 적혀 있지 않으면 흔한 부작용에서 빼고 '빈도 정보 없음' 문장으로 옮긴다.
     (참고자료 800자 요약에 없다고 허가 원문에 없는 것은 아니다 — 대조는 허가 원문 전체로 한다)
     검수 문서의 '흔한 부작용' 칸이 모두 '드물게·매우 드물게' 항목이면 흔한 부작용은 비우고 '드물게' 문장으로 옮긴다.
(먹이는 방법 조각 거르기 htg_v2는 실험실 FXB 실행에서 실제로 켜지지 않아 검증되지 않았으므로 넣지 않았다.)
LLM 답 모양이 깨졌으면 손대지 않는다(운영 parse_llm_output이 검증·재시도). 특정 약 이름은 쓰지 않는다.
"""

from __future__ import annotations

import copy
import json
import logging
import os
import re
from array import array
from functools import lru_cache
from typing import Any

from app.services.guide import sentence_guard as sg
from app.services.guide import taboo_notice as tn

logger = logging.getLogger(__name__)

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
    r"(?:효능|연령 금기\(DUR\)|투여 금기|소아|중단 조건|경고|주의\(e약은요\)|보관|사용 주의|흔한 부작용|이상반응):"
)
SE_TOKEN = re.compile(f"(?P<rare>{SE_RARE})|(?P<common>{SE_COMMON})|(?P<reset>{SE_RESET})")


# 중대한 이상반응: 흔한 부작용 목록에 두지 않는다 (멈추고 진료받을 반응. 중단 문장은 final_guards.stop_slot이 맡는다)
SERIOUS_SE = re.compile(
    r"쇼크|쇽|아나필락시|호흡\s*곤란|숨쉬기\s*힘|청색증|혈압\s*저하|저혈압|의식|경련|환각|부정맥|심혈관\s*허탈|"
    r"혈관\s*부종|스티븐스|독성\s*표피|피부\s*점막\s*안\s*증후군|간\s*부전|무과립구|혈소판\s*감소|혼수|중추신경\s*억제"
)
# LLM이 쉬운 말로 바꾼 증상 이름 → 허가 원문 표기 (원문 대조용. 뜻이 같은 것만)
SE_SYNONYMS = {
    "졸림": ("졸음", "진정"),
    "입마름": ("구갈", "목마름", "구강건조"),
    "목마름": ("구갈", "구강건조"),
    "메스꺼움": ("오심", "구역"),
    "구역질": ("오심", "구역"),
    "두근거림": ("동계", "심계항진"),
    "어지럼": ("어지러움", "현기"),
    "배아픔": ("복통",),
    "배가스": ("가스", "팽만"),
    "소변량증가": ("다뇨",),
    "따가움": ("자극감", "작열감"),
    "피로": ("권태", "피곤"),
    "더부룩": ("팽만",),
    "어지러움": ("어지럼", "현기"),
    "안절부절": ("좌불안석", "정좌불능", "초조"),
    "부풀": ("팽만",),
    "얇아짐": ("위축",),
    "간기능수치": ("간기능검사치", "간기능검사", "간기능이상", "AST", "ALT"),
    "간수치": ("간기능검사치", "간기능검사", "AST", "ALT"),
    # 2026-12-11 재생에서 원문에 있는데 근거 없음으로 지워진 쉬운 말 (근거 대조에만 쓰고 화면 문장은 바꾸지 않음)
    "화끈거림": ("작열감",),
    "떨림": ("진전",),
    "쓴맛": ("미각이상", "미각도착", "미각장애"),
    "맛이이상": ("미각이상", "미각도착", "미각장애"),
}
# LLM 쉬운 말의 조사·서술 꼴을 덜어 원문 표기와 맞춘다 ('피부가 얇아짐' → '피부얇아짐', '간 기능 검사 수치 변화' → '간기능검사치변화')
_SE_PARTICLE = re.compile(r"(?<=[가-힣])(?:이|가|을|를|에|의)(?=\s)")
_SE_PHRASE = (("검사수치", "검사치"), ("수치변화", "치변화"))
RARE_NOTE = "드물게 나타날 수 있는 증상: {items}"  # 코드가 만든 문장 (전문가 검토 전). 증상 이름은 검수 문서 그대로
UNKNOWN_FREQ_NOTE = (
    "허가정보에 적힌 부작용(얼마나 흔한지는 적혀 있지 않아요): {items}"  # 코드가 만든 문장 (전문가 검토 전)
)
# 허가 원문에 빈도 표기(흔하게·드물게·%)는 있는데 그 증상의 빈도를 코드가 짚지 못했을 때: '적혀 있지 않다'고 말하지 않는다
# (원문에 '졸음 0.8'·'흔하게: 눈 작열감'이 있는데 '얼마나 흔한지는 적혀 있지 않아요'로 나간 카드 12장)
LISTED_SE_NOTE = "허가정보에 적힌 부작용: {items}"  # 코드가 만든 문장 (전문가 검토 전)
NOTE_MAX = 80  # cautions 한 줄 최대 글자 (guide_content.schema.json)


def _short_items(items: list[str]) -> list[str]:
    """목록 문장용 증상 이름: 같은 증상을 다르게 쓴 것('골격통'·'골격통(뼈·관절 통증)')을 하나로, 괄호 풀이는 짧을 때만 남긴다."""
    out: list[str] = []
    seen: set[str] = set()
    for x in items:
        key = _ns(re.sub(r"\([^()]*\)", "", x))
        if not key or key in seen:
            continue
        seen.add(key)
        out.append(x if len(x) <= 12 else re.sub(r"\s*\([^()]*\)", "", x).strip() or x)
    return out


def _notes(template: str, items: list[str], max_lines: int = 2) -> list[str]:
    """증상 목록 문장 (한 줄 80자). 한 줄에 다 못 담으면 같은 꼴로 한 줄 더 (최대 max_lines). 그래도 남으면 뒤 항목부터 덜어낸다.

    한 줄만 쓰던 때는 80자를 넘는 항목이 통째로 빠졌다 (펠루비정 '골격통' — 허가 원문에 있는데 카드에서 사라짐)."""
    rest, lines = _short_items(items), []
    while rest and len(lines) < max_lines:
        take = len(rest)
        while take and len(template.format(items=", ".join(rest[:take]))) > NOTE_MAX:
            take -= 1
        if not take:
            break
        lines.append(template.format(items=", ".join(rest[:take])))
        rest = rest[take:]
    return lines


def _note(template: str, items: list[str]) -> str | None:
    """증상 목록 문장. 80자를 넘으면 뒤 항목부터 덜어낸다. 하나도 안 들어가면 None."""
    items = list(items)
    while items:
        text = template.format(items=", ".join(items))
        if len(text) <= NOTE_MAX:
            return text
        items.pop()
    return None


# ---------------------------------------------------------------- 1) 핵심 문장 고정
def _has_age(sentence: str) -> bool:
    return bool(RE_AGE_NUM.search(sentence)) or any(w in sentence for w in AGE_WORDS)


def only_this_age_limit(sentence: str, num: str, unit: str) -> bool:
    """문장의 나이 조건이 모두 'num unit 미만' 하나뿐인가. DUR 연령 금기와 겹친다고 문장을 뺄 때 쓴다.

    '1세 미만에게는 먹이지 않고, 6세 미만에게는 정제가 아닌 액제를 먹여요'처럼 다른 나이 금기가 함께 든 문장은
    DUR '6세 미만' 문장과 겹친다고 빼면 '1세 미만' 금기까지 사라진다 (씨잘액 + 생후 10개월, 소아 6차 안전 변형).
    '미만·이하·이상·초과'가 붙은 나이만 센다. '12세 미만 어린이(만 3세)'의 '만 3세'처럼 조건이 아닌 나이까지 세면
    DUR '12세 미만' 문장과 겹쳐도 빠지지 않는다 (#189 리뷰).
    """
    ages = [(m.group(2), m.group(3), m.group(4)) for m in RE_AGE_NUM.finditer(sentence) if m.group(4)]
    return bool(ages) and all(a == (num, unit, "미만") for a in ages)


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
    se_items = [i for i in se_items if not SERIOUS_SE.search(i["name"])]
    common = [i for i in se_items if i["rank"] <= 0]
    rare: list[str] = []
    if has_freq:
        # 빈도 낱말이 붙은 항목('드물게 …')은 흔한 부작용이 아니다. 흔한 항목이 없으면 비운다 (드문 항목으로 채우지 않음)
        se = [i["name"] for i in sorted(common, key=lambda i: i["rank"])][:MAX_SE]
        rare = [("매우 드물게 " if i["rank"] == 4 else "") + i["name"] for i in se_items if i["rank"] >= 3]
    else:
        se = [i["name"] for i in se_items][:MAX_SE]
    return {"cautions": ordered, "common_side_effects": se, "rare_note": _note(RARE_NOTE, rare) if rare else None}


def _reserve_slots(
    cautions: list[str], d: dict[str, Any], card: dict[str, Any], months: int, dosage_form: str | None = None
) -> list[str]:
    """운영 후처리가 넣을 DUR 연령 금기·졸음 문장 자리를 미리 비우고, 넘치면 마지막 칸에 합친다."""
    from app.services.guide import drug_reference, service

    cau = list(cautions)
    reserve = 0
    dur = drug_reference.dur_age_taboo_for(d, dosage_form)
    lim = RE_AGE_NUM.search(dur)
    if dur and _age_applies(dur, months):
        reserve += 1
        if lim:
            cau = [c for c in cau if not only_this_age_limit(c, lim.group(2), lim.group(3))]
    if any(service.DROWSY.search(t) for t in (card.get("how_to_give") or [])) and not any(
        service.DROWSY.search(c) for c in cau
    ):
        reserve += 1
    room = MAX_CAUTIONS - reserve
    if reserve and len(cau) > room >= 1:
        cau = cau[: room - 1] + [tn.join_sentences(cau[room - 1 :])]
    return cau


def _reference_is_doc(ref: str, d: dict[str, Any]) -> bool:
    """참고자료 글이 검수 문서 d의 요약인가: 문서 주의 문장 앞부분이 그대로 들어 있을 때만."""
    head = re.sub(r"\s+", " ", str(d.get("cautions") or "")).strip()[:30]
    return bool(head) and head in re.sub(r"\s+", " ", ref)


def _fix_core(out: dict[str, Any], norm: dict[int, dict[str, Any]], months: int, refs: dict[int, str]) -> set[int]:
    """검수 문서 문장으로 고친 카드의 medication_id들을 돌려준다."""
    from app.services.guide import drug_reference

    fixed: set[int] = set()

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
        cau = _reserve_slots(cp["cautions"], d, card, months, med.get("dosage_form"))
        if cp["rare_note"]:  # 4칸이 차 있어도 버리지 않고 끝 문장에 이어 붙인다 (예전에는 '드물게' 안내가 사라졌다)
            cau = _fit_after(cau, [cp["rare_note"]], MAX_CAUTIONS)
        card["cautions"] = cau
        card["common_side_effects"] = cp["common_side_effects"]
        fixed.add(card["medication_id"])
    return fixed


# ---------------------------------------------------------------- 2) 약사 확인 조건
DUPLICATE_WORDS = re.compile(r"같은\s*성분|성분이\s*같|중복|겹치")
# 다른 약과 성분이 겹치는데 LLM이 이유를 쓰지 않았을 때 코드가 넣는 이유. 원문 요약 안내만 남으면 화면(view.split_source_note)과
# 챗봇이 그 안내를 출처 배지로 빼서 약사 확인이 통째로 사라졌다 (#206 리뷰: 에이씰린캡슐 + 맥시썰탐정, 둘 다 아목시실린)
DUPLICATE_REASON = "함께 처방된 약과 같은 성분이 들어 있어요"


def _ingredient_parts(med: dict[str, Any]) -> set[str]:
    return {x.strip().lower() for x in re.split(r"[/+·,]", str(med.get("ingredient") or "")) if x.strip()}


def _duplicate_ids(meds: list[dict[str, Any]]) -> set[int]:
    """다른 약과 같은 성분이 하나라도 겹치는 약 (성분을 모르는 약은 판단하지 않는다)."""
    out = set()
    for a in meds:
        for b in meds:
            if a is not b and _ingredient_parts(a) & _ingredient_parts(b):
                out.add(a["medication_id"])
    return out


# 아이에게 실제로 적힌 질환(처방 메모·진단)과 LLM 이유가 같은 질환을 말할 때는 LLM 이유를 남긴다 (일관성 규칙이
# '신장 질환이 있어 용량이 맞는지'·'천식이 있는 아이에게' 같은 아이별 안내까지 지우던 문제). 메모에 없으면 일반 문장으로 본다.
PATIENT_DZ_WORDS = re.compile(
    r"천식|간\s*(?:질환|기능|수치)|신장|콩팥|심장|부정맥|경련|뇌전증|갑상|당뇨|고혈압|녹내장|임신|수유|면역"
)
# 참고자료에 근거가 있는 약 고유 안전 주제: (LLM 이유 낱말, 그 약 참고자료에 있어야 하는 낱말)
#  - 스테로이드의 수두·홍역 노출·생백신 접종, 갑자기 끊지 않기(서서히 줄이기)
REF_TOPICS: tuple[tuple[re.Pattern[str], re.Pattern[str]], ...] = (
    (re.compile(r"수두|홍역|접종|생백신|감염"), re.compile(r"수두|홍역|백신|접종")),
    (
        re.compile(r"끊|중단|줄이"),
        re.compile(r"(?:갑자기|급격히|급히)[^.]{0,20}(?:중단|중지|끊)|서서히|점차\s*감량|감량"),
    ),
)
# 함께 처방된 다른 약의 종류를 들어 말하는 이유: (이유 낱말, 다른 약 참고자료에서 그 종류를 알아보는 낱말).
# 그 종류의 약이 실제로 함께 처방됐을 때만 남긴다 ('다른 기침약과 겹치지' + 시네츄라 시럽 → 남김, 기침약이 없으면 뺌)
CO_MED_TOPICS: tuple[tuple[re.Pattern[str], re.Pattern[str]], ...] = (
    # 검수·허가 참고자료의 '효능:' 칸, 약봉투 참고자료의 '[분류]' 칸으로 종류를 본다
    (re.compile(r"기침약|진해"), re.compile(r"효능:[^:]{0,80}(?:기침|진해)|\[[^\]]*(?:진해|기침)[^\]]*\]")),
    (re.compile(r"졸리는\s*약|진정제|졸음[^.]{0,10}약"), re.compile(r"졸음|졸림|진정")),
    (re.compile(r"해열제|해열\s*진통제"), re.compile(r"효능:[^:]{0,80}(?:해열|열을)|\[[^\]]*해열[^\]]*\]")),
    (re.compile(r"항생제"), re.compile(r"효능:[^:]{0,80}(?:감염|세균|항생)|\[[^\]]*항생[^\]]*\]")),
    (
        re.compile(r"코막힘\s*약|같은\s*계열\s*코막힘"),
        re.compile(r"효능:[^:]{0,80}코\s*막힘|비충혈|\[[^\]]*코막힘[^\]]*\]"),
    ),
)
# 약사 확인까지는 필요 없지만 참고자료에 근거가 있어 주의 칸으로 옮겨 남기는 주제 (주의 칸에 이미 있으면 옮기지 않음)
# 성장(코·흡입 스테로이드), 철분제 등과 먹는 간격 (함께 먹는지 앱이 모름)
DEMOTE_TOPICS: tuple[tuple[re.Pattern[str], re.Pattern[str]], ...] = (
    (re.compile(r"성장|키\s*(?:자라|성장|변화|측정)"), re.compile(r"성장")),
    (re.compile(r"철분|철\s*제"), re.compile(r"철")),
    (re.compile(r"칼슘|제산제|마그네슘|알루미늄"), re.compile(r"칼슘|제산제|마그네슘|알루미늄")),
)


# LLM이 1회 용량이 아이에게 많거나 적다고 본 이유 (#162 리뷰: 근거 규칙에 없어 약사 확인이 꺼지고 주의 칸에도 남지 않았다).
# 코드에는 체중별 용량 확인이 없어 '많아 보여요' 같은 판단을 그대로 믿을 수도, 버릴 수도 없다. 판단은 옮기지 않고
# 중립 문장(DOSE_CHECK_REASON)으로 약사 확인을 켠다. '용량이 맞는지 확인' 같은 일반 질문은 여기에 넣지 않는다(예전처럼 뺀다)
_DOSE_NOUN = r"(?:1\s*회\s*)?(?:용량|복용량|투여량|먹(?:는|이는)\s*양|한\s*번(?:에)?\s*(?:먹(?:는|이는)\s*)?양)"
# 많다·적다고 '판단'한 꼴만 ('많아 보여요', '많을 수', '적은 것 같', '초과해요', '많지 않은지'). 조건('많으면'·'많다면'),
# 금지('넘지 않게'·'초과하지 마세요'), 부정('많지 않아요'), '적절'·'적정'·'적힌'은 잡지 않는다
_DOSE_JUDGE = (
    r"(?:(?:많|높|부족|모자라|과하|과다|초과|넘)(?:아|어|해|은|을|았|었|했|할|한|습니|다고|는\s*것|하는\s*것)"
    r"|적(?:어|은|을|었|다고|습니)|(?:많|과하|적)지\s*않은지)"
)
_CHECK = r"(?:맞는지|맞나|적절한지|괜찮은지|확인)"
DOSE_CONCERN = re.compile(
    rf"{_DOSE_NOUN}[^.]{{0,20}}?{_DOSE_JUDGE}"
    # 체중과 용량을 함께 묻는 이유 ('체중 기준 용량을 확인해 주세요'). 체중을 말하지 않는 '용량이 맞는지'는 일반 질문이라 넣지 않는다
    rf"|(?:체중|몸무게|kg)[^.]{{0,20}}?{_DOSE_NOUN}[^.]{{0,20}}?{_CHECK}"
    rf"|{_DOSE_NOUN}[^.]{{0,20}}?(?:체중|몸무게|kg)[^.]{{0,20}}?{_CHECK}"
    # '10kg 아이에게 5mL는 많을 수 있어요': 숫자+단위 뒤의 판단
    rf"|\d+(?:\.\d+)?\s*(?:mL|ml|mg|g|정|알|포|방울)[^.]{{0,12}}?{_DOSE_JUDGE}"
)
DOSE_CHECK_REASON = (
    "아이 체중·나이에 맞는 1회 용량인지 약사에게 확인해 주세요."  # 코드가 만든 중립 문장 (전문가 검토 전)
)


def _patient_text(prescription: dict[str, Any] | None) -> str:
    p = prescription or {}
    return " ".join(str(p.get(k) or "") for k in ("symptom_notes", "diagnosis_user_input", "diagnosis_label"))


def _grounded_llm_reason(
    llm_reason: str,
    ref: str,
    patient: str,
    med: dict[str, Any],
    others: list[dict[str, Any]],
    other_refs: list[str] | None = None,
    months: int | None = None,
) -> bool:
    """코드 조건에는 없지만 남겨야 하는 LLM 이유인가: 아이 질환·함께 처방된 약(이름·종류)·그 약 참고자료의 고유 주제에
    근거할 때만. 근거 없는 일반 질문('7세에게 맞는지', '정제를 삼키기 어려우면')은 남기지 않는다."""
    from app.services.guide.permit_ingredient_index import brand_stem

    if not llm_reason:
        return False
    if any(w.group(0) in patient for w in PATIENT_DZ_WORDS.finditer(llm_reason)):
        return True
    stems = {s for o in others if (s := brand_stem(o.get("name"))) and len(s) >= 2}
    if any(s in llm_reason for s in stems):  # 함께 처방된 약 이름을 들어 말함 ('애니세프세립과 함께')
        return True
    own = brand_stem(med.get("name"))
    # 같은 상표 점안액+안연고처럼 성분을 몰라도 겹침 ('타리비드'·'타리비드안': 상표 앞 3글자 이상이 같음)
    if DUPLICATE_WORDS.search(llm_reason) and own and any(len(os.path.commonprefix([own, s])) >= 3 for s in stems):
        return True
    if any(r.search(llm_reason) and any(t.search(o) for o in other_refs or []) for r, t in CO_MED_TOPICS):
        return True
    # 제품 차이를 묻는 이유: 참고자료가 같은 성분의 다른 제품 정보라고 스스로 적어 둔 경우만 ('제품별 차이는 약사 확인')
    if PRODUCT_DIFF_REASON.search(llm_reason) and "같은 성분의 다른 제품" in ref:
        return True
    # 나이를 말하는 이유: 참고자료의 나이 조건('만 2세 미만은 의사 지시 없이는 먹이지 않는')에 이 아이가 실제로 해당할 때만.
    # 생후 10개월 + 2세 미만 문장 → 남김. 7세 + 나이 조건 없음 → '7세에게 맞는지' 일반 질문이라 뺌
    if _age_reason_grounded(llm_reason, ref, months):
        return True
    return any(r.search(llm_reason) and t.search(ref) for r, t in REF_TOPICS)


def _age_reason_grounded(llm_reason: str, ref: str, months: int | None) -> bool:
    if months is None:
        return False
    if AGE_REASON.search(llm_reason) and any(_age_applies(s, months) for s in AGE_CONDITION.findall(ref)):
        return True
    # 참고자료가 소아·청소년에게 쓰지 말라고(승인 안 됨·복용하지 말 것) 적은 약: 아이(만 19세 미만)에게 나이를 묻는 이유는 근거가 있다.
    # '안전성·유효성이 확립되지 않았다'만 있는 흔한 문구는 여기에 넣지 않는다 (일반 나이 질문이 다시 켜지지 않게)
    return (
        months < 19 * 12
        and bool(AGE_REASON.search(llm_reason) or CHILD_WORD.search(llm_reason))
        and bool(PEDIATRIC_LIMIT.search(ref))
    )


PRODUCT_DIFF_REASON = re.compile(r"제품(?:별)?\s*차이|같은\s*성분\s*제품|다른\s*제품")
AGE_REASON = re.compile(r"\d+\s*(?:세|개월)|나이|연령|아기|영아")
CHILD_WORD = re.compile(r"소아|청소년|유아")
PEDIATRIC_LIMIT = re.compile(
    r"(?:소아|청소년|영아|유아)[^.]{0,40}?"
    r"(?:승인되지\s*않|투여하지\s*않는\s*것이\s*바람직|투여하지\s*말|복용하지\s*마|복용하지\s*말|사용하지\s*말|먹이지\s*마)"
)
AGE_CONDITION = re.compile(r"[^.]{0,40}\d+\s*(?:세|개월)\s*(?:미만|이하)[^.]{0,60}")


def _demote_to_caution(card: dict[str, Any], llm_reason: str, ref: str) -> bool:
    """약사 확인에서 뺀 LLM 이유가 참고자료 근거가 있는 주제(성장·철분 간격 등)인데 주의 칸에 없으면 주의 칸 끝에 남긴다.
    옮겼거나 같은 주제가 이미 주의 칸에 있으면 True (호출부가 이 이유를 이유 칸·주의 칸에 다시 붙이지 않는다, #197 리뷰).
    참고자료에 없는 병 이름이 든 이유는 옮기지 않는다."""
    if not llm_reason or _unsupported_diseases(llm_reason, ref):
        return False
    cau = card.get("cautions") or []
    joined = " ".join(cau)
    topics = [r for r, t in DEMOTE_TOPICS if r.search(llm_reason) and t.search(ref)]
    if not topics:
        return False
    if any(not r.search(joined) for r in topics):
        card["cautions"] = _fit_after(cau, [llm_reason], MAX_CAUTIONS)
    return True


def _keep_grounded_reason(card: dict[str, Any], llm_reason: str, ref: str) -> None:
    """코드 이유로 바꿔 쓴 LLM 이유가 그 약 참고자료의 구체적인 내용이면 코드 이유 뒤에 잇는다 (약사 확인이 켜진 경우만).

    이 답은 바로 뒤 LLMMedication 검증(80자)에서 넘친 글자가 잘린다(generator._shorten). finalize가 묶기 전에 문장이
    '…약사에게…'로 끊기므로 여기서 80자를 넘기지 않는다. 넘으면 뒤 단계가 조건을 다시 보고 붙이는 코드 이유(원문 요약 안내,
    필요할 때 먹는 약의 간격·최대 횟수)는 비켜 두고 LLM 이유만 온전히 둔다. 그 밖의 코드 이유는 LLM 이유보다 먼저라 그대로 둔다."""
    from app.services.guide import service
    from app.services.guide.unreviewed_drug_reference import UNREVIEWED_REASON

    code = card["pharmacist_check_reason"]
    if not (card["pharmacist_check_needed"] and code and _reason_in_reference(llm_reason, ref)):
        return
    if code == UNREVIEWED_REASON:
        code = service.UNREVIEWED_REASON_SHORT
    merged = service._merge_reasons([code, llm_reason])
    if len(merged) <= service.REASON_MAX:
        card["pharmacist_check_reason"] = merged
    elif (
        code in (service.UNREVIEWED_REASON_SHORT, service.AS_NEEDED_LIMIT_REASON)
        and len(llm_reason) <= service.REASON_MAX
    ):
        card["pharmacist_check_reason"] = llm_reason
    else:
        _reason_to_caution(card, llm_reason)


def _reason_to_caution(card: dict[str, Any], llm_reason: str) -> None:
    """이유 칸에 들어가지 못한 LLM 이유를 주의 칸 끝에 온전히 남긴다. 내용이 이미 주의 칸에 다 있으면(금기 목록의
    '갈락토오스 불내성') 되풀이하지 않는다. 칸이 다 찼으면 마지막 칸에 이어 붙여 다른 주의를 밀어내지 않는다."""
    cau = card.get("cautions") or []
    if _unsupported_words(llm_reason, " ".join(cau)):
        card["cautions"] = _fit_after(cau, [llm_reason], max(MAX_CAUTIONS, len(cau)))


def keep_dropped_reasons(guide: dict[str, Any], joined: dict[int, str | None], refs: dict[int, str]) -> dict[str, Any]:
    """마지막에 이유를 80자로 묶으면서(finalize) 빠진 LLM 이유 중 그 약 참고자료에 있는 내용은 주의 칸에 남긴다.
    joined는 묶기 전 이유 {medication_id: 이유}. 필요할 때 먹는 약의 간격 확인처럼 코드 이유가 나중에 붙어 자리를 차지한다."""
    from app.services.guide import pharmacist_reasons, service

    for card in guide.get("medications", []):
        mid = card["medication_id"]
        ref = refs.get(mid) or ""
        check = card.get("pharmacist_check") or {}
        parts = service._reason_parts(joined.get(mid))
        asks = [p for p in parts if pharmacist_reasons.classify(p).status == pharmacist_reasons.ASK]
        dropped = [p for p in asks if p.rstrip(".") not in (check.get("reason") or "")]
        for part in dropped:
            if _reason_in_reference(part, ref):
                _reason_to_caution(card, part)
        # LLM 이유를 온전히 두려고 비켜 둔 원문 요약 안내(_keep_grounded_reason): 그 LLM 이유가 빠졌으면 자리가 났으므로 다시 넣는다
        note = service.UNREVIEWED_REASON_SHORT
        rest = [p for p in parts if p not in dropped]
        if dropped and rest and "[식약처 원문" in ref and not any(note in p for p in parts):
            if not service._has_as_needed_reason(
                joined.get(mid) or ""
            ):  # 간격 확인이 먼저인 약은 원래 이 안내를 함께 쓰지 않는다
                check["reason"] = service._merge_reasons([*rest, note])
                service.finalize_pharmacist_reasons({"medications": [card]})
    return guide


def _fix_pharmacist_check(
    out: dict[str, Any],
    raw_meds: dict[int, dict[str, Any]],
    refs: dict[int, str],
    child: dict[str, Any],
    meds_filled: list[dict[str, Any]],
    months: int,
    prescription: dict[str, Any] | None = None,
) -> None:
    from app.services.guide import service
    from app.services.guide.generator import allergy_list
    from app.services.guide.merge import interval_hours
    from app.services.guide.unreviewed_drug_reference import UNREVIEWED_REASON

    allergies = [a for x in allergy_list(child.get("allergies")) for a in re.split(r"[\s]+", x) if len(a) >= 2]
    dup = _duplicate_ids(meds_filled)
    dur = service.dur_age_alerts(refs, months)
    patient = _patient_text(prescription)
    for card in out.get("medications", []):
        mid = card["medication_id"]
        ref = refs.get(mid) or ""
        med = raw_meds.get(mid, {})
        llm_reason = card.get("pharmacist_check_reason") or ""
        allergy = any(a in ref for a in allergies) or any(a in llm_reason for a in allergies)
        # (조건, 정해진 이유). 앞의 것이 먼저. 알레르기·같은 성분은 LLM이 구체적으로 쓴 이유가 있으면 그 이유를 둔다
        conds = [
            (allergy, llm_reason if allergy and llm_reason else None),
            (mid in dup, llm_reason if DUPLICATE_WORDS.search(llm_reason) else None),
            (mid in dur, None),  # 이유는 운영 DUR 후처리가 붙인다
            (
                bool(med.get("as_needed"))
                # 일정 칸과 같은 기준: 간격은 min_interval_h 또는 용법 글('4~6시간 간격')에서 (generator.build_schedule).
                # 예전에는 없는 키 min_interval_hours를 봐서 간격이 적힌 해열제도 늘 '간격 확인'으로 켜졌다.
                # 처방전에서 1일 투여횟수를 옮긴 최대 횟수를 고치지 않은 경우(max_count_unsure)도 확인이 필요하다.
                and (
                    bool(med.get("max_count_unsure"))
                    or not (
                        med.get("max_daily_count") and (med.get("min_interval_h") or interval_hours(med.get("usage")))
                    )
                ),
                service.AS_NEEDED_LIMIT_REASON,
            ),
            ("[식약처 원문" in ref, UNREVIEWED_REASON),
            # 공식 정보가 없는 약: 이유는 운영 require_check_without_official_reference가 붙인다
            (ref.startswith("약국 안내(약봉투)") and "[출처:" not in ref and "[식약처 원문" not in ref, None),
            ((not ref) or ref.startswith("참조 정보 없음"), None),
        ]
        others = [m for i, m in raw_meds.items() if i != mid]
        other_refs = [refs.get(i) or "" for i in raw_meds if i != mid]
        grounded = _grounded_llm_reason(llm_reason, ref, patient, med, others, other_refs, months)
        if grounded:
            conds.insert(0, (True, llm_reason))
        hit = [(c, r) for c, r in conds if c]
        reason = next((r for _, r in hit if r), None) if hit else None
        # 근거 규칙에 없는 용량 걱정: LLM 판단 대신 중립 문장으로 켠다. 다른 이유가 있으면 함께 둔다 (묶음은 finalize가 맞춘다)
        if not grounded and llm_reason and DOSE_CONCERN.search(llm_reason):
            reason = service._merge_reasons([reason, DOSE_CHECK_REASON]) if reason else DOSE_CHECK_REASON
            hit = hit or [(True, reason)]
            if len(reason) > service.REASON_MAX:  # 47자 + 33자 = 82자라 1회 용량 확인이 검증 단계(80자)에서 잘려 나갔다
                reason = reason.replace(UNREVIEWED_REASON, service.UNREVIEWED_REASON_SHORT)
        if mid in dup and not DUPLICATE_WORDS.search(reason or ""):
            # 정해진 코드 이유(간격·원문 요약)보다는 앞, 알레르기·아이 질환 같은 LLM 이유보다는 뒤
            code_first = reason in (None, service.AS_NEEDED_LIMIT_REASON, UNREVIEWED_REASON)
            reason = service._merge_reasons([DUPLICATE_REASON, reason] if code_first else [reason, DUPLICATE_REASON])
        card["pharmacist_check_needed"] = bool(hit)
        card["pharmacist_check_reason"] = reason
        if llm_reason and card["pharmacist_check_reason"] != llm_reason:
            # 성장·철분 간격 같은 주제는 먼저 주의 칸에 남긴다: 이유 칸은 80자라 뒤 단계의 코드 이유가 더 붙으면 LLM 이유가
            # 통째로 빠지는데(finalize), 그때는 주의 칸으로 옮길 기회가 없어 두 칸 모두에서 사라졌다 (#197 리뷰)
            if not _demote_to_caution(card, llm_reason, ref):
                _keep_grounded_reason(card, llm_reason, ref)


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
    attached: list[dict[str, Any]] = []
    try:
        attached = service.attach_allergy_facts(copy.deepcopy(meds_filled), allergies) if allergies else []
        allergy_fixed: dict[Any, Any] = generator.allergy_cautions(allergies, attached) if allergies else {}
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
        # 아이에게 맞지 않는 나이 조건만 뺀다. 같은 칸에 함께 쓴 안전 문장까지 버리지 않는다 (sentence_guard)
        keep = sg.keep_safety_all(
            gone["medications"][0]["cautions"],
            lambda s: not service._all_applicable(s, months) or service._otc_age_condition(s),
        )
        reserve = []
        if mid in dur:
            reserve.append("DUR 연령 금기")
        elif mid in label:
            key = re.sub(r"\s+", "", label[mid].key)
            if not any(service.states_same_age_taboo(c, key) for c in keep):
                reserve.append("원문 나이 금기")
        oral = (med.get("route") or "내복") in ("내복", "경구")
        full = tn.full_contraindication(med)
        age = (
            None
            if mid in dur or mid in label
            else _permit_age_taboo(f"투여 금기: {full}" if full else ref, months, allergies, med, oral)
        )
        if age and not any(
            service.states_same_age_taboo(c, re.sub(r"\s+", "", age.key)) for c in keep
        ):  # LLM이 이미 말했으면 칸을 비우지 않음
            reserve.append("허가 원문 나이 금기")
        if mid in allergy_fixed or error:
            reserve.append("알레르기 규칙")
        if any(service.DROWSY.search(t) for t in (card.get("how_to_give") or [])) and not any(
            service.DROWSY.search(c) for c in keep
        ):
            reserve.append("졸음 이동")
        room = MAX_CAUTIONS - len(reserve)
        # 알레르기 규칙이 걸린 카드에서 apply_allergy_cautions가 문장을 지우는 낱말
        allergy_hit: list[str] | None = None
        if "알레르기 규칙" in reserve and not error:
            # 운영 apply_allergy_cautions가 나중에 지울 LLM 알레르기 문장을 먼저 뺀다 (함께 이어 붙은 다른 경고가 같이 지워지지 않게)
            hit = [w for w in generator.allergy_hit_words(allergies, meds_filled) if w]
            keep = sg.keep_safety_all(keep, lambda s, hit=hit: service.assumes_allergy(s, hit))
            # 목록에서 뺄 알레르기 항목은 이 약의 규칙 문장이 알리는 알레르기만 (다른 약에 걸린 알레르기 금기는 남긴다)
            mine = [m for m in attached if m.get("medication_id") == mid]
            allergy_hit = [w for w in generator.allergy_hit_words(allergies, mine) if w]
        keep = [x for c in keep if (x := _drop_storage_only(c))]
        # 등록 알레르기 항목도 목록 후보로 둔다: classify는 등록 알레르기 낱말이 든 항목을 registered로 따로 빼는데, 규칙 문장이
        # 없는 카드(지스로맥스+에리스로마이신)나 규칙이 다른 알레르기만 말하는 카드(셀렉카정+설폰아미드)에서 금기가 사라졌다.
        # 규칙 문장이 실제로 알리는 항목만 아래 allergy_hit 거르기가 뺀다 (PR #184 리뷰)
        p = tn.plan(keep, f"투여 금기: {full}" if full else ref, months, [], med.get("dosage_form") or "", oral)
        # 병용·투여 간격 금기는 LLM이 약 이름과 기간까지 모두 말했으면 그 쉬운 문장을 그대로 쓰고, 빠진 것이 있을 때만 코드가 붙인다
        rows = [r for r in p["items"] if r["class"] == "unknown" and not (r["combination"] and r["already_in_llm"])]
        if allergy_hit:
            # 알레르기 규칙이 붙는 카드: 그 알레르기 항목('아스피린 … 알레르기 반응의 병력')은 규칙 문장이 원문 그대로 알리므로
            # 목록에 다시 넣지 않는다. 다른 알레르기 금기('설폰아미드 알레르기')와 병용 금기('아스피린 투여 중')는 남긴다.
            # 코드 금기 목록은 apply_allergy_cautions가 지우지 않는다 (예전: 목록 문장째 지워져 간·신장애·궤양까지 사라짐)
            rows = [
                r
                for r in rows
                if not (any(w in r["condition"] for w in allergy_hit) and re.search(r"과민|알레르기", r["condition"]))
            ]
        # 적응증마다 같은 금기를 되풀이한 원문('(2) 건선 환자 신부전 … (3) 아토피 피부염 … 신부전')은 한 번만 쓴다
        # 같은 짧은 표기는 첫 항목만 원래 자리에 남긴다 (dict로 뒤집어 거르면 남은 항목이 뒤로 밀렸다, #197 리뷰)
        seen: set[str] = set()
        unique = []
        for r in rows:
            short = tn.short_condition(r["condition"])
            if short not in seen:
                seen.add(short)
                unique.append(r)
        rows = unique
        # 원문 기간 금기와 다른 기간을 말한 LLM 금기 문장은 뺀다: 코드가 원문 기간을 붙이므로 둘이 함께 남으면 서로 모순된다
        keep = [x for c in keep if (x := tn.drop_period_conflicts(c, rows))]
        if not rows:
            card["cautions"] = keep
        else:
            # 원문 그대로 옮긴 항목(verbatim)은 LLM 문장을 지우는 근거로 쓰지 않는다: '소아 및 청소년' 항목 때문에
            # LLM이 따로 쓴 '소아에게 쓰지 않도록 되어 있어요'가 지워지고 긴 목록 안에만 남았다
            known = [r for r in rows if not r["combination"] and not r.get("verbatim")]
            chunks = tn.render_chunks([r["condition"] for r in rows], oral, min(TABOO_SLOTS, room))
            keep = [
                x
                for c in keep
                if (
                    x := _drop_restated_taboo(
                        c,
                        [r["keys"] for r in known],
                        [r["condition"] for r in known],
                        shown=" ".join(chunks),
                        source=f"{full or ''}. {ref}",
                    )
                )
            ]
            card["cautions"] = _fit_after(chunks, keep, room)
        if age:  # 검수 문서의 나이 금기(service.apply_reference_age_taboos)와 같은 방식: 주의 맨 앞 + 약사 확인 이유
            # card는 LLM 답 모양(pharmacist_check_needed·_reason)이다. 최종 모양(pharmacist_check)으로 바꿔 넘기고 되돌려야
            # 나이 금기 이유가 남는다 (예전: 최종 모양 칸에만 써서 이유가 버려졌다. 2026-12-16 소아 6차 18번)
            view = {
                "medication_id": mid,
                "cautions": card.get("cautions"),
                "pharmacist_check": {
                    "needed": bool(card.get("pharmacist_check_needed")),
                    "reason": card.get("pharmacist_check_reason"),
                },
            }
            service.apply_reference_age_taboos({"medications": [view]}, {mid: age})
            card["cautions"] = view["cautions"]
            card["pharmacist_check_needed"] = view["pharmacist_check"]["needed"]
            card["pharmacist_check_reason"] = view["pharmacist_check"]["reason"]


def _permit_age_taboo(reference: str, months: int, allergies: list[str], med: dict[str, Any], oral: bool) -> Any:
    """미검수 약 허가 '투여 금기'의 나이 항목('2세 미만 영아')에 아이 나이가 걸리면 LabelAgeTaboo, 아니면 None.

    검수 문서의 '2세 미만에게는 먹이지 않아요'는 service.reference_age_taboos가 잡지만, 허가 원문의 '3) 2세 미만 영아'는
    그 문장 꼴이 아니라서 LLM이 말하지 않으면 빠졌다 (저장 답 재생: 뮤테란캡슐 8개월 50장 중 19장 누락).
    """
    from app.services.guide import service

    for r in tn.plan([], reference, months, allergies, med.get("dosage_form") or "", oral)["items"]:
        m = tn.AGE_ONLY.match(re.sub(r"\([^()]*\)", "", r["text"])) if r["class"] == "applies" else None
        # 문장 꼴 나이 금기('… 18세 미만의 어린이와 청소년에게 사용해서는 안 된다')는 classify가 나이를 따로 준다
        label = [m.group(1), m.group(2), m.group(3)] if m else (r.get("age_label") if r["class"] == "applies" else None)
        if label:
            limit = f"{label[0]}{label[1]}"
            verb = "먹이지" if oral else "쓰지"
            return service.LabelAgeTaboo(
                limit, f"허가정보상 {limit} {label[2]}에게는 {verb} 않는 약이에요.", op=label[2], oral=oral
            )
    return None


TABOO_SLOTS = 2  # 긴 금기 문장을 나누는 칸 수 (LLM 문장 수와 상관없이 같게)
STORAGE_ONLY = re.compile(r"보관|손이?\s*닿지\s*않는\s*곳")
# 보관 문장이라도 사용 기한·폐기·금지 같은 다른 안내가 있으면 남긴다 ('개봉 후 4주가 지나면 사용하지 말고 …보관')
# 다 쓴 약(사용한 패취 등)을 어디에 둘지는 쓰지 않은 약의 보관이 아니라 사고 노출을 막는 안내라 남긴다.
# '사용한 뒤·후'는 때를 말하는 말이라 일반 보관 문장('사용한 뒤 뚜껑을 닫아 보관')은 전처럼 뺀다
NOT_ONLY_STORAGE = re.compile(
    r"개봉|지나면|기한|버리|버려|폐기|하지\s*말|지\s*마|않아요|멈추|중단|진료|상담|사용한(?!\s*(?:뒤|후|다음))|떼어\s*낸"
)


def _drop_storage_only(caution: str) -> str:
    """보관 이야기만 하는 문장을 뺀 나머지 (보관 칸 몫). 문장 단위로 본다."""
    return " ".join(s for s in tn.sentences(caution) if not (STORAGE_ONLY.search(s) and not NOT_ONLY_STORAGE.search(s)))


def _drop_restated_taboo(
    caution: str, keys: list[list[str]], conditions: list[str] | None = None, shown: str = "", source: str = ""
) -> str:
    """금기 항목을 다시 말하기만 하는 문장(금기 꼴, 멈춤 조건 아님, 한 항목의 낱말을 모두 포함)을 뺀 나머지.

    conditions: keys와 같은 순서의 코드 금기 조건 문구. 같은 병이라도 정도·용량·기간·나이·병용 조건이 다르면 빼지 않는 데 쓴다.
    shown: 카드에 실제로 나가는 코드 금기 목록. source: 이 약의 허가 원문 (병력 금기의 근거를 찾는 데 쓴다).
    """
    conds = list(conditions) if conditions is not None else [""] * len(keys)
    pairs = list(zip(keys, conds, strict=True))
    allergy = [k for k in keys if k and k[0] == ["과민", "알레르기"]]
    other = [(k, c) for k, c in pairs if not (k and k[0] == ["과민", "알레르기"])]

    def restated(s: str) -> bool:
        if any(tn.covered([s], k) for k, _ in other):
            # 한 문장에 금기와 다른 경고('다른 감기약과 함께 먹이지 말고, 간장애가 있으면 …')가 함께 있으면 문장째 빼지 않는다.
            # '거나'·'말고'·쉼표로 나눈 모든 마디가 코드 목록의 금기이거나 '이 약을 먹이지 마세요' 같은 금기 말끝일 때만 뺀다 (PR #184 리뷰)
            matched: list[str] = []
            for part in _CLAUSE_SPLIT.split(_NOT_TO_CONSULT.sub("지 않아요.", s)):
                if not part.strip(" .") or _TABOO_TAIL_ONLY.match(part):
                    continue
                found = [(k, c) for k, c in other if all(any(w in part for w in g) for g in k)]
                # 지난 병력과 지금 있는 병은 다른 조건이다: 마디마다 맞은 항목과 비교한다
                if found and _differs_in_time(part, s, found, shown, source):
                    return False
                hit = [c for _, c in found]
                # 알레르기 마디도 코드 목록의 알레르기 항목과 맞으면 목록에 있는 것으로 본다 (사용 제한 문장은 남김)
                hit = hit or [
                    c
                    for k, c in pairs
                    if k in allergy and not _USE_LIMIT.search(s) and all(any(w in part for w in g) for g in k)
                ]
                if not hit:
                    return False
                matched += hit
            # 같은 병이라도 뜻이 다르면 남긴다: 코드는 '중증'만 금기인데 LLM은 정도 없이 말하거나, LLM만 용량·횟수·기간·
            # 나이·병용 조건을 붙인 문장 ('간장애가 있으면 하루 2번 넘게 먹이지 마세요'). 같은 뜻인지 모르면 빼지 않는다 (PR #184 리뷰)
            return not _differs_from_code(s, matched)
        if not any(tn.covered([s], k) for k in allergy) or _USE_LIMIT.search(s):
            return False
        # 알레르기 금기로만 맞은 문장이 '…이 있거나 …'로 다른 조건을 묶고 있으면, 묶인 조건도 알레르기일 때만 뺀다
        # (예: '위궤양이 있거나 이 약에 과민반응이 있었으면' — 위궤양이 코드 문장에 없을 수 있음)
        if not all(re.search(r"과민|알레르기", p) for p in s.split("거나")):
            return False
        # 금기 말 뒤에 다른 안내('…먹이지 말고 숨쉬기 힘들면 바로 119에 연락해요')가 이어지면 문장째 빼지 않는다.
        # 약사·의사 확인 권유만 이어진 것은 코드 목록 끝의 확인 권유와 같은 말이라 전처럼 뺀다
        return all(
            not p.strip(" .,，")
            or _TABOO_TAIL_ONLY.match(p)
            or _CONSULT_ONLY.match(p)
            or re.search(r"과민|알레르기", p)
            for p in _AFTER_TABOO.split(s)[1:]
        )

    sents = tn.sentences(caution)
    # 바로 뒤 문장이 이 문장을 가리키며 진료·중단을 말하면('이런 증상이 있으면 바로 진료') 함께 남긴다 (짝이 깨지면 뜻이 사라짐)
    # 바로 뒤가 어느 진료과와 상의하라는 문장이면 이 문장이 그 이유다. 이유만 빼면 '소아신장내과 선생님과 … 상의해 주세요'만 남는다
    return " ".join(
        s
        for s, after in zip(sents, [*sents[1:], ""], strict=True)
        if not restated(s)
        or (sg.REFERS_BACK.match(after) and sg.SAFETY_ACTION.search(after))
        or _SPECIALIST_CONSULT.match(after)
    )


# 코드 금기 조건의 정도 낱말과, LLM이 정도를 말할 때 쓰는 낱말
_SEVERE_CODE = re.compile(r"중증|심한|심하|중등도|고도|말기|심각")
_SEVERE_LLM = re.compile(r"중증|심한|심하|중등도|고도|말기|심각|많이|매우|아주|크게")
# LLM 문장에만 있으면 코드 금기와 다른 조건으로 보는 낱말 (용량·횟수 / 기간 / 나이 / 병용)
_QUALIFIERS = (
    re.compile(r"\d|하루|[한두세네]\s*번|넘게|초과|까지만|용량|분량"),
    re.compile(r"동안|오래|장기|며칠"),
    re.compile(r"개월|(?<![가-힣])[한두세네]\s*살|(?<![가-힣])세\s*(?:미만|이하|이상|부터)|영아|신생아|미숙아|유아"),
    re.compile(r"함께|같이|병용|동시에|먹고\s*있|복용\s*중|투여\s*중|사용\s*중|쓰고\s*있"),
)


def _differs_from_code(sentence: str, conditions: list[str]) -> bool:
    """LLM 금기 문장이 맞은 코드 금기 조건과 정도·조건이 다를 수 있는가 (다르면 중복으로 빼지 않는다)."""
    if any(_SEVERE_CODE.search(c) for c in conditions) and not _SEVERE_LLM.search(sentence):
        return True
    return any(p.search(sentence) and not any(p.search(c) for c in conditions) for p in _QUALIFIERS)


# 지난 병력을 말하는 낱말 (LLM 쉬운 말 / 허가 원문)
# '진단받은 적'은 지금 있는 병을 말하는 것이 보통이고, 백신을 맞거나 약을 끊은 일은 원래 지난 일이다
_PAST_LLM = re.compile(
    r"병력|과거력|(?<!받은\s)(?<!맞은\s)(?<!끊은\s)(?<!먹은\s)적이?\s*있|과거에|예전에|전에\s*앓|앓았"
)
_PAST_CODE = re.compile(r"병력|과거력|기왕|경험|있었|앓은|적이\s*있|이전에|일으킨")
_ALSO_NOW = re.compile(r"또는|및|이거나|있거나|혹은|현재|[,，/]")


def _differs_in_time(
    part: str, sentence: str, found: list[tuple[list[list[str]], str]], shown: str, source: str
) -> bool:
    """LLM 마디와 맞은 코드 조건이 지금 있는 병과 지난 병력으로 서로 다른가. 알레르기는 병력으로 말하는 것이 보통이라 보지 않는다.

    LLM만 병력이라고 하면 허가 원문에 그 병의 병력이 있고 카드 목록에는 없을 때만 다른 조건으로 본다. 원문이 '출혈 환자'만 말하는데
    '출혈이 생긴 적이 있으면 먹이지 않아요'를 남기면 원문보다 넓은 금기가 된다."""
    conds = [c for _, c in found if not re.search(r"과민|알레르기", c)]
    if not conds or len(conds) < len(found):
        return False
    if _PAST_LLM.search(part):
        words = {w for k, _ in found for g in k for w in g if w in part}
        history = [re.compile(re.escape(w) + r"[^.,\n)]{0,12}(?:병력|과거력|기왕력)") for w in words]
        return not any(_PAST_CODE.search(c) for c in conds) and any(
            h.search(source) and not h.search(shown) for h in history
        )
    # LLM은 '있었으면'을 '있으면'과 섞어 쓴다: 지금 조건과 다르다는 근거로는 쓰지 않고, 병력 조건과 같은 뜻으로만 받아들인다
    # '심근경색증이나 협심증, 뇌혈관사고 병력이 있으면'처럼 문장 끝의 병력이 앞에 늘어놓은 병에도 걸린다
    if re.search(r"[았었였]", part) or _PAST_LLM.search(sentence):
        return False
    return all(_PAST_CODE.search(c) and not _ALSO_NOW.search(c) for c in conds)


# 금기 말이 끝나는 자리: '…먹이지 않도록 하며'·'…먹이지 마시고는'·'…쓰면 안 되고'. 이어 주는 말을 하나씩 적지 않고 금기 동사 뒤
# 어절 끝까지를 금기 말로 본다. 그 뒤에 남는 말이 있으면 다른 안내다 (목록에 없는 연결말로 이은 진료 안내가 통째로 빠졌다)
# 금기 동사 뒤만 본다: '조절되지 않는 고혈압'의 '지 않는'은 병을 꾸미는 말이다
_AFTER_TABOO = re.compile(
    r"(?:(?<=먹이지)|(?<=먹지)|(?<=쓰지)|(?<=용하지)|(?<=여하지)|(?<=넣지)|(?<=바르지)|(?<=뿌리지)|(?<=이시지)|(?<=하시지))"
    r"(?:는|도)?\s*(?:마|말|않)[가-힣]*(?:\s+(?:하|해|합|되|돼|됩)[가-힣]*)?|(?<=면)\s*안\s*(?:돼|되|된|됩)[가-힣]*"
)
# 금기 말 뒤에 확인·진료 권유만 이어진 것 ('…먹이지 않도록 미리 의사에게 알려 주세요', '…먹이지 말고 진료를 받아요'). '숨쉬기 힘들면'
# 같은 다른 조건이 있으면 여기에 들지 않는다
_CONSULT_ONLY = re.compile(
    r"^[\s,，]*(?:(?:꼭|먼저|반드시|미리|처방한)\s*)*"
    r"(?:(?:바로\s*)?(?:의사|약사|의료진|선생님|진료\s*(?:때|시|기관|받은\s*곳))(?:(?!면)[^.]){0,16}(?:상의|상담|확인|문의|알려|알리|말해|물어)[^.,，면]{0,10}"
    r"|(?:꼭|미리)\s*(?:알려|확인|상의)[^.,，면]{0,8}|(?:바로\s*)?진료\s*(?:를|상담을)?\s*받(?:아|으)[^.,，면]{0,6}|(?:꼭\s*)?주의(?:해요|하세요|해\s*주세요))\.?\s*$"
)
# '먹이지 않도록 의사에게 알려 주세요'는 금기 한 가지를 말한다. '먹이지 말고 의사와 상의해요'는 다른 행동이 더 있어 줄이지 않는다
_NOT_TO_CONSULT = re.compile(r"지\s*않도록(?=" + _CONSULT_ONLY.pattern.removeprefix("^") + r").*$")
_SPECIALIST_CONSULT = re.compile(
    r"^(?:소아)?[가-힣]{2,}과\s*(?:선생님|의사|전문의|의료진)[^.]{0,30}(?:상의|상담|문의|확인)"
)

# 금기 문장을 마디로 나누는 곳: 이어진 다른 조건('…거나 열이 사흘 넘게 이어지면')이나 다른 지시('…말고 진료를 받아요',
# '…먹이지 않고 소변이 줄면 바로 진료를 받아요')가 붙는 자리 (PR #184 리뷰). 병 이름으로 금기를 맞추면서 dev에서는 안 맞던
# 문장도 맞게 되어, 금기 말 뒤에 흔히 붙는 연결('마시고'·'말며'·'안 되며'·'않도록 하고' 등)도 나눈다. 더 잘게 나누면 남는 문장만 는다
_CLAUSE_SPLIT = re.compile(rf"거나|{_AFTER_TABOO.pattern}|되며|되고|되니|[,，]")
# 금기 조건 없이 금기 말끝만 있는 마디 ('간장애가 있거나 신장애가 있으면, 이 약을 먹이지 마세요'의 뒷마디)
_TABOO_TAIL_ONLY = re.compile(
    r"^\s*(?:(?:이\s*약을?\s*)?(?:절대\s*)?(?:먹이|먹|쓰|사용하|바르|복용하|넣|뿌리)(?:지|시지|면)(?:\s*(?:마세요|마십시오|말아요|않아요|않습니다))?"
    # 금기 말 뒤에 말끝만 남은 것: '먹이지 않는 약이에요'·'먹이지 않는 것이 좋아요'·'먹이지 말아 주세요'
    r"|(?:금기\s*대상|약|것|게)(?:이에요|예요|입니다|이\s*(?:좋|바람직)[가-힣]*(?:\s*(?:적혀|되어)\s*있[가-힣]*)?)"
    r"|(?:정해져\s*|적혀\s*)?있(?:어요|습니다)|주세요|주십시오|\([^)]{1,20}\))\.?\s*$"
)


# 알레르기 병력이 아니라 이 약을 쓰지 않을 상황을 말하는 문장 ('응급한 알레르기 반응에는 쓰지 않아요'). 과민증 금기와 다른 안내다
_USE_LIMIT = re.compile(
    r"(?:응급|급성|급한)[^.]{0,30}(?:반응|증상|발작|쇼크|치료|상황)[^.]{0,12}(?:에는|에|때는|때|용도로)\s"
)


def keep_reference_sentences(
    guide: dict[str, Any], before: dict[Any, list[str]], references: dict[int, str]
) -> dict[str, Any]:
    """service.apply_allergy_cautions가 '알레르기' 낱말로 뺀 주의 문장 중 그 약 참고자료(검수 문서·허가 요약)에 글자 그대로
    있는 문장은 되살린다. 그 함수는 LLM이 '먹어도 된다'는 전제로 쓴 알레르기 문장을 빼려는 것인데, _fix_core가 넣은 검수 문장
    ('페니실린 알레르기나 … 알레르기 체질이면 꼭 알려요')까지 빠졌다 (크로세프 + 세팔로스포린 알레르기 실제 생성 5/5).
    LLM이 새로 쓴 문장은 되살리지 않는다. 이미 다른 칸에 통째로 들어 있으면(코드 알레르기 안내의 인용 등) 넣지 않는다."""
    for card in guide.get("medications") or []:
        mid = card.get("medication_id")
        ref = _ns(references.get(mid) or "")
        old = before.get(mid)
        if not ref or not old:
            continue
        now = list(card.get("cautions") or [])
        have = _ns(" ".join(now))
        back = [
            s
            for c in old
            if c not in now
            for s in tn.sentences(c)
            if len(_ns(s)) >= 10 and _ns(s) in ref and _ns(s) not in have
        ]
        if back:
            card["cautions"] = _fit_after(now, back, MAX_CAUTIONS)
    return guide


def _fit_after(head: list[str], tail: list[str], room: int) -> list[str]:
    """코드 문장(head)을 앞에, LLM 문장(tail)을 뒤에. room을 넘으면 끝 문장들을 글자 그대로 이어 붙인다(빠뜨리지 않음)."""
    cau = [*head, *tail]
    if room >= 1 and len(cau) > room:
        cau = cau[: room - 1] + [tn.join_sentences(cau[room - 1 :])]
    return cau


# ---------------------------------------------------------------- 4) 흔한 부작용 빈도
def _ns(s: str) -> str:
    return re.sub(r"\s+", "", s or "")


# 부작용 빈도 조회 캐시: 키는 약 참고자료·허가 원문 글(아이 정보 없음)이라 글이 바뀌면 새 키로 다시 읽는다.
# 한 가이드에 쓰는 글은 약 수의 두 배 안쪽이라 64개면 충분하다 (허가 원문 최대 약 1.5만 자 → 한 항목 약 0.1MB).
_TEXT_CACHE = 64


@lru_cache(maxsize=_TEXT_CACHE)
def _freq_marks(ref: str) -> tuple[tuple[int, str], ...]:
    """참고자료의 빈도 낱말 (끝 위치, 빈도). 같은 참고자료를 부작용마다 처음부터 다시 훑지 않게 한 번만 읽는다."""
    return tuple(
        (m.end(), "rare" if m.group("rare") else ("common" if m.group("common") else "unknown"))
        for m in SE_TOKEN.finditer(ref)
    )


def _freq_at(ref: str, pos: int) -> str:
    last = "unknown"
    for end, cat in _freq_marks(ref):
        if end > pos:
            break
        last = cat
    return last


@lru_cache(maxsize=_TEXT_CACHE)
def _flat(ref: str) -> tuple[array, str]:
    """띄어쓰기를 뺀 참고자료와 원래 위치. 부작용마다 다시 만들지 않는다 (위치는 4바이트 정수 배열)."""
    idx = array("I", (i for i, ch in enumerate(ref) if not ch.isspace()))
    return idx, "".join(ref[i] for i in idx)


def _mentions(ref: str, item: str) -> list[int]:
    key = _ns(item)
    if len(key) < 2:
        return []
    idx, flat = _flat(ref)
    out, inner, start = [], [], 0
    while (k := flat.find(key, start)) >= 0:
        a, b = idx[k], idx[k + len(key) - 1]
        # '좌불안석' 속 '불안'처럼 다른 낱말 한가운데 든 것은 그 증상이 아니다. 그런 것만 있으면 예전처럼 모두 쓴다.
        embedded = _hangul(ref[a - 1 : a]) and _hangul(ref[b + 1 : b + 2]) and ref[b + 1] not in _PARTICLE_CH
        (inner if embedded else out).append(a)
        start = k + 1
    return out or inner


_PARTICLE_CH = set("이가은는을를과와도의에로")


def _hangul(ch: str) -> bool:
    return bool(ch) and "가" <= ch <= "힣"


# '(0.1%)' 또는 허가 표의 '졸음 0.8'·'변 비 2.6%' (괄호 없는 비율은 소수점이나 %가 있을 때만: '2회' 같은 숫자와 구분)
PCT_AFTER = re.compile(r"\s*\(\s*(\d+(?:\.\d+)?)\s*%\s*\)|\s*(\d+\.\d+|\d+(?=\s*%))\s*%?(?![\d.])")


def _pct_at(ref: str, pos: int, item: str) -> str | None:
    """증상 이름 바로 뒤 '(0.1%)' 같은 비율: 1% 미만은 rare, 1% 이상은 common (허가 문서의 빈도 표기 기준). 없으면 None."""
    end = pos
    for ch in _ns(item):  # 띄어쓰기를 건너뛰며 증상 이름 끝까지
        end = ref.find(ch, end) + 1
        if end <= 0:
            return None
    m = PCT_AFTER.match(ref, end)
    if not m:
        return None
    return "rare" if float(m.group(1) or m.group(2)) < 1 else "common"


def _se_names(item: str) -> list[str]:
    """빈도를 찾을 이름: LLM 쉬운 말 그대로, 괄호 속 원문 이름, 쉬운 말 표(SE_SYNONYMS)의 원문 표기 ('졸림'→'졸음', '따가움'→'작열감')."""
    base = re.sub(r"\([^()]*\)", "", item).strip()
    names = [item, base, *re.findall(r"\(([^()]+)\)", item)]
    flat = _ns(_SE_PARTICLE.sub("", base))
    names += [x for k, syn in SE_SYNONYMS.items() if k in flat for x in syn]
    return list(dict.fromkeys(n for n in names if len(_ns(n)) >= 2))


def has_frequency_marks(text: str) -> bool:
    """허가 글에 빈도 표기가 있는지 (흔하게·드물게·1% 미만·표의 '%')."""
    return bool(re.search(f"{SE_RARE}|{SE_COMMON}|%", text or ""))


def side_effect_frequency(ref: str, item: str) -> str:
    """참고자료에서 증상 언급마다 가장 가까운 앞 빈도 낱말(또는 바로 뒤 비율) → rare_only / common / unknown / not_found.
    쉬운 말과 원문 표기가 다를 때('졸림'·'졸음')도 원문 표기로 찾는다."""
    found = [(n, p) for n in _se_names(item) for p in _mentions(ref, n)]
    if not found:
        return "not_found"
    cats = {_pct_at(ref, p, n) or _freq_at(ref, p) for n, p in found}
    return "rare_only" if cats == {"rare"} else ("common" if "common" in cats else "unknown")


def _permit_text(med: dict[str, Any] | None) -> str:
    """허가 원문 전체(부작용·일반 주의·중단 조건 등 모든 칸). 없으면 ''."""
    if not med:
        return ""
    return " ".join(v for k, v in tn.permit_sections(med).items() if k != "_seq" and isinstance(v, str))


def in_text(text: str, item: str) -> bool:
    """증상 이름이 글에 있는가 (띄어쓰기 무시, 괄호 속 다른 이름·같은 뜻 원문 표기 포함)."""
    flat = _ns(text)
    base = re.sub(r"\([^()]*\)", "", item)
    names = [item, *re.findall(r"\(([^()]+)\)", item), base, *re.split(r"[·/,]", base)]
    if len(words := base.split()) == 2 and len(words[0]) <= 2:  # '눈 충혈'처럼 부위 + 증상
        names.append(words[1])
    plain = _ns(_SE_PARTICLE.sub("", base))
    for a, b in _SE_PHRASE:
        plain = plain.replace(a, b)
    names.append(plain)
    for n in [_ns(x) for x in names if _ns(x)]:
        if len(n) >= 2 and n in flat:
            return True
        # '일시적인 따가움'처럼 꾸밈말이 붙은 쉬운 말: 표의 쉬운 말이 들어 있으면 원문 표기로 찾는다
        if any(k in n and any(_ns(x) in flat for x in syn) for k, syn in SE_SYNONYMS.items()):
            return True
    return False


STOP_ACTION_WORDS = re.compile(r"멈추|중단|중지|진료|병원|응급")


def _keep_serious_as_stop(card: dict[str, Any], med: dict[str, Any] | None, ref: str) -> None:
    """흔한 부작용에서 빼는 중대한 반응이 주의 칸의 멈추기·진료 문장에 없으면 중단 문장으로 남긴다.

    허가 원문(또는 참고자료)에 있는 증상만, final_guards.STOP_SENTENCE 꼴로 (코드가 만든 문장, 전문가 검토 전).
    펠루비정 '혈관 부종'이 흔한 부작용에서 빠진 뒤 어느 안전 안내에도 남지 않던 문제."""
    from app.services.guide import final_guards as fg

    serious = [x for x in card.get("common_side_effects") or [] if SERIOUS_SE.search(x)]
    if not serious:
        return
    full = _permit_text(med) + " " + ref
    cautions = card.get("cautions") or []
    stops = " ".join(s for c in cautions for s in re.split(r"(?<=[.!?요])\s+", c) if STOP_ACTION_WORDS.search(s))
    missing = []
    for x in serious:
        name = re.sub(r"\s*\([^()]*\)|\s*(?:반응)?\s*가능성$|^과량\s*복용\s*시\s*", "", x).strip()
        word = SERIOUS_SE.search(name)
        if name and word and word.group() not in stops and in_text(full, name) and name not in missing:
            missing.append(name)
    if not missing:
        return
    oral = (str((med or {}).get("route") or "내복")) in ("내복", "경구", "ORAL")
    cond = ", ".join(missing)
    cond = f"{cond}{tn._josa(cond, '이', '가')} 나타나는 경우"
    sent = fg.STOP_SENTENCE.format(cond=cond, verb="먹이기를" if oral else "사용을")
    card["cautions"] = _fit_after(cautions, [sent], MAX_CAUTIONS)


def _rare_only(ref: str, full: str, item: str) -> bool:
    """참고자료(요약)에서 드문 빈도만이거나, 요약에 빈도가 없을 때 허가 원문 전체에서 드문 빈도만 (요약에 없는
    '졸음 0.8'을 찾지 못해 '얼마나 흔한지 적혀 있지 않아요'로 나가던 문제)."""
    f_ref = side_effect_frequency(ref, item)
    return f_ref == "rare_only" or (
        f_ref in ("not_found", "unknown") and bool(full) and side_effect_frequency(full, item) == "rare_only"
    )


def _fix_side_effects(
    out: dict[str, Any], refs: dict[int, str], norm: dict[int, dict[str, Any]], reviewed: set[int]
) -> None:
    for card in out.get("medications", []):
        mid = card["medication_id"]
        ref = refs.get(mid) or ""
        _keep_serious_as_stop(card, norm.get(mid), ref)
        se = [x for x in card.get("common_side_effects") or [] if not SERIOUS_SE.search(x)]
        full = _permit_text(norm.get(mid)) if mid not in reviewed else ""

        rare = [x for x in se if _rare_only(ref, full, x)]
        se = [x for x in se if x not in rare]
        if mid not in reviewed:
            if rare and not any(RARE_NOTE.split(":")[0] in c for c in card.get("cautions") or []):
                # 드문 빈도(드물게·1% 미만)로만 적힌 증상은 지우지 않고 '드물게' 문장으로 옮긴다 (검수 문서와 같은 처리)
                card["cautions"] = _fit_after(card.get("cautions") or [], _notes(RARE_NOTE, rare, 1), MAX_CAUTIONS)
            if full:  # 허가 원문이 없으면 대조할 수 없으니 그대로 둔다
                grounded = [x for x in se if in_text(full, x) or in_text(ref, x)]
                common = [
                    x for x in grounded if "common" in (side_effect_frequency(ref, x), side_effect_frequency(full, x))
                ]
                unknown = [x for x in grounded if x not in common]
                se = common
                template = LISTED_SE_NOTE if has_frequency_marks(full + " " + ref) else UNKNOWN_FREQ_NOTE
                notes = _notes(template, unknown) if unknown else []
                if notes:
                    card["cautions"] = _fit_after(card.get("cautions") or [], notes, MAX_CAUTIONS)
        card["common_side_effects"] = se


# ---------------------------------------------------------------- 5) 먹이는 방법
COMPLETE = re.compile(r"끝까지|임의로\s*(?:중단|끊)")  # '처방 기간 동안 하루 2번'은 일정 문장이라 넣지 않는다
COMPLETE_BASIS = re.compile(r"끝까지|임의로\s*(?:중단|끊|중지)|처방\s*(?:받은\s*)?기간\s*동안|투여\s*기간을\s*지키")
TIP_NO_BASIS = re.compile(r"어린이집|유치원|외출|칭찬|달력|알람|잊지\s*않|정해\s*두면|다\s*먹었는지|뱉거나|입을\s*만지")
OTHER_STEP = re.compile(r"보관|냉장|물에|흔들|식후|식전|식사|섞|재서|계량|녹여|개어")
MEAL_TIMING = re.compile(r"식전|식후|식사|밥\s*(?:먹|전|후)|공복|취침|자기\s*전|잠들기")
DAY_PART = re.compile(r"아침|저녁|점심")
# 처방 용법에 없는 하루 중 시간대('하루 2번, 아침과 저녁에 …')는 문장을 버리지 않고 그 말만 덜어낸다 (주 지시는 남긴다)
DAY_PART_PHRASE = re.compile(r"(?:아침\s*(?:과|이나|·|,)?\s*저녁|아침|저녁|점심)\s*(?:에|마다|으로)?\s*(?:각각\s*)?")


def _drop_day_part(sentence: str) -> str:
    if not DAY_PART.search(sentence) or MEAL_TIMING.search(sentence):
        return sentence  # 식사 시점과 붙은 시간대는 아래 MEAL_TIMING 규칙이 다룬다
    cut = re.sub(r"\s{2,}", " ", DAY_PART_PHRASE.sub("", sentence)).replace(", ,", ",").strip(" ,")
    return cut if len(cut) >= 3 else sentence


def _fix_how_to_give(out: dict[str, Any], refs: dict[int, str], norm: dict[int, dict[str, Any]]) -> None:
    for card in out.get("medications", []):
        mid = card["medication_id"]
        steps = list(card.get("how_to_give") or [])
        if not steps:
            continue
        ref, usage = refs.get(mid) or "", str((norm.get(mid) or {}).get("usage") or "")
        basis = bool(COMPLETE_BASIS.search(ref + " " + usage)) or bool((norm.get(mid) or {}).get("total_days"))
        in_cautions = any(COMPLETE.search(c) for c in card.get("cautions") or [])
        timing_known = bool(MEAL_TIMING.search(usage + " " + ref))
        if not DAY_PART.search(usage + " " + ref):
            steps = [_drop_day_part(x) for x in steps]

        def keep(
            s: str, basis: bool = basis, in_cautions: bool = in_cautions, timing_known: bool = timing_known
        ) -> bool:
            if TIP_NO_BASIS.search(s):
                return False
            if COMPLETE.search(s) and (not basis or (in_cautions and not OTHER_STEP.search(s))):
                return False
            return not (MEAL_TIMING.search(s) and not timing_known)

        kept = [s for s in steps if keep(s)]
        card["how_to_give"] = kept or steps[:1]  # 한 문장은 남긴다 (칸이 비면 안 됨)


# ---------------------------------------------------------------- 입구
# 공식 정보(검수 문서·식약처 원문 요약)가 없는 약의 주의 칸 맨 앞 코드 문장. 약사 확인 이유(require_check_without_official_reference)와 함께 쓴다
NO_OFFICIAL_CAUTION = "이 약은 공식 허가정보를 찾지 못해 주의사항·부작용을 따로 안내하지 않았어요. 약을 받을 때 약사에게 꼭 물어봐 주세요."
# 허가 정보는 있지만 약 이름과 보험코드가 서로 다른 제품을 가리켜 어느 제품인지 정할 수 없을 때 (S11). '찾지 못해'는 실제 이유와 다르다
CODE_NAME_MISMATCH_CAUTION = (
    "약 이름과 보험코드가 서로 다른 약을 가리켜 어떤 약인지 확인되지 않아, 주의사항·부작용을 따로 안내하지 않았어요. "
    "약을 받을 때 약사에게 꼭 물어봐 주세요."
)
_PHARMACY_CAUTION = re.compile(r"주의:\s*([^/]+)")
_PHARMACY_EFFICACY = re.compile(r"약국 안내\(약봉투\):\s*(?:\[[^\]]*\]\s*)?([^/]+)")
NO_OFFICIAL_PURPOSE = "어떤 약인지 약사에게 확인해 주세요."
NO_OFFICIAL_HOW = "처방전과 약봉투에 적힌 대로 먹이거나 사용하세요."


def no_official_common_safety() -> str:
    """공식 정보가 없는 약 카드의 공통 안전 문장: 가이드 고지문(generator.DISCLAIMER) 문구 그대로 ('아이 상태가 걱정되면 바로
    진료를 받으세요.'). LLM의 근거 없는 문장을 지울 때 '이상한 증상이 보이면 멈추고 알려 주세요' 같은 일반 안내까지 빠지던 문제를
    막는다. 새 의료 판단·복용 중단 지시는 넣지 않고 팀 고지문 문구만 다시 쓴다.
    caution_order가 '바로 진료' 문장을 칸 안 맨 앞으로 올리므로 공식 정보 없음 안내와 다른 칸에 둔다."""
    from app.services.guide import generator

    return generator.DISCLAIMER.rsplit(", ", 1)[-1]


def _bigrams(text: str) -> set[str]:
    t = re.sub(r"[^가-힣A-Za-z0-9]", "", text)
    return {t[i : i + 2] for i in range(len(t) - 1)}


def _from_pharmacy(sentence: str, pharmacy: list[str]) -> bool:
    """약봉투 약국 안내('주의: 흔들어 복용')를 옮긴 문장인지: 안내 글자쌍의 60% 이상이 문장에 있으면 옮긴 것으로 본다."""
    have = _bigrams(sentence)
    return any((p := _bigrams(x)) and len(p & have) / len(p) >= 0.6 for x in pharmacy)


# 약마다 다른 사용 요령 (팀 프롬프트 how_to_give 규칙: '흔들어 쓰기, 냉장 보관, 우유·주스, 입 헹구기, 약 먹는 순서,
# 물 많이 마시기처럼 약마다 다른 내용은 reference나 usage에 있을 때만'). 공식 정보가 없는 약에서는 처방 용법·약봉투 글에
# 그 낱말이 있을 때만 남긴다. (문장 속 낱말, 근거 글에서 찾을 낱말)
_HOW_SPECIFIC = (
    (r"흔들", r"흔들"),
    (r"헹[구궈굼]", r"헹"),
    (r"우유|주스", r"우유|주스"),
    (r"물을?\s*(?:많이|충분)|충분한\s*물", r"물"),
    (r"냉장", r"냉장"),
    (r"순서|다른 약보다 먼저", r"순서|먼저"),
    (r"고개|숙[이여]", r"고개|숙"),
    (r"코를?\s*(?:가볍게\s*)?풀", r"코.{0,3}풀"),
    (r"공복|식전", r"공복|식전"),
    (r"식후", r"식후"),
    (r"자기\s*전|잠들기\s*전", r"자기\s*전|취침|잠"),
)


def _how_supported(sentence: str, support: str) -> bool:
    """먹이는 방법 문장의 약별 요령이 모두 처방 용법·약봉투 글에 있는지 (요령이 없는 문장은 참)."""
    return all(re.search(back, support) for word, back in _HOW_SPECIFIC if re.search(word, sentence))


def _drug_type_sentence(med: dict[str, Any]) -> str | None:
    """허가 데이터(drug_lookup)에서 찾은 약 종류 낱말로 한 문장('변비약이에요.'). 못 찾거나 읽지 못하면 None."""
    from app.services import drug_lookup
    from app.services.guide import final_guards as fg

    unit = med.get("unit")
    try:
        found = drug_lookup.efficacy_for(
            {
                "name": med.get("name"),
                "insurance_code": med.get("insurance_code"),
                "unit": str(unit) if unit else None,
            },
            drug_lookup.get_drug_index(),
        )
    except Exception as e:
        logger.warning("허가 데이터 약 종류 조회 실패: %s", type(e).__name__)
        return None
    # 허가정보에 그 제형이 없어 같은 성분의 다른 제형으로 찾은 분류(other_form)는 배지에만 쓴다. 카드 첫 줄로 단정하지 않는다
    if not found or not found.label or found.match == "other_form":
        return None
    word = re.sub(r"\s*\([^)]*\)\s*$", "", found.label).strip()
    if not word:
        return None
    return f"{word}{fg._josa_for(word, '이에요')}."


def _limit_without_official(
    out: dict[str, Any],
    refs: dict[int, str],
    usage: dict[int, str] | None = None,
    mismatch: set[int] | None = None,
    meds: dict[int, dict[str, Any]] | None = None,
) -> None:
    """공식 정보가 없는 약(조회 실패·타임아웃·검색 결과 없음·미리 받은 원문 없음·약봉투 안내뿐): LLM이 자기 지식으로 쓴
    주의·부작용은 쓰지 않는다. 약봉투 약국 안내를 옮긴 주의 문장만 남기고, 맨 앞에 공식 정보가 없다는 코드 문장을 둔다.
    약사 확인은 운영 require_check_without_official_reference가 켠다. 먹이는 방법은 약별 요령(흔들기·입 헹구기 등)을 처방 용법·약봉투 글에 있을 때만 남긴다. 보관·처방 숫자는 그대로."""
    from app.services.guide import service

    for card in out.get("medications") or []:
        mid = card.get("medication_id")
        ref = refs.get(mid)
        if service.has_official_reference(ref):
            continue
        is_mismatch = mid in (mismatch or set())
        pharmacy = [m.group(1).strip() for m in _PHARMACY_CAUTION.finditer(ref or "")]
        kept = [s for c in card.get("cautions") or [] for s in _split(c) if _from_pharmacy(s, pharmacy)]
        head = CODE_NAME_MISMATCH_CAUTION if is_mismatch else NO_OFFICIAL_CAUTION
        card["cautions"] = _fit_after([head, no_official_common_safety()], kept, MAX_CAUTIONS)
        card["common_side_effects"] = [x for x in card.get("common_side_effects") or [] if ref and in_text(ref, x)]
        # 졸음 같은 약 성질은 먹이는 방법 칸에 쓰여도 근거가 없다 (이 칸의 졸음 문장은 나중에 주의 칸으로 옮겨진다)
        how = [s for t in card.get("how_to_give") or [] for s in _split(t)]
        how = [s for s in how if not service.DROWSY.search(s) or _from_pharmacy(s, pharmacy)]
        # 약별 사용 요령(흔들기·입 헹구기·코 풀기 등)은 처방 용법·약봉투 글에 있을 때만 (LLM 자체 지식 제한)
        support = f"{(usage or {}).get(mid) or ''} {ref or ''}"
        how = [s for s in how if _how_supported(s, support)]
        card["how_to_give"] = how or [NO_OFFICIAL_HOW]
        # 어떤 약인지: 약봉투 효능 글 → 허가 데이터 약 종류 → 약사 확인 (LLM이 아는 효능은 쓰지 않음, mismatch 제외)
        eff = _PHARMACY_EFFICACY.search(ref or "")
        text = eff.group(1).strip() if eff else ""
        if text and len(text) <= 60:
            card["purpose"] = text
        else:
            med = None if is_mismatch else (meds or {}).get(mid)
            card["purpose"] = (_drug_type_sentence(med) if med else None) or NO_OFFICIAL_PURPOSE


# 효능 문장에서 '예방'과 '치료'를 한데 묶은 말. '이식 거부 반응을 막는 약'처럼 막는 것만 말하는 문장은 건드리지 않는다
# (원문이 '방지·억제'로 적은 효능을 쉽게 쓴 맞는 말이 많다).
_PREVENT_AND_TREAT = (
    (re.compile(r"(?:막|예방하|방지하)(?:고|며|거나)\s*(?=치료)"), ""),
    (re.compile(r"(?:예방|방지)\s*(?:및|과|와|·|,)\s*(?=치료)"), ""),
    (re.compile(r"치료하(?:고|며|거나)\s*(?:막|예방하|방지하)는"), "치료하는"),
    (re.compile(r"치료\s*(?:및|과|와|·|,)\s*(?:예방|방지)(?!\s*접종)"), "치료"),
)
_PREVENTION_IN_SOURCE = re.compile(r"예방|방지|재발|차단|억제|막[는고아기을]")


def _permit_efficacy(med: dict[str, Any] | None) -> str:
    """허가 원문 효능 전체 (LLM 참고자료는 길이 때문에 잘려 있다). 미리 받은 원문이 없으면 ''."""
    if not med:
        return ""
    from app.services.guide import unreviewed_drug_reference as unreviewed

    src = unreviewed.default_prefetched().items.get(str(tn.permit_sections(med).get("_seq") or ""))
    if not src:
        return ""
    return f"{src.doc.efficacy or ''} {src.easy.sections.get('효능', '') if src.easy else ''}".strip()


def _drop_ungrounded_prevention(out: dict[str, Any], norm: dict[int, dict[str, Any]], refs: dict[int, str]) -> None:
    """원문 효능에 예방이 없는데 '막고 치료하는'이라고 쓴 효능에서 예방 주장만 뺀다. 원문 효능을 모르면 그대로 둔다."""
    for card in out.get("medications") or []:
        purpose = card.get("purpose")
        if not isinstance(purpose, str) or not any(p.search(purpose) for p, _ in _PREVENT_AND_TREAT):
            continue
        mid = card.get("medication_id")
        source = _permit_efficacy(norm.get(mid))
        if not source or _PREVENTION_IN_SOURCE.search(f"{source} {_reference_efficacy(refs.get(mid) or '')}"):
            continue
        for pattern, fixed in _PREVENT_AND_TREAT:
            purpose = pattern.sub(fixed, purpose)
        card["purpose"] = purpose


def _reference_efficacy(ref: str) -> str:
    """LLM이 받은 참고자료의 효능 칸 (검수 문서의 효능도 근거로 본다)."""
    found = re.search(
        r"효능:\s*(.*?)(?=\s(?:연령 금기|투여 금기|소아|중단 조건|경고|주의|보관|사용 주의|이상반응)[^:]{0,12}:|$)",
        ref,
        re.S,
    )
    return found.group(1) if found else ""


def _split(text: str) -> list[str]:
    return [s for s in re.split(r"(?<=[.!?])\s+", text or "") if s.strip()]


def fix_llm_answer(
    raw: Any,
    child: dict[str, Any],
    prescription: dict[str, Any],
    medications: list[dict[str, Any]],
    references: dict[int, str],
    guessed_ids: set[int],
) -> Any:
    """LLM 원답 → 고친 답 (같은 모양). medications는 확정 MEDICATION 행(정규화 전), references는 LLM이 받은 참고자료."""
    from app.services.guide import generator, service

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
    # 운영 generate와 같은 나이: 처방일이 없으면(약봉투) 오늘 기준 (PR #152 리뷰: age_months(..., None)이 ValueError)
    months = generator.prepare_child(child, prescription.get("prescription_date"))["age_months"]
    raw_meds = {m["medication_id"]: m for m in medications}
    norm_list = [service.normalize_medication(copy.deepcopy(m)) for m in medications]
    norm = {m["medication_id"]: m for m in norm_list}
    meds_filled = service.fill_missing_ingredients(norm_list, references, guessed_ids)
    from app.services.guide.permit_ingredient_index import is_code_name_mismatch

    mismatch = {k for k, m in raw_meds.items() if is_code_name_mismatch(m)}
    patient = _patient_text(prescription)
    for card in out["medications"]:
        for field in ("how_to_give", "cautions"):
            card[field] = [sg.as_condition(x, patient) if isinstance(x, str) else x for x in card.get(field) or []]
        if isinstance(card.get("pharmacist_check_reason"), str):
            card["pharmacist_check_reason"] = sg.as_condition(card["pharmacist_check_reason"], patient)
    _limit_without_official(
        out, references, {k: str(m.get("usage") or "") for k, m in raw_meds.items()}, mismatch, raw_meds
    )
    _drop_ungrounded_prevention(out, norm, references)
    reviewed = _fix_core(out, norm, months, references)
    _fix_pharmacist_check(out, raw_meds, references, child, meds_filled, months, prescription)
    _fix_taboo(out, child, months, norm, meds_filled, references)
    _fix_side_effects(out, references, norm, reviewed)
    _fix_how_to_give(out, references, norm)
    _drop_other_route(out, norm)
    _fit_reason_before_validation(out, references)
    return out


def _fit_reason_before_validation(out: dict[str, Any], refs: dict[int, str]) -> None:
    """이 답은 바로 뒤 LLMMedication 검증(80자)에서 넘친 글자가 잘린다(generator._shorten, 끝에 '…').
    여러 단계가 이은 이유('허가사항상 18세 이하 금기예요; <LLM 이유>')가 80자를 넘으면 이유를 통째로 넣을 수 있는 만큼만
    두고(코드 이유 먼저, service._join_reasons), 빠진 LLM 이유는 참고자료 근거가 있을 때 주의 칸에 온전히 남긴다.
    예전: 허가 나이 금기(_fix_taboo → apply_reference_age_taboos)가 이유 앞에 붙은 뒤 '…확인해…'로 잘렸다 (H3 독립 평가).
    #197 리뷰의 80자 처리(_keep_grounded_reason·1회 용량 확인)는 그 두 경로만 막았다."""
    from app.services.guide import pharmacist_reasons, service

    for card in out.get("medications", []):
        reason = card.get("pharmacist_check_reason")
        if not isinstance(reason, str) or len(reason) <= service.REASON_MAX:
            continue
        parts = service._reason_parts(reason)
        if len(parts) < 2:
            continue
        fit = service._join_reasons(parts)
        if (
            service.REASON_SEP not in fit
        ):  # 코드 이유 하나만 남으면 혼자 쓸 때의 원래 문장 ('… 먹이지 않는 약이에요. … 확인해 주세요.')
            long = service._long_reason(fit)
            fit = long if len(long) <= service.REASON_MAX else fit
        card["pharmacist_check_reason"] = fit
        ref = refs.get(card.get("medication_id")) or ""
        for part in parts:
            if part in fit or pharmacist_reasons.classify(part).status != pharmacist_reasons.ASK:
                continue
            if _reason_in_reference(part, ref):
                _reason_to_caution(card, part)


# 먹는 약·바르는 약 허가 원문에 섞인 주사 투여 문장('이 약의 근육주사시 … 아나필락시스')을 LLM이 옮겨 쓰면 이 약과 맞지 않는다.
# 주사제가 아닌 약 카드의 주의에서 '근육·정맥·피하 주사할 때/뒤' 꼴의 문장만 뺀다 (같은 칸의 다른 문장은 둔다)
_OTHER_ROUTE = re.compile(r"(?:근육|정맥|피하)\s*(?:내\s*)?주사(?:\s*시|할\s*때|하면|한\s*(?:뒤|후)|\s*뒤|\s*후)")


def _drop_other_route(out: dict[str, Any], norm: dict[int, dict[str, Any]]) -> None:
    for card in out.get("medications", []):
        route = str((norm.get(card["medication_id"]) or {}).get("route") or "내복")
        if "주사" in route:
            continue
        kept = []
        for c in card.get("cautions") or []:
            rest = [s for s in tn.sentences(c) if not _OTHER_ROUTE.search(s)]
            if rest:
                kept.append(c if len(rest) == len(tn.sentences(c)) else tn.join_sentences(rest))
        card["cautions"] = kept


_PERIOD_ITEM = re.compile(
    r"\d+\s*(?:일|주|개월).{0,20}?(?:개선|호전|나아|좋아)"
)  # '복용한지 7일이 지나도 … 개선되지 않는 경우'
FIX_FAILED_CAUTION = (
    "이 약의 금기·주의 정보를 자동으로 확인하지 못했어요. 먹이기 전에 약사에게 주의할 점을 꼭 물어봐 주세요."
)


def _fallback_general_stop(
    mid: Any, code: list[str], medications: list[dict[str, Any]], references: dict[int, str]
) -> str | None:
    """fallback(LLM 답 없음) 미검수 약: 허가 '중단 조건' 단락의 번호 항목(기간 조건 제외)을 원문 낱말 그대로 모아
    final_guards.STOP_SENTENCE 꼴 한 문장으로. 정상 생성에서는 LLM이 이 단락을 옮긴다(이 경로에서만 쓴다).
    이미 멈추기 문장이 있거나, 원문 머리말이 '…경우 … 중지'가 아니거나, 항목이 없으면 None."""
    from app.services.guide import final_guards as fg
    from app.services.guide import service
    from app.services.guide.unreviewed_drug_reference import UNREVIEWED_HEADER

    if UNREVIEWED_HEADER not in (references.get(mid) or "") or any(fg.STOP_ACTION.search(c) for c in code):
        return None
    raw = next((m for m in medications if m.get("medication_id") == mid), None)
    if not raw:
        return None
    med = service.normalize_medication(copy.deepcopy(raw))
    text = str(tn.permit_sections(med).get("stop_signs") or "")
    parts = fg.NUMBERED_ITEM.split(" " + text)
    if len(parts) < 2 or not fg.STOP_HEAD.search(parts[0]):
        return None
    items = []
    for part in parts[1:]:
        t = re.sub(r"^.*?(?:상의할\s*것|소지할\s*것)\s*[.:]*\s*:?\s*", "", part.strip()).strip(" .:")
        t = fg._drop_system_titles(t)
        if (
            not t
            or fg.PERIOD_STOP.search(t)
            or _PERIOD_ITEM.search(t)
            or fg.FREQUENCY.search(t)
            or re.search(r"[.。]\s*\S", t)
        ):
            continue  # 기간 조건(final_guards.period_stop이 따로)·빈도 설명·여러 문장은 쓰지 않는다
        t = re.sub(r"\s*(?:이|가)?\s*(?:나타나는|생기는|있는)\s*경우$", "", t)
        if len(", ".join([*items, t])) > 120:
            break
        items.append(t)
    if not items:
        return None
    cond = ", ".join(items)
    oral = (med.get("route") or "내복") in ("내복", "경구")
    return fg.STOP_SENTENCE.format(
        cond=f"{cond}{tn._josa(cond.rstrip(') '), '이', '가')} 나타나는 경우", verb="먹이기를" if oral else "사용을"
    )


def fallback_safety_cautions(
    guide: dict[str, Any],
    child: dict[str, Any],
    prescription: dict[str, Any],
    medications: list[dict[str, Any]],
    references: dict[int, str],
    guessed_ids: set[int],
) -> dict[str, Any]:
    """fallback 가이드(LLM 답 없음)의 약 카드에 코드가 확정하는 안전 문장을 붙인다.

    LLM 답이 없으면 fix_llm_answer가 넣는 검수 문서 금기·중단 문장, 허가 원문 금기, 중대 반응 중단 문장이
    붙지 않았다(주의 칸이 약봉투 주의만 남음). 빈 답을 같은 보정에 넣어 나온 주의·흔한 부작용 칸만 가져온다.
    약사 확인(fallback은 모두 켜짐)·먹이는 방법·보관은 그대로 둔다. 보정이 실패하면 가이드를 바꾸지 않는다.
    """
    if (guide.get("verification") or {}).get("status") != "fallback" and guide.get("status") != "fallback":
        return guide
    cards = guide.get("medications") or []
    skeleton = {
        "summary": "",
        "medications": [
            {
                "medication_id": c["medication_id"],
                "purpose": "",
                "how_to_give": list(c.get("how_to_give") or []) or ["처방대로"],
                "cautions": [],
                "common_side_effects": [],
                "storage": None,
                "pharmacist_check_needed": True,
                "pharmacist_check_reason": None,
            }
            for c in cards
        ],
        "home_care_picks": [],
    }
    by_id: dict[Any, dict[str, Any]] = {}
    try:
        fixed = fix_llm_answer(skeleton, child, prescription, medications, references, guessed_ids)
        by_id = {m["medication_id"]: m for m in fixed.get("medications") or []}
    except Exception:  # noqa: BLE001 — 한 약 때문에 전체가 실패하면 약마다 따로 해 본다
        logger.warning("fallback 안전 문장 보정이 실패해 약마다 다시 시도해요", exc_info=True)
        for one in skeleton["medications"]:
            mid = one["medication_id"]
            try:
                f = fix_llm_answer(
                    {**skeleton, "medications": [one]},
                    child,
                    prescription,
                    [m for m in medications if m.get("medication_id") == mid],
                    {mid: references[mid]} if mid in references else {},
                    guessed_ids & {mid},
                )
                by_id.update({m["medication_id"]: m for m in f.get("medications") or []})
            except Exception:  # noqa: BLE001 — 이 약은 안전 정보 확인 실패 문장만(약사 확인은 이미 켜짐)
                logger.warning("fallback 안전 문장 보정 실패: 약 %s", mid, exc_info=True)
    out = copy.deepcopy(guide)
    for card in out.get("medications") or []:
        f = by_id.get(card["medication_id"])
        if not f:
            # 보정이 실패한 약: 금기·중단 문장을 확인하지 못했다는 것을 주의 칸 맨 앞에 알린다 (빈 주의 칸이 '주의 없음'으로 읽히지 않게)
            card["cautions"] = _fit_after([FIX_FAILED_CAUTION], list(card.get("cautions") or []), MAX_CAUTIONS)
            continue
        code = [s for s in f.get("cautions") or [] if s]
        stop = _fallback_general_stop(card["medication_id"], code, medications, references)
        if stop:
            code = _fit_after(code[:1], [stop, *code[1:]], MAX_CAUTIONS)
        if code:
            # 코드 안전 문장을 앞에, 약봉투 주의(이미 있던 문장)를 뒤에. 4칸을 넘으면 이어 붙인다(빠뜨리지 않음)
            card["cautions"] = _fit_after(code, [s for s in card.get("cautions") or [] if s not in code], MAX_CAUTIONS)
        if f.get("common_side_effects") and not card.get("common_side_effects"):
            card["common_side_effects"] = list(f["common_side_effects"])
    return out


# 약사 확인 이유의 일반 낱말 (이것만 남으면 구체적인 근거가 없는 일반 질문)
_REASON_GENERIC = re.compile(
    r"^(?:약사|의사|확인|알려|물어|여쭤|상의|먹이|먹여|먹을|먹는|복용|사용|쓰기|써도|쓰는|바르|넣는|경우|있다면|있으면|있었다면|"
    r"아이|이\s*약|약이|약을|약은|전에|지금|어떻게|할지|맞는지|괜찮|되는지|되나요|해도|필요|경험|정보|내용|주세요|해요|"
    r"안전|유효|확립|소아|어린이|유아|영아|청소년|나이|연령|\d+세|\d+개월|만\s*\d+)"
)


# 문법 낱말과 넓은 말: 참고자료에 그대로 없어도 새로운 의학 정보가 아니다 ('확립되지 않은', '아스파탐 여부와', '유전 질환')
_REASON_FUNCTION = re.compile(
    r"^(?:않|있|없|맞|약(?:인|에|의|과|도)|하니|하고|대한|대해|여부|함께|같은|같이|이유|처방|때문|또는|그리고|혹시|관련|문제|먹기|먹어|먹었|"
    r"(?:질환|장애|증상)(?:이나|이|가|을|를|은|는)?$)"
)
_REASON_JOSA = re.compile(
    r"(?:이나|거나|이라|이며|으로|에서|에게|부터|까지|하고|이|가|은|는|을|를|의|과|와|도|로|나|에|인|중)$"
)
# 병·상태 이름으로 끝나는 낱말. 앞 두 글자만 보면 '고혈압'과 '고혈당', '간질환'과 '간질'이 같아져 이름 전체를 본다
_DISEASE_END = re.compile(
    r"(?:증|병|염|암|장애|질환|부전|궤양|천식|녹내장|종양|출혈|경련|발작|불내성|결핍|알레르기|과민|중독|마비|폐색|저하|항진|"
    r"손상|비대|감염)$"
)


def _organ_flat(text: str) -> str:
    """공백을 빼고, 허가 문서가 줄여 쓴 장기 이름을 편다: '심기능 장애'·'신장애' → '심장기능장애'·'신장장애'."""
    return re.sub(r"(심|간|신)장?(?=기능|질환|장애|부전)", r"\1장", re.sub(r"\s+", "", text))


def _unsupported_words(reason: str, ref: str) -> list[str]:
    """LLM 이유의 내용어 중 참고자료에 없는 것. 병 이름은 낱말 전체, 그 밖은 앞 두 글자로 본다 (활용·조사 차이)."""
    flat = _organ_flat(ref)
    out = []
    for w in re.findall(r"[가-힣A-Za-z0-9]{2,}", reason):
        if _REASON_GENERIC.match(w) or _REASON_FUNCTION.match(w):
            continue
        stem = _REASON_JOSA.sub("", w) if len(w) > 2 else w
        if (_organ_flat(stem) if _DISEASE_END.search(stem) else w[:2]) not in flat:
            out.append(w)
    return out


def _unsupported_diseases(reason: str, ref: str) -> list[str]:
    """LLM 이유에 든 병·상태 이름 중 참고자료에 없는 것."""
    flat = _organ_flat(ref)
    known = [m.group(0) for m in PATIENT_DZ_WORDS.finditer(reason) if _organ_flat(m.group(0)) not in flat]
    return known + [w for w in _unsupported_words(reason, ref) if _DISEASE_END.search(_REASON_JOSA.sub("", w))]


def _reason_in_reference(reason: str, ref: str) -> bool:
    """LLM 약사 확인 이유가 그 약 참고자료의 구체적인 내용인가.

    ① 일반 낱말을 뺀 내용어가 1개 이상 있고 ② 내용어의 3분의 2 이상이 참고자료 한 문장에 있으며(sg.grounded)
    ③ 문법 낱말이 아닌 내용어는 하나도 빠짐없이 참고자료에 있고 ④ 병이 '없으면'이라고 뜻을 뒤집지 않았다.
    ②만 보면 '갈락토오스 불내성, 유당분해효소 결핍증, 뇌전증이 있는지'처럼 근거 있는 낱말 사이에 낀 근거 없는 병 이름이 통과한다 (#197 리뷰)."""
    words = [w for w in re.findall(r"[가-힣A-Za-z0-9]{2,}", reason) if not _REASON_GENERIC.match(w)]
    return (
        bool(words)
        and sg.grounded(reason, ref)
        and not _unsupported_words(reason, ref)
        and not _unsupported_diseases(reason, ref)  # '고혈압'처럼 끝말로 알 수 없는 병 이름 (PATIENT_DZ_WORDS)
        and not _flips_condition(reason, ref)
    )


# '불내성이 없으면'·'불내성이 없는 아이'. 확인을 권하는 '없는지'는 뜻을 뒤집은 말이 아니다
_WITHOUT = re.compile(
    r"([가-힣]{2,}?)(?:이|가|은|는)?\s*(?:없(?:으면|다면|을\s*때|으니|어서|으므로|는(?!지))|아니(?:면|라면|므로|니))"
)


def _flips_condition(reason: str, ref: str) -> bool:
    """참고자료가 병·상태가 있을 때를 말하는데 LLM 이유는 그 병이 '없으면'이라고 하는가 (낱말은 같아 근거 비교를 통과한다)."""
    flat = _ns(ref)
    return any(
        _DISEASE_END.search(m[1])
        and not m[1].endswith("적응증")  # '소아 적응증이 없는 약'은 병이 없다는 말이 아니다
        and not re.search(re.escape(m[1]) + r"(?:이|가|은|는)?(?:없|아닌|아니)", flat)
        for m in _WITHOUT.finditer(reason)
    )
