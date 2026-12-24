"""허가 원문 보관 글 → 조건 구조 → 정해진 쉬운 말 (약·제조사 이름 없음).

왜: LLM이 '현탁 후'(물을 넣어 약을 만든 뒤)를 '먹이기 시작한 뒤'로 바꿔 쓰는 등 보관 원문의 뜻이 바뀌었다. 근거는 아래.
  - 보관 문장 (apply_permit_storage): 처방 제품이 하나로 정해지고, 약봉투 보관 칸이 없고, 보관 근거가 같은 제품 검수 문서가 아닐 때
    카드 보관 칸을 허가 원문 보관 글 3곳(e약은요 보관·저장방법·보관 및 취급)에서 뽑은 조건으로 정한다. LLM이 쓴 보관은 쓰지 않는다.
  - 약봉투 충돌 (bag_storage_conflict_reason): 약봉투 보관 칸과 허가 보관 조건이 반대면 약사 확인을 켠다.
뜻을 모르는 보관 문장은 원문 그대로 붙인다(바꿔 말하지 않음). '조제 후'는 약국 조제와 헷갈려 원문 그대로 둔다.
근거: docs/medication-guide/experiments/2026-12-10_복약가이드_안전보정_검증_egod8514-hash.md '기능별 실험 근거' (S6, 전문가 검토 전, 용어표 TERMS는 약사 검토 대상).
"""

from __future__ import annotations

import re
from typing import Any

from app.services.guide.storage_wording import _NO_FRIDGE_CLEAR as NO_FRIDGE
from app.services.guide.taboo_notice import _josa

NO_FRIDGE_ALSO = re.compile(
    r"냉\s*장\s*(?:보\s*관\s*)?하\s*지\s*않|냉장고에\s*넣지"
)  # '냉장보관하지 않는다' (운영 CLEAR는 '않도록'만)

TILDE = r"[~～∼\-–？]"  # '？'는 원문 데이터에서 깨진 물결표
DEG = r"(?:℃|°C|˚C|도씨|도)"
RANGE = re.compile(rf"(-?\d+)\s*{DEG}?\s*{TILDE}\s*(\d+)\s*{DEG}")
UPTO = re.compile(r"(\d+)\s*(?:℃|°C|˚C|도씨|도)\s*(이하|미만)")
DUR = re.compile(r"(\d+)\s*(일|주|개월|시간)")
SPLIT = re.compile(r"(?<=[.다])\s+|\s*\d+\)\s*|\s*\(\s*(?=개봉)|[;\n]")
BASE_EVENT_JOIN = re.compile(
    r"(?<=보관)하(?:며|고)\s*,?\s*"
)  # '…보관하며, 현탁 후에는…' 기본 조건과 시점 조건을 나눔 (뒤에 시점이 있을 때만)
EXPORT = re.compile(r"\(?\s*수출용\s*\)?.*$")  # 수출용 표기는 국내 보관이 아님 → 그 뒤를 뺌 (한 출처 글 안에서)
DOMESTIC = re.compile(r"\(?\s*내수용\s*\)?")
SECTION_HEAD = re.compile(r"^\s*\d+\.\s*보관\s*및\s*취급상의\s*주의사항\s*:?\s*")

