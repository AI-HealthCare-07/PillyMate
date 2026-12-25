"""처방 약 → 식약처 허가정보(app/data/drug_permit.csv)의 주성분 집합.

가이드 약 정보(reference)를 '같은 성분' 문서에 연결할 때, 손으로 적은 성분 표(merge.ingredient_of) 대신
허가 데이터로 성분이 정말 같은지 확인한다.

    '세토펜현탁액(아세트아미노펜)/100(1)mL/병' → frozenset({'아세트아미노펜'})

성분 비교는 M코드가 아니라 정리한 성분 이름으로 한다. 같은 성분이 원료 등록에 따라 M코드가 여러 개라서다.
  - 같게 보는 것: 염(염산염·수화물·칼륨·앞에 붙은 염산/황산/인산 …), 원료 모양(제피과립·과립·미분화), 비율 '(4:1)', '묽은'
      '클래리트로마이신제피과립' = '클래리트로마이신', '세파클러수화물' = '세파클러', '황산토브라마이신' = '토브라마이신'
  - 다르게 보는 것: 에스테르 등 다른 성분 — '히드로코르티손부티레이트' ≠ '히드로코르티손' (세기가 다름)

찾는 순서 (lookup)
  1) 보험코드(EDI). 이름이 그대로 같은 허가 품목이 있는데 보험코드 품목과 하나도 겹치지 않으면 OCR 불일치로 본다
     (how='code_name_mismatch', 같은 제품 아님). 두 쪽 성분이 같을 때만 성분을 돌려주고, 다르면 None (어느 제품도 믿지 않는다)
     이름이 허가 색인에 없으면 이름 속 성분과 보험코드 품목 성분이 하나도 관련 없을 때만 불일치 (성분 None). 성분을 모르면 보험코드를 쓴다
  2) 이름 정확히 일치 (normalize_name 후. '밀리그램'은 'mg'로 맞춘다)
     함량도 본다 (narrow_by_strength): 이름과 품목명에 모두 함량이 있으면 정확히 같아야 하고, 한쪽에만 있으면
     함량이 부딪치지 않는 후보가 하나일 때만 같은 제품이다. 아니면 how='name_strength_unknown'(같은 제품 아님)
     이름이 안 맞으면 복합제 함량 숫자까지만 본다 (drug_lookup.combo_key) — 단위를 뺀 흡입제 이름
     '심비코트터부헬러160/4.5' → '심비코트터부헬러160/4.5마이크로그램'. 남은 품목이 하나일 때만 같은 제품이다.
  3) 처방 이름 괄호 속 성분 — '몬테루카스트츄정5밀리그램(몬테루카스트나트륨)' → {'몬테루카스트'}
     허가 데이터에 있는 성분 이름일 때만 (OCR 오타·'(내복)'은 버린다)
  4) 이름 앞에 회사명만 붙은 품목 — '돔페리돈현탁액' → '대원돔페리돈현탁액' 등
     (4글자 이상, 1)·2)에서 아무것도 못 찾았을 때만. 앞에 '복합'이 붙은 품목은 다른 약이라 뺀다: '복합써스펜좌약')
  5) 상표가 같은 품목 — '씨잘시럽' → 상표 '씨잘' → 씨잘정·씨잘액 (2글자 이상, 4)도 못 찾았을 때만)
     허가 데이터에 그 이름 그대로는 없지만 상표로 성분을 알 수 있는 경우 (실제 제품명은 '씨잘액')
1)·2)·4)·5)는 찾은 품목들의 성분 집합이 모두 같을 때만 돌려준다. 다르면 None — 짐작하지 않는다.
CSV가 없으면 색인이 비고, 그러면 호출하는 쪽은 예전처럼 이름·성분 표로만 찾는다.
"""

from __future__ import annotations

import csv
import logging
import re
import unicodedata
from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

from app.services.drug_lookup import (
    DRUG_DATA_PATH,
    FORM_FAMILY,
    PACKAGE_SLASH,
    UNIT_WORDS,
    combo_key,
    ingredient_key,
    parse_name,
)
from app.services.guide.drug_name_normalize import bracket_text, normalize_name
from ocr.drug_name_spelling_correction import STRENGTH_PATTERN, STRENGTH_UNITS
from ocr.vaginal_medicine_names import is_vaginal_medicine

logger = logging.getLogger(__name__)

