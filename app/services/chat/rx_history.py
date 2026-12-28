"""챗봇: "12월에 받은 약", "지난 한 달 처방 이력"처럼 지난 처방을 묻는 질문. DB·LLM 없이 도는 순수 함수.

LLM에는 지난 처방을 몇 건만 넘기고, LLM은 빠진 처방이 있는지 모른다. 그래서 기간 계산과 목록은 서버가 한다.
- find_period: 질문에서 기간을 찾는다. 오늘(KST) 기준이고, 연도가 없으면 오늘을 넘지 않는 가장 가까운 때로 본다.
  '지난 한 달'은 오늘부터 거꾸로 한 달, '지난달'은 달력의 지난달이다.
- asked_records: 처방 기록만 묻는 질문이면 보여 줄 처방을 고른다. 부작용·먹이는 법처럼 다른 것도 물으면 None(LLM이 답한다).
  질문의 모든 말이 아는 말일 때만 목록으로 답해서, 다른 질문을 목록으로 가로채지 않게 한다.
- records_reply: 날짜·병명·약 이름 목록. 용량·횟수는 지난 처방대로 다시 먹이지 않게 적지 않는다.
"""

from __future__ import annotations

import calendar
import re
from dataclasses import dataclass
from datetime import date, timedelta

from app.services.chat.signs import mentions_sibling, name_words

Span = tuple[date, date]
FIRST_DAY = date(2000, 1, 1)


@dataclass(frozen=True)
class RxRecord:
    """등록한 처방 하나. on은 처방일(약봉투는 조제일)이고, 없으면 올린 날이다 (건강기록·알림과 같은 기준)."""

    id: int
    on: date
    dated: bool  # 처방전에 날짜가 있었는지
    diagnosis: str | None
    medications: tuple[str, ...]


@dataclass(frozen=True)
class Period:
    spans: tuple[Span, ...]
    label: str
    rest: str  # 질문에서 기간을 뺀 글

    def has(self, day: date) -> bool:
        return any(a <= day <= b for a, b in self.spans)


@dataclass(frozen=True)
class _Atom:
    """질문에 나온 날짜 표현 하나 ('작년 12월', '지난달', '최근 3개월')."""

    at: int
    end: int
    year: int | None
    month: int | None = None
    day: int | None = None
    fixed: Span | None = None  # 오늘만 알면 정해지는 기간