# 기준 시점 (순서 중요: 먼저 맞는 것)
ANCHORS = [
    ("diluted_food", re.compile(r"(주스|우유)[^.]{0,15}(섞|타|희석)")),
    ("diluted", re.compile(r"희석")),
    (
        "made",
        re.compile(
            # '용해'는 낱말 첫머리일 때만 ('사용해야'·'복용해'의 '용해'는 아님: 원문 '첫 개봉 후 45일 안에 사용해야 한다'가
            # '물을 넣어 약을 만든 뒤'로 바뀌었다, H3 과립)
            r"현탁(?!액을)|현탁액|재구성|(?<![가-힣])용해|[에로]\s*용해|물을\s*(넣|가하|부어)|물에\s*(타|녹|섞)|녹인"
            r"|조제된[^.]{0,8}(현탁|액|시럽)"
        ),
    ),
    ("opened", re.compile(r"개봉|마개를\s*(연|열|처음)|처음\s*(사용|열)|첫\s*사용")),
    ("single_use", re.compile(r"1\s*회\s*(용|사용\s*후)|재사용하지")),
    ("after_treatment", re.compile(r"치료\s*후\s*남은")),
]
# 냉동 보관 지시. '냉동하지 않는다·냉동 금지'는 아님. 이 조건이 없어 '냉동 보관하고, 사용 전에 상온에서 녹여서'의 '상온'만 읽고
# '실온에서 보관해요'가 나갔다 (멘토링 5차 AI 02 표본)
# 보관 뒤에 금지가 이어지면 냉동 지시가 아니다: '은 피한다', '은 하지 않는다', '하면 안 됨', '해서는 안 된다', '불가' (#260 리뷰)
_NOT_FROZEN = r"[을은]?\s*(?:하지|금|불가|피|안\s*[되된됨됩돼]|(?:하면|해선|해서는|하여서는)\s*(?:안|아니))"
FROZEN = re.compile(rf"냉동\s*(?:\([^)]*\)\s*)?(?:보관|보존)(?!\s*{_NOT_FROZEN})")
THAW = re.compile(r"해동|녹[여이인]")
AMBIGUOUS_ANCHOR = re.compile(r"조제\s*(한\s*)?(후|뒤)")  # 약국 조제와 헷갈림 → 원문 그대로
TERMS = {  # 검증된 용어표 (전문가 검토 대상). 키 = 시점 종류
    "made": "물을 넣어 약을 만든 뒤에는",
    "opened": "처음 뚜껑을 연 뒤에는",
    "diluted_food": "주스나 우유 등에 더 섞었다면",
    # 원문이 '희석'만 말하면(주사제 희석 등) 무엇에 섞는지 정하지 않는다 (H3 주사제 카드에 '주스나 우유'가 붙었다)
    "diluted": "희석한 뒤에는",
    "single_use": "한 번 쓰고 남은 약은",
    "after_treatment": "치료가 끝나고 남은 약은",
}
QUALITY = re.compile(
    r"(색이\s*변|변색|혼탁|침전)[^.]{0,30}(사용하지|쓰지|복용하지|버리)"
)  # 쓰지 말라는 지시가 있을 때만 (메디키넷 '변색의 원인' 설명은 아님)
STORAGE_WORD = re.compile(
    r"흔들지|흔들어서는|흔들어\s*섞지|진탕|현탁|개봉|희석|용해|재구성|즉시|암소|방습|˚C|℃|°C|실온|상온|냉장|냉동|얼리|얼지|서늘|건조|건소|습기|차광|빛|직사광선|기밀|밀폐|밀봉|용기|보관|보존|폐기|버리|사용하지|복용|이내|일간|개월"
)
# 흔들지 말라는 금지 표현만 ('흔들지 않는다·않도록·말 것·마십시오', '흔들어서는 안 된다', '진탕하지 말 것').
# '흔들지 않으면·않고·않을 경우·않는 경우'는 흔들라는 뜻의 조건이라 금지가 아니다 (#198 리뷰: '사용 전 잘 흔들어 주십시오.
# 흔들지 않으면 …'이 '흔들지 마세요'가 됐다). 그래서 '않' 뒤에 끝맺는 꼴이 올 때만 본다
_NEG_END = r"(?:않(?:는다|습니다|도록|아야|음(?![가-힣]))|말(?:\s*것|고|아야|아\s*주)|마(?:십시오|시오|세요|라))"
NO_SHAKE = re.compile(rf"(?:흔들지|흔들어\s*섞지|진탕(?:하지|시키지))\s*{_NEG_END}|흔들어서는\s*안")
# 금지의 세기를 원문 그대로 남긴다('격렬하게 흔들지 않는다' ≠ '흔들지 않는다'). 같은 약에 세기 없는 금지가 하나라도 있으면 넓은 쪽(세기 없음)을 쓴다
NO_SHAKE_DEGREE = re.compile(r"(격렬(?:히|하게)|세게|심하게|강하게|과도하게|지나치게)\s*(?=흔들|진탕)")
INJECTION = re.compile(r"주사|정맥|근육\s*내|점적")
NOT_STORAGE = re.compile(
    r"팁이|눈에\s*닿|이상반응|드물게|어린이의?\s*손|흔들|진탕|사고\s*원인|사고원인|오용|품질\s*(저하|유지)|투약\s*전|주의할\s*것|주의한다"
)


