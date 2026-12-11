"""LLM 답(약 카드 칸)을 운영 후처리 전에 코드로 고친다. service.generate_guide가 call_llm을 감싸 부른다.

순서 (근거: docs/experiments/복약가이드_안전보정_통합검증_2026-12-10.md '기능별 실험 근거' S2·S4·S5, 전문가 검토 전):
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
import os
import re
from array import array
from functools import lru_cache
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
    r"(?:효능|연령 금기\(DUR\)|투여 금기|소아|중단 조건|경고|주의\(e약은요\)|보관|흔한 부작용|이상반응):"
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
        cau = _reserve_slots(cp["cautions"], d, card, months)
        if cp["rare_note"]:  # 4칸이 차 있어도 버리지 않고 끝 문장에 이어 붙인다 (예전에는 '드물게' 안내가 사라졌다)
            cau = _fit_after(cau, [cp["rare_note"]], MAX_CAUTIONS)
        card["cautions"] = cau
        card["common_side_effects"] = cp["common_side_effects"]
        fixed.add(card["medication_id"])
    return fixed


# ---------------------------------------------------------------- 2) 약사 확인 조건
DUPLICATE_WORDS = re.compile(r"같은\s*성분|성분이\s*같|중복|겹치")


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


def _demote_to_caution(card: dict[str, Any], llm_reason: str, ref: str) -> None:
    """약사 확인에서 뺀 LLM 이유가 참고자료 근거가 있는 주제(성장·철분 간격 등)인데 주의 칸에 없으면 주의 칸 끝에 남긴다."""
    if not llm_reason:
        return
    cau = card.get("cautions") or []
    joined = " ".join(cau)
    for r, t in DEMOTE_TOPICS:
        if r.search(llm_reason) and t.search(ref) and not r.search(joined):
            card["cautions"] = _fit_after(cau, [llm_reason], MAX_CAUTIONS)
            return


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
                and not (
                    med.get("max_daily_count") and (med.get("min_interval_h") or interval_hours(med.get("usage")))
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
        if _grounded_llm_reason(llm_reason, ref, patient, med, others, other_refs, months):
            conds.insert(0, (True, llm_reason))
        hit = [(c, r) for c, r in conds if c]
        card["pharmacist_check_needed"] = bool(hit)
        card["pharmacist_check_reason"] = next((r for _, r in hit if r), None) if hit else None
        if llm_reason and card["pharmacist_check_reason"] != llm_reason:
            _demote_to_caution(card, llm_reason, ref)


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
        keep = [x for c in keep if (x := _drop_storage_only(c))]
        full = tn.full_contraindication(med)
        p = tn.plan(keep, f"투여 금기: {full}" if full else ref, months, allergies, med.get("dosage_form") or "", oral)
        rows = [r for r in p["items"] if r["class"] == "unknown"]
        if not rows:
            card["cautions"] = keep
            continue
        keep = [x for c in keep if (x := _drop_restated_taboo(c, [r["keys"] for r in rows]))]
        chunks = tn.render_chunks([r["condition"] for r in rows], oral, min(TABOO_SLOTS, room))
        card["cautions"] = _fit_after(chunks, keep, room)


TABOO_SLOTS = 2  # 긴 금기 문장을 나누는 칸 수 (LLM 문장 수와 상관없이 같게)
STORAGE_ONLY = re.compile(r"보관|손이?\s*닿지\s*않는\s*곳")
# 보관 문장이라도 사용 기한·폐기·금지 같은 다른 안내가 있으면 남긴다 ('개봉 후 4주가 지나면 사용하지 말고 …보관')
NOT_ONLY_STORAGE = re.compile(r"개봉|지나면|기한|버리|버려|폐기|하지\s*말|지\s*마|않아요|멈추|중단|진료|상담")


def _drop_storage_only(caution: str) -> str:
    """보관 이야기만 하는 문장을 뺀 나머지 (보관 칸 몫). 문장 단위로 본다."""
    return " ".join(s for s in tn.sentences(caution) if not (STORAGE_ONLY.search(s) and not NOT_ONLY_STORAGE.search(s)))


def _drop_restated_taboo(caution: str, keys: list[list[str]]) -> str:
    """금기 항목을 다시 말하기만 하는 문장(금기 꼴, 멈춤 조건 아님, 한 항목의 낱말을 모두 포함)을 뺀 나머지."""
    allergy = [k for k in keys if k and k[0] == ["과민", "알레르기"]]
    other = [k for k in keys if not (k and k[0] == ["과민", "알레르기"])]

    def restated(s: str) -> bool:
        if any(tn.covered([s], k) for k in other):
            return True  # 기존 동작 그대로
        if not any(tn.covered([s], k) for k in allergy):
            return False
        # 알레르기 금기로만 맞은 문장이 '…이 있거나 …'로 다른 조건을 묶고 있으면, 묶인 조건도 알레르기일 때만 뺀다
        # (예: '위궤양이 있거나 이 약에 과민반응이 있었으면' — 위궤양이 코드 문장에 없을 수 있음)
        return all(re.search(r"과민|알레르기", p) for p in s.split("거나"))

    return " ".join(s for s in tn.sentences(caution) if not restated(s))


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


PCT_AFTER = re.compile(r"\s*\(\s*(\d+(?:\.\d+)?)\s*%\s*\)")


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
    return "rare" if float(m.group(1)) < 1 else "common"


def side_effect_frequency(ref: str, item: str) -> str:
    """참고자료에서 증상 언급마다 가장 가까운 앞 빈도 낱말 → rare_only / common / unknown / not_found."""
    pos = _mentions(ref, item)
    if not pos:
        return "not_found"
    cats = {_pct_at(ref, p, item) or _freq_at(ref, p) for p in pos}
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


def _fix_side_effects(
    out: dict[str, Any], refs: dict[int, str], norm: dict[int, dict[str, Any]], reviewed: set[int]
) -> None:
    for card in out.get("medications", []):
        mid = card["medication_id"]
        ref = refs.get(mid) or ""
        _keep_serious_as_stop(card, norm.get(mid), ref)
        se = [x for x in card.get("common_side_effects") or [] if not SERIOUS_SE.search(x)]
        rare = [x for x in se if side_effect_frequency(ref, x) == "rare_only"]
        se = [x for x in se if x not in rare]
        if mid not in reviewed:
            if rare and not any(RARE_NOTE.split(":")[0] in c for c in card.get("cautions") or []):
                # 드문 빈도(드물게·1% 미만)로만 적힌 증상은 지우지 않고 '드물게' 문장으로 옮긴다 (검수 문서와 같은 처리)
                card["cautions"] = _fit_after(card.get("cautions") or [], _notes(RARE_NOTE, rare, 1), MAX_CAUTIONS)
            full = _permit_text(norm.get(mid))
            if full:  # 허가 원문이 없으면 대조할 수 없으니 그대로 둔다
                grounded = [x for x in se if in_text(full, x) or in_text(ref, x)]
                common = [
                    x for x in grounded if "common" in (side_effect_frequency(ref, x), side_effect_frequency(full, x))
                ]
                unknown = [x for x in grounded if x not in common]
                se = common
                notes = _notes(UNKNOWN_FREQ_NOTE, unknown) if unknown else []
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
    reviewed = _fix_core(out, norm, months, references)
    _fix_pharmacist_check(out, raw_meds, references, child, meds_filled, months, prescription)
    _fix_taboo(out, child, months, norm, meds_filled, references)
    _fix_side_effects(out, references, norm, reviewed)
    _fix_how_to_give(out, references, norm)
    return out
