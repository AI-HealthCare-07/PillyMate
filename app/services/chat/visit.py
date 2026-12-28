"""진료가 꼭 필요한 신호를 보호자가 말하면, LLM이 빠뜨려도 진료 안내가 답에 남게 한다. DB·LLM 없이 도는 순수 함수.

- 생후 3개월 미만 아기의 38도 이상 열 → LLM 없이 정해진 안내 (바로 응급실)
- 변에 피가 섞임·검은 변, 소변이 크게 줄음 → LLM 답 뒤에 진료 안내 한 줄

근거: 질병관리청 국가건강정보포털 '소아 발열 대처법'(cntnts_sn=6951: 생후 3개월 미만 38℃ 이상은 컨디션과 무관하게 즉시
응급실, 소변량이 현저히 줄면 탈수일 수 있어 진료), '대변 이상'(5722: 혈변은 빠른 진료, 검고 양이 많으면 장 안 출혈 가능성).
숨·경련·의식 같은 응급 표현은 bot.EMERGENCY_PATTERNS가 먼저 본다 ('혈변', '검은 변'이라는 낱말도 거기서 바로 응급).
"""

from __future__ import annotations

import re
from collections.abc import Callable
from functools import wraps
from typing import Any

from app.dtos.chat import ChatTurn

YOUNG_INFANT_MONTHS = 3
YOUNG_INFANT_FEVER_REPLY = (
    "생후 3개월 미만 아기가 38도 이상 열이 나면 지금 괜찮아 보여도 바로 응급실에서 진료를 받아야 해요. "
    "아이가 숨쉬기 힘들어하거나, 축 늘어지거나, 경련을 하면 지금 바로 119에 전화하세요. "
    "챗봇은 응급 상황을 판단할 수 없어요."
)
YOUNG_INFANT_FEVER_REMINDER = (
    "앞에서 안내한 대로 지금 바로 응급실에서 진료를 받아 주세요. 아이가 힘들어 보이면 바로 119에 전화하세요."
)
STOOL_NOTE = (
    "변에 피가 섞이거나 변이 검으면 진료를 받아야 해요. "
    "피가 많이 나오거나 아이가 축 처지면 바로 119에 전화하거나 가까운 응급실로 가세요."
)
URINE_NOTE = (
    "소변이 눈에 띄게 줄면 탈수일 수 있어 진료를 받아야 해요. "
    "아이가 축 처지거나 깨워도 반응이 약하면 바로 119에 전화하거나 가까운 응급실로 가세요."
)
LLM_FAILED_PREFIX = "지금은 답변을 만들지 못했어요."

