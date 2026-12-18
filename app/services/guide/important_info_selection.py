"""식약처 원문(검수 전) → LLM 참고자료: 칸 순서가 아니라 정보의 중요도로 고른다. unreviewed_summary.summarize가 부른다.

예전 방식은 칸마다 글자 수를 정해 위에서부터 채웠다. 그래서 앞 칸이 자리를 다 쓰고, 이상반응·경고·일반 주의 안에 있는
'이런 증상이면 중지'와 조제 후 보관·흔들기가 빠졌고, '중단'이라는 낱말만 든 문장이 안전 칸을 차지했다.

  1) 모든 단락을 문장으로 나눈다. 한 단락에 다른 단락이 이어 붙어 있으면 제목을 보고 다시 나눈다.
     '이러한 …', '다만 …'처럼 앞 문장이 있어야 뜻이 통하는 문장은 앞 문장과 한 묶음으로만 쓴다.
  2) 문장마다 종류를 정한다 (단락 제목이 아니라 내용으로): 금기 · 즉시 조치(증상+중지) · 초기 증상 · 나이 조건 ·
     보관·취급 · 사용 주의 · 중대한 반응 · 흔한 부작용.
  3) 다른 제형('정제에 한함')·성인에게만 해당하는 문장은 뺀다. 아이 나이·알레르기를 알면 해당하는 문장을 먼저 고른다.
  4) 전체 글자 수 안에서 값(중요도 − 같은 종류를 이미 고른 수 − 길이)이 큰 문장부터 담는다. 종류별 고정 글자 수는 없다.
     예전에 알려 주던 위험(반응 이름·'오래 쓰면 …' 같은 조건부 위험)이 빠졌을 때만 그 문장을 덧붙여 길이를 늘린다.
  5) 문장은 자르지 않는다. 효능·이상반응처럼 쉼표로 이어진 목록만 항목 경계에서 줄인다.
특정 약 이름은 쓰지 않는다. 중요도 순서는 전문가 검토 전 제안 기준이다.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from typing import Any

from app.services.guide import important_permit_sentences as ips
from app.services.guide import unreviewed_summary as us
from app.services.guide.permit_document_sections import CAREFUL, SKIP_WORDS, category_of

USE_FIELD = "사용 주의"
FIELD_ORDER = (
    "효능",
    "연령 금기(DUR)",
    "투여 금기",
    "소아",
    us.STOP_FIELD,
    "경고",
    "주의(e약은요)",
    "보관",
    USE_FIELD,
    us.SE_FIELD,
)

# ------------------------------------------------------------------ 1) 단락·문장 나누기

_HEADING = re.compile(
    r"(?:^|(?<=[.。)다함음것]\s)|(?<=\s))(?P<no>\d{1,2})\.\s?(?P<title>경고|다음[^.:]{0,25}하지\s?말\s?것|신중히\s?투여[^.:\d]{0,8}|이상반응|부작용|"
    r"일반적\s?주의|상호작용|임부[^\d:.]{0,20}투여|소아[^\d:.]{0,6}투여|고령자[^\d:.]{0,6}투여|과량투여[^\d:.]{0,8}|"
    r"적용상의\s?주의|보관\s?및\s?취급[^\d:.(]{0,10}|임상검사[^\d:.]{0,12})(?P<form>\s?\([^()]{2,20}한함\.?\))?\s?[.]?:?\s(?!\s?항)"
)
_MARK = re.compile(r"\s(?=\(?\d{1,2}\)[\s가-힣A-Z])|\s(?=[①-⑳•●⦁∙])|\s(?=-\s?[^-:：.]{2,20}\s?[:：]\s)")
_SENTENCE = re.compile(r"(?<=[다함음것오요]\.)\s+|(?<=[다오]\.)(?=[^\s)])")
_XREF = re.compile(r"\s?[(（][^()（）]{0,60}(?:참조|참고)\.?\s?[)）]")
_ENGLISH = re.compile(r"\s?\((?=[^()]*[A-Za-z]{3})[A-Za-z][A-Za-z ,.'’/-]*\)")
_DOSE_PAREN = re.compile(r"\s?\([^()]*\d\s*(?:mg|㎎|mL|ml|㎖)[^()]*\)")
# 앞 문장 없이는 무엇을 가리키는지 알 수 없는 시작 말
_DEPENDENT = re.compile(
    r"^(?:이러한|이런|위와\s같은|위의|그러한|이는|이들|이것|이 경우|이 때|이때|이와|그러나|그러므로|그럼에도|그리고|그 |하지만|물론|따라서|다만|단,|동 |또한 (?:이러한|이런|이들))"
)
_CONCESSION = re.compile(r"^(?:물론|그러나|하지만|다만|단,)")  # 앞 문장의 단서라서 증상 이름이 있어도 혼자 쓰지 않는다
_SHORT_DEPENDENT = re.compile(r"^(?:또한|특히|대부분|일부)")

# ------------------------------------------------------------------ 2) 종류

_HALT = r"(?:투여|사용|복용|투약|치료|약물\s?투여|이\s?약)[을를의은]?\s?(?:즉시\s?|즉각\s?|일시\s?)?(?:중지|중단)"
ACTION = re.compile(
    _HALT + r"\s?(?:하(?:고|며|여야|도록|십시오|세요|는\s?등)|한다|한\s?후|해야|할\s?것|시키고|을?\s?고려)|"
    r"(?:즉시|즉각)\s?(?:투여를?|사용을?|복용을?|이\s?약)?[^.]{0,20}(?:중지|중단|의사|의료|진료|치료|처치|알리|상의|씻|평가|응급)|"
    r"(?:의사|의료인|전문가|전문의)[^.]{0,12}(?:상의|상담|보고|알리|연락|진료|도움)"
)
# 멈춘 뒤의 경과·연구 이야기는 조치가 아니다
_NOT_ACTION = re.compile(
    r"(?:중단|중지)\s?(?:후|하면|했|하였|된|되|으로|에\s?의해|시에?|에서|한\s?환자)|중단율|용량을\s?감소|정자|금단"
)
EARLY = re.compile(
    r"초기\s?증상|전구\s?증상|최초\s?증상|선행될|에\s?앞서|징후\s?및/?(?:또는)?\s?증상|증상\s?및\s?징후|암시하는\s?증상|행동의?\s?변화[^.]{0,40}(?:관찰|모니터|주의|알리)"
)
FATAL = re.compile(r"호흡\s?억제|혼수|치명|사망|생명을\s?위협|자살|영구적|실명|심각한|중대한|중증|쇼크|쇽|아나필락시")
CHILD_FATAL = re.compile(r"자살|사망|치명|호흡\s?억제|생명을\s?위협")
SIGN = re.compile(
    r"발진|두드러기|가려움|물집|점막|발열|구토|구역|설사|복통|복부\s?통증|혈변|흑색변|토혈|황달|갈색뇨|권태|무력|식욕\s?(?:부진|감퇴)|"
    r"호흡\s?곤란|천명|숨참|쌕쌕|어지러움|졸음|졸림|기면|경련|발작|두통|출혈|멍|시야|시력|시각|청력|이명|불안|초조|흥분|공격성|환각|"
    r"부종|부기|창백|식은땀|발한|의식|인두통|인후통|청색증|가슴\s?통증|흉통|심계항진|부정맥|근육통|쇠약|홍반|충혈|체온하강|허탈|냉각|불쾌감|통증|과민|고열|경직|강직|빈맥|정신\s?상태|착란|혼수|호흡\s?억제|갈증|다뇨|빈뇨|안압|안통"
)
# 보호자·환자에게 직접 하는 말은 안내에 바로 쓰인다
TO_FAMILY = re.compile(r"보호자|부모|가족|환자는\s|환자에게\s?(?:알|설명|지도|교육)|환자와")
# 갑자기 끊으면 위험하다는 말 (조치가 '중단'이 아니라 그 반대다)
ABRUPT = re.compile(
    r"(?:갑자기|갑작스|급격|급속|급하게|급히|빠른)[^.]{0,20}(?:중단|중지|감량|감소|끊|줄)|(?:중단|중지)하지\s?(?:않아야|말)"
)
_ABRUPT_HARM = re.compile(r"금단|반동|악화|발작|천천히|서서히|점차|점진|위험|재발|말\s?것|않")
TOPICS = {
    "쇼크": re.compile(r"쇼크|쇽|아나필락"),
    "발진·두드러기": re.compile(r"두드러기|발진|과민\s?(?:반응|증)|혈관\s?부종"),
    "피부": re.compile(r"스티븐스|표피|물집|수포|박리|피부\s?(?:반응|발현|점막|이상)"),
    "광과민": re.compile(r"광과민|광독성"),
    "감염·피부 위축": re.compile(r"감염증|칸디다|진균|(?:2차|이차)\s?감염|피부\s?위축"),
    "간": re.compile(r"간\s?(?:염|손상|기능|부전|장애|독성|질환)|황달"),
    "혈액": re.compile(r"무과립|혈소판|백혈구|골수|빈혈"),
    "장염": re.compile(r"대장염|설사"),
    "위장관 출혈": re.compile(r"위장관|궤양|흑색변|토혈"),
    "발작": re.compile(r"발작|경련"),
    "자살·행동": re.compile(r"자살|행동|불안|공격성"),
    "추체외로": re.compile(r"추체외로|운동\s?(?:장애|이상)|악성\s?증후군"),
    "의식": re.compile(r"의식|혼수"),
    "심장": re.compile(r"심부전|부정맥|심혈관|QT|심근"),
    "호흡": re.compile(r"호흡|천식|기관지"),
    "눈·귀": re.compile(r"시각|시력|시야|청력|안과|눈"),
    "냉장·조제 후": re.compile(r"냉장|냉소|(?:조제|현탁|용해)\s?(?:한)?\s?후"),
    "흔들기": re.compile(r"흔[들든]|진탕"),
    "췌장": re.compile(r"췌장"),
    "근육": re.compile(r"횡문근|근육통"),
}
# 의료진이 할 일(검사·용량·처치 방법)만 말하는 문장은 보호자 안내에 덜 쓰인다
_CLINICIAN = re.compile(
    r"정기적|검사를|용량|감량|모니터|감수성|내성균|에피네프린|코르티코|수액|처방의|의사는|위험성과\s?유익성|실험실|문진|구급\s?처치|피부반응\s?시험|헤모글로빈"
)
HANDLE = re.compile(
    r"흔[들든]|진탕|냉장|냉소|냉동|얼리|직사광선|습기|차광|재사용|혼탁|변색|침전|"
    r"(?:조제|현탁|용해|개봉|희석|혼합)\s?(?:한|된|하여)?\s?(?:후|뒤)|현탁액으로"
)
_HANDLE_DO = re.compile(r"보관|사용|복용|버리|피하|흔[들든]|진탕|혼합|말\s?것|마십시오|않는다")
_NOT_HANDLE = re.compile(r"광과민|노출|환자|주사|정맥|혈청|수액|반응|배합|멸균|알칼리|의료용구|손\s?세정")
USE = re.compile(
    r"운전|기계\s?조작|시력|장기간\s?(?:사용|투여|연용|복용)[^.]{0,12}(?:않|피|말)|공복|식사|식후|식전|음식|우유|(?<!약)물과|물\s?등|물이나|액체를|씹|부수(?!적)|쪼개|분쇄|눕|앉은|취침|졸음|졸림|어지러|렌즈|눈에\s?들어|"
    r"눈\s?주위|외용으로만|점안용|(?:햇빛|일광|직사광선|자외선)[^.]{0,20}(?:피하|노출)|\d+\s?(?:일|주|개월)[^.]{0,25}(?:(?:개선|호전)[^.]{0,8}(?:없|않|보이지)|악화|지속되면)"
)
CHILD = re.compile(
    r"소아|어린이|영아|유아|신생아|미숙아|청소년|\d+\s?개월\s?(?:미만|이하|영아|된\s?아)|(?<!\d)(?:\d|1[0-8])\s?세"
)
_ADULT = re.compile(
    r"임부|임신|수유|가임|고령|(?<![가-힣])노인|(?<!젊은 )성인(?!\s?및\s?소아)|정자|폐경|월경|전립선|발기|(?<!\d)(?:19|[2-9]\d)\s?세"
)
_STATS = re.compile(
    r"임상시험|위약|대조|명을\s?대상|명\s?중|\d+례|재심사|사용성적|약동학|메타분석|연구에서|역학|보고\s?자료|인과관계|시판\s?후|차이가\s?없"
)
_COMMON = re.compile(
    r"가장\s?(?:흔|빈번|자주|많)|주요한?\s?(?:이상|부작용)|(?<!드물게 )흔하게|흔히|빈번|자주|종종|흔한|이상의\s?빈도"
)
_LAB = re.compile(r"AST|ALT|ALP|GTP|BUN|상승|검사치|크레아티닌")
# 내용 없이 다음 글을 가리키기만 하는 머리말
_LEAD_ONLY = re.compile(
    r"다음(?:과\s?같은|의)[^.]{0,30}(?:말아야\s?한다|말\s?것|않는다|고려한다|주의한다)\.?$|^[•●⦁∙]\s?.{0,14}$"
)
_STOP_LEAD = re.compile(
    r"(?:\d\.\s)?다음과\s?같은\s?경우\s?(?:이\s?약의\s?)?[^.:]{0,12}(?:즉각|즉시)\s?(?:중지|중단)하고[^.:]{0,40}상의(?:할\s?것|하십시오|한다)\s?[.:]*"
)
_LABEL = re.compile(r"^(?:\(?\d{1,2}\)\s?|[①-⑳]\s?|-\s?)[^:：.∙]{1,25}\s?[:：]")  # '3) 소화기계 :'
_DAILY = re.compile(
    r"발진|가려움|구토|구역|오심|설사|묽은\s?변|연변|변비|복통|복부\s?(?:팽만|불쾌)|소화불량|트림|속쓰림|식욕\s?(?:부진|감[퇴소])|"
    r"구갈|입마름|구강\s?건조|졸음|졸림|어지러움|어지럼|두통|불면|피로|권태|자극감|충혈|발열|기침|콧물|시야\s?흐림|안구\s?건조|작열감|따가움|화끈|홍조|두근거림|미각|쓴맛"
)
_PROHIBIT = re.compile(r"하지\s?(?:말|마|않)|금기|안\s?된다|안된다")
_AVOID = re.compile(r"(?:투여|사용|복용|투약)[를을]?\s?피[하한해]")  # 금기 칸 밖에서 말하는 금지
_SENSITIVE = re.compile(r"과민|알레르기|쇽의\s?병력|쇼크의\s?병력")
_PATIENT_HEAD = re.compile(r"^(.{4,60}?환자)\s(?=[가-힣][^.]{40,}다\.?$)")  # '… 환자 정신질환 치료를 위해 …'의 앞부분
_REASON_PAREN = re.compile(r"\s?\([^()]{15,}다\.?\)\.?$")
_DONT = re.compile(r"(?:않는다|않도록|말\s?것|마십시오|피한다|피하|금한다)")
_CUT_OFF = re.compile(r"(?:고|며|거나|또는|및|하여|으로|에서|[,，])\s*$")
_SENTENCE_LIKE = re.compile(r"(?:다|음|함|됨|것|오|요)[.)）\s]*$")  # 제목·낱말 조각이 아닌 문장
_NUMBERS = re.compile(r"(?:\d+(?:\.\d+)?\s+){3}")
_WATCH = re.compile(r"나타날\s?수\s?있으므로[^.]{0,80}(?:주의|관찰)")

# ------------------------------------------------------------------ 3) 제형

_FORMS = {  # 문서가 쓰는 제형 말 → 제품 이름에서 찾는 글자
    "정제": r"정(?:[\d(]|$)",
    "캡슐": r"캡슐",
    "시럽": r"시럽|현탁",
    "현탁": r"시럽|현탁",
    "액제": r"액|시럽",
    "과립": r"과립|세립",
    "산제": r"산(?:[\d(]|$)|세립",
    "주사": r"주(?:[\d(]|$)|주사",
    "좌제": r"좌",
}
_FORM_LIMIT = re.compile(r"[(（]([^()（）]{1,20}?)(?:에|에만)\s?한함\.?[)）]")
_FORM_BLOCK = re.compile(r"<([^<>]{2,30})>")


def form_applies(text: str, item_name: str) -> bool:
    """'정제에 한함'·'과립제, 산제'처럼 제형을 정한 글이 이 제품에 맞는지. 어느 제형인지 모르면 맞다고 본다."""
    named = [rx for word, rx in _FORMS.items() if word in text]
    name = re.sub(r"\s", "", item_name or "")
    if not named or not any(re.search(rx, name) for rx in _FORMS.values()):
        return True
    return any(re.search(rx, name) for rx in named)


# ------------------------------------------------------------------ 자료 모양


@dataclass
class Unit:
    text: str
    field: str  # 들어갈 칸
    kind: str
    value: float
    order: tuple[int, int]
    topics: frozenset[str] = frozenset()
    tail: str = ""  # 앞 문장과 묶인 경우 자기 문장만 (앞 문장이 이미 담겼을 때 쓴다)
    lead: bool = False  # '다음 경우 즉각 중지하고 상의할 것' 단락의 항목 (머리말을 한 번 붙인다)
    covers: tuple[tuple[int, int], ...] = ()  # 이 묶음에 든 문장들 (같은 문장을 두 번 담지 않게)
    extra: bool = False  # 자리를 다투지 않고 맨 뒤에 덧붙일 병용 금기 (다른 안전 문장을 밀어내지 않게)


@dataclass
class ChildInfo:
    """선별에 쓰는 아이 정보. 모르면 None (그러면 나이·알레르기로 순서를 바꾸지 않는다)."""

    age_months: int | None = None
    allergies: tuple[str, ...] = ()


@dataclass
class Selection:
    text: str
    units: list[Unit] = field(default_factory=list)


def tidy(text: str) -> str:
    """뜻과 상관없는 글자만 뺀다: 영문 병기, '(… 항 참조)', 용량 괄호, 첨부문서 소지 안내."""
    text = _STOP_LEAD.sub(" ", us.BOILER.sub(" ", text or ""))
    for rx in (_XREF, _ENGLISH, _DOSE_PAREN):
        text = rx.sub("", text)
    return re.sub(r"\s{2,}", " ", text).strip().lstrip(":： ")


def articles_of(sections: dict[str, str], item_name: str) -> list[tuple[str, str]]:
    """[(분류, 글)]. 한 단락 안에 이어 붙은 다른 단락('… 7. 소아에 대한 투여 …')을 제목으로 다시 나눈다."""
    out: list[tuple[str, str]] = []
    for cat, text in sections.items():
        if cat == CAREFUL:  # 신중 투여 단락은 LLM 요약에 아직 넣지 않는다 (permit_document_sections.PICK 주석)
            continue
        heads = list(_HEADING.finditer(text or ""))
        starts = [0, *(h.start() for h in heads)]
        for i, a in enumerate(starts):
            body = text[a : starts[i + 1] if i + 1 < len(starts) else len(text)].strip()
            h = heads[i - 1] if i else None
            if h:
                title = h.group("title")
                if any(w in title for w in SKIP_WORDS) or not form_applies(h.group("form") or "", item_name):
                    continue
                kind = category_of(title) or "general"
                kind = "general" if kind == CAREFUL else kind  # 예전처럼 (신중 투여 분류가 생기기 전에는 general)
                body = text[h.end() : a + len(body) + 1].strip()
            else:
                kind = cat
                body = ips._TITLE.sub("", body, count=1)
            if body:
                out.extend((kind, b) for b in _form_blocks(body, item_name))
    return out


def _form_blocks(body: str, item_name: str) -> list[str]:
    """'<정제, 액제> … <과립제> …'로 나뉜 글에서 이 제품 제형의 글만."""
    marks = [m for m in _FORM_BLOCK.finditer(body) if any(w in m.group(1) for w in _FORMS)]
    if not marks:
        return [body]
    out = [body[: marks[0].start()].strip()]
    for i, m in enumerate(marks):
        if form_applies(m.group(1), item_name):
            out.append(body[m.end() : marks[i + 1].start() if i + 1 < len(marks) else len(body)].strip())
    return [b for b in out if b]


def _open_paren(t: str) -> bool:
    """괄호가 닫히지 않은 채 끝났는지. 항목 번호 '2)'의 괄호는 세지 않는다."""
    t = re.sub(r"^\(?\d{1,2}\)", "", t)
    return t.count("(") > t.count(")")


def sentences(body: str) -> list[tuple[int, str]]:
    """글 → [(항목 번호, 문장)]. 같은 항목의 문장은 번호가 같다."""
    out = []
    for i, item in enumerate(_MARK.split(tidy(body))):
        parts: list[str] = []
        for s in _SENTENCE.split(item):  # 괄호 안의 마침표에서는 나누지 않는다 ('이 성분(… 수 있다.)에 과민증 환자')
            if parts and _open_paren(parts[-1]) and ")" in s and len(parts[-1]) < 200:
                parts[-1] = f"{parts[-1]} {s}"
            else:
                parts.append(s)
        out.extend((i, s.strip()) for s in parts if len(re.sub(r"\W|\d", "", s)) >= 3)
    return out


# ------------------------------------------------------------------ 문장 → 종류·값


def _topics(t: str) -> frozenset[str]:
    return frozenset(k for k, rx in TOPICS.items() if rx.search(t))


def is_dose(t: str) -> bool:
    """용량·감량 지시. 용량은 처방이 정하므로 참고자료에 넣지 않는다."""
    return bool(ips._DOSE.search(t) or re.search(r"용량을?\s?\d|\d/\d\s?로?\s?감량", t))


# 다른 약과 함께 쓰는 것을 금하는 글. 여기 나오는 용량·기간은 복용 지시가 아니라 금기가 성립하는 조건이다
_WITH_DRUGS = re.compile(
    r"병용|함께\s?(?:사용|복용|투여)|(?:약|약물|제제)(?:\([^()]*\))?[을를][^.]{0,12}투여\s?받고\s?있는"
)
_LIST_FOLLOWS = re.compile(r"(?:병용|금기)[^.]*(?:다음과|아래와)\s?같다\.?$")  # 바로 뒤 글이 그 약 목록이다


def _recovered_combination(t: str) -> bool:
    """용량·어른 낱말이 들어 있어 통째로 버려지던 병용 금기. 이미 고르던 항목의 순서는 건드리지 않는다.
    '노인'은 약 이름('이소트레티노인') 속 글자까지 어른 말로 읽혀 버려졌다."""
    return bool(_WITH_DRUGS.search(t)) and bool(is_dose(t) or _ADULT.search(t) or "노인" in t)


def is_adult_only(t: str, taboo: bool = False) -> bool:
    if taboo:  # 금기 대상 질환은 어른에게 흔한 병이라도 남긴다. 임신·수유·고령처럼 대상이 아이가 아닌 것만 뺀다
        t = re.sub(r"전립선|폐경|월경|발기|정자", "", t)
        if _WITH_DRUGS.search(
            t
        ):  # 함께 쓰면 안 되는 약 목록: 약 하나에 붙은 단서('바데나필(75세 이상 남성)')는 그 약에만 걸린다
            t = re.sub(r"\([^()]*\)", "", t)
    return bool(_ADULT.search(t)) and not (CHILD.search(t) or _SENSITIVE.search(t) or TO_FAMILY.search(t))


def _age_value(t: str, age: int | None) -> float:
    """나이 조건이 이 아이에게 해당하면 +3, 해당하지 않는 조건만 있으면 −5. 범위('이상')가 있거나 나이를 모르면 0."""
    limits = re.findall(r"(\d+)\s?(세|개월)\s?(미만|이하)", t)
    if age is None or not limits or re.search(r"이상|[~∼～]", t):
        return 0
    unit = {"세": 12, "개월": 1}
    months = [(int(n) + (how == "이하")) * unit[u] for n, u, how in limits]  # '2세 이하'는 만 2세까지
    return 3 if age < max(months) else -5


def _allergy_value(t: str, allergies: tuple[str, ...]) -> float:
    words = [
        w
        for a in allergies
        for w in re.findall(r"[가-힣A-Za-z]{2,}", re.sub(r"알레르기|알러지|과민|반응|있음|없음", "", a))
    ]
    return 4 if any(w in t for w in words) and re.search(r"과민|알레르기|환자|함유", t) else 0


@dataclass
class _Cues:
    """문장 하나에서 종류와 값을 정할 때 보는 것들."""

    cat: str
    t: str
    first: bool
    signs: int
    extra: float  # 이 아이의 나이·알레르기에 맞는 정도
    length: float  # 길면 조금 낮춘다
    low: float  # 의료진이 할 일·조사 이야기면 낮춘다
    family: float  # 보호자에게 하는 말이면 높인다


Verdict = tuple[str, str, float]  # (칸, 종류, 값)


def classify(cat: str, t: str, first: bool, child: ChildInfo) -> Verdict | None:
    """(칸, 종류, 값). 안내에 쓰지 않을 문장은 None. 위에서부터 먼저 맞는 종류로 정한다."""
    c = _Cues(
        cat,
        t,
        first,
        signs=len(set(SIGN.findall(t))),
        extra=_age_value(t, child.age_months) + _allergy_value(t, child.allergies),
        length=-max(0, len(t) - 90) / 30,
        low=-2.0 * bool(_CLINICIAN.search(t)) - 3.0 * bool(_STATS.search(t)),
        family=1.5 * bool(TO_FAMILY.search(t)),
    )
    if cat == "contraindication":
        return _as_taboo(c)
    if cat == "stop_signs":
        study = bool(_STATS.search(t) or re.search(r"\d\s?건", t))
        return us.STOP_FIELD, "즉시 조치", 10.5 + min(c.signs, 6) * 0.6 + c.extra + c.length - 5 * study
    for rule in (_as_abrupt, _as_action, _as_early, _as_child, _as_use, _as_serious):
        if got := rule(c):
            return got
    return None


def _as_taboo(c: _Cues) -> Verdict | None:
    if not c.first and not (_PROHIBIT.search(c.t) or CHILD.search(c.t)):
        return None  # 금기 항목의 긴 설명
    # 어느 금기가 더 중요한지는 정하지 않는다(문서 순서). 과민증과 이 아이의 나이·알레르기에 걸리는 금기만 먼저 본다
    v = 10 + 3 * bool(_SENSITIVE.search(c.t)) + 2 * bool(CHILD.search(c.t)) + c.extra
    return "투여 금기", "금기", v - (0 if c.first else 1)  # 한 항목의 덧붙인 설명보다 다른 금기 항목을 먼저


def _other_steroid(t: str) -> bool:
    """함께 쓰던 다른 약(스테로이드)을 갑자기 끊는 이야기."""
    return bool(ABRUPT.search(t)) and "스테로이드" in t and "이 약" not in t


def _as_abrupt(c: _Cues) -> Verdict | None:
    if not (ABRUPT.search(c.t) and _ABRUPT_HARM.search(c.t)):
        return None
    if _other_steroid(c.t):
        return None
    v = 10.5 + bool(_PROHIBIT.search(c.t) or "천천히" in c.t)
    return "경고", "갑작스런 중단", v + c.extra + c.length + c.low / 2


def _as_action(c: _Cues) -> Verdict | None:
    if not ACTION.search(c.t) or (_NOT_ACTION.search(c.t) and not re.search(r"중단해야|중지해야|즉시", c.t)):
        return None
    fatal = bool(FATAL.search(c.t))
    if c.signs or fatal or EARLY.search(c.t) or _topics(c.t):
        v = 8.5 + min(c.signs, 7) * 0.7 + fatal + bool(CHILD.search(c.t)) + 2 * bool(us.SERIOUS_REACTION.search(c.t))
        return us.STOP_FIELD, "즉시 조치", v + c.family + c.extra + c.length
    if c.cat == "side_effects" and re.search(r"중지|중단", c.t):  # 드문 이름의 증상이라도 '나타나면 중지'는 남긴다
        return us.STOP_FIELD, "즉시 조치", 7.5 + c.extra + c.length + c.low / 2
    return None


def _as_early(c: _Cues) -> Verdict | None:
    if c.signs < 2:
        return None
    if c.cat != "side_effects" and _WATCH.search(c.t):
        v = 8.5 + min(c.signs, 4) * 0.5 + 2 * bool(CHILD.search(c.t))
        return "경고", "초기 증상", v + c.extra + c.length + c.low / 2
    if EARLY.search(c.t):
        v = 9.5 + min(c.signs, 7) * 0.7 + bool(FATAL.search(c.t)) - 1.5 * bool(_STATS.search(c.t))
        return "경고", "초기 증상", v + c.extra + c.length
    return None


def _as_child(c: _Cues) -> Verdict | None:
    if c.cat == "side_effects" or not CHILD.search(c.t):
        return None
    if c.cat != "child" and not re.search(r"투여|사용|안전성|확립|위험|나타", c.t):
        return None
    v = 10.5 + 1.5 * bool(_PROHIBIT.search(c.t) or re.search(r"안전성|신중|승인|허가", c.t))
    v += 1.5 * bool(ips._AGE.search(c.t)) - 4 * bool(re.search(r"유지요법|보조요법|체계적", c.t))
    v += 3 * bool(_STATS.search(c.t) and re.search(r"확립되었|확인되었|확립되지", c.t))
    # 소아에서 생명이 위험한 반응은 연구 이야기로 적혀 있어도 낮추지 않는다
    if CHILD_FATAL.search(_LABEL.sub("", c.t)) and not re.search(r"발생하지\s?않", c.t):
        return "소아", "소아 중대", max(v, 12) + c.extra + c.length
    return "소아", "나이 조건", v + c.extra + c.length + (0 if _PROHIBIT.search(c.t) else c.low)


def _as_use(c: _Cues) -> Verdict | None:
    """보관·취급, 경고 단락의 금기, 사용할 때 주의."""
    t = c.t
    if c.cat in ("general", "storage") and HANDLE.search(t) and _HANDLE_DO.search(t) and not _NOT_HANDLE.search(t):
        return "보관", "보관·취급", 11 + c.length
    if c.cat == "warning" and _PROHIBIT.search(t):
        return "경고", "경고 금기", 9.5 + c.extra + c.length + c.low
    if c.cat != "general":
        return None
    if USE.search(t) and not re.search(r"위세척|정맥|수혈|흡수율", t):
        whole = re.search(r"씹|부수|쪼개|분쇄|자르", t) and re.search(
            r"안\s?된다|않|말\s?것|말아야", t
        )  # 통째로 삼키는 약
        return USE_FIELD, "사용 주의", 7.5 + 1.5 * bool(whole) + c.extra + c.length + c.low
    if _DONT.search(t) and not c.low:
        return USE_FIELD, "사용 주의", 5 + c.extra + c.length
    return None


def _as_serious(c: _Cues) -> Verdict | None:
    if c.cat == "side_effects":
        # 흔한 부작용은 side_effects_text가 맡는다. 자리가 남을 때만 중대한 반응·장기 사용 위험을 담는다
        usable = (FATAL.search(c.t) or "장기간" in c.t) and not _STATS.search(c.t) and not _NUMBERS.search(c.t)
        return ("경고", "중대한 반응", 4 + c.extra + c.length) if usable else None
    rest = c.extra + c.length + c.low
    if FATAL.search(c.t) and c.cat in ("warning", "general"):
        return "경고", "중대한 반응", 6 + 1.5 * (c.cat == "warning") + min(c.signs, 4) * 0.5 + c.family + rest
    return ("경고", "중대한 반응", 5 + rest) if c.cat == "warning" else None


def _easy_units(easy: dict[str, str], has_taboo: bool, child: ChildInfo, base: int) -> list[Unit]:
    """e약은요 '경고'·'주의' 문장. '경고'를 먼저 본다. 허가 금기와 겹치는 금기 문장은 뒤로 미룬다."""
    out = []
    warned = [t for _, t in sentences(easy.get("경고", ""))]
    for j, t in enumerate([*warned, *(t for _, t in sentences(easy.get("주의", "")))]):
        if ips._DOSE.search(t) or is_adult_only(t):
            continue
        extra = _age_value(t, child.age_months) + _allergy_value(t, child.allergies)
        long = max(0, len(t) - 90) / 30
        if j < len(warned):
            kind, v = "경고 금기", 10.5
        elif ACTION.search(t) and re.search(r"즉시|중지|중단", t):
            kind, v = "즉시 조치", 10.5
        elif HANDLE.search(t) and not _NOT_HANDLE.search(t):
            kind, v = "보관·취급", 10.5
        elif re.search(r"환자|사람|경험|소아|세\s?(?:미만|이하)", t) and (_PROHIBIT.search(t) or "마십시오" in t):
            kind, v = ("덧붙인 금기", max(MIN_VALUE, 4.0 - long)) if has_taboo else ("금기", 12.0)
            long = 0  # 금기는 길다고 빼지 않는다. 허가 금기가 있으면 자리가 남을 때 맨 뒤에 담는다
        elif _SENSITIVE.search(t):
            kind, v = "금기", 9.0
        elif USE.search(t):
            kind, v = "사용 주의", 8.0
        elif re.search(r"상의", t):
            kind, v = "사용 주의", 5.5
        else:
            kind, v = "사용 주의", 4.5 if "정해진 용법" not in t else 1.0
        out.append(Unit(t, "주의(e약은요)", kind, v + extra - long, (base, j), _topics(t), covers=((base, j),)))
    return out


def _taboo_target(t: str) -> str:
    """금기 대상은 그대로 두고 이유를 설명하는 괄호·뒷글만 뺀다."""
    t = t if CHILD.search(t) else _REASON_PAREN.sub("", t)
    if (m := _PATIENT_HEAD.match(t)) and not _PROHIBIT.search(t[m.end() :]):  # 뒤가 또 다른 금기면 남긴다
        t = m.group(1)
    return re.sub(r"\([^()]*등\)", "", t) if len(t) > 70 else t  # '세균(결핵, 매독 등)'의 보기


def _in_context(sents: list[tuple[int, str]], j: int, t: str, label: str) -> tuple[str, int] | None:
    """(혼자 읽어도 뜻이 통하는 글, 함께 묶은 첫 문장 번호). 가리키는 말이 있는데 앞 문장이 없으면 None."""
    item, first = sents[j][0], _is_first(sents, j)
    bare = re.sub(r"^\(?\d{1,2}\)\s?|^[①-⑳•●⦁]\s?", "", t)
    named = (
        _topics(bare[:18]) and ACTION.search(bare) and not _CONCESSION.match(bare)
    )  # '이러한 피부 반응이 … 중단'은 무엇인지 스스로 말한다
    if (
        (_DEPENDENT.search(bare) and not named)
        or (j and _LIST_FOLLOWS.search(sents[j - 1][1]) and sents[j - 1][0] == item)
    ) or (_SHORT_DEPENDENT.search(bare) and len(bare) < 32):
        if j == 0:
            return None
        text = f"{sents[j - 1][1]} {t}"
        return (f"{label} {text}" if label and j >= 2 and sents[j - 2][0] == item else text), j - 1
    return (f"{label} {t}" if label and not first else t), j  # 어느 반응을 말하는지 항목 이름을 남긴다


def _is_first(sents: list[tuple[int, str]], j: int) -> bool:
    return j == 0 or sents[j - 1][0] != sents[j][0]


# 과량을 먹었을 때 의료진이 하는 처치. 집에서 따라 하면 위험하다 (의식이 없는 아이에게 토하게 하기 등)
_OVERDOSE_CARE = re.compile(
    r"구토를\s?(?:유발|유도|일으키)|위\s?세척|활성탄|약용탄|토근|과량\s?투여\s?시의?\s?처치\s?:[^.]*(?:대증요법|지지요법)"
)


def _usable(text: str, cat: str, item_name: str) -> bool:
    """용량 지시·어른 전용·잘린 글·다른 제형이 아닌지."""
    taboo = cat == "contraindication"
    if (
        _OVERDOSE_CARE.search(text)
        or (is_dose(text) and not (taboo and _WITH_DRUGS.search(text)))
        or is_adult_only(text, taboo)
        or (not taboo and _CUT_OFF.search(text))
    ):
        return False
    return all(form_applies(m, item_name) for m in _FORM_LIMIT.findall(text))


def _article_units(i: int, cat: str, body: str, item_name: str, child: ChildInfo) -> list[Unit]:
    out: list[Unit] = []
    sents = sentences(body)
    label = ""
    for j, (item, t) in enumerate(sents):
        if _LEAD_ONLY.search(t):
            continue
        first = _is_first(sents, j)
        if cat == "contraindication":
            t = _taboo_target(t)
        if first:
            label = (_LABEL.match(t) or [""])[0]
        ctx = _in_context(sents, j, t, label)
        if not ctx or not _usable(ctx[0], cat, item_name):
            continue
        text, start = ctx
        got = classify(cat, text, first, child)
        if got and got[1] == "중대한 반응" and not first and not label and start == j and "이 약" not in t:
            start = next(n for n in range(j) if sents[n][0] == item)  # 무엇에 대한 말인지 항목 첫 문장과 함께만 쓴다
            text = f"{sents[start][1]} {t}"
            got = None if is_dose(text) or is_adult_only(text) else classify(cat, text, first, child)
        if not got or (got[0] == "경고" and not _SENTENCE_LIKE.search(text)):
            continue
        covers = ((i, j),) if start == j else ((i, start), (i, j))
        tail = t if start != j else ""
        extra = cat == "contraindication" and _recovered_combination(text)
        out.append(Unit(text, *got, (i, j), _topics(text), tail, cat == "stop_signs", covers, extra))
    return out


def collect(src: Any, child: ChildInfo) -> list[Unit]:
    """모든 단락에서 쓸 수 있는 문장 묶음."""
    arts = articles_of(src.doc.sections, src.doc.item_name)
    out = [u for i, (cat, body) in enumerate(arts) for u in _article_units(i, cat, body, src.doc.item_name, child)]
    paired = {c for u in out if u.kind == "즉시 조치" and len(u.covers) > 1 for c in u.covers}
    # '… 보고되었다'만 따로 담으면 짝인 '이러한 증상이면 중단'이 빠진다
    out = [u for u in out if u.kind != "중대한 반응" or not set(u.covers) <= paired]
    has_taboo = any(c == "contraindication" for c, _ in arts)
    return out + _easy_units(src.easy.sections if src.easy else {}, has_taboo, child, len(arts))


# ------------------------------------------------------------------ 효능·이상반응


def cut_list(text: str, limit: int) -> str:
    """쉼표 목록을 항목 경계에서 줄인다. 낱말 가운데서 자르지 않는다."""
    if len(text) <= limit:
        return text
    ends = [
        m.start()
        for m in re.finditer(r"[,，ㆍ]\s?|\s(?=\d{1,2}\.\s)|\s(?=[-○•])|(?<=다)\.", text)
        if m.start() <= limit - 1
    ]
    return (text[: ends[-1]] if ends and ends[-1] >= 15 else text[: limit - 1]).rstrip(" ,.") + "…"


def efficacy_of(src: Any) -> str:
    """효능. 균 이름 목록('유효균종')은 빼고 적응증만, 제형별로 나뉘어 있으면 이 제품 제형만."""
    text = (src.easy.sections.get("효능") if src.easy else "") or src.doc.efficacy
    blocks = re.split(r"(?:^|\s)(?=\([^()]*(?:정제|시럽제|캡슐제|과립제|산제)[^()]*\)\s)", text)
    mine = [
        b for b in blocks if b.strip() and form_applies((re.match(r"\s*\(([^()]*)\)", b) or [""])[0], src.doc.item_name)
    ]
    text = " ".join(mine) or text
    if re.search(r"유효\s?균종", text):
        hits = re.findall(r"적응증\s*[:：]?\s*(.+?)(?=\s*○?\s*유효\s?균종|$)", text)
        text = " ".join(h.strip() for h in hits) or text
    text = re.sub(r"^[○\-\s]+", "", tidy(text))
    # '이 약은 … 항생물질이다.' 같은 약 설명이 앞에 있고 뒤에 적응증이 이어지면 적응증부터
    rest = re.sub(r"^(?:[^.]{20,}?(?:이다|나타낸다|있다|효과적이다)\.\s*)+", "", text)
    return rest if len(rest) >= 15 else text


_FREQ = re.compile(
    r"매우\s?흔(?:하게|함)|흔하지\s?않(?:게|음)|(?<!않게 )흔(?:하게|함)|매우\s?드물(?:게|음)?|드물게|드묾|매우\s?드묾|때때로|알려지지\s?않음|빈도\s?불명"
)


_SE_LEAD = re.compile(r"(?:의하면|결과),?\s((?:소아[^,.]{0,12}\s)?[^,.]{0,25}이상\S{0,4}(?:반응|사례)(?:은|으로는)\s)")


def _table_common(text: str, limit: int) -> str:
    """'흔함 두통, 졸림 흔하지 않음 …'처럼 빈도 낱말이 앞에 붙은 표에서 흔한 것만 원문 그대로 모은다."""
    marks = list(_FREQ.finditer(text))
    out: list[str] = []
    for i, m in enumerate(marks):
        if not re.fullmatch(r"(?:매우\s?)?흔(?:하게|함)", m.group()):
            continue
        seg = text[m.end() : marks[i + 1].start() if i + 1 < len(marks) else m.end() + 80]
        if len(seg) > 120 or re.match(r"\s*[(:,≥]|\s*$", seg) or re.search(r"[\d≥<%.]|남성|여성|성욕", seg):
            continue
        seg = re.sub(r"\s\S*(?:계|장애|질환|상태|조직)(?:\s.*)?$", "", seg).strip(" ,")
        seg = re.sub(
            r"\s(?:위장관|신경|정신|전신|피부|호흡기|심장|심혈관|근골격|간담도|감염|대사|면역|혈액|신장|비뇨기|생식기|눈|귀)$",
            "",
            seg,
        )
        seg = re.sub(r"(?:\s\S+)?\s및(?:\s(?:영양|흉부|종격|하부|피하))?$", "", seg)
        if _DAILY.search(seg):
            add = f"{m.group()} {seg}"
            if len("; ".join([*out, add])) > limit:
                break
            out.append(add)
    return "; ".join(out)


def symptom_names(text: str, limit: int) -> str:
    """줄이 사라진 빈도 표이거나 모든 문장이 '나타나면 중지'인 문서: 원문에 적힌 증상 이름만 차례로 모은다."""
    table = " ".join(p for p in re.split(r"(?<=다)\.\s", text) if not p.rstrip(" .").endswith("다"))
    for part, rx in ((table, _DAILY), (text, _DAILY), (text, SIGN)):
        names: list[str] = []
        for m in rx.finditer(part):
            if re.match(r"\S{0,3}\s?0(?:\s|\(0|$)", part[m.end() :]):  # 이 약 칸이 0인 증상
                continue
            if m.group() not in names:
                names.append(m.group())
        if names:
            return cut_list(", ".join(names), limit)
    return ""


_RATE = re.compile(r"\d\s?%|빈도\s?불명")


def _daily_value(t: str, names: int) -> float:
    """흔한 부작용을 말하는 문장일수록 크다. 검사 수치·드문 반응·조사 방법 이야기는 낮춘다."""
    v = 4 * bool(_COMMON.search(t)) + 3 * us._common_pct(t) + 1.5 * min(names, 4) + 2 * bool(CHILD.search(t))
    v -= 2 * bool(_LAB.search(t)) + 3 * bool(re.search(r"보고\s?자료|중대한|표\s?\d", t))
    v -= 2 * bool(re.search(r"드물게", t) and not re.search(r"때때로|자주|흔", t)) + bool(us.SE_SERIOUS.search(t))
    study = re.search(r"시판\s?후|실마리|[≥≤]|예상하지\s?못한|환자(?:들)?을\s?대상", t)
    return v - 3 * bool(study and not _COMMON.search(t))


def _daily_candidates(text: str, shown: str) -> list[tuple[float, int, str]]:
    """[(값, 순서, 문장)]. 일상 증상을 말하면서 아직 담지 않은 문장."""
    seen = _grams(shown)
    out = []
    for i, (_, t) in enumerate(sentences(text)):
        names = len(set(_DAILY.findall(t)))
        skip = any(rx.search(t) for rx in (_NUMBERS, ips._DOSE, _DEPENDENT, ACTION))
        # 줄이 사라진 빈도 표 조각은 문장이 아니다 (증상 이름은 symptom_names가 모은다)
        skip = skip or (len(_RATE.findall(t)) >= 2 and not re.search(r"다[.)\s]*$", t))
        if not names or skip or is_adult_only(t) or _repeats(t, seen):
            continue
        v = _daily_value(t, names)
        if len(t) > 90 and (m := _SE_LEAD.search(t)) and "병용" not in t[: m.start(1)]:
            t = t[m.start(1) :]  # '…을 대상으로 한 임상시험의 통합 정보에 의하면, '처럼 조사 방법만 말하는 앞부분
        out.append((v - len(t) / 60, i, t))
    return out


def _fit_daily(cand: list[tuple[float, int, str]], room: int) -> list[str]:
    chosen: list[tuple[int, str]] = []
    for v, i, t in sorted(cand, key=lambda c: (-c[0], c[1])):
        if v < 1.5:
            break
        if len(t) + 1 <= room and not _repeats(t, _grams(" ".join(x for _, x in chosen))):
            chosen.append((i, t))
            room -= len(t) + 1
    return [t for _, t in sorted(chosen)]


def side_effects_text(src: Any, arts: list[tuple[str, str]], limit: int, stop_text: str, shown: str = "") -> str:
    """흔한 부작용. 즉시 조치 문장은 이미 '중단 조건'에 있으므로 여기서는 일상 증상을 먼저 담는다."""
    easy = (src.easy.sections.get("부작용") if src.easy else "") or ""
    raw = easy or " ".join(b for c, b in arts if c == "side_effects")
    if not raw:
        return ""
    if items := us.se_items(raw):
        return us.se_list_text(items, limit, stop_text)
    text = tidy(raw)
    cand = _daily_candidates(text, shown)
    best = max(cand, default=None)
    if best and best[0] >= 2.5 and len(best[2]) > limit:  # 흔하다고 적힌 문장이 길면 버리지 않고 목록 경계에서 줄인다
        return cut_list(best[2], limit)
    table = _table_common(text, limit)
    chosen = _fit_daily(cand, limit - (len(table) + 1 if table else 0))
    if chosen or table:
        return _join([*chosen, table])
    # 한 문장도 안 들어가면 목록 경계에서 줄인다 (빈도 표 머리글은 증상이 아니므로 쓰지 않는다)
    usable = [c for c in cand if c[0] >= 0 and not re.search(r"[≥≤<>]\s?1\s?/|표\s?\d|빈도에|대상으로", c[2])]
    return cut_list(max(usable)[2] if usable else tidy(easy), limit) or symptom_names(text, limit)


# ------------------------------------------------------------------ 4) 담기

# 같은 종류를 하나 담을 때마다 다음 것의 값이 줄어드는 정도. 금기는 항목이 짧고 저마다 달라서 조금만 줄인다.
_DECAY = {
    "금기": 0.25,
    "덧붙인 금기": 0.0,
    "즉시 조치": 1.2,
    "초기 증상": 1.5,
    "나이 조건": 3.0,
    "갑작스런 중단": 8.0,
    "소아 중대": 5.0,
    "경고 금기": 2.0,
    "보관·취급": 0.5,
    "사용 주의": 1.5,
}
_DECAY_OTHER = 2.0
_SAME_TOPIC = 4.5  # 이미 담은 종류의 반응(간·피부 등)만 다시 말하면 뺀다
_NEW_TOPIC = 2.5  # 아직 조치를 담지 않은 종류의 반응을 먼저 담는다
MIN_VALUE = 2.0
_DIRECTIVE_KINDS = ("사용 주의", "보관·취급")
NO_LIMIT = 10**6
_NEXT_HEADING = re.compile(r"\s\d{1,2}\.\s[^.]{5,60}말\s?것\.?\s?:?$")  # 마지막 금기 뒤에 붙은 다음 항목 제목
TIGHT_CHARS = 45  # 있던 안전 문장을 다 담을 때까지 효능·흔한 부작용이 먼저 차지하는 자리
EFFICACY_CHARS, EFFICACY_MAX = 70, 150
SE_CHARS, SE_MAX = 70, 170
STORAGE_CHARS = 80
TABOO_FIRST = 160  # 금기는 적어도 이만큼 문서 순서대로 먼저 담는다
_KEPT = ("금기", "즉시 조치", "나이 조건", "갑작스런 중단", "경고 금기", "초기 증상", "소아 중대")


def _grams(t: str) -> set[str]:
    n = re.sub(r"\W|\d", "", t)
    return {n[i : i + 3] for i in range(len(n) - 2)}


def _repeats(t: str, seen: set[str]) -> bool:
    g = _grams(t)
    return bool(g) and len(g & seen) / len(g) > 0.65


def _said_already(u: Unit, seen: set[str], chosen: list[Unit]) -> bool:
    """같은 말을 이미 담았는지. 금기는 '암브록솔에 과민반응'처럼 한 낱말만 달라도 다른 금기라 통째로 같을 때만."""
    if u.field != "투여 금기":
        return _repeats(u.text, seen)
    key = re.compile(r"(?<!\d)" + re.escape(_bare_taboo(u.text)))  # 숫자도 견준다 ('2세 미만' ≠ '12세 미만')
    return any(key.search(_bare_taboo(c.text)) for c in chosen if c.field == "투여 금기")


def _bare_taboo(t: str) -> str:
    return re.sub(r"\W", "", re.sub(r"^\(?\d{1,2}\)", "", t))


def _join(parts: list[str]) -> str:
    """따로 있던 문장을 잇는다. 앞 문장에 끝맺음이 없고 뒤에 번호도 없으면 마침표를 넣어 한 문장으로 읽히지 않게 한다."""
    out = ""
    for p in (x.strip() for x in parts if x and x.strip()):
        if out and not re.search(r"[.…:：)）]$", out) and not re.match(r"\(?\d{1,2}\)|[①-⑳•●-]", p):
            out += "."
        out += f" {p}" if out else p
    return out


def _render(fixed: dict[str, str], chosen: list[Unit]) -> str:
    out = ""
    for name in FIELD_ORDER:
        parts = [fixed[name]] if fixed.get(name) else []
        mine = sorted((u for u in chosen if u.field == name), key=lambda u: u.order)
        first_lead = next((u for u in mine if u.lead), None)
        parts += [f"{us.SHORT_STOP_HEADER} {u.text}" if u is first_lead else u.text for u in mine]
        if parts:
            out += f" {name}: {_join(parts)}"
    return out


def display_name(item_name: str) -> str:
    """머리말에 쓸 제품 이름. '(수출명 : …)'은 안내에 쓰지 않으면서 안전 문장이 들어갈 자리만 차지한다."""
    return re.split(r"\s?[(（]\s?수출명", item_name or "", maxsplit=1)[0].strip() or item_name


class _Picker:
    """정해진 자리에 값이 큰 문장부터 담는다."""

    def __init__(self, units: list[Unit], fixed: dict[str, str], room: int) -> None:
        self.left = list(units)
        self.fixed = fixed  # 칸 이름 → 고르지 않고 넣는 글 (효능·DUR·보관·흔한 부작용)
        self.room = room
        self.chosen: list[Unit] = []
        self.seen = _grams(f"{fixed['연령 금기(DUR)']} {fixed['보관']}")
        self.done: set[tuple[int, int]] = set()
        self.count: dict[str, int] = {}
        self.topics: set[str] = set()  # 이미 담은 반응의 종류
        self.acted: set[str] = set()  # 그중 '나타나면 중지·진료'까지 담은 것

    def worth(self, u: Unit) -> float:
        v = u.value - _DECAY.get(u.kind, _DECAY_OTHER) * self.count.get(u.kind, 0)
        if u.kind == "금기" or not u.topics:
            return v
        if u.kind in _DIRECTIVE_KINDS and _DONT.search(u.text):
            # '용기 끝이 눈에 닿지 않도록 한다'는 반응이 아니라 사용 지시다. '눈' 낱말로 '눈·귀' 반응을 이미 담았다고 깎으면
            # 자리가 남아도 빠졌다 (H3 점안액). 같은 반응 되풀이 감점은 반응을 말하는 문장에만 쓴다
            return v
        if u.kind == "즉시 조치":  # 경고에서 이름만 나온 반응은 조치를 말한 것이 아니다
            return v + _NEW_TOPIC if u.topics - self.acted else v - _SAME_TOPIC
        return v - (_SAME_TOPIC if u.topics <= self.topics else 0)

    def fill(self, pool: list[Unit], upto: int = 0, one: bool = False, new_only: bool = False) -> None:
        """upto: 금기를 그 길이가 될 때까지만 · one: 하나만 · new_only: 이미 조치를 담은 종류의 반응은 건너뛴다."""
        rest = list(pool)
        while rest:
            # 예전에 담던 금기는 앞에 금기가 여럿이라는 이유로 뒤로 미루지 않는다
            u = max(
                rest,
                key=lambda x: (x.value if new_only and x.kind == "금기" else self.worth(x), -x.order[0], -x.order[1]),
            )
            # 긴 금기를 건너뛰고 뒤의 짧은 금기를 담지 않는다
            if upto and self._taboo_chars() >= upto:
                return
            rest.remove(u)
            # 예전에 담던 금기·'투여를 피한다'는 같은 종류가 여럿이거나 증상 이름이 겹친다는 이유로 버리지 않는다
            keep = new_only and (u.kind == "덧붙인 금기" or _AVOID.search(u.text))
            if (u.value if keep else self.worth(u)) < MIN_VALUE:
                continue
            if new_only and u.kind == "즉시 조치" and u.topics and u.topics <= self.acted:
                continue
            if self._add(u) and one:
                return

    def _taboo_chars(self) -> int:
        return sum(len(c.text) + 1 for c in self.chosen if c.kind == "금기")

    def _add(self, source: Unit) -> bool:
        u = source
        if u.tail and u.covers[0] in self.done and u.covers[-1] not in self.done:
            u = replace(u, text=u.tail, covers=u.covers[-1:])
        if self.done & set(u.covers) or _said_already(u, self.seen, self.chosen):
            return False
        if len(_render(self.fixed, [*self.chosen, u])) > self.room:
            return False
        self.left.remove(source)
        self.chosen.append(u)
        self.done.update(u.covers)
        self.seen.update(_grams(u.text))
        self.count[u.kind] = self.count.get(u.kind, 0) + 1
        if u.kind != "금기":
            self.topics.update(u.topics)
        if u.kind == "즉시 조치":
            self.acted.update(u.topics)
        return True

    def widen(self, name: str, text: str) -> None:
        if text and len(_render({**self.fixed, name: text}, self.chosen)) <= self.room:
            self.fixed[name] = text

    def spare(self, name: str) -> int:
        return self.room - len(_render(self.fixed, self.chosen)) + len(self.fixed[name])


def _told_before(p: _Picker, before: str, child: ChildInfo, warnings: set[int], kinds: tuple[str, ...]) -> list[Unit]:
    """예전 규칙도 담던 안전 문장 중 아직 안 담은 것. warnings: 경고 단락의 번호."""
    old = _grams(before)
    return [
        u
        for u in p.left
        # 허가 문서가 맨 앞에 세운 생명 위협 문장은 어른·아이 구분 없이 지킨다
        if (u.kind in kinds or (FATAL.search(u.text) and (u.order[0] in warnings or CHILD.search(u.text))))
        and len(_grams(u.text) & old) >= 0.6 * len(_grams(u.text))
        and _age_value(u.text, child.age_months) >= 0  # 이 아이 나이에 해당하지 않는 조건은 자리가 남을 때만
    ]


def _fill_safety_first(p: _Picker, kept: list[Unit]) -> None:
    """예전 규칙이 담던 안전 문장을 먼저 담는다 (개선하면서 있던 안전 정보를 잃지 않게).

    쇼크 조치·소아에서 생명이 위험한 반응·조제 후 보관은 예전에 없었어도 하나씩 앞에서 챙긴다.
    """
    handling = [u for u in p.left if u.kind == "보관·취급" and u.topics & {"냉장·조제 후", "흔들기"}]
    for musts in (
        [u for u in p.left if u.kind == "즉시 조치" and "쇼크" in u.topics],
        [u for u in p.left if u.kind == "소아 중대"],
        handling,
    ):
        p.fill([u for u in musts if u in kept] or musts, one=True)  # 예전에 담던 문장이 같은 말을 하면 그것으로
    p.fill(kept, new_only=True)
    p.fill(handling)


def _extend_for_safety(p: _Picker, before: str, child: ChildInfo, warnings: set[int]) -> None:
    """예전 규칙이 담던 안전 문장이 자리가 없어 빠졌을 때만 그만큼 길이를 늘린다. 이미 담은 것은 건드리지 않는다."""
    p.left = [replace(u, text=_NEXT_HEADING.sub("", u.text)) for u in p.left]
    p.room = NO_LIMIT
    p.fill(_told_before(p, before, child, warnings, (*_KEPT, "덧붙인 금기")), new_only=True)


# 반응 이름. 문장에 '중지'가 없어도 어떤 반응이 나타날 수 있는지 알려 주던 말은 안전 정보다.
# 두통·설사처럼 일상 증상(_DAILY)과 검사 수치는 흔한 부작용 칸이 맡으므로 넣지 않는다. 서로의 중요도는 정하지 않는다
_ALLERGIC = {
    "쇼크": re.compile(r"쇼크|쇽|아나필락"),
    "발진·두드러기": re.compile(r"두드러기|발진|피진|담마진"),
    "과민반응": re.compile(r"과민\s?(?:반응|증)|알레르기\S{0,2}\s?(?:피부\s?)?반응"),
    "가려움": re.compile(r"가려움|소양"),
    "부종": re.compile(r"(?<!유두)부종|종창"),
    "혈관 부종": re.compile(r"(?:혈관|맥관|안면|얼굴|후두|인두|혀)[^.,]{0,4}부종"),
}
_REACTIONS = {
    **_ALLERGIC,
    "호흡": re.compile(r"호흡\s?(?:곤란|억제|부전|정지)|무호흡|천명|기관지\s?경련"),
    "피부": re.compile(r"스티븐스|표피\s?(?:괴사|박리)|수포|농포증|다형\s?홍반|박탈"),
    "감염·피부 위축": re.compile(r"감염증|피부\s?위축"),
    "간": re.compile(r"간\s?(?:염|손상|괴사|부전|장애|독성)|간\s?기능\s?(?:장애|이상)|황달"),
    "혈액": re.compile(r"무과립|재생불량|용혈|범혈구|골수|(?:혈소판|백혈구|호중구|과립구)\S{0,2}\s?감소"),
    "장": re.compile(r"대장염|장폐색|천공|거대결장"),
    "위장관 출혈": re.compile(r"위장관\s?출혈|궤양|흑색변|토혈"),
    "발작": re.compile(r"발작|(?<!다리)(?<!다리\s)(?<!근)(?<!근육)(?<!복부)(?<!복부\s)(?<!기관지)(?<!기관지\s)경련"),
    "자살·행동": re.compile(r"자살|공격성|환각|섬망|우울"),
    "추체외로": re.compile(r"추체외로|지연\s?(?:성\s?)?이상\s?운동|악성\s?증후군"),
    "의식": re.compile(r"의식|혼수|실신"),
    "심장": re.compile(r"심부전|부정맥|QT|심실|심방\s?세동|심정지|심근"),
    "신장": re.compile(r"신부전|신염|요폐|신\s?기능\s?(?:저하|장애)"),
    "눈": re.compile(r"녹내장|백내장|안압|실명|시력"),
    "귀": re.compile(r"청력|난청"),
    "췌장": re.compile(r"췌장"),
    "근육": re.compile(r"횡문근"),
    "두개내압": re.compile(r"두개\s?내압"),
    "생명 위협": re.compile(r"치명|사망|생명을\s?위협"),
}
# '3주 이상 투여 시 피부 위축'처럼 쓰는 방법에 따라 생기는 위험. 반응 이름만 남으면 조건이 사라진다
_CONDITION = re.compile(
    r"장기|연용|오래|\d+\s?(?:주|개월|일)\s?(?:이상|넘게)|대량|과량|고용량|광범위|밀봉|반복|"
    r"갑자기|갑작스|급격|급하게|빠른\s?(?:용량\s?)?감[소량]|중단\s?(?:후|시)"
)
_HARM = re.compile(
    r"나타[날나났]|발생|위축|억제|증후군|위험|유발|초래|일으|악화|녹내장|백내장|의존|내성|금단|손상|저하|결핍|지연|"
    r"주의|신중|작용을\s?할"  # '기저귀는 밀봉과 같은 작용을 할 수 있으므로 주의한다'
)
_NO_HARM = re.compile(r"(?:발생하지|나타나지|관찰되지|보고되지)\s?않|차이가\s?없")


def _reactions(t: str) -> set[str]:
    return {k for k, rx in _REACTIONS.items() if rx.search(t)}


def _told_text(text: str) -> str:
    """요약문에서 반응을 알려 주는 칸만. 효능·금기에 나온 병 이름은 '나타날 수 있다'는 말이 아니다."""
    parts = re.split(rf" ({'|'.join(map(re.escape, FIELD_ORDER))}): ", f" {text}")
    skip = ("효능", "투여 금기", "보관", "연령 금기(DUR)")
    return " ".join(body for name, body in zip(parts[1::2], parts[2::2], strict=True) if name not in skip)


def _lost_risks(src: Any, arts: list[tuple[str, str]], before: str, child: ChildInfo, now: str) -> list[Unit]:
    """예전 규칙이 알려 주던 반응·조건부 위험 중 새 요약문에 없는 것을 말하는 원문 문장. 종류의 중요도는 따지지 않는다."""
    easy = src.easy.sections if src.easy else {}
    sources = [(c, b, us.SE_FIELD if c == "side_effects" else "경고") for c, b in arts if c != "contraindication"]
    sources += [("easy", easy.get(k, ""), "주의(e약은요)") for k in ("경고", "주의")]
    sources.append(("easy", easy.get("부작용", ""), us.SE_FIELD))
    told = _told_text(before)
    old = _grams(told)
    out = []
    for i, (cat, body, name) in enumerate(sources):
        sents = sentences(body)
        label = ""
        for j, (_, t) in enumerate(sents):
            if _is_first(sents, j):
                label = (_LABEL.match(t) or [""])[0]
            ctx = _in_context(sents, j, t, label)
            g = _grams(t)
            whole = len(g & old) >= 0.6 * len(g)  # 예전 요약문이 문장 그대로 담았는지, 긴 목록을 줄여 담았는지
            if not ctx or not (whole or len(g & old) >= 0.3 * len(g)) or not _usable(ctx[0], cat, src.doc.item_name):
                continue
            if _STATS.search(t) and not any(rx.search(t) for rx in _ALLERGIC.values()):
                continue  # 조사 결과 이야기
            if _NO_HARM.search(t) or _PROHIBIT.search(t) or _other_steroid(t) or _age_value(t, child.age_months) < 0:
                continue
            out.append(Unit(ctx[0], name, "알리던 위험", 1.0 * whole, (10**3 + i, j), covers=((10**3 + i, j),)))
    return _needed(out, told, _told_text(now))


def _needed(units: list[Unit], told: str, now: str) -> list[Unit]:
    """새 요약문에 없는 반응 이름을 많이 담은 문장부터, 빠진 이름이 없어질 때까지."""
    lost = _reactions(told) - _reactions(now)
    seen = _grams(now)
    out = []
    for u in units:
        if u.value and _CONDITION.search(u.text) and _HARM.search(u.text) and not _repeats(u.text, seen):
            out.append(u)
            seen |= _grams(u.text)
            lost -= _reactions(u.text)
    for pool in ([u for u in units if u.value], units):
        while u := max(pool, key=lambda x: (len(_reactions(x.text) & lost), -len(x.text)), default=None):
            if not _reactions(u.text) & lost:
                break
            out.append(u)
            lost -= _reactions(u.text)
    return out


def select(src: Any, same_product: bool, head: str, max_chars: int, child: ChildInfo | None = None) -> Selection:
    child = child or ChildInfo()
    arts = articles_of(src.doc.sections, src.doc.item_name)
    units = collect(src, child)
    combinations = [u for u in units if u.extra]
    units = [u for u in units if not u.extra]
    if not same_product:  # 보관·취급은 제품마다 다르다
        units = [u for u in units if u.kind != "보관·취급"]
    efficacy = efficacy_of(src)
    storage = (src.easy.sections.get("보관", "") if src.easy else "") or src.doc.storage_method
    fixed = {
        "효능": cut_list(efficacy, TIGHT_CHARS),
        "연령 금기(DUR)": cut_list(src.age_taboo, 150),
        "보관": cut_list(storage, STORAGE_CHARS) if same_product else "",
        us.SE_FIELD: side_effects_text(src, arts, TIGHT_CHARS, ""),
    }
    p = _Picker(units, fixed, max_chars - len(head))
    warnings = {i for i, (cat, _) in enumerate(arts) if cat == "warning"}
    before = us.summarize_trace(src, same_product).text
    _fill_safety_first(p, _told_before(p, before, child, warnings, _KEPT))
    p.widen("효능", cut_list(efficacy, EFFICACY_CHARS))
    p.widen(us.SE_FIELD, side_effects_text(src, arts, SE_CHARS, ""))
    p.fill([u for u in p.left if u.kind == "금기"], upto=TABOO_FIRST)
    p.fill(p.left)
    # 남은 자리로 흔한 부작용·효능을 넓힌다
    stop_text = " ".join(u.text for u in p.chosen if u.field == us.STOP_FIELD)
    shown = " ".join(u.text for u in p.chosen)
    if (spare := p.spare(us.SE_FIELD)) >= 30:
        p.widen(us.SE_FIELD, side_effects_text(src, arts, min(SE_MAX, spare), stop_text, shown))
    p.fill(p.left)  # 이상반응이 자리를 덜 쓰면 남은 자리에 안전 문장을 더 담는다
    if (spare := p.spare("효능")) >= 30:
        p.widen("효능", cut_list(efficacy, min(EFFICACY_MAX, spare)))
    _extend_for_safety(p, before, child, warnings)
    p.chosen += _lost_risks(src, arts, before, child, _render(p.fixed, p.chosen))
    p.left += combinations
    p.fill(combinations)  # 길이 제한 없이 통째로. 목록을 중간에서 자르면 빠진 약이 안전한 것처럼 읽힌다
    return Selection(head + _render(p.fixed, p.chosen), p.chosen)