# 보관 칸 밖(일반적 주의·적용상의 주의)에 적힌 개봉 후 사용 기간 ('개봉 후 4주 이내에 사용한다',
# '개봉 후 1개월이상 경과된 것은 사용하지 않는다'). 보관 칸만 보면 이 기간이 빠지고, LLM이 옮겨 쓴 기간까지
# 보관 칸을 다시 쓰며 지워졌다 (신규 성분 평가 점안제 2품목). 기간 숫자와 사용·폐기 말이 있는 절만 가져온다
OPENED_PERIOD = re.compile(
    r"개봉\s*(?:후|한\s*(?:뒤|후))[^.:;]{0,30}?\d+\s*(?:일|주|개월)[^.:;]{0,30}?(?:사용|버리|폐기|경과)[^.:;]{0,20}"
)


# 개봉 뒤 곧바로 쓰고 버리라는 안내('개봉한 후에는 1회만 즉시 사용하고')가 함께 있으면 1회용·다회용이 한 허가에 섞인 것이라
# 어느 기간이 이 약의 것인지 정할 수 없다
OPENED_AT_ONCE = re.compile(r"개봉[^.:;]{0,20}?(?:즉시|1회만|한\s*번만)")


def _opened_period_clauses(sections: dict[str, str], skip: tuple[str, ...]) -> list[str]:
    """다른 칸의 개봉 후 사용 기간 절. 기간이 둘 이상이거나 즉시 사용 안내가 함께 있으면 [] (어느 것인지 모름)."""
    texts = [t or "" for k, t in (sections or {}).items() if k not in skip]
    found = [m.group(0).strip() for t in texts for m in OPENED_PERIOD.finditer(t)]
    if not found or any(OPENED_AT_ONCE.search(t) for t in texts):
        return []
    if len({re.sub(r"\s+", "", _dur(c) or "") for c in found}) > 1:
        return []
    return found[:1]


def sources_text(src) -> list[str]:
    """운영 UnreviewedSources(또는 미리 받은 원문 dict) → 보관 글 3곳 (e약은요 보관, 저장방법, 보관 및 취급상의 주의사항)
    + 다른 칸의 개봉 후 사용 기간 절."""
    if isinstance(src, dict):
        d = src.get("doc") or {}
        easy_secs = (src.get("easy") or {}).get("sections") or {}
        secs = d.get("sections") or {}
        base = [easy_secs.get("보관", ""), d.get("storage_method") or "", secs.get("storage", "")]
    else:
        easy_secs = src.easy.sections if src.easy else {}
        secs = src.doc.sections
        base = [easy_secs.get("보관", ""), src.doc.storage_method, secs.get("storage", "")]
    texts = [t for t in base if t]
    if not any(OPENED_PERIOD.search(t) for t in texts):
        # 허가 원문 칸을 먼저 보고, 없을 때만 e약은요 칸 (같은 기간이 두 곳에 있어 두 번 붙지 않게)
        texts += _opened_period_clauses(secs, ("storage",)) or _opened_period_clauses(easy_secs, ("보관",))
    return texts


def clauses(texts: list[str]) -> list[str]:
    out, seen = [], set()
    for t in texts:
        t = SECTION_HEAD.sub("", t.replace("건소", "건조"))
        t = re.sub(r"내수용\s*[,·및]\s*수출용\s*\d?\)?", "", t)  # 내수·수출 같은 보관은 남김
        t = DOMESTIC.sub("", EXPORT.sub("", t))
        t = (
            t.replace("건냉암소", "건조하고 서늘하며 빛이 없는 곳")
            .replace("건냉소", "건조하고 서늘한 곳")
            .replace("건암소", "건조하고 빛이 없는 곳")
            .replace("냉암소", "서늘하고 빛이 없는 곳")
        )
        pieces = []
        for c in SPLIT.split(t):
            c = c or ""
            m = BASE_EVENT_JOIN.search(c)
            if (
                m
                and any(rx.search(c[m.end() :]) for _, rx in ANCHORS)
                and not any(rx.search(c[: m.start()]) for _, rx in ANCHORS)
            ):
                pieces += [c[: m.start()], c[m.end() :]]
            else:
                pieces.append(c)
        for c in pieces:
            c = (c or "").strip(" ,.;)(")
            if len(c) < 2 or not STORAGE_WORD.search(c):
                continue
            if INJECTION.search(c) and not re.search(r"보관|보존", c):
                continue  # 보관 칸에 섞인 주사 방법 설명('정맥주사하면 … 희석하여 천천히 주사한다')은 보관 조건이 아님 (통합 검증 e43_L2)
            key = re.sub(r"\s+", "", c)
            if key not in seen:
                seen.add(key)
                out.append(c)
    return out


