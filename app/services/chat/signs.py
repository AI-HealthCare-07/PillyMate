"""LLM이 답과 함께 고른 위험 신호와 '다른 아이 이야기'를 서버 안내로 바꾼다. DB·LLM 없이 도는 순수 함수.

정규식(bot.EMERGENCY_PATTERNS·visit·poison·crisis)은 적어 둔 말만 잡는다. 같은 뜻을 다르게 말하면 놓쳐서, 리뷰 때마다
문장을 하나씩 더하고 있었다(#239·#251). LLM은 뜻을 보므로 둘 중 하나라도 걸리면 정해진 안내를 붙인다.
LLM이 놓쳐도 정규식 안내는 그대로 나간다. LLM을 더 부르지 않는다 (답을 만들 때 함께 고른다).
"""

from __future__ import annotations

import re
from datetime import date
from typing import Literal, NamedTuple

from app.dtos.chat import DangerSign
from app.services.chat.visit import STOOL_NOTE, URINE_NOTE, YOUNG_INFANT_FEVER_REMINDER, YOUNG_INFANT_FEVER_REPLY

# 신호 → 답 뒤에 붙일 안내. 과다복용·위험한 것·자해는 bot.py에 이미 있는 안내를 쓴다
SIGN_NOTES: dict[DangerSign, str] = {
    "infant_fever": YOUNG_INFANT_FEVER_REPLY,
    "abnormal_stool": STOOL_NOTE,
    "low_urine": URINE_NOTE,
}

OTHER_CHILD_REPLY = (
    "이 대화는 지금 고른 아이의 처방을 보고 답해요. 다른 아이에 대해 궁금하면 그 아이를 고른 뒤 다시 물어봐 주세요. "
    "처방약은 처방받은 아이에게 맞춘 약이라 다른 아이와 나눠 쓰지 말아 주세요. "
    "그 아이가 아프면 진료를 받아 주세요."
)


def repeated_notes(signs: list[DangerSign], last_bot: str, category: str) -> list[str]:
    """LLM이 "괜찮아요"라고 답했을 때 그 답 대신 다시 보일 안내. 이번에 고른 신호의 안내를 모두 쓴다.
    이번에는 신호를 안 골랐어도 바로 앞에서 안내한 뒤 "지켜봐도 돼요?"처럼 상태를 이어 물었으면 그 안내를 다시 보인다."""
    if notes := sign_notes(signs, ""):
        return notes
    if category in (
        "home_care",
        "diagnosis",
        "side_effect",
    ):  # "약은 실온에 둬도 괜찮아요"(medication_use)는 그대로 둔다
        return [note for note in SIGN_NOTES.values() if note in last_bot]
    return []


def sign_notes(signs: list[DangerSign], last_bot: str) -> list[str]:
    """LLM이 고른 신호의 안내. 바로 앞 답에서 이미 했으면 뺀다 (아기 열만 짧게 다시 말한다)."""
    notes = []
    for sign, note in SIGN_NOTES.items():
        if sign not in signs:
            continue
        if note not in last_bot:
            notes.append(note)
        elif sign == "infant_fever":
            notes.append(YOUNG_INFANT_FEVER_REMINDER)
    return notes


NamedChild = Literal["other", "maybe_other", "likely_this", "this"]
# 누구 이야기인지 확실하지 않을 때 답 앞에 붙이는 말. 다른 아이의 용량으로 알고 먹이지 않게 한다
BASIS_NOTE = "지금 고른 아이의 처방 기준으로 알려 드려요."
# 이름이지만 보통 낱말로도 쓰는 말. "하루 세 번"의 '하루'를 아이 이름으로 단정하지 않는다
_WORD_NAMES = frozenset(
    "가람 가루 가온 가을 겨울 나무 노을 다온 다정 단비 두리 라온 마음 바다 바람 별 보리 보람 봄 빛나 사랑 새벽 소리 "
    "소망 슬기 아라 아름 여름 우리 우유 유리 이슬 초롱 하나 하늘 하루 햇살 희망 "
    # "거의 다 나은", "재우면", "약국에서 지은", "일주일 지나", "보라색", "고운 가루" (#267 리뷰)
    "고운 나은 다해 보라 소아 유아 이안 이유 재우 조이 지나 지은".split()
)
# 보통 낱말인 이름도 이렇게 쓰면 아이다 ("나은이는", "재우한테")
_PERSON = r"(?:이?(?:한테|에게)|이(?:는|가|랑)(?![가-힣])|이\s*(?:약|처방))"
# 이름 뒤에 '하다'가 붙으면 이름이 아니다 ("시원한 물", "다정하게"). "하윤한테", "하윤하고"는 이름이다 (#267 리뷰)
_NOT_VERB = r"(?!한(?!테)|하(?!고)|해(?!열)|했|할|합|함|히)"
_CONTAGION = re.compile(r"옮|전염|격리|같이\s*놀")  # "하윤이한테 옮나요?"는 지금 아이의 돌보기 질문이다
# "열난 지 둘째날", "첫째 주에", "첫째로"는 순서를 말하는 것이지 아이가 아니다 (#267 리뷰)
_NOT_COUNT = r"(?!\s*(?:날|줄|번)|\s*주(?:[\s,.에는]|$)|로(?:\s|는|,))"
_BIG = r"(?:애(?!벌레)|아이(?!스)|딸(?!기|꾹)|아들)"  # "큰 딸기", "작은 아이스크림"은 아이가 아니다
_ORDER = re.compile(
    rf"(?<![가-힣])(?:우리\s*)?(?:(?P<first>첫째{_NOT_COUNT}|맏이|큰\s*{_BIG})|(?P<second>둘째{_NOT_COUNT})"
    rf"|(?P<third>셋째{_NOT_COUNT})|(?P<last>막내|작은\s*{_BIG}))"
)
_SIBLING = re.compile(
    rf"(?<![가-힣])(?:(?:첫째|둘째|셋째){_NOT_COUNT}|막내|(?:큰|작은)\s*{_BIG}|(?:형|오빠|누나|언니|동생)(?!제|태|편|광))"
)
_OWN = re.compile(r"(?<![가-힣])(?:우리|저희|이)\s*(?:아이(?!스)|애|아기|애기)(?![들가-힣]*들)")
_SHARE = re.compile(r"(?:먹여|먹어|써|발라|줘)도|나눠|같이\s*(?:먹|써|쓰)")  # "우리 아이 약을 동생한테 먹여도 돼요?"


