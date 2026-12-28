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

식약처 DUR 병용금기 표(dur_combination)가 있으면 보완한다. 기존 판단은 그대로 두고, 같은 약 쌍에는 카드마다 문장 하나만 둔다:
  - 허가 원문 금기 문장이 있으면 그 문장 뒤에 DUR 사유·조건을 덧붙인다 (원문 인용·조건 그대로)
  - 검수 문서 '확인' 문장뿐이면 DUR 문장으로 바꾸고 검수 문서 인용을 함께 둔다
  - 아무 문장도 없으면 DUR 문장을 넣는다
DUR에 조건(시간·용량·질환)이 있으면 확인 필요로, 위급상황 제외(응급약)는 보호자 문장을 만들지 않는다 (dur_combination).
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from app.services.drug_lookup import ingredient_combo
from app.services.guide import drug_reference
from app.services.guide import dur_combination as dur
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
# DUR 병용금기 (dur_combination). 사유·조건은 DUR 원문 그대로 둔다. 문구는 약사 검토 항목이다
REASON_DUR = "함께 처방된 약과 함께 쓰면 안 되는 조합이 식약처 DUR에 있어요"
REASON_DUR_CONDITION = "함께 처방된 약과 조건이 있는 금기 조합이 식약처 DUR에 있어요"
DUR_TABOO = "함께 처방된 {other}{josa} 함께 쓰면 안 되는 조합(병용금기)으로 식약처 DUR에 등록돼 있어요(사유: {reason})."
DUR_CONDITION = (
    "함께 처방된 {other}{josa} 조건이 있는 병용금기로 식약처 DUR에 등록돼 있어요(조건: {note}, 사유: {reason})."
)
DUR_ALSO_TABOO = "식약처 DUR에도 병용금기로 등록돼 있어요(사유: {reason})."
DUR_ALSO_CONDITION = "식약처 DUR에도 조건이 있는 병용금기로 등록돼 있어요(조건: {note}, 사유: {reason})."
REVIEWED_ALSO_MINE = "이 약의 설명에도 관련 내용이 있어요: “{quote}”."
REVIEWED_ALSO_OTHER = "{other}의 설명에도 관련 내용이 있어요: “{quote}”."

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
    """허가 원문과 성분 표의 표기 차이: '피모지드'·'피모짓', '메칠'·'메틸', '사이클로'·'시클로'(cyclo-)."""
    out = {name, pi._final_d_to_s(name)}
    out |= {n.replace("메틸", "메칠") for n in out} | {n.replace("메칠", "메틸") for n in out}
    return out | {n.replace("사이클로", "시클로") for n in out} | {n.replace("시클로", "사이클로") for n in out}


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


@dataclass
class _Said:
    """카드 하나에 넣을 상대 약 한 개에 대한 문장."""

    partner: Any
    text: str
    kind: str  # K_PERMIT(허가 원문 금기) · K_CHECK(검수 문서 확인) · K_DUR_TABOO · K_DUR_CONDITION
    quote: str = ""
    mine: bool = True  # 인용이 이 카드 약의 원문·문서에서 왔는지


K_PERMIT, K_CHECK, K_DUR_TABOO, K_DUR_CONDITION = "permit", "check", "dur_taboo", "dur_condition"
_TABOO_KINDS = {K_PERMIT, K_DUR_TABOO}
# 카드 하나의 약사 확인 이유: 앞에 있는 것이 먼저 (허가 원문 금기 → DUR 금기 → DUR 조건 → 검수 문서 확인)
_REASON_OF = {K_PERMIT: REASON, K_DUR_TABOO: REASON_DUR, K_DUR_CONDITION: REASON_DUR_CONDITION, K_CHECK: REASON_CHECK}


def _ask(template: str, med: dict[str, Any]) -> str:
    oral = _route(med) == "ORAL"
    return template.format(before=tn._verbs(oral)[1], verb="먹여" if oral else "써")


def _text_notices(medications: list[dict[str, Any]], names: dict[Any, set[str]]) -> dict[Any, list[_Said]]:
    """허가 원문·검수 문서로 찾은 조합 (DUR 없이도 예전과 같은 문장)."""
    out: dict[Any, list[_Said]] = {}
    for a in medications:
        mine = names[a["medication_id"]]
        for b in [b for b in medications if b is not a and names[b["medication_id"]] - mine] if mine else []:
            partner = {n for n in names[b["medication_id"]] if not any(n in x or x in n for x in mine)}
            if not (found := _found(a, b, partner)):
                continue
            quote, ask, taboo, hit = found
            la, lb = _label(a, mine), _label(b, hit, hit=True) if hit else _label(b, partner)
            josa = tn._josa(re.sub(r"\([^()]*\)$", "", lb), "과", "와")
            own = lb[len(str(b.get("name") or "").strip()) :]
            mine_text, other_text = (CAUTION, CAUTION_OTHER) if taboo else (CHECK, CHECK_OTHER)
            kind = K_PERMIT if taboo else K_CHECK
            out.setdefault(a["medication_id"], []).append(
                _Said(
                    b["medication_id"],
                    mine_text.format(other=lb, josa=josa, quote=quote, ask=_ask(ask, a)),
                    kind,
                    quote,
                )
            )
            out.setdefault(b["medication_id"], []).append(
                _Said(
                    a["medication_id"],
                    other_text.format(own=own, other=la, quote=quote, ask=_ask(ask, b)),
                    kind,
                    quote,
                    mine=False,
                )
            )
    return out


