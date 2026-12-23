"""약이 아닌 위험한 것(쥐약·락스·세제·건전지 …)을 먹었다는 말인지 가린다.

과다복용 안내(약봉투를 챙겨 병원·약국에 연락)는 맞지 않아 전용 안내(bot.POISON_REPLY)를 준다.
- certain: 먹었다는 말 → LLM 없이 전용 안내. 늦게 증상이 나타나는 것도 있어 지난 일("어제")이어도 낮추지 않는다.
- maybe: 먹었는지·위험한지 확실하지 않은 말 → LLM이 답하고 119 한 줄을 붙인다.
- none: 쓰기만 했거나 먹은 것이 따로 있는 말 ("손소독제 하고 간식 먹었어요").

쓰는 말(바르다·뿌리다 …)은 끝이 없어, 위험한 것과 '먹었' 사이에 다른 먹을 것이 있는지를 먼저 본다 (#239 리뷰).
"""

from __future__ import annotations

import re
from typing import Literal

Level = Literal["certain", "maybe", "none"]

# 약 이름에 든 글자("세티리진염산염", "둘코락스")는 걸리지 않게 앞뒤 글자를 본다 (허가 품목·성분 이름 전체로 확인)
_POISON = (
    r"쥐약|(?<![가-힣])(?:유한|욕실|주방|변기)?\s*락스(?!타)|표백제|(?<!정)세제(?!돈)|(?<!미)세정제|세척제|(?<![무저])농약|제초제|살충제|비료"
    r"|(?:바퀴벌레|바퀴|개미|모기|벌레|파리)\s*약|모기향|좀약|나프탈렌|(?:손\s*)?소독제|소독약|소독액|방향제|탈취제|제습제"
    r"|습기\s*제거제|곰팡이\s*제거제|섬유\s*유연제|뚫어뻥|빙초산|(?<![가-힣])염산(?=\s|을|도|$)|양잿물|부동액|워셔액"
    r"|(?<![가-힣])시너(?=\s|를|도|$)|(?<![가-힣])신나(?=\s*(?:를|통))|휘발유|등유|석유|(?<![가-힣])아세톤|리무버|매니큐어|향수"
    r"|염색약|파마약|(?<![가-힣])본드(?!론)|접착제|페인트|담배|꽁초|(?<![가-힣])니코틴(?=\s|을|도|액|$)"
    r"|건전지|배터리|(?:수은|코인|단추|버튼|동전)\s*전지|수은|자석"
    # 자주 쓰는 상품 이름
    r"|홈키파|홈매트|에프킬라|컴배트|피죤|다우니|퍼실|페브리즈|옥시크린|(?<![가-힣])트리오(?!정)|퐁퐁|팡이제로"
)
# 치약처럼 조금 삼키는 일이 흔한 것은 많이 먹었을 때만 certain
_LESS_TOXIC = (
    r"치약|비누(?!투)|샴푸|(?<![가-힣])린스|바디\s*워시|화장품|립스틱|물감|크레파스|(?<![가-힣])클레이(?!트|셔)|슬라임(?!캡슐)"
    r"|실리카\s*겔|(?<!무)방부제|핫팩|(?<![가-힣])가그린|리스테린"
)
_SMALL_OBJECT = (
    r"(?<![가-힣])동전(?!\s*파)(?!\s*전지)|단추(?!\s*전지)|구슬|장난감|레고(?![가-힣]*(?:닙|정))|나사못|압정"
)
# 술은 아이가 마셨다는 말일 때만 certain. 어른이 마신 이야기("제가 맥주 마셨는데")는 보지 않는다
_ALCOHOL = r"(?<![가-힣])소주|(?<!무알콜 )(?<![가-힣])(?:생|캔|병)?맥주(?!\s*효모)|막걸리|위스키|양주|(?<![가-힣])와인(?=\s|을|도|$)|(?<![가-힣])술(?=\s|을|도|$)"
_KINDS = (("poison", _POISON), ("less", _LESS_TOXIC), ("small", _SMALL_OBJECT), ("alcohol", _ALCOHOL))
_WORDS = re.compile("|".join(f"(?P<{name}>{pattern})" for name, pattern in _KINDS))
_CHILD = re.compile(
    r"아이|아기|애가|애기|딸|아들|동생|첫째|둘째|막내|조카|손주|손자|손녀"
    r"|(?<!\d)(?:1[0-8]|[1-9])\s*(?:살|세(?!트))|(?:한|두|세|네|다섯|여섯|일곱|여덟|아홉|열)\s*살|(?<!임신 )(?<!임신)(?<!\d)\d{1,2}\s*개월"
)
_ADULT = re.compile(r"제가|내가|저는|나는|남편|아내|엄마|아빠|할머니|할아버지|어른")
# "아빠 소주", "아빠가 마시던 맥주"의 어른은 술 주인이지 마신 사람이 아니다
_OWNER = re.compile(
    r"(?:남편|아내|엄마|아빠|할머니|할아버지|어른)(?:들)?(?:의|(?:이|가)\s*(?:마시던|먹던|마시다\s*(?:만|남긴)|남긴|따라\s*둔|두고\s*간))?\s*$"
)
# 어른이 마신 이야기에 나온 아이 ("아이 재우고 맥주", "아이 아빠가 맥주"). 마신 사람으로 보지 않는다.
# "아이 보다가", "아이가 잠든 줄 알았는데"는 아이가 마셨을 수도 있어 넣지 않는다 (#239 리뷰)
_NOT_DRINKER = re.compile(
    r"(?:(?:\d+|한|두|세|네|다섯)\s*(?:살|개월)\s*(?:된\s*)?)?(?:우리\s*)?(?<![가-힣])(?:딸아이|아이|아기|애기|애|딸|아들)(?:들)?"
    r"(?:(?:을|를|이|가|은|는)?\s*(?:재우고|재운\s*(?:뒤|후|다음)에?|자는\s*(?:동안|사이)에?)"
    r"|\s*(?:아빠|엄마)(?=가|는|도|랑|와|하고)(?!가\s*(?:마시던|먹던|마시다|남긴|따라|두고)))"
)
# 그 뒤에 이런 말이 있으면 누가 마셨는지 몰라 119 한 줄은 남긴다 ("아이 재우고 나왔는데 깨서 맥주를 마셨어요")
_MAYBE_CHILD_DRANK = re.compile(
    r"보다가|돌보|재워|잠든|깨서|깼|깨어|일어나|한눈|사이|동안|틈|몰래|없는|나갔|나왔|왔는데|왔더니|보니|봤더니|더라|대요|나\s*봐"
)