_COUNTS = {"한": 1, "일": 1, "두": 2, "이": 2, "세": 3, "석": 3, "삼": 3, "네": 4, "넉": 4, "다섯": 5, "여섯": 6}
_COUNT = r"(?P<n>\d{1,3}|한|두|세|석|네|넉|다섯|여섯|일|이|삼)"
_BACK = r"(?:지난|최근|요즘|근래)"
_DURING = r"(?:동안|간(?![가-힣])|사이|이내|전부터)"
# '3일 전'(그날 하루), '3일치 약', '한 달에 한 번'은 기간을 묻는 말이 아니다
_AMOUNT = rf"(?:{_COUNT}\s*(?P<unit>개월|달|주일|주|일|년)|(?P<word>보름|반년))"
_ROLLING = re.compile(
    rf"(?<![가-힣\d])(?:{_BACK}\s*{_AMOUNT}(?!\s*(?:전(?!부터)|치|분|째|씩|마다))(?:\s*{_DURING})?"
    rf"|{_AMOUNT.replace('?P<n>', '?P<n2>').replace('?P<unit>', '?P<unit2>').replace('?P<word>', '?P<word2>')}\s*{_DURING})"
)
_YEAR_WORDS = {"올해": 0, "금년": 0, "작년": 1, "지난해": 1, "재작년": 2}
_YEAR = r"(?:(?P<y>20\d{2})\s*년(?:도)?|(?P<yw>올해|금년|재작년|작년|지난해))"
_ATOM = re.compile(
    rf"(?<!\d)(?:(?P<iy>20\d{{2}})\s*[-./]\s*(?P<im>\d{{1,2}})\s*[-./]\s*(?P<id>\d{{1,2}})(?!\d)"
    rf"|(?:{_YEAR}\s*)?(?P<m>\d{{1,2}})\s*월(?!령)(?:\s*(?P<d>\d{{1,2}})\s*일(?!치|분|째))?"
    rf"|{_YEAR.replace('?P<y>', '?P<oy>').replace('?P<yw>', '?P<oyw>')}"
    r"|(?P<cal>(?:지지난|저저번|지난|저번|이번)\s*(?:달|주)(?![가-힣]*일)|(?<![가-힣])이달))"
)
# '10~12월', '12월 3일부터 10일까지'를 '10월~12월', '12월 3일~12월 10일'로 편다
_TO = r"(?:부터|에서|~|∼|～|-|–)"
_SHORT_MONTHS = re.compile(rf"(?<![\d./-])(\d{{1,2}})(\s*{_TO}\s*\d{{1,2}}\s*월)")
_SHORT_DAYS = re.compile(rf"(\d{{1,2}}\s*월)(\s*\d{{1,2}})\s*일?(\s*{_TO}\s*)(\d{{1,2}}\s*일)")
_RANGE = re.compile(rf"\s*{_TO}\s*")
_LIST = re.compile(r"\s*(?:,|·|/|와|과|이랑|랑|하고|그리고|및)\s*")
_SINCE = re.compile(r"\s*(?:부터|이후)(?:\s*(?:지금|오늘|현재|이제)\s*까지)?")
_UNTIL = re.compile(r"\s*(?:까지|이전)")


def _month_span(year: int, month: int) -> Span:
    return date(year, month, 1), date(year, month, calendar.monthrange(year, month)[1])


def _months_back(day: date, months: int) -> date:
    total = day.year * 12 + day.month - 1 - months
    year, month = total // 12, total % 12 + 1
    return date(year, month, min(day.day, calendar.monthrange(year, month)[1]))


def _rolling_span(m: re.Match[str], today: date) -> Span | None:
    word = m["word"] or m["word2"]
    if word:
        return (today - timedelta(days=15) if word == "보름" else _months_back(today, 6)), today
    raw, unit = m["n"] or m["n2"], m["unit"] or m["unit2"]
    n = int(raw) if raw.isdigit() else _COUNTS[raw]
    if not n or (unit == "년" and n > 20):
        return None
    if unit in ("개월", "달", "년"):
        return _months_back(today, n * (12 if unit == "년" else 1)), today
    return today - timedelta(days=n * (1 if unit == "일" else 7)), today


def _calendar_span(word: str, today: date) -> Span:
    word = re.sub(r"\s", "", word)
    back = 2 if word.startswith(("지지난", "저저번")) else 1 if word.startswith(("지난", "저번")) else 0
    if word.endswith("달"):
        first = _months_back(today.replace(day=1), back)
        return _month_span(first.year, first.month)
    monday = today - timedelta(days=today.weekday() + 7 * back)
    return monday, monday + timedelta(days=6)


def _atoms(text: str, today: date) -> list[_Atom] | None:
    """날짜 표현을 나온 순서로. 13월처럼 없는 날짜가 있으면 None."""
    found = []
    for m in _ROLLING.finditer(text):
        if span := _rolling_span(m, today):
            found.append(_Atom(m.start(), m.end(), None, fixed=span))
    taken = [(a.at, a.end) for a in found]
    for m in _ATOM.finditer(text):
        if any(a < m.end() and m.start() < b for a, b in taken):
            continue
        if m["cal"]:
            found.append(_Atom(m.start(), m.end(), None, fixed=_calendar_span(m["cal"], today)))
            continue
        said, word = m["iy"] or m["y"] or m["oy"], m["yw"] or m["oyw"]
        year = int(said) if said else today.year - _YEAR_WORDS[word] if word else None
        month, day = m["im"] or m["m"], m["id"] or m["d"]
        atom = _Atom(m.start(), m.end(), year, int(month) if month else None, int(day) if day else None)
        if atom.month is not None and not 1 <= atom.month <= 12:
            return None
        if atom.month and atom.day is not None and not 1 <= atom.day <= calendar.monthrange(2024, atom.month)[1]:
            return None
        found.append(atom)
    return sorted(found, key=lambda a: a.at)


