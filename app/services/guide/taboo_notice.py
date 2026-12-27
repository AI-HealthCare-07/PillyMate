"""허가 '투여 금기' 항목 중 앱이 아이 정보로 확인할 수 없는 금기를 주의 칸 금기 문장으로 넣는다.

식약처 원문 경로(검수 전 요약) 약에만 쓴다. 근거는 그 약의 미리 받은 허가 원문 '투여 금기' 전체
(못 찾으면 LLM이 받은 요약의 '투여 금기' 칸). 항목을 나눠 아이 정보로 분류한다.
  unknown        아이 정보로 확인할 수 없음(알레르기·체질·부위 손상·질환) → 금기 문장으로
  not_applicable 나이 조건이 아이에게 해당하지 않음 → 넣지 않음
  applies        나이 조건이 해당 → 운영 나이 금기 규칙(DUR·원문 나이 금기)이 처리
                 'N세 이하'는 만 N세까지 포함한다 ('1세 이하'에 22개월도 해당, 2026-12-16 소아 6차 더마톱크림)
  unknown_age    아이 나이를 모름 → 넣지 않음
  registered     아이 알레르기 칸에 그 낱말이 있음 → 운영 알레르기 규칙이 처리
  out_of_scope   임부·수유부·고령자 → 넣지 않음
  co_medication  '다음의 약을 사용하지 말 것' 병용 단락 → 넣지 않음
  unparsed       문장 모양을 못 바꿈 → 넣지 않음(지어내지 않음)
원칙: 조건과 부정을 함께 쓰고('…인 경우 이 약을 사용하지 마세요'), 아이가 해당한다고 단정하지 않고 '해당하는지 모르면 약사 확인'.
LLM 답에 이미 같은 금기가 금기형으로 있으면 넣지 않는다. 원문 낱말을 그대로 쓴다(바꿔 말하지 않음). 특정 약 이름은 쓰지 않는다.

제안 36: '(…아목시실린과 병용요법시)'처럼 금기가 성립하는 조건을 말하는 괄호는 지우지 않고 조건 뒤에 그대로 남긴다
         (지우면 조건부 금기가 일반 금기로 보임).
제안 37: '(1) … (2) …'·'① …' 번호 항목도 나눈다 (전에는 '1) …'만 나눠서 번호 금기 칸 전체가 한 항목이 되어
         알레르기 인용이 엉뚱한 부분을 가리킴). 번호 없는 머리말만 남은 항목은 버린다.
근거: docs/medication-guide/experiments/2026-12-10_복약가이드_안전보정_검증_egod8514-hash.md '기능별 실험 근거' (S2·36·37, 전문가 검토 전).
"""

from __future__ import annotations

import re
from typing import Any

FIELDS = (
    "효능",
    "연령 금기(DUR)",
    "투여 금기",
    "소아",
    "경고",
    "중단 조건",
    "주의(e약은요)",
    "보관",
    "사용 주의",
    "흔한 부작용",
    "이상반응",
)
_FIELD_RE = re.compile(r"(?:^|\s)(" + "|".join(re.escape(f) for f in FIELDS) + r"):\s")

TABOO_FORM = re.compile(
    r"(먹이|먹|쓰|사용하|넣|바르|뿌리|복용하)(지|시지)\s*(마|말|않)|(먹이|먹|쓰|사용하|넣|바르|뿌리|복용하)면\s*안\s*(돼|되)|금기"
)
STOP_FORM = re.compile(r"(생기|나타나|보이|일어나|심해지|나빠지)(면|거나|는)")
ADULT = re.compile(r"임부|임신|수유부|수유 중|고령자|(?<![가-힣])노인")
# 나이 + 소아 대상 낱말 묶음 ('18세 미만의 소아 및 청소년'). 가운뎃점 낱말('영·유아')과 항목 앞 번호('1)6세 이하의 유아')도 받는다.
_PED_WORD = r"(?:소아|청소년|영아|유아|신생아|어린이|환자|아이|영\s*[·ㆍ・]\s*유아|유\s*[·ㆍ・]\s*소아)"
AGE_ONLY = re.compile(
    r"^\s*(?:\d+\)\s*)?(?:(?:소아|신생아|영아|유아|어린이)\s*(?:및|또는|,)\s*)?(?:만\s*)?(\d+)\s*(세|개월|주)\s*(미만|이하)(?:의)?\s*"
    rf"(?:{_PED_WORD}(?:\s*(?:및|또는|,|와|과)\s*{_PED_WORD})*)?\s*\.?\s*$"
)
CO_MED = re.compile(r"다음의?\s*약(?:을|과)?\s*(?:함께\s*)?(?:사용|복용|투여)하지\s*말|병용")
SECTION_HEAD = re.compile(
    r"^\s*\d+\.\s*[^:]*?(?:말\s*것|투여하지\s*말\s*것|복용하지\s*말\s*것|사용하지\s*말\s*것)\.?\s*:\s*"
)
# 제안 37: '1) ' 외에 '(1) '·'① '도 항목 번호로 나눈다. '1)이 약 … 2)에르고트 …'처럼 번호 뒤에 띄어쓰기가
# 없어도 바로 글자가 오면 나눈다 (숫자가 오면 '1)2세'처럼 기준일 수 있어 그대로 둔다)
ITEM_SPLIT = re.compile(r"(?:^|\s)(?:\d+\)|\(\d+\)|[①-⑳])(?:\s|(?=[가-힣A-Za-z]))")
NEW_SECTION = re.compile(r"\s\d+\.\s(?=[^\d])")
# 번호 없는 머리말('다음 환자에는 투여하지 말 것.:', '(1)' 앞의 '… 말 것.')
HEAD = re.compile(r"^\s*(?:\d+\.\s*)?다음[^:：]{0,40}?(?:말\s*것|안\s*된다)\.?\s*[:：]\s*")
HEAD_ONLY = re.compile(r"^\s*(?:\d+\.\s*)?(?:이\s*약은\s*)?다음[^:：]{0,40}?(?:말\s*것|안\s*된다)\s*\.?\s*[:：]?\s*$")
# 몸 부위 목록을 여는 머리말: '이 약은 다음의 신체부위에는 사용하지 말 것.:'. 아래 항목('눈')은 부위 이름뿐이다
SITE_HEAD = re.compile(r"다음의?\s*(?:신체\s*)?부위에는?\s*(?:사용|투여)하지\s*말\s*것")
# 금기가 아닌 조각: '(용법ㆍ용량 항 및 5. 일반적주의 항 참조)'가 번호에서 잘리고 남은 끝, 어느 적응증의 금기인지 알리는 제목
_NOT_ITEM = re.compile(r"^(?:[^()]{0,20}항\s*참\s*조\s*\)|[•·]\s*[가-힣\s]{2,20}의\s*치료\s*시)\s*[.:：]*\s*$")
# 숫자 기준 괄호('크레아티닌청소율 <25 mL/min')는 지우지 않는다
THRESH = re.compile(r"(?:[<>≤≥]|이하|미만|이상|초과)\s*\d|\d\s*(?:mL/min|ml/min|mg/dL|이하|미만|이상|초과)")
# 제안 36: 금기가 성립하는 때를 말하는 괄호 (병용·…요법 시·…하는 경우·…할 때)
CONDITION_PAREN = re.compile(
    r"\(([^()]*(?:병용|요법\s*시|투여\s*시|사용\s*시|복용\s*시|투여\s*중|하는\s*경우|인\s*경우|한\s*경우|할\s*때)[^()]*)\)"
)
EXPLANATION = re.compile(
    r"(?:있다|되었다|된다|한다)\s*\.?|다\.|위험(?:성)?을\s*증가시킴\s*$"
)  # 이유·보고 설명 문장 괄호는 조건이 아님
FORM_OF = {"액제": ("시럽", "액", "현탁", "물약"), "시럽제": ("시럽",), "정제": ("정",), "캡슐": ("캡슐",)}
FORM_WORDS = {
    "주사": ("주사",),
    "정제": ("정",),
    "캡슐": ("캡슐",),
    "시럽": ("시럽",),
    "액": ("액", "시럽", "현탁"),
    "산제": ("산", "가루"),
    "과립": ("과립",),
    "외용": ("연고", "크림", "로션", "외용", "겔"),
    "점안": ("점안",),
    "점이": ("점이",),
    "좌제": ("좌",),
    "패취": ("패취", "패치"),
}
RESTRICT = re.compile(r"\(([^()]*?)에\s*한(?:함|한다|하여)\.?\)")
KEY_GROUPS = [
    (re.compile(r"과당"), ["과당"]),
    (re.compile(r"갈락토오스|유당"), ["갈락토오스", "유당"]),
    (re.compile(r"비강|코\s"), ["코", "비강", "콧"]),
    (re.compile(r"손상|상처"), ["손상", "상처", "다친", "헐"]),
]
_STOP_WORDS = {"있는", "환자", "경우", "이약", "다음", "투여", "말것"}
# 정도·시기만 말하는 앞 낱말. '중증 간장애'의 같은 금기 확인 낱말을 '중증'으로 잡으면, '중증'만 들어간 LLM 금기 문장
# ('중증 천식이 있으면 먹지 않아요')을 간장애 금기를 다시 말한 중복으로 보고 뺐다 (llm_answer_fixes._drop_restated_taboo).
# 병용이 아닌 금기 항목은 LLM이 말했는지와 상관없이 코드가 늘 목록에 넣는다. 이런 낱말은 건너뛰고 병·상태 이름을 확인 낱말로 쓴다
_MODIFIER_WORDS = {
    "중증",
    "중증의",
    "심한",
    "급성",
    "만성",
    "활동성",
    "확립된",
    "선천성",
    "중등도",
    "고도의",
    "현저한",
    "심각한",
    "기타",
    "다른",
    "최근",
    "또는",
    "및",
}
LONG = 110  # (예전 기준, 동등성 확인용) 조건이 여럿이고 이보다 길면 여러 문장으로 나눴다
# 금기 목록은 한 블록으로 쓰고, 이보다 길 때만 나눈다. 110자에서 나누면 같은 '다음 경우에는 …' 머리말이 두 번 나오고
# 주의 칸을 하나 더 차지해 LLM 안내 문장들이 한 칸에 몰렸다.
SPLIT_LONG = 300