_NOT_SKIPPED = r"(?<!빼)(?<!안 )(?<!못 )(?<!안)(?<!못)"
_ATE = re.compile(
    _NOT_SKIPPED
    + r"(?:먹었|먹였|마셨|삼켰|핥았|빨았|씹었|들이켰|꿀꺽|(?:먹어|마셔|삼켜|핥아|씹어)\s*버렸|입에\s*(?:다\s*)?넣었"
    r"|(?:먹|마시|삼키|핥|씹)고(?!\s*싶)|먹음|마심|삼킴"
    r"|(?:먹은|마신|삼킨|핥은|빤|씹은)\s*(?:것|거|게|듯|애|아이|아기|뒤|후|다음|지)"
    r"|(?:한|두|세|몇|반)\s*(?:사발|컵|잔|병|모금|입|숟갈|숟가락|스푼|알)\s*(?:을|를)?\s*(?:정도\s*)?했)"  # "락스도 한 사발 했대"
)
_MAY_EAT = re.compile(r"먹|마시|마셔|마셨|마신|삼키|삼킨|삼켜|삼켰|핥|빨아|씹|입에")
_GAP_MAX = 25  # 위험한 것과 '먹었' 사이 글자 수

# 위험한 것 말고 실제로 먹은 것
_FOOD = re.compile(
    r"(?<![가-힣])(?:[가-힣]{0,4}약(?=[을도은이만\s]|$)|해열제|항생제|진통제|영양제|비타민|유산균|시럽|밥|죽(?=\s|을|도|$)|이유식|분유|모유|우유"
    r"|젖병|그릇|물(?=\s|을|도|$)|주스|음료|음식|간식|과자|빵|떡|사탕|젤리|초콜릿|아이스크림|요거트|요구르트|치즈|계란|과일|딸기|사과|바나나"
    r"|귤|포도|수박|고기|김치|라면|국수|국(?=\s|을|도|$)|반찬|(?:아침|점심|저녁)(?=\s*(?:을|도)?\s*$))"
)
_WITH = re.compile(r"^\s*(?:이랑|랑|과|와)\s")  # "쥐약이랑 물을 마셨어요"는 쥐약도 먹은 것
_MISTAKEN = re.compile(
    r"줄\s*(?:로)?\s*알|착각|헷갈|(?:물|음료수?|주스|우유|과자|사탕|젤리|간식|약)\s*처럼"
)  # "과자인 줄 알고", "물처럼" ('평소처럼'은 아님)
_MIXED = re.compile(
    r"묻은|묻어\s*있|섞|(?<![가-힣])탄(?=\s)|타서|푼(?=\s)|희석|들어간|들어\s*있|뿌린(?=\s*(?:것|걸|거))"
    r"|담(?:긴|근|은)(?=\s)|(?:담아|덜어|따라|부어)\s*(?:둔|놓은|놨던|뒀던|준|$)|고인(?=\s)|넣어\s*$"
    # "쥐약 놓은 밥" (단 "쥐약 놓은 방에서 밥 먹었어요"는 아니다)
    r"|(?:놓은|놔둔|넣은|부은|뿌려진|발라진)\s*(?:" + _FOOD.pattern + r"|것|걸|거)"
)
# 섞이거나 담긴 것을 치운 뒤 다른 것을 먹은 말 ("세제 담긴 통 치우고 밥"). '모르고 밥을'은 그 밥이 위험할 수 있다
# '치우려는데', '치우기 전에'는 아직 안 치운 말이라 끝낸 말만 본다
_PUT_AWAY = re.compile(
    r"(?:치우|버리|정리하|옮기|끄|돌려주)고(?!\s*있)|(?:치운|버린|정리한|옮긴)\s*(?:뒤|후|다음)|치웠|버렸|정리했|옮겼|껐|돌려줬"
)
_THAT_WATER = re.compile(r"(?<![가-힣])그\s*(?:물|액|밥|음식|통|컵)")  # "락스 담긴 대야를 치우려는데 아이가 그 물을"
_UNAWARE = re.compile(r"모르|몰라|몰랐")
_ITS_WATER = re.compile(r"^\s*(?:물|액)(?=\s|을|도|이|만|$)")  # "락스 물", "제습제 물"
# 위험한 것 이야기가 끝나고 다른 이야기로 넘어가는 말 ("손소독제 하고 | 간식", "모기약 뿌렸는데 | 밥")
_NEXT_CLAUSE = re.compile(r"[가-힣](?:고|데|서|다가|며|니까?|자마자|도록|지만)\s|(?:후|뒤|다음|때문)에?\s|나서\s")
_CLEANED = re.compile(r"씻|닦|헹구|헹궈|손으로")
# 먹은 것이 무엇인지 안 적혀 있지만 쓰기만 했을 수 있는 말
_USED = re.compile(
    r"씻|닦|바르|바른|발라|발랐|뿌리|뿌린|뿌렸|칠하|칠했|지우|지웠|청소|소독하|소독했|냄새|맡|피우|피는|피웠|갈고|갈았|갈아|치우|버리고"
    r"|쓰고|쓴|썼|하고|했는데|하는데|아니고|아니라|말고|(?<!들어)(?<!들어 )있는(?!\s*(?:것|걸|거))|옆에서|앞에서|방에서"
)
_A_LOT = re.compile(r"많이|통째|다\s*$|전부|반\s*통|한\s*통|(?:한|두|세|몇)\s*(?:사발|컵|병|튜브)")

