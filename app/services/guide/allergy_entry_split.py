"""보호자가 '우유랑 계란'처럼 이음말로 이어 적은 알레르기를 하나씩 나눈다 (generator.allergy_list가 쓴다).

나누지 않으면 한 입력 안에서 앱이 아는 알레르기('계란') 하나만 맞아도 전체를 확인한 것으로 봐서,
'우유'의 '앱이 확인하지 못한 알레르기예요' 안내가 빠진다. '사과'·'견과'·'고양이'·'파랑'처럼 이음말로 끝나는 낱말은
나누지 않고, 증상('두드러기와 발진')을 이은 말도 나누지 않는다. 애매하면 나누지 않고 입력을 그대로 둔다.

띄어쓰기로만 이은 '우유 계란'은 이웃한 두 낱말이 모두 아는 알레르기 이름과 똑같을 때만 나눈다. '고양이 털'·'계란 흰자'처럼
한쪽이라도 모르는 말이면 한 이름일 수 있어 그대로 두고, 입력 화면이 보호자에게 두 가지인지 묻는다(children.jsx).
음식 이름은 「식품 등의 표시·광고에 관한 법률 시행규칙」 별표 2의 알레르기 유발물질을 모두 담는다.
"""

from __future__ import annotations

import re
from collections.abc import Callable

# 붙여 쓴 '우유랑계란'·'우유와계란'은 뒤가 이 낱말로 시작할 때만 나눈다 ('사과일'·'키위와인'을 쪼개지 않게)
KNOWN_ALLERGENS = (
    "계란", "달걀", "난백", "우유", "유제품", "땅콩", "견과", "호두", "잣", "아몬드", "대두", "콩", "두유", "메밀", "밀가루",
    "새우", "조개", "오징어", "고등어", "생선", "갑각류", "돼지고기", "소고기", "쇠고기", "닭고기", "복숭아", "토마토", "사과",
    "키위", "참깨", "꽃가루", "집먼지", "진드기", "고양이", "강아지", "세파", "세팔로스포린", "페니실린", "아목시실린",
    "알류", "난류", "전복", "홍합", "아황산",
    "아스피린", "이부프로펜", "부루펜", "타이레놀", "아세트아미노펜", "설파", "소염진통제", "항생제",
)  # fmt: skip
# 한 글자라도 알레르기 이름인 말. 다른 한 글자 앞에서는 나누지 않는다 ('심하고'·'파랑'·'한과')
ONE_LETTER = frozenset("콩밀게굴잣깨팥귤감배개")
# '이'까지가 낱말인 말: '고양이랑'은 '고양+이랑'이 아니라 '고양이+랑'
ENDS_WITH_I = ("고양이", "곰팡이", "송이", "냉이", "우렁이", "달팽이", "팽이", "원숭이", "지렁이")
# 이음말로 끝나지만 한 낱말인 말. '파랑'은 '세파랑'·'대파랑'의 끝 글자와 같아 낱말 전체가 같을 때만 본다
NOT_JOINED = re.compile(r".*(?:견과|한과|약과|청과|핵과|건과|치와와)|노랑|파랑|호랑|사랑")
# 음식·약 이름이 아니라 증상·동작을 이은 말 ('두드러기와 발진', '가려워하고')
REACTION = re.compile(
    r"두드러기|발진|구토|설사|가려|가렵|기침|호흡|복통|부종|붓|부어|쇼크|쇽|아나필락시스|콧물|재채기|발열|과민|알레르기|알러지"
    r"|답답|예민|민감|심|주의|조심|피하|확인|복용|섭취|투여|사용|접종"
)
# 뒤가 새 이름이 아니라 앞말을 꾸미는 말 ('우유와 비슷한 음식', '콩과 식물')
NOT_NEW_NAME = re.compile(r"(?:관련|비슷|유사|같은|같이|함께|동일|닿|접촉|식물|나무)")
# 이 말 뒤는 반응 이야기라 아는 알레르기 이름만 나눈다 ('계란 먹으면 얼굴과 목이 빨개져요', #245 리뷰)
# '먹었는데'·'마셨더니'·'먹었을 때'·'먹인 뒤'처럼 지난 일로 적은 말도 본다
AFTER_EATING = re.compile(
    r"[가-힣]*(?:먹|마시|마신|마셨|맞|바르|발라|발랐|닿)(?:[가-힣]*(?:면|고|니|서|자|후|뒤|때|데|을)|은|는)$|[가-힣]*(?:마신|먹인|바른)$"
)
# 띄어 쓴 한 이름. 약 계열 이름은 앞뒤 약 이름을 꾸미는 말이기도 하다 ('페니실린 항생제')
ONE_NAME_PAIRS = frozenset({("집먼지", "진드기")})
CLASS_NAMES = frozenset({"항생제", "소염진통제"})
DRUG_NAMES = frozenset(
    {
        "세파",
        "세팔로스포린",
        "페니실린",
        "아목시실린",
        "아스피린",
        "이부프로펜",
        "부루펜",
        "타이레놀",
        "아세트아미노펜",
        "설파",
    }
)
# 알레르기가 없다는 말만 적은 글 ('없어요', '약 알레르기 없음'). 글 전체가 이 꼴일 때만 뺀다. '페니실린 알레르기 없음'처럼 이름이 있으면
# 빼지 않는다: '계란 말고는 없어요'·'페니실린 먹으면 안 괜찮아요'를 잘못 빼면 경고가 사라진다. 그런 글은 화면이 보호자에게 묻는다.
# 화면(frontend/src/data/allergyEntry.js)의 NO_ALLERGY와 같은 규칙이다.
NO_ALLERGY = re.compile(
    r"(?:(?:아직|현재|지금|딱히|특별히|따로|전혀|특별한)(?:은|는|까지)?\s*)*"
    r"(?:(?:(?:약물?|음식|식품)\s*)?(?:알레르기|알러지)|특이\s*사항|해당\s*사항|해당)?(?:은|는|이|가|도)?\s*"
    r"(?:(?:전혀|딱히|따로|아직|다)\s*)?"
    r"(?:없음|없어요?|없습니다|없다|없네요|없대요|괜찮음|괜찮아요?|괜찮습니다)\s*[.!~]*|-+"
)
JOIN_WORDS = frozenset({"이랑", "랑", "하고", "와", "과", "및", "그리고"})
_GLUED = re.compile(rf"([가-힣]{{2,}}?)(?:이랑|랑|하고|와|과|및)(?=(?:{'|'.join(KNOWN_ALLERGENS)}))")