IngredientSet = frozenset[str]
_COMPONENT = re.compile(r"\[M\d+\]([^|]+)")  # '[M040353]아세트아미노펜|[M223015]DL-메티오닌'
_EDI_CODE = re.compile(r"\d{9}")
_COMBINATION_PREFIX = "복합"
CONTAINS_MIN_LEN = 4  # 4)에서 이보다 짧은 이름은 쓰지 않는다 ('시럽'처럼 너무 흔한 말)
STEM_MIN_LEN = 2  # 5)에서 이보다 짧은 상표는 쓰지 않는다
# 안쪽에 괄호가 없는 괄호 하나. 안쪽부터 반복해서 지워 중첩 괄호도 모두 지운다
# ('크라맥스정625밀리그램(아목시실린-클라불란산칼륨(4:1))'에서 바깥 닫는 괄호가 남던 문제)
_INNER_BRACKETS = re.compile(r"[\(\[（【][^\(\)\[\]（）【】]*[\)\]）】]")
# 닫는 괄호가 빠진 허가 품목명('아목크라네오시럽(아목시실린-클라불란산칼륨(14:1)')은 남은 여는 괄호부터 괄호 안 내용으로 본다
_OPEN_BRACKET = re.compile(r"[\(\[（【]")


def brand_stem(name: str | None) -> str:
    """약 이름 → 상표 (제형·함량·괄호를 뗀 앞부분). '씨잘정5밀리그램(레보세티리진염산염)' → '씨잘'"""
    return parse_name(name or "").stem


def _split_ingredients(text: str) -> IngredientSet:
    """'아목시실린ㆍ클라불란산칼륨(4:1)' → {'아목시실린', '클라불란산'}"""
    return frozenset(k for part in re.split(r"[ㆍ·,]", text) if (k := ingredient_key(part)))


def ingredient_set(main_item_ingr: str | None) -> IngredientSet:
    """'[M223098]아목시실린수화물|[M248503]묽은클라불란산칼륨' → {'아목시실린', '클라불란산'}

    한 칸에 두 성분이 함께 적힌 '아목시실린ㆍ클라불란산칼륨(4:1)'도 둘로 나눈다.
    """
    keys: set[str] = set()
    for component in _COMPONENT.findall(main_item_ingr or ""):
        keys |= _split_ingredients(component)
    return frozenset(keys)


def _name_part(name: str | None) -> str:
    """이름에서 '/' 뒤(포장 규격)와 괄호 속을 뗀 앞부분. name_key와 name_strength가 함께 쓴다.

    숫자 사이 '/'는 복합제 함량('글루코반스정500/2.5밀리그램')이라 자르지 않는다.
    """
    s = PACKAGE_SLASH.split(name or "", maxsplit=1)[0]
    while (stripped := _INNER_BRACKETS.sub("", s)) != s:
        s = stripped
    return _OPEN_BRACKET.split(s, maxsplit=1)[0]


def name_key(name: str | None) -> str:
    """처방전·약봉투 이름과 허가 품목명을 같은 규칙으로 맞춘다. '/' 뒤(포장 규격)는 버린다.

    '소론도정5밀리그램(프레드니솔론)/1정' → '소론도정'
    """
    s = _name_part(name)
    for word, unit in UNIT_WORDS:
        s = s.replace(word, unit)
    s = _COMBO_STRENGTH_LEAD.sub("", s)  # '500/2.5mg'의 '500/'까지 떼야 단일 함량처럼 이름에서 함량이 다 빠진다
    return normalize_name(s)


# 복합제 함량의 앞 숫자들: '500/2.5mg'의 '500/'. 단위가 붙은 마지막 숫자 바로 앞일 때만
_COMBO_STRENGTH_LEAD = re.compile(r"(?:\d+(?:\.\d+)?/)+(?=\d+(?:\.\d+)?\s*(?:mg|mcg|ml|g|iu|%|μg|µg|㎍|㎎|㎖))", re.I)
_COMBO_STRENGTH_TAIL = re.compile(r"(?:\d+(?:\.\d+)?/)+$")
# 함량: (값, 단위). 복합제는 성분별 값을 묶는다: '500/2.5mg' → ((500.0, 2.5), 'mg')
Strength = tuple[float | tuple[float, ...], str]
_THOUSANDS_COMMA = re.compile(r"(?<=\d),(?=\d{3})")  # '1,000IU' → '1000IU' (쉼표 뒤 '000IU'를 0으로 읽지 않게)


