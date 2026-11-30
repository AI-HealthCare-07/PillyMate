"""한글을 자음·모음으로 쪼개 편집 거리를 잰다. 약 이름·분류 오타 교정에 쓴다.

OCR은 '퓰 → 풀', '맥 → 멕', '돔 → 동'처럼 글자 하나 안의 자음·모음 하나를 잘못 읽는 일이 많다.
글자 단위로 재면 이런 오타와 전혀 다른 글자가 똑같이 1로 나오니, 자음·모음 단위로 잰다.

    split_jamo("퓰") → ['ㅍ', 'ㅠ', 'ㄹ']
    jamo_distance("풀미코트레스풀", "풀미코트레스퓰") → 1
"""

HANGUL_FIRST, HANGUL_LAST = 0xAC00, 0xD7A3
INITIALS = "ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ"
MEDIALS = "ㅏㅐㅑㅒㅓㅔㅕㅖㅗㅘㅙㅚㅛㅜㅝㅞㅟㅠㅡㅢㅣ"
FINALS = ("", *"ㄱㄲㄳㄴㄵㄶㄷㄹㄺㄻㄼㄽㄾㄿㅀㅁㅂㅄㅅㅆㅇㅈㅊㅋㅌㅍㅎ")


def split_jamo(text):
    """한글 글자는 초성·중성·(받침)으로, 나머지 글자는 그대로 한 칸씩."""
    out = []
    for ch in text or "":
        code = ord(ch)
        if HANGUL_FIRST <= code <= HANGUL_LAST:
            index = code - HANGUL_FIRST
            out.append(INITIALS[index // 588])
            out.append(MEDIALS[index % 588 // 28])
            if index % 28:
                out.append(FINALS[index % 28])
        else:
            out.append(ch)
    return out


def jamo_distance(a, b, limit=2):
    """자음·모음 편집 거리. limit을 넘으면 limit + 1을 돌려준다(멀리 떨어진 이름은 끝까지 재지 않는다)."""
    x, y = split_jamo(a), split_jamo(b)
    if abs(len(x) - len(y)) > limit:
        return limit + 1
    previous = list(range(len(y) + 1))
    for i, xi in enumerate(x, 1):
        current = [i]
        for j, yj in enumerate(y, 1):
            current.append(min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + (xi != yj)))
        if min(current) > limit:
            return limit + 1
        previous = current
    return min(previous[-1], limit + 1)
