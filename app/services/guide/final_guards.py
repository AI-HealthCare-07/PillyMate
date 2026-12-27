"""최종 가이드 끝 규칙 (service.generate_guide 맨 끝, LLM 입력과 무관). 특정 약 이름은 쓰지 않는다.

skip_guard  정해진 시간에 먹는 약(as_needed 아님)의 복용법·주의 문장에서 '먹이지 않아도 / 그만 먹여도 / 건너뛰어도 …'로
            빼먹어도·끊어도 된다고 하는 문장을 뺀다 (필요할 때 먹는 약의 '열이 없으면 먹이지 않아도 돼요'는 그대로).
            바로 뒤가 부정인 문장('마음대로 끊어도 되는 약이 아니에요', '건너뛰어도 안 돼요')과, 허락하는 말 없이 금지로 끝나는
            문장('빼먹어도 다음 번에 두 배로 먹이지 마세요', '끊어도 괜찮지 않아요')은 남긴다.
            '두 배로 먹여요·먹여도 돼요'(한 번에 두 번 분량)는 모든 약에서 뺀다. 먹이는 방법 칸이 비면 확인된 처방 숫자 문장,
            없으면 숫자 없는 HOW_FALLBACK (빼낸 문장은 되살리지 않음).
warn_slot   LLM이 받은 참고자료나 처방 제품의 허가 원문 '경고' 칸에 '자살'(기분·행동 변화)이 있는데 주의 칸에 자살·자해 안내가
            없으면 고정 문장 1개를 tn.fit으로 맨 앞에 (4칸을 넘으면 끝 문장을 이어 붙임, 버리지 않음).
            참고자료는 800자 요약이라 허가 경고에만 있는 약이 빠지던 것을 원문 경고 칸으로 함께 본다 (#162 남은 문제 후속).
stop_slot   (제안 38) 식약처 원문 경로 약의 허가 '중단 조건'에 쇼크·아나필락시스·호흡곤란 같은 중대한 반응 항목이 있는데
            주의 칸에 그 증상과 '멈추기' 문장이 없으면, 허가 항목(조건 부분)을 넣은 중단 문장을 맨 앞에 넣는다.
            '면역계 : …'·'피부 및 피하조직 : …' 같은 몸 부위 분류 제목은 빼고 증상만 쓴다.
            그 증상이 '흔한 부작용'에 들어가 있으면 거기서 뺀다(중단해야 하는 반응이지 흔한 부작용이 아님).
period_stop_slot 식약처 원문 경로 약의 허가 원문(중단 조건·일반 주의)에 'N주 정도 복용해도 개선이 없으면 중지하고 상의'가 있고
            처방 일수가 그 기간 이상(또는 모름)이며 주의 칸에 같은 기간의 '나아지지 않으면' 문장이 없으면, 기간·상의 상대는 원문대로
            코드 문장 1개를 넣는다(중대 반응 즉시 중단 stop_slot과 따로). 원문에 중지 행동이 없으면 넣지 않는다.
required_slot 제품의 허가 원문(미리 받은 원문, 검수 문서는 제품별 주의)에 있을 때만 넣는 필수 문장 두 가지. LLM에 맡기면 자주 빠졌다.
            ① '황달 … 투여를 중지' → JAUNDICE_STOP  ② 바르는 스테로이드의 소아 부신 억제·발육장애 → STEROID_GROWTH
dup_merge   같은 카드 주의 칸에서 한 문장이 다른 문장 안에 통째로 들어 있으면(띄어쓰기·문장부호 무시) 짧은 쪽을 뺀다.
caution_order 주의 칸 순서: 첫 칸(코드 자리)은 두고, 금기·중단·진료 문장 → 일반 주의 → 부작용 목록 줄 (글자는 그대로).
plain_terms 어려운 허가 용어를 쉬운 말로 바꾸거나('병용' → '함께 사용') 풀이를 붙인다('과민반응(알레르기 등)'). “ ” 인용 안은
            바꾸지 않는다(허가 원문 인용). 뜻을 바꾸지 않는 풀이만 PLAIN_TERMS에 둔다 (약사 검토 전 낱말표).

WARN_SUICIDE·STOP_SENTENCE는 허가 원문을 그대로 인용한 문장이 아니라 코드로 만든 보호자용 문장이며, 약사·의사 검토 전이다.
STOP_SENTENCE에서 원문은 조건 부분({cond})뿐이고 '바로 … 멈추고 의사나 약사와 상의해 주세요'는 코드가 붙인다.
쇼크·아나필락시스·심한 호흡곤란에 응급 진료(119·응급실) 안내를 쓸지는 멘토(약사·의사) 검토 대상으로 남긴다 — 지금 문구는 확정이 아니다.
근거: docs/medication-guide/experiments/2026-12-10_복약가이드_안전보정_검증_egod8514-hash.md '기능별 실험 근거' (S9·38).
stop_slot은 실험 결과를 보고 만든 규칙이라 독립 검증 전이다.
"""

from __future__ import annotations

import re
from typing import Any

