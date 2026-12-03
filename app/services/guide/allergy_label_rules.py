"""알레르기·불내성 → 처방 약 확인을 코드로 한다 (LLM 판단 없이). 근거는 식약처 허가정보(getDrugPrdtPrmsnDtlInq08)뿐이다.

세 겹으로 본다.
  ① 입력 정리 (categories_of): 보호자가 적은 글 '달걀 흰자', '유당불내증' → 표준 분류 (ALLERGY_CATEGORIES)
  ② 첨가제·성분 (PermitFacts.excipients·ingredients): 허가정보 첨가제 칸(INGR_NAME)·주성분 칸(MAIN_ITEM_INGR)에
     분류의 물질 낱말이 있나. 예: 페닐케톤뇨증 → 아스파탐, 과당불내성 → 과당·소르비톨
  ③ 허가 문장 (PermitFacts.label_items): 사용상의 주의사항(NB_DOC_DATA) 항목에 분류의 문장이 있나.
     예: '과당 불내성의 유전적 소인을 가진 환자(소르비톨 함유제제에 한함)'. '(○○에 한함)'은 이 약에 맞는지 따진다
     (클래리트로마이신 건조시럽 문서의 '유당 … (서방정에 한함)'은 건조시럽에 걸지 않는다).

100% 찾을 수는 없다. 향료 혼합물('딸기향 분말')은 속 성분이 허가정보에 없고, 약국에서 조제한 가루약은 허가정보가 없다.
그래서 확인하지 못한 경우는 조용히 넘기지 않고 '약사에게 알려 주세요' 안내를 남긴다 (generator._allergy_hits).

분류·물질 낱말을 늘릴 때는 그 낱말이 들어간 식약처 허가 문장을 찾아 sources에 품목기준코드와 함께 적는다.
문장이 없는 후보(우유 → 카제인·탄닌산알부민, 아황산염 등)는 넣지 않았다 (2026-12-03, 허가 문서 3,649품목에서 찾음).
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from app.services.guide.permit_document_sections import SKIP_WORDS, articles


@dataclass(frozen=True)
class AllergyCategory:
    key: str
    label: str  # 화면에 쓰는 이름
    is_allergy: bool  # True: '계란 알레르기'처럼 부른다. False: 페닐케톤뇨증·불내성 (알레르기가 아님)
    synonyms: tuple[str, ...]  # 입력에 들어 있으면 이 분류 (띄어쓰기 무시)
    substances: tuple[str, ...]  # 허가정보 첨가제·주성분 이름(또는 약 이름)에 들어 있으면 걸리는 물질 낱말
    label_pattern: str  # 사용상의 주의사항 항목에서 찾는 정규식
    oral_only: bool  # True: 첨가제 확인·'확인 못 함' 안내를 먹는 약에만 (먹어서 생기는 대사 질환)
    sources: tuple[str, ...]  # 근거: 품목기준코드와 식약처 허가 문장 그대로


ALLERGY_CATEGORIES: tuple[AllergyCategory, ...] = (
    AllergyCategory(
        key="pku",
        label="페닐케톤뇨증",
        is_allergy=False,
        synonyms=("페닐케톤뇨증", "페닐케톤요증", "페닐케톤", "페닐알라닌", "pku"),
        substances=("아스파탐",),
        label_pattern=r"페닐케톤\s*[뇨요]\s*증",
        oral_only=True,
        sources=(
            "201206325 광동클래리트로마이신건조시럽 경고: '이 약에 함유되어 있는 인공감미제 아스파탐은 체내에서 "
            "페닐알라닌으로 대사되므로, 페닐알라닌의 섭취를 규제할 필요가 있는 유전성질환인 페닐케톤뇨증 환자에는 "
            "투여하지 않아야 한다.' (첨가제 칸: 아스파탐)",
        ),
    ),
    AllergyCategory(
        key="fructose",
        label="과당불내성",
        is_allergy=False,
        synonyms=("과당불내", "과당흡수장애", "소르비톨불내", "과당", "소르비톨"),
        substances=("과당", "소르비톨", "말티톨"),
        label_pattern=r"과당\s*불\s*내|소르비톨\s*불\s*내",
        oral_only=True,
        sources=(
            "201006974 비오플250산 투여하지 말 것: '이 약은 과당을 함유하고 있으므로, 과당불내성(fructose intolerance) "
            "등의 유전적인 문제가 있는 환자에게는 투여하면 안 된다.' (첨가제 칸: 과당)",
            "200100163 뮤코브이시럽 복용하지 말 것: '과당 불내성의 유전적 소인을 가진 환자(소르비톨 함유제제에 한함)' "
            "(첨가제 칸: D-소르비톨액 70%)",
            "199000819 나잘렌시럽 투여하지 말 것: '과당 불내성 등의 유전적인 문제가 있는 환자(말티톨 함유 제제에 한함)"
            "(시럽제에 한함)'",
        ),
    ),
    AllergyCategory(
        key="galactose",
        label="갈락토오스 불내성",
        is_allergy=False,
        synonyms=(
            "갈락토오스",
            "갈락토스",
            "유당불내",
            "유당분해효소",
            "락토오스불내",
            "젖당불내",
            "유당",
            "젖당",
            "락토오스",
            "락토스",
        ),
        substances=("유당", "락토오스", "젖당"),
        # '포도당-갈락토오스 흡수장애'는 다른 질환이라 따로 본다 (백당 문장에도 나온다: 200605269)
        label_pattern=r"갈락토오?스\s*불\s*내|유당\s*분해\s*효소\s*결핍|유당\s*불\s*내",
        oral_only=True,
        sources=(
            "201006974 비오플250산 투여하지 말 것: '이 약은 유당을 함유하고 있으므로, 갈락토오스 불내성(galactose "
            "intolerance), Lapp 유당분해효소 결핍증(Lapp lactase deficiency) 또는 포도당-갈락토오스 흡수장애"
            "(glucose-galactose malabsorption) 등의 유전적인 문제가 있는 환자에게는 투여하면 안 된다.'",
        ),
    ),
    AllergyCategory(
        key="glucose_galactose",
        label="포도당-갈락토오스 흡수장애",
        is_allergy=False,
        synonyms=("포도당-갈락토오스", "포도당갈락토오스", "포도당-갈락토스", "포도당갈락토스", "갈락토오스흡수장애"),
        substances=("유당", "락토오스", "젖당"),
        label_pattern=r"갈락토오?스\s*흡수\s*장애",
        oral_only=True,
        sources=(
            "201006974 비오플250산 투여하지 말 것: '이 약은 유당을 함유하고 있으므로, … 포도당-갈락토오스 흡수장애"
            "(glucose-galactose malabsorption) 등의 유전적인 문제가 있는 환자에게는 투여하면 안 된다.'",
            "200605269 유시락스시럽 투여하지 말 것: '이 약은 백당(sucrose)을 함유하고 있으므로, 과당불내성 (fructose "
            "intolerance), 포도당-갈락토오스 흡수장애 (glucose -galactose mal-absorption) 또는 수크라제-이소말타아제 "
            "결핍증(sucrase-isomaltase insufficiency ) 등의 유전적인 문제가 있는 환자에게는 투여하면 안 된다.'",
        ),
    ),
    AllergyCategory(
        key="egg",
        label="계란",
        is_allergy=True,
        synonyms=("계란", "달걀", "난백", "난황", "흰자", "노른자", "에그"),
        substances=("리소짐", "난백"),
        label_pattern=r"난백|달걀|계란",
        oral_only=False,
        sources=(
            "198100261 메디카리소짐염산염정 복용하지 말 것: '난백 알레르기 환자(아나필락시성 쇽을 포함한 과민반응이 "
            "보고되었다.)' (주성분 칸: 리소짐염산염)",
            "199000980 이가탄캡슐 신중히 투여할 것: '약이나 달걀에 의해 알레르기 증상(발열, 발진, 관절통, 천식, 가려움 등)을 "
            "일으킨 일이 있는 환자' (주성분 칸: 염화리소짐)",
        ),
    ),
    AllergyCategory(
        key="soy",
        label="대두(콩)",
        is_allergy=True,
        synonyms=("대두", "콩기름", "두유", "콩"),
        substances=("대두", "콩기름"),
        label_pattern=r"대두|(?<!땅)콩(?!팥)",
        oral_only=False,
        sources=(
            "200201436 클란자에스연질캡슐 투여하지 말 것: '대두유에 과민하거나 알레르기 병력이 있는 환자', "
            "'콩 또는 땅콩에 과민증이 있는 환자' (첨가제 칸: 콩기름)",
        ),
    ),
    AllergyCategory(
        key="peanut",
        label="땅콩",
        is_allergy=True,
        synonyms=("땅콩", "피넛", "피너츠"),
        substances=("대두", "콩기름"),  # 대두유가 든 약의 허가 문장이 '콩 또는 땅콩에 과민증' 금기다
        label_pattern=r"땅콩",
        oral_only=False,
        sources=(
            "200201436 클란자에스연질캡슐 투여하지 말 것: '콩 또는 땅콩에 과민증이 있는 환자' (첨가제 칸: 콩기름)",
            "199800835 대우에페리손정 투여하지 말 것: '대두유에 과민하거나 알레르기 병력이 있는 환자', "
            "'콩 또는 땅콩에 과민증이 있는 환자'",
        ),
    ),
    AllergyCategory(
        key="tartrazine",
        label="황색4호(타르트라진)",
        is_allergy=True,
        synonyms=("황색4호", "황색색소4호", "타르트라진"),
        substances=("황색4호", "타르트라진"),
        label_pattern=r"황색\s*4\s*호|타르트라진",
        oral_only=False,
        sources=(
            "199702003 안티스액 적용상의 주의사항: '이 약은 황색4호(타르트라진)를 함유하고 있으므로 이 성분에 과민하거나 "
            "알레르기 병력이 있는 환자에는 신중히 투여한다.'",
        ),
    ),
    AllergyCategory(
        key="paraben",
        label="파라벤",
        is_allergy=True,
        synonyms=("파라벤", "옥시안식향산"),
        substances=("파라벤", "옥시안식향산"),  # 'P-옥시안식향산메칠' = 메틸파라벤
        label_pattern=r"파라벤|옥시안식향산",
        oral_only=False,
        sources=(
            "197600174 액티피드시럽 복용하지 말 것: '메틸파라벤에 과민반응 환자(메틸파라벤 함유제제에 한함)' "
            "(첨가제 칸: 메틸파라벤)",
            "199403258 맥시덱스안연고: '이 약에는 알레르기 반응을 유발할 수 있는 메칠파라벤 (methylparahydroxybenzoate) 및 "
            "프로필파라벤 (propylparahydroxybenzoate) 이 들어 있다'",
        ),
    ),
)
CATEGORY_BY_KEY = {c.key: c for c in ALLERGY_CATEGORIES}
# 입력에서 지우고 보는 말: 다른 뜻인데 분류 낱말을 품은 말 ('콩팥'은 콩이 아님)
_NOT_ALLERGEN_WORDS = ("콩팥",)
# 알레르기 분류는 문장에 이 말이 같이 있어야 그 알레르기 이야기로 본다 ('대두' 글자만 있는 문장 제외)
_ALLERGY_CONTEXT = re.compile(r"과민|알레르기|알러지|아나필락시")


def _squash(text: str | None) -> str:
    return re.sub(r"\s+", "", unicodedata.normalize("NFC", text or "")).lower()


def categories_of(text: str | None) -> list[AllergyCategory]:
    """알레르기 입력 하나 → 표준 분류들. 긴 낱말부터 맞추고 맞은 글자는 지운다 ('땅콩'이 '콩'(대두)에 또 걸리지 않게)."""
    s = _squash(text)
    for w in _NOT_ALLERGEN_WORDS:
        s = s.replace(w, " ")
    pairs = sorted(((syn, c) for c in ALLERGY_CATEGORIES for syn in c.synonyms), key=lambda p: -len(p[0]))
    found: list[AllergyCategory] = []
    for syn, cat in pairs:
        if syn in s:
            s = s.replace(syn, " ")
            if cat not in found:
                found.append(cat)
    return found


# ------------------------------------------------------------------ 허가정보에서 확인에 쓰는 것


@dataclass(frozen=True)
class PermitFacts:
    """처방된 그 제품(품목기준코드) 하나의 허가정보 중 알레르기 확인에 쓰는 칸."""

    item_seq: str
    item_name: str
    ingredients: tuple[str, ...]  # 주성분 (MAIN_ITEM_INGR)
    excipients: tuple[str, ...] | None  # 첨가제 (INGR_NAME). None = 모름 (미리 받은 파일처럼 칸이 없을 때)
    label_items: tuple[str, ...]  # 사용상의 주의사항 항목 ('1) …', '2) …' 하나씩)


_COMPONENT = re.compile(r"\[M\d+\]([^|]+)")
_ENUM_SPLIT = re.compile(r"\s(?=\d{1,2}\)\s?)")
# 알레르기와 상관없는 단락 제목 (permit_document_sections.SKIP_WORDS에 더해)
_LABEL_SKIP_TITLES = (*SKIP_WORDS, "이상반응", "부작용", "보관", "취급", "약동학", "임상")


def component_names(field: str | None) -> tuple[str, ...]:
    """'[M081837]아스파탐|[M082418]말토덱스트린' → ('아스파탐', '말토덱스트린')."""
    return tuple(n.strip() for n in _COMPONENT.findall(field or "") if n.strip())


def split_items(text: str) -> list[str]:
    """단락 글 → '1) …' 항목들."""
    return [p.strip() for p in _ENUM_SPLIT.split(text) if p.strip()]


def label_items_of(nb_xml: str | None) -> tuple[str, ...]:
    """사용상의 주의사항 문서 → 항목들. 상호작용·임부·이상반응 등 알레르기와 상관없는 단락은 뺀다."""
    out: list[str] = []
    for title, body in articles(nb_xml):
        if any(w in title for w in _LABEL_SKIP_TITLES):
            continue
        out.extend(split_items(body) if body else [title])
    return tuple(out)


def permit_facts(item: dict) -> PermitFacts:
    """허가 상세 API 응답 항목 1개 → PermitFacts. 첨가제 칸이 비어 있으면 '첨가제 없음'으로 본다 (칸 자체는 있으니)."""
    return PermitFacts(
        item_seq=str(item.get("ITEM_SEQ") or ""),
        item_name=str(item.get("ITEM_NAME") or ""),
        ingredients=component_names(item.get("MAIN_ITEM_INGR")),
        excipients=component_names(item.get("INGR_NAME")),
        label_items=label_items_of(item.get("NB_DOC_DATA")),
    )


# ------------------------------------------------------------------ '(○○에 한함)' 따지기

_SCOPE = re.compile(r"\(([^()]*?)에\s*한(?:함|한다|하여|해|함\.)[^()]*\)")
# '(시럽제에 한함)' 같은 제형 낱말 → 약 제형(permit_ingredient_index.form_word)에 들어 있어야 맞는 글자
_SCOPE_FORMS = {
    "서방정": "서방정",
    "서방캡슐": "서방캡슐",
    "서방성": "서방",
    "건조시럽": "건조시럽",
    "시럽": "시럽",
    "현탁액": "현탁",
    "현탁": "현탁",
    "정": "정",
    "츄정": "츄정",
    "캡슐": "캡슐",
    "연질캡슐": "연질캡슐",
    "산": "산",
    "과립": "과립",
    "세립": "세립",
    "액": "액",
    "내복액": "액",
    "주사": "주사",
}


# '이 약은 유당(젖당)을 함유하고 있으므로', '경구용 현탁액은 소르비톨을 함유하고' → 물질 이름
_STATED_SUBSTANCE = re.compile(r"([가-힣A-Za-z][가-힣A-Za-z0-9-]*)\s*(?:\([^()]*\))?\s*[을를]\s*함유")


def _scope_forms(scope: str) -> list[str]:
    words = [w.removesuffix("제") for w in re.split(r"[\s,·/]+|또는|및", scope) if w]
    return [_SCOPE_FORMS[w] for w in words if w in _SCOPE_FORMS]


def _has_substance(facts: PermitFacts, word: str) -> bool:
    w = _squash(word)
    return any(w in _squash(n) for n in (*facts.ingredients, *(facts.excipients or ())))


def scope_applies(item: str, facts: PermitFacts, drug_form: str | None) -> bool:
    """항목 끝의 '(○○ 함유제제에 한함)'·'(서방정에 한함)'이 이 약에 맞나. 모르면 맞는 것으로 본다 (약사 확인 쪽으로).

    - '함유'가 있으면: 그 앞 물질 중 하나가 이 약 첨가제·주성분에 있어야 맞다 (첨가제를 모르면 맞는 것으로)
    - '해당제제'면: 문장에 '○○을 함유'로 적힌 물질이 이 약 첨가제·주성분에 있어야 맞다
    - 제형 낱말이면: 이 약 제형에 그 낱말이 들어 있어야 맞다 ('시럽제' → 건조시럽도 맞음, '서방정' → 건조시럽은 아님)
    여러 개면 모두 맞아야 한다 ('(말티톨 함유 제제에 한함)(시럽제에 한함)').
    """
    for scope in _SCOPE.findall(item):
        if "함유" in scope:
            if facts.excipients is None:
                continue
            names = [n for n in re.split(r"[\s,·/]+|또는|및", scope.split("함유")[0]) if len(n) >= 2]
            if names and not any(_has_substance(facts, n) for n in names):
                return False
            continue
        # '(해당제제에 한함)': 문장의 '이 약은 유당을 함유하고 있으므로'에 적힌 물질이 든 제제에만 (어린이부루펜시럽 198601920)
        if "해당" in scope and facts.excipients is not None:
            stated = _STATED_SUBSTANCE.search(item)
            if stated and not _has_substance(facts, stated.group(1)):
                return False
        forms = _scope_forms(scope)
        if forms and drug_form and not any(f in drug_form for f in forms):
            return False
    return True


# ------------------------------------------------------------------ 약 1개 확인


@dataclass(frozen=True)
class LabelHit:
    category: AllergyCategory
    substance: str | None  # 걸린 물질 이름 (허가정보 칸 이름 그대로, 예: 'D-소르비톨액 70%')
    where: str | None  # 물질을 찾은 곳: '첨가제' | '성분' | '약 이름'
    quote: str | None  # 걸린 식약처 허가 문장 (화면용으로 줄인 것)
    item_seq: str | None


_ENGLISH_PAREN = re.compile(r"\s*\([A-Za-z][^()]*\)")
QUOTE_MAX = 66  # 주의 칸 80자 안에 '식약처 허가정보: “…”'를 넣으려고


def quote_of(item: str, pattern: str, limit: int = QUOTE_MAX) -> str:
    """걸린 항목 → 화면에 넣을 인용. 번호·영어 괄호를 빼고, 길면 걸린 말 둘레 + ' … ' + 끝('…환자' 이후)으로 줄인다.

    줄인 곳에는 '…'를 넣는다. 걸린 말과 끝 사이에 빠진 글이 없으면 '…' 없이 잇는다.
    """
    s = re.sub(r"^\d{1,2}\)\s*", "", _ENGLISH_PAREN.sub("", item)).strip()
    sentences = [x for x in re.split(r"(?<=다\.)\s+", s) if x]
    s = re.sub(r"\s+", " ", next((x for x in sentences if re.search(pattern, x)), s))
    if len(s) <= limit:
        return s
    m = re.search(pattern, s)
    end = m.end() if m else 0
    tail_at = s.rfind("환자", end)
    tail = s[tail_at:] if tail_at >= 0 and len(s) - tail_at <= 22 else ""
    stop = tail_at if tail else len(s)
    room = limit - len(tail) - (3 if tail else 1)
    if end <= room:  # 앞에서부터, 걸린 말 뒤 낱말 경계까지 자리만큼
        cut = s.rfind(" ", end, min(room, stop) + 1)
        head_start, head_end, lead = 0, (cut if cut > 0 else end), ""
    else:  # 걸린 말이 뒤에 있으면 걸린 말에서 끝나게, 앞은 낱말 경계에서 자른다
        start = s.find(" ", end - room + 1, end)
        head_start, head_end, lead = (start + 1 if start >= 0 else end - room + 1), end, "…"
    head = lead + s[head_start:head_end].rstrip(" ,")
    if not tail:
        return f"{head}…"
    return f"{head} {tail}" if not s[head_end:tail_at].strip() else f"{head} … {tail}"


def _substance_in(names: tuple[str, ...], cat: AllergyCategory) -> str | None:
    return next((n for n in names if any(_squash(w) in _squash(n) for w in cat.substances)), None)


def _substance_hit(
    cat: AllergyCategory, facts: PermitFacts | None, med_names: list[str], oral: bool
) -> tuple[str | None, str | None]:
    """(걸린 물질 이름, 찾은 곳). 허가정보 주성분 → 첨가제 → 약 이름 순서. 약 이름은 허가정보가 없을 때도 본다 ('리소짐시럽')."""
    if facts and (oral or not cat.oral_only):
        if found := _substance_in(facts.ingredients, cat):
            return found, "성분"
        if found := _substance_in(facts.excipients or (), cat):
            return found, "첨가제"
    word = next((w for w in cat.substances for n in med_names if w in n), None)
    return (word, "약 이름") if word else (None, None)


def _label_quote(cat: AllergyCategory, facts: PermitFacts | None, drug_form: str | None) -> str | None:
    """허가 문장 중 이 분류에 걸리고 '(○○에 한함)'도 이 약에 맞는 첫 항목의 인용."""
    if facts is None:
        return None
    for item in facts.label_items:
        if not re.search(cat.label_pattern, item):
            continue
        if cat.is_allergy and not _ALLERGY_CONTEXT.search(item):
            continue
        if scope_applies(item, facts, drug_form):
            return quote_of(item, cat.label_pattern)
    return None


def check_medication(
    cat: AllergyCategory, facts: PermitFacts | None, med_names: list[str], oral: bool, drug_form: str | None
) -> LabelHit | None:
    """분류 하나 × 약 하나. 첨가제·주성분·약 이름의 물질 낱말 또는 허가 문장에 걸리면 LabelHit."""
    substance, where = _substance_hit(cat, facts, med_names, oral)
    quote = _label_quote(cat, facts, drug_form)
    if not (substance or quote):
        return None
    return LabelHit(cat, substance, where, quote, facts.item_seq if facts else None)


def facts_fully_known(facts: PermitFacts | None) -> bool:
    """첨가제까지 확인할 수 있는 허가정보인가. 아니면 걸린 게 없어도 '확인 못 함' 안내를 남긴다."""
    return facts is not None and facts.excipients is not None