FIX_CONDITION_PAREN = True  # 제안 36 (동등성 확인 때만 끔)
FIX_PAREN_NUMBERS = True  # 제안 37 (동등성 확인 때만 끔)
# 금기가 성립하는 기간('심근경색(3개월 이내)', 'MAO억제제 중단 후 2주 이내', '중지 후 최소 14일이 경과한 후'). 이 말이 빠지면
# 금기 범위가 넓어지거나('3개월 이내 심근경색' → 모든 심근경색) 좁아진다('끊은 지 2주 안 됨'이 빠짐). 괄호·뒤 문장이어도 원문 그대로 둔다
PERIOD = re.compile(r"\d+\s*(?:주|일|개월|시간|년)\s*(?:이\s*)?(?:이내|이상|이전|동안|미만|전|후|경과|지나)")
FIX_PERIOD = True  # n015 후속 (동등성 확인 때만 끔)
# 기간의 길이·방향·무엇을 기준으로 하는지. LLM 금기 문장이 원문 기간 금기를 같은 뜻으로 말했는지 볼 때만 쓰고, 카드 글은 원문 그대로 둔다.
# '14일'과 '2주'는 같은 길이다. 방향은 금기가 걸리는 쪽: 안쪽('이내'·'미만'·'중단 후 14일이 지나야 투여 가능'·'투여 2주 전에 중지')과
# 바깥쪽('이상'·'넘게'·'지나면'). 기준은 끊은(중단한) 때인지 아닌지. 셋 중 하나라도 다르면 같은 금기가 아니다
_AMOUNT = re.compile(r"(\d+)\s*(주|일|개월|달|시간|년)")
_HOURS = {"시간": 1, "일": 24, "주": 168, "개월": 720, "달": 720, "년": 8760}
_WITHIN = re.compile(
    r"^\s*(?:이|가)?\s*(?:이내|미만|안에|안\s*(?:됐|되|지났|지난)|지나지\s*않|경과하지\s*않|되지\s*않)"
)
_BEYOND = re.compile(r"^\s*(?:이|가)?\s*(?:이상|초과|넘)")
_BEYOND_LLM = re.compile(r"^\s*(?:이|가)?\s*(?:지나면|지난\s*(?:뒤|후)|경과하면|후에?는?|뒤에?는?|이후)")
# 원문의 허용 꼴: '…14일이 경과한 후 이 약을 투여할 수 있다'·'…2 주 전에 … 중지되어야 한다' → 그 안쪽이 금기
_AFTER_PERMIT = re.compile(
    r"^\s*(?:이|가)?\s*(?:경과한|지난)?\s*(?:후|뒤)[^.]{0,40}?(?:투여|사용|복용)(?:할\s*수|해야|\s*가능)"
)
_BEFORE_STOP = re.compile(r"^\s*전에?[^.]{0,60}?(?:중지|중단)(?:되어야|해야|하여야)")
_STOP_WORD = re.compile(r"끊|중단|중지|멈|그만|휴약")
# 약 이름 한 덩어리: 'XYZ 억제제'·'MAO저해제'·'리튬제'·영문 이름
_DRUG_TOKEN = re.compile(r"(?:[A-Z][A-Z0-9-]*\s?)?[가-힣A-Z]+제(?=와|과|의|를|을|나|이|가|는|\s|$)|[A-Z][A-Z0-9-]{1,}")


def _stopped(text: str, start: int, end: int) -> str | None:
    """기간 가까이의 '끊다·중단' 말과 그 대상: 'this'(이 약)·약 이름·''(대상을 모름). 끊는 말이 없으면 None."""
    near = text[max(0, start - 30) : end + 60]
    m = _STOP_WORD.search(near)
    if not m:
        return None
    head = near[: m.start()][-30:]
    drugs = list(_DRUG_TOKEN.finditer(head))
    this = list(re.finditer(r"이\s*약", head))
    if this and (not drugs or this[-1].start() > drugs[-1].start()):
        return "this"
    return drugs[-1].group(0) if drugs else ""


def _periods(text: str, permit: bool) -> list[tuple[int, str | None, str | None, int]]:
    """(시간 단위 길이, 방향 'in'·'out'·None, 끊은 약('this'·약 이름·''·None=끊은 때 기준 아님), 위치)."""
    out = []
    for m in _AMOUNT.finditer(text):
        after = text[m.end() : m.end() + 80]
        if _WITHIN.match(after) or (permit and (_AFTER_PERMIT.match(after) or _BEFORE_STOP.match(after))):
            way: str | None = "in"
        elif _BEYOND.match(after) or (not permit and _BEYOND_LLM.match(after)):
            way = "out"
        else:
            way = None
        out.append((int(m[1]) * _HOURS[m[2]], way, _stopped(text, m.start(), m.end()), m.start()))
    return out


def _same_stop(a: str | None, b: str | None) -> bool:
    """끊은 때 기준인지, 끊은 약이 같은지 ('이 약 중단 후 14일'과 'MAO 억제제를 끊은 지 14일'은 다르다). 대상을 모르면 같다고 보지 않는다."""
    if a is None or b is None:
        return a is b
    if not a or not b:
        return False
    return a == b or (a != "this" and b != "this" and (a in b or b in a or a[-3:] == b[-3:]))


def _bound(sentence: str, pos: int, anchors: list[str]) -> bool:
    """이 기간이 금기 대상(약 이름·병 이름)에 걸린 말인가: 기간 앞 가장 가까운 약 이름이 대상 이름이거나, 앞에 다른 약 이름이 없다."""
    if not any(a and a in sentence for a in anchors):
        return False
    before = _DRUG_TOKEN.findall(sentence[:pos])
    return not before or any(a in before[-1] or before[-1] in a for a in anchors if a)


# 한 문장 안에서 금기와 다른 안내가 갈리는 자리: '…먹이지 말고, '·'…진료를 받고, '. 뒤 안내의 '3일 넘게 두통이 이어지면'은 금기 기간이 아니다
_ADVICE_END = re.compile(
    r"지\s*(?:말고|않고|않으며|마시고|마시며|말며|않도록\s*하고)[,，]?\s*"
    r"|(?:진료|상담|문의|병원|응급실|119)[^.,，]{0,15}고(?:[,，]\s*|\s+)"
)


def _advice_parts(sentence: str) -> list[tuple[int, int]]:
    """문장을 안내 단위로 나눈 (시작, 끝) 위치. 나눌 자리가 없으면 문장 전체 하나."""
    cuts = [0, *(m.end() for m in _ADVICE_END.finditer(sentence) if m.end() < len(sentence)), len(sentence)]
    return list(zip(cuts, cuts[1:], strict=False))


def _taboo_periods(sentence: str, anchors: list[str]) -> list[tuple[tuple[int, int], tuple[Any, ...]]]:
    """LLM 문장의 기간 중 금기를 말하는 안내 안에 있고 금기 대상에 걸린 것: (그 안내의 위치, 기간)."""
    return [
        (part, g)
        for g in _periods(sentence, False)
        for part in _advice_parts(sentence)
        if part[0] <= g[3] < part[1]
        and g[1]
        and TABOO_FORM.search(sentence[part[0] : part[1]])
        and _bound(sentence, g[3], anchors)
    ]


def period_agrees(sentence: str, cond: str, anchors: list[str]) -> bool:
    """LLM 문장이 원문 금기의 기간을 모두 같은 길이·같은 방향·같은 기준으로 말했나. 원문 기간의 방향을 알 수 없으면 아니라고 본다."""
    want = _periods(cond, True)
    if not want or any(w[1] is None for w in want):
        return False
    got = [g for _, g in _taboo_periods(sentence, anchors)]
    return all(any(g[:2] == w[:2] and _same_stop(g[2], w[2]) for g in got) for w in want)


def _conflict_parts(sentence: str, cond: str, anchors: list[str]) -> set[tuple[int, int]]:
    """같은 대상의 금기를 원문과 다른 기간(길이·방향·기준)으로 말하는 안내의 위치 ('끊고 14일이 지나면 먹이지 마세요' ↔ 원문 14일 이내)."""
    want = [w for w in _periods(cond, True) if w[1]]
    if not want:
        return set()
    # 길이나 방향이 원문의 어느 기간과도 맞지 않을 때만 모순으로 본다 (끊은 약만 다른 문장은 원문에 없는 다른 안내일 뿐 반대 뜻은 아니다).
    # 대상 이름도 '끊다'도 없는 안내('…, 이 약은 3일 넘게 먹이지 마세요')의 기간은 그 금기의 기간이 아니다
    return {
        (a, b)
        for (a, b), g in _taboo_periods(sentence, anchors)
        if not any(g[:2] == w[:2] for w in want)
        and (any(x and x in sentence[a:b] for x in anchors) or _STOP_WORD.search(sentence[a:b]))
    }


def period_conflict(sentence: str, cond: str, anchors: list[str]) -> bool:
    return bool(_conflict_parts(sentence, cond, anchors))


def _without_conflict(sentence: str, timed: list[tuple[str, list[str]]]) -> str:
    """원문 기간과 모순되는 금기만 뺀 문장. 다른 안내가 섞여 있으면 그 안내는 남긴다 (#210 리뷰)."""
    bad = {p for c, a in timed for p in _conflict_parts(sentence, c, a)}
    if not bad:
        return sentence
    parts = _advice_parts(sentence)
    # 다른 금기가 '거나'로 묶였거나('…지났거나 녹내장이 있으면'), 모순되는 금기가 문장 끝이라 떼면 앞말이 끝나지 않으면 그대로 둔다
    if any("거나" in sentence[a:b] for a, b in bad) or (parts[-1] in bad and len(bad) < len(parts)):
        return sentence
    return "".join(sentence[a:b] for a, b in parts if (a, b) not in bad)


def period_anchors(row: dict[str, Any]) -> list[str]:
    """금기 항목의 대상 이름: 확인 낱말, 조건 속 영문 약 이름과 '…제' 낱말."""
    words = [w for g in row.get("keys") or [] for w in g if not re.fullmatch(r"\d+", w)]
    cond = row.get("condition") or ""
    return list(dict.fromkeys(words + re.findall(r"[A-Z][A-Z0-9-]{1,}", cond) + _DRUG_TOKEN.findall(cond)))


def drop_period_conflicts(caution: str, rows: list[dict[str, Any]]) -> str:
    """코드가 원문 기간 금기를 붙일 때, 같은 금기를 다른 기간으로 말한 LLM 안내는 뺀다 (원문 문장과 모순되는 안내가 함께 남지 않게)."""
    timed = [(r["condition"], period_anchors(r)) for r in rows if PERIOD.search(r.get("condition") or "")]
    if not FIX_PERIOD or not timed:
        return caution
    return " ".join(x for s in sentences(caution) if (x := _without_conflict(s, timed)))


_OLD_ITEM_SPLIT = re.compile(r"(?:^|\s)\d+\)\s")


# 낱말 끝의 숫자 + 영문 단위 → 우리말로 읽은 끝소리 ('250mg/5mL' → 밀리리터, '125mg' → 밀리그램)
_UNIT_READING = {
    "ml": "리터", "l": "리터", "cc": "씨", "%": "퍼센트", "cm": "미터", "mm": "미터",
    "mg": "그램", "g": "그램", "kg": "그램", "mcg": "그램", "ug": "그램", "㎍": "그램", "μg": "그램", "µg": "그램",
}  # fmt: skip
_UNIT_END = re.compile(r"(?:\d|/)\s*(mL|L|cc|%|cm|mm|mg|g|kg|mcg|ug|㎍|μg|µg)$", re.IGNORECASE)