from app.services.guide import sentence_guard as sg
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
# '자살 충동 같은 행동 변화가 보고됐어요'(몬테루카스트 검수 문서)처럼 사실만 있고 할 일이 없으면 안내한 것으로 보지 않는다
# '보고된 것으로 알려져 있어요'의 '알려져'는 할 일이 아니다 (#298 리뷰)
SUICIDE_ACTION = re.compile(r"의사|진료|상의|상담|알려(?!\s*[져진졌])|알리|병원|응급|119")
# 멈춰야 하는 약은 멈추라는 말까지 있어야 안내한 것으로 본다 (#298 리뷰). '마음대로 멈추지 마세요'는 아니다
SUICIDE_STOPS = re.compile(r"(?:멈추|멈춰|중단|중지)(?!\s*(?:하)?지)")
# 허가 경고 칸에서 환자의 자살 충동·행동 경고로 보는 말. '자살, 양극성 장애와 우울의 가족력'(병력 확인 문장)은 아니다
PERMIT_SUICIDE = re.compile(r"자살\s*(?:충동|행동|성향|사고|생각|시도|관념|경향|위험)")
# 코드로 만든 문장(허가 원문 인용 아님), 약사·의사 검토 전
WARN_SUICIDE = (
    "기분이나 행동이 평소와 달라지면(우울해하거나 불안해함, 자해·자살에 관한 말 등) 바로 의사에게 알려 주세요."
)
# 원문 경고가 '…발생하는 경우 이 약의 복용을 중단하고 의사에게 즉시 알리도록'인 약(몬테루카스트)만. 항우울제·항뇌전증약은
# 갑자기 멈추면 위험해 원문에도 중단하라는 말이 없으므로 위 문장을 그대로 쓴다
PERMIT_SUICIDE_STOP = re.compile(r"자살[^.]{0,60}(?:경우|때)[^.]{0,20}(?:중단|중지)하고[^.]{0,20}의사")
WARN_SUICIDE_STOP = "기분이나 행동이 평소와 달라지면(우울해하거나 불안해함, 자해·자살에 관한 말 등) 약을 멈추고 바로 의사에게 알려 주세요."
# 몬테루카스트는 검수 문서가 있어 허가 원문을 따로 저장하지 않은 제품이 많다(싱귤레어 등). 싱귤레어츄정(200009062) 경고 칸의
# '복용을 중단하고 의사에게 즉시 알리도록'을 같은 성분에 쓴다
STOP_INGREDIENT = re.compile(r"몬테루카스트|montelukast", re.I)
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
        # 코드가 만든 금기 목록 문장('다음 경우에는 이 약을 먹이지 마세요: …정상범위 상한치의 2배…')은
        # 먹이는 양 안내가 아니라 금지 목록이라 두 배·건너뛰기 규칙을 적용하지 않는다
        taboo = tn.code_taboo_sentences(c.get("cautions") or [])
        as_needed = bool(med.get("as_needed"))  # 필요할 때 먹는 약의 '열이 없으면 먹이지 않아도 돼요'는 그대로
        for fld in ("how_to_give", "cautions"):
            items, out = c.get(fld) or [], []
            for it in items:
                keep = [
                    s
                    for s in _sentences(it)
                    if s in taboo or (not _double_advice(s) and (as_needed or not _skip_advice(s)))
                ]
                if keep:
                    out.append(" ".join(keep))
            if out != items:
                if fld == "how_to_give" and not out:
                    out = [_how_fallback(c, med)]
                c[fld] = out


def _permit_warning(med: dict[str, Any] | None) -> str:
    """처방 제품(같은 제품 → 허가 후보 순)의 허가 원문 '경고' 칸. 원문이 없으면 ''."""
    if not med:
        return ""
    try:
        from app.services.guide.permit_ingredient_index import is_code_name_mismatch

        if is_code_name_mismatch(med):  # 이름과 보험코드가 다른 제품: 어느 제품 원문인지 정할 수 없다 (S11)
            return ""
        return str(tn.permit_sections(med).get("warning") or "")
    except Exception:  # noqa: BLE001 — 원문 색인을 못 읽으면 참고자료 기준만 쓴다
        return ""


def warn_slot(guide: dict[str, Any], refs: dict[int, str], meds: dict[int, dict[str, Any]] | None = None) -> None:
    """허가 경고에 '자살'이 있는 약: 주의 칸에 자살·자해 안내가 없으면 고정 문장을 맨 앞에 넣는다.
    4칸을 넘으면 tn.fit으로 끝 문장들을 이어 붙인다(기존 주의 문장을 버리지 않음, PR #152 추가 리뷰)."""
    for c in guide.get("medications") or []:
        mid = c.get("medication_id")
        warning, ref = _permit_warning((meds or {}).get(mid)), refs.get(mid) or ""
        if "자살" not in ref and not PERMIT_SUICIDE.search(warning):
            continue
        stops = PERMIT_SUICIDE_STOP.search(warning) or PERMIT_SUICIDE_STOP.search(ref) or STOP_INGREDIENT.search(ref)
        sentence = WARN_SUICIDE_STOP if stops else WARN_SUICIDE
        cau = c.get("cautions") or []
        needed = (SUICIDE_COVERED, SUICIDE_ACTION, *((SUICIDE_STOPS,) if stops else ()))
        if not any(all(rx.search(s) for rx in needed) for x in cau for s in _sentences(x)):
            c["cautions"] = tn.fit(list(cau), sentence, MAX_CAUTIONS)[0]
        if any(sentence in x for x in c["cautions"]):
            c["cautions"] = _drop_warn_restatements(c["cautions"])