def _span_in(atom: _Atom, year: int) -> Span:
    if atom.fixed:
        return atom.fixed
    if atom.month is None:
        return date(year, 1, 1), date(year, 12, 31)
    first, last = _month_span(year, atom.month)
    if atom.day is None:
        return first, last
    day = date(year, atom.month, min(atom.day, last.day))
    return day, day


def _latest(atom: _Atom, limit: date) -> Span:
    """연도가 없으면 limit을 넘지 않는 가장 가까운 때."""
    if atom.year or atom.fixed:
        return _span_in(atom, atom.year or limit.year)
    span = _span_in(atom, limit.year)
    return span if span[0] <= limit else _span_in(atom, limit.year - 1)


def _between(a: _Atom, b: _Atom, today: date) -> Span:
    """'11월부터 2월까지'처럼 해를 넘는 기간도 앞이 뒤보다 늦지 않게 연도를 정한다."""
    if a.year and not b.year and not b.fixed:  # '작년 10월부터 12월까지', '작년 11월부터 2월까지'
        first = _span_in(a, a.year)
        last = _span_in(b, a.year)
        return first[0], (last if last[1] >= first[0] else _span_in(b, a.year + 1))[1]
    last = _latest(b, today)
    first = _latest(a, last[1])
    return min(first[0], last[0]), max(first[1], last[1])


def _day_text(day: date, year: int | None = None) -> str:
    return ("" if day.year == year else f"{day.year}년 ") + f"{day.month}월 {day.day}일"


def _label(span: Span, today: date) -> str:
    start, end = span
    if (start.month, start.day, end.month, end.day) == (1, 1, 12, 31) and start.year == end.year:
        return f"{start.year}년"
    if span == _month_span(start.year, start.month):
        return f"{start.year}년 {start.month}월"
    end = min(end, today) if start <= today else end
    if start == end:
        return _day_text(start)
    if start == FIRST_DAY:
        return f"{_day_text(end)}까지"
    return f"{_day_text(start)}부터 {_day_text(end, start.year)}까지"


def find_period(question: str, today: date) -> Period | None:
    """질문에 나온 기간. 없거나 알 수 없는 날짜면 None."""
    text = _SHORT_MONTHS.sub(r"\1월\2", _SHORT_DAYS.sub(r"\1\2일\3\1 \4", question))
    atoms = _atoms(text, today)
    if not atoms:
        return None
    spans: list[Span] = []
    rest, at, i = "", 0, 0
    year = None  # '작년 10월, 11월'의 11월도 작년이다
    while i < len(atoms):
        atom = atoms[i]
        following = atoms[i + 1] if i + 1 < len(atoms) else None
        rest += text[at : atom.at] + " "
        if following and _RANGE.fullmatch(text, atom.end, following.at):
            spans.append(_between(atom, following, today))
            at, i = following.end, i + 2
            if until := _UNTIL.match(text, at):
                at = until.end()
            continue
        if year and atom.month and not atom.year:
            atom = _Atom(atom.at, atom.end, year, atom.month, atom.day)
        span = _latest(atom, today)
        at = atom.end
        if since := _SINCE.match(text, at):
            span, at = (span[0], max(today, span[0])), since.end()
        elif until := _UNTIL.match(text, at):
            span, at = (FIRST_DAY, span[1]), until.end()
        spans.append(span)
        listed = following and _LIST.fullmatch(text, at, following.at)
        year = atom.year if listed else None
        if listed and following:
            at = following.at
        i += 1
    unique = tuple(dict.fromkeys(spans))
    return Period(unique, ", ".join(_label(s, today) for s in unique), rest + text[at:])