def name_strength(name: str | None) -> Strength | None:
    """이름의 함량 = 단위가 붙은 첫 숫자. '알레그라정30밀리그람(…)' → (30.0, 'mg')

    복합제 함량은 성분별 값을 함께 본다: '글루코반스정500/2.5밀리그램' → ((500.0, 2.5), 'mg').
    500/5mg 품목과 마지막 숫자만 다르므로 앞 숫자까지 읽어야 다른 함량으로 구별된다.

    괄호 속·'/' 뒤 숫자는 보지 않는다. 단위 없는 숫자는 상표의 일부라 함량으로 읽지 않는다
    ('비유피-4정20밀리그램' → 20mg, '타세놀8시간이알서방정650mg' → 650mg, '타이레놀정500' → None).
    천 단위 쉼표는 지우고 읽는다 ('타이레놀정1,000mg' → 1000mg).
    ocr의 parse_strength는 단위 없는 첫 숫자도 돌려주는데, 다른 곳(pill_bag_attach)이 써서 바꾸지 않았다.
    """
    text = _THOUSANDS_COMMA.sub("", unicodedata.normalize("NFKC", _name_part(name)))
    for found in STRENGTH_PATTERN.finditer(text):
        if found.group(2):
            unit = STRENGTH_UNITS[found.group(2).lower()]
            if lead := _COMBO_STRENGTH_TAIL.search(text[: found.start()]):
                values = [float(x) for x in lead.group(0).split("/") if x]
                return (*values, float(found.group(1))), unit
            return float(found.group(1)), unit
    return None


def same_strength(name: str, item_name: str) -> bool:
    """함량이 정확히 같은지 (값과 단위 모두). 둘 다 없으면 True, 한쪽만 있으면 False."""
    return name_strength(name) == name_strength(item_name)


def strength_conflicts(name: str, item_name: str) -> bool:
    """둘 다 함량이 있는데 다른지. 한쪽이라도 함량이 없으면 False (부딪치는지 알 수 없다)."""
    return (
        name_strength(name) is not None and name_strength(item_name) is not None and not same_strength(name, item_name)
    )


EXPORT_WORD = "수출용"  # 허가 품목명의 '(수출용)'. 국내 품목과 같은 제품이라 후보 수를 셀 때 뺀다


def narrow_by_strength(name: str, items: list[PermitItem]) -> tuple[list[PermitItem], bool]:
    """이름으로 찾은 후보를 함량으로 좁힌다 → (남은 후보, 같은 제품으로 볼 수 있나).

    0) 국내 품목이 하나라도 있으면 수출용 품목은 뺀다.
    1) 함량이 정확히 같은 품목이 있으면 그 품목들.
    2) 없으면 함량이 부딪치지 않는 품목이 정확히 하나일 때 그 품목
       (한쪽에만 함량이 있는 경우: '소론도정5mg' ↔ '소론도정').
    3) 그 밖이면 (items, False) — 처방된 함량의 품목인지 알 수 없다 ('알레그라정' → 30·120·180mg).
    """
    # 국내 품목이 있으면 수출용은 처음부터 뺀다: '판콜에이내복액' + '판콜에이내복액(…30mL)(수출용)'은 국내 제품 하나다.
    # 두 단계 모두에서 빼야 함량이 같은 단계에서도 수출용이 대표 품목이 되지 않는다.
    domestic = [it for it in items if EXPORT_WORD not in it.item_name] or items
    same = [it for it in domestic if same_strength(name, it.item_name)]
    if same:
        return same, True
    open_items = [it for it in domestic if not strength_conflicts(name, it.item_name)]
    if len(open_items) == 1:
        return open_items, True
    return items, False


# PermitIngredientIndex.lookup이 이 방법으로 찾았을 때만 '처방된 그 제품'을 판단한다
# seq: 보호자가 고른 제품, code: 보험코드, name: 이름 정확히 일치(함량까지). 상표(stem)·포함(contains)으로 찾은 후보는 여러 회사 제품이 섞인다
# name_strength_unknown(이름은 같은데 처방된 함량의 품목을 정할 수 없음)은 넣지 않는다 — 다른 함량 품목의 문서가 나갈 수 있다
SAME_PRODUCT_LOOKUPS = ("seq", "code", "name")
# 보험코드 품목과 이름 품목이 서로 다른 제품 (OCR 불일치). 같은 제품이 아니다. 성분은 두 쪽이 같을 때만 채운다
CODE_NAME_MISMATCH = "code_name_mismatch"


