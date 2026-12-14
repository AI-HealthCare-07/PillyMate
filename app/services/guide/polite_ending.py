"""용언 줄기 → '-요' 끝 ('먹이' → '먹여요', '붓' → '부어요'). 절을 잘라 문장을 끝맺을 때 쓴다 (sentence_guard·rx_tips).

받침에 '아요/어요'를 그냥 붙이면 불규칙 용언이 틀린다('붓어요'·'듣어요'·'낫아요', #166 리뷰). 받침 ㄷ·ㅅ·ㅂ은
같은 받침이라도 규칙(받아요·씻어요·씹어요)과 불규칙(들어요·부어요·누워요)이 섞여 글자만으로 정할 수 없다.
  - ㅂ: 규칙 용언(잡·입·씹·접·뽑·업·집·좁)만 표로 두고 나머지는 불규칙('가렵' → '가려워요')
  - ㄷ: 불규칙 용언(듣·싣·깨닫)만 표로 두고 나머지는 규칙('돋' → '돋아요'). 뜻에 따라 갈리는 '걷'·'묻'·'굽'은 정하지 않는다
  - ㅅ: 둘 다 표로 둔다
정할 수 없으면 어느 쪽이든 맞는 '-도록 해요'로 끝낸다. 문장을 통째로 빼지 않기 위해서다.
"""

from __future__ import annotations

_BASE = 0xAC00
_RIEUL, _DIGEUT, _SIOS, _BIEUP = 8, 7, 19, 17  # 받침 번호
_A, _EO, _O, _U, _EU, _I, _WA, _WO, _YEO, _OE, _WAE = 0, 4, 8, 13, 18, 20, 9, 14, 6, 11, 10
# 받침 없는 줄기의 줄임: ㅣ→ㅕ(먹여), ㅗ→ㅘ(봐), ㅜ→ㅝ(둬), ㅡ→ㅓ(써), ㅚ→ㅙ(돼). ㅏ·ㅓ·ㅐ·ㅔ·ㅕ는 '요'만
_CONTRACT = {_I: _YEO, _O: _WA, _U: _WO, _EU: _EO, _OE: _WAE}
_JUST_YO = {_A, _EO, 1, 5, _YEO}

# 받침 ㄷ·ㅅ·ㅂ 줄기 (줄기 끝 글자들). 표에 없으면 '-도록 해요'
_REGULAR_S = ("씻", "벗", "웃", "솟", "빗", "빼앗")
_REGULAR_B = ("잡", "입", "씹", "접", "뽑", "업", "집", "좁")
_IRREGULAR_D = ("듣", "싣", "깨닫")  # ㄷ → ㄹ: 들어요
_UNSURE_D = ("걷", "묻")  # 걸어요/걷어요, 물어요/묻어요
_UNSURE_B = ("굽",)  # 구워요/굽어요
_IRREGULAR_S = ("붓", "낫", "짓", "잇", "젓", "긋")  # ㅅ 탈락: 부어요
_EU_DROP = ("따르", "치르", "들르")  # '르'지만 ㄹ이 덧나지 않는다: 따라요


def _parts(ch: str) -> tuple[int, int, int]:
    code = ord(ch) - _BASE
    return code // 588, code % 588 // 28, code % 28


def _make(lead: int, vowel: int, final: int = 0) -> str:
    return chr(_BASE + lead * 588 + vowel * 28 + final)


def _bright(vowel: int) -> bool:
    return vowel in (_A, _O)


_SET_ENDINGS = (
    ("말", "마세요", 1),
    ("아니", "에요", 0),
    ("하", "해요", 1),
    ("주", "세요", 0),
)  # (끝, 붙일 말, 뗄 글자 수)
_SURE = "도록 해요"  # 규칙·불규칙을 글자로 정할 수 없을 때. 어느 쪽이든 맞는 끝


def _ah(vowel: int) -> str:
    return "아요" if _bright(vowel) else "어요"


def _reu(stem: str) -> str:
    """'르' 줄기: 바르 → 발라요, 누르 → 눌러요, 따르 → 따라요."""
    if len(stem) < 2 or not "가" <= stem[-2] <= "힣":
        return stem + _SURE
    p_lead, p_vowel, p_final = _parts(stem[-2])
    tail = "라요" if _bright(p_vowel) else "러요"
    if stem.endswith(_EU_DROP):
        return stem[:-1] + tail
    return stem[:-2] + _make(p_lead, p_vowel, _RIEUL) + tail if not p_final else stem + _SURE


def _with_final(stem: str, lead: int, vowel: int, final: int) -> str:
    """받침 있는 줄기. ㄷ·ㅅ·ㅂ은 표로 규칙·불규칙을 가린다."""
    regular = stem + _ah(vowel)
    if final == _DIGEUT:
        if stem.endswith(_IRREGULAR_D):  # 듣 → 들어요
            return stem[:-1] + _make(lead, vowel, _RIEUL) + _ah(vowel)
        return stem + _SURE if stem[-1] in _UNSURE_D else regular
    if final == _SIOS:
        if stem.endswith(_IRREGULAR_S):  # 붓 → 부어요, 낫 → 나아요
            return stem[:-1] + _make(lead, vowel) + _ah(vowel)
        return regular if stem.endswith(_REGULAR_S) else stem + _SURE
    if final == _BIEUP and stem[-1] in _UNSURE_B:
        return stem + _SURE
    if final == _BIEUP and not stem.endswith(_REGULAR_B):
        # 눕 → 누워요, 가렵 → 가려워요, 돕·곱 → 도와요
        return stem[:-1] + _make(lead, vowel) + ("와요" if stem[-1] in ("돕", "곱") else "워요")
    return regular


def _open(stem: str, lead: int, vowel: int) -> str:
    """받침 없는 줄기: 먹이 → 먹여요, 보 → 봐요, 쉬 → 쉬어요."""
    if vowel in _CONTRACT:
        return stem[:-1] + _make(lead, _CONTRACT[vowel]) + "요"
    if vowel in _JUST_YO:
        return stem + "요"
    return stem + "어요" if vowel in (16, 19) else stem + _SURE  # ㅟ·ㅢ: 쉬어요, 띄어요


def polite(stem: str) -> str | None:
    """'…물과 함께 먹' → '…물과 함께 먹어요'. 한글 줄기가 아니면 None."""
    stem = stem.rstrip()
    if not stem or not "가" <= stem[-1] <= "힣":
        return None
    for end, add, cut in _SET_ENDINGS:  # '먹이지 말' → '먹이지 마세요'
        if stem.endswith(end):
            return stem[: len(stem) - cut] + add
    if stem.endswith("르"):
        return _reu(stem)
    lead, vowel, final = _parts(stem[-1])
    return _with_final(stem, lead, vowel, final) if final else _open(stem, lead, vowel)
