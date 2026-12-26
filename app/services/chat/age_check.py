"""아이 나이에 먹여도 되는지 확인이 필요한 약이면, 먹이는 법보다 약사 확인을 먼저 말한다.

생후 2개월 아기의 "씨펜액 지금 먹여도 돼요?"에 LLM은 '1회 1mL를 아침과 저녁에 먹여 주세요'를 먼저 말하고
약사 확인은 끝에 붙이거나 빠뜨렸다. 순서를 LLM에 맡기지 않고 서버가 답 앞에 한 줄을 붙인다.
"""

from __future__ import annotations

import re
from typing import Any

# 약을 쓰는 이야기를 한 답에만 붙인다
AGE_NOTE_CATEGORIES = {"medication_use", "dose_change"}

_AGE_TEXT = re.compile(r"생후\s*(\d+)\s*개월|(\d+)\s*세(?:\s*(\d+)\s*개월)?")
_LIMIT = re.compile(r"(?:만\s*|생후\s*)?(\d+)\s*(세|살|개월)\s*(미만|이하)")
# 나이 뒤에 이어지는 말이 '쓰지 않는다·확인되지 않았다'는 뜻일 때만 본다.
# '만 2세 미만 아이에게 쓰는 약이라 용량을 확인'이나 '6세 미만에게는 액제를 먹여요'는 써도 되는 약이라 걸리지 않는다
_NOT_FOR_AGE = re.compile(
    r"(?:먹이|쓰|사용하|투여하|붙이|바르|복용하)지\s*(?:않|마|말)|(?:먹이|먹으|쓰|사용하|투여하|붙이|바르|복용하)면\s*안|안전성|금기|(?:여|써|해|라)도\s*되는지"
)
_CLAUSE_END = re.compile(r"[.;\n]|않고|[가-힣]고,|\d+\s*(?:세|살|개월)\s*(?:미만|이하|이상)")
_CHECK = re.compile(r"(?:약사|의사|병원|진료받은)[^.!?\n]*?(?:확인|상의|물어|문의)")
# 먹이는 법을 말한 것: 1회 양·횟수나 '먹이되·먹이고·먹여 주세요'. '먹이기 전에'·'먹여도 되는지'는 아니다
_HOW_TO_USE = re.compile(
    r"\d+(?:\.\d+)?\s*(?:mL|ml|정|포|방울|캡슐|번|회)|"
    r"(?:먹이|쓰|바르|붙이|사용하)(?:되|고|시면|면\s*(?:돼|됩))|(?:먹여|써|발라|붙여|사용해)\s*(?:주|요)|"
    r"(?:먹여|써|발라|붙여|사용해)도\s*(?:되지만|되고|되며|되나|되니|돼|됩|괜찮)"
)
# '미만·이하' 없이 이 아이 나이를 묻는 이유 ("생후 8개월 아기에게 먹여도 되는지", "소아에게는 복용하지 않도록 정해져")
_ASKS_THIS_AGE = re.compile(
    r"(?:\d+\s*(?:개월|세|살)\s*(?:된\s*)?(?:아기|아이|영아|유아|소아)|소아|영유아|영아|유아)에게는?\s*"
    r"(?:이\s*약을?\s*)?(?:(?:먹여|써|사용해|투여해|발라|붙여)도\s*되는지|(?:먹이는|쓰는|사용하는)\s*(?:것|게)이?\s*맞는지|"
    r"(?:먹이|복용하|사용하|투여하|쓰|바르|붙이)지\s*(?:않|마|말))"
)
THIS_AGE = "이 나이의"
# 약 이름 없이 처방받은 약을 묻는 말 ("약 지금 먹여도 돼요?", "지금 먹여도 돼요?")
_ASKS_MEDICINE = re.compile(
    r"(?:^|\s)[가-힣]{0,3}약(?=[은을이도들\s?]|$)|^\s*(?:지금|이거|그거|이제|오늘|또)?\s*먹(?:여|이)"
)
_NOT_THIS_MEDICINE = re.compile(
    r"집에|남은|다른|지난|예전|전에\s*받|(?:약국|마트|편의점)에서\s*(?:따로\s*|그냥\s*)?(?:산|샀|사\s*온|사온)"
)


def _months(age_text: str | None) -> int | None:
    m = _AGE_TEXT.search(age_text or "")
    if not m:
        return None
    return int(m[1]) if m[1] else int(m[2]) * 12 + int(m[3] or 0)


def age_limit(texts: list[str], months: int) -> str | None:
    """이 나이의 아이에게 쓰지 않거나 확인이 필요하다고 적힌 나이 ('1세 미만', 나이 기준 없이 적혔으면 '이 나이의').
    없으면 None."""
    for text in texts:
        for m in _LIMIT.finditer(text):
            limit = int(m[1]) * (1 if m[2] == "개월" else 12)
            # '3세 이하'는 만 3세 11개월까지다
            under = months < limit if m[3] == "미만" else months < limit + (1 if m[2] == "개월" else 12)
            rest = text[m.end() :]
            end = _CLAUSE_END.search(rest)
            clause = rest[: end.end()] if end else rest
            if under and _NOT_FOR_AGE.search(clause):
                return f"{m[1]}{m[2]} {m[3]}"
    return THIS_AGE if any(_ASKS_THIS_AGE.search(text) for text in texts) else None


def _says_check_first(reply: str) -> bool:
    """답의 첫 문장이 먹이는 법보다 확인하라는 말을 먼저 하는지."""
    first = re.split(r"(?<=[.!?])\s", reply, maxsplit=1)[0]
    check = _CHECK.search(first)
    return bool(check) and not _HOW_TO_USE.search(first, 0, check.end())


def _short_name(name: str) -> str:
    """'씨펜액(레보세티리진염산염)' → '씨펜액', '키즈날린패취0.5밀리그램(…)' → '키즈날린패취'"""
    return re.split(r"[(\d]", name, maxsplit=1)[0].strip() or name


def age_check_note(
    context: dict[str, Any], question: str, reply: str, category: str, last_bot: str, *, urgent: bool = False
) -> str:
    """답 앞에 붙일 확인 안내. 해당하는 약이 없거나, 답이 확인부터 말했거나, 바로 앞에서 말했으면 빈 글자."""
    months = _months((context.get("child") or {}).get("age_text"))
    if urgent or months is None or category not in AGE_NOTE_CATEGORIES:
        return ""
    if _says_check_first(reply):
        return ""
    meds = [(_short_name(m.get("name") or ""), m) for m in context.get("medications") or []]
    said = f"{question}\n{reply}".replace(" ", "")
    talked = [(name, m) for name, m in meds if name and name.replace(" ", "") in said]
    if not talked and _ASKS_MEDICINE.search(question) and not _NOT_THIS_MEDICINE.search(question):
        talked = meds  # 이름 없이 물었고 답에도 이름이 없으면 처방 약을 모두 본다
    names, limits = [], []
    for name, med in talked:
        limit = age_limit([med.get("pharmacist_check") or "", *(med.get("cautions") or [])], months)
        if limit and name and not med.get("ended_on"):
            names.append(name)
            limits.append(limit)
    if not names:
        return ""
    ages = "·".join(dict.fromkeys(limits))
    note = f"{', '.join(names)}: 쓰기 전에 약사나 처방한 의사에게 먼저 확인해 주세요. {ages} 아이에게 써도 되는지 확인이 필요한 약이에요."
    return "" if note in last_bot else note