def is_code_name_mismatch(med: Mapping[str, Any], permit: PermitIngredientIndex | None = None) -> bool:
    """처방 약의 이름과 보험코드가 허가 색인에서 서로 다른 제품을 가리키는지."""
    permit = permit if permit is not None else default_permit_index()
    return permit.lookup(med)[2] == CODE_NAME_MISMATCH


def is_same_product_lookup(med: Mapping[str, Any], how: str) -> bool:
    """lookup으로 찾은 품목을 처방된 그 제품으로 볼 수 있나. 같은 제품 판단은 모두 이 함수로 한다.

    보호자가 제품을 골랐으면(item_seq) 그 제품으로 찾았을 때(seq)만 같은 제품이다.
    고른 제품이 허가 색인에 없어 보험코드·이름으로 넘어갔으면 찾은 품목이 고른 제품과 다를 수 있다.
    제품을 고르지 않았으면 보험코드·이름 정확히 일치로 찾았을 때만 같은 제품이다.
    쓰는 곳: 복합제 성분 key(service.permit_combination_ingredient), 검수 전 정보·첨가제 허가정보의 제품
    (unreviewed_drug_reference.target_item), 검수 문서의 같은 제품 표시(drug_reference._permit_lookup).
    """
    if str(med.get("item_seq") or "").strip():
        return how == "seq"
    return how in SAME_PRODUCT_LOOKUPS


@dataclass(frozen=True)
class PermitItem:
    item_seq: str  # 품목기준코드
    item_name: str
    ingredients: IngredientSet
    edi_codes: tuple[str, ...]