# ---- 나이 조건 (남은 문제 110·112). LLM에 맡기지 않고 허가 원문에 나이가 적혀 있고 아이가 그보다 어릴 때만 코드가 넣는다
_AGE = r"(?P<label>(?:만\s*)?(?P<n>\d{1,2})\s*(?P<unit>세|개월)\s*(?P<cmp>미만|이하))"
# 신중 투여 단락의 항목이 나이만 말할 때: '2세 미만의 영아', '만 2세 미만의 소아', '19세 미만의 소아'
CAREFUL_AGE = re.compile(rf"^{_AGE}(?:의)?\s*[가-힣ㆍ·․\s]{{0,12}}(?=\(|$|\.|,)")
# 검수 문서의 '만 2세 미만은 먹이기 전에 의사·약사와 상의해요.'
REF_AGE = re.compile(rf"{_AGE}[^.]{{0,20}}(?:먹이|복용하|사용하|쓰)기\s*전에[^.]{{0,20}}상의[^.]{{0,8}}\.")
# 아스피린: '15세 미만의 수두 또는 인플루엔자 환자에 …' (레이증후군)
REYE_AGE = re.compile(rf"{_AGE}의?\s*(?:어린이|소아|환자)?[^.]{{0,10}}(?:수두|인플루엔자)")
REYE = re.compile(r"(?:라이|레이)\s*증후군")
CAREFUL_AGE_SENTENCE = "식약처 허가 문서에서 {label}{josa} {verb} 전에 의사나 약사와 상의하라고 해요."
# 신중 투여 항목이 '꼭 필요한 경우가 아니면 이약을 복용시키지 않도록 한다'까지 말할 때 (푸로스판시럽 2세 미만, #298 리뷰)
NOT_UNLESS_NEEDED = re.compile(r"꼭\s*필요한\s*경우가\s*아니면[^.]{0,12}(?:복용|투여|사용)[^.]{0,6}않")
NOT_UNLESS_SENTENCE = (
    "식약처 허가 문서에서 {label}{josa} 의사의 진료를 받고, 꼭 필요한 경우가 아니면 {verb} 않도록 하라고 해요."
)
# 카드에 이미 그 나이 안내가 있는지: 같은 문장에 나이와 할 일이 함께 있어야 한다. '12세 이상은 …'의 '2세'는 다른 나이다 (#298 리뷰)
AGE_ACTION = re.compile(r"의사|약사|진료|상의|상담|지\s*(?:마|말|않)|금기|안\s*(?:돼|되|됩)")
REYE_SENTENCE = (
    "아이가 수두나 독감에 걸렸거나 의심되면 {verb} 전에 바로 처방한 의사에게 알려 주세요. "
    "{label} 아이에게는 드물지만 심한 레이증후군이 생길 수 있어요."
)


def _under(m: re.Match[str], months: int) -> bool:
    limit = int(m["n"]) * (12 if m["unit"] == "세" else 1)
    step = 12 if m["unit"] == "세" else 1  # '14세 이하'는 만 14세까지
    return months < (limit if m["cmp"] == "미만" else limit + step)


def _age_label(m: re.Match[str]) -> str:
    return f"{'만 ' if m['unit'] == '세' else '생후 '}{m['n']}{m['unit']} {m['cmp']}"


def age_sentences(sections: dict[str, Any], ref: str, months: int, verb: str) -> list[tuple[str, str]]:
    """허가 원문·검수 문서의 나이 조건 중 이 아이가 해당하는 것 → [(이미 있는지 볼 말, 문장)]."""
    out = []
    items = [it["text"].strip() for it in tn.split_items(str(sections.get("careful") or ""))]
    found = next((m for t in items if (m := CAREFUL_AGE.match(t)) and _under(m, months)), None)
    strict = bool(found) and bool(NOT_UNLESS_NEEDED.search(found.string))
    found = found or next((m for m in REF_AGE.finditer(ref) if _under(m, months)), None)
    if found:
        out.append(
            (
                rf"(?<!\d){found['n']}\s*{found['unit']}\s*(?:미만|이하|보다\s*어|가\s*안|이\s*안)",
                (NOT_UNLESS_SENTENCE if strict else CAREFUL_AGE_SENTENCE).format(
                    label=_age_label(found),
                    josa="은" if found["cmp"] == "미만" else "는",
                    verb=re.sub(r"기$", "지", verb) if strict else verb,
                ),
            )
        )
    text = " ".join(str(v) for k, v in sections.items() if not k.startswith("_"))
    if REYE.search(text) and (m := next((m for m in REYE_AGE.finditer(text) if _under(m, months)), None)):
        out.append((r"(?:라이|레이)\s*증후군", REYE_SENTENCE.format(label=_age_label(m), verb=verb)))
    return out


def age_slot(
    guide: dict[str, Any], refs: dict[int, str], meds: dict[int, dict[str, Any]], age_months: int | None
) -> None:
    if age_months is None:
        return
    for c in guide.get("medications") or []:
        med = meds.get(c.get("medication_id")) or {}
        oral = (med.get("route") or "내복") in ("내복", "경구", "ORAL")
        try:
            from app.services.guide.permit_ingredient_index import is_code_name_mismatch

            sections = {} if is_code_name_mismatch(med) else tn.permit_sections(med)
        except Exception:  # noqa: BLE001 — 원문 색인을 못 읽으면 참고자료만 본다
            sections = {}
        ref = refs.get(c.get("medication_id")) or ""
        for covered, sentence in age_sentences(sections, ref, age_months, "먹이기" if oral else "사용하기"):
            cau = c.get("cautions") or []
            if not any(re.search(covered, x) and AGE_ACTION.search(x) for cell in cau for x in _sentences(cell)):
                c["cautions"] = tn.fit(list(cau), sentence, MAX_CAUTIONS)[0]