# ---- 생후 3개월 미만의 열
_FEVER_WORD = re.compile(r"열(?!탕|심|어|흘|매|쇠)|체온|뜨거|뜨끈")
# 온도 하나하나: 단위가 있거나("38.4도", "39.5°C"), 소수로 말한 값("38.4예요"), '열이/체온이' 뒤의 값("열이 38이에요")
_TEMP = re.compile(
    r"(?<![\d.])(?:3[89]|4[0-3])(?:\.\d+)?\s*(?:도|℃|°\s*C?)"
    r"|(?<![\d.])(?:3[89]|4[0-2])\.\d+(?!\.?\d|\s*(?:분|개|번|일|시간|초|kg|킬로|키로|ml|cc|cm|센티|%))"
    r"|(?:열|체온)\s*(?:이|은|는|가)?\s*(?:(?:지금|아직|계속|갑자기|벌써|거의|또|막)\s*)?(?:3[89]|4[0-3])(?!\.?\d|\s*(?:분|개|번|일|시간|초|주|살|kg|ml|cc|%))"
    r"|고열",
    re.IGNORECASE,
)
# 그 온도 바로 뒤에 붙은 부정만 본다 ("38도는 안 넘어요", "38도 아니에요"). 앞 이야기의 부정은 보지 않는다 (#251 리뷰)
_TEMP_DENIED = re.compile(
    r"^\s*(?:이상|까지)?\s*(?:은|는|도|이|까지는)?\s*(?:아니(?!라고)|아녜|안\s*(?:넘|돼|되|가|나)|넘지\s*않|되지\s*않|미만|이하|밑|아래)"
)
# 물·분유·방의 온도 이야기 ("목욕물이 38도면", "분유물 40도면"). 그 말이 온도에 바로 이어질 때만 본다
# ("찬물로 닦았는데 38.5도", "분유 먹였는데 38.5도"는 열 이야기다)
_NOT_BODY = re.compile(
    r"(?:물|분유|우유|이유식|욕조|수온|실내|방|방안|온도|온도계|에어컨|보일러|몸무게|체중|키)"
    r"\s*(?:온도)?\s*(?:을|를|은|는|이|가|도|의|에)?\s*(?:(?:지금|딱|한|약|거의|보통|재\s*보니까?|재니까?|온도[가는를]?)\s*)*$"
)
_BODY_NEAR = re.compile(r"(?:열|체온)\S{0,2}\s*(?:\S+\s*)?$")
_WATER_TALK = re.compile(r"(?:목욕|분유|욕조)\s*물|(?:물|방|실내)\s*온도")  # 열·체온 말이 없으면 물·방 온도 질문이다
_TEMP_USE = re.compile(
    r"^\s*(?:씨)?\s*(?:정도의?|쯤)?\s*(?:물(?=에|로|이\s|\s*온도)|분유(?=에|로|를\s*타)|로\s*(?:맞|데|끓|타)|에\s*(?:타|맞|데))"
)
_AGE = re.compile(
    r"(?P<born>(?:생후|태어난\s*지|(?<![가-힣])난\s*지)\s*)?(?P<n>\d+|(?:열|스물)?(?:한|두|세|석|네|넉|다섯|여섯|일곱|여덟|아홉)|열|스무)"
    r"\s*(?P<unit>개월|달|주|일)"
    r"(?!\s*(?:전|동안|째|간|치|분|뒤|후|내내|이상|마다|에\s*한|연속|넘게|만에|정도\s*(?:됐|되|지)))"
)
_NOT_AGE_BEFORE = re.compile(r"(?:지|임신|약|처방|복용)\s*$")  # "입원한 지 2개월", "먹은 지 1개월"
# "두 달 된 여자아기", "두 달 된 여아". "약이 남아 있는데"의 '남아'는 아기가 아니다
_BABY_WORD = (
    r"(?:(?:여자|남자|여|남)\s*)?(?:아기|애기|아가|신생아|영아|아이|애(?![가-힣]*견)|딸|아들|둘째|셋째|막내|동생|조카|손주|손자|손녀|쌍둥이)"
    r"|여아|남아(?=가|는|인|예|이|의|도|를|한테|\s*(?:열|체온|\d))"
)
_UNDER = re.compile(
    r"^\s*(?:미만|이하|(?:도|이|가)?\s*(?:(?:채|조금|좀)\s*)?(?:안|못)\s*(?:된|됐|되|돼|넘|찬))"
    rf"(?:\s*(?:우리\s*|저희\s*)?(?P<baby>{_BABY_WORD}))?"
)
# "약을 2개월 먹였는데", "2개월 처방 받았는데", "기침이 2개월 됐는데"는 기간이다. 등록된 아이가 3개월 이상일 때만 본다
_PERIOD_BEFORE = re.compile(
    r"(?:약|시럽|처방|복용|투약|치료|입원|기침|콧물|코막힘|가래|설사|변비|비염|천식|아토피|습진|감기|중이염|증상|발진)"
    r"(?:을|를|이|가|은|는|도)?(?:\s+(?:벌써|거의|약|한|총))?\s*$"
)
_PERIOD_AFTER = re.compile(r"^\s*(?:정도|쯤|가까이)?\s*(?:처방|먹|복용|투약|치료|입원|다녔|다니|썼|쓰고|발랐|바르)")
_ONES = {"한": 1, "두": 2, "세": 3, "석": 3, "네": 4, "넉": 4, "다섯": 5, "여섯": 6, "일곱": 7, "여덟": 8, "아홉": 9}
_DAYS = {"개월": 30.4, "달": 30.4, "주": 7, "일": 1}
_OLDER = re.compile(r"(?<!\d)\d+\s*(?:살|세(?!트))|첫째|큰\s*애|큰\s*아이|언니|오빠|누나|형(?=이|은|아|도|\s)")
_BABY = re.compile(r"아기|애기|둘째|셋째|막내|동생|신생아")
# '생후' 없이 '달'·'주'·'일'로 말한 나이: "두 달 된 아기", "8주 된 애기", "두 달짜리 아기". "두 달 된 아기 때"는 지난 일이고,
# "두 달 된 동생이 있는 5살 아이"는 큰아이 이야기다
_OLD_BABY = re.compile(
    r"^\s*(?:(?:반|정도|쯤|조금|좀|갓|막|밖에|남짓|넘은|넘는|지난|안|된|되는|짜리|배기)\s*)*"
    rf"(?:우리\s*|저희\s*)?(?P<baby>{_BABY_WORD})"
    r"(?!\s*(?:일\s*)?때)(?!(?:이|가)?\s*있는\s*(?:우리\s*)?(?:\d+\s*(?:살|세)|(?:다섯|여섯|일곱|여덟|아홉|열|네|세|두)\s*살|첫째|큰\s*(?:아이|애)|형|누나|오빠|언니))"
)
# "독감 3일 된 아이", "어린이집 한 달 된 아이": 앓거나 다닌 기간이다. _PERIOD_BEFORE에 더해 '아이'·'애'라고 한 말에만 본다 (#329 리뷰)
_ILL_BEFORE = re.compile(
    r"(?:독감|인플루엔자|코로나|수족구|구내염|장염|폐렴|폐구균|기관지염|후두염|인후염|편도염|편도선염|부비동염|축농증|요로감염|방광염|결막염|수두|볼거리|"
    r"홍역|성홍열|백일해|돌발진|파라|아데노|노로|로타|메타뉴모|두드러기|알레르기|몸살|목감기|코감기|열감기|열|구토|복통|"
    r"항생제|해열제|연고|수술|퇴원|어린이집|유치원|학교|학원)(?:에|을|를|이|가|은|는|도)?(?:\s+(?:벌써|거의|한|총|이제))?\s*$"
)
_HAS_BABY = re.compile(
    rf"(?:{_BABY_WORD})(?:이|가|도)?\s*있(?:는|고|어|지만)"
)  # "두 달 된 동생이 있는데 5살 형이 열이 38도예요"
# "아기가 두 달 됐는데", "둘째가 이제 두 달이에요". '일'·'주'는 아픈 기간일 때가 많아("아기가 3일 됐는데 열이") '달'만 본다
_ABOUT = re.compile(r"(?<![가-힣])약\s+$")  # "약 두 달 된 아기"의 '약'(대략)
_BABY_IS = re.compile(
    rf"(?:{_BABY.pattern}|아가|딸|아들|딸아이|여아|남아|쌍둥이)(?:가|이|는|은)?\s*(?:(?:이제|아직|지금|막|갓|겨우)\s*)*$"
)
_IS_OLD = re.compile(
    r"^\s*(?:(?:반|정도|쯤|조금|좀|밖에|남짓)\s*)*(?:안\s*)?(?:된|됐|되었|됬|되|넘|인데|이고|이에요|예요|이라|이야|입니)"
)