def _temp(c: str) -> list[str]:
    out = [f"{a}~{b}℃" for a, b in RANGE.findall(c)]
    out += [f"{a}℃ {w}" for a, w in UPTO.findall(c)]
    return out


def _dur(c: str) -> str | None:
    m = DUR.search(c)
    return f"{m.group(1)}{m.group(2)}" if m else None


def parse(texts: list[str]) -> dict:  # noqa: C901
    s = {
        "temps": [],
        "room": False,
        "cool": False,
        "fridge": False,
        "frozen": False,
        "no_fridge": False,
        "no_freeze": False,
        "dry": False,
        "light": False,
        "airtight": False,
        "original": False,
        "events": [],
        "quality": False,
        "no_shake": False,
        "no_shake_degrees": [],
        "verbatim": [],
        "clauses": [],
    }
    found = clauses(texts)
    s["frozen"] = any(FROZEN.search(c) for c in found)
    for c in found:
        s["clauses"].append(c)
        if s["frozen"] and (FROZEN.search(c) or THAW.search(c)):
            # 온도와 녹이는 방법은 틀로 줄이지 않고 원문 그대로 둔다. 녹일 때의 '상온'은 보관 장소가 아니다
            s["airtight"] = s["airtight"] or bool(re.search(r"기밀|밀폐|밀봉", c))
            s["verbatim"].append(c)
            continue
        if NO_SHAKE.search(c):
            s["no_shake"] = True
            deg = NO_SHAKE_DEGREE.search(c)
            s["no_shake_degrees"].append(deg.group(1) if deg else "")
        kind = next((k for k, rx in ANCHORS if rx.search(c)), None)
        if kind is None and AMBIGUOUS_ANCHOR.search(c):
            s["verbatim"].append(c)
            continue
        nf = bool(NO_FRIDGE.search(c) or NO_FRIDGE_ALSO.search(c))
        if kind:
            ev = {
                "kind": kind,
                "dur": _dur(c),
                "fridge": bool(re.search(r"냉장", c) or any((a, b) == ("2", "8") for a, b in RANGE.findall(c)))
                and not nf,
                "temps": _temp(c),
                "immediate": "즉시" in c,
                "max": "최대" in c,
                "verb": "먹여요"
                if "복용" in c
                else ("써요" if "사용" in c else ("USE" if "유효기간" in c else "보관해요")),
                "room": bool(re.search(r"실온|상온", c)),
                "light": bool(re.search(r"차광|빛|직사광선", c)),
                "store": bool(re.search(r"보관|보존", c)),
                "n_dur": len(DUR.findall(c)),
                "multi": "다회용" in c,
                "rel": "after_bad"
                if re.search(r"지나면|지났을|경과|초과", c)
                else ("within" if re.search(r"이내|안에|까지|동안|간\b|일간|최대", c) else None),
                "discard": bool(re.search(r"버리|버린|폐기|재사용하지", c)),
                "src": c,
            }
            ok = (
                (kind in ("single_use", "after_treatment") and ev["discard"])
                or ev["dur"]
                or ev["immediate"]
                or ev["fridge"]
            )
            if ok and ev["n_dur"] > 1 and ev["kind"] != "opened":
                # '희석 후 2~8℃에서 최대 24시간, 실온에서 최대 4시간'처럼 조건마다 기간이 다르면 틀로 줄이지 않고 원문 그대로 둔다
                s["verbatim"].append(c)
            elif ok and not any(_same_event(ev, e) for e in s["events"]):
                s["events"].append(ev)
            elif ok:
                # 같은 뜻 되풀이 ('개봉 후 1개월이 지났을 경우 … 사용하지 않는다' + '개봉 후 1개월이 초과하는 경우 사용하지 않는다').
                # 뒤 문장에만 있는 보관 장소·차광은 앞 조건에 더한다 (#198 리뷰: 순서가 바뀌면 '실온에서 빛을 피해 보관'이 빠졌다).
                # 냉장 여부는 같은 조건의 열쇠라 실온과 냉장이 섞이지 않는다
                same = next(e for e in s["events"] if _same_event(ev, e))
                for k in ("room", "light", "store"):
                    same[k] = same.get(k, False) or ev[k]
            else:
                s["verbatim"].append(c)
            continue
        if NOT_STORAGE.search(c) or re.search(r"원인이\s*될|바람직하지", c):
            # 설명 문장(사고·품질 저하의 원인 등): 원래 용기·꼭 닫기 지시만 읽고, 그 안의 '빛으로 인한 변색' 같은 말은 조건으로 읽지 않음
            if re.search(r"다른\s*용기|원래(의)?\s*용기", c):
                s["original"] = True
            if re.search(r"꼭\s*닫", c):
                s["airtight"] = True
            if not re.search(r"\d+\s*(℃|°C)|냉장|실온|건조|차광", c):
                continue
        if QUALITY.search(c):
            s["quality"] = True
            continue
        known = False
        for t in _temp(c):
            if t not in s["temps"]:
                s["temps"].append(t)
            known = True
        for flag, rx in (
            ("room", r"실온|상온"),
            ("cool", r"서늘"),
            ("dry", r"건조|습기|방습"),
            ("light", r"차광|빛|직사광선|암소"),
            ("airtight", r"기밀|밀폐|밀봉|꼭\s*닫"),
            ("original", r"원래(의)?\s*용기|다른\s*용기"),
            ("no_freeze", r"얼리지|냉동하지|동결"),
        ):
            if re.search(rx, c):
                s[flag] = True
                known = True
        if nf:
            s["no_fridge"] = True
            known = True
        elif re.search(r"냉장", c):
            s["fridge"] = True
            known = True
        if re.search(r"(?<!하지 )보관|보존", c) and not known:
            known = "보관" in c and not DUR.search(c) and not re.search(r"\d", c)
        if not known:
            s["verbatim"].append(c)
    return s


