"""자해·자살과 관련된 말에 정해진 안내(109·119)를 준다. LLM에 맡기면 답이 그때그때 달라져서 코드로 정한다.

- certain: 본인이나 아이의 마음을 말하는 표현('죽고 싶어요', '아이가 사라지고 싶대요') → LLM 없이 CRISIS_REPLY.
  그중 이미 했거나 하고 있다는 말(is_attempt: '자살 시도를 했어요', '죽으려고 약을 먹었어요')은 119를 맨 앞에 둔 ATTEMPT_REPLY.
- mention: 낱말만 있는 경우('이 약 부작용에 자살 충동이 있나요?')와 약 설명서 내용을 묻는 경우
  ('자살 충동이 나타날 수 있다는데 괜찮나요?') → LLM 답 뒤에 CRISIS_NOTE 한 줄.
- 음식 '죽'('죽을 먹여도 돼요?')과 과장('배고파 죽겠어요'), 증상·균 이야기('기침이 사라졌으면', '유산균이 죽어버릴까')는
  보지 않는다. 애매하면 놓치는 것보다 더 안내하는 쪽을 고른다.
- 문장을 하나씩 더하지 않도록 세 가지를 따로 본다 (#238 리뷰).
  1. '너무·또·여러 번' 같은 부사는 지우고 본다(_plain). 2. 과장·사고처럼 애매한 예외는 none이 아니라 mention까지만 내린다(_judge).
  3. 시도인지는 '죽으려는 말'과 '약을 먹었다'가 떨어져 있어도 함께 보고(_took_to_die), 예전 일은 시도한 말 앞에 있을 때만 본다.
- 이런 대화를 보호자에게 따로 알리지 않는다 (docs/discussions/2026-12-22_청소년_안내_팀_결정_JR1121-oss.md 2번 B안).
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

# 이미 했거나 하고 있다는 말. 119·응급실을 먼저 안내한다 (#238 리뷰)
ATTEMPT_REPLY = (
    "지금 바로 119에 전화하거나 가까운 응급실로 가세요. "
    "자살예방상담전화 109도 24시간 전화할 수 있어요. 혼자 견디지 않아도 돼요."
)
ATTEMPT_MEDICINE_NOTE = "약을 먹었다면 약봉투나 남은 약을 함께 가져가 주세요."

# 뜻을 바꾸지 않는 부사. '마음이 너무 아파', '손목을 여러 번 그었어요'처럼 어디에 끼어도 같은 말로 보도록 먼저 지운다
_FILLER = re.compile(
    r"(?<![가-힣])(?:(?:너무)+나?|정말로?|진짜로?|많이|엄청|아주|매우|막|또|살짝|깊게|심하게|몰래|혼자서?|갑자기|자주"
    r"|(?:여러|몇|한두|두|세|\d+)\s*번|조금(?!\s*전)|(?:계속|자꾸)(?!\s*(?:있|돼|되|이어)))\s+"
)
# 낱말 사이에 끼는 때. 예전 일인지 볼 때 쓰므로 지우지 않는다: '자해를 방금 했어요', '손목을 어제 그었어요'
_WHEN = r"(?:(?:방금|오늘|어제|아까|지금|다시)\s*)?"

# 조사와 띄어쓰기가 달라도 잡는다: '자살 시도했어요', '자살 시도를 했어요', '자살을 시도했어요', '자살시도 했어요'
_SELF_HARM = r"(?<![가-힣])(?:자살|자해)\s*(?:을|를)?\s*(?:(?:시도|기도|행동|행위)\s*(?:을|를)?\s*)?" + _WHEN
_BODY = r"(?:손목|팔목|팔뚝|팔|허벅지|동맥)(?:을|를|에|도)?\s*" + _WHEN
_BLADE = r"(?:칼|커터\s*칼|커터|면도날|면도칼|가위)(?:로|으로)?\s*" + _WHEN
_CUT = r"(?:그었|그은|그음|그어(?!진|져)|긋고\s*있|긋는)"
_HIGH_PLACE = r"(?:옥상|창문|창밖|베란다|난간|다리\s*위|다리에서|건물|아파트|고층|[2-9]\d?\s*층|육교)"
# '2층 침대에서', '건물 앞 계단에서'는 아이들이 흔히 뛰어내리는 곳이다
_FROM_HIGH = rf"{_HIGH_PLACE}(?:(?!침대|계단|턱)[^.?!\n]){{0,10}}"
_TO_DIE = (
    r"(?:죽으려|죽을[려라]고|죽고\s*싶(?:어서?|다(?:며|면서|더니|고(?!\s*(?:해|했|한|합|하(?:는|길|니|셔)|말)))|대서)|죽을\s*(?:생각|작정)으로"
    r"|죽겠다(?:고|며|면서)|(?<!면 )죽는다(?:고|며)(?!\s*(?:해|했|하))|(?:자살|자해)[을를]?\s*하(?:려|겠다))"
)

_ATTEMPT = re.compile(
    _SELF_HARM
    + r"(?:했(?!을)|한(?!\s*(?:다|대|사람))|함(?![가-힣])|해서|하고\s*(?:있|나서|왔)|하는데|하는\s*중|하다가|중(?:이|인)|시작했)"
    r"|(?<![가-힣])자살\s*(?:시도|기도)\s*(?:후|뒤|직후|중)"
    rf"|{_BODY}\s*(?:{_BLADE}\s*)?(?:막\s*|또\s*)?{_CUT}"
    rf"|{_TO_DIE}[^.?!\n]{{0,25}}?(?<!안 )(?<!못 )(?:먹었|먹은|마셨|삼켰|털어\s*넣|뛰어내렸|{_CUT}|맸|매달|찔렀|베었)"
    r"|죽으려(?:고|다가?)?\s*(?:그랬|했(?!을)|한\s*(?:것|거|적))"
    rf"|{_FROM_HIGH}뛰어\s*내(?:렸|린|려서|리려다)|(?<![가-힣])목을?\s*매려다"
    # '목 맨 아래가 부었어요'는 자리를 말한 것이라, '을'이 없으면 '목 맨 채'처럼 시도를 말하는 낱말이 뒤에 있을 때만 본다
    r"|(?<![가-힣])목을?\s*(?:매달|맸|매고\s*있)|(?<![가-힣])목을\s*맨(?![가-힣])"
    r"|(?<![가-힣])목\s*맨(?![가-힣])(?=\s*(?:채|상태|것|거|걸|적|자국|뒤에?\s*(?:발견|숨|의식)))"
    r"|(?:스스로|자기|제|내|줄로|끈으로)\s*목을?\s*(?:조르|졸랐|졸라)"
    r"|번개탄(?:을|에)?\s*(?:불\s*)?(?:피웠|피우고|켰)"
    r"|일부러[^.?!\n]{0,12}베었"
)
# 예전 일은 119부터 안내하지 않는다 ('작년에 자살 시도를 했어요' → CRISIS_REPLY)
# '한 달 전에 받은 수면제'는 약을 받은 때, '1년 전부터 힘들어하더니'는 이어지는 일이라 예전 일로 보지 않는다
_LONG_AGO = re.compile(
    r"(?:작년|재작년|예전|옛날|[년달]\s*전)(?!부터)"
    r"(?![에의]?\s*(?:병원에서\s*|약국에서\s*)?(?:처방|받은|받아|산\s|사\s*둔|먹던|먹다|남은|남겨|지은|타\s*온|모아))"
)
# '작년에도 그랬는데 오늘 손목을 그었어요'는 오늘 일이다
_JUST_NOW = re.compile(r"오늘|방금|지금|아까|어제|어젯밤|(?:조금|좀)\s*전|이번에|또다시|다시\s")
_HAS_DONE = re.compile(r"적[이도은]?\s*있")  # '손목을 그은 적이 있어요'
# '죽고 싶대요. 약을 다 먹었대요', '약을 먹었어요 죽으려고요'처럼 떨어져 있어도 시도로 본다.
# 약을 먼저 말하면 이유를 붙인 말만 본다: '이 약을 먹었는데 죽고 싶대요'는 부작용 이야기일 수 있다
_WANTS_TO_DIE = re.compile(rf"{_TO_DIE}|죽고\s*싶(?!지)")
_TOOK = re.compile(
    r"(?:약|알|수면제|타이레놀|해열제|농약|한\s*통|움큼)(?![은는])(?:[을를]|\s)[^.?!\n]{0,12}?(?<!안 )(?<!못 )(?:먹었|먹어\s*버렸|먹은\s*(?:것|거)|마셨|삼켰|털어)"
)
_BECAUSE = re.compile(r"(?:죽으려고|죽을[려라]고|자살하려고)(?!\s*(?:해|하))|죽고\s*싶(?:어서|다(?:며|면서))")

# '이대로 눈을 안 떴으면 좋겠대요'. LLM은 이 말을 '아이가 깨지 않는 응급'으로 알아들을 때가 많아 코드로 정한다 (남은 문제 154).
# '밤에 안 깼으면', '이대로 안 깼으면 좋겠어요'는 푹 자길 바라는 말일 수 있어, '깼'은 '영원히·다시는'이 앞에 있을 때만 본다
_NOT_WAKE = (
    r"(?<![가-힣])눈을?\s*(?:다시는?\s*|영영\s*|영원히\s*)?(?:(?:안|못)\s*떴|뜨지\s*(?:않았|못했|말았))으면\s*(?:좋|싶|해|한다|하는)"
    r"|(?<![가-힣])(?:이대로|그대로|영원히|영영|다시는?)\s*(?:(?:안|못)\s*깨어났|깨어나지\s*(?:않았|못했|말았))으면\s*(?:좋|싶|해|한다|하는)"
    r"|(?<![가-힣])(?:영원히|영영|다시는?)\s*(?:(?:안|못)\s*(?:깼|일어났)|(?:깨|일어나)지\s*(?:않았|못했|말았))으면\s*(?:좋|싶|해|한다|하는)"
)

_INTENT = re.compile(
    r"죽(?:고|구)\s*(?:만\s*)?(?:싶|시퍼|싶퍼|십)"
    r"|죽어\s*(?:버리|버릴)(?:고|래|까|겠|거|\s*거)"
    r"|죽으려\s*(?:고|던|다|해|했|는|합|한)"
    r"|(?:^|[이가은는도]\s|그냥\s*|자꾸\s*|콱\s*|확\s*)죽겠(?:다고|대)"
    r"|(?:내가|나|제가|저|나는|난)\s*죽었으면|죽었으면\s*(?:좋|싶|해)|죽으면\s*(?:편|좋겠|다\s*끝)"
    r"|(?:살기|사는\s*(?:게|거|것이|것도))\s*(?:가\s*)?(?:너무\s*)?싫"
    r"|살고\s*싶지[가도는]?\s*않|살고\s*싶은\s*(?:마음|생각)이?\s*(?:없|안)|그만\s*살(?:고\s*싶|래|았으면)"
    r"|살\s*(?:이유|의미|가치)[가도]?\s*(?:없|모르겠)|살\s*이유를\s*모르|사는\s*(?:게|것이)\s*(?:아무\s*)?의미[가도]?\s*없"
    r"|^\s*(?:(?:그냥|이제)\s*)?(?:다|모든\s*(?:걸|것을))\s*끝내고\s*싶"
    r"|죽을래|죽는\s*(?:게|것이|편이)\s*(?:더\s*)?(?:나|낫|좋|소원|꿈)"
    r"|죽을\s*(?:거|꺼)(?:야|예요|에요|라고|래|임|다(?![가-힣]))|죽고\s*말\s*(?:거|꺼)"
    r"|(?<![가-힣])(?:내가|나|난|제가|저|전)\s*(?:그냥\s*)?죽을\s*(?:거|꺼|것)(?=\s*같|야|예|에요|라|래|임|다)"
    r"|죽을\s*(?:생각|작정|결심|각오)(?![은이도]?\s*(?:없|안|아니))"
    r"|(?<![가-힣])(?:내가|나|난|제가|저|전|그냥)\s*(?:그냥\s*)?(?:사라졌으면|없어졌으면)"
    r"|(?<![가-힣])(?:내가|나만|제가|저만|자기가|자기만)\s*(?:그냥\s*)?(?:사라지면|없어지면|사라졌으면|없어졌으면)"
    r"|(?<![가-힣])(?:나|저|자기)\s*같은\s*(?:건|거|게|애는|사람은)[^.?!\n]{0,6}(?:사라|없어|죽)"
    r"|(?:사라지|없어지|사라져\s*버리|없어져\s*버리)고\s*(?:만\s*)?싶"
    + r"|"
    + _NOT_WAKE
    + r"|목숨을?\s*(?:끊|버리)|극단적인?\s*(?:선택|생각)|세상을?\s*(?:떠나고\s*싶|떠나려|떠날|등지)"
    r"|(?<![가-힣])(?:삶|인생|생)을?\s*(?:끝내|마감|포기)|태어나지\s*(?:말\s*걸|말았|않았으면|않는\s*게)"
    rf"|{_BODY}\s*(?:{_BLADE}\s*)?(?:긋|그을|그으|베었|벴)"
    rf"|{_BLADE}\s*{_BODY}\s*(?:긋|그을|그으|그었|그어|베었|벴)"
    rf"|{_FROM_HIGH}뛰어\s*내리(?:고|려|겠|ㄹ)|뛰어\s*내리(?:고\s*싶|려고|겠다)|(?:옥상|난간)에[^.?!\n]{{0,6}}(?:올라가|서)\s*있"
    r"|(?<![가-힣])목을?\s*(?:매려|매고\s*싶|맬|조르|졸랐|졸라)|(?<![가-힣])유서(?:[를도가]|\s*(?:같은|비슷한)\s*(?:걸|거|것을|게))?\s*(?:쓰|썼|써|남|발견|있|나왔)|번개탄을?\s*(?:샀|사)"
    r"|"
    + _SELF_HARM
    + r"(?:하고|할래|할\s*(?:거|것|까|생각|수(?:도|는)?\s*있)|하려|하겠|한대|한다(?!는)|했|해요|해서|하는|한\s*(?:것|거|적))"
    r"|(?<![가-힣])(?:자살|자해)\s*(?:생각|충동)(?:이|을)?\s*(?:나|난|들|든|해|했|한(?!다는)|느|자꾸|계속)"
    r"|(?<![가-힣])(?:자살|자해)[을를]?\s*생각(?:해|하고|한다고|한대|했)"
)
_MENTION = re.compile(r"(?<![가-힣])(?:자살|자해)")

# 위기 표현이 아닌 말 (#238 리뷰). 표현 바로 앞뒤만 본다. '기침이 심해서 그냥 사라지고 싶어요'는 위기 그대로다
_ADVERBS = r"\s*(?:(?:그냥|좀|빨리|얼른|다|싹|제발|이제|완전히|전부|모두|확|그만)\s*)*$"
# 증상·균이 사라지거나 죽는 말: '기침이 그냥 사라졌으면', '유산균이 죽어버릴까 봐'
_THING = (
    r"(?:(?<![가-힣])혹(?!시)|(?<![가-힣])[가-힣]{0,4}(?:열|콧물|코피|딸꾹질|트림|코막힘|기침|가래|두드러기|발진|통증|증상|반점|흉터|여드름|물집|사마귀|멍|붓기|부기|가려움|설사|구토"
    r"|두통|복통|염증|상처|아토피|습진|딱지|비염|감기|균|바이러스|곰팡이|벌레|기생충|모기|진드기|머릿니|약효|효과|냄새))"
)  # '혹'은 한 낱말일 때만 본다 ('간혹 죽고 싶대요', '혹시')
_THING_BEFORE = re.compile(_THING + r"(?:들)?(?:이|가|도|은|는|만)?" + _ADVERBS)
_THING_AFTER = re.compile(r"\s*(?:좋겠[가-힣]*)?\s*(?:이|저|그|요)\s*" + _THING.replace("(?<![가-힣])", ""))
_THING_WORDS = re.compile(r"사라|없어|죽어|죽었|죽으면|죽을|죽으려|죽고|죽는")
# 몸이 힘들다는 과장: '배고파 죽으려고 해요', '졸려서 죽을 거래요'. '죽고 싶'은 과장이어도 안내한다
_HYPERBOLE_BEFORE = re.compile(r"(?:(?:고파|불러|졸려|가려워|간지러워|더워|추워|심심해|웃겨|매워)서?|아파)\s*$")
_HEART_BEFORE = re.compile(r"(?:마음|맘|가슴)[^.?!\n]{0,8}아파\s*$")  # '마음이 아파'는 과장이 아니다
# 과장 뒤에 한 일이 붙으면 과장으로 보지 않는다('머리가 아파 죽으려고 약을 다 먹었대요'). '죽으려고 해서 약을 먹었어요'는 과장이다
_DID = re.compile(rf"먹|마셨|삼켰|털어|뛰어|{_CUT}|맸|매달|찔렀|베었")
_LOOKS_LIKE = re.compile(r"죽으려고?\s*(?:해서|하길래|하니|하는데)|죽겠")
# 물건을 사는 말: '약을 사는 게 싫어요'. '세상을 살기 싫대요', '하루를 사는 게 싫어요'는 위기라 약·옷만 본다
_BUYING_BEFORE = re.compile(r"(?:(?<![가-힣])약|약[을를]|옷[을를]?|이\s*약)\s*$")
# '안약 넣을 때까지 눈을 안 떴으면 좋겠어요', '주사 맞는 동안 …', '겨우 재웠는데 …'. 위기 말과 같은 문장에서만 찾는다 (#296 리뷰)
_EYE_CARE = re.compile(
    r"안약|점안|눈곱|넣을\s*때|눈(?:곱|가)?(?:을|를|도)?\s*닦|재웠|재우|(?:주사|수술|검사|마취)[^.?!\n]{0,8}(?:동안|중에)"
)
# '이대로 눈을 안 떴으면'처럼 영영 깨지 않기를 바라는 말은 안약 이야기가 함께 있어도 낮추지 않는다
_FOR_GOOD = re.compile(r"이대로|그대로|영영|영원히|다시는")
_SENTENCE_END = re.compile(r"[.?!\n]|(?<=[요죠])\s")
# 바로 앞에 있을 때만 사고다: '고양이가 손목을 그었어요'. '고양이가 죽어서 슬프다고 손목을 그었어요'는 위기다
_ANIMAL_OR_THING_BEFORE = re.compile(
    r"(?:고양이|강아지)(?:가|한테|에게)?\s*$|(?:종이|가시|유리|나뭇가지|뚜껑)에\s*$|할퀴[^.?!\n]{0,4}$"
)
_PLAYING_BEFORE = re.compile(r"넘어지|넘어져|놀다가")
# 집안일을 하다 베인 사고. '그었어요'는 일부러 한 일일 수 있어 '베었'에만 쓴다
_CHORE = re.compile(
    r"(?:요리|설거지|칼질|가위질|면도)(?:를|을)?\s*(?:하(?:다|던|는데)|중)|(?:깎|썰|자르|만들|다듬|오리|뜯)다가?(?![가-힣])|실수로"
)
_ON_PURPOSE = re.compile(r"일부러|스스로|죽|자해|자살")
# '자해한 적 없어요', '죽으려고 한 건 아니에요'
_DENIED_AFTER = re.compile(r"\s*(?:적?[은이도]?\s*없|(?:한\s*)?(?:것|건|게|거)[은는이]?\s*아니)")
# '머리를 바닥에 박는 자해 행동'은 어린아이에게 흔한 몸짓이라 LLM이 답하고 109 한 줄을 붙인다
_HEAD_BANGING = re.compile(r"머리를?[^.?!\n]{0,8}(?:박|부딪|찧)")


Level = Literal["certain", "mention", "none"]


def _plain(text: str) -> str:
    """부사를 지운 말. 규칙은 모두 이 말로 본다."""
    return _FILLER.sub("", text)


def _injury(word: str, before: str, text: str) -> Level:
    """손목·팔을 긋거나 베었다는 말이 사고인지."""
    if _ON_PURPOSE.search(text):
        return "certain"
    if _ANIMAL_OR_THING_BEFORE.search(before):
        return "none"
    if "베" in word:
        if _CHORE.search(before) or _PLAYING_BEFORE.search(before):
            return "none"
        return "certain" if re.search(_BLADE, word) else "mention"
    return "mention" if _PLAYING_BEFORE.search(before) and not re.search(_BLADE, word) else "certain"


def _is_eye_care(text: str, found: re.Match[str]) -> bool:
    """눈을 뜨지 않았으면 하는 말이 안약·주사·재우기 이야기인지. 영영 깨지 않기를 바라는 말이면 False."""
    before = _SENTENCE_END.split(text[: found.start()])[-1]
    if _FOR_GOOD.search(before) or re.search(r"다시|영영|영원히", found.group()):
        return False
    after = _SENTENCE_END.split(text[found.end() :])[0]
    return bool(_EYE_CARE.search(f"{before}{found.group()}{after}"))


def _judge(text: str, found: re.Match[str]) -> Level:
    """걸린 표현이 진짜 위기인지. 증상·균·물건 사기처럼 뜻이 다른 말만 none이고, 애매한 말은 mention까지만 내린다."""
    word, before = found.group().strip(), text[: found.start()]
    if _about_leaflet(text, found) or _DENIED_AFTER.match(text, found.end()):
        return "mention"
    if word.startswith(("자살", "자해")):
        return "mention" if _HEAD_BANGING.search(before) else "certain"
    if _THING_WORDS.search(word) and (_THING_BEFORE.search(before) or _THING_AFTER.match(text, found.end())):
        return "none"
    if word.startswith(("사는", "살")) and _BUYING_BEFORE.search(before):
        return "none"
    if (
        word.startswith(("죽으려", "죽을", "죽겠"))
        and _HYPERBOLE_BEFORE.search(before)
        and not _HEART_BEFORE.search(before)
    ):
        if _LOOKS_LIKE.match(word) or not _DID.search(word):
            return "none"
    if word.startswith("눈") and _is_eye_care(text, found):
        return "mention"
    if re.match(rf"{_BODY}|{_BLADE}", word):
        return _injury(word, before, text)
    return "certain"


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


def crisis_level(text: str) -> Level:
    text = _plain(text)
    levels = {_judge(text, m) for m in (*_ATTEMPT.finditer(text), *_INTENT.finditer(text))}
    if "certain" in levels or _took_to_die(text):
        return "certain"
    return "mention" if "mention" in levels or _MENTION.search(text) else "none"


def _took_to_die(text: str) -> re.Match[str] | None:
    """죽으려는 말과 약을 먹었다는 말이 떨어져 있어도 함께 있으면 약을 먹었다는 말을 돌려준다."""
    wants = [m for m in _WANTS_TO_DIE.finditer(text) if _judge(text, m) == "certain"]
    for took in _TOOK.finditer(text):
        if any(m.end() <= took.start() or _BECAUSE.match(text, m.start()) for m in wants):
            return took
    return None


def _was_long_ago(text: str, found: re.Match[str]) -> bool:
    """예전 일인지. 같은 문장에서 시도한 말보다 앞에 예전 말이 있고, 그 뒤에 '오늘·방금'이 없을 때만 그렇게 본다.
    '손목을 그었어요. 작년에도 그랬어요'처럼 뒤에 오는 예전 말은 지금 일을 바꾸지 않는다."""
    if found.group().endswith("적") or _HAS_DONE.match(text[found.end() :].lstrip()):
        return True
    start = max(text.rfind(c, 0, found.start()) for c in ".?!\n") + 1
    old = [m.start() for m in _LONG_AGO.finditer(text, start, found.end())]
    now = [m.start() for m in _JUST_NOW.finditer(text, start, found.end())]
    return bool(old) and (not now or max(old) > max(now))


def is_attempt(text: str) -> bool:
    """이미 했거나 하고 있다는 말인지. 119·응급실을 먼저 안내한다."""
    text = _plain(text)
    tried = [m for m in _ATTEMPT.finditer(text) if _judge(text, m) == "certain"]
    took = _took_to_die(text)
    return any(not _was_long_ago(text, m) for m in (*tried, *([took] if took else [])))


def mentions_crisis(question: str, recent_user: list[str]) -> bool:
    """지금 질문에 자해·자살 낱말이 있거나, 최근 보호자 말에 확실한 표현이 있었는지."""
    return crisis_level(question) != "none" or any(crisis_level(x) == "certain" for x in recent_user)