def _number(word: str, before: str) -> int:
    """'2', '두', '열두'를 수로. '두세 달'처럼 이어 말하면 어린 쪽으로 본다."""
    if word.isdigit():
        return int(word)
    if word in ("열", "스무"):
        return 10 if word == "열" else 20
    tens = 10 if word.startswith("열") else 20 if word.startswith("스물") else 0
    ones = _ONES[word.removeprefix("열").removeprefix("스물")]
    if not tens and ones > 1 and before.endswith(("한", "두", "서", "너")):
        ones -= 1
    return tens + ones


def _is_about_old_baby(text: str, m: re.Match[str]) -> bool:
    return bool(_ABOUT.search(text[: m.start()]) and _OLD_BABY.search(text[m.end() :]))


def _is_age(text: str, m: re.Match[str]) -> bool:
    """그 말이 나이인지. '개월'은 '지 2개월'·'약 2개월' 같은 기간만 빼고, '달'·'주'·'일'은 아기 이야기일 때만 나이로 본다."""
    if m["born"] or _is_about_old_baby(text, m):
        return True
    before, after = text[: m.start()], text[m.end() :]
    if _NOT_AGE_BEFORE.search(before):
        return False
    if m["unit"] == "개월":
        return True
    if baby := _OLD_BABY.search(after):
        # "감기가 두 달 된 아이"는 앓은 기간이다. '아기'면 어린 아기일 수 있어 나이로 본다
        return not (baby["baby"] in ("아이", "애") and (_PERIOD_BEFORE.search(before) or _ILL_BEFORE.search(before)))
    return m["unit"] == "달" and bool(_BABY_IS.search(before) and _IS_OLD.search(after))