# 고정 경고(WARN_SUICIDE)와 같은 말만 하는 LLM 문장의 낱말. 이 밖의 낱말(진료·상의·보호자·멈추지·용량·불면·극단 등)이
# 하나라도 있으면 더 알려 주는 것이 있다고 보고 남긴다 (낱말 하나로 지우지 않음).
_WARN_WORDS = frozenset(
    "복용 중 먹는 먹이는 동안 기분 기분이나 기분이 행동 행동이 행동의 변화 변화가 변화나 변화를 이상한 평소와 다른 "
    "달라지면 생기면 있으면 보이면 바로 꼭 의사에게 담당 처방한 알려 알려요 주세요 우울해하거나 불안해하거나".split()
)


def _drop_warn_restatements(cautions: list[str]) -> list[str]:
    """고정 경고가 있는 카드에서 그 경고와 같은 말만 하는 LLM 문장(예: '복용 중 기분이나 행동 변화가 있으면 바로 의사에게
    알려 주세요.')을 뺀다. 문장 단위로만 보고, 칸이 비면 칸을 뺀다. 고정 경고 문장 자체는 그대로."""
    out = []
    for cell in cautions:
        if WARN_SUICIDE in cell or WARN_SUICIDE_STOP in cell:
            out.append(cell)
            continue
        kept = [
            x
            for x in _SENTENCE.split(cell)
            if not (words := re.findall(r"[가-힣A-Za-z]+", x)) or not set(words) <= _WARN_WORDS
        ]
        if kept:
            out.append(" ".join(kept))
    return out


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


# 일반 중단 조건(중대한 반응이 아닌 것): 허가 원문 '…N주(일·개월) 정도 복용하여도 증상의 개선이 없을 경우 … 중지하고 … 상의'.
# 기간·'개선이 없으면'·원문 행동(중지/상의, 상의 상대)은 원문대로, 문장 모양만 코드가 만든다 (약사·의사 검토 전 문장).
# 처방 기간이 원문 기간보다 짧으면 넣지 않는다(이번 처방 안에서 생길 수 없는 조건). '다른 치료방법으로 바꾸어야 한다'처럼
# 의료진에게 하는 지시는 보호자 행동이 아니라 넣지 않는다.
PERIOD_STOP = re.compile(
    r"(\d+)\s*(개월|주|일)\s*(?:정도|이상|간|동안)?\s*(?:투여|복용|사용|투약|적용|연용)\S*\s*(?:후에도|하여도|해도)?"
    r"[^.]{0,20}?(?:개선|호전|좋아지|나아지)[^.]{0,12}?(?:없|않|보이지)[^.]{0,8}?(?:경우|때)([^.]{0,70})"
)
PERIOD_DAYS = {"일": 1, "주": 7, "개월": 30}
PERIOD_STOP_SENTENCE = "{label} 정도 {use}도 증상이 나아지지 않으면 {action}."


# 이미 있는지 볼 때 같은 기간으로 보는 말: 글자만 다른 같은 기간만 ('1개월'≠'4주'·'30일' — 원문 기간을 바꾸지 않는다)
PERIOD_SAME = {"1개월": ("한 달", "한달"), "1주": ("일주일", "7일"), "7일": ("1주", "일주일"), "2주": ("2주일",)}
CONSULT = re.compile(r"상의|상담|진료|의사|약사")
IMPROVE = re.compile(r"나아지|개선|좋아지|낫지|호전")
PERIOD_WHOM = {("의사", "약사"): "의사나 약사와 상의해요", ("의사",): "의사와 상의해요", ("약사",): "약사와 상의해요"}


def period_stop_item(sections: dict[str, Any]) -> tuple[int, str, tuple[str, ...]] | None:
    """허가 원문 → (원문 기간 일수, '2주'·'1개월', 원문이 상의하라는 상대 ('의사', '약사')). 원문에 중지 행동이 없으면 None."""
    for key in ("stop_signs", "general"):
        text = sections.get(key) or ""
        for m in PERIOD_STOP.finditer(text):
            act = m.group(3)
            if not re.search(r"중지|중단|그만", act):
                head = STOP_HEAD.search(text[: m.start()]) if key == "stop_signs" else None
                if not head:
                    continue  # 원문에 중지 행동이 없음 (예: '다른 치료방법으로 바꾸어야 한다')
                act = text[head.start() : m.start()]
            who = tuple(w for w in ("의사", "약사") if w in act)
            return int(m.group(1)) * PERIOD_DAYS[m.group(2)], f"{m.group(1)}{m.group(2)}", who
    return None


def _same_period_stop(s: str, label: str, who: tuple[str, ...]) -> bool:
    """이미 같은 안내인가: 같은 기간(글자만 다른 같은 기간) + 나아지지 않으면 + 멈추기 (+ 원문에 상의 상대가 있으면 상의·진료)."""
    return (
        any(n in s for n in (label, *PERIOD_SAME.get(label, ())))
        and bool(IMPROVE.search(s))
        and bool(STOP_ACTION.search(s))
        and (not who or bool(CONSULT.search(s)))
    )