def _same_event(a: dict, b: dict) -> bool:
    """같은 시점·기간·관계·보관 장소의 시점 조건 (원문 두 곳에 같은 뜻이 적힌 것)."""
    keys = ("kind", "dur", "rel", "fridge", "immediate")
    return all(a[k] == b[k] for k in keys)


def _temps_dedup(temps: list[str]) -> list[str]:
    out, tops = [], set()
    for t in temps:
        top = re.findall(r"(\d+)℃", t)[-1]
        # 'N℃ 이하'와 같은 윗값의 범위(1~N℃)는 같은 조건으로 봄. 아랫값이 다른 범위는 둘 다 남김
        if any(top == tp and ("이하" in t or "이하" in o or t == o) for tp, o in tops):
            continue
        tops.add((top, t))
        out.append(t)
    return out


def render(s: dict, route_oral: bool = True) -> str:  # noqa: C901
    """조건 구조 → 쉬운 말. 정해진 틀만 씀. 시점 문장은 TERMS로 시작해 '먹이기 시작' 같은 말이 들어갈 수 없음."""
    parts = []
    temps = _temps_dedup(s["temps"])
    lead = (
        ("원래 용기에 " if s["original"] else "")
        + ("뚜껑을 꼭 닫아 " if s["airtight"] else "")
        + ("빛을 피해 " if s["light"] else "")
    )
    if s.get("frozen"):
        place = "냉동실"
    elif s["fridge"] and (not temps or temps == ["2~8℃"]):
        place = "냉장고(2~8℃)"
    elif temps:
        t = " 또는 ".join(temps)
        place = f"실온({t})" if s["room"] and "~" in temps[0] else t
    elif s["room"]:
        place = "실온"
    else:
        place = ""
    adj = " ".join(
        x
        for x, ok in (
            ("서늘하고", s["cool"] and s["dry"]),
            ("서늘한", s["cool"] and not s["dry"]),
            ("건조한", s["dry"]),
        )
        if ok
    )
    if place and adj:
        parts.append(f"{lead}{place}의 {adj} 곳에 보관해요.")
    elif place:
        parts.append(f"{lead}{place}{'에' if place.startswith(('냉장고', '냉동실')) else '에서'} 보관해요.")
    elif adj:
        parts.append(f"{lead}{adj} 곳에 보관해요.")
    elif lead:
        parts.append(f"{lead.strip()} 보관해요.")
    if s["no_fridge"]:
        parts.append("냉장고에 넣지 마세요.")
    if s["no_freeze"]:
        parts.append("얼리지 마세요.")
    for ev in s["events"]:
        head = TERMS[ev["kind"]]
        if ev["kind"] in ("single_use", "after_treatment"):
            parts.append(f"{head} 버려요.")
            continue
        dur = ev["dur"]
        verb = ev["verb"] if ev["verb"] != "USE" else ("먹여요" if route_oral else "써요")
        if ev["kind"] == "diluted" and verb == "보관해요" and not dur:
            verb = "먹여요" if route_oral and "복용" in ev.get("src", "") else "써요"
        # 시점 뒤 보관 장소가 바뀌는 원문('개봉한 후에는 실온에서 차광보관하고 1개월이 지나면 사용하지 않는다')은
        # 장소를 먼저 말한다 (예전: 기간만 남고 '실온 보관'이 빠져 냉장 보관만 보였다, H3 점안액)
        place = ""
        if ev.get("store") and not ev["fridge"] and (ev.get("room") or ev.get("light")) and verb != "보관해요":
            place = ("실온에서 " if ev.get("room") else "") + ("빛을 피해 " if ev.get("light") else "") + "보관하고, "
        neg = "먹이지" if verb == "먹여요" else "쓰지"
        if ev.get("multi"):
            head = "여러 번 쓰는 용기는 " + head
        if ev["fridge"]:
            body = (
                ("바로 " if ev["immediate"] else "")
                + "냉장고(2~8℃)에 넣어"
                + (
                    f" 최대 {dur}까지 보관할 수 있어요"
                    if ev["max"] and dur
                    else (f" {dur} 동안 보관해요" if dur else " 보관해요")
                )
            )
        elif ev["rel"] == "after_bad" and dur:
            body = place + f"{dur}{_josa(dur, '이', '가')} 지나면 {neg} 마세요"  # 14일이·4주가 (받침으로 고름)
        elif dur and verb == "보관해요":
            body = ("실온에서 " if ev.get("room") else "") + f"{dur} 동안 보관해요"
        elif dur:
            body = place + f"{dur} 안에 {verb}"
        elif ev["immediate"]:
            body = (
                "바로 " + ("먹이고" if verb == "먹여요" else "쓰고") + (", 남은 약은 버려요" if ev["discard"] else "")
                if ev["discard"]
                else "바로 " + ("먹여요" if verb == "먹여요" else "써요")
            )
        else:
            body = "원문대로 다뤄요"
        parts.append(f"{head} {body}.")
    if s.get("no_shake"):
        degrees = s.get("no_shake_degrees") or [""]
        degree = "" if "" in degrees else degrees[0]
        parts.append(f"{degree} 흔들지 마세요." if degree else "흔들지 마세요.")
    if s["quality"]:
        parts.append("색이 변하거나 뿌옇게 된 약은 쓰지 마세요.")
    for v in s["verbatim"]:
        parts.append(f"(설명서: {v.strip()})")
    return re.sub(r"\s+", " ", " ".join(parts)).strip()


