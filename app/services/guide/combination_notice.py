"""함께 처방된 약이 허가 원문의 병용 금기에 이름으로 적혀 있으면 어떤 약의 조합인지 보호자에게 알린다.

이름이 수십 개인 병용 금기 목록은 주의 칸에서 분류 이름으로 줄여 쓴다(taboo_notice). 그래서 실제로 함께 처방된 약이
그 목록에 있어도 카드에 이름이 남지 않았다. 여기서는 같은 처방의 약끼리만, 원문에 적힌 이름으로 견준다.

이름이 같다는 것만으로 금기라고 하지 않는다:
  - 함께 쓰는 것을 금하는 항목에서만 찾는다 ('아스피린에 과민반응' 같은 알레르기 항목은 아니다)
  - 금기가 성립하는 때를 말하는 괄호('아목시실린과 병용요법 시') 속 이름은 금기 대상이 아니다
  - 원문이 투여 경로를 정했는데('경구 …', '정맥주사용 …') 처방 약의 경로가 다르면 알리지 않는다
용량·기간·환자 상태 조건은 판단하지 않고 원문을 그대로 인용해 해당하는지 확인하게 한다.
원문이 계열 이름만 적은 경우('강력한 CYP3A4 저해제')에 어떤 약이 그 계열인지는 정하지 않는다 (전문가 검토 항목).

금기라고 알리는 근거는 미리 받은 허가 원문의 '투여 금기' 칸뿐이다. 원문이 없는 검수 약은 검수 문서(drug_refs.json)를 본다.
검수 문서의 쉬운 말 문장('…와 함께 먹지 않아요')은 원문의 어느 칸(투여 금기·병용 주의·일반약 '복용하지 말 것')에서
왔는지 적혀 있지 않다. 그래서 그 문장만 근거면 금기라고 하지 않고 '함께 먹여도 되는지 확인'으로 알린다 (#166 리뷰:
세티리진 원문의 테오필린은 '복용하는 동안 복용하지 말 것' 칸의 약동학 연구 결과다). '함께 먹으면 알려요'(알리기),
'간격을 두고'(복용법), 알레르기 문장, 다른 약 이야기가 아닌 '열과 함께'는 확인 대상으로도 보지 않는다.
특정 약 이름은 쓰지 않는다.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Any

from app.services.drug_lookup import ingredient_combo
from app.services.guide import drug_reference
from app.services.guide import permit_ingredient_index as pi
from app.services.guide import taboo_notice as tn

MAX_CAUTIONS = 4
MIN_NAME = 3  # 이보다 짧은 성분 이름은 다른 낱말과 겹친다
QUOTE_MAX = 200  # 이보다 긴 문장(약 이름 수십 개)은 그 약이 든 부분만 인용한다
REASON = "함께 처방된 약과 관련된 금기가 식약처 허가정보에 있어요"
# 금기인지 알 수 없을 때 (검수 문서의 쉬운 말 문장만 근거): 금기라는 말을 쓰지 않는다
REASON_CHECK = "함께 처방된 약을 같이 먹여도 되는지 약사에게 확인해 주세요"
CHECK = "함께 처방된 {other}{josa} 같이 쓸 때 주의하라는 내용이 이 약의 설명에 있어요: “{quote}”. {ask}"
CHECK_OTHER = "이 약{own}과 같이 쓸 때 주의하라는 내용이 함께 처방된 {other}의 설명에 있어요: “{quote}”. {ask}"
ASK_TOGETHER = "같이 {verb}도 되는지 {before} 전에 처방한 의사나 약사에게 꼭 확인해 주세요."
CAUTION = "함께 처방된 {other}{josa} 관련된 금기가 이 약의 식약처 허가정보에 있어요: “{quote}”. {ask}"
CAUTION_OTHER = "이 약{own}과 관련된 금기가 함께 처방된 {other}의 식약처 허가정보에 있어요: “{quote}”. {ask}"
ASK = "{before} 전에 처방한 의사나 약사에게 꼭 확인해 주세요."
ASK_ROUTE = "먹는 약인지 바르거나 넣는 약인지는 적혀 있지 않으니, 해당하는지 {before} 전에 처방한 의사나 약사에게 꼭 확인해 주세요."
ASK_CONDITION = "적힌 조건에 해당하는지 {before} 전에 처방한 의사나 약사에게 꼭 확인해 주세요."

_TOGETHER = re.compile(r"병용|함께|동시|(?:투여|복용|사용|투약)\s?(?:중|받|하고)")
_SENSITIVE = re.compile(r"과민|알레르기|알러지")
_CONDITION_PAREN = re.compile(r"병용|요법|[시때]에?\s?(?:한함|한한다|$)")
_CONDITION = re.compile(r"(?<![A-Za-z0-9])\d|용량|환자\)|[시때]에\s?한|경우")  # 'CYP3A4'의 숫자는 조건이 아니다
_XREF = re.compile(r"\s?\([^()]*참조[^()]*\)|\s?\([^()]*$")  # '(상호작용항 참조)'와 닫히지 않고 잘린 괄호
# 검수 문서(쉬운 말)에서 함께 쓰는 것을 금하는 문장: '…와 함께 먹지 않아요', '함께 먹으면 안 되는 약이 많아요(…)'
_REVIEWED_TOGETHER = re.compile(r"함께\s?(?:먹|먹이|쓰|사용|복용)|병용")
_REVIEWED_NO = re.compile(
    r"(?:먹|먹이|쓰|사용|복용)(?:하)?지\s?(?:않|마)|(?:먹|먹이|쓰|사용|복용)(?:으)?면\s?안\s?되|금기"
)
_ROUTE = {
    "경구": "ORAL",
    "먹는": "ORAL",
    "주사": "INJECTION",
    "정맥": "INJECTION",
    "외용": "EXTERNAL",
    "국소": "EXTERNAL",
}
_ROUTE_BEFORE = re.compile(r"(경구|먹는|정맥|주사|외용|국소)\S{0,4}\s?$")
# 이름 바로 뒤에 와도 같은 성분인 글자: 염·에스테르, '계'·'제제', 조사. 그 밖의 한글이면 다른 낱말이다 ('도파민효능제')
_SALT = r"(?:[가-힣]{0,4}산염|에틸숙시네이트|에스톨레이트|스테아레이트|수화물|나트륨|칼륨|칼슘)?"
_AFTER = r"(?=$|[^가-힣]|계(?![가-힣])|(?:함유)?\s?(?:제제|제)(?![가-힣])|(?:과|와|과의|와의|을|를|이|가|은|는|의|이나|나|등|또는|및)(?![가-힣]))"
# 이름 뒤에 이 말이 오면 성분이 아니라 그 효소·수용체에 작용하는 약물 계열이다: 'HIV 프로테아제 억제제'의 '프로테아제',
# '도파민 효능제'의 '도파민' (#166 리뷰). 사이에 'H2'·'수용체'가 끼어도 같다
_CLASS_AFTER = (
    r"(?!\s?(?:[A-Za-z0-9-]+\s?)?(?:수용체\s?)?"
    r"(?:억제제|저해제|차단제|효능제|작용제|작동제|길항제|유도제|활성화제|조절제|분해효소))"
)
_SENTENCE = re.compile(r"(?<=[다함음것]\.)\s+|\s(?=-\s)")
_GROUP = re.compile(r"기타\s*[:：]\s|[가-힣]+(?:(?:,| 및)\s[가-힣]+)*(?:제|\s?약물)\s*[:：]\s")


def _spellings(name: str) -> set[str]:
    """허가 원문과 성분 표의 표기 차이: '피모지드'·'피모짓', '메칠'·'메틸'."""
    out = {name, pi._final_d_to_s(name)}
    return out | {n.replace("메틸", "메칠") for n in out} | {n.replace("메칠", "메틸") for n in out}


def _ingredients(med: dict[str, Any]) -> set[str]:
    """처방 약의 성분 이름. 이름과 보험코드가 다른 제품을 가리키면 어느 약인지 모르므로 비운다."""
    permit = drug_reference._default_index().permit
    if permit is None or pi.is_code_name_mismatch(med):
        return set()
    found, _, _ = permit.lookup(med)
    names = set(found or ()) or set((ingredient_combo(med.get("ingredient")) or "").split("+"))
    for salt in drug_reference.SALT_WORDS:  # '솔리페나신숙신산염' → '솔리페나신'
        names |= {n.removesuffix(salt) for n in names}
    # 에스테르가 붙은 성분('에리트로마이신에틸숙시네이트')은 원문이 앞 이름으로만 적는다
    names |= {re.sub(r"(?:에틸숙시네이트|에스톨레이트|스테아레이트)$", "", n) for n in names}
    return {n for n in names if len(n) >= MIN_NAME}


def _around(text: str, at: int) -> str:
    """at을 감싼 가장 안쪽 괄호 글. 괄호 밖이면 ''."""
    depth = 0
    for i in range(at - 1, -1, -1):
        if text[i] == ")":
            depth += 1
        elif text[i] == "(":
            if depth == 0:
                end = text.find(")", at)
                return text[i + 1 : end if end >= 0 else len(text)]
            depth -= 1
    return ""


def _is_lead(s: str) -> bool:
    """앞 문장을 이 약 문장 앞에 붙여도 되는가. ':'로 끝나는 머리말('다음의 약을 투여받고 있는 환자:')은 아래 줄 모두에
    걸리므로 붙인다 (머리말에 든 조건도 함께). 목록의 다른 줄('- …')과 조건이 든 보통 문장은 다른 약 이야기일 수 있어 붙이지 않는다."""
    s = s.strip()
    if not s or s.startswith(("-", "·", "ㆍ")):
        return False
    if s.endswith((":", "：")):
        return True
    return bool(tn.CO_MED.search(s)) and not _CONDITION.search(s)


def _lead(before: list[str]) -> str:
    """이 약 문장 앞에 붙일 말: 목록 전체의 머리말(첫 번째)과, 그 뒤 목록 안의 작은 머리말('- 1일 400 mg 이상 투여 시:') 중
    가장 가까운 것. 작은 머리말도 ':'로 아래 줄을 여는 말이라 그 조건을 빠뜨리지 않는다."""
    segs = [s.strip() for s in before]
    top = next((i for i, s in enumerate(segs) if _is_lead(s)), -1)
    sub = next(
        (s for s in reversed(segs[top + 1 :]) if s.startswith(("-", "·", "ㆍ")) and s.endswith((":", "："))),
        "",
    )
    return " ".join(x for x in (segs[top] if top >= 0 else "", sub.lstrip("-·ㆍ ")) if x)


def _quote(item: str, start: int, end: int) -> tuple[str, bool]:
    """그 약이 든 문장. 아주 긴 목록이면 금지하는 문장과 그 약의 분류·이름·붙은 단서 괄호만 남기고 '…'로 줄인다.
    두 번째 값: 긴 목록에서 이 약에만 붙은 단서 괄호가 있었는지."""
    note = False
    cuts = [0, *(m.end() for m in _SENTENCE.finditer(item)), len(item)]
    i = max(n for n in range(len(cuts) - 1) if cuts[n] <= start)
    sentence = item[cuts[i] : cuts[i + 1]].strip()
    # 금지하는 말이 이 문장에 없을 때만 앞 문장을 붙인다. 붙이는 것은 목록 전체에 걸리는 머리말뿐이다:
    # 같은 목록의 다른 줄('- 1일 400 mg 이상 … 테르페나딘과의 병용')은 다른 약의 조건이라 빌리지 않는다 (#166 리뷰)
    lead = "" if _TOGETHER.search(sentence) else _lead(_SENTENCE.split(item[: cuts[i]]))
    if len(sentence) > QUOTE_MAX:
        group = [m for m in _GROUP.finditer(item[:start])][-1:]
        tail = re.match(r"\s?\((?:[^()]|\([^()]*\))*\)", item[end:])
        note = bool(tail)
        name = item[start:end] + (tail[0] if tail else "")
        route = _ROUTE_BEFORE.search(item[:start])
        between = item[group[0].end() : start - len(route[0]) if route else start].strip() if group else ""
        sentence = (group[0][0] if group else "") + ("… " if between else "") + (route[0] if route else "") + name
        lead = lead and f"{lead} …"
    text = _XREF.sub("", f"{lead} {sentence.lstrip('- ')}".strip())
    return text.replace("“", "'").replace("”", "'").rstrip(" ."), note


def _named(rx_name: str) -> str:
    return rf"(?<![가-힣]){re.escape(rx_name)}{_SALT}{_AFTER}{_CLASS_AFTER}"


def matched_names(quote: str, names: Iterable[str]) -> tuple[str, ...]:
    """인용에 실제로 나오는 성분 이름 (처방 약 성분 표기 그대로, 이름순). 복합제에서 둘 이상 걸리면 모두."""
    return tuple(sorted(n for n in set(names) if any(re.search(_named(s), quote) for s in _spellings(n))))


def find(text: str, names: Iterable[str], route: str) -> tuple[str, str, tuple[str, ...]] | None:
    """허가 원문 '투여 금기'에서 이 성분과 함께 쓰지 말라는 항목 → (인용할 원문, 확인을 권하는 문장 틀, 걸린 성분 이름)."""
    names = set(names)
    for item in tn.split_items(text):
        t = tn._CUT_XREF.sub("", item["text"])
        if not (item["co_medication"] or _TOGETHER.search(t)):
            continue
        for name in sorted({s for n in names for s in _spellings(n)}, key=len, reverse=True):
            for m in re.finditer(_named(name), t):
                paren = _around(t, m.start())
                if paren and _CONDITION_PAREN.search(paren):
                    continue  # '(…클래리트로마이신과 병용 시에 한함)': 금기가 성립하는 때
                outside = re.sub(r"\([^()]*\)", "", t)
                if _SENSITIVE.search(outside):
                    continue
                said = _ROUTE_BEFORE.search(t[: m.start()])
                want = _ROUTE[said[1]] if said else None
                if want and route and want != route:
                    continue
                quote, note = _quote(t, m.start(), m.end())
                hit = matched_names(quote, names) or tuple(n for n in sorted(names) if name in _spellings(n))
                if note or _CONDITION.search(quote):
                    return quote, ASK_CONDITION, hit
                return quote, ASK_ROUTE if route == "EXTERNAL" and not want else ASK, hit
    return None


def _reviewed_doc(med: dict[str, Any]) -> dict[str, Any] | None:
    """약의 검수 문서. 이름만 비슷한 다른 제품 문서(fuzzy)는 쓰지 않는다."""
    doc, match = drug_reference._default_index().find(med)
    return None if not doc or match.method in ("none", "fuzzy") else doc


def reviewed_contraindication(med: dict[str, Any]) -> list[str]:
    """검수 문서의 쉬운 말 문장 중 함께 쓰는 것을 금하는 문장 (금기인지는 알 수 없다)."""
    doc = _reviewed_doc(med)
    if not doc:
        return []
    out = []
    for sentence in tn.sentences(str(doc.get("cautions") or "")):
        outside = re.sub(r"\([^()]*\)", "", sentence)  # '(돔페리돈 등)' 같은 괄호 밖의 말로 판단한다
        if _REVIEWED_TOGETHER.search(outside) and _REVIEWED_NO.search(outside) and not _SENSITIVE.search(outside):
            out.append(sentence)
    return out


def find_reviewed(sentences: list[str], names: Iterable[str], route: str) -> tuple[str, str, tuple[str, ...]] | None:
    """검수 문서 금기 문장에서 이 성분 이름 → (인용할 문장, 확인을 권하는 문장 틀, 걸린 성분 이름). '먹지 않아요' 문장은 먹는 약에만."""
    for sentence in sentences:
        if route != "ORAL" and "먹" in sentence:
            continue
        if hit := matched_names(sentence, names):
            quote = sentence.replace("“", "'").replace("”", "'").rstrip(" .")
            return quote, ASK_CONDITION if _CONDITION.search(quote) else ASK, hit
    return None


def _route(med: dict[str, Any]) -> str:
    r = str(med.get("route") or "내복").upper()
    return "ORAL" if r in ("내복", "경구", "ORAL") else "INJECTION" if "주사" in r or "INJ" in r else "EXTERNAL"


def _label(med: dict[str, Any], names: Iterable[str], hit: bool = False) -> str:
    """약 이름. 이름에 성분이 보이지 않으면 '클래리시드정(클래리트로마이신)'처럼 붙인다.
    hit: names가 원문에 실제로 걸린 성분이다. 그 성분을 모두 '·'로 잇는다 (복합제에서 걸린 성분이 아니라 이름이 가장 짧은
    다른 성분을 쓰던 것, #166 리뷰). 염을 뗀 이름과 붙은 이름('이트라코나졸'·'이트라코나졸고체분산체')은 짧은 쪽 하나로 본다."""
    name = str(med.get("name") or "").strip()
    names = [n for n in set(names) if not any(m != n and m in n for m in names)]
    hint = [n for n in sorted(names, key=len) if not any(s in name for s in _spellings(n))]
    if len(hint) < len(names) or not hint:
        return name
    return f"{name}({'·'.join(sorted(hint)) if hit else hint[0]})"


def _found(a: dict[str, Any], b: dict[str, Any], partner: set[str]) -> tuple[str, str, bool, tuple[str, ...]] | None:
    """(인용, 확인을 권하는 문장 틀, 금기인지, 걸린 상대 성분). 미리 받은 허가 원문 '투여 금기'가 먼저다.
    원문이 없을 때만 검수 문서의 쉬운 말 문장을 보고, 그때는 금기라고 하지 않는다."""
    text = tn.full_contraindication(a)
    if text:
        found = find(text, partner, _route(b))
        return (found[0], found[1], True, found[2]) if found else None
    found = find_reviewed(reviewed_contraindication(a), partner, _route(b))
    return (found[0], ASK_TOGETHER, False, found[2]) if found else None


def combinations(medications: list[dict[str, Any]]) -> dict[Any, tuple[list[str], bool]]:
    """{medication_id: ([주의 문장], 금기인지)}. 근거가 적힌 약과 상대 약 두 카드에 모두 넣는다.
    한 약에 금기 근거와 확인 근거가 함께 걸리면 금기로 본다."""
    names = {m["medication_id"]: _ingredients(m) for m in medications}
    out: dict[Any, tuple[list[str], bool]] = {}
    for a in medications:
        mine = names[a["medication_id"]]
        for b in [b for b in medications if b is not a and names[b["medication_id"]] - mine] if mine else []:
            partner = {n for n in names[b["medication_id"]] if not any(n in x or x in n for x in mine)}
            if not (found := _found(a, b, partner)):
                continue
            quote, ask, taboo, hit = found
            la, lb = _label(a, mine), _label(b, hit, hit=True) if hit else _label(b, partner)
            ask_a, ask_b = (
                ask.format(before=tn._verbs(_route(m) == "ORAL")[1], verb="먹여" if _route(m) == "ORAL" else "써")
                for m in (a, b)
            )
            josa = tn._josa(re.sub(r"\([^()]*\)$", "", lb), "과", "와")
            own = lb[len(str(b.get("name") or "").strip()) :]
            mine_text, other_text = (CAUTION, CAUTION_OTHER) if taboo else (CHECK, CHECK_OTHER)
            for mid, sentence in (
                (a["medication_id"], mine_text.format(other=lb, josa=josa, quote=quote, ask=ask_a)),
                (b["medication_id"], other_text.format(own=own, other=la, quote=quote, ask=ask_b)),
            ):
                said, was_taboo = out.get(mid, ([], False))
                out[mid] = ([*said, sentence], was_taboo or taboo)
    return out


def combination_cautions(medications: list[dict[str, Any]]) -> dict[Any, list[str]]:
    """{medication_id: [주의 문장]}."""
    return {mid: said for mid, (said, _) in combinations(medications).items()}


def apply_prescribed_combinations(
    guide: dict[str, Any], medications: list[dict[str, Any]], keep_first: set[Any]
) -> dict[Any, str]:
    """주의 칸 맨 앞에 넣는다. keep_first(등록 알레르기·나이 금기가 첫 칸인 약)는 그 바로 뒤. 4칸을 넘으면 끝을 이어 붙인다.
    돌려주는 값: {medication_id: 약사 확인 이유} (금기 근거면 REASON, 금기인지 모르면 REASON_CHECK)."""
    both = combinations(medications)
    found = {mid: said for mid, (said, _) in both.items()}
    for card in guide.get("medications") or []:
        mid = card.get("medication_id")
        if not (said := found.get(mid)):
            continue
        cau = list(card.get("cautions") or [])
        head = cau[:1] if mid in keep_first else []
        rest = tn.fit(cau[len(head) :], " ".join(dict.fromkeys(said)), MAX_CAUTIONS - len(head))[0]
        card["cautions"] = head + rest
    return {mid: REASON if taboo else REASON_CHECK for mid, (_, taboo) in both.items()}