def _josa(word: str, with_final: str, without: str) -> str:
    """word 받침에 맞는 조사. 영문 단위로 끝나면 우리말로 읽은 소리로 고른다 ('…5mL와', '…125mg과')."""
    word = word.strip()
    if m := _UNIT_END.search(word):
        word = _UNIT_READING[m[1].lower()]
    ch = word[-1:]
    if "가" <= ch <= "힣":
        return with_final if (ord(ch) - 0xAC00) % 28 else without
    return with_final


def taboo_field(reference: str) -> str:
    """참고자료 글에서 '투여 금기:' 칸 내용만."""
    m = re.search(r"(?:^|\s)투여 금기:\s", reference or "")
    if not m:
        return ""
    rest = reference[m.end() :]
    n = _FIELD_RE.search(rest)
    return (rest[: n.start()] if n else rest).strip()


# 병용 목록을 여는 머리말만 있는 항목: '3) 다음의 약을 투여받고 있는 환자:' (약 이름은 아래 '(1) … (2) …'에 있음)
_DRUG_LIST_HEAD = re.compile(
    r"^다음의?\s*(?:약|약물|약제|의약품)(?:을|를)?\s*(?:투여|복용|사용)\s*(?:받고\s*있는|하고\s*있는|중인)\s*(?:환자|사람|경우)\s*[:：]?\s*$"
)
# 하위 항목이 스스로 함께 쓰는 조건을 말하면('…테르페나딘과의 병용') 머리말을 붙이지 않는다
_SAYS_TOGETHER = re.compile(r"병용|함께|동시|(?:투여|복용|사용)\s*(?:받|중|하고)")


def _numbered(split: re.Pattern[str], body: str) -> list[tuple[str, str]]:
    """항목 번호로 나눈 (번호 꼴, 글). 번호 꼴: '1)' → ')', '(1)' → '()', '①' → '①', 번호 없는 첫 글 → ''."""
    body = " " + body
    marks = list(split.finditer(body))
    starts = [(0, 0, "")] + [(m.start(), m.end(), re.sub(r"[\d\s]", "", m[0])[:2]) for m in marks]
    ends = [m.start() for m in marks] + [len(body)]
    out = [
        ("①" if "①" <= kind <= "⑳" else kind, body[a:z].strip()) for (_, a, kind), z in zip(starts, ends, strict=True)
    ]
    return [(kind, t) for kind, t in out if t]


def _keep_drug_list_head(items: list[tuple[str, str]]) -> list[str]:
    """병용 머리말 아래 번호 항목에 머리말을 다시 붙인 글 목록. 하위 항목만 떼어 놓으면 '에르고타민, 디히드로에르고타민'처럼
    약 이름만 남아 일반 금기로 보인다. 붙이면 '머리말: - …'로 이어 적은 다른 품목과 같은 글이라 _combination이 그대로 읽는다.

    번호 꼴이 바뀌면 한 단계 안으로 들어간 것이고, 앞에 나온 꼴이 다시 나오면 그 단계로 돌아온 것이다:
    '3) 머리말 (1) A (2) B 4) C' → (1)·(2)는 3)의 하위, 4)는 아니다. 하위 항목이 없는 머리말은 그대로 둔다."""
    levels: list[str] = []
    depths = []
    for kind, _ in items:
        levels = levels[: levels.index(kind) + 1] if kind in levels else [*levels, kind]
        depths.append(len(levels))
    out = []
    head, at = "", 0  # 지금 열려 있는 병용 머리말과 그 깊이
    for i, (_, t) in enumerate(items):
        if head and depths[i] > at:
            out.append(t if _SAYS_TOGETHER.search(t) else f"{head} {t}")
            continue
        head = ""
        if _DRUG_LIST_HEAD.match(t) and depths[i + 1 : i + 2] > [depths[i]]:
            head, at = t.rstrip(" :：") + ":", depths[i]  # 내용은 하위 항목에 실리므로 머리말만 따로 두지 않는다
        else:
            out.append(t)
    return out


def split_items(field: str) -> list[dict[str, Any]]:
    """'1. 다음 환자에는 투여하지 말 것: 1) … 2) … 2. 다음의 약을 사용하지 말 것: …' → 항목 목록 (머리말만 남은 항목은 버림)."""
    split = ITEM_SPLIT if FIX_PAREN_NUMBERS else _OLD_ITEM_SPLIT
    # '…진균감염환자 7)2세 이하의 영아': 앞 항목이 '환자'로 끝났으면 뒤 숫자는 기준이 아니라 항목 번호다
    field = re.sub(r"(?<=환자)(\s\d{1,2}\))(?=\d)", r"\1 ", field)
    out = []
    parts = NEW_SECTION.split(" " + field)
    for k, sec in enumerate(p for p in parts if p.strip()):
        sec = sec.strip()
        co = bool(CO_MED.search(sec.split(":")[0])) if ":" in sec else False
        body = SECTION_HEAD.sub("", sec) if SECTION_HEAD.match(sec) else sec
        site = bool(SITE_HEAD.search(sec.split(":")[0]))
        items = _numbered(split, body) or [("", body)]
        for t in _keep_drug_list_head(items):
            t = HEAD.sub("", t).strip()
            if not t or re.fullmatch(r"[\s.:：]*", t) or (FIX_PAREN_NUMBERS and HEAD_ONLY.match(t)):
                continue
            if _NOT_ITEM.match(t):
                continue
            # 부위 이름만 적힌 짧은 항목('눈')은 머리말의 뜻을 붙여야 금기로 읽힌다
            if t == "눈" or (site and re.fullmatch(r"[가-힣]{1,3}", t)):
                t = f"{t}에 사용하지 말 것"
            out.append({"text": t, "section": k, "co_medication": co})
    return out