# ---------------------------------------------------------------- 처방 기록만 묻는 질문인지

_PAST = re.compile(r"(?:지난|이전|예전|과거)\s*(?:에\s*)?(?:처방|진료|병원)|저번|지난번")
_ALL = re.compile(r"(?:처방|진료|병원|투약)[가-힣]{0,4}\s*(?:이력|기록|내역)|(?:지금|여태|이제)\s*까지|그동안")
_NOW_DIAGNOSIS = re.compile(r"(?:지금|현재|이번)\s*처방[^.?!\n]{0,6}(?:병명|진단|무슨\s*병)")
_ABOUT = re.compile(r"처방|진료|진단|병원|병명|질병|질환|(?<![가-힣])[약병]|(?:받은|받았던)\s*(?:약|병)")
# 이 말들로만 된 질문이면 기록을 묻는 질문이다. '부작용', '먹여도', '용량', '왜'가 남으면 LLM이 답한다
_KNOWN_WORDS = frozenset(
    (
        "우리 저희 아이 애기 아기 애 이 그 저 "
        "처방전 처방 진료 진단명 진단 병원 병명 질병 질환 증상명 약봉투 약들 약물 약 병 투약 "
        "이력 기록 내역 목록 리스트 히스토리 내용 정보 날짜 이름 종류 "
        "받은 받았던 받았 받은거 아팠던 걸린 걸렸던 먹은 먹었던 먹인 먹였던 본 봤던 봤 다녀온 갔던 간 된 됐던 됐 등록한 등록된 등록 "
        "지금 현재 이번 지난번 저번 지난 이전 예전 과거 그동안 지금까지 여태까지 여태 이제까지 전체 전부 모두 모든 다 각각 "
        "무슨 어떤 어느 뭐뭐 뭐 뭔 뭘 자세히 쉽게 풀어 더라 무엇 언제 몇번 몇건 몇개 몇 "
        "알려줄래 알려줘 알려주세요 알려주 알려 보여줘 보여주세요 보여주 보여 정리해 말해 찾아 설명해 요약해 "
        "줄수있어 줄수있나 줄래 주세요 주실 줘 볼래 볼수있어 볼수있나 부탁해 부탁드려 부탁 궁금한데 궁금해 궁금합니다 궁금 "
        "있었 있어 있나 있는지 있을까 있 였 이었 이야 예요 이에요 인가 인지 야 했 "
        "에대해서 에대해 에대한 관해 관한 대해서 대해 대한 동안 사이 중에 중 때 날 "
        "에서 에는 에 의 은 는 이 가 을 를 도 만 와 과 이랑 랑 하고 로 으로 까지 부터 좀 것 거 건 게 들 별로 "
        "었는지 았는지 는지 었어 었나 었니 었지 았어 았나 았니 았지 어 요 나 니 지 죠 까 습니까 합니다 수 던 더"
    ).split()
)
_KNOWN_LENGTHS = sorted({len(w) for w in _KNOWN_WORDS})
# 지난 처방이나 병명을 묻는 질문에만 LLM에 함께 준다. 모든 질문에 붙는 규칙(SYSTEM_PROMPT)은 그대로 두어 다른 답이 달라지지 않게 한다
HISTORY_RULE = (
    "병명이나 지난 처방을 묻는 질문이면 판단이 아니라 기록을 묻는 것이니 category는 medication_use로 하고 적힌 병명을 그대로 알려 줘. "
    "확정된 병명은 의사에게 확인하라는 말은 붙이지 마. 다 나았는지, 무슨 병인지 판단해 달라는 질문은 규칙 6대로 해. "
    "지난번에 무슨 병이었는지, 무슨 약을 받았는지는 past_prescriptions의 처방마다 날짜, 병명, 약 이름을 빠뜨리지 말고 말해. "
    "asked_period가 있으면 물은 기간의 처방을 서버가 모두 찾은 것이니 기간을 직접 계산하지 말고 그 처방을 빠뜨리지 말고 말해. "
    "지난 처방을 물었을 때만, asked_period의 prescriptions가 비어 있으면 그 기간에 등록된 처방이 없다고 해."
)
_MARKS = re.compile(r"[\s.,?!~·'\"“”‘’()ㅠㅜㅎㅋ]+")