class PermitIngredientIndex:
    def __init__(self, items: Iterable[PermitItem]):
        self.by_seq: dict[str, PermitItem] = {}
        self.by_edi: dict[str, list[PermitItem]] = defaultdict(list)
        self.by_name: dict[str, list[PermitItem]] = defaultdict(list)
        self.by_ingredients: dict[IngredientSet, list[PermitItem]] = defaultdict(list)
        self.by_stem: dict[str, list[PermitItem]] = defaultdict(list)
        self.by_combo: dict[str, list[PermitItem]] = defaultdict(list)
        self.known_ingredients: set[str] = set()
        self._name_ingredient_keys: list[str] | None = None  # ingredients_in_name이 처음 쓸 때 만든다
        for it in items:
            if not it.ingredients:
                continue
            self.by_seq[it.item_seq] = it
            self.by_ingredients[it.ingredients].append(it)
            self.known_ingredients |= it.ingredients
            for code in it.edi_codes:
                self.by_edi[code].append(it)
            key = name_key(it.item_name)
            if key:
                self.by_name[key].append(it)
            if combo := combo_key(it.item_name):
                self.by_combo[combo].append(it)
            stem = brand_stem(it.item_name)
            if len(stem) >= STEM_MIN_LEN:
                self.by_stem[stem].append(it)

    def __len__(self) -> int:
        return len(self.by_seq)

    def lookup(self, med: Mapping[str, Any]) -> tuple[IngredientSet | None, list[PermitItem], str]:
        """처방 약 1개 → (성분 집합 또는 None, 허가 품목 후보, how).

        how: 'seq' | 'code' | 'code_name_mismatch' | 'name' | 'name_strength_unknown' | 'bracket' | 'contains' | 'stem' | 'none'
        """
        seq = str(med.get("item_seq") or "").strip()
        if seq and (picked := self.by_seq.get(seq)):
            return picked.ingredients, [picked], "seq"
        name = med.get("name") or ""
        items, how = [], "none"
        code = re.sub(r"\D", "", str(med.get("insurance_code") or ""))
        key = name_key(name)
        if code and self.by_edi.get(code):
            items, how = self.by_edi[code], "code"
            if mismatch := self._code_name_mismatch(items, key, seq, med):
                return mismatch
        elif key and self.by_name.get(key):
            items, known = narrow_by_strength(name, self.by_name[key])
            how = "name" if known else "name_strength_unknown"
        elif (combo := combo_key(name)) and self.by_combo.get(combo):
            # 단위를 뺀 복합제 이름('심비코트터부헬러160/4.5')은 함량 숫자까지 같은 품목으로 찾는다.
            # 함량 숫자가 모두 같은 품목만 모인다. 숫자 뒤 글자는 보지 않으므로 남은 품목이 하나일 때만 같은 제품이다
            # ('포스터100/6에이치에프에이'와 '…흡입제'가 둘 다 있으면 어느 제품인지 정하지 않는다)
            items, known = narrow_by_strength(name, self.by_combo[combo])
            how = "name" if known and len(items) == 1 else "name_strength_unknown"
        if items and (agreed := _agreed(items)):
            return agreed, items, how
        return self._lookup_by_partial_name(med, name, key, items, how)

    def _lookup_by_partial_name(
        self, med: Mapping[str, Any], name: str, key: str, items: list[PermitItem], how: str
    ) -> tuple[IngredientSet | None, list[PermitItem], str]:
        """lookup 3)~5): 괄호 속 성분 → 회사명만 붙은 품목 → 상표가 같은 품목. 1)·2) 후보와 how를 받아 못 찾으면 그대로 돌려준다."""
        # 화면용 name은 괄호 속 성분을 떼므로('스멕타현탁액'), 처방전 원래 이름('스멕타현탁액(디옥타헤드랄스멕타이트)')도 본다
        bracket = _split_ingredients(bracket_text(name) or bracket_text(med.get("name_on_prescription") or ""))
        if bracket and bracket <= self.known_ingredients:
            return bracket, self.by_ingredients.get(bracket, []), "bracket"

        if not items and len(key) >= CONTAINS_MIN_LEN:
            near = [
                it
                for k, its in self.by_name.items()
                if k.endswith(key) and _COMBINATION_PREFIX not in k[: -len(key)]
                for it in its
            ]
            if near:
                return _agreed(near), near, "contains"

        stem = brand_stem(name)
        if not items and len(stem) >= STEM_MIN_LEN and self.by_stem.get(stem):
            same_brand = self.by_stem[stem]
            return _agreed(same_brand), same_brand, "stem"
        return None, items, how

    def _code_name_mismatch(
        self, code_items: list[PermitItem], key: str, picked_seq: str, med: Mapping[str, Any]
    ) -> tuple[IngredientSet | None, list[PermitItem], str] | None:
        """보험코드 품목과 이름이 그대로 같은 품목이 서로 겹치지 않으면 (OCR 이름·보험코드 불일치) 결과를 돌려준다.

        이름이 허가 색인에 없으면 이름 속 성분(괄호 속 성분 또는 이름에 들어 있는 성분 이름)과 보험코드 품목의 성분을 비교해,
        서로 관련된 성분이 하나도 없을 때만 불일치로 본다 (성분은 None). 이름 유사도는 보지 않는다 — 성분명 처방
        '아목시실린클라불란산칼륨네오시럽'이 보험코드로 크라몬네오시럽에 맞게 연결되는 정상 처방을 막지 않기 위해.
        이름에서 성분을 알 수 없으면 판단하지 않고 보험코드를 그대로 쓴다.

        어느 쪽이 처방된 제품인지 알 수 없으므로 같은 제품으로 보지 않는다 (how=CODE_NAME_MISMATCH).
        두 쪽 성분 집합이 같을 때만 그 성분을 돌려준다 → 같은 성분의 다른 제품 정보로만 쓰인다 (보관법·제품별 주의 뺌).
        성분이 다르거나 한쪽이라도 정해지지 않으면 성분도 None — 어느 제품의 정보도 붙이지 않는다.
        보호자가 고른 제품이 있으면(picked_seq) 판단하지 않는다 (고른 제품 기준으로 이미 정해짐).
        """
        if picked_seq:
            return None
        name_items = self.by_name.get(key, []) if key else []
        if not name_items:
            in_name = self.ingredients_in_name(med.get("name") or "", med.get("name_on_prescription") or "")
            by_code = _agreed(code_items)
            # 이름이 말하는 성분 가운데 보험코드 품목에 없는 것이 하나라도 있으면 다른 제품이다 (복합제 이름 + 단일제 보험코드:
            # '…다파글리플로진, 메트포르민' + 다파글리플로진 단일제 → 메트포르민 주의가 빠진다). 보험코드 쪽에만 있는 성분은
            # 이름에 줄여 적는 경우가 많아 허용한다.
            # 단, 없는 성분 낱말이 보험코드 품목 이름에 그대로 있으면 같은 상표다 ('…팜시클로버정'의 '팜시클로버'는 허가 데이터의
            # 성분 표기 흔들림이라 성분 '팜시클로비르'와 비교하면 다르게 나온다)
            code_names = [name_key(it.item_name) for it in code_items]
            lacking = [
                k
                for k in in_name or ()
                if by_code and not _ingredients_related(frozenset([k]), by_code) and not any(k in n for n in code_names)
            ]
            if in_name and by_code and lacking:
                return None, [], CODE_NAME_MISMATCH
            # 이름에 성분 낱말이 없어도 허가 색인의 상표(이름 끝부분 일치·같은 상표)로 후보가 정해지고 후보들의 성분이 모두
            # 같으면 그 성분과 비교한다: '후코날캡슐50밀리그램'(플루코나졸) + 당뇨약 보험코드가 당뇨약 정보로 연결되던 문제
            # (허가 품목 전수 자동 검증, 성분이 다른 보험코드 7,665건 중 17건). 이름 유사도가 아니라 허가 품목 이름으로 정해진
            # 성분이고, 성분이 서로 관련 있으면(염·복합제 일부) 막지 않는다.
            if not in_name and by_code:
                brand, _, how = self._lookup_by_partial_name(med, med.get("name") or "", key, [], "none")
                if how in ("contains", "stem") and brand and not _ingredients_related(brand, by_code):
                    return None, [], CODE_NAME_MISMATCH
            return None
        if {it.item_seq for it in code_items} & {it.item_seq for it in name_items}:
            return None
        by_code, by_name = _agreed(code_items), _agreed(name_items)
        # 같은 상표·같은 성분의 다른 함량 품목과 이름이 먼저 맞은 경우('스로펜정' → '스로펜정400mg', 보험코드는 '스로펜정'):
        # 보험코드가 그 상표의 정확한 품목을 정해 주는 정상 처방이라 불일치로 보지 않는다 (허가 품목 전수 자동 검증에서
        # 자기 보험코드로 처방한 20,235건 중 40건이 불일치로 판정되던 문제).
        stem = brand_stem(med.get("name") or "")
        if (
            by_code
            and by_code == by_name
            and stem
            and all(brand_stem(_PERMIT_NAME_TAIL.split(it.item_name, maxsplit=1)[0]) == stem for it in code_items)
        ):
            return None
        ingredients = by_code if by_code and by_code == by_name else None
        return ingredients, [], CODE_NAME_MISMATCH

    def ingredients_in_name(self, name: str, name_on_prescription: str = "") -> IngredientSet | None:
        """이름에서 알 수 있는 성분: 괄호 속 성분(허가 데이터에 있는 이름일 때) → 이름에 들어 있는 성분 이름 (긴 것부터).

        한약 처방명('…탕엑스')·숫자가 든 성분 이름은 제품 이름과 성분 표기가 달라 쓰지 않는다. 모르면 None.
        """
        bracket = _split_ingredients(bracket_text(name) or bracket_text(name_on_prescription))
        bracket = frozenset(k for k in bracket if _usable_in_name(k))  # '대한포도당주사액(5%)'의 '5%'는 성분이 아니다
        if bracket and bracket <= self.known_ingredients:
            return bracket
        if self._name_ingredient_keys is None:
            self._name_ingredient_keys = sorted(
                (k for k in self.known_ingredients if len(k) >= NAME_INGREDIENT_MIN_LEN and _usable_in_name(k)),
                key=len,
                reverse=True,
            )
        text = name_key(_OPEN_BRACKET.split(name, maxsplit=1)[0])
        found: list[str] = []
        for k in self._name_ingredient_keys:
            if k in text and not any(k in f for f in found):
                found.append(k)
        return frozenset(found) or None

    def ingredients_for(self, med: Mapping[str, Any]) -> IngredientSet | None:
        """처방 약 1개 → 성분 집합. 후보끼리 성분이 다르거나 못 찾으면 None."""
        return self.lookup(med)[0]