# ---------------------------------------------------------------- 앞뒤 대조 (코드만으로 확인 가능한 부분)
# ---------------------------------------------------------------- 처방 제품 식별·원문
def identify(med: dict[str, Any]) -> dict[str, Any]:
    """처방 제품 식별: identified(같은 제품 판단 + 후보 1개 + 이름·보험코드 충돌 없음) | conflict | ambiguous."""
    from app.services.guide.permit_ingredient_index import default_permit_index, is_same_product_lookup, name_key

    permit = default_permit_index()
    _, items, how = permit.lookup(med)
    seqs = sorted({i.item_seq for i in items})
    code = re.sub(r"\D", "", str(med.get("insurance_code") or ""))
    picked = str(med.get("item_seq") or "").strip()
    code_items = sorted({i.item_seq for i in permit.by_edi.get(code, [])}) if code else []
    name_items = sorted({i.item_seq for i in permit.by_name.get(name_key(med.get("name") or ""), [])})
    conflict = bool(not picked and code_items and name_items and not set(code_items) & set(name_items))
    same = is_same_product_lookup(med, how) and len(seqs) == 1 and not conflict
    state = "conflict" if conflict else ("identified" if same else "ambiguous")
    return {"state": state, "item_seq": seqs[0] if same else None}


def permit_sources(seq: str) -> Any:
    from app.services.guide import unreviewed_drug_reference as ur

    known, src = ur.default_prefetched().lookup(seq)
    if not known and ur.lookup_enabled():  # 미리 받은 파일에 없으면 식약처 API (키가 있을 때만)
        src = ur.fetch_sources(seq, attempts=1)
    return src