def _is_period(text: str, m: re.Match[str]) -> bool:
    before = text[: m.start()]
    if m["born"] or _is_about_old_baby(text, m) or re.search(rf"(?:{_BABY.pattern})(?:가|이|는|은)?\s*$", before):
        return False
    return bool(_PERIOD_BEFORE.search(before) or _PERIOD_AFTER.search(text[m.end() :]))


def _said_days(text: str, months: int | None = None) -> float | None:
    """질문에 적힌 아기 나이(일). '2개월 전', '3일째', '입원한 지 2개월'은 나이가 아니다.
    '달'·'주'·'일'은 '생후'가 있거나 "두 달 된 아기"처럼 아기를 말할 때만 나이로 본다."""
    if re.search(r"신생아|갓난", text):
        return 0
    if re.search(r"(?:백|(?<!\d)100)\s*일\s*(?:도|이)?\s*(?:안|전|못|미만)", text):
        return 80
    for m in _AGE.finditer(text):
        if months is not None and months >= YOUNG_INFANT_MONTHS and _is_period(text, m):
            continue
        days = _number(m["n"], text[: m.start("n")]) * _DAYS[m["unit"]]
        # "3개월 미만", "3개월도 안 된 아기"는 3개월보다 어리다. "3일도 안 됐는데"는 기간일 수 있어 '안 된 아기'일 때만
        if under := _UNDER.search(text[m.end() :]):
            if m["born"] or m["unit"] == "개월" or under["baby"]:
                return days - 1
        if _is_age(text, m):
            return days
    return None


def _fever_at(text: str) -> list[int]:
    """38도 이상이라고 말한 온도의 자리. 하나라도 남으면 열이 있는 것으로 본다."""
    found = []
    for m in _TEMP.finditer(text):
        before, after = text[: m.start()], text[m.end() :]
        if _TEMP_DENIED.search(after) or _NOT_BODY.search(before):
            continue
        if _TEMP_USE.search(after) and not _BODY_NEAR.search(before) and "열" not in m[0]:
            continue
        found.append(m.start())
    return found


# "형이 독감인데 38.5도예요"처럼 큰아이 말이 '…는데'로 끝난 자리. "첫째가 5살인데"는 큰아이 소개라 끝난 것이 아니다
_CLAUSE_END = re.compile(r"(?<!살인)(?<!세인)(?<!살이)(?<!세이)(?<=[가-힣])(?:데|데요|지만)[\s,]+")