class Kid(NamedTuple):
    name: str
    birth_date: date | None


def _by_order(text: str, mine: Kid, siblings: list[Kid]) -> NamedChild | None:
    """'첫째'·'둘째'·'막내'가 지금 고른 아이인지, 등록된 아이들의 생일 순서로 본다.
    등록하지 않은 형제가 있을 수 있어, 순서가 맞아도 likely_this(기준을 밝히고 답함)까지만 본다."""
    m = _ORDER.search(text)
    if not m:
        return None
    days = sorted(k.birth_date for k in [mine, *siblings] if k.birth_date)
    if mine.birth_date is None or days.count(mine.birth_date) != 1 or len(days) != len(siblings) + 1:
        return "maybe_other"  # 쌍둥이거나 생일을 모름
    place = {"first": 1, "second": 2, "third": 3, "last": len(days)}[str(m.lastgroup)]
    if len(days) < 2 and m.lastgroup != "first" or place > len(days):
        return "maybe_other"  # 그 아이를 아직 등록하지 않았을 수 있다
    return "likely_this" if days.index(mine.birth_date) + 1 == place else "other"


def named_child(text: str, mine: Kid, others: list[Kid], siblings: list[Kid]) -> NamedChild | None:
    """질문이 말하는 아이가 지금 처방의 아이인지, 다른 아이인지. '김하윤'은 '하윤'으로도 본다.

    LLM은 아이 이름도, 몇째인지도 모른다(보내지 않는다). 그래서 "하윤이 처방 맞아?"에 시우 처방을 하윤이 것이라고 답하고,
    "첫째 약은 몇 번 먹여요?"에 둘째의 용량을 답했다 (실제 LLM 평가 3번 중 3번).
    others: 물어본 사람이 볼 수 있는 다른 아이. siblings: 같은 주보호자의 다른 아이 (몇째인지 볼 때만 쓴다)
    - other: 다른 아이가 분명하다 → 서버가 LLM 판단과 관계없이 다른 아이 질문으로 본다
    - maybe_other: 다른 아이일 수 있다 → LLM이 정하고, 답하면 누구 기준인지 밝힌다
    - likely_this: 몇째인지로 보면 지금 아이다 → 답하고, 누구 기준인지 밝힌다
    - this: 지금 아이의 이름이거나 "형이 감기였는데 우리 아이 약은"처럼 형제 뒤에 우리 아이를 물었다"""

    def words(name: str) -> set[str]:
        name = re.sub(r"\s", "", name)
        return {w for w in ({name, name[1:]} if len(name) >= 3 else {name}) if len(w) >= 2}

    def said(names: set[str]) -> set[str]:
        return {w for w in names if re.search(rf"(?<![가-힣]){re.escape(w)}{_NOT_VERB}", text)}

    this = said(words(mine.name))
    found = said({w for k in others for w in words(k.name)} - words(mine.name))
    if found:
        # "시원하고 달달한"일 수도, "시원하고 같이"(시원이와)일 수도 있다
        word = found <= _WORD_NAMES and not any(re.search(rf"(?<![가-힣]){w}{_PERSON}", text) for w in found)
        unsure = word or all(re.search(rf"{re.escape(w)}하고", text) for w in found)
        return "maybe_other" if this or unsure or _CONTAGION.search(text) else "other"
    if this:
        return "this"
    last = max((m.start() for m in _SIBLING.finditer(text)), default=-1)
    own = max((m.start() for m in _OWN.finditer(text)), default=-1)
    if last >= 0 and own > last and not _SHARE.search(text):
        return "this"
    order = _by_order(text, mine, siblings)
    return "maybe_other" if order and (own >= 0 or _CONTAGION.search(text)) else order