# 기간과 함께 나와야 지난 처방을 묻는 말로 본다. '3일 동안 약을 먹였는데', '12월 30일에 예방접종해도 돼요?'는 아니다
_WITH_PERIOD = re.compile(
    r"처방|병명|이력|기록|내역|받은|받았|먹은|먹었던|먹인|먹였던|아팠|앓|걸린|걸렸"
    r"|(?:무슨|어떤|뭔)\s*[약병]|병원[가-힣]?\s*(?:갔|간\s|다녀)"
)


def mentions_records(question: str, period: Period | None) -> bool:
    return bool(
        (period and _WITH_PERIOD.search(question))
        or _PAST.search(question)
        or _ALL.search(question)
        or "병명" in question
    )


def _all_known(text: str) -> bool:
    """글 전체가 아는 말로 나뉘는지. 글자마다 한 번씩만 봐서 긴 질문도 금방 끝난다 (정규식 반복은 나누는 방법을 모두 다시 해 본다)."""
    reach = {0}  # 여기까지는 아는 말로 나뉜다
    for at in range(len(text)):
        if at in reach:
            reach.update(at + n for n in _KNOWN_LENGTHS if text[at : at + n] in _KNOWN_WORDS and at + n <= len(text))
    return bool(text) and len(text) in reach


def _only_records(text: str, child_name: str) -> bool:
    for name in sorted(name_words(child_name), key=len, reverse=True):
        text = re.sub(rf"(?<![가-힣]){re.escape(name)}", " ", text)
    return _all_known(_MARKS.sub("", text))


def asked_records(
    question: str, records: list[RxRecord], current_id: int, child_name: str, today: date
) -> tuple[list[RxRecord], str] | None:
    """(보여 줄 처방, 기간 말). 처방 기록만 묻는 질문이 아니면 None. 형제를 말하면 LLM이 누구 이야기인지 본다."""
    if mentions_sibling(question) or not _ABOUT.search(question):
        return None
    period = find_period(question, today)
    if not _only_records(period.rest if period else question, child_name):
        return None
    if period:
        return [r for r in records if period.has(r.on)], period.label
    if _NOW_DIAGNOSIS.search(question):
        return [r for r in records if r.id == current_id], "지금 처방"
    if _ALL.search(question):
        return records, "전체"
    if _PAST.search(question):
        return [r for r in records if r.id != current_id], "지난 처방"
    return None


def records_reply(records: list[RxRecord], label: str) -> str:
    """최근 처방부터 날짜, 병명, 약 이름. 다른 아이 기록으로 알지 않게 누구 것인지 먼저 밝힌다."""
    if not records:
        if label in ("전체", "지난 처방"):
            return "지금 고른 아이에게 등록된 지난 처방이 없어요."
        return f"지금 고른 아이는 그 기간({label})에 등록된 처방이 없어요."
    lines = [f"지금 고른 아이의 처방 기록이에요. ({label}, {len(records)}건)"]
    for r in sorted(records, key=lambda r: (r.on, r.id), reverse=True):
        day = _day_text(r.on) + ("" if r.dated else " (처방일이 없어 올린 날)")
        lines.append(
            f"{day}\n- 병명: {r.diagnosis or '적힌 병명 없음'}\n- 약: {', '.join(r.medications) or '적힌 약 없음'}"
        )
    lines.append("병과 약에 대한 자세한 내용은 '기록' 화면에서 볼 수 있어요.")
    return "\n\n".join(lines)