def _about_older(text: str, at: int) -> bool:
    """그 온도가 큰아이 이야기인지. 온도 앞에서 가장 가까운 사람 말로 본다 ("오빠는 괜찮은데 아기가 열이 38도").
    큰아이 말이 '…는데'로 끝난 뒤의 온도는 등록된 아이 것으로 본다. "첫째가 열이 나는데 38도예요"는 큰아이 열이다."""
    older = max((m.start() for m in _OLDER.finditer(text[:at])), default=-1)
    baby = max((m.start() for m in _BABY.finditer(text[:at])), default=-1)
    if older <= baby:
        return False
    ends = list(_CLAUSE_END.finditer(text[:at], older))
    if not ends:
        return True
    clause, rest = text[older : ends[-1].start()], text[ends[-1].end() : at]
    return bool(_FEVER_WORD.search(clause)) and not re.search(r"열|체온|지금|오늘|이제", rest + text[at : at + 2])


# "5살 형이 열이 38도", "첫째가 38도"처럼 큰아이 말 바로 뒤에 온도가 이어진 것
_OLDER_FEVER = re.compile(
    rf"(?:{_OLDER.pattern})(?:\s*(?:아이|애|형|누나|오빠|언니))?(?:이|가|은|는)?\s*(?:(?:지금|오늘|갑자기)\s*)?(?:(?:열|체온)(?:이|은|도)?\s*)?$"
)


def _is_older_fever(text: str, at: list[int]) -> bool:
    """ "두 달 된 동생이 있는데 5살 형이 열이 38도"처럼 큰아이 열이 분명한지.
    "첫째한테 옮아서 38도", "형이 독감이에요. 38도"는 아기 열일 수 있어 안내한다 (#329 리뷰).
    "첫째도 38도"는 아기도 열이 난다는 말일 수 있어 빼지 않는다. 쌍둥이의 첫째는 아기다."""
    return bool(
        "쌍둥이" not in text
        and _HAS_BABY.search(text)
        and all(_OLDER_FEVER.search(text[:i]) for i in at)
        and not _BABY.search(text[at[-1] :])
    )


def is_young_infant_fever(text: str, months: int | None = None) -> bool:
    """생후 3개월 미만 아기의 38도 이상 열인지. 질문에 나이가 없으면 등록된 아이의 오늘 나이(months)로 본다."""
    at = _fever_at(text)
    if not at or (_WATER_TALK.search(text) and not re.search(r"열(?!탕)|체온|해열", text)):
        return False
    said = _said_days(text, months)
    if said is not None:
        if _is_older_fever(text, at):
            return False
        return said < YOUNG_INFANT_MONTHS * _DAYS["개월"]
    return months is not None and months < YOUNG_INFANT_MONTHS and any(not _about_older(text, i) for i in at)