def period_stop_slot(guide: dict[str, Any], refs: dict[int, str], meds: dict[int, dict[str, Any]]) -> None:
    from app.services.guide.unreviewed_drug_reference import UNREVIEWED_HEADER

    for c in guide.get("medications") or []:
        mid = c.get("medication_id")
        med = meds.get(mid) or {}
        if UNREVIEWED_HEADER not in (refs.get(mid) or ""):
            continue
        found = period_stop_item(tn.permit_sections(med))
        if not found:
            continue
        days, label, who = found
        total = med.get("total_days")
        if isinstance(total, int | float) and total < days:
            continue  # 처방 기간 안에 생길 수 없는 조건
        cau = list(c.get("cautions") or [])
        if any(_same_period_stop(s, label, who) for x in cau for s in _sentences(x)):
            continue
        oral = (med.get("route") or "내복") in ("내복", "경구")
        whom = PERIOD_WHOM.get(who)
        verb = "먹이기를" if oral else "사용을"
        action = f"{verb} 멈추고 {whom}" if whom else f"{verb} 멈춰요"
        sent = PERIOD_STOP_SENTENCE.format(label=label, use="먹여" if oral else "써", action=action)
        if len(cau) < MAX_CAUTIONS:
            c["cautions"] = [*cau, sent]
        else:
            # 넣는 문장을 앞에 둬 마지막 칸의 '허가정보에 적힌 부작용: …' 목록 줄이 끝에 남게 한다
            c["cautions"] = [*cau[: MAX_CAUTIONS - 1], tn.join_sentences([sent, *cau[MAX_CAUTIONS - 1 :]])]


# 필수 문장 (남은 문제 142). 허가 원문에 근거가 있는 제품에만 넣고, 문장 모양은 코드가 만든다. 검수 문서 약은 원문을 저장해 두지
# 않아 drug_refs.json의 제품별 주의(product_cautions)에 같은 문장을 적어 둔다
JAUNDICE_STOP = "피부나 눈 흰자가 노래지면(황달) 약을 멈추고 바로 의사에게 알려 주세요."
STEROID_GROWTH = (
    "아이가 바르는 스테로이드를 오래 또는 넓게 바르면 성장이 늦어지거나 부신(호르몬을 만드는 기관) 기능이 떨어질 수 있으니, "
    "처방받은 곳에 정해진 기간만 발라 주세요."
)
# '황달이 나타날 수 있으므로 관찰을 충분히 하고 이상이 인정되는 경우에는 투여를 중지'. '투여를 중단한 후 … 소실'(사례 보고)이나
# 사이에 신장 이야기가 끼어 중지가 신장애에 걸린 문장은 아니다
_JAUNDICE_PERMIT = re.compile(
    r"황달(?:(?!신장|신부전)[^.]){0,120}?(?:경우|때|관찰되면)(?:(?!신장|신부전)[^.]){0,30}?"
    r"(?:투여|투약|복용)[을를]?\s*(?:즉시\s*)?(?:중지|중단)(?!\s*한\s*(?:후|뒤))"
)
_ADRENAL_PERMIT = re.compile(r"(?:HPA\s*축?|부신)[^.]{0,40}억제")
_GROWTH_PERMIT = re.compile(r"발육\s*장애|성장\s*(?:지연|장애|억제|및\s*체중\s*증가\s*지연)")
_OCCLUSIVE = re.compile(
    r"밀봉\s*(?:붕대|요법|상태)"
)  # 피부에 바르는 스테로이드의 원문에만 나온다 (코·흡입 스테로이드는 아님)


def _candidate_sections(med: dict[str, Any]) -> list[dict[str, Any]]:
    """이 약의 미리 받은 허가 원문들. 같은 제품이면 그 제품 하나, 아니면 이름으로 찾은 후보 모두 (이름·코드가 어긋나면 없음)."""
    from app.services.guide import drug_reference, unreviewed_drug_reference
    from app.services.guide.permit_ingredient_index import is_same_product_lookup

    pre = unreviewed_drug_reference.default_prefetched().items
    permit = drug_reference._default_index().permit
    if permit is None:
        return []
    _, cands, how = permit.lookup(med)
    if how == "code_name_mismatch":
        return []
    found = [dict(pre[c.item_seq].doc.sections or {}) for c in cands if c.item_seq in pre]
    return found[:1] if is_same_product_lookup(med, how) else found


def _jaundice_stops(sections: dict[str, Any]) -> bool:
    return any(_JAUNDICE_PERMIT.search(str(v)) for k, v in sections.items() if not k.startswith("_"))


def _steroid_growth(sections: dict[str, Any]) -> bool:
    text = " ".join(str(v) for k, v in sections.items() if not k.startswith("_"))
    return all(rx.search(text) for rx in (_OCCLUSIVE, _ADRENAL_PERMIT, _GROWTH_PERMIT))


def _says_jaundice_stop(s: str) -> bool:
    return bool(re.search(r"황달|노래|노랗", s) and STOP_ACTION.search(s) and "생긴 적" not in s)


def _says_steroid_growth(s: str) -> bool:
    return "부신" in s and bool(re.search(r"성장|발육|키\s", s))


REQUIRED = (
    (_jaundice_stops, _says_jaundice_stop, JAUNDICE_STOP),
    (_steroid_growth, _says_steroid_growth, STEROID_GROWTH),
)


