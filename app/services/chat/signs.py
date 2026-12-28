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


# 안내한 뒤 "그럼 지켜볼까요?", "내일 병원 가도 돼요?"처럼 진료를 미뤄도 되는지 이어 묻는 말
_WAITING = re.compile(
    r"지켜\s*(?:봐|보|볼)|기다려|두고\s*(?:봐|보|볼)|병원.{0,6}안\s*가"
    # "내일 어린이집 가도 돼요?"는 아니다
    r"|(?:내일|나중|주말|월요일)[^.?!\n]{0,8}(?:병원|진료|소아과|응급실)|(?:내일|나중|주말|월요일)에?\s*가도"
)


def drops_reassurance(signs: list[DangerSign], question: str) -> bool:
    """ "괜찮아요"라는 답을 버리고 안내만 남길지. 이번 질문에 진료 신호가 있거나, 안내한 뒤 미뤄도 되는지 물었을 때만이다.
    "목욕시켜도 돼요?"처럼 다른 것을 물었으면 답은 두고 안내를 뒤에 붙인다 (#267 리뷰)."""
    return any(sign in SIGN_NOTES for sign in signs) or bool(_WAITING.search(question))


def repeated_notes(signs: list[DangerSign], last_bot: str, category: str, question: str) -> list[str]:
    """LLM이 "괜찮아요"라고 답했을 때 다시 보일 안내. 이번에 고른 신호의 안내를 모두 쓴다.
    이번에는 신호를 안 골랐어도 바로 앞에서 안내했고 상태나 돌보기를 이어 물었으면 그 안내를 다시 보인다."""
    if notes := sign_notes(signs, ""):
        return notes
    # 보관·먹이는 법(medication_use) 답에는 붙이지 않는다
    if category in ("home_care", "diagnosis", "side_effect") or _WAITING.search(question):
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


# "첫째 말고 둘째 약은"의 첫째, "하윤이 약 말고"의 하윤이는 묻는 아이가 아니다
_EXCEPT = r"이?\s*(?:약|거|것|꺼|처방)?(?:은|는|을|를)?\s*(?:말고|말구|빼고|아니고|아니라)"
# "둘째한테 먹여도 돼요?". "첫째한테 옮았는데 이 약 먹여도 돼요?"는 받을 아이를 말한 것이 아니다
_GIVE_TO = r"이?(?:한테|에게)(?:(?!옮|전염|받)[^.?!\n]){0,15}?(?:먹여|먹이|발라|써|줘)"


def _order_verdict(m: re.Match[str], mine: Kid, siblings: list[Kid]) -> NamedChild:
    """'첫째'·'둘째'·'막내'가 지금 고른 아이인지, 등록된 아이들의 생일 순서로 본다.
    등록하지 않은 형제가 있을 수 있어, 순서가 맞아도 likely_this(기준을 밝히고 답함)까지만 본다."""
    days = sorted(k.birth_date for k in [mine, *siblings] if k.birth_date)
    if mine.birth_date is None or days.count(mine.birth_date) != 1 or len(days) != len(siblings) + 1:
        return "maybe_other"  # 쌍둥이거나 생일을 모름
    place = {"first": 1, "second": 2, "third": 3, "last": len(days)}[str(m.lastgroup)]
    if len(days) < 2 and m.lastgroup != "first" or place > len(days):
        return "maybe_other"  # 그 아이를 아직 등록하지 않았을 수 있다
    return "likely_this" if days.index(mine.birth_date) + 1 == place else "other"


def mentions_sibling(text: str) -> bool:
    return bool(_SIBLING.search(text))


def name_words(name: str) -> set[str]:
    name = re.sub(r"\s", "", name)
    return {w for w in ({name, name[1:]} if len(name) >= 3 else {name}) if len(w) >= 2}


def _name_at(text: str, names: set[str]) -> dict[str, int]:
    """글에 나온 이름 → 마지막으로 나온 자리."""
    found = {}
    for w in names:
        for m in re.finditer(rf"(?<![가-힣]){re.escape(w)}{_NOT_VERB}", text):
            found[w] = m.start()
    return found


def _without_excluded(text: str, names: set[str]) -> str:
    """'○○ 말고'로 뺀 아이를 지운 글."""
    if names:
        text = re.sub(
            rf"(?<![가-힣])(?:{'|'.join(map(re.escape, sorted(names, key=len, reverse=True)))}){_EXCEPT}", " ", text
        )
    text = re.sub(rf"(?:{_ORDER.pattern.replace('?P<', '?P<x_')}){_EXCEPT}", " ", text)
    return re.sub(rf"(?:{_SIBLING.pattern}|{_OWN.pattern}){_EXCEPT}", " ", text)