NAME_INGREDIENT_MIN_LEN = (
    4  # 이름 속 성분으로 찾을 성분 이름의 최소 글자 수 ('철'·'비씨지'처럼 짧은 낱말이 상표에 섞이는 것 방지)
)
_HERBAL_FORMULA = re.compile(r"(탕|산|환|음)엑스$|엑스$")
# 같은 성분의 다른 표기: 광학이성질체 접두어·연조엑스·염 낱말 ('d-만니톨'='만니톨', '구연산펜타닐'='펜타닐시트르산염')
_INGREDIENT_NOISE = re.compile(
    r"[-\s]|^(?:d|l|dl|s|디|엘|에스)(?=[가-힣])|연조|엑스|농축액|건조|구연산|시트르산염|푸마르산염?|말레산염?|염산염?|황산염?|염화물|염화"
    r"|베실산염?|시트산염|무수물|메실산염?|숙신산염?|타르타르산염?|브롬화수소산염?|(?:이|삼|일)?수화물|마그네슘|나트륨|칼륨|칼슘"
)
_GREEK = {"β": "베타", "α": "알파", "γ": "감마"}


def _usable_in_name(key: str) -> bool:
    return not _HERBAL_FORMULA.search(key) and not re.search(r"\d|%", key)


# 허가 품목 이름 뒤에 붙는 수출명·중복 표기·괄호 (상표 비교 전에 뗀다): '스로펜정(이부프로펜) 수출명:…', '히알산점안액…, 히알산…'
_PERMIT_NAME_TAIL = re.compile(r"[(<,]|수출명")