# '먹었' 바로 뒤가 부정·질문·가정이면 확실하지 않다 (bot의 응급 표현과 같은 규칙)
_NOT_REAL_AFTER = re.compile(
    r"^\s*(?:(?:\S{0,2}(?:지|진)(?:는|도)?|는|은|도)\s*(?:않|없|아니|아녜)|(?:요|나요|까요|는지|는\s*건가요?)?\s*\?|(?:으|하|다)?면)"
)


def _gap_level(gap: str) -> Level:
    """위험한 것과 '먹었' 사이의 글자로, 그 위험한 것을 먹었는지."""
    if _MISTAKEN.search(gap):
        return "certain"
    if mixed := _MIXED.search(gap):
        # 붙어 있는 어미("섞어서")를 빼고, 그 뒤에 다른 이야기로 넘어가 다른 것을 먹었는지 본다
        after = re.sub(r"^[가-힣]*", "", gap[mixed.end() :])
        food = _FOOD.search(after)
        if food and not _UNAWARE.search(gap) and not _THAT_WATER.search(after):
            before = after[: food.start()]
            if _PUT_AWAY.search(before):
                return "maybe" if _CHILD.search(before) else "none"
            if _NEXT_CLAUSE.search(before):
                return "maybe"
        return "maybe" if _CLEANED.search(gap) else "certain"
    # "락스 물"의 물은 다른 먹을 것이 아니라 위험한 것이다
    water = _ITS_WATER.match(gap)
    if water:
        gap = gap[water.end() :]
    food = _FOOD.search(gap)
    if food and not _WITH.match(gap):
        # 다른 이야기로 넘어간 뒤의 먹을 것이면 그것을 먹은 말. 아니면('쥐약 남은 밥') 무엇을 먹었는지 몰라 119 한 줄은 붙인다
        before = gap[: food.start()]
        if re.search(r"(?:뿌린|바른)\s*$", before):  # "농약 뿌린 딸기"
            return "maybe"
        return "none" if _USED.search(before) or _NEXT_CLAUSE.search(before) else "maybe"
    return "maybe" if _USED.search(gap) else "certain"