# ---- 변·소변
_STOOL_WORD = r"(?<![가-힣])(?:대변|변(?!비약)|똥|응가|설사|기저귀)"
_STOOL_PATTERNS = [
    _STOOL_WORD + r"[^.?!\n]{0,12}?(?<![가-힣])(?:피(?!부|곤|해|했|하|검|자|지|로|아|식|임|에로|망|우|어|클|드)|핏)",
    r"(?<![가-힣])(?:피|핏물|핏덩이)(?:가|이)?\s*(?:섞인|섞여\s*나온|묻은|나오는|보이는|같은)?\s*(?:대변|변(?![가-힣]*기)|똥|응가|설사)",
    _STOOL_WORD + r"(?:\s*색\S{0,2}|이|가|은|는|도)?\s*(?:(?:너무|좀|약간|계속|엄청|아주|자꾸)\s*)?"
    r"(?:까매|까맣|까만|까맸|검은|검정|검어|검게|거매|시커|시꺼|새까|꺼매|꺼멓|검붉|짜장)",
    # 빨간 변은 변 낱말 바로 뒤만 본다 ("설사해서 엉덩이가 빨개요", "기저귀에 빨간 발진"은 아니다)
    _STOOL_WORD + r"(?:\s*색\S{0,2}|이|가|은|는|도|에)?\s*(?:(?:너무|좀|약간|계속|엄청|아주|자꾸)\s*)?"
    r"(?:빨개|빨갛|빨가|빨간|새빨|시뻘|뻘건|뻘개|붉)(?!\S*\s*(?:발진|반점|점|두드러기|자국|줄무늬))",
    r"(?:빨간|새빨간|시뻘건|붉은)\s*색?\s*(?:같은\s*)?(?:대변|변(?![가-힣]*기)|똥|응가|설사(?!약))",
    r"(?:까만|검은|새까만|시커먼|검정|짜장)\s*색?\s*(?:같은\s*)?(?:대변|변(?![가-힣]*기)|똥|응가|설사)",
]
# '쉬'는 아이 말로 소변. '쉬는', '쉬고'(쉬다)와 섞이지 않게 뒤의 조사까지 본다
_URINE_WORD = r"(?<![가-힣])(?:(?:소변|오줌)(?:량이|양이|을|를|이|도|은|는)?|(?:쉬야|쉬)(?:를|을|도|가)|쉬야?(?=\s*(?:안|못|한\s*번도|거의)\s))"
_URINE_PATTERNS = [
    _URINE_WORD + r"\s*(?P<gap>[^.?!\n]{0,14}?)"
    r"(?:(?:안|못)\s*(?:봐|봤|보|본|봅|봄|나와|나왔|나오|나온|나옵|나옴|눠|눴|누|눈|눕|싸|쌌|싼|쌉|해|했|하|한|합)|(?:보지|나오지|누지|싸지|하지)\s*(?:않|못)"
    r"|한\s*번도\s*(?:안|못|없)|거의\s*(?:안|없)|(?<!안 )(?<!안)(?:줄었|줄고|줄어(?!들지\s*않)))",
    # '적게'는 소변에 바로 붙은 것만 ("소변은 정상인데 밥을 적게 먹어요"는 아니다)
    _URINE_WORD + r"\s*(?P<gap>(?:(?:너무|좀|많이|평소보다|아주|훨씬)\s*){0,2})(?:적어(?:요|졌)|적게|적은)",
    r"기저귀(?:가|를|도|는)?\s*(?P<gap>[^.?!\n]{0,14}?)(?:안\s*(?:젖|적)|젖지\s*않|말라\s*있)",
]
# 소변 검사·소변 볼 때 아픔·밤 기저귀 떼기처럼 양이 준 것이 아닌 이야기
_URINE_OTHER = re.compile(r"검사|때|아프|가리|냄새|색|밤에(?!도)|이불|참|정상|괜찮|잘\s+(?=\S)")
# "소변은 보는데 변을 안 봐요"처럼 '는데' 뒤에 다른 것을 안 한다는 말. "아침에 봤는데 그 뒤로 안 봐요"는 소변 이야기다 (#251 리뷰)
_OTHER_THING = re.compile(r"(?<!소)변|밥|약|잠|똥|응가|이유식|분유|기침|대답|(?<!소변)(?<!오줌)(?<!쉬)(?:을|를)\s*$")


def _about_other(gap: str) -> bool:
    """소변과 '안 봐요' 사이의 말로, 소변이 준 이야기가 아닌지."""
    *before, last = re.split(r"[은는한인]데\s", gap)
    if before:  # '…는데'가 있으면 그 뒤에 무엇을 안 했는지로 본다
        return "검사" in gap or bool(_OTHER_THING.search(last))
    return bool(_URINE_OTHER.search(gap))