def required_slot(guide: dict[str, Any], refs: dict[int, str], meds: dict[int, dict[str, Any]]) -> None:
    """허가 원문에 황달 중지·소아 부신/성장 주의가 있는 제품인데 카드에 그 안내가 없으면 정해진 문장을 넣는다.

    어느 제품인지 정하지 못한 약은 후보 제품의 원문이 모두 그렇게 말할 때만 넣는다."""
    for c in guide.get("medications") or []:
        mid = c.get("medication_id")
        try:
            permits = _candidate_sections(meds.get(mid) or {})
        except Exception:  # noqa: BLE001 — 원문 색인을 못 읽으면 검수 문서만 본다
            permits = []
        ref = refs.get(mid) or ""
        for in_permit, said, sentence in REQUIRED:
            if not (any(said(s) for s in _sentences(ref)) or (permits and all(in_permit(p) for p in permits))):
                continue
            cau = list(c.get("cautions") or [])
            if any(said(s) for x in cau for s in _sentences(x)):
                continue
            if len(cau) < MAX_CAUTIONS:
                c["cautions"] = [*cau, sentence]
            else:  # 마지막 칸의 '허가정보에 적힌 부작용: …' 목록 줄이 끝에 남게 앞에 둔다 (period_stop_slot과 같음)
                c["cautions"] = [*cau[: MAX_CAUTIONS - 1], tn.join_sentences([sentence, *cau[MAX_CAUTIONS - 1 :]])]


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
    guide: dict[str, Any],
    medications: list[dict[str, Any]],
    references: dict[int, str],
    predecessors: dict[Any, dict[str, str]] | None = None,
    age_months: int | None = None,
) -> dict[str, Any]:
    """medications: 정규화한 약 (as_needed·route·허가 품목 찾기용). references: LLM이 받은 참고자료.
    predecessors: LLM 답에서 앞 문장을 가리키는 문장과 그 앞 문장 (sentence_guard.llm_predecessors)."""
    if not isinstance(guide, dict):
        return guide
    meds = {m.get("medication_id"): m for m in medications}
    skip_guard(guide, meds)
    sg.drop_meta(guide, lambda c: _how_fallback(c, meds.get(c.get("medication_id")) or {}))
    sg.drop_orphans(guide, predecessors or {})
    warn_slot(guide, references, meds)
    stop_slot(guide, references, meds)
    period_stop_slot(guide, references, meds)
    required_slot(guide, references, meds)
    age_slot(guide, references, meds, age_months)
    dup_merge(guide)
    caution_order(guide)
    plain_terms(guide)
    return guide


# 주의 칸 순서: 금기·중단·진료 문장 → 일반 주의 → 부작용 목록 줄. 글자는 바꾸지 않고 순서만 (같은 등급 안에서는 원래 순서).
# 4칸에 맞추려 이어 붙인 칸에서 '드물게 나타날 수 있는 증상' 앞뒤에 중단 문장이 묻히던 것 (S11 후속 2차 가독성)
_IMPORTANT = re.compile(
    r"먹이지\s*(?:말|않)|쓰지\s*(?:말|않)|바르지\s*(?:말|않)|넣지\s*(?:말|않)|중단|멈추|멈춰|바로\s*진료|응급|관련된 금기가[^“]*식약처 허가정보에 있어요"
)
_SE_LINE = re.compile(r"^(?:드물게 나타날 수 있는 증상|허가정보에 적힌 부작용|흔한 부작용)")
# 앞 문장에 기대는 문장 (이 문장이 있는 칸은 문장 순서를 바꾸지 않는다)
_DEPENDENT = re.compile(r"^(?:그|이때|이 경우|이런 경우|또한|단,|단 |다만|특히|그래도|이 밖에)")
# sentence_guard.REFERS_BACK('이런·이러한·이 증상·그 반응…')이 못 잡는 앞을 가리키는 말 (#162 리뷰: '이런 증상' 칸이 앞으로 갔다)
_BACK_EXTRA = re.compile(
    r"^(?:위(?:와|의)\s*같|위의|앞(?:의|에서)|이와\s*같|이\s*같은|이들|해당\s*증상|이\s*밖|이상의)"
)
_SENTENCE = re.compile(r"(?<=[.!?])\s+(?=\S)")


def _tier(sentence: str) -> int:
    if _SE_LINE.match(sentence):
        return 2
    return 0 if _IMPORTANT.search(sentence) else 1


# 칸끼리 묶을 때 쓰는 좁은 모양: _DEPENDENT의 '그'는 '그대로·그냥·그네·그림'까지 잡아서 관련 없는 앞 칸에 붙는다
_DEPENDENT_STRICT = re.compile(
    r"^(?:그(?:\s|러|런|렇|때|래|리고|럼)|이때|이 경우|이런 경우|또한|단,|단 |다만|특히|그래도|이 밖에)"
)


def _refers_back(sentence: str, strict: bool = False) -> bool:
    """앞 문장에 기대는 문장인가 ('이런 증상이 보이면…', '그러면…', '위와 같은 증상이…').
    strict: 칸끼리 묶을 때. 한 칸 안의 순서 지키기(_order_sentences)는 예전 넓은 모양 그대로 쓴다."""
    s = sentence.strip()
    head = _DEPENDENT_STRICT if strict else _DEPENDENT
    return bool(head.match(s) or sg.REFERS_BACK.match(s) or _BACK_EXTRA.match(s))


def _order_sentences(item: str) -> str:
    if "“" in item or '"' in item:  # 인용은 나누지 않는다
        return item
    sents = _SENTENCE.split(item.strip())
    if len(sents) < 2 or any(_refers_back(x) for x in sents[1:]):
        return item
    return " ".join(sorted(sents, key=_tier))


def _item_tier(item: str) -> int:
    """한 칸의 첫 문장만 보지 않고, 연결된 문장 중 가장 중요한 등급을 쓴다."""
    if "“" in item or '"' in item:  # 인용문은 기존 방식대로 첫 문장 기준
        return _tier(_SENTENCE.split(item.strip())[0])
    return min(_tier(s) for s in _SENTENCE.split(item.strip()))


