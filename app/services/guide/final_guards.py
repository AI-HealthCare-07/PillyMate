"""최종 가이드 끝 규칙 (service.generate_guide 맨 끝, LLM 입력과 무관). 특정 약 이름은 쓰지 않는다.

skip_guard  정해진 시간에 먹는 약(as_needed 아님)의 복용법·주의 문장에서 '먹이지 않아도 / 그만 먹여도 / 건너뛰어도 …'가 든 문장을 뺀다
            (보호자가 '빼먹어도 된다'로 읽을 수 있음. 필요할 때 먹는 약의 '열이 없으면 먹이지 않아도 돼요'는 그대로).
            바로 뒤가 부정인 문장('마음대로 끊어도 되는 약이 아니에요', '건너뛰어도 안 돼요')은 끊지 말라는 안내라 남긴다.
warn_slot   LLM이 받은 참고자료에 '자살'(허가 경고: 기분·행동 변화)이 있는데 주의 칸에 기분·행동·우울·자살 낱말이 없으면 고정 문장 1개.
stop_slot   (제안 38) 식약처 원문 경로 약의 허가 '중단 조건'에 쇼크·아나필락시스·호흡곤란 같은 중대한 반응 항목이 있는데
            주의 칸에 그 증상과 '멈추기' 문장이 없으면, 허가 항목(조건 부분)을 넣은 중단 문장을 맨 앞에 넣는다.
            그 증상이 '흔한 부작용'에 들어가 있으면 거기서 뺀다(중단해야 하는 반응이지 흔한 부작용이 아님).
dup_merge   같은 카드 주의 칸에서 한 문장이 다른 문장 안에 통째로 들어 있으면(띄어쓰기·문장부호 무시) 짧은 쪽을 뺀다.

WARN_SUICIDE·STOP_SENTENCE는 허가 원문을 그대로 인용한 문장이 아니라 코드로 만든 보호자용 문장이며, 약사·의사 검토 전이다.
STOP_SENTENCE에서 원문은 조건 부분({cond})뿐이고 '바로 … 멈추고 의사나 약사와 상의해 주세요'는 코드가 붙인다.
쇼크·아나필락시스·심한 호흡곤란에 응급 진료(119·응급실) 안내를 쓸지는 멘토(약사·의사) 검토 대상으로 남긴다 — 지금 문구는 확정이 아니다.
근거: docs/experiments/복약가이드_안전보정_통합검증_2026-12-10.md '기능별 실험 근거' (S9·38).
stop_slot은 실험 결과를 보고 만든 규칙이라 독립 검증 전이다.
"""

from __future__ import annotations

import re
from typing import Any

from app.services.guide import taboo_notice as tn
from app.services.guide.unreviewed_summary import SERIOUS_REACTION

SKIP = re.compile(r"먹이지\s*않아도|그만\s*먹여도|안\s*먹여도|건너뛰어도|빼먹어도|끊어도")
# 바로 뒤가 부정이면 '끊지 말라'는 안전 안내라 남긴다: '끊어도 되는 약이 아니에요', '그만 먹여도 되는 게 아니에요', '건너뛰어도 안 돼요'
SKIP_NEGATED = re.compile(
    r"\s*(?:(?:되는|된다는|괜찮은)\s*(?:약|게|것|건)\s*(?:이|가)?\s*아니|안\s*[돼됩된되]|되지\s*않)"
)
MOOD = re.compile(r"기분|행동|우울|자살|자해")
# 코드로 만든 문장(허가 원문 인용 아님), 약사·의사 검토 전
WARN_SUICIDE = (
    "기분이나 행동이 평소와 달라지면(우울해하거나 불안해함, 자해·자살에 관한 말 등) 바로 의사에게 알려 주세요."
)
STOP_ACTION = re.compile(r"중단|멈추|멈춰|그만|중지|(먹이지|쓰지|바르지|넣지|사용하지)\s*(말고|마세요)")
# 원문은 {cond}(허가 중단 조건)뿐, 나머지는 코드 문장. 약사·의사 검토 전. 응급 진료 안내 여부는 멘토 검토 대상
STOP_SENTENCE = "{cond}에는 바로 {verb} 멈추고 의사나 약사와 상의해 주세요."
NUMBERED_ITEM = re.compile(r"(?:^|\s)(?:\d{1,2}\)|\(\d{1,2}\)|[①-⑳])\s")
MAX_CAUTIONS = 4


