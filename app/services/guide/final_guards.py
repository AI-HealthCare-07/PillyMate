"""최종 가이드 끝 규칙 (service.generate_guide 맨 끝, LLM 입력과 무관). 특정 약 이름은 쓰지 않는다.

skip_guard  정해진 시간에 먹는 약(as_needed 아님)의 복용법·주의 문장에서 '먹이지 않아도 / 그만 먹여도 / 건너뛰어도 …'로
            빼먹어도·끊어도 된다고 하는 문장을 뺀다 (필요할 때 먹는 약의 '열이 없으면 먹이지 않아도 돼요'는 그대로).
            바로 뒤가 부정인 문장('마음대로 끊어도 되는 약이 아니에요', '건너뛰어도 안 돼요')과, 허락하는 말 없이 금지로 끝나는
            문장('빼먹어도 다음 번에 두 배로 먹이지 마세요', '끊어도 괜찮지 않아요')은 남긴다.
            '두 배로 먹여요·먹여도 돼요'(한 번에 두 번 분량)는 모든 약에서 뺀다. 먹이는 방법 칸이 비면 확인된 처방 숫자 문장,
            없으면 숫자 없는 HOW_FALLBACK (빼낸 문장은 되살리지 않음).
warn_slot   LLM이 받은 참고자료에 '자살'(허가 경고: 기분·행동 변화)이 있는데 주의 칸에 자살·자해 안내가 없으면 고정 문장 1개를
            tn.fit으로 맨 앞에 (4칸을 넘으면 끝 문장을 이어 붙임, 버리지 않음).
stop_slot   (제안 38) 식약처 원문 경로 약의 허가 '중단 조건'에 쇼크·아나필락시스·호흡곤란 같은 중대한 반응 항목이 있는데
            주의 칸에 그 증상과 '멈추기' 문장이 없으면, 허가 항목(조건 부분)을 넣은 중단 문장을 맨 앞에 넣는다.
            '면역계 : …'·'피부 및 피하조직 : …' 같은 몸 부위 분류 제목은 빼고 증상만 쓴다.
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
# '좋아지면 … 중단해도 괜찮아요'처럼 나아졌다고 그만 먹이는 말 (앞에 나아짐 낱말이 있을 때만: 허가 중단 조건 '…면 중단하고'와 구분)
STOP_EARLY = re.compile(r"중단해도|멈춰도|그만둬도|복용하지\s*않아도|먹지\s*않아도")
BETTER = re.compile(r"좋아지|좋아졌|좋아져|나아지|나아졌|나아져|내리|내렸|호전|사라지|없어지|괜찮아지")
# 용량이 두 배라는 말만: '두 배', '두 번 분량', '한 번에 두 번'. '한 번에 두 알씩 먹여요'(정해진 1회 용량)는 아님 (PR #152 추가 리뷰 2번)
DOUBLE = re.compile(r"두\s*배|2\s*배|두\s*번\s*(?:분량|치|분)|(?:한꺼번에|한\s*번에)\s*두\s*(?:번|배|회|차례)")
# 바로 뒤가 부정이면 '끊지 말라'는 안전 안내라 남긴다: '끊어도 되는 약이 아니에요', '그만 먹여도 되는 게 아니에요', '건너뛰어도 안 돼요'
SKIP_NEGATED = re.compile(
    r"\s*(?:(?:되는|된다는|괜찮은)\s*(?:약|게|것|건)\s*(?:이|가)?\s*아니|안\s*[돼됩된되]|되지\s*않)"
)
# 허락하는 말('돼요·괜찮아요·상관없어요'). '안 돼요'·'괜찮지 않아요'는 허락이 아님
PERMIT = re.compile(
    r"(?<!안)(?<!안\s)(?:돼|됩니다|된다|됨|되(?!는|지\s*않|기|면)|괜찮(?!\s*지\s*않)|상관\s*(?:이\s*)?없|문제\s*(?:는|가)?\s*없|무방"
    r"|영향\s*(?:은|이)?\s*없|걱정\s*(?:하지\s*마|하지\s*않|않|없|안\s*하)|염려\s*(?:하지\s*마|하지\s*않|않|없))"
)
# 그 절 안의 '행동을 막는' 말만 ('…두 배로 먹이지 마세요', '…먹지 말고 …', '…끊어도 괜찮지 않아요', '…되는 약이 아니에요').
# '큰 문제는 아니에요'·'효과가 달라지지 않아요' 같은 일반 부정은 금지가 아니다 (PR #152 추가 리뷰 3번)
PROHIBIT_AFTER = re.compile(
    r"지\s*(?:마|말)|(?:먹이|먹|드시|복용하|사용하|쓰|바르|넣|뿌리|주|끊|거르|빼먹)\s*지\s*않|안\s*[돼되됩]|괜찮지\s*않"
    r"|좋지\s*않|금지|말\s*것|(?:되는|된다는|괜찮은)\s*(?:약|게|것|건)\s*(?:이|가)?\s*아니"
)
# 절 끝: 쉼표·세미콜론, '…먹이고 '·'…하며 ' 뒤
CLAUSE_END = re.compile(r"[,;]|(?<=[고며])\s")
# 일반 '행동'·'기분' 낱말만으로는 이 경고가 있다고 보지 않음 (PR #152 추가 리뷰)
SUICIDE_COVERED = re.compile(r"자살|자해")
# 코드로 만든 문장(허가 원문 인용 아님), 약사·의사 검토 전
WARN_SUICIDE = (
    "기분이나 행동이 평소와 달라지면(우울해하거나 불안해함, 자해·자살에 관한 말 등) 바로 의사에게 알려 주세요."
)
STOP_ACTION = re.compile(r"중단|멈추|멈춰|그만|중지|(먹이지|쓰지|바르지|넣지|사용하지)\s*(말고|마세요)")
# 원문은 {cond}(허가 중단 조건)뿐, 나머지는 코드 문장. 약사·의사 검토 전. 응급 진료 안내 여부는 멘토 검토 대상
STOP_SENTENCE = "{cond}에는 바로 {verb} 멈추고 의사나 약사와 상의해 주세요."
NUMBERED_ITEM = re.compile(r"(?:^|\s)(?:\d{1,2}\)|\(\d{1,2}\)|[①-⑳])\s")
MAX_CAUTIONS = 4
# 위험 문장을 빼서 먹이는 방법 칸이 비고 처방 숫자도 없을 때 (코드 문장, 숫자·시간 없음, 약사·의사 검토 전)
HOW_FALLBACK = "약 봉투나 처방전에 적힌 대로 {verb} 주세요. 횟수나 시간이 헷갈리면 약사에게 확인해 주세요."
# 허가 중단 조건의 몸 부위 분류 제목('1) 면역계 : 혈관부종, …', '피부 및 피하조직: …') — 증상이 아님
BODY_SYSTEM = (
    r"(?:[가-힣]{1,6}계(?:통)?|피부(?:\s*및\s*(?:피하\s*조직|부속기))?|전신|정신(?:\s*신경)?|대사\s*및\s*영양"
    r"|혈액\s*및\s*림프계?|간담도계?|근골격계?|신장\s*및\s*비뇨기계?|눈|귀(?:\s*및\s*미로)?)(?:\s*(?:장애|질환|이상))?"
)
SYSTEM_TITLE = re.compile(r"(?:^|(?<=[,;]))\s*" + BODY_SYSTEM + r"\s*[:：]\s*")
SYSTEM_PAREN = re.compile(r"^\s*" + BODY_SYSTEM + r"\s*\(([^()]+)\)\s*$")


def _n(s: str) -> str:
    return re.sub(r"[\W_]", "", s or "")


def _sentences(text: str) -> list[str]:
    return [s for s in re.split(r"(?<=[.!?])\s+", text or "") if s.strip()]


def _allowed(sentence: str, pos: int) -> bool:
    """pos 뒤 그 절이 '해도 된다'는 뜻인가: 허락하는 말이 있으면 True, 허락도 금지·부정도 없으면 True(지우는 쪽).
    '두 배로 먹이고, 다른 약은 먹이지 마세요'처럼 다른 절의 금지는 보지 않는다."""
    end = CLAUSE_END.search(sentence, pos)
    clause = sentence[pos : end.end() if end else len(sentence)]
    return bool(PERMIT.search(clause)) or not PROHIBIT_AFTER.search(clause)


def _skip_advice(sentence: str) -> bool:
    """'먹이지 않아도 돼요'처럼 빼먹어도·끊어도 된다는 문장이면 True.
    바로 뒤가 부정('…되는 약이 아니에요', '…안 돼요')이거나, '빼먹어도 … 두 배로 먹이지 마세요'처럼
    허락하는 말 없이 금지로 끝나면 False (PR #152 추가 리뷰: 문장 앞부분만 보고 지우지 않음)."""
    hits = list(SKIP.finditer(sentence))
    hits += [m for m in STOP_EARLY.finditer(sentence) if BETTER.search(sentence, 0, m.start())]
    return any(not SKIP_NEGATED.match(sentence, m.end()) and _allowed(sentence, m.end()) for m in hits)


def _double_advice(sentence: str) -> bool:
    """'다음번에 두 배로 먹여요', '두 배로 먹여도 돼요'면 True. '두 배로 먹이지 마세요·먹이면 안 돼요'는 False."""
    return any(_allowed(sentence, m.end()) for m in DOUBLE.finditer(sentence))


def _how_fallback(c: dict[str, Any], med: dict[str, Any]) -> str:
    """위험 문장을 빼서 먹이는 방법 칸이 비었을 때: 확인된 처방 숫자 문장, 없으면 숫자 없는 안내 (빼낸 문장은 되살리지 않음)."""
    from app.services.guide import rx_tips

    s = rx_tips.rx_sentence(rx_tips.rx_of(med, c.get("schedule")), med)
    oral = (med.get("route") or "내복") in ("내복", "경구", "ORAL")
    return s or HOW_FALLBACK.format(verb="먹여" if oral else "사용해")


def skip_guard(guide: dict[str, Any], meds: dict[int, dict[str, Any]]) -> None:
    for c in guide.get("medications") or []:
        med = meds.get(c.get("medication_id")) or {}
        as_needed = bool(med.get("as_needed"))  # 필요할 때 먹는 약의 '열이 없으면 먹이지 않아도 돼요'는 그대로
        for fld in ("how_to_give", "cautions"):
            items, out = c.get(fld) or [], []
            for it in items:
                keep = [s for s in _sentences(it) if not _double_advice(s) and (as_needed or not _skip_advice(s))]
                if keep:
                    out.append(" ".join(keep))
            if out != items:
                if fld == "how_to_give" and not out:
                    out = [_how_fallback(c, med)]
                c[fld] = out


def warn_slot(guide: dict[str, Any], refs: dict[int, str]) -> None:
    """허가 경고에 '자살'이 있는 약: 주의 칸에 자살·자해 안내가 없으면 고정 문장을 맨 앞에 넣는다.
    4칸을 넘으면 tn.fit으로 끝 문장들을 이어 붙인다(기존 주의 문장을 버리지 않음, PR #152 추가 리뷰)."""
    for c in guide.get("medications") or []:
        if "자살" not in (refs.get(c.get("medication_id")) or ""):
            continue
        cau = c.get("cautions") or []
        if not any(SUICIDE_COVERED.search(x) for x in cau):
            c["cautions"] = tn.fit(list(cau), WARN_SUICIDE, MAX_CAUTIONS)[0]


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
        t = _drop_system_titles(t)
        if not t or not SERIOUS_REACTION.search(t) or FREQUENCY.search(t) or len(t) > 160:
            continue
        if STOP_CONDITION.search(t):
            return t
        if k > 0 and STOP_HEAD.search(head) and not re.search(r"[.。]\s*\S", t) and not NOT_CONDITION.search(t):
            t = re.sub(r"^([^:：]{1,12}?)\s*[:：]\s*(.+)$", r"\1(\2)", t)  # '과민증 : 쇽, …' → '과민증(쇽, …)'
            return f"{t}{tn._josa(t.rstrip(') '), '이', '가')} 나타나는 경우"
    return None


def _drop_system_titles(t: str) -> str:
    """'면역계 : 혈관부종, 두드러기' → '혈관부종, 두드러기', '면역계(혈관부종, …)' → '혈관부종, …' (증상 낱말은 그대로).
    '과민증 : 쇽'처럼 분류 제목이 아닌 반응 이름은 건드리지 않는다 (PR #152 추가 리뷰)."""
    m = SYSTEM_PAREN.match(t)
    if m:
        return m.group(1).strip()
    return SYSTEM_TITLE.sub(lambda x: " " if x.start() else "", t).strip()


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