def _ingredients_related(a: IngredientSet, b: IngredientSet) -> bool:
    """두 성분 집합에 같은 성분(표기 차이 허용, 한쪽이 다른 쪽에 들어 있음)이 하나라도 있으면 True."""
    if a & b:
        return True
    core = [_ingredient_core(x) for x in a], [_ingredient_core(y) for y in b]
    return any(
        _cores_related(x, y) or _cores_related(_final_d_to_s(x), _final_d_to_s(y)) for x in core[0] for y in core[1]
    )


def _cores_related(x: str, y: str) -> bool:
    return bool(x and y and (x in y or y in x or _one_letter_apart(x, y)))


def _ingredient_core(key: str) -> str:
    for g, word in _GREEK.items():
        key = key.replace(g, word)
    return _INGREDIENT_NOISE.sub("", key)


def _final_d_to_s(key: str) -> str:
    """끝의 '…X드'(받침 없는 X)를 'X'+받침 ㅅ으로 맞춘다: 영어 -ide의 두 가지 한글 표기 ('글리클라지드'·'글리클라짓')."""
    if len(key) >= 3 and key.endswith("드"):
        prev = key[-2]
        code = ord(prev) - 0xAC00
        if 0 <= code < 11172 and code % 28 == 0:  # 받침 없는 한글 음절
            return key[:-2] + chr(ord(prev) + 19)  # 19 = 종성 ㅅ
    return key


def _one_letter_apart(x: str, y: str) -> bool:
    """허가 데이터의 성분 표기 흔들림('아테놀올'·'아테놀롤', '모메타손푸로에이트'·'모메타손프로에이트')을 같은 성분으로 본다.

    4글자 이상이고 한 글자만 바꾸거나 넣거나 뺀 차이일 때만. 이 판정은 '불일치로 막지 않고 보험코드를 따른다'
    쪽으로만 쓰인다 (S11 이전 동작으로 돌아갈 뿐, 다른 제품 정보를 새로 붙이지 않는다).
    """
    if min(len(x), len(y)) < 4 or abs(len(x) - len(y)) > 1:
        return False
    if len(x) == len(y):
        return sum(c1 != c2 for c1, c2 in zip(x, y, strict=True)) == 1
    short, long_ = sorted((x, y), key=len)
    return any(long_[:i] + long_[i + 1 :] == short for i in range(len(long_)))


def _agreed(items: list[PermitItem]) -> IngredientSet | None:
    """후보들의 성분 집합이 모두 같으면 그 집합, 아니면 None."""
    sets = {it.ingredients for it in items}
    return next(iter(sets)) if len(sets) == 1 else None


# parse_name이 모르는 제형 낱말. '이용액'(귀에 넣는 약)을 '액'(먹는 약)으로 읽지 않게 먼저 찾는다.
VAGINAL_FORM = "질정"
# '점안현탁액'·'점이현탁액'도 '현탁액'(먹는 약)으로 읽으면 외용 처방에 허가 원문이 붙지 않는다.
EXTRA_FORM_WORDS = (
    "점안현탁액",
    "점이현탁액",
    "이용액",
    "점이액",
    "점안액",
    "나잘스프레이",
    "흡입액",
    "에보할러",
    "네뷸",
    "레스퓰",
    "레스풀",
    "터부헬러",
)