def _n(s: str) -> str:
    return re.sub(r"[\W_]", "", s or "")


def _sentences(text: str) -> list[str]:
    return [s for s in re.split(r"(?<=[.!?])\s+", text or "") if s.strip()]


def _skip_advice(sentence: str) -> bool:
    """'먹이지 않아도 돼요'처럼 빼먹어도 된다는 문장이면 True. 바로 뒤가 부정('…되는 약이 아니에요', '…안 돼요')이면 False."""
    return any(not SKIP_NEGATED.match(sentence, m.end()) for m in SKIP.finditer(sentence))


def skip_guard(guide: dict[str, Any], meds: dict[int, dict[str, Any]]) -> None:
    for c in guide.get("medications") or []:
        if (meds.get(c.get("medication_id")) or {}).get("as_needed"):
            continue
        for fld in ("how_to_give", "cautions"):
            items, out = c.get(fld) or [], []
            for it in items:
                keep = [s for s in _sentences(it) if not _skip_advice(s)]
                if keep:
                    out.append(" ".join(keep))
            if out != items:
                c[fld] = out


def warn_slot(guide: dict[str, Any], refs: dict[int, str]) -> None:
    for c in guide.get("medications") or []:
        if "자살" not in (refs.get(c.get("medication_id")) or ""):
            continue
        cau = c.get("cautions") or []
        if not any(MOOD.search(x) for x in cau):
            c["cautions"] = cau + [WARN_SUICIDE]


STOP_CONDITION = re.compile(r"(?:나타나는|생기는|보이는|일어나는|있는)\s*경우$")
FREQUENCY = re.compile(r"드물게|흔하게|빈도|나타날\s*수\s*있")
SHOCK = re.compile(r"쇼크|쇽|아나필락시스|아나필락시")


STOP_HEAD = re.compile(r"(?:경우|때)[^:]{0,40}?(?:중지|중단)")  # '다음과 같은 경우 … 복용을 즉각 중지하고 …' 머리말
NOT_CONDITION = re.compile(
    r"보고되었|보고된|있으므로|하므로|투여|관찰"
)  # 보고·설명·의료진 지시 문장은 보호자 조건이 아님


def serious_stop_item(stop_text: str) -> str | None:
    """허가 '중단 조건' 글 → 중대한 반응 조건 하나(번호·머리말 뺀 원문, '…경우'로 끝남). 빈도 설명 문장은 쓰지 않는다. 없으면 None.

    ① '…나타나는 경우'로 끝나는 항목 ② 머리말이 '다음 경우 … 중지'인 번호 목록의 항목('8) 쇼크, 아나필락시스모양 반응')은
    '경우'가 없어도 중단 조건이므로 '…이(가) 나타나는 경우'로 붙인다 (통합 검증 뒤 범위 확장: 허가 원문 194건 중 1건 → 66건)."""
    parts = NUMBERED_ITEM.split(" " + (stop_text or ""))
    head = parts[0] if parts else ""
    for k, part in enumerate(parts):
        t = re.sub(r"^.*?(?:상의할\s*것|소지할\s*것)\s*[.:]*\s*:?\s*", "", part.strip()).strip(" .:")
        wrapped = re.fullmatch(r"[^()]{1,20}\(([^()]*경우)\)", t)  # '쇼크(청색증, … 나타나는 경우)' → 괄호 속 조건
        if wrapped:
            t = wrapped.group(1).strip()
        if not t or not SERIOUS_REACTION.search(t) or FREQUENCY.search(t) or len(t) > 160:
            continue
        if STOP_CONDITION.search(t):
            return t
        if k > 0 and STOP_HEAD.search(head) and not re.search(r"[.。]\s*\S", t) and not NOT_CONDITION.search(t):
            t = re.sub(r"^([^:：]{1,12}?)\s*[:：]\s*(.+)$", r"\1(\2)", t)  # '과민증 : 쇽, …' → '과민증(쇽, …)'
            return f"{t}{tn._josa(t.rstrip(') '), '이', '가')} 나타나는 경우"
    return None