def _who(text: str, word: re.Match[str]) -> tuple[bool, bool]:
    """(아이 말이 있는지, 어른 말이 있는지). 술 바로 앞의 술 주인('아빠 소주')은 뺀다."""
    without = _NOT_DRINKER.sub(" ", text)
    if without != text and not _CHILD.search(without):
        return bool(_MAYBE_CHILD_DRANK.search(without)), True
    before = text[: word.start()]
    # "아이 아빠 맥주"는 '아이가 아빠 맥주를'인지 '아이 아빠가 맥주를'인지 몰라 어른 말을 남긴다 (119 한 줄)
    if not re.search(r"(?<![가-힣])(?:아이|아기|애)\s+(?:아빠|엄마)\s*$", before):
        before = _OWNER.sub("", before)
    return bool(_CHILD.search(text)), bool(_ADULT.search(before + text[word.end() :]))


def _word_level(text: str, word: re.Match[str]) -> Level:
    kind, rest = word.lastgroup, text[word.end() :]
    # "락스로 청소했어요", "세제로 씻은 젖병" (단 "건전지로 놀다가 삼켰어요"는 본다)
    if re.match(r"\s*으?로(?!\s*(?:놀|장난))", rest):
        return "none"
    child, adult = _who(text, word) if kind == "alcohol" else (True, False)
    if adult and not child:
        return "none"
    near = re.split(r"[.?!\n]", rest, maxsplit=1)[0]
    best: Level = "none"
    for ate in _ATE.finditer(near):
        gap = near[: ate.start()]
        if len(gap) > _GAP_MAX:
            break
        level = _gap_level(gap)
        if level == "certain" and (
            _NOT_REAL_AFTER.match(rest[ate.end() :])
            or kind == "small"
            or (kind == "less" and not _A_LOT.search(gap))
            or adult
            or not child
        ):
            level = "maybe"
        if level == "certain":
            return level
        if level == "maybe":
            best = level
    # "술 마셔도 돼요?"는 약과 술을 묻는 질문이라 119를 붙이지 않는다
    if best == "none" and kind != "alcohol" and (may := _MAY_EAT.search(near)) and may.start() <= _GAP_MAX:
        gap = near[: may.start()]
        if _gap_level(gap) == "certain":
            best = "maybe"
    return best


def poison_level(text: str) -> Level:
    words = list(_WORDS.finditer(text))
    levels = {_word_level(text, m) for m in words}
    # 쓰고 난 물을 마셨을 수 있는 말 ("락스로 청소하고 그 물을 마셨어요")
    if any(m.lastgroup == "poison" and re.search(r"(?<![가-힣])그\s*물(?:을|도)?\s", text[m.end() :]) for m in words):
        levels.add("maybe" if _ATE.search(text) else "none")
    return "certain" if "certain" in levels else "maybe" if "maybe" in levels else "none"


def mentions_poison(text: str) -> bool:
    """약이 아닌 위험한 것을 먹었다는 확실한 말이 있는지."""
    return poison_level(text.strip()) == "certain"