# 형제 이야기와 우리 아이 사이에 약·먹이는 말이 있으면 누구 약인지 섞인 질문일 수 있다 ("형 약을 우리 아이한테")
_MEDICINE_TALK = re.compile(r"약(?!간)|먹|처방|시럽|해열제|항생제|연고|용량|[mM][lL]")
_OWN_MEDICINE = re.compile(r"\s*(?:의\s*)?(?:처방\s*)?(?:약|시럽|해열제|항생제|연고)(?:은|는|을|를|도)?(?![가-힣])")

# 우리 아이 약을 이미 누가 먹었거나 바른 이야기. "형이 아파서 우리 아이 약을 먹였는데 괜찮아요?"는 형이 먹은 것일 수 있다 (#297 리뷰)
_ALREADY_USED = re.compile(
    r"먹였|먹었|먹(?:여|어)\s*(?:버|봤|줬)|먹(?:이)?고\s*있|먹(?:이)?는데|먹[은인]\s*(?:것|거|건|게|지|적)"
    r"|마셨|삼켰|줬|주었|발랐|썼|넣었|뿌렸|나눴"
    r"|(?:주|먹이|먹|바르|쓰)려|줄까|줄게|줄\s*건데|먹일까|(?:또|더)\s*주면|(?:걔|얘|쟤|그\s*애|그\s*아이)(?:한테|에게|도)"  # "우리 아이 해열제를 주려고요. 몇 mL예요?"는 누구에게 주려는지 모른다
)
# "언제 주면 돼요?"처럼 먹이는 방법을 묻는 말은 이미 준 이야기도, 누구에게 줄지 모르는 말도 아니다 (#297 리뷰)
_HOW_TO_GIVE = re.compile(r"(?:언제|몇|며칠|얼마|어떻게)[^.?!\n]{0,12}?주면\s*(?:돼|되|될|좋)")
# 형제와 '우리 아이' 사이의 말이 통째로 이 꼴일 때만 배경으로 본다. 형제가 아직 아프면 형제에게 먹일 양을 묻는 말일 수 있는데,
# '열이 안 떨어져요'·'38도예요'처럼 아픈 말은 끝이 없어 막을 말을 모으지 않고 지난 일이 분명한 말만 통과시킨다 (#297 리뷰)
_AND = r"(?:는데|고|다가|어요|거든요|지만)?[\s,.]*"
_SICKNESS = r"(?:[가-힣]{0,6}염|감기|독감|코로나|폐렴|수두|수족구(?:병)?|천식|몸살)"
_ONLY_BACKGROUND = re.compile(
    rf"(?:이|가|는|은|도)?\s*(?:(?:지난\s*주|저번\s*주|지난\s*달|얼마\s*전)에?\s*)?"
    rf"(?:{_SICKNESS}(?:이었|였){_AND}(?:(?:이제|지금은)\s*)?(?:다\s*나았{_AND})?|(?:(?:이제|지금은)\s*)?다\s*나았{_AND})"
    rf"|(?:한테|에게)서?\s*(?:{_SICKNESS}(?:이|가|을|를)?\s*)?옮(?:아서|았{_AND})[\s,.]*"  # "형한테 옮아서"는 우리 아이가 아픈 이야기다
)


def _given_or_unclear(after: str) -> bool:
    """우리 아이 약을 이미 먹였거나 누구에게 줄지 모르는 말인지. '몇 번 줬는데 또 주면 돼요?'의 '줬'까지 지우지 않게,
    먹이는 방법을 묻는 말은 '주면'을 찾을 때만 뺀다 (#297 리뷰)."""
    return bool(_ALREADY_USED.search(after)) or "주면" in _HOW_TO_GIVE.sub(" ", after)