def _dur_text(
    rules: tuple[dur.DurRule, ...], template_taboo: str, template_condition: str, **kw: str
) -> tuple[str, str]:
    """(DUR 문장, 종류). 금기 규칙이 있으면 금기로, 조건 규칙만 있으면 조건 확인으로. 사유가 여럿이면 다른 것만 잇는다."""
    taboo = [r for r in rules if r.verdict == dur.TABOO]
    picked = taboo or [r for r in rules if r.verdict == dur.CONDITION]
    reason = " / ".join(dict.fromkeys(r.reason.rstrip(" .") for r in picked))
    if taboo:
        return template_taboo.format(reason=reason, **kw), K_DUR_TABOO
    note = ", ".join(dict.fromkeys(r.note for r in picked))
    return template_condition.format(reason=reason, note=note, **kw), K_DUR_CONDITION


def _add_dur(
    said: list[_Said], me: dict[str, Any], other: dict[str, Any], rules: tuple[dur.DurRule, ...]
) -> list[_Said]:
    """한 카드의 상대 약(other) 문장에 DUR을 합친다. 그 상대 약 문장은 하나만 남긴다 (중복 경고 없음)."""
    pid = other["medication_id"]
    mine = [x for x in said if x.partner == pid]
    rest = [x for x in said if x.partner != pid]
    permit = [x for x in mine if x.kind == K_PERMIT]
    if permit:  # 허가 원문 금기: 원문 인용·조건 그대로 두고 DUR 근거를 확인 권유 앞에 끼운다
        also, _ = _dur_text(rules, DUR_ALSO_TABOO, DUR_ALSO_CONDITION)
        head = permit[0]
        text = _before_ask(head.text, also, me)
        return [*rest, _Said(pid, text, K_PERMIT, head.quote, head.mine), *permit[1:]]
    name = str(other.get("name") or "").strip()
    text, kind = _dur_text(rules, DUR_TABOO, DUR_CONDITION, other=name, josa=tn._josa(name, "과", "와"))
    parts = [text]
    for x in mine:  # 검수 문서 '확인' 문장은 인용만 남긴다
        parts.append(
            REVIEWED_ALSO_MINE.format(quote=x.quote)
            if x.mine
            else REVIEWED_ALSO_OTHER.format(other=name, quote=x.quote)
        )
    parts.append(_ask(ASK_CONDITION if kind == K_DUR_CONDITION else ASK, me))
    return [*rest, _Said(pid, " ".join(dict.fromkeys(parts)), kind)]


def _asks(med: dict[str, Any]) -> list[str]:
    """이 카드 문장 끝에 붙는 확인 권유 문장들 (긴 것 먼저: ASK는 ASK_CONDITION·ASK_ROUTE의 끝과 같다)."""
    return sorted({_ask(t, med) for t in (ASK, ASK_CONDITION, ASK_ROUTE, ASK_TOGETHER)}, key=len, reverse=True)


def _ask_of(text: str, med: dict[str, Any]) -> str:
    return next((a for a in _asks(med) if text.endswith(a)), "")


def _before_ask(text: str, also: str, med: dict[str, Any]) -> str:
    """문장 끝 확인 권유 앞에 also를 끼운다. 권유가 문장 끝에 있어야 _joined가 같은 권유를 한 번만 남긴다 (#173 리뷰)."""
    ask = _ask_of(text, med)
    body = text[: len(text) - len(ask)].rstrip()
    return " ".join(x for x in (body, also, ask) if x)


def _add_emergency(
    said: list[_Said], me: dict[str, Any], other: dict[str, Any], rules: tuple[dur.DurRule, ...]
) -> list[_Said]:
    """DUR '위급상황 제외' 조합. 허가 원문 금기 문장이 있으면 확인 권유 앞에 DUR 원문 조건·사유를 그대로 붙인다
    (허가 원문만 나가면 예외가 사라져 응급약을 쓰지 말라는 뜻으로 읽힌다). 허가 원문 문장이 없으면 새 문장을 만들지 않는다."""
    pid = other["medication_id"]
    permit = [x for x in said if x.partner == pid and x.kind == K_PERMIT]
    if not permit:
        return said
    head = permit[0]
    note = ", ".join(dict.fromkeys(r.note for r in rules))
    reason = " / ".join(dict.fromkeys(r.reason.rstrip(" .") for r in rules))
    text = _before_ask(head.text, DUR_ALSO_CONDITION.format(note=note, reason=reason), me)
    return [x if x is not head else _Said(pid, text, K_PERMIT, head.quote, head.mine) for x in said]