REVIEWED_SAME = "[출처:"
OTHER_PRODUCT = "(같은 성분의 다른 제품 정보"
STORAGE_CONFLICT_REASON = (
    "약봉투 보관 안내와 허가 정보의 보관 조건이 달라요. 받은 약을 어떻게 보관할지 약사에게 확인해 주세요."
)
ORAL_FORMS = ("시럽", "정", "캡슐", "산제", "건조시럽", "액")


def official_storage_texts(med: dict[str, Any], ref: str) -> list[str]:
    """보관 근거가 허가 원문이고 제품이 정해진 약 → 보관 글들. 아니면 []."""
    if med.get("storage"):
        return []
    idf = identify(med)
    if idf["state"] != "identified":
        return []
    if ref.startswith(REVIEWED_SAME) and OTHER_PRODUCT not in ref:
        return []  # 같은 제품 검수 문서 → 검수자 문장 유지
    src = permit_sources(idf["item_seq"])
    return sources_text(src) if src else []


def apply_permit_storage(
    guide: dict[str, Any], medications: list[dict[str, Any]], references: dict[int, str]
) -> dict[str, Any]:
    """service.drop_unsupported_storage 뒤: 위 조건의 약은 카드 보관 칸을 허가 원문 조건 문장으로 정한다."""
    by = {m["medication_id"]: m for m in medications}
    for card in guide.get("medications", []):
        m = by.get(card.get("medication_id"))
        if not m:
            continue
        texts = official_storage_texts(m, references.get(m["medication_id"], "") or "")
        if not texts:
            continue
        oral = (m.get("route") or "내복") in ("내복", "경구") or (m.get("dosage_form") or "") in ORAL_FORMS
        text = render(parse(texts), route_oral=oral)
        if text:
            card["storage"] = text
    return guide


def bag_conflict(bag: str, s: dict[str, Any]) -> str | None:
    """약봉투 보관 낱말 vs 허가 조건. 반대일 때만 이유. 확실하지 않은 조합(냉장 vs 실온만)은 켜지 않는다."""
    from app.services.guide.storage_wording import bag_storage_words

    w = bag_storage_words(bag)
    made_fridge = any(e["kind"] == "made" and e["fridge"] for e in s["events"])
    if "냉장" in w and s["no_fridge"]:
        return "약봉투는 냉장, 허가 정보는 냉장 금지"
    if ("실온" in w or "냉장 금지" in w) and s["fridge"] and not s["temps"]:
        return "약봉투는 실온·냉장 금지, 허가 정보는 냉장"
    if ("실온" in w or "냉장 금지" in w) and made_fridge:
        return "약봉투는 실온·냉장 금지, 허가 정보는 물을 넣어 만든 뒤 냉장"
    return None


def bag_storage_conflict_reason(med: dict[str, Any]) -> str | None:
    """약봉투 보관 칸(storage)이 있는 약: 허가 보관 조건과 반대면 약사 확인 이유. med는 정규화한 약."""
    bag = med.get("storage")
    if not bag:
        return None
    idf = identify(med)
    if idf["state"] != "identified":
        return None
    src = permit_sources(idf["item_seq"])
    if not src:
        return None
    return STORAGE_CONFLICT_REASON if bag_conflict(bag, parse(sources_text(src))) else None