def says_no_allergy(text: str) -> bool:
    """'없어요'·'알레르기 없음'처럼 알레르기가 없다는 말뿐인 글인가. 이름이 하나라도 있으면 False."""
    return bool(NO_ALLERGY.fullmatch(text.strip()))


def _ends_in_consonant(word: str) -> bool:
    return "가" <= word[-1] <= "힣" and (ord(word[-1]) - 0xAC00) % 28 != 0


def _stem(token: str) -> str | None:
    """'우유랑' → '우유'. 이음말로 끝나지 않거나 그 자체가 한 낱말이면 None."""
    if NOT_JOINED.fullmatch(token):
        return None
    if token.endswith("이랑"):
        stem = (
            token[:-1] if token[:-1].endswith(ENDS_WITH_I) or not _ends_in_consonant("가" + token[:-2]) else token[:-2]
        )
        # '우유이랑'처럼 받침 없는 말에 '이랑'을 붙인 표기
        stem = token[:-2] if token[:-2].endswith(KNOWN_ALLERGENS) else stem
    elif token.endswith("하고"):
        stem = token[:-2]
    elif token.endswith(("랑", "와")):
        stem = token[:-1]
    elif token.endswith("과") and (_ends_in_consonant("가" + token[:-1]) or token[:-1].endswith(KNOWN_ALLERGENS)):
        stem = token[:-1]  # '과'는 받침 뒤에만 온다: '사과'·'모과'의 '과'는 이음말이 아니다
    else:
        return None
    return stem if len(stem) >= 2 or stem in ONE_LETTER else None


def _known_name(token: str) -> bool:
    """'계란'·'게'·'조개류'처럼 낱말 전체가 아는 알레르기 이름인가."""
    return any(t in KNOWN_ALLERGENS or t in ONE_LETTER for t in (token, token.removesuffix("류")))


def _two_names(token: str, following: str) -> bool:
    """띄어 쓴 이웃 낱말이 서로 다른 알레르기 이름인가. '계란이랑'은 '계란'으로 본다."""
    following = _stem(following) or following
    pair = {token, following}
    if (token, following) in ONE_NAME_PAIRS or (pair & CLASS_NAMES and pair & DRUG_NAMES):
        return False
    return _known_name(token) and _known_name(following)


