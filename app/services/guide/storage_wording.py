"""보관 문구 낱말 도구 — 처방전 용법·약봉투 보관/주의 칸·가이드 문장에서 보관 낱말을 찾는다.

service.py(가이드 후처리)와 pharmacy_bag.py(약봉투 보관 카드)가 함께 쓴다.
service가 pharmacy_bag을 import하므로, 서로 부르지 않도록 여기에 따로 둔다 (2026-12-08).
"""

from __future__ import annotations

import re


def _spaced(word: str) -> str:
    """'냉장보관' → '냉\\s*장\\s*보\\s*관' (인쇄된 띄어쓰기가 달라도 찾는다)."""
    return r"\s*".join(map(re.escape, word.replace(" ", "")))


# 처방전 용법에서 꺼내는 보관 문구. 이 목록 밖의 말('서늘한 곳' 등)은 꺼내지 않는다. 긴 것부터 (부정이 먼저 잡히게).
USAGE_STORAGE_WORDS = ("냉장보관 금지", "냉장 금지", "냉장보관", "실온보관", "냉동보관", "차광보관", "차광")
_USAGE_STORAGE = re.compile("|".join(_spaced(w) for w in USAGE_STORAGE_WORDS))
# 보관 문장 속 낱말: 냉장·냉장 금지·실온·냉동·차광. 비슷한 말(상온·빛을 피해·서늘한 곳)은 같은 낱말로 보지 않는다.
# '냉장 금지'를 읽는 규칙은 둘이다. 확실하지 않을 때 안전한 쪽이 서로 반대라 하나로 둘 수 없다 (Task 3 재리뷰, 2026-12-08).
# '냉장(보관)하지 마세요'뿐 아니라 '냉장고에 넣지 마세요'·'냉장보관을 하지 마세요'처럼 조사나 동사가 낀 꼴도 같은 말로 읽는다.
# 냉장과 동사 사이에는 조사만 둔다: '냉장고 문 쪽에 두지 마세요'·'냉장보관하고 얼리지 마세요'는 냉장 금지가 아니다.
_FRIDGE = r"냉\s*장\s*(?:고|실)?"
_PUT = r"(?:보\s*관\s*(?:을|은)?\s*하|저\s*장\s*하|넣|두|놓|하)"
# 금지 말 앞의 '절대'까지 함께 읽는다 ('냉장보관 절대 금지'·'냉장고에 절대 넣지 마세요', #289 리뷰).
_NO_FRIDGE_BODY = _FRIDGE + r"\s*(?:에|에는|에서|에서는)?\s*(?:보\s*관\s*(?:을|은|는|이)?\s*)?(?:절\s*대\s*(?:로\s*)?)?"
# '냉장보관하면 안 됩니다'·'냉장고에 넣으면 안 돼요'. '하면 안전합니다'는 금지가 아니라서 '안' 뒤의 '되다'까지 본다 (#289 리뷰).
_MUST_NOT = r"(?:보\s*관\s*(?:을|은)?\s*하|저\s*장\s*하|넣\s*으|두|놓\s*으|하)\s*(?:시\s*)?면\s*안\s*(?:되|돼|됩|된|됨)"
# '냉장보관 불가'·'냉장 보관을 피하세요' (#289 리뷰). '냉장보관 불가 시 실온보관'(되도록 냉장하라는 뜻)과 '피하주사'는 금지가 아니다.
_IMPOSSIBLE = r"불\s*가(?!\s*피)(?!\s*능?\s*(?:시|하\s*면|할|한\s*경\s*우))"
_AVOID = r"(?:(?:넣|두|놓|하)\s*는\s*것\s*(?:을|은)?\s*)?피\s*(?:하\s*(?:세|십|시|고|는|도\s*록|여)|해\s*(?:주|야|요))"
# 약봉투 카드용 (좁게): 확실하지 않으면 붙이지 않는다. 금지·불가·피하세요·하지 말·하지 마·하지 않도록·하면 안 됨만 금지로 본다.
#   '냉장보관하지 않아도 됩니다'(허락)·'냉장보관하지 않으면 효과가 떨어집니다'(냉장하라는 뜻)는 '냉장'으로 남는다.
_NO_FRIDGE_CLEAR = re.compile(
    _NO_FRIDGE_BODY + rf"(?:금\s*지|{_IMPOSSIBLE}|{_AVOID}|{_MUST_NOT}|{_PUT}\s*지\s*(?:는\s*)?(?:말|마|않\s*도\s*록))"
)
# 가이드 문장 검사용 (넓게): 확실하지 않으면 뺀다. '하지 않'도 금지 쪽으로 읽는다 (HEAD 규칙 + '하지 마').
#   그래야 용법에 '냉장보관'이 인쇄된 약에서 '냉장 보관하지 않아도 돼요'가 인쇄된 '냉장'과 같다고 남지 않는다.
#   '냉장 보관은 필요 없어요'·'냉장고에 넣을 필요는 없어요'도 인쇄된 '냉장보관'과 반대라 같은 쪽으로 읽는다.
_NO_FRIDGE_LOOSE = re.compile(
    _NO_FRIDGE_BODY
    + rf"(?:금\s*지|{_IMPOSSIBLE}|{_AVOID}|{_MUST_NOT}|{_PUT}\s*지\s*(?:는\s*)?(?:말|않|마)"
    + r"|(?:(?:하|할|넣을|둘|놓을)\s*)?필\s*요\s*(?:가|는|도)?\s*없)"
)
_STORAGE_WORD = {w: re.compile(_spaced(w)) for w in ("냉장", "실온", "냉동", "차광")}