def asks_own_medicine(text: str) -> bool:
    """ "형이 감기였는데 우리 아이 약은 언제 먹여요?"처럼 형제는 배경이고 우리 아이의 약을 물은 것이 분명한지.

    LLM은 이 질문에 이 아이 약을 맞게 답하면서도 other_child를 자주 true로 골라, 서버가 맞는 답을 버렸다.
    다른 아이의 용량을 답하는 것이 더 위험하므로, 형제 → 우리 아이 순서이고 둘 사이에 지난 병 이야기만 있을 때만 True다.
    우리 아이 약을 이미 먹였거나, 형제가 지금 아파서 형제에게 주려는 말일 수 있으면 전처럼 막는다."""
    siblings, owns = list(_SIBLING.finditer(text)), list(_OWN.finditer(text))
    if not siblings or len(owns) != 1 or siblings[-1].end() > owns[0].start() or _SHARE.search(text):
        return False
    between = text[siblings[0].end() : owns[0].start()]
    if not _ONLY_BACKGROUND.fullmatch(between) or _given_or_unclear(text[owns[0].end() :]):
        return False
    return bool(_OWN_MEDICINE.match(text, owns[0].end()))


def named_child(text: str, mine: Kid, others: list[Kid], siblings: list[Kid]) -> NamedChild | None:
    """질문이 말하는 아이가 지금 처방의 아이인지, 다른 아이인지. '김하윤'은 '하윤'으로도 본다.

    LLM은 아이 이름도, 몇째인지도 모른다(보내지 않는다). 그래서 "하윤이 처방 맞아?"에 시우 처방을 하윤이 것이라고 답하고,
    "첫째 약은 몇 번 먹여요?"에 둘째의 용량을 답했다 (실제 LLM 평가 3번 중 3번).
    others: 물어본 사람이 볼 수 있는 다른 아이. siblings: 같은 주보호자의 다른 아이 (몇째인지 볼 때만 쓴다)
    - other: 다른 아이가 분명하다 → 서버가 LLM 판단과 관계없이 다른 아이 질문으로 본다
    - maybe_other: 다른 아이일 수 있다. 서로 다른 아이가 함께 나온 질문도 → LLM이 정하고, 답하면 누구 기준인지 밝힌다
    - likely_this: 몇째인지로 보면 지금 아이다 → 답하고, 누구 기준인지 밝힌다
    - this: 지금 아이의 이름이거나 "형이 감기였는데 우리 아이 약은"처럼 형제 뒤에 우리 아이를 물었다"""
    my_words = name_words(mine.name)
    other_words = {w for k in others for w in name_words(k.name)} - my_words
    text = _without_excluded(text, my_words | other_words)
    this, found = _name_at(text, my_words), _name_at(text, other_words)
    orders = [(m, _order_verdict(m, mine, siblings)) for m in _ORDER.finditer(text)]
    verdicts = {v for _, v in orders}

    # "첫째 약을 둘째한테 먹여도 돼요?": 받을 아이가 다른 아이면 함께 나온 말과 관계없이 다른 아이 질문이다
    others_said = [*found, *(re.escape(m[0].strip()) for m, v in orders if v == "other")]
    if any(re.search(rf"(?<![가-힣]){w}{_GIVE_TO}", text) for w in others_said):
        return "other"
    if found:
        # "시원하고 달달한"일 수도, "시원하고 같이"(시원이와)일 수도 있다
        word = found.keys() <= _WORD_NAMES and not any(re.search(rf"(?<![가-힣]){w}{_PERSON}", text) for w in found)
        unsure = word or all(re.search(rf"{re.escape(w)}하고", text) for w in found)
        both = this or verdicts & {"likely_this", "maybe_other"}
        return "maybe_other" if both or unsure or _CONTAGION.search(text) else "other"

    sibling_at = max((m.start() for m in _SIBLING.finditer(text)), default=-1)
    own_at = max([*this.values(), *(m.start() for m in _OWN.finditer(text))], default=-1)
    if this and sibling_at < 0:
        return "this"
    if sibling_at >= 0 and own_at > sibling_at and not _SHARE.search(text):
        return "this"
    if this or (verdicts and (len(verdicts) > 1 or own_at >= 0 or _CONTAGION.search(text))):
        return "maybe_other"
    return next(iter(verdicts), None)


def about_other_child(llm_said: bool, named: NamedChild | None, question: str) -> tuple[bool, NamedChild | None]:
    """(다른 아이 질문으로 볼지, 답의 기준). 서버가 다른 아이로 보면 LLM이 놓쳐도 다른 아이 질문이다.
    LLM만 다른 아이라고 골랐는데 우리 아이 약을 물은 것이 분명하면 답을 쓰고, 누구 기준인지 밝힌다."""
    if llm_said and named == "this" and asks_own_medicine(question):
        return False, "likely_this"
    return llm_said or named == "other", named