def _symptoms(item: str) -> list[str]:
    """'청색증, 호흡곤란, 흉부불쾌감, 혈압저하 등의 쇼크 현상이 나타나는 경우' → ['청색증', '호흡곤란', '흉부불쾌감', '혈압저하']"""
    head = re.split(r"\s*등(?:의|이)?\s", item)[0]
    return [w.strip() for w in re.split(r"[,，·]", head) if 2 <= len(w.strip()) <= 12]


def _covered(cautions: list[str], item: str) -> bool:
    """주의 칸에 이미 그 중대 반응의 중단 문장이 있나: 멈추기 문장에 쇼크·아나필락시스 낱말, 또는 항목 증상 2개 이상."""
    shock = SHOCK.findall(item)
    syms = _symptoms(item)
    for x in cautions:
        for s in _sentences(x):
            if not STOP_ACTION.search(s):
                continue
            if (shock and SHOCK.search(s)) or sum(w in s for w in syms) >= 2:
                return True
    return False


def stop_slot(guide: dict[str, Any], refs: dict[int, str], meds: dict[int, dict[str, Any]]) -> None:
    from app.services.guide.unreviewed_drug_reference import UNREVIEWED_HEADER

    for c in guide.get("medications") or []:
        mid = c.get("medication_id")
        med = meds.get(mid) or {}
        if UNREVIEWED_HEADER not in (refs.get(mid) or ""):
            continue  # 검수 문서 약은 검수자 문장(llm_answer_fixes 핵심 문장 고정)으로 중단 조건이 들어감
        item = serious_stop_item(tn.permit_sections(med).get("stop_signs") or "")
        if not item:
            continue
        cau = c.get("cautions") or []
        if _covered(cau, item):
            continue
        oral = (med.get("route") or "내복") in ("내복", "경구")
        sent = STOP_SENTENCE.format(cond=item, verb="먹이기를" if oral else "사용을")
        c["cautions"] = tn.fit(list(cau), sent, MAX_CAUTIONS)[0]
        syms = {_n(w) for w in _symptoms(item)}
        se = c.get("common_side_effects") or []
        kept = [x for x in se if _n(x) not in syms]
        if kept != se:
            c["common_side_effects"] = kept


def dup_merge(guide: dict[str, Any]) -> None:
    for c in guide.get("medications") or []:
        cau = c.get("cautions") or []
        ks = [_n(x) for x in cau]
        drop: set[int] = set()
        for i in range(len(cau)):
            for j in range(len(cau)):
                if i == j or i in drop or j in drop or not ks[i] or not ks[j]:
                    continue
                if (ks[i] == ks[j] and i > j) or (ks[i] != ks[j] and ks[i] in ks[j]):
                    drop.add(i)
        if drop:
            c["cautions"] = [x for i, x in enumerate(cau) if i not in drop]


def apply_final_guards(
    guide: dict[str, Any], medications: list[dict[str, Any]], references: dict[int, str]
) -> dict[str, Any]:
    """medications: 정규화한 약 (as_needed·route·허가 품목 찾기용). references: LLM이 받은 참고자료."""
    if not isinstance(guide, dict):
        return guide
    meds = {m.get("medication_id"): m for m in medications}
    skip_guard(guide, meds)
    warn_slot(guide, references)
    stop_slot(guide, references, meds)
    dup_merge(guide)
    return guide