def notices(
    medications: list[dict[str, Any]], age_months: int | None = None, *, include_dur: bool = True
) -> dict[Any, list[_Said]]:
    """{medication_id: [상대 약별 문장]}. DUR 병용금기는 실험·검증 경로에서만 더할 수 있다."""
    names = {m["medication_id"]: _ingredients(m) for m in medications}
    out = _text_notices(medications, names)
    if not include_dur:
        return out
    by_id = {m["medication_id"]: m for m in medications}
    for pair, result in dur.judge_all(medications, age_months).items():
        a, b = (by_id[i] for i in pair)
        for me, other in ((a, b), (b, a)):
            mid = me["medication_id"]
            if rules := result.shown:  # 금기 없음·코드 모름·조건 불충족은 기존 판단만
                out[mid] = _add_dur(out.get(mid, []), me, other, rules)
            if result.emergency and out.get(mid):
                out[mid] = _add_emergency(out[mid], me, other, result.emergency)
    return out


def emergency_exceptions(medications: list[dict[str, Any]], age_months: int | None = None) -> set[Any]:
    """DUR에 '위급상황 제외' 조건으로 등록된 조합이 걸린 약 (두 카드 모두). 서버 로그에만 남긴다.

    약사 확인 이유(pharmacist_check)는 보호자 화면·챗봇에 그대로 나가서, 응급약을 망설이게 할 수 있어 넣지 않는다(#173 리뷰).
    보호자 안내 문구는 약사 검토 항목이다."""
    return {i for pair, r in dur.judge_all(medications, age_months).items() if r.emergency for i in pair}


def _joined(said: list[_Said], med: dict[str, Any]) -> str:
    """한 카드의 상대 약 문장들을 잇는다. 같은 확인 권유 문장이 뒤에 또 나오면 앞의 것은 뺀다 (사유·조건·인용은 그대로)."""
    texts = list(dict.fromkeys(x.text for x in said))
    out = []
    for i, text in enumerate(texts):
        ask = _ask_of(text, med)
        if ask and any(_ask_of(t, med) == ask for t in texts[i + 1 :]):
            text = text[: len(text) - len(ask)].rstrip()
        out.append(text)
    return " ".join(out)


def combinations(medications: list[dict[str, Any]], age_months: int | None = None) -> dict[Any, tuple[list[str], bool]]:
    """{medication_id: ([주의 문장], 금기인지)}. 근거가 적힌 약과 상대 약 두 카드에 모두 넣는다.
    한 약에 금기 근거와 확인 근거가 함께 걸리면 금기로 본다."""
    return {
        mid: ([x.text for x in said], any(x.kind in _TABOO_KINDS for x in said))
        for mid, said in notices(medications, age_months).items()
    }


def combination_cautions(medications: list[dict[str, Any]]) -> dict[Any, list[str]]:
    """{medication_id: [주의 문장]}."""
    return {mid: said for mid, (said, _) in combinations(medications).items()}


def apply_prescribed_combinations(
    guide: dict[str, Any],
    medications: list[dict[str, Any]],
    keep_first: set[Any],
    age_months: int | None = None,
    *,
    include_dur: bool = True,
) -> dict[Any, str]:
    """주의 칸 맨 앞에 넣는다. keep_first(등록 알레르기·나이 금기가 첫 칸인 약)는 그 바로 뒤. 4칸을 넘으면 끝을 이어 붙인다.
    돌려주는 값: {medication_id: 약사 확인 이유} (허가 원문 금기 REASON → DUR 금기 REASON_DUR → DUR 조건
    REASON_DUR_CONDITION → 금기인지 모름 REASON_CHECK 순서로 하나)."""
    found = notices(medications, age_months, include_dur=include_dur)
    by_id = {m["medication_id"]: m for m in medications}
    for card in guide.get("medications") or []:
        mid = card.get("medication_id")
        if not (said := found.get(mid)):
            continue
        cau = list(card.get("cautions") or [])
        head = cau[:1] if mid in keep_first else []
        rest = tn.fit(cau[len(head) :], _joined(said, by_id.get(mid, {})), MAX_CAUTIONS - len(head))[0]
        card["cautions"] = head + rest
    order = list(_REASON_OF)
    return {mid: _REASON_OF[min((x.kind for x in said), key=order.index)] for mid, said in found.items() if said}