def _age_months(n: int, unit: str) -> int:
    return n * 12 if unit == "세" else (n if unit == "개월" else n // 4)


def form_restriction(text: str, form: str) -> str | None:
    """'(주사제에 한함)' 같은 제형 한정: 이 약 제형과 다르면 'other', 같으면 'same', 제형 말이 없으면 None."""
    seen = None
    for m in RESTRICT.finditer(text):
        words = [k for k in FORM_WORDS if k in m.group(1)]
        if not words:
            continue
        ok = any(any(x in (form or "") for x in FORM_WORDS[k]) for k in words)
        seen = "same" if ok else (seen or "other")
        if ok:
            return "same"
    return seen


def _or_head(cond: str) -> str:
    """'A인 경우' 여럿을 '…거나'로 잇는 앞쪽 조건: '…이 있는 경우'→'…이 있거나', '…보이는 경우'→'…보이거나',
    '…불내성인 경우'→'…불내성이거나'. 다른 모양은 '… 경우나' (낱말은 바꾸지 않음, PR #152 추가 리뷰)."""
    if cond.endswith("는 경우"):
        return cond[: -len("는 경우")] + "거나"
    if cond.endswith("인 경우"):
        return cond[: -len("인 경우")] + "이거나"
    return cond + "나"


def _join_or(conds: list[str]) -> str:
    return " ".join(_or_head(c_) for c_ in conds[:-1]) + " " + conds[-1]


# 앞 조건을 구체적으로 풀어 주는 괄호: '위운동 촉진이 위험한 환자(위장관출혈, 기계적 폐쇄증 또는 천공이 있는 환자)'.
# 지우면 '위운동 촉진이 위험한 경우'만 남아 보호자가 무엇인지 알 수 없다. 이유 설명·참조 괄호는 아니다.
SPEC_PAREN_TAIL = re.compile(r"\s*(?:(?:이|가)\s*)?(?:있는\s*)?환자\s*$")


# 앞 낱말의 예를 늘어놓은 괄호: 'MAO억제제(항우울제, 정신병치료제, 감정조절제 등)', '전해질 불균형(저칼륨혈증, 고칼륨혈증)'.
# 지우면 보호자가 무슨 약·병인지 알 수 없다. 이유 설명·참조·한정 괄호는 예가 아니다
_NOT_EXAMPLES = re.compile(
    r"한함|한한다|참\s*[조고]|제외|항\s*$|[있없된한]다|있음|함\s*\.?$|수\s*[있잇]|보고|때문|으므로|통해|경우|환자|[.:：<>%]|\d\s*%"
)


# 쉼표가 있어도 예시가 아니라 앞 낱말을 바꿔 말한 풀이: '저류(고임,쌓임)', '영아(젖먹이, 갓난아기)', '주사(딸기코, rosacea)'
_GLOSS_LIST = re.compile(r"고임|쌓임|갓난아기|^[^,]+,\s*[a-z][a-z ]+$")


def _is_examples(c: str) -> bool:
    # '예:' 머리말의 쌍점만 예외로 둔다. 뒤의 한정·이유·참조 문장은 여전히 예시가 아니다 (PR #307).
    prefix = re.match(r"\s*(?:예|예시)\s*[:：]\s*", c)
    body = c[prefix.end() :].strip() if prefix else c.strip()
    if not body or _GLOSS_LIST.search(body) or _NOT_EXAMPLES.search(body):
        return False
    return bool(prefix or re.search(r"[,，]|\s등$", body))


def _paren(m: re.Match[str]) -> str:
    """숫자 기준 괄호, 짧은 용어 풀이 괄호, 예를 늘어놓은 괄호, 앞 조건을 풀어 쓴 '…환자' 괄호만 남긴다.
    한정·참조·제외·이유 설명은 뺀다."""
    c = m.group(0)[1:-1]
    if THRESH.search(m.group(0)):
        return m.group(0)
    if FIX_PERIOD and PERIOD.search(c):
        return "(" + c.strip().rstrip(".").strip() + ")"
    if _is_examples(c):
        return "(" + c.strip() + ")"
    if len(c) <= 12 and not re.search(r"한함|한한다|참조|제외|있다|수\s*있|\d|,|\.", c):
        return m.group(0)
    if SPEC_PAREN_TAIL.search(c) and not re.search(r"한함|한한다|참조|제외|있다|된다|수\s*있|[()]", c):
        return "(" + SPEC_PAREN_TAIL.sub("", c).strip() + ")"
    return ""


# 원문 조건이 '환자'를 꾸미는 말로 끝남: '…을 보이는', '…을 가진', '불내성인', '치료를 받은' → 뒤에 '경우'만 (PR #152 추가 리뷰)
ADNOMINAL = re.compile(r"(?:는|던|가진|지닌|알려진|[받있같없많높낮]은|(?:[가-힣]성|중|상태)인|된|한)$")
# '…중단한 후 2주 이내의 (환자)', '혼수상태의 (환자)' → '…이내인 경우' ('주의'·'동의' 같은 낱말은 아님)
GENITIVE = re.compile(r"(?<![주회동정협논])의$")


def _literal(core: str) -> str:
    """원문 낱말 그대로 조건구: '…과민반응' → '…과민반응이 있는 경우', '…있는' → '…있는 경우',
    '…보이는' → '…보이는 경우', '…2주 이내의' → '…2주 이내인 경우'."""
    if ADNOMINAL.search(core):
        return f"{core} 경우"
    if GENITIVE.search(core):
        return f"{core[:-1]}인 경우"
    core = re.sub(r"(이|가)$", "", core).strip()
    base = re.sub(r"\([^()]*\)", "", core).strip()
    return f"{core}{_josa(base, '이', '가')} 있는 경우"


REASON_TAIL = re.compile(r"수\s*있으므로|때문에|우려가\s*있|위험이\s*있")
TAIL_PAREN = re.compile(r"\s*\(((?:[^()]|\([^()]*\))*)\)\s*\.?$")
# 사람이 아니라 몸 부위를 말하는 금기 항목 ('상처 또는 점막부위', '넓은 부위(체표면적의 10% 이상)')
SITE_ITEM = re.compile(r"부위(?:\s*\([^()]*\))?\s*\.?$")
# 나이 숫자 없이 대상만 적은 금기 항목 ('소아', '신생아', '소아 및 청소년')
POPULATION_ITEM = re.compile(
    r"^(?:(?:소아|영아|유아|영·유아|영유아|신생아|미숙아|청소년|어린이)(?:\s*(?:및|또는|,)\s*)?)+\.?$"
)


# '환자'로 끝나지 않는 금기 항목. 낱말은 원문 그대로 두고 조건구로만 읽는다.
#  쓰는 상황: '관상동맥 우회로술 전후에 발생하는 통증의 치료', '…소아에서 수술 후 관리' → '…에는 이 약을 먹이지 마세요'
#  병 이름만: '항이뇨호르몬 분비과잉 증후군 (SIADH)' → '…이 있는 경우'
SITUATION_ITEM = re.compile(r"^[^.:]{4,80}(?:의\s*치료|수술\s*후\s*관리)\.?$")
# 병 이름 끝말: …증후군·…질환·…증·…병, 그리고 …감염·…염 ('치료되지 않은 기생충 안과 감염', '단순포진 각막염')
DISEASE_ITEM = re.compile(
    r"^[^.:,]{2,40}(?:증후군|질환|감염|[가-힣]{2}(?:증|병|염))(?:\s*\([A-Za-z0-9 -]{2,12}\))?\.?$"
)
# '…환자에게(는) 이 약을 투여하면 안 됩니다', '…환자에는 금기입니다. 반응은 …' → '…환자' (금지하는 말은 render가 붙인다)
_LEAD = re.compile(
    r"^(?:이\s*약은\s*(?=이\s*약)|(?:이\s*약은\s*)?[^,.]{1,15}(?:함유|포함)(?:하고|되어)\s*있(?:으\s*므로|어)\s*,?\s*)?(?:드물게\s*(?:일어나는\s*)?)?"
)
TABOO_TAIL = re.compile(
    r"환자(?:에\s*게?\s*는?|의\s*경우)\s*(?:(?:이\s*약을\s*)?(?:투여|복용|사용)(?:하면|해서는|하지)\s*(?:안\s*(?:된다|됩니다)|않는다)"
    r"|금기\s*(?:이다|입니다))\.?(?:\s*반응은[^.]*\.?)?\s*$"
)


# 앞 항목의 참조 괄호가 잘려 남은 머리: '일반적주의 항 참조) 리네졸리드 …'
_CUT_XREF = re.compile(r"^[^()]{0,40}항\s*참조\s*\)\s*")
# '…MAO저해제를 투여하는 것은 … 때문에 금기이다' → '…MAO저해제를 투여하는 경우' (간격·목적은 원문 그대로)
_ACT_TABOO = re.compile(
    r"([^.:]*?(?:투여|복용|사용|병용)[^.:]*?하는)\s*것(?:은|도)?(?:\s*또한)?[^.]*?금기(?:이다|입니다)\s*\.?"
)
# '이 약과 …의 병용투여는 금기이다'
_WITH_TABOO = re.compile(r"^([^.:]{4,80}(?:의|과|와)\s*병용\s*(?:투여)?)(?:는|은)\s*금기(?:이다|입니다)\s*\.?")
# '다음의 약을 투여받고 있는 환자: - … - …'
_WITH_LIST = re.compile(r"^다음의?\s*약[^:]{0,20}(?:투여|복용)\s*받고\s*있는\s*환자\s*[:：]\s*-?\s*(.+)$")
_WITH_ITEM = re.compile(r"^(?:[^,]{4,40}에\s*근거하여,\s*)?([^.:]{3,220}(?:과|와)의\s*병용)\s*\.?$")
_DRUG_NAMES = re.compile(r"^(?:[가-힣]{3,}(?:\s*,\s*|\s*$))+$")
_DRUG_GROUP = re.compile(
    r"([가-힣]+(?:(?:,| 및)\s[가-힣]+)*(?:제|\s?약물))\s*[:：]\s"
)  # '항응고 및 항혈전제: 티카그렐러, …'


# '…를 투여하고 있는 환자 정신질환 치료를 위해 …': 뒤 글이 같은 약을 다시 말하므로 앞머리만 뺀다
_SAME_PATIENT = re.compile(r"^[^,]{2,30}(?:있는|중인)\s*환자\s+(?=[가-힣]+\s*치료를\s*위해)")


def _combination(text: str) -> str | None:
    """함께 쓰거나 이어 쓰면 안 되는 약을 말하는 항목 → 조건구. 약 이름·용량·간격은 원문 그대로 두고, 모르는 꼴이면 None."""
    text = _CUT_XREF.sub("", text.strip())
    if acts := _ACT_TABOO.findall(text):
        rest = _ACT_TABOO.sub("", text)
        return (
            None
            if re.search(r"금기|투여하지|병용", rest)
            else ", ".join(f"{_SAME_PATIENT.sub('', a.strip())} 경우" for a in acts)
        )
    if m := _WITH_TABOO.match(text):
        groups = list(dict.fromkeys(_DRUG_GROUP.findall(text[m.end() :])))
        # 이름이 수십 개인 목록은 원문 분류 이름으로 줄이고, 그 분류의 모든 약이 아니라는 것을 밝힌다
        cond = m[1] + (f"({', '.join(groups)} 등 허가정보에 적힌 약)" if len(groups) >= 3 else "")
        return cond + _washout(m[1], text[m.end() :])
    found = _WITH_LIST.match(text)
    out = []
    for part in re.split(r"\s-\s", found[1]) if found else [text]:
        part = part.strip()
        if m := _WITH_ITEM.match(part):
            out.append(m[1])
        elif found and _DRUG_NAMES.match(part):
            out.append(f"{part}{_josa(part, '을', '를')} 투여받고 있는 경우")
        else:
            return None
    return ", ".join(re.sub(r"(과|와)의\s*병용$", r"\1 병용하는 경우", x) for x in out)


def _washout(cond: str, rest: str) -> str:
    """병용 금기 뒤 문장이 같은 약을 끊고 기다릴 기간을 말하면('… 최소 2 주 전에 MAO 억제제 사용이 중지되어야 한다') 원문 그대로 괄호로 붙인다.
    같은 약인지는 조건구의 영문 약 이름·'…제' 낱말이 뒤 문장에도 있는지로 본다."""
    if not FIX_PERIOD:
        return ""
    names = set(re.findall(r"[A-Z][A-Z0-9-]{1,}", cond)) | set(
        re.findall(r"[가-힣]{2,}제(?=와|과|의|를|을|\s|$)", cond)
    )
    for s in re.split(r"(?<=다)\.\s*", rest):
        s = s.strip().rstrip(".").strip()
        if s and PERIOD.search(s) and any(n in s for n in names) and len(s) <= 120:
            return f"({s})"
    return ""


def _combination_keys(cond: str) -> list[list[str]]:
    """LLM이 이 병용 금기를 빠짐없이 말했는지 볼 낱말: 영문 이름(MAO), 쉼표로 이은 약 이름, 기간 숫자."""
    names = re.findall(r"[A-Z][A-Z0-9]{2,}", cond) + re.findall(
        r"([가-힣]{4,}?)(?=\s*,|(?:과|와) 병용하는|[을를] 투여받)", cond
    )
    nums = re.findall(r"\d+(?=\s*(?:주|일|개월|시간)\s*(?:이내|동안))", cond)
    return [[x] for x in dict.fromkeys(names)] + [[n] for n in nums]


# '중증 심혈관계 질환 환자 : 중증 고혈압, 심부전, … 환자(… 환자는 금기되지 않는다.)': 콜론 뒤가 어떤 병인지 풀어 쓴 목록
_DETAILED = re.compile(
    r"^([^.:：()]{2,40}?)\s*환자\s*[:：]\s*([^.:：()]*,[^.:：()]*?)(?:\s*환자)?\s*(\([^()]*\))?\s*\.?$"
)


def _detailed_condition(m: re.Match[str]) -> str | None:
    """앞 병 이름 + 괄호 속 목록. 괄호로 적힌 예외('…는 금기되지 않는다')도 남긴다. 목록이 문장이면 None."""
    head, names, note = m[1].strip(), m[2].strip(), (m[3] or "").strip("() .")
    if REASON_TAIL.search(names) or re.search(r"(?:다|것)$", names):
        return None
    if ADNOMINAL.search(names):  # '…위험인자를 지닌' 뒤의 '환자'는 떼면 말이 끊긴다
        names += " 환자"
    detail = f"({names}{'; ' + note if note and '참조' not in note else ''})"
    if ADNOMINAL.search(head):
        return f"{head} 경우{detail}"
    return f"{head}{detail}{_josa(head, '이', '가')} 있는 경우"


def _condition(text: str, form: str) -> str | None:
    """항목 원문 → '…인 경우' 조건구. 못 바꾸면 None (지어내지 않음).

    못 바꾼 항목 중 예시 괄호 '(예: 심한 우울증으로 입원 환자)'의 쌍점 때문에 '머리말: 본문' 꼴로 보고 버린 것은
    쌍점만 쉼표로 바꿔 한 번 더 본다 (뜻은 같다). 원래 바뀌던 항목('(예 : 혈우병)')은 그대로 둔다.
    """
    got = _condition_once(text, form)
    if got is None and _EXAMPLE_COLON.search(text):
        got = _condition_once(_EXAMPLE_COLON.sub(r"(\1, ", text), form)
    return got


_EXAMPLE_COLON = re.compile(r"\((예|예시)\s*[:：]\s*")


def _condition_once(text: str, form: str) -> str | None:  # noqa: C901
    text = _CUT_XREF.sub("", text)
    # '크롬 친화 세포종 환자: 심각한 고혈압을 유발할 수 있으므로 …' → 콜론 뒤가 이유 설명일 때만 빼고 '…환자'까지.
    # 'MAO 저해제를 투여 중인 환자 : … 중단 후 14일 이내에 …'처럼 콜론 뒤가 조건을 더 말하면 자르지 않는다 (조건 손실)
    head = re.match(r"(.*?환자)\s*[:：]\s*(.+)$", text.strip())
    if head and REASON_TAIL.search(head.group(2)) and not re.search(r"\d|이내|병용|중단|투여\s*중", head.group(2)):
        text = head.group(1)
    if detailed := _DETAILED.match(text.strip()):
        return _detailed_condition(detailed)
    text = text.strip()
    if POPULATION_ITEM.match(text.strip()):
        return f"{text.strip().rstrip('.')}인 경우"
    if SITUATION_ITEM.match(text) and not re.search(r"환자|사용되|투여", text):
        return text.rstrip(".")
    if DISEASE_ITEM.match(text) and not re.search(r"환자|[을를]\s", text):
        return _literal(text.rstrip("."))
    if re.fullmatch(r"[^.:]{10,140}목적이\s*아닌\s*투여\.?", text):  # '…중대한 감염 치료 목적이 아닌 투여'
        return text.rstrip(".")
    text = re.sub(r"(과민(?:반응|증)\S*\s[^.]{0,12})사람\s*\.?$", r"\1환자", text)
    if SITE_ITEM.search(text) and "환자" not in text:
        t = text.strip().rstrip(".").strip()
        return t if len(t) <= 60 else None
    # 끝에 붙은 이유 설명·참조 괄호('(항콜린 작용에 의해 안(눈)압이 … 수 있다)', '(5. 상호작용항 참조)')는 먼저 뗀다 (괄호 속 괄호 한 겹까지)
    while (
        (tail := TAIL_PAREN.search(text))
        and (EXPLANATION.search(tail.group(1)) or "참조" in tail.group(1))
        and not CONDITION_PAREN.search(tail.group(0))
        and not (FIX_PERIOD and PERIOD.search(tail.group(1)))
    ):
        text = text[: tail.start()]
    m = re.search(r"\s*환자\s*(\([^()]*\))\s*\.?$", text)
    if m and THRESH.search(m.group(1)):  # '…환자(사구체 여과율 <10 mL/분)' → 숫자 괄호를 앞으로
        text = text[: m.start()] + m.group(1) + " 환자"
    elif m and (
        not (FIX_CONDITION_PAREN and CONDITION_PAREN.search(m.group(1))) or (FIX_PERIOD and PERIOD.search(m.group(1)))
    ):
        # '…위험한 환자(위장관출혈 … 환자)'·'울혈성 심부전 환자 (NYHA II - IV)' → 조건구 뒤에 (남길 괄호만). 제안 36 조건 괄호는 아래에서
        kept = _paren(re.match(r".*", m.group(1)))
        base = _condition(text[: m.start()] + " 환자", form)
        return f"{base}{kept}" if base and kept else base
    if FIX_CONDITION_PAREN:
        found = [c for c in CONDITION_PAREN.finditer(text) if not EXPLANATION.search(c.group(1))]
        conds = [c.group(1).strip() for c in found]
        if conds:
            rest = text
            for c in found:
                rest = rest.replace(c.group(0), "", 1)
            base = _condition(rest.strip(), form)
            return f"{base}({'; '.join(conds)})" if base else None
    t = re.sub(r"\([^()]*\)", _paren, text)
    t = re.sub(r"\([^()]*$", "", t).strip().rstrip(".").strip()  # 요약에서 잘린 여는 괄호 뒤
    t = re.sub(
        r"^이\s*약(?:은|에는)\s*[^,]*?(?:함유|포함)(?:하고|되어)\s*있으므로,?\s*(.*?환자)에게는\s*(?:투여|복용|사용)(?:하면|해서는)\s*안\s*된다$",
        r"\1",
        t,
    )
    t = TABOO_TAIL.sub("환자", t)
    m = re.match(
        r"^(?:([^,]+?)의\s*경우,\s*)?(?:[^,]*?(?:함유|포함)하고\s*있으므로,\s*)?(.*?)\s*환자(?:의\s*경우)?(?:\s*이\s*약을\s*\S+\s*안\s*된다)?$",
        t,
    )
    if not m:
        return None
    pre_form, core = m.group(1), m.group(2).strip()
    if pre_form:  # 제형 조건: 이 약 제형과 맞을 때만
        keys = next((v for k, v in FORM_OF.items() if pre_form.endswith(k)), None)
        if not keys or not any(x in (form or "") for x in keys):
            return None
    core = _LEAD.sub("", core).strip()
    # 출력에는 예시를 남기고, 조건구 자체의 길이·형태를 검사할 때만 뺀다.
    shape = re.sub(r"\(([^()]*)\)", lambda m: "" if _is_examples(m[1]) else m[0], core)
    if not shape.strip() or ":" in shape or len(shape) > 120 or re.search(r"다\.\s", shape):
        return None
    parts = [
        x.strip()
        for x in re.split(r"\s*환자(?:와|,|\s*또는|\s*및)\s*(?=(?:[^()]*\([^()]*\))*[^()]*$)", core)
    ]
    if (
        len(parts) > 1 and all(parts) and not re.search(r"과민", core)
    ):  # 'A 환자와 B 결핍환자' → 'A이 있거나 B이 있는 경우'
        each = [_condition(x + " 환자", form) for x in parts]
        if all(each):
            return _join_or([c for c in each if c])
    return _age_then_condition(core) or _literal(core)


# 대상이 '질환 조건 + 나이'로 끝나는 금기('중증 간장애가 있는 18세 미만 환자')는 나이를 앞에 두고 조건을 잇는다.
# 예전 '중증 간장애가 있는 18세 미만이 있는 경우'는 뜻은 맞지만 읽기 어려웠다 (#198 리뷰 뒤 확인). 나이로 끝나는 대상에만 쓴다
_AGE_LAST = re.compile(
    r"^(?P<cond>.+?(?:있는|없는|인|된|받은|받는))\s+(?P<age>(?:만\s*)?\d+\s*(?:세|개월)\s*(?:미만|이하))(?:의)?"
    r"(?:\s*(?P<who>소아|어린이|청소년|영아|유아|환아))?$"
)


def _age_then_condition(core: str) -> str | None:
    m = _AGE_LAST.match(core.strip())
    if not m:
        return None
    who = f" {m.group('who')}" if m.group("who") else ""
    return f"{m.group('age')}{who}이고 {m.group('cond')} 경우"


_PED_GROUP_WORD = r"(?:어린이|소아|청소년|유아|영아|신생아|영\s*[·ㆍ・]\s*유아|유\s*[·ㆍ・]\s*소아)"
_PED_GROUP_ONLY = re.compile(
    rf"^\s*(?:\d+\)\s*)?({_PED_GROUP_WORD}(?:\s*(?:및|또는|,|와|과)\s*{_PED_GROUP_WORD})*)\s*\.?\s*$"
)


def _ped_group_only(text: str) -> str | None:
    """괄호(이유 설명)를 뺀 항목이 소아 집단 낱말만이면 그 대상 원문, 아니면 None."""
    m = _PED_GROUP_ONLY.match(re.sub(r"\([^()]*\)", "", text))
    return m.group(1).strip() if m else None


# 성인 집단 낱말과 소아 집단 낱말만 나열한 항목('임산부와 소아', '임부 및 소아')
_ADULT_GROUP_WORD = r"(?:임부|임산부|임신부|수유부|고령자|노인)"
_GROUP_LIST = re.compile(
    rf"^\s*(?:\d+\)\s*)?(?:{_ADULT_GROUP_WORD}|{_PED_GROUP_WORD})(?:\s*(?:및|또는|,|와|과)\s*(?:{_ADULT_GROUP_WORD}|{_PED_GROUP_WORD}))+\s*\.?\s*$"
)


def _ped_in_group_list(text: str) -> str | None:
    """성인·소아 집단 낱말만 나열한 항목이면 소아 집단 + 적용 범위 괄호('(해당제제에 한함)')로 만든 조건, 아니면 None."""
    bare = re.sub(r"\([^()]*\)", "", text)
    if not _GROUP_LIST.match(bare) or not re.search(_ADULT_GROUP_WORD, bare):
        return None
    peds = re.findall(_PED_GROUP_WORD, bare)
    if not peds:
        return None
    scope = "".join(p for p in re.findall(r"\([^()]*\)", text) if _PLAIN_SCOPE_WORD.search(p))
    return f"{_josa_join(peds)}{scope}인 경우"


def _josa_join(words: list[str]) -> str:
    return " 및 ".join(dict.fromkeys(w.strip() for w in words))


# 문장으로 쓴 나이 금기: 나이가 하나이고, 그 나이의 소아 집단에게 쓰지 말라는 금지 동사로 끝난다.
# 병용·용량·경우처럼 다른 조건이 있으면 보지 않는다 (그건 나이만의 금기가 아니다).
# 마지막 문장의 주어가 나이 + 소아 집단 낱말로 시작해야 한다: '중증 간장애가 있는 18세 미만 환자에게는 …'처럼 앞에 다른 조건이
# 붙으면 그 나이 전체가 금기인 것이 아니다 (#198 리뷰). 질환 낱말 목록으로 거르면 목록에 없는 병('천식이 있는 …')을 놓치므로
# 낱말이 아니라 문장 꼴로 본다. 앞 문장('… 연구가 충분하지 않다. 따라서 이 약은 18세 미만의 …')과 이음말·이유 절은 받는다
_AGE_SENTENCE_LEAD = re.compile(r"^(?:\d+\)\s*)?(?:(?:따라서|그러므로|그러나|또한)\s*,?\s*)?(?:이\s*약은\s*)?")
_AGE_SENTENCE = re.compile(
    rf"^(?:만\s*)?(\d+)\s*(세|개월)\s*(미만|이하)(?:의)?\s*{_PED_WORD}(?:\s*(?:및|또는|,|와|과)\s*{_PED_WORD})*"
    r"(?:에게(?:는)?|에는|은|는)\s*(?:이\s*약을?\s*)?(?:투여|사용|복용)(?:해서는|하여서는|하면)\s*안\s*된다\.?\s*$"
)
_AGE_SENTENCE_OTHER = re.compile(r"병용|함께|경우|용량|mg|제외|외에는|수술")


def _age_sentence_limit(text: str) -> tuple[int, int, list[str]] | None:
    """문장 꼴 나이 금기의 (하한 개월, 상한 개월, [숫자, 단위, 미만·이하]), 아니면 None."""
    bare = re.sub(r"\([^()]*\)", "", text).strip()
    if len(re.findall(r"\d+\s*(?:세|개월)", bare)) != 1 or _AGE_SENTENCE_OTHER.search(bare):
        return None
    last = re.split(r"(?<=다)\.\s+", bare)[-1].strip()
    last = _AGE_SENTENCE_LEAD.sub("", last, count=1)
    if lead := _REASON_LEAD.match(last):  # '성장에 영향을 줄 수 있으므로, 18세 미만의 …'
        last = _AGE_SENTENCE_LEAD.sub("", last[lead.end() :], count=1)
    m = _AGE_SENTENCE.match(last)
    if not m:
        return None
    lo = _age_months(int(m.group(1)), m.group(2))
    hi = lo + (12 if m.group(2) == "세" else 1) if m.group(3) == "이하" else lo
    return lo, hi, [m.group(1), m.group(2), m.group(3)]


# '대상: 이유', '대상 [이유]', '대상 이유 문장.' 꼴. 대상은 '환자'로 끝나고, 뒤는 이유 설명(문장 끝 '다')이어야 한다.
# 병용 대상('… 투여받고 있는 환자: …')은 병용 금기 경로가 따로 보므로 여기서 다루지 않는다
_HEAD_COMED = re.compile(r"병용|함께|투여받|투여\s*중|복용\s*중|복용하는|복용\s*환자|억제제|저해제|유도제")
_SENTENCE_TAIL = re.compile(r"(?:다|않음|없음)\s*\.?\s*$")
_REST_NOT_EXPLANATION = re.compile(
    r"^(?:혹은|또는|및|이나|그리고|,)|병용|투여하지|투여해서는|투여하면|사용하지|사용해서는|복용하지|복용해서는|금기|금지"
)


# '안구감염 … 환자 이 약은 … 안구감염 또는 안구주위 감염 환자에게 금기이다.': 앞의 대상을 문장으로 다시 말한 것
_SAME_TABOO_AGAIN = re.compile(r"^이\s*약은\s[^.]*환자에게\s*금기(?:이다|입니다)\s*\.?$")


def _head_before_explanation(text: str) -> str | None:
    t = re.sub(r"^\s*(?:\d+\)\s*|[•·\-－:]\s*)", "", text).strip()
    depth = 0
    for i, ch in enumerate(t):
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth = max(depth - 1, 0)
        elif depth:
            continue
        elif ch in ":：[" or (ch in " ." and t[i - 2 : i] == "환자"):
            head, rest = t[:i].strip(), t[i:].lstrip(" .:：").strip()
            if (
                not re.search(r"(?:환자|환아)(?:\s*\([^()]*\))?$", head)
                or len(_ENGLISH_GLOSS.sub("", head)) > 80
                or _HEAD_COMED.search(head)
                or "다음" in head
            ):
                return None
            # 뒤가 대상을 더 늘어놓거나('… 환자 혹은 …', '… 환자 및 …') 금지 서술을 이어 가면 이유 설명이 아니다
            if _SAME_TABOO_AGAIN.match(rest):
                return head
            if _REST_NOT_EXPLANATION.search(rest):
                return None
            # 대괄호 이유 '출혈성 대장염 환자 [장관출혈성대장균(O-157)… 우려가 있다]' (남은 문제 43)
            rest = re.sub(r"^\[(.*)\]\s*\.?$", r"\1", rest)
            return head if rest and _SENTENCE_TAIL.search(rest) else None
    return None


_FULL_WIDTH = str.maketrans("，．（）：", ",.():")


def _plain_text(text: str) -> str:
    """원문의 전각 문장 부호와 줄바꿈으로 갈라진 낱말을 바로잡은 글 (읽는 규칙이 같은 문장을 알아보게). 뜻은 바꾸지 않는다."""
    t = re.sub(r"^\s*:\s*", "", text.translate(_FULL_WIDTH))
    t = re.sub(r"안\s*된\s+다", "안 된다", t)
    t = re.sub(r"환자에\s+게(?=\s*는)", "환자에게", t)
    t = re.sub(r"참\s+조", "참조", t)
    # '허혈성 심장질환자'는 '심장질환 + 환자'다. 그대로 두면 '환자'만 떼어 '심장질이 있거나'가 된다. '간질환자'는 간질과 헷갈려 두지 않는다
    t = re.sub(r"(?<=[장관맥])(\s*)질환자(?![가-힣])", r"\1질환 환자", t)
    t = re.sub(r"(?<=환자)\s*및\s*/\s*또는", " 또는", t)
    t = re.sub(r"(투여|사용|복용)\s+(?=(?:하면|해서는)\s*안)", r"\1", t)
    return re.sub(r"::\s*(?=Lapp)", "", t).replace("유 당분해효소", "유당분해효소")


def _adult_only(t: str) -> bool:
    """성인 집단 금기인지: '임산부'만 적힌 항목이거나, 괄호 밖에 성인 낱말이 있다 ('(고령자나 허약한 환자의)' 한정어는 주어가 아니다)."""
    return bool(re.fullmatch(rf"{_ADULT_GROUP_WORD}\s*\.?", t) or ADULT.search(re.sub(r"\([^()]*\)", "", t)))


def classify(item: dict[str, Any], age_months: int | None, allergies: list[str], form: str) -> dict[str, Any]:
    t = _plain_text(item["text"])
    if item["co_medication"]:
        return {"class": "co_medication"}
    if ped := _ped_in_group_list(t):
        # '임산부와 소아'처럼 성인 집단과 소아 집단을 함께 적은 금기는 소아 집단만 옮긴다. 예전에는 성인 낱말 때문에
        # 통째로 빠졌다(소아에게 금기인 가글액). 소아 집단만 적힌 항목과 같은 제형 한정·신생아 거르기를 거친다
        # (#198 리뷰: '임산부 및 신생아'가 6세에게, '임부 및 소아(주사제에 한함)'가 정제에 나왔다)
        if form_restriction(t, form) == "other":
            return {"class": "not_applicable_form"}
        if age_months is not None and age_months >= 12 and _newborn_only(ped.removesuffix("인 경우")):
            return {"class": "not_applicable"}
        return {"class": "unknown", "condition": ped, "combination": False, "verbatim": True}
    if _adult_only(t):
        return {"class": "out_of_scope"}
    if age := _classify_age(t, age_months):
        return age
    if any(a and a in t for a in allergies):
        return {"class": "registered"}
    if form_restriction(t, form) == "other":
        return {"class": "not_applicable_form"}
    if age_months is not None and age_months >= 12 and _newborn_only(t):
        return {"class": "not_applicable"}
    return _classify_condition(t, age_months, form)


# 문장으로 쓴 금기를 조건구로 읽는 규칙 (남은 문제 43·120). 낱말은 원문 그대로 두고 문장 끝만 '…경우'로 바꾼다
_SENTENCE_TABOOS: tuple[tuple[re.Pattern[str], str, bool], ...] = (
    # 케토티펜: '이 약은 천식의 치료로 사용되는 코르티코스테로이드(흡입 또는 전신 치료)의 대체 치료제로 사용되어서는 안된다.'
    (
        re.compile(r"^이\s*약은\s*([^.]{4,80})의\s*대체\s*치료제로\s*사용되어서는\s*안\s*된다\.?$"),
        r"\1의 대체 치료제로 사용하는 경우",
        False,
    ),
    # 데스모프레신: '이 약은 야뇨증 치료시 정상혈압환자에만 투여한다.'
    (
        re.compile(r"^이\s*약은\s*([가-힣\s]{2,20}?)\s*치료\s*시\s*정상\s*혈압\s*환자에만\s*투여한다\.?$"),
        r"\1 치료 시 정상혈압이 아닌 경우",
        False,
    ),
    # 로페라미드: '장폐색증, … 때문에 연동억제를 피해야 하는 환자에 투여하지 않으며, … 장폐색증이 나타나면 이 약을 즉시 중단해야 한다.'
    (
        re.compile(
            r"^([^.]{10,120}하는)\s*환자에\s*투여하지\s*않으며,\s*([^.]{4,40})이\s*나타나면\s*이\s*약을\s*즉시\s*중단해야\s*한다\.?$"
        ),
        r"\1 경우, \2이 나타나는 경우",
        False,
    ),
    # 메트로니다졸: '… 2주 이내 디설피람을 복용한 환자에게 이 약을 투여해서는 안 된다.'
    (
        re.compile(
            r"^(?:이\s*약은\s*디설피람을[^.]*\.\s*)(\d+\s*주\s*이내\s*디설피람을\s*복용한)\s*환자에게\s*이\s*약을\s*투여해서는\s*안\s*된다\.?$"
        ),
        r"\1 경우",
        True,
    ),
    (
        re.compile(
            r"^(?:이\s*약은\s[^.]*알코올[^.]*\.\s*)이\s*약의\s*(투여기간\s*중\s*및\s*투여\s*후\s*최소\s*\d+\s*일\s*동안)은\s*알코올의\s*섭취를\s*중단한다\.?$"
        ),
        r"\1 알코올을 섭취하는 경우",
        True,
    ),
    # 부위: '눈 및 눈꺼풀에 사용하지 않는다 (…)', '안과용으로 사용하지 말 것', '비강(코안) 내 사용하지 말 것'
    (
        re.compile(
            r"^((?!.*다음)[가-힣()\s]{1,30}?(?:에|으로|내))\s*사용하지\s*(?:말\s*것|않는다)\s*\.?\s*(?:\([^()]*있다\.?\))?$"
        ),
        r"\1 사용하는 경우",
        False,
    ),
    # '질, 방광, 구강 등의 점막면 (쇽이 나타났다는 …'처럼 이유 괄호가 닫히지 않은 부위
    (re.compile(r"^([가-힣,\s]{2,30}점막면)\s*\((?=[^()]*(?:보고|있다))[^()]*$"), r"\1", False),
    # 인공수정체 예외: '… 파열이 있는 환자. 인공수정체안 환자에서의 레이저후낭절개술은 이 약의 금기에 해당하지 않는다.'
    (
        re.compile(r"^([^.]{4,80}있는)\s*환자\.\s*([^.]{4,60})은\s*이\s*약의\s*금기에\s*해당하지\s*않는다\.?$"),
        r"\1 경우(\2은 해당하지 않음)",
        False,
    ),
)


def _sentence_taboo(t: str) -> tuple[str, bool] | None:
    """문장으로 쓴 금기 → (조건구, 함께 쓰는 약·음식 조건인가), 규칙에 없으면 None."""
    t = re.sub(r"\s+", " ", t).strip()
    for rx, form, together in _SENTENCE_TABOOS:
        if m := rx.match(t):
            return re.sub(r"\s+", " ", m.expand(form)).strip(), together
    return None


# 'A 환자 또는 B가 의심되는 2세 미만의 소아': 나이가 지나도 A는 남는다
_OR_YOUNG = re.compile(
    r"^(?P<a>.{4,140}?환자)\s*또는\s*(?P<b>[^,]{4,60}?(?:되는|있는|인))\s*(?P<age>\d+\s*세\s*미만)의?\s*소아\s*(?:\([^()]*참[조고]\))?\.?$"
)


def _or_young_condition(t: str, age_months: int | None, form: str) -> str | None:
    m = _OR_YOUNG.match(t.strip())
    if not m:
        return None
    first = _condition(m["a"], form) or f"{m['a']}인 경우"
    if _age_passed(m["age"], age_months):
        return first
    return _join_or([first, f"{m['age']}이고 {m['b']} 경우"])


def _classify_condition(t: str, age_months: int | None, form: str) -> dict[str, Any]:
    """나이·알레르기·제형으로 정해지지 않은 항목: 병용 조건 → 조건구 → '대상: 이유'의 대상 → 원문 그대로."""
    if found := _sentence_taboo(t):
        return {"class": "unknown", "condition": found[0], "combination": found[1]}
    if cond := _or_young_condition(t, age_months, form):
        return {"class": "unknown", "condition": cond, "combination": False}
    if cond := _combination(t):
        return {"class": "unknown", "condition": cond, "combination": True}
    if cond := _condition(t, form):
        return {"class": "unknown", "condition": cond, "combination": False}
    if (head := _head_before_explanation(t)) and (cond := _condition(head, form)):
        # '… 환자: (이유 설명)'·'… 환자 [이유]'·'… 환자 (이유 문장)'은 앞의 대상만 본다
        return {"class": "unknown", "condition": cond, "combination": False}
    return _classify_verbatim(head or t, age_months)


def _classify_age(t: str, age_months: int | None) -> dict[str, Any] | None:
    """나이만으로 정해지는 금기 항목의 분류 ('2세 미만', 문장 꼴 '18세 미만의 어린이와 청소년에게 사용해서는 안 된다'), 아니면 None."""
    m = AGE_ONLY.match(re.sub(r"\([^()]*\)", "", t))
    if m:
        lo = _age_months(int(m.group(1)), m.group(2))
        hi = lo + (12 if m.group(2) == "세" else 1) if m.group(3) == "이하" else lo
        if age_months is None:
            return {"class": "unknown_age", "limit_months": [lo, hi]}
        # '1세 이하'(hi=24개월)는 만 1세인 22개월에게도 금기다. 예전에는 lo~hi를 unknown_age로 두었는데
        # 그 분류를 안내하는 코드가 없어 금기가 조용히 빠졌다 (소아 6차 train 18번, 6번 생성 모두)
        return {"class": "applies" if age_months < hi else "not_applicable", "limit_months": [lo, hi]}
    if lim := _age_sentence_limit(t):
        # '… 18세 미만의 어린이와 청소년에게 사용해서는 안 된다'처럼 문장으로 쓴 나이 금기도 나이만 있는 항목과 같이 본다
        lo, hi, label = lim
        if age_months is None:
            return {"class": "unknown_age", "limit_months": [lo, hi], "age_label": label}
        return {
            "class": "applies" if age_months < hi else "not_applicable",
            "limit_months": [lo, hi],
            "age_label": label,
        }
    return None


def _classify_verbatim(text: str, age_months: int | None) -> dict[str, Any]:
    """_condition이 못 바꾼 항목의 분류. 원문 그대로 목록에 넣을 수 있으면 unknown(verbatim), 아니면 전처럼 unparsed."""
    cond = _fallback_condition(text, age_months)
    if cond == _NOT_APPLICABLE:
        return {"class": "not_applicable"}
    if not cond:
        return {"class": "unparsed"}
    # verbatim: 원문 낱말 그대로 옮긴 항목. 확인 낱말(_keys)이 '소아'·'최근의'처럼 흔한 첫 낱말뿐일 수 있어
    # LLM 문장을 '이미 목록에 있는 금기'로 보고 지우는 근거로 쓰지 않는다 (llm_answer_fixes._fix_taboo)
    return {"class": "unknown", "condition": cond, "combination": False, "verbatim": True}


def _newborn_only(text: str) -> bool:
    """신생아(생후 28일 미만)·미숙아만 가리키는 금기인가. 다른 소아 집단이나 환자·병이 나란히 적혀 있으면 아니다
    ('핵황달 환자 또는 신생아'). 괄호 안에만 신생아가 있는 항목도 아니다."""
    t = re.sub(r"\([^()]*\)", "", text).strip(" .")
    if re.search(r"소아|영아|유아|어린이|청소년|환자", t):
        return False
    return all(re.search(r"(?:신생아|미숙아)$", p) for p in re.split(r"\s*(?:,|·|ㆍ|및|또는)\s*", t))


def _fallback_condition(text: str, age_months: int | None) -> str | None:
    """_condition이 문장으로 바꾸지 못한 항목을 조용히 버리지 않고 원문 그대로 목록에 넣을 수 있는지 본다."""
    if g := _ped_group_only(text):
        # 숫자 나이 없이 소아 집단만 적힌 금기('어린이 및 유ㆍ소아')는 원문 대상 그대로 목록에 넣는다
        return f"{g}인 경우"
    return _plain_item_condition(text, age_months)


# _condition이 못 바꾼 항목의 보수적 대체. 원문 낱말만 쓰고, 애매하면 넣지 않는다(unparsed 그대로).
# 명사구 항목: 동사로 끝나지 않고 '다음'·병용·'이 약'이 없으며 설명 괄호를 뗀 길이 60자 이하 → 원문 그대로
# 금지 문장: '… 환자에게 (이 약을) 투여해서는 안 된다' → '… 환자인 경우'
_PLAIN_COMED = re.compile(r"병용|함께\s*투여|와\s*같이\s*투여")
_PLAIN_EXPLAIN_PAREN = re.compile(r"\s*(?:\((?:[^()]|\([^()]*\))*\)|\[[^\[\]]*\])")
_PLAIN_EXPLAIN_WORD = re.compile(r"있다|있으며|있음|수 있|때문|보고|함유하고|참조|참고|[다음]\.?\s*$")
# 적용 범위를 정하는 괄호('(직장투여에 한함)', '(외용제 제외)')는 설명이 아니라 금기의 조건이라 지우지 않는다
_PLAIN_SCOPE_WORD = re.compile(r"한함|한한다|한정|제외|에만")
_PLAIN_ADULT = re.compile(r"^(?:임부|임산부|임신|수유|폐경|가임|여성|남성|고령|노인)")
# '뇌전증의 치료 시'처럼 아래 금기가 어느 적응증의 것인지 알리는 제목. 금기로 옮기면 치료할 병에 쓰지 말라는 뜻이 된다
_PLAIN_HEADING = re.compile(r"\s시\s*[.:：]?\s*$")
_PLAIN_VERB_END = re.compile(r"(?:다|함|음|것|않음|하지\s*말\s*것)\s*\.?\s*$")
_PLAIN_FORBID = re.compile(
    r"^(?:이\s*약을\s*)?(?P<who>[^.:]{2,60}?\s*(?:환자|환아|소아|어린이|청소년|영아|유아))에게(?:는)?\s*(?:이\s*약을?\s*)?(?:투여|사용|복용)(?:해서는|하여서는|하면)\s*안\s*된(?:다|며)"
)
# '이 약은 유당을 함유하고 있으므로, … 유전적인 문제가 있는 환자에게는 투여하면 안 된다'처럼 이유 절이 앞에 붙은 금지 문장.
# 대상의 영문 풀이 괄호('(galactose intolerance)')는 뜻이 같아 뺀다
_REASON_LEAD = re.compile(r"^[^,，]{2,60}(?:므로|때문에)\s*[,，]\s*")
_ENGLISH_GLOSS = re.compile(r"\s*\([A-Za-z][A-Za-z0-9 ,.'\-/]*\)")
_NOT_APPLICABLE = "__not_applicable__"


def _drop_explanation(m: re.Match[str]) -> str:
    """이유를 설명하는 괄호는 빼고, 적용 범위를 정하는 괄호와 병 이름 풀이 괄호는 그대로 둔다."""
    inner = m.group(0).strip()[1:-1].strip()
    return "" if _PLAIN_EXPLAIN_WORD.search(inner) and not _PLAIN_SCOPE_WORD.search(inner) else m.group(0)


def _reason_lead_target(t: str) -> str | None:
    """'이 약은 유당을 함유하고 있으므로, … 환자에게는 투여하면 안 된다' → '… 환자인 경우', 아니면 None."""
    lead = _REASON_LEAD.match(t)
    if not lead:
        return None
    rest = _ENGLISH_GLOSS.sub("", re.sub(r"투\s+여", "투여", t[lead.end() :]))
    m = re.match(
        r"^(?P<who>[^.:]{2,120}?\s*환자)(?:에(?:게)?(?:는)?|는)\s*(?:이\s*약을?\s*)?(?:투여|사용|복용)(?:(?:해서는|하여서는|하면)\s*안\s*된다|하지\s*않아야\s*한다)\.?\s*$",
        rest,
    )
    return f"{m.group('who').strip()}인 경우" if m and "(" not in m.group("who") else None


def _plain_excluded(t: str) -> bool:
    """원문 그대로 목록에 넣지 않는 항목: '다음' 머리말·병용·복용 중인 약·성인 대상·제목."""
    return bool(
        "다음" in t
        or _PLAIN_COMED.search(t)
        or re.search(r"투여받|투여\s*중|복용\s*중|억제제|저해제|(?:복용|투여)(?:하는|한)\s*(?:자|사람|환자)", t)
        or _PLAIN_ADULT.search(t)
        or _PLAIN_HEADING.search(t)
    )


def _age_passed(text: str, age_months: int | None) -> bool:
    """글 속 'N세 미만·이하' 기준을 이 아이가 이미 지났는가 (나이를 모르면 False)."""
    a = re.search(r"(?:만\s*)?(\d+)\s*세\s*(미만|이하)", text)
    return bool(
        a and age_months is not None and age_months >= int(a.group(1)) * 12 + (12 if a.group(2) == "이하" else 0)
    )


def _plain_item_condition(text: str, age_months: int | None = None) -> str | None:
    """목록에 넣을 원문 조건. 이 아이 나이에 맞지 않으면 _NOT_APPLICABLE, 바꿀 수 없으면 None."""
    t = re.sub(r"^\s*(?:\d+\)\s*|[•·\-－:]\s*)", "", text).strip()
    if _plain_excluded(t):
        return None
    if m := _PLAIN_FORBID.match(t):
        who = m.group("who").strip()
        if "(" not in who:
            # '활동성 결핵 감염이 있는 12세 미만 소아에게 …'처럼 다른 조건과 나이가 함께 든 대상은 둘 다 남긴다 (#198 리뷰).
            # 아이가 그 나이를 지났으면 해당 없음
            return _NOT_APPLICABLE if _age_passed(who, age_months) else (_age_then_condition(who) or f"{who}인 경우")
    if who := _reason_lead_target(t):
        return who
    if t.startswith("이 약") or re.search(r"환자\s+(?!및\s|또는\s)[^(\s]", t):
        return None
    t = _PLAIN_EXPLAIN_PAREN.sub(_drop_explanation, t).strip().rstrip(".").strip()
    if (a := re.search(r"(?:만\s*)?(\d+)\s*세\s*(미만|이하)", t)) and age_months is not None:
        if age_months >= int(a.group(1)) * 12 + (12 if a.group(2) == "이하" else 0):
            # 'A 환자 또는 2세 미만 소아'는 나이가 지나도 A가 남는다: 해당 없음으로 보지 않고 그대로 둔다(unparsed).
            # 나머지가 모두 소아 집단 낱말('소아 및 12세 미만의 어린이')이면 그 나이 기준의 같은 대상이라 해당 없음으로 본다
            rest = [
                p
                for p in re.split(r"\s*(?:또는|및|혹은|,)\s*", t)
                if p and not re.search(r"\d+\s*세\s*(?:미만|이하)", p)
            ]
            return _NOT_APPLICABLE if all(re.fullmatch(_PED_GROUP_WORD, p.strip()) for p in rest) else None
    if not t or _PLAIN_VERB_END.search(t) or t.count("(") != t.count(")") or "[" in t or len(t) > 60 or t.endswith(":"):
        return None
    if len(re.findall(r"[가-힣]", t)) < 3:
        return None
    return f"{t}인 경우" if re.search(r"(?:환자|환아)$", t) else t


def _keys(cond: str, original: str) -> list[list[str]]:
    """LLM 답에 같은 금기가 이미 있는지 볼 낱말 묶음 (묶음마다 하나 이상 있어야 '있음'). 숫자 기준은 숫자까지."""
    if "알레르기(과민반응)" in cond:
        k = [["과민", "알레르기"]]
        cls = re.findall(r"([가-힣]{3,})(?:계|\s*유도체)", cond)
        if cls:
            k.append(
                cls
            )  # 계열 이름만 ('항생'을 넣으면 '페니실린계 항생제 알레르기' 같은 다른 계열 문장도 같은 금기로 봄)
    elif re.search(r"과민(?:반응|증)", cond):
        # '이 약 및 …, 다른 마크로라이드계 … 항생제에 과민반응이 있는 경우'처럼 알레르기 표시 없이 온 과민 금기.
        # 같은 금기 = 과민·알레르기 낱말 + 같은 계열 이름(계열이 없으면 '이 약·성분' 대상). 다른 계열·다른 약 알레르기 문장은 남는다.
        cls = re.findall(r"([가-힣]{3,})(?:계|\s*유도체)", cond)
        k = [["과민", "알레르기"], cls or ["이 약", "성분"]]
    else:
        groups = [g for rx, g in KEY_GROUPS if rx.search(original)]
        if groups:
            k = groups
        else:
            words = [w for w in re.findall(r"[가-힣]{2,}", re.sub(r"\([^()]*\)", "", original)) if w not in _STOP_WORDS]
            named = [re.sub(r"(?<=[가-힣]{2})환자$", "", w) for w in words if w not in _MODIFIER_WORDS]
            pick = named or words
            # 두 글자 낱말 하나('수면')는 다른 낱말('수면제')의 앞부분이기도 해서, 바로 뒤가 병 이름이면 함께 확인한다 ('수면 무호흡증')
            two = len(pick) > 1 and len(pick[0]) <= 2 and re.search(r"(?:증|병|염|장애|질환|부전|증후군)$", pick[1])
            k = [[w] for w in pick[: 2 if two else 1]] or [[cond]]
    if THRESH.search(original):
        k = k + [[n] for n in re.findall(r"\d+(?:\.\d+)?", original)]
    return k


def sentences(text: str) -> list[str]:
    return [s for s in re.split(r"(?<=[.?!])\s+", text.strip()) if s]


def covered(cautions: list[str], keys: list[list[str]]) -> bool:
    for c in cautions:
        for s in sentences(c):
            if TABOO_FORM.search(s) and not STOP_FORM.search(s) and all(any(w in s for w in g) for g in keys):
                return True
    return False


def _verbs(oral: bool) -> tuple[str, str]:
    return ("먹이지", "먹이기") if oral else ("사용하지", "사용하기")


def short_condition(c: str) -> str:
    """금기 목록에 쓰는 짧은 표기 ('악성종양이 있는 경우' → '악성종양')."""
    return re.sub(r"\s*(?:이|가)\s*있는\s*경우$", "", c) if re.search(r"(?:이|가)\s*있는\s*경우$", c) else c


# render·render_chunks가 만든 금기 목록 문장 (허가 원문 항목을 옮긴 것). 'LLM 알레르기 문장 지우기'의 대상이 아니다
CODE_LIST = re.compile(r"^다음 경우에[는도] 이 약을 (?:먹이지|사용하지) 마세요: ")
# 조건이 하나면 '…경우에는 이 약을 먹이지 마세요.'가 된다. LLM도 쓸 수 있는 꼴이라 이것만으로는 코드 문장으로 보지 않고,
# 같은 카드에 코드가 금기 블록 끝에 붙이는 확인 권유(CODE_TAIL)가 있을 때만 코드 문장으로 본다 (PR #184 리뷰)
CODE_ONE = re.compile(r"^\S.*경우에는 이 약을 (?:먹이지|사용하지) 마세요\.$")
CODE_TAIL = re.compile(r"^아이가 해당하는지 모르면 (?:먹이기|사용하기) 전에 약사에게 확인해 주세요\.$")


def code_taboo_sentences(cautions: list[str]) -> set[str]:
    """주의 칸들에서 코드(render·render_chunks)가 만든 금기 문장. 여러 조건 목록은 머리말로, 조건 하나는 확인 권유로 알아본다."""
    sents = [s for c in cautions for s in sentences(c)]
    tail = any(CODE_TAIL.match(s) for s in sents)
    return {s for s in sents if CODE_LIST.match(s) or (tail and CODE_ONE.match(s))}


def render(conds: list[str], oral: bool) -> str:
    verb, before = _verbs(oral)
    if len(conds) == 1:
        head = f"{conds[0]}에는 이 약을 {verb} 마세요."
    else:
        head = f"다음 경우에는 이 약을 {verb} 마세요: " + ", ".join(short_condition(c) for c in conds) + "."
    return f"{head} 아이가 해당하는지 모르면 {before} 전에 약사에게 확인해 주세요."


def render_chunks(conds: list[str], oral: bool, slots: int) -> list[str]:
    """금기는 한 블록. 아주 길 때(>SPLIT_LONG자)만 빈 칸 수만큼 나누고, 뒤 블록은 '다음 경우에도'로 이어 쓴다.
    마지막 문장에만 '해당하는지 모르면 약사 확인'."""
    one = render(conds, oral)
    if len(conds) < 2 or len(one) <= SPLIT_LONG:
        return [one]
    verb, before = _verbs(oral)
    # 빈 칸이 없어도 문장은 나눈다: 한 문장이 길어질 뿐 원문 조건은 자르지 않는다 (남은 문제 116)
    n = min(slots if slots >= 2 else -(-len(one) // SPLIT_LONG), len(conds))
    size = -(-len(conds) // n)
    groups = [conds[i : i + size] for i in range(0, len(conds), size)]
    out = []
    for k, g in enumerate(groups):
        s = (
            f"{g[0]}에는 이 약을 {verb} 마세요."
            if len(g) == 1
            else ("다음 경우에는" if k == 0 else "다음 경우에도")
            + " 이 약을 "
            + verb
            + " 마세요: "
            + ", ".join(short_condition(c) for c in g)
            + "."
        )
        if k == len(groups) - 1:
            s += f" 아이가 해당하는지 모르면 {before} 전에 약사에게 확인해 주세요."
        out.append(s)
    return out if slots >= 2 else [" ".join(out)]


def plan(
    cautions: list[str], reference: str, age_months: int | None, allergies: list[str], form: str, oral: bool
) -> dict[str, Any]:
    rows = []
    for it in split_items(taboo_field(reference)):
        c = classify(it, age_months, allergies, form)
        row = {"text": it["text"][:160], **c}
        if c["class"] == "unknown":
            row["keys"] = _combination_keys(c["condition"]) if c["combination"] else _keys(c["condition"], it["text"])
            row["already_in_llm"] = covered(cautions, row["keys"])
            if FIX_PERIOD and c["combination"] and PERIOD.search(c["condition"]):
                # 병용 금기는 LLM이 말했으면 코드가 붙이지 않으므로, 기간까지 같은 뜻으로 말한 문장이 있을 때만 '말함'으로 본다
                anchors = period_anchors(row)
                names = [g for g in row["keys"] if not all(re.fullmatch(r"\d+", w) for w in g)]
                row["already_in_llm"] = bool(names) and any(
                    covered([s], names) and period_agrees(s, c["condition"], anchors)
                    for x in cautions
                    for s in sentences(x)
                )
        rows.append(row)
    add = [r["condition"] for r in rows if r["class"] == "unknown" and not r["already_in_llm"]]
    return {"items": rows, "add": add, "sentence": render(add, oral) if add else None}


def join_sentences(parts: list[str]) -> str:
    """한 칸에 이어 붙일 문장들. '이름: 증상 목록' 꼴로 마침표 없이 끝난 코드 안내(예: '…증상: 졸음')만
    마침표를 붙여 다음 안내와 한 문장처럼 섞이지 않게 한다. 그 밖의 문장은 글자 그대로 둔다."""
    out = [p.strip() for p in parts if p and p.strip()]
    return " ".join(
        p + "." if i < len(out) - 1 and ":" in p and not re.search(r"[.!?。)]$", p) else p for i, p in enumerate(out)
    )


def fit(cautions: list[str], sentence: str | None, room: int) -> tuple[list[str], dict[str, int]]:
    """금기 문장을 맨 앞에. room을 넘으면 끝의 문장을 글자 그대로 이어 붙인다(빠뜨리지 않음)."""
    cau = list(cautions)
    if not sentence:
        return cau, {"merged": 0}
    cau = [sentence, *cau]
    merged = 0
    if room >= 1 and len(cau) > room:
        merged = len(cau) - room + 1
        cau = cau[: room - 1] + [join_sentences(cau[room - 1 :])]
    return cau, {"merged": merged}


def full_contraindication(med: dict[str, Any]) -> str:
    """그 약(같은 제품 → 같은 성분 허가 후보 순)의 미리 받은 식약처 원문 '투여 금기' 전체. 없으면 ''."""
    from app.services.guide import drug_reference, unreviewed_drug_reference

    sections = permit_sections(med, drug_reference, unreviewed_drug_reference)
    return sections.get("contraindication") or ""


def permit_sections(med: dict[str, Any], drug_reference: Any = None, unreviewed: Any = None) -> dict[str, Any]:
    """미리 받은 식약처 원문 칸들 (+ '_seq'). 같은 제품 품목 → 허가 후보 순. 없으면 {}."""
    if drug_reference is None or unreviewed is None:
        from app.services.guide import drug_reference
        from app.services.guide import unreviewed_drug_reference as unreviewed
    pre = unreviewed.default_prefetched().items
    permit = drug_reference._default_index().permit
    if permit is None:
        return {}
    _, cands, _ = permit.lookup(med)
    seqs = [str(med.get("item_seq") or "")] + [c.item_seq for c in cands]
    seq = next((s for s in seqs if s and s in pre), None)
    return dict(pre[seq].doc.sections or {}, _seq=seq) if seq else {}
