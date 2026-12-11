"""식약처 원문(검수 전) → LLM 참고자료 요약. unreviewed_drug_reference.summarize_unreviewed가 부른다.

운영 요약(FIELD_LIMITS 순서·800자·중요 문장 고르기)에 다음을 더한다. 특정 약 이름은 쓰지 않는다.
  - 중단 조건 칸: 허가 문서 '중단 조건' 단락(stop_signs) + 일반 주의(general)의 중단·즉시 문장. '소아' 칸 바로 뒤, 120자.
    상투 문장('상담 시 가능한 한 이 첨부문서를 소지할 것')을 지우고 긴 머리말을 짧은 꼴로 바꾼다. 번호 조건(1) 2) …)을 먼저 고른다.
  - 쇼크·아나필락시스·호흡곤란처럼 즉시 멈춰야 하는 중대한 반응 조건은 중단 조건 칸에서 가장 먼저 고른다
    (제안 38: 120자 안에 다른 번호 조건만 들어가 쇼크 중단 조건이 빠지던 문제).
  - 문장 중간에서 '…'로 자르지 않는다: 칸을 넘는 문장은 빼고, 첫 문장 하나도 안 들어가면 절 경계까지.
  - 성인·임부·수유부·고령자에게만 해당하는 문장은 고르지 않는다(가이드는 소아용).
  - 소아 칸에 일반 주의의 나이 조건 문장을 더한다.
  - 다 만든 뒤 남은 자리를 안전 칸(투여 금기·소아·경고·중단 조건)의 못 담은 길이만큼 더 준다.
근거: docs/experiments/복약가이드_안전보정_통합검증_2026-12-10.md '기능별 실험 근거' (S1·S3a, 전문가 검토 전).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from app.services.guide import important_permit_sentences as ips

ADULT = re.compile(r"임부|임신|수유부|수유 중|가임|고령자|노인|성인(?!\s*및\s*소아)")
CHILD_WORDS = re.compile(r"소아|어린이|영아|유아|신생아|청소년|\d+\s*(?:세|개월)|성장|성인\s*(?:신장|키)")
STOP_WORDS = re.compile(r"중단|중지|즉시|즉각")
CONTRA_WORDS = re.compile(r"투여하지\s*말|투여\s*금기|금기|사용하지\s*말|복용하지\s*말")
AGE_COND = re.compile(r"\d+\s*(?:세|개월|주)\s*(?:미만|이하|이상|초과)")
CLAUSE = re.compile(r"(?:경우|때|환자|으므로|므로|이므로)[,，]?\s")
# 중단 조건 칸 정리
BOILER = re.compile(r"상담\s*시?\s*가능한\s*한\s*이\s*첨부문서를\s*소지할\s*것\s*[:.]?")
STOP_HEADER = re.compile(
    r"다음과\s*같은\s*경우\s*(?:이\s*약의\s*)?(?:사용|복용|투여)을?\s*즉각\s*중지하고\s*[^.:]{0,30}?상의할\s*것\s*[.:]?"
)
SHORT_STOP_HEADER = "다음 경우 즉각 중지하고 의사·약사와 상의:"
NUMBERED = re.compile(r"^\s*\d{1,2}\)\s")
# 즉시 멈춰야 하는 중대한 반응 (제안 38). 중단 조건 칸에서 이 낱말이 든 조건을 가장 먼저 고른다.
SERIOUS_REACTION = re.compile(r"쇼크|쇽|아나필락시스|아나필락시|호흡곤란|청색증|혈압\s*저하|의식\s*(?:소실|저하|장애)")
SERIOUS_STOP_BONUS = 3

STOP_FIELD = "중단 조건"
STOP_FIELD_LIMIT = 120
STOP_FIELD_AFTER = "소아"
SAFETY_FIELDS = ("투여 금기", "소아", "경고", STOP_FIELD)
LEFTOVER_MARGIN = 40


@dataclass
class Trace:
    """칸마다 무엇을 골랐는지 (테스트·분석용). text가 최종 요약."""

    fields: dict[str, dict[str, Any]] = field(default_factory=dict)
    text: str = ""


def _ur():  # unreviewed_drug_reference가 이 모듈을 부르므로 순환 import를 피해 늦게 불러온다
    from app.services.guide import unreviewed_drug_reference

    return unreviewed_drug_reference


def clean_stop(text: str) -> str:
    text = BOILER.sub(" ", text or "")
    text = STOP_HEADER.sub(SHORT_STOP_HEADER + " ", text)
    return re.sub(r"\s{2,}", " ", text).strip()


def score(unit: str, kind: str, serious_first: bool = True) -> int:
    if kind == "stop":
        s = ips.score(unit, "caution") + (1 if NUMBERED.search(unit) else 0)
        if serious_first and SERIOUS_REACTION.search(unit):
            s += SERIOUS_STOP_BONUS
        return s
    return ips.score(unit, kind)  # type: ignore[arg-type]


def _units_after_dose(text: str) -> tuple[list[str], list[str], list[str]]:
    us = ips.units(text)
    keep, dropped = [], []
    for u in us:
        (dropped if ips._DOSE.search(u) else keep).append(u)
    return us, keep, dropped


def clause_cut(u: str, limit: int) -> str:
    """한 문장이 limit보다 길 때: 끝 절의 부정·지시를 살리거나, 절 경계까지, 경계도 없으면 운영처럼 자른다."""
    tail = re.split(r"[,，]\s*|하되\s*", u.rstrip())[-1]
    neg = r"말\s*것|않|주의할\s*것|중지|중단|금기|신중"
    if 4 <= len(tail) <= limit // 2 and re.search(neg, tail) and not re.search(neg, u[: limit - len(tail) - 2]):
        return u[: limit - len(tail) - 2].rstrip(" ,，") + "…" + tail
    best = None
    for m in CLAUSE.finditer(u):
        if m.end() - 1 <= limit - 1:
            best = m.end()
    if best and best >= 15:
        return u[:best].rstrip(" ,，") + "…"
    return u[: limit - 1] + "…"


SE_FIELD = "흔한 부작용"


def drop_listed_symptoms(text: str, shown: str) -> str:
    """'흔한 부작용' 쉼표 목록에서 앞 칸(중단 조건)에 이미 나온 중대 반응(SERIOUS_REACTION)만 뺀다. 목록 꼴이 아니면 그대로 둔다.

    중단 조건 칸이 생기며 요약 자리가 줄어, 같은 증상이 두 번 들어가면 실제 흔한 부작용이 잘려 나간다 (통합 검증 e45_S1)."""
    items = [x.strip() for x in re.split(r"[,，]\s*", text or "")]
    if len(items) < 3 or not shown or re.search(r"[.。]\s+\S", text or ""):  # 여러 문장인 문단은 목록이 아님
        return text
    key = re.sub(r"\s+", "", shown)
    kept = [
        x
        for x in items[:-1]
        if not (SERIOUS_REACTION.search(x) and len(w := re.sub(r"\([^()]*\)|\s+", "", x)) >= 2 and w in key)
    ]
    return ", ".join([*kept, items[-1]])


def item_cut(text: str, limit: int) -> str:
    """'흔한 부작용' 쉼표 목록 자르기: 운영과 같이 앞에서부터 글자 수로 자르고, '즉각 중지…' 꼬리는 살리지 않는다.

    중지 지시는 앞의 '중단 조건' 칸에 있으므로, 꼬리를 살리느라 목록 가운데(흔한 부작용)를 버리지 않는다 (통합 검증 e45_S1).
    항목 경계에서 자르면 목록 끝에 걸친 항목('토르사드 드 포인트(…')이 통째로 빠져 운영보다 정보가 줄어 쓰지 않는다.
    목록이 아닌 문단(자를 자리 안에 쉼표 3개 미만, 또는 마침표가 있음)은 clause_cut 그대로 (통합 검증 e45_G2)."""
    head = text[: limit - 1]
    if len(re.findall(r"[,，]", head)) < 3 or re.search(r"[.。]\s", head):
        return clause_cut(text, limit)
    return head + "…"


def pick(
    text: str, limit: int, kind: str, tr: dict[str, Any], serious_first: bool = True, cut: Any = clause_cut
) -> str:
    us, parts, dropped = _units_after_dose(text)
    adult = [u for u in parts if ADULT.search(u) and not CHILD_WORDS.search(u)]
    parts = [u for u in parts if u not in adult]
    tr.update(units=us, dose_dropped=dropped, adult_dropped=adult)
    if not parts:
        tr["chosen"] = []
        return ""
    sc = [score(p, kind, serious_first) for p in parts]
    ranked = sorted(range(len(parts)), key=lambda i: (-sc[i], i))
    chosen, used = [], 0
    for i in ranked:
        if sc[i] < 0 and chosen:
            break
        cost = len(parts[i]) + 1
        if used + cost <= limit:
            chosen.append(i)
            used += cost
    if not chosen:
        first = parts[ranked[0]]
        tr["chosen"] = [first]
        tr["first_cut"] = True
        return cut(first, limit)
    tr["chosen"] = [parts[i] for i in sorted(chosen)]
    return " ".join(parts[i] for i in sorted(chosen))


def fields_of(src: Any, same_product: bool) -> dict[str, tuple[str, str]]:
    doc, easy = src.doc, (src.easy.sections if src.easy else {})
    s = doc.sections
    f = {
        "효능": (easy.get("효능") or doc.efficacy, "easy:효능" if easy.get("효능") else "doc:efficacy"),
        "연령 금기(DUR)": (src.age_taboo, "dur"),
        "투여 금기": (s.get("contraindication", ""), "doc:contraindication"),
        "소아": (s.get("child", ""), "doc:child"),
        "경고": (
            s.get("warning", "") or easy.get("경고", ""),
            "doc:warning" if s.get("warning") else ("easy:경고" if easy.get("경고") else ""),
        ),
        "주의(e약은요)": (easy.get("주의", ""), "easy:주의"),
        "보관": ((easy.get("보관") or doc.storage_method or s.get("storage", "")) if same_product else "", "storage"),
        "흔한 부작용": (
            easy.get("부작용") or s.get("side_effects", ""),
            "easy:부작용" if easy.get("부작용") else "doc:side_effects",
        ),
    }
    age = [
        u
        for u in ips.units(s.get("general", ""))
        if (AGE_COND.search(u) or re.search(r"소아|영아|유아|신생아|어린이", u))
        and re.search(r"투여|안전성|신중|확립|사용|금기", u)
    ]
    if age:
        base = f["소아"][0]
        f["소아"] = (" ".join(dict.fromkeys(([base] if base else []) + age)), "doc:child+general(나이)")
    stop_units = ips.units(s.get("stop_signs", "")) + [
        u for u in ips.units(s.get("general", "")) if STOP_WORDS.search(u)
    ]
    f[STOP_FIELD] = (clean_stop(" ".join(dict.fromkeys(stop_units))), "doc:stop_signs+general(중단)+clean")
    return f


def field_limits() -> list[tuple[str, int]]:
    lim = list(_ur().FIELD_LIMITS)
    i = [n for n, _ in lim].index(STOP_FIELD_AFTER) + 1
    lim.insert(i, (STOP_FIELD, STOP_FIELD_LIMIT))
    return lim


def _picked_kinds() -> dict[str, str]:
    return {**_ur().PICKED_FIELDS, STOP_FIELD: "stop"}


def build(src: Any, same_product: bool, limits: list[tuple[str, int]], serious_first: bool = True) -> Trace:
    ur = _ur()
    tr = Trace()
    fl = fields_of(src, same_product)
    picked = _picked_kinds()
    doc = src.doc
    out = f"{ur.UNREVIEWED_HEADER} 발췌{' + e약은요' if src.easy else ''}, 품목 {doc.item_name}]"
    if not same_product:
        out += " (같은 성분의 다른 제품 정보 — 제품별 차이는 약사 확인)"
    names = [n for n, _ in limits]
    stop_out = ""
    for name, limit in limits:
        text, source = fl.get(name, ("", ""))
        if name == SE_FIELD and stop_out:
            text = drop_listed_symptoms(text, stop_out)
        ft: dict[str, Any] = {"source": source, "raw": text, "limit": limit}
        tr.fields[name] = ft
        room = ur.UNREVIEWED_MAX_CHARS - len(out) - len(name) - 3  # ' 이름: '
        if room < ur.MIN_FIELD_CHARS:
            ft["skipped"] = "자리 없음" if text else ""
            for n2 in names[names.index(name) + 1 :]:
                t2, s2 = fl.get(n2, ("", ""))
                tr.fields[n2] = {"source": s2, "raw": t2, "skipped": "자리 없음" if t2 else ""}
            break
        limit = min(limit, room)
        ft["limit_used"] = limit
        if name in picked:
            se_list = name == SE_FIELD and bool(stop_out)  # 중단 지시는 중단 조건 칸에 있으므로 목록 경계에서 자른다
            text = pick(text, limit, picked[name], ft, serious_first, item_cut if se_list else clause_cut)
        if text:
            if len(text) > limit:
                ft["cut"] = True
                text = item_cut(text, limit) if name == SE_FIELD and stop_out else clause_cut(text, limit)
            out += f" {name}: {text}"
            ft["out"] = text
            if name == STOP_FIELD:
                stop_out = text
    tr.text = out
    return tr


def summarize_trace(src: Any, same_product: bool, serious_first: bool = True) -> Trace:
    ur = _ur()
    limits = field_limits()
    tr = build(src, same_product, limits, serious_first)
    left = ur.UNREVIEWED_MAX_CHARS - len(tr.text) - LEFTOVER_MARGIN
    if left > 20:
        wider = []
        for name, lim in limits:
            if name in SAFETY_FIELDS and left > 0:
                need = max(0, len(tr.fields.get(name, {}).get("raw") or "") - lim)
                add = min(need, left)
                lim, left = lim + add, left - add
            wider.append((name, lim))
        tr2 = build(src, same_product, wider, serious_first)
        if len(tr2.text) <= ur.UNREVIEWED_MAX_CHARS:
            tr = tr2
    return tr


def summarize(src: Any, same_product: bool) -> str:
    return summarize_trace(src, same_product).text