def form_word(name: str | None) -> str | None:
    """품목명 → 제형 낱말. '에펙신이용액(오플록사신)' → '이용액', '애니세프세립(세프디니르)' → '세립', '카네스텐질정' → '질정'"""
    if is_vaginal_medicine(
        name
    ):  # '정'(먹는 약)으로 읽으면 외용 처방에 허가 원문이 붙지 않는다. '세프프로질정'은 '정'이다
        return VAGINAL_FORM
    stem = re.sub(r"\s", "", re.split(r"[\(（]", name or "")[0])  # '로테맥스 점안 현탁액'처럼 띄어 쓴 이름 (#294 리뷰)
    return next((w for w in EXTRA_FORM_WORDS if w in stem), None) or parse_name(name or "").form


def representative_item(items: list[PermitItem], ingredients: IngredientSet, med_name: str) -> PermitItem | None:
    """같은 성분 품목 중 처방된 약과 가장 비슷한 1개 (이 품목의 허가 문서를 근거로 쓴다).

    처방 이름이 품목명 끝에 붙은 것 → 상표가 같고 제형이 같은 것 → 상표가 같고 제형 묶음(물약·정제 …)이 같은 것
    → 제형이 같은 것 → 제형 묶음이 같은 것 → 상표가 같은 것 → 처음 것
    예: '씨잘시럽' → 씨잘액 (씨잘정보다 먼저. 시럽과 액은 같은 물약 묶음)
    각 단계에서 맞는 품목이 여럿이면, 이름에 함량이 있을 때 같은 함량 품목을 먼저 고른다 ('알레그라정30밀리그람' → 30mg 품목).
    함량은 제형보다 뒤에 본다: 귀약 '타리비드이용액0.3%'에 함량만 같은 점안액을 고르지 않는다.
    """
    same = [it for it in items if it.ingredients == ingredients]
    if not same:
        return None
    key, form, stem = name_key(med_name), form_word(med_name), brand_stem(med_name)
    has_strength = name_strength(med_name) is not None
    family = FORM_FAMILY.get(form or "")

    def brand(it: PermitItem) -> bool:
        return (bool(stem) and brand_stem(it.item_name) == stem) or (
            bool(key[:4]) and name_key(it.item_name).startswith(key[:4])
        )

    def same_form(it: PermitItem) -> bool:
        return bool(form) and form_word(it.item_name) == form

    def same_family(it: PermitItem) -> bool:
        return bool(family) and FORM_FAMILY.get(form_word(it.item_name) or "") == family

    def strength_matches(it: PermitItem) -> bool:  # 이름에 함량이 있을 때만 본다
        return has_strength and same_strength(med_name, it.item_name)

    for ok in (
        lambda it: bool(key) and name_key(it.item_name).endswith(key),
        lambda it: same_form(it) and brand(it),
        lambda it: same_family(it) and brand(it),
        same_form,
        same_family,
        brand,
    ):
        found = [it for it in same if ok(it)]
        if found:
            return next((it for it in found if strength_matches(it)), found[0])
    return next((it for it in same if strength_matches(it)), same[0])


def load_permit_items(path: Path) -> list[PermitItem]:
    """허가정보 CSV → PermitItem 목록. 허가가 취소된 품목은 뺀다."""
    with path.open(encoding="utf-8-sig", newline="") as f:
        return [
            PermitItem(
                item_seq=(row.get("ITEM_SEQ") or "").strip(),
                item_name=(row.get("ITEM_NAME") or "").strip(),
                ingredients=ingredient_set(row.get("MAIN_ITEM_INGR")),
                edi_codes=tuple(_EDI_CODE.findall(row.get("EDI_CODE") or "")),
            )
            for row in csv.DictReader(f)
            if not (row.get("CANCEL_DATE") or "").strip()
        ]


@lru_cache(maxsize=1)
def default_permit_index() -> PermitIngredientIndex:
    """허가정보 파일을 한 번만 읽어 둔다. 없으면 빈 색인 (가이드는 이름·성분 표로만 찾는다)."""
    if not DRUG_DATA_PATH.exists():
        logger.warning("허가정보 파일이 없어 성분으로 약 정보를 찾지 않아요: %s", DRUG_DATA_PATH)
        return PermitIngredientIndex([])
    return PermitIngredientIndex(load_permit_items(DRUG_DATA_PATH))