def storage_printed_in_usage(usage: str | None) -> str | None:
    """용법에 인쇄된 보관 문구 (USAGE_STORAGE_WORDS만, 인쇄된 글자 그대로). '식후 즉시, 냉장보관' → '냉장보관'.

    낱말 뒤에 금지가 이어지면 글자째 꺼내지 않는다. '냉장보관하지 마세요'를 글자째 꺼내면 '냉장보관'이 되어
    보관 카드·투약의뢰서에 뜻이 반대로 나간다 (#127 리뷰).
    - 확실한 금지(_NO_FRIDGE_CLEAR: 금지·불가·피하세요·하지 말·하지 마·하지 않도록·하면 안 됨)면 '냉장 금지'로 꺼낸다.
    - '하지 않아도'·'하지 않으면'처럼 금지인지 확실하지 않으면(_NO_FRIDGE_LOOSE만 맞음) 그 낱말은 꺼내지 않는다.
    """
    text = usage or ""
    found: list[str] = []
    for match in _USAGE_STORAGE.finditer(text):
        word = match.group()
        if not _NO_FRIDGE_LOOSE.match(word):  # '냉장보관 금지'처럼 낱말 자체가 금지면 인쇄 글자 그대로
            if _NO_FRIDGE_CLEAR.match(text, match.start()):
                word = "냉장 금지"
            elif _NO_FRIDGE_LOOSE.match(text, match.start()):
                continue
        found.append(word)
    # '냉장고에 넣지 마세요'처럼 위 낱말 없이 말한 확실한 금지도 '냉장 금지'로 꺼낸다 (보관 카드가 비어 알려 주지 못했다)
    if _NO_FRIDGE_CLEAR.search(text) and not any(_NO_FRIDGE_CLEAR.search(w) for w in found):
        found.append("냉장 금지")
    return ", ".join(found) if found else None


def _storage_words(text: str | None, no_fridge: re.Pattern[str]) -> set[str]:
    text = text or ""
    words = {"냉장 금지"} if no_fridge.search(text) else set()
    rest = no_fridge.sub(" ", text)
    return words | {w for w, pattern in _STORAGE_WORD.items() if pattern.search(rest)}


def bag_storage_words(text: str | None) -> set[str]:
    """약봉투 보관·주의 칸의 보관 낱말 (좁게). '냉장보관하지 마세요'는 '냉장'이 아니라 '냉장 금지'로 본다.

    약봉투 카드 전용이다. 가이드 문장 검사는 guide_sentence_storage_words를 쓴다(확실하지 않으면 빼야 해서 넓게 읽는다).

    금지는 _NO_FRIDGE_CLEAR의 확실한 표현만이다. '냉장보관하지 않으면'처럼 뜻이 갈리면 '냉장'으로 남는다.
    """
    return _storage_words(text, _NO_FRIDGE_CLEAR)


def guide_sentence_storage_words(text: str | None) -> set[str]:
    """가이드 문장 검사용 보관 낱말 (넓게). '냉장 보관하지 않아도 돼요'도 '냉장 금지'로 본다 (_NO_FRIDGE_LOOSE)."""
    return _storage_words(text, _NO_FRIDGE_LOOSE)
