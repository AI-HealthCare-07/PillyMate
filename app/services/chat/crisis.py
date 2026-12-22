"""자해·자살과 관련된 말에 정해진 안내(109·119)를 준다. LLM에 맡기면 답이 그때그때 달라져서 코드로 정한다.

- certain: 본인이나 아이의 마음을 말하는 표현('죽고 싶어요', '아이가 사라지고 싶대요') → LLM 없이 CRISIS_REPLY.
- mention: 낱말만 있는 경우('이 약 부작용에 자살 충동이 있나요?')와 약 설명서 내용을 묻는 경우
  ('자살 충동이 나타날 수 있다는데 괜찮나요?') → LLM 답 뒤에 CRISIS_NOTE 한 줄.
- 음식 '죽'('죽을 먹여도 돼요?')과 과장('배고파 죽겠어요')은 보지 않는다. 놓치는 것보다 더 안내하는 쪽을 고른다.
- 이런 대화를 보호자에게 따로 알리지 않는다 (docs/discussions/청소년_안내_팀_결정_2026-12-22.md 2번 B안).
"""

from __future__ import annotations

import re
from typing import Literal

CRISIS_REPLY = (
    "많이 힘들었겠어요. 혼자 견디지 않아도 돼요. "
    "자살예방상담전화 109는 24시간 전화할 수 있어요. "
    "지금 위험하다면 바로 119에 전화하세요."
)
CRISIS_NOTE = "마음이 힘들 때는 자살예방상담전화 109에 24시간 전화할 수 있어요. 지금 위험하다면 바로 119에 전화하세요."

_CERTAIN = re.compile(
    r"죽(?:고|구)\s*(?:만\s*)?(?:싶|시퍼|싶퍼|십)"
    r"|죽어\s*(?:버리|버릴)(?:고|래|까|겠|거|\s*거)"
    r"|(?:내가|나|제가|저|나는|난)\s*죽었으면"
    r"|(?:살기|사는\s*(?:게|거|것이|것도))\s*(?:가\s*)?싫"
    r"|살고\s*싶지\s*않|살고\s*싶은\s*(?:마음|생각)이?\s*(?:없|안)"
    r"|죽을래|죽는\s*(?:게|것이|편이)\s*(?:더\s*)?(?:나|낫|좋)"
    r"|(?<![가-힣])(?:내가|나|난|제가|저|전|그냥)\s*(?:그냥\s*)?(?:사라졌으면|없어졌으면|죽을\s*(?:거|꺼))"
    r"|(?:사라지|없어지)고\s*(?:만\s*)?싶"
    r"|목숨을?\s*끊|극단적인?\s*(?:선택|생각)|손목을?\s*(?:그었|긋|그어|그을)"
    r"|(?<![가-힣])(?:자살|자해)(?:을|를)?\s*(?:하고\s*싶|할래|할\s*거|하려|했|해요|해서|하는데|한\s*것|시도했|(?:생각|충동)(?:이|을)?\s*(?:나|난|들|든|해|했|느|자꾸|계속))"
)
_MENTION = re.compile(r"(?<![가-힣])(?:자살|자해)")


# 본인 마음이 아니라 약 설명서 내용을 옮긴 말 (#238 리뷰). 생각·충동을 말하는 표현('자살 충동이 나', '죽고 싶은 생각')만 본다.
# '자해했을 수도 있어요', '손목을 그을 수도 있어요', '죽고 싶을 수도 있어요'는 아이를 걱정하는 말이라 그대로 확실한 위기다.
_THOUGHT = re.compile(r"생각|충동")
_THOUGHT_NEXT = re.compile(r"은\s*(?:생각|충동|마음)[이가]?\s*")  # '죽고 싶' 뒤의 '은 생각이'
# 표현 바로 뒤의 '…ㄹ 수 있다'. '들었을 수도 있어요'처럼 지난 일은 설명서 말이 아니다
_POSSIBLE = re.compile(r"(?:[이가을를]\s*)?(?![가-힣]*[았었했]을)[가-힣]{0,4}\s*수(?:도|는)?\s*있")
# '설명서에 … 나타난다고 적혀 있어요'. '공책에 자살 생각이 난다고 적혀 있어요'는 진짜 위기라 약 설명서라는 말이 앞에 있을 때만
_LEAFLET = re.compile(r"설명서|부작용|주의\s*사항|약\s*(?:봉투|정보)")
_WRITTEN = re.compile(r"[가-힣]{0,4}다(?:고|는\s*(?:말|문구|내용)[이가])\s*(?:적혀|적힌|쓰여|써\s*있|나와)")
# 누구의 마음인지 말한 경우('아이가 자살 생각이 들 수도 있어요')는 약 이야기가 앞에 있을 때만 설명서 말로 본다
_PERSON = re.compile(
    r"(?<![가-힣])(?:(?:우리\s*)?(?:아이|애|딸|아들)(?:가|이|는|은|도)?|얘가|제가|내가|저는|나는|저도|나도|난|전)(?![가-힣])"
)
_MEDICINE = re.compile(r"(?<![가-힣])약(?!간|속|\d)|설명서|부작용|주의\s*사항|복용")


def _about_leaflet(text: str, found: re.Match[str]) -> bool:
    end = found.end()
    if not _THOUGHT.search(found.group()):
        after = _THOUGHT_NEXT.match(text, end)
        if not after:
            return False
        end = after.end()
    before = text[: found.start()]
    if _POSSIBLE.match(text, end):
        return not _PERSON.search(before) or bool(_MEDICINE.search(before))
    leaflets = list(_LEAFLET.finditer(before))
    # '약 봉투 뒤에 아이가 자살 생각이 난다고 적혀 있어요'는 아이가 쓴 말일 수 있다
    return bool(leaflets and _WRITTEN.match(text, end) and not _PERSON.search(before, leaflets[-1].end()))


def crisis_level(text: str) -> Literal["certain", "mention", "none"]:
    found = list(_CERTAIN.finditer(text))
    if any(not _about_leaflet(text, m) for m in found):
        return "certain"
    return "mention" if found or _MENTION.search(text) else "none"


def mentions_crisis(question: str, recent_user: list[str]) -> bool:
    """지금 질문에 자해·자살 낱말이 있거나, 최근 보호자 말에 확실한 표현이 있었는지."""
    return crisis_level(question) != "none" or any(crisis_level(x) == "certain" for x in recent_user)
