"""주의·먹이는 방법 칸을 문장 단위로 다루는 공통 규칙. 특정 약 이름은 쓰지 않는다.

후처리 단계들이 칸(여러 문장)을 통째로 버리거나, 문장 하나만 빼서 생기던 문제를 한곳에서 막는다.
keep_safety     칸에서 뺄 문장이 있을 때, 그 문장과 그 문장에 기대는 문장만 빼고 같은 칸의 다른 안전 정보는 남긴다.
keep_clauses    근거 없는 요령이 든 문장에서 그 절만 빼고, 같은 문장에 이어 쓴 다른 안내('물을 충분히 마시고')는 남긴다.
as_condition    아이 정보에 없는 질환을 '있으므로'라고 단정한 말을 '있으면'으로 되돌린다 ('신장 질환' → '신부전이 있으므로').
drop_orphans    앞 문장이 빠졌는데 '이런 증상이 있으면 …'처럼 앞 문장을 가리키는 LLM 문장만 남았으면 뺀다.
drop_meta       보호자에게 하는 말이 아니라 작성 지시·자료에 대한 말('…는 말 대신', '이 조건은 적용하지 않아요')과,
                나이만 보고 약이 맞다고 판단하는 말('이 아이 나이에 맞는 약이에요')을 뺀다.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from typing import Any

from app.services.guide import taboo_notice as tn
from app.services.guide.allergy_class_label import MEMO_FAMILY
from app.services.guide.polite_ending import polite

# 앞 문장을 가리켜야 뜻이 통하는 문장 첫머리
REFERS_BACK = re.compile(
    r"^(?:이런|이러한|그런|그러한|이때|그때|이럴|그럴|이렇게|그러면|(?:이|그|해당)\s*(?:경우|증상|반응|때|상태|문제)(?![가-힣]*\s*없))"
)
SAFETY_ACTION = re.compile(r"멈추|멈춰|중단|중지|진료|응급|병원|119")
_WHEN = re.compile(r"(?:면|거나|때|때는|때에는|경우|경우에는)(?:\s|,)")
# 나이 조건에 기대는 말이 있으면 혼자서 뜻이 통한다고 보지 않는다
_AGE_TALK = re.compile(r"이 아이|나이|연령|해당|이 기준|이 조건|\d+\s*(?:세|살|개월)")
_NOT_THIS_CHILD = re.compile(
    r"^(?:하지만\s*)?이 아이(?:는|에게는)\s*[^,.]{0,20}해당(?:하지|되지|사항이)\s*(?:않|없)(?:지만|으니|으므로|으나|고),?\s+"
)


_CONTRAST = re.compile(r"^(?:다만|하지만|그러나|그래도|단),?\s+")  # 앞 문장이 빠지면 이을 말이 없다


def _n(text: str) -> str:
    return re.sub(r"[\W_]", "", text or "")


def stands_alone(sentence: str) -> bool:
    """앞뒤 문장 없이도 뜻이 통하는 안전 문장인가 (증상·상황 → 멈추기·진료, 또는 쓰지 말라는 문장)."""
    if REFERS_BACK.match(sentence) or _AGE_TALK.search(sentence):
        return False
    return bool(_WHEN.search(sentence) and SAFETY_ACTION.search(sentence)) or bool(tn.TABOO_FORM.search(sentence))


# 무엇을 확인하라는지 앞 문장이 있어야 아는 말 ('먹이기 전에 꼭 확인해 주세요', '반드시 약사와 상의해요')
_ASK_ONLY = re.compile(r"(?:확인|상의|상담|문의|물어|알려|알리)[^.]{0,14}\.?$")
# 몸에 생기는 일이나 쓰는 방법의 위험을 말하는 문장. 증상 → 행동 꼴이 아니어도 안전 정보다
_RISK = re.compile(
    r"영향|위험|부작용|생길 수|나타날 수|나타나기 쉬|생기기 쉬|늘 수|커질 수|강해질 수|약해질 수|얇아|억제|흡수"
)


def _keeps_meaning(sentence: str) -> bool:
    """뺀 문장이 없어도 뜻이 남는 문장인가: 혼자 읽히는 안전 문장이거나, 앞 문장을 가리키지 않고 위험을 말하는 문장."""
    if stands_alone(sentence):
        return True
    leans = REFERS_BACK.match(sentence) or _AGE_TALK.search(sentence) or _ASK_ONLY.search(sentence)
    return not leans and bool(_RISK.search(sentence))


def keep_safety(cell: str, bad: Callable[[str], bool]) -> str:
    """bad인 문장이 없으면 칸 그대로. 있으면 그 문장과 그 문장에 기대는 문장을 빼고 나머지 안전 정보를 남긴다 (없으면 '')."""
    sents = tn.sentences(cell)
    if not any(bad(s) for s in sents):
        return cell
    rest = (_CONTRAST.sub("", _NOT_THIS_CHILD.sub("", s)) for s in sents if not bad(s))
    return " ".join(s for s in rest if _keeps_meaning(s))


# '…먹고, …' / '…말고 …'로 이은 절. '먹고 나서'처럼 한 동작을 말하는 곳에서는 나누지 않는다
_CLAUSE = re.compile(r"(?<=고)(?<!연고),?\s+(?!나서|나면|난|있|싶|나[^가-힣])")
# 어느 약에나 쓰는 말. 이것만 겹쳐서는 공식 안내와 같은 내용이라고 볼 수 없다
_COMMON = re.compile(
    r"^(?:먹|마시|마셔|복용|사용|투여|바르|발라|넣|약[을은이]|이약|아이|소아|환자|보호자|경우|함께|주세|마세|해요|하고|있|없|않|때|뒤|후|전|정해|처방|그대로|바로|꼭|잘)"
)


def grounded(clause: str, official: str) -> bool:
    """이 안내의 알맹이 낱말(둘 이상) 3분의 2 이상이 공식 글의 한 문장 안에 있는가."""
    words = {w[:2] for w in re.findall(r"[가-힣]{2,}", clause) if not _COMMON.match(w)}
    return len(words) >= 2 and any(
        sum(w in s for w in words) * 3 >= len(words) * 2 for s in re.split(r"(?<=다)\.\s*|\n", official)
    )


def _polite(stem: str) -> str | None:
    """'…물과 함께 먹' → '…물과 함께 먹어요'. 불규칙 용언('붓' → '부어요')까지 polite_ending이 맡는다."""
    return polite(stem)


def keep_clauses(
    sentence: str, bad: Callable[[str], bool], official: str, backed: Callable[[str], bool] | None = None
) -> str:
    """bad인 절만 빼고 공식 글에 근거가 있는 절을 남긴다. 나눌 수 없거나 남는 절에 근거가 없으면 ''.
    backed: 낱말 대조(grounded) 대신 뜻으로 근거를 확인하는 함수 (예: 허가 원문이 같은 요령을 말하는가)."""
    if not bad(sentence):
        return sentence
    parts = _CLAUSE.split(sentence.strip())
    good = [p for p in parts if not bad(p) and (grounded(p, official) or (backed is not None and backed(p)))]
    if len(parts) < 2 or not good:
        return ""
    if good[-1] is not parts[-1]:
        end = _polite(good[-1][:-1])
        if not end:
            return ""
        good[-1] = end + "."
    return ", ".join(good)


# '신부전이 있으므로', '천식이 있으니', '신장 질환이 있으므로'처럼 이 아이에게 그 병이 있다고 단정하는 말.
# 앞의 띄어 쓴 낱말 두 개까지 함께 잡는다 ('신장 질환'을 '질환'으로만 보던 것, #166 리뷰)
_HAS_DISEASE = re.compile(
    r"(?<![가-힣])(?P<pre>(?:[가-힣]+\s){0,2})"
    r"(?P<name>[가-힣]*(?:부전|질환|장애|증후군|불내증|불내성|궤양|간염|신염|천식|뇌전증|간질|당뇨병?|고혈압|심장병|결핍증?))"
    r"(?P<note>\s?\([^()]*\))?(?P<josa>이|가)\s?있(?:으므로|으니|는데|어서|기 때문에)(?=[\s,])"
)
# 이 말만으로는 어느 병인지 알 수 없다: 앞 낱말('신장 질환'·'간 기능 장애')까지 봐야 한다
_GENERIC_DISEASE = frozenset(("부전", "질환", "장애", "증후군", "불내증", "불내성", "궤양", "결핍", "결핍증"))
# 어느 장기·병인지 말해 주지 않는 앞 낱말: '간 기능 장애'와 '신장 기능 장애'는 '기능 장애'만으로 같다고 볼 수 없다
_GENERIC_WORD = frozenset(("기능", "이상", "계통", "관련", "기저", "질환", "장애"))
# 조사·어미로 끝나는 낱말은 병 이름이 아니다 ('아이는 천식이', '먹으면 간 질환이')
_NOT_NAME_WORD = re.compile(r"(?:은|는|이|가|을|를|에|도|의|와|과|로|고|며|면|서|만|요|니|데|게|지|며|나)$")


# 메모 토막이 '지금 아이에게 있는 병'이 아님: 없음·아님, 의심·검사 중, 지난 병, 가족 병 ('신장 질환 없음', '천식 의심',
# '과거 천식 병력', '가족이 천식'). 이런 토막은 병이 있다는 근거로 쓰지 않는다 (있으면 → '있으면'으로 바꿀 뿐이라 빼는 쪽이 안전)
_MEMO_NOT_NOW = re.compile(
    r"없[음다어고는었]|없$|아니|아님|음성|정상|부인|의심|가능성|추정|검사\s?중|확인\s?중|같[아다음은]|듯|\?"
    r"|과거|예전|이전에|어릴\s?때|병력|완치|나았|다\s?나|치료\s?(?:끝|종료)"
)


def _current_memo(patient: str) -> str:
    """아이 메모에서 지금 있다고 적은 토막만 (쉼표·마침표·줄바꿈 등으로 나눈 토막마다 본다)."""
    parts = re.split(r"[,，/、;.\n]+", patient or "")
    return " , ".join(c for c in parts if not _MEMO_NOT_NOW.search(c) and not MEMO_FAMILY.search(c))


def _in_patient(words: list[str], patient: str) -> bool:
    """낱말들이 아이 메모에 그 순서로, 낱말 첫머리부터 있는가 (띄어쓰기는 상관없다: '신장질환' = '신장 질환').
    '장 질환'은 '신장 질환' 안에 있어도 다른 병이다."""
    chars = "".join(words)
    return bool(chars) and bool(re.search(r"(?<![가-힣])" + r"\s?".join(map(re.escape, chars)), patient or ""))


def _disease_known(m: re.Match[str], patient: str) -> bool:
    """아이 메모에 있는 병인가. 앞 낱말 하나 이상과 함께 메모에 있으면 같은 병이다 ('중증 신장 질환' ↔ '신장 질환').
    '천식'·'신부전'처럼 그 말만으로 병이 정해지면 앞 낱말('중증')은 없어도 된다. '질환'처럼 넓은 말은 앞 낱말이 없을 때만
    그 말로 비교한다 (예전과 같다)."""
    words: list[str] = []
    for w in reversed(m["pre"].split()):
        if _NOT_NAME_WORD.search(w):
            break
        words.insert(0, w)
    name = m["name"]
    chains = [words[i:] + [name] for i in range(len(words)) if not set(words[i:]) <= _GENERIC_WORD]
    if name not in _GENERIC_DISEASE or not words:
        chains.append([name])
    current = _current_memo(patient)
    return any(_in_patient(c, current) for c in chains)


def as_condition(text: str, patient: str) -> str:
    """아이 정보(증상·병명 메모)에 없는 질환을 단정하면 조건으로 되돌린다. 병 이름끼리 같은지(동의어)는 판단하지 않는다."""

    def fix(m: re.Match[str]) -> str:
        if _disease_known(m, patient):
            return m[0]
        return f"{m['pre']}{m['name']}{m['note'] or ''}{m['josa']} 있으면"

    return _HAS_DISEASE.sub(fix, text)


def keep_safety_all(cautions: list[str], bad: Callable[[str], bool]) -> list[str]:
    return [x for c in cautions if (x := keep_safety(c, bad))]


def llm_predecessors(answer: Any) -> dict[Any, dict[str, str]]:
    """LLM 원답에서 앞 문장을 가리키는 문장 → 같은 칸의 바로 앞 문장 (약마다)."""
    out: dict[Any, dict[str, str]] = {}
    if isinstance(answer, str):
        try:
            answer = json.loads(answer)
        except json.JSONDecodeError:
            return out
    for card in (answer.get("medications") if isinstance(answer, dict) else None) or []:
        if not isinstance(card, dict):
            continue
        for field in ("how_to_give", "cautions"):
            for cell in card.get(field) or []:
                sents = tn.sentences(cell) if isinstance(cell, str) else []
                for before, s in zip(sents, sents[1:], strict=False):
                    if REFERS_BACK.match(s):
                        out.setdefault(card.get("medication_id"), {})[_n(s)] = before
    return out


def _same(a: str, b: str) -> bool:
    """후처리가 낱말을 조금 바꿨어도 같은 문장인가 (글자쌍 절반 이상)."""
    x, y = _n(a), _n(b)
    pairs = {x[i : i + 2] for i in range(len(x) - 1)}
    return bool(pairs) and sum(p in y for p in pairs) / len(pairs) >= 0.5


def drop_orphans(guide: dict[str, Any], before: dict[Any, dict[str, str]]) -> None:
    """LLM이 쓴 앞 문장이 바로 앞에 없으면 그 문장을 가리키는 문장을 뺀다. 먹이는 방법 칸은 비우지 않는다."""
    for card in guide.get("medications") or []:
        known = before.get(card.get("medication_id")) or {}
        if not known:
            continue
        for field in ("how_to_give", "cautions"):
            cells = []
            for cell in card.get(field) or []:
                kept: list[str] = []
                for s in tn.sentences(cell):
                    need = known.get(_n(s))
                    if need is None or (kept and _same(need, kept[-1])):
                        kept.append(s)
                if kept:
                    cells.append(" ".join(kept))
            if cells or field == "cautions":
                card[field] = cells


# '1정씩 먹는다는 말 대신, 아침에 먹어요' → '아침에 먹어요'
_INSTEAD = re.compile(r"^[^.]*?(?:말|표현|문장|문구)\s*대신(?:에)?,?\s*")
# 문장 속 괄호로 붙은 작성 메모 '(이 문장은 용량 숫자를 빼고 씁니다)'
_NOTE = re.compile(r"\s*\(\s*※?\s*이\s*(?:문장|표현|문구)(?:은|는|을|를)\s[^()]*\)")
_ACCORDING = re.compile(r"^참[고조]\s*(?:자료|정보)에\s*(?:따라|따르면),?\s*")
_META = re.compile(
    r"이\s*(?:문장|조건|항목|규칙|문구)(?:은|는)\s[^.]*(?:적용|해당|쓰지|넣지|않|없)|나이와는?\s*(?:관계|상관)없는\s*내용"
)
# 허가 용법의 나이 범위를 보고 '맞는 약'이라고 판단하는 말 (확인해 달라는 말은 아님)
_FITS = re.compile(
    r"(?:이\s*아이|아이)[^.]{0,20}(?:에게|나이에|연령에)\s*맞는\s*(?:약|나이|연령|용량)(?:이에요|입니다|이라|이니)"
    r"|^이\s*아이는\s*해당(?:하지|되지)\s*않(?:으니|으므로|아)\s*처방(?:대로|받은)"
    r"|이\s*아이는\s*(?:해당\s*(?:나이|연령)|만?\s*\d+\s*(?:세|살|개월))[^.]{0,12}(?:이니|이므로|이라)\s*처방"
)


def clean_meta(text: str) -> str:
    out = []
    for s in tn.sentences(_NOTE.sub("", text)):
        if _META.search(s) or _FITS.search(s):
            continue
        s = _ACCORDING.sub("", _INSTEAD.sub("", s)).strip()
        if s:
            out.append(s)
    return " ".join(out)


def drop_meta(guide: dict[str, Any], how_fallback: Callable[[dict[str, Any]], str]) -> None:
    for card in guide.get("medications") or []:
        for field in ("how_to_give", "cautions"):
            items = card.get(field) or []
            out = [x if "“" in x else clean_meta(x) for x in items]  # 허가 원문 인용은 건드리지 않는다
            out = [x for x in out if x]
            if out != items:
                card[field] = out or ([how_fallback(card)] if field == "how_to_give" else [])