# 뒤에 오는 부정("변에 피는 없어요")과 '약 먹으면 변이 까매지나요' 같은 일반 질문
_DENIED = re.compile(
    r"^[가-힣]{0,3}\s*(?:없|않|안\s*(?:섞|나|보|묻)|아니)"
    r"|^[가-힣]{0,2}\s*(?:섞이|나오|나|보이|묻|비치)(?:지|진)(?:는|도)?\s*않"
)
_IF_BEFORE = re.compile(r"(?:먹|먹이|드시|바르)(?:면|으면)\s*$")


def visit_note(text: str) -> str | None:
    """변·소변이 진료가 필요한 신호면 답 뒤에 붙일 한 줄, 아니면 None."""
    for p in _STOOL_PATTERNS:
        for m in re.finditer(p, text):
            if not _DENIED.search(text[m.end() :]) and not _IF_BEFORE.search(text[: m.start()]):
                return STOOL_NOTE
    for p in _URINE_PATTERNS:
        for m in re.finditer(p, text):
            if not _about_other(m["gap"]):
                return URINE_NOTE
    return None


# ---- answer_chat에 붙이기
# 진료가 필요한 신호에 "괜찮아요"라고 한 LLM 답은 버리고 진료 안내로 바꾼다
_REASSURANCE = re.compile(
    r"괜찮(?:아요|습니다|을\s*거|을\s*것)|걱정\s*(?:하지|마|안\s*하)|안심|문제\s*없|지켜봐도\s*돼"
)


def with_visit_notes(answer: Callable[..., dict[str, Any]]) -> Callable[..., dict[str, Any]]:
    """answer_chat을 감싸 진료 안내를 보장한다. 숨·경련 같은 더 급한 정해진 안내가 있으면 그것을 먼저 쓴다.

    바꾸는 것은 LLM 답뿐이라, 서버가 붙이는 다른 안내(과다복용의 약봉투, 용량 변경의 상담 문구)는 그대로 남는다 (#251 리뷰)."""

    @wraps(answer)
    def wrapped(
        guide_content: dict[str, Any],
        prescription: dict[str, Any],
        question: str,
        history: list[ChatTurn] | None = None,
        call_llm: Any = None,
        current_child: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> dict[str, Any]:
        args = (guide_content, prescription, question, history)
        last_bot = next((t.text for t in reversed(history or []) if t.role == "assistant"), "")

        if is_young_infant_fever(question, (current_child or {}).get("months_today")):
            fixed = YOUNG_INFANT_FEVER_REMINDER if YOUNG_INFANT_FEVER_REPLY in last_bot else YOUNG_INFANT_FEVER_REPLY

            def fixed_answer(system: list[str], messages: list[dict[str, Any]]) -> dict[str, Any]:
                return {
                    "answer": fixed,
                    "category": "emergency",
                    "danger_signs": ["infant_fever"],
                }  # LLM을 부르지 않는다

            return answer(*args, fixed_answer, current_child, **{**kwargs, "passages": None})

        note = visit_note(question)
        if not note:
            return answer(*args, call_llm, current_child, **kwargs)

        def without_reassurance(system: list[str], messages: list[dict[str, Any]]) -> dict[str, Any]:
            from app.services.chat import bot  # bot이 이 파일을 쓰므로 부를 때 불러온다

            out = (call_llm or bot.default_call_llm)(system, messages)
            if _REASSURANCE.search(str(out.get("answer", ""))):
                return {**out, "answer": note, "quote_ids": []}
            return out

        try:
            result = answer(*args, without_reassurance, current_child, **kwargs)
        except ValueError:  # LLM 실패 (LLMCallError 포함)
            return {"reply": f"{LLM_FAILED_PREFIX} {note}", "category": "emergency", "needs_professional": True}
        reply = result["reply"]
        told = note in reply or note in last_bot or (result["category"] == "emergency" and "응급실" in reply)
        return {**result, "reply": reply if told else f"{reply}\n\n{note}", "needs_professional": True}

    return wrapped