def _split_glued(piece: str) -> str:
    def cut(m: re.Match[str]) -> str:
        stem = m.group(1)
        return m.group(0) if REACTION.search(stem) or NOT_JOINED.fullmatch(m.group(0)) else f"{stem}, "

    return _GLUED.sub(cut, piece)


def split_joined(piece: str) -> list[str]:
    """알레르기 입력 하나 → 이음말로 나눈 입력들. 나눌 곳이 없으면 그대로 하나."""
    out: list[str] = []
    for part in _split_glued(piece).split(","):
        tokens = part.split()
        buf: list[str] = []
        ate = False
        for i, token in enumerate(tokens):
            following = tokens[i + 1] if i + 1 < len(tokens) else ""
            alone = token in JOIN_WORDS
            stem = (buf[-1] if buf else "") if alone else _stem(token)
            ate = ate or bool(AFTER_EATING.match(token))
            if not ate and _two_names(token, following):
                out.append(" ".join([*buf, token]))
                buf = []
            elif ate and stem and not stem.endswith(KNOWN_ALLERGENS):
                buf.append(token)
            elif not (stem and following) or REACTION.search(stem) or REACTION.match(following):
                buf.append(token)
            elif NOT_NEW_NAME.match(following):
                buf.append(token)
            else:
                out.append(" ".join(buf if alone else [*buf, stem]))
                buf = []
        if buf:
            out.append(" ".join(buf))
    # 나누지 않았으면 띄어쓰기까지 입력 그대로 둔다
    return out if len(out) > 1 else [piece]


# 앞뒤 이름을 꾸미는 말. 이 말만 남으면 다른 알레르기가 아니다 ('계란 흰자', '고양이 털', '어린이 타이레놀 시럽')
_PART_OF_NAME = re.compile(
    r"(?:생|익힌|삶은|날|구운)?(?:흰자|노른자|난백|난황|완숙|반숙|단백질?|단백|털|비듬|껍질|껍데기|가루|기름|국물|알맹이|전체|종류|성분|계열|계통"
    r"|제품|식품|음식|음식물|간식|과자|요리|색소|첨가물|첨가제|약|약물|약품|항생제|소염진통제|진통제|해열제|해열진통제|감기약|시럽|현탁액|건조시럽"
    r"|정|알약|가루약|캡슐|좌약|연고|크림|주사|주사제|백신|어린이|유아|소아|아기|아이|우리|의심|약간|조금|경미|경증|중증|심각|진단|검사|양성|수치"
    r"|단계|있음|강함|약함|특히|주로|모두|전부|각종|일부|불내성|불내증|과민증|결핍증|흡수장애|뇨증)"
)
# 이름이 아니라 풀어 쓴 말의 끝 ('들어간', '했어요', '이후로'). 이런 말이 하나라도 있으면 문장으로 보고 나누어 묻지 않는다
_SENTENCE_WORD = re.compile(
    r".*(?:[요다죠함됨음임]|[은는을를에로면며]|에서|(?:하|되|있|나|먹|이)고|[간한된인던든진]|없|않|아니|괜찮|했|었|였|때|후|뒤)$"
)


def unknown_names(entry: str, is_checked: Callable[[str], bool]) -> list[str]:
    """띄어 쓴 이름들 중 앱이 모르는 이름 ('망고 계란' → ['망고']). 문장이거나 한 이름이면 [] (애매하면 묻지 않는다).

    아는 이름이 낱말 하나로 따로 있어야 본다: '과당 불내성'처럼 합쳐야 뜻이 되는 입력은 한 이름이다.
    """
    tokens = entry.split()
    if len(tokens) < 2 or not any(is_checked(t) for t in tokens):
        return []
    rest = [t for t in tokens if not is_checked(t) and t not in JOIN_WORDS]
    if any(REACTION.search(t) and not re.fullmatch(r"(?:알레르기|알러지)\S{0,2}", t) for t in rest):
        return []
    if any(AFTER_EATING.match(t) or _SENTENCE_WORD.match(t) for t in rest):
        return []
    return [
        t for t in rest if re.fullmatch(r"[가-힣]{2,}", t) and not REACTION.search(t) and not _PART_OF_NAME.fullmatch(t)
    ]