def caution_order(guide: dict[str, Any]) -> None:
    """약 카드 주의 칸에서 중요한 안내(금기·중단·진료)가 일반 주의·부작용 목록 뒤에 묻히지 않게 순서만 바꾼다."""
    for card in guide.get("medications") or []:
        cau = card.get("cautions")
        if not cau or not all(isinstance(x, str) for x in cau):
            continue
        items = [_order_sentences(x) for x in cau]
        # 첫 칸은 코드가 정한 자리(등록 알레르기 경고·DUR 연령 금기 등)라 그대로 두고 나머지만 정렬한다.
        # 앞 칸에 기대는 칸('이런 증상이 보이면 멈추고…')은 앞 칸과 한 덩어리로 옮긴다 (#162 리뷰). 덩어리 등급은 가장 중요한 칸 것
        head, blocks = items[:1], []
        for x in items[1:]:
            if _refers_back(_SENTENCE.split(x.strip())[0], strict=True):
                if blocks:
                    blocks[-1].append(x)
                else:
                    head.append(x)  # 첫 칸(고정)에 기대면 첫 칸 바로 뒤에 둔다
            else:
                blocks.append([x])
        blocks.sort(key=lambda b: min(_item_tier(x) for x in b))
        card["cautions"] = head + [x for b in blocks for x in b]


# 어려운 용어 → 쉬운 말. 약사 검토 전 낱말표 (전문가 검토 항목). “ ” 허가 원문 인용 안은 바꾸지 않는다.
#  "replace": 뜻이 같고 용어를 남길 필요가 없으면 쉬운 말로 바꾼다 (모든 곳, 뒤 조사는 쉬운 말에 맞춘다)
#             예: 병용 → 함께 사용, 오심 → 메스꺼움, 구갈 → 목마름, 신장애 → 신장 기능 이상
#  "explain": 의학적으로 남겨야 하는 용어는 그대로 두고 카드에서 처음 한 번만 뒤에 풀이 ('아나필락시스(심한 알레르기 반응)').
#             '과민반응'은 알레르기보다 뜻이 넓어 바꾸지 않고 풀이만 붙인다.
# (패턴, 쉬운 말, 모양, 칸 길이가 모자랄 때 쓸 더 짧은 말)
PLAIN_TERMS: tuple[tuple[re.Pattern[str], str, str, str | None], ...] = (
    (re.compile(r"중증\s*신장?장애"), "심한 신장 기능 이상", "replace", None),
    (re.compile(r"중증\s*간장애"), "심한 간 기능 이상", "replace", None),
    (re.compile(r"(?<![가-힣])신장장애|(?<![정가-힣])신장애"), "신장 기능 이상", "replace", None),
    (re.compile(r"(?<![가-힣])간장애"), "간 기능 이상", "replace", None),
    (re.compile(r"이상반응"), "부작용", "replace", None),
    # '병용투여중인'·'병용 투여하는'처럼 뒤에 투여·사용·복용이 붙으면 그 말까지 한 번에 바꾼다 ('함께 사용 투여중인' 같은 겹친 말 방지)
    (re.compile(r"(?<![가-힣])병용\s*(?:투여|사용|복용)"), "함께 사용", "replace", None),
    (re.compile(r"(?<![가-힣])병용"), "함께 사용", "replace", None),
    (re.compile(r"(?<![가-힣])쇽크?"), "쇼크", "replace", None),
    (re.compile(r"구갈"), "목마름", "replace", None),  # e약은요 '구갈(목마름)'
    (re.compile(r"(?<![가-힣])오심"), "메스꺼움", "replace", None),
    (re.compile(r"소양(?:증|감)"), "가려움", "replace", None),
    (re.compile(r"과민(?:반응|증)(?![(（])"), "알레르기 등", "explain", None),
    # '아나필락시스 반응'에는 '반응'이 겹치지 않게 '(심한 알레르기)'만 붙인다
    (re.compile(r"아나필락시스(?=\s*반응)(?![(（])"), "심한 알레르기", "explain", None),
    (re.compile(r"아나필락시스(?![(（]|\s*\(|\s*반응)"), "심한 알레르기 반응", "explain", None),
)
_QUOTE = re.compile(r"“[^”]*”|\"[^\"]*\"")
SIDE_EFFECT_MAX = 40  # guide_content.schema.json common_side_effects 한 항목
# 용어 바로 뒤 조사: (받침 있는 모양, 받침 없는 모양). 긴 것부터 본다 ('이에요'를 '이'보다 먼저).
# #162 리뷰: 예전에는 이/가·은/는·을/를·과/와 네 쌍만 맞춰 '신장 기능 이상로'·'쇼크으로'·'쇼크 이에요'가 나왔다.
# '이에요·이라도·이나·이면…'처럼 '이'로 시작하는 서술격 조사는 받침이 없으면 '이'를 뺀 모양을 쓴다.
_JOSA_PAIRS = (
    ("으로부터", "로부터"),
    ("으로서", "로서"),
    ("으로써", "로써"),
    ("으로", "로"),
    ("이에요", "예요"),
    ("이었", "였"),
    ("이라는", "라는"),
    ("이라고", "라고"),
    ("이라도", "라도"),
    ("이라서", "라서"),
    ("이라면", "라면"),
    ("이라", "라"),
    ("이다가", "다가"),
    ("이면서", "면서"),
    ("이면", "면"),
    ("이나", "나"),
    ("이랑", "랑"),
    ("이며", "며"),
    ("이고", "고"),
    ("이든", "든"),
    ("이야", "야"),
    ("이다", "다"),
    ("이", "가"),
    ("은", "는"),
    ("을", "를"),
    ("과", "와"),
)
_JOSA_FORMS = sorted({f for pair in _JOSA_PAIRS for f in pair}, key=len, reverse=True)
# 바꾼 말 뒤에 바로 붙어도 되는 글자: 동사 꼬리('함께 사용하지')·조사. 그 밖의 한글 낱말이면 띄운다('병용금기' → '함께 사용 금기')
_GLUE = re.compile(
    r"(?:하|해|했|할|한|되|된|됨|이|가|은|는|을|를|과|와|으로|로|의|에|도|만|시)(?![가-힣])|(?:하|해|했|할|한|되|된)"
    # '…이다'의 꼴 ('신장애인 경우' → '신장 기능 이상인 경우', '…일 때'). 받침이 없던 말에서 '이'가 빠진 꼴도 그대로 붙인다
    r"|(?:인|일|임)(?![가-힣])"
    # 받침과 상관없이 모양이 같은 조사 (+는·도·만·의). '쇼크 에도'·'신장 기능 이상 까지'처럼 띄우던 것 (#166 리뷰)
    r"|(?:에서|에게서|에게|한테서|한테|에|까지|부터|처럼|보다|마다|만큼|조차|밖에|뿐)(?:는|도|만|의|요)?(?![가-힣])"
)


def _has_final(word: str) -> bool:
    ch = word[-1:]
    return bool("가" <= ch <= "힣" and (ord(ch) - 0xAC00) % 28)


def _final_is_rieul(word: str) -> bool:
    ch = word[-1:]
    return bool("가" <= ch <= "힣" and (ord(ch) - 0xAC00) % 28 == 8)


def _josa_at(after: str) -> str | None:
    """after 맨 앞의 조사 (뒤가 한글이면 조사로 보지 않는다: '가려움'의 '가'). '로부터'처럼 긴 것이 먼저."""
    for form in _JOSA_FORMS:
        if after.startswith(form) and not ("가" <= after[len(form) : len(form) + 1] <= "힣"):
            return form
    return None


def _josa_for(word: str, form: str) -> str:
    """조사 한 모양 → word 받침에 맞는 모양. '으로' 무리는 받침이 없거나 ㄹ이면 '로' ('입마름으로', '증상으로', '쇼크로')."""
    pair = next(p for p in _JOSA_PAIRS if form in p)
    if pair[0].startswith("으로"):
        return pair[1] if not _has_final(word) or _final_is_rieul(word) else pair[0]
    return pair[0] if _has_final(word) else pair[1]


def _rejosa(after: str, old_word: str, new_word: str) -> str:
    """용어를 바꾼 뒤 바로 이어지는 조사를 새 낱말 받침에 맞춘다 ('신장애로' → '신장 기능 이상으로', '쇽이에요' → '쇼크예요')."""
    form = _josa_at(after)
    if form is None:
        return after
    return _josa_for(new_word, form) + after[len(form) :]


def _outside_quotes(text: str, rx: re.Pattern[str]) -> list[re.Match[str]]:
    quoted = [(q.start(), q.end()) for q in _QUOTE.finditer(text)]
    return [m for m in rx.finditer(text) if not any(a <= m.start() < b for a, b in quoted)]


def _replace_all(text: str, rx: re.Pattern[str], plain: str) -> str:
    for m in reversed(_outside_quotes(text, rx)):
        term, rest = m.group(0), text[m.end() :]
        rest = _rejosa(rest, term, plain)
        if rest[:1] and "가" <= rest[0] <= "힣" and not _GLUE.match(rest) and _josa_at(rest) is None:
            rest = " " + rest
        text = text[: m.start()] + plain + rest
    return text


def gloss(text: str, limit: int | None = None, seen: set[str] | None = None) -> str:
    """인용(“ ”) 밖의 어려운 용어를 쉬운 말로 바꾸거나(replace) 처음 한 번만 풀이를 붙인다(explain).
    limit을 넘게 되면 더 짧은 말을 쓰고, 그래도 넘치면 그 용어는 그대로 둔다.
    seen을 주면 카드 안에서 이미 풀이한 용어는 다시 풀지 않는다."""
    if not text:
        return text
    seen = seen if seen is not None else set()
    for rx, plain, mode, short in PLAIN_TERMS:
        if mode == "replace":
            for word in (plain, short):
                new = _replace_all(text, rx, word) if word else text
                if limit is None or len(new) <= limit:
                    text = new
                    break
            continue
        if plain in seen or f"({plain})" in text:
            continue
        hits = _outside_quotes(text, rx)
        if not hits:
            continue
        new = f"{text[: hits[0].end()]}({plain}){text[hits[0].end() :]}"
        if limit is None or len(new) <= limit:
            text = new
            seen.add(plain)
    return text


def plain_terms(guide: dict[str, Any]) -> None:
    """약 카드의 복용법·주의·흔한 부작용 문장에 gloss를 쓴다 (약사 확인 이유는 80자라 그대로).
    한 카드 안에서 같은 용어 풀이는 처음 나온 곳에서만."""
    for card in guide.get("medications") or []:
        seen: set[str] = set()
        for key, limit in (("how_to_give", None), ("cautions", None), ("common_side_effects", SIDE_EFFECT_MAX)):
            if card.get(key):
                card[key] = [gloss(s, limit, seen) if isinstance(s, str) else s for s in card[key]]
