"""약 이름 오타 교정 (OCR이 자음·모음 하나를 잘못 읽은 이름을 허가정보 사전 이름으로 고친다).

    '풀미코트레스풀0.5mg'   → '풀미코트레스퓰0.5mg'   (상표, ㅜ → ㅠ)
    '멕시부펜시럽'          → '맥시부펜시럽'          (상표, ㅔ → ㅐ)
    '풀미코트터부헬러200yg' → '풀미코트터부헬러200㎍' (함량 단위 글자, 2026-12-01)
    '토브렉스0.3%점인액'    → '토브렉스0.3%점안액'    (함량 뒤 제형 낱말, 2026-12-01)

사전은 식약처 허가정보에서 만든 ocr/data/permit_drug_names.csv다 (ocr/tools/build_permit_drug_name_dictionary.py).
ocr 패키지는 app을 불러오지 않으므로 app/data/drug_permit.csv를 직접 읽지 않는다.

이름을 [상표+제형 낱말][함량 숫자][단위][나머지]로 나눠 본다: '토브렉스' '0.3' '%' '점인액'.

1) 상표 (함량 숫자 앞)
- R1: 사전 이름의 앞부분(같은 글자 수)과 자음·모음 거리로 비교한다. 거리 1인 앞부분이 정확히 하나일 때만 고친다.
  사전 이름이 '풀미코트레스퓰분무용현탁액0.5mg/2ml'처럼 길어도 앞 7글자 '풀미코트레스퓰'과 비교한다.
- R4: 처방전 보험코드가 사전 품목 하나(상표 하나)를 가리키면 그 상표와 거리 2까지 고친다. 글자 수가 달라도 된다
  ('광동클래리트로미아이신' → '광동클래리트로마이신'). 함량 숫자가 그 품목과 같아야 한다.
  코드 없이 이름만으로는 거리 2를 고치지 않는다: 정상 이름 '토브렉스점안액'이 다른 약 '토브라덱스점안액'과 거리 2다.
- R5: OCR이 제형 글자를 빠뜨린 이름을 보험코드 품목 이름으로 채운다 ('지미아이30%시' → '지미아이30%시럽',
  '라모크린375밀리그람' → '라모크린정375밀리그람'). 코드 품목 이름이 하나이고, 빠진 제형 글자 말고는 모두 같을 때만.
  제형 낱말이 통째로 빠졌으면 함량 숫자까지 같아야 한다 ('맥시부펜'은 짧게 적은 이름일 수 있어 그대로 둔다).
2) 함량 숫자 뒤 (상표가 사전 상표와 똑같고, 같은 함량 숫자의 사전 품목이 있을 때만)
- R2 단위: OCR 단위가 단위가 아닌 글자이고(yg·nng 등) 그 상표·숫자의 사전 품목 단위가 하나뿐일 때,
  알려진 오독(UNIT_MISREADINGS)이거나 보험코드가 그 품목이면 사전 단위 글자로 바꾼다. mg·μg처럼 맞는 단위는 건드리지 않는다.
- R3 나머지 낱말: 같은 상표·숫자·단위의 사전 품목 중 거리 1인 낱말이 정확히 하나일 때만 고친다 ('점인액' → '점안액').

안전장치 (의료 정보라 확실할 때만 고친다)
- 함량 숫자는 절대 바꾸지 않는다. 숫자가 다른 품목으로는 고치지 않고, 나머지 낱말 속 숫자도 바뀌면 고치지 않는다.
- 사전 이름 앞부분에 그대로 있으면 상표는 고치지 않는다. 후보가 둘 이상이면 그대로 둔다. 상표가 4글자 미만이면 고치지 않는다.
- OCR 이름에 함량이 있으면 사전 품목의 함량과 맞아야 한다. 상표를 고칠 때 제형이 다르면 고치지 않는다.
- 처방전 보험코드 품목을 찾았는데 상표가 거리 3 이상이면 코드나 이름 중 무엇이 틀렸는지 모르니 고치지 않는다.
  코드가 사전에 없을 때만 이름으로 찾는다.
고친 약은 ocr_result_formatter가 신뢰도를 낮춰 확인 화면(S-04)에 노란 표시가 되게 하고, 원래 읽은 이름을 남긴다.

보정 근거 (NameCorrection, 2026-12-03 — 백엔드가 나중에 사전이 바뀌어도 그때의 근거로 확인 단계를 정하게)
- rules: 어느 비교로 고쳤는지. 상표와 단위를 함께 고치면 ('R1', 'R2')처럼 여러 개.
  보험코드 품목 안에서 거리 1로 고친 상표도 R1이다. 코드로 확인했는지는 rules가 아니라 code_confirmed로 본다.
- code_checked: 보험코드가 사전 품목을 가리켰는지 (코드로 후보를 좁혔는지).
- code_confirmed: 고친 이름에 맞는 사전 품목의 EDI 코드에 그 보험코드가 들어 있는지.
"""

from __future__ import annotations

import csv
import re
import unicodedata
from collections import defaultdict
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from ocr.hangul_jamo_distance import jamo_distance

DICTIONARY_PATH = Path(__file__).resolve().parent / "data" / "permit_drug_names.csv"
MIN_BRAND_LENGTH = 4
MAX_TYPO_DISTANCE = 1
# 보험코드로 품목이 확인될 때 상표에 허용하는 자음·모음 거리 (R4)
MAX_CODE_CONFIRMED_DISTANCE = 2

NUMBER_PATTERN = re.compile(r"\d+(?:\.\d+)?")
# 함량 숫자 바로 뒤의 단위 글자. 한글 단위는 오독('밀리그림')까지 한 덩어리로 잡는다.
UNIT_TOKEN_PATTERN = re.compile(r"마이크로그램|밀리그[램람림]?|밀리리터|그램|[A-Za-zμµ㎍㎎㎖ℓ]+|%")
# OCR이 단위를 잘못 읽은 글자 → 원래 단위 (STRENGTH_UNITS의 표준 이름). 3차 세트에서 본 것과 그 ASCII 표기.
UNIT_MISREADINGS = {
    "yg": "mcg",  # ㎍ (bag3_16)
    "ys": "mcg",  # ㎍ (rx3_16)
    "ug": "mcg",  # μ를 u로 적은 것
    "nng": "mg",  # rx3_05
    "rng": "mg",
    "밀리그림": "mg",  # 1차 rx 몬테루카스트·뮤코펙트
}

# R5에서 채울 수 있는 제형 낱말. 긴 낱말을 먼저 본다
RESTORABLE_FORM_WORDS = (
    "건조시럽",
    "연질캡슐",
    "현탁액",
    "점안액",
    "점이액",
    "시럽",
    "캡슐",
    "과립",
    "크림",
    "연고",
    "로션",
    "정",
)
# 이름 뒤 포장·농도 표기: '코미플루현탁용분말6mg/mL'의 '/mL'. '500/2.5밀리그램'의 '/'는 함량이라 남긴다
PACKAGE_TAIL = re.compile(r"(?<!\d)/.*$")

STRENGTH_PATTERN = re.compile(
    r"(\d+(?:\.\d+)?)\s*(밀리그램|밀리그람|mg|마이크로그램|mcg|μg|µg|밀리리터|ml|그램|g|%|iu)?", re.IGNORECASE
)
STRENGTH_UNITS = {
    "밀리그램": "mg",
    "밀리그람": "mg",
    "mg": "mg",
    "마이크로그램": "mcg",
    "mcg": "mcg",
    "μg": "mcg",
    "µg": "mcg",
    "밀리리터": "ml",
    "ml": "ml",
    "그램": "g",
    "g": "g",
    "%": "%",
    "iu": "iu",
}


def compare_key(text):
    """비교용 글자: 호환 문자(㎍ → μg)를 풀고 공백을 없앤다."""
    return re.sub(r"\s", "", unicodedata.normalize("NFKC", text or ""))


def split_brand_and_rest(name):
    """처음 나오는 숫자 앞까지(상표·제형 낱말)와 나머지(함량 등). '풀미코트레스풀0.5mg' → ('풀미코트레스풀', '0.5mg')"""
    found = re.search(r"\d", name or "")
    if not found:
        return name or "", ""
    return name[: found.start()], name[found.start() :]


def parse_strength(text):
    """처음 나오는 함량 → (숫자, 단위). 단위를 모르면 (숫자, None), 숫자가 없으면 None. '250밀리그람' → (250.0, 'mg')"""
    found = STRENGTH_PATTERN.search(unicodedata.normalize("NFKC", text or ""))
    if not found:
        return None
    unit = found.group(2)
    return float(found.group(1)), STRENGTH_UNITS.get(unit.lower()) if unit else None


def format_strength(strength):
    """(0.5, 'mg') → '0.5mg'. 사전 파일에 적는 모양 (parse_strength로 다시 읽힌다)."""
    if not strength:
        return ""
    number, unit = strength
    return f"{number:g}{unit or ''}"


def strengths_agree(read, listed):
    """OCR 함량이 있으면 사전 함량과 숫자가 같아야 하고, 단위를 둘 다 알면 단위도 같아야 한다."""
    if read is None:
        return True
    if listed is None:
        return False
    return read[0] == listed[0] and (read[1] is None or listed[1] is None or read[1] == listed[1])


def standard_unit(unit):
    """단위 글자 → STRENGTH_UNITS의 표준 이름. 단위가 아닌 글자('yg')는 None. '㎍' → 'mcg'"""
    return STRENGTH_UNITS.get(unicodedata.normalize("NFKC", unit or "").lower())


def unit_key(unit):
    """단위 비교용: 아는 단위는 표준 이름('㎍'·'μg' → 'mcg'), 모르는 글자는 그대로."""
    return standard_unit(unit) or compare_key(unit).lower()


def split_strength_part(rest):
    """함량 숫자부터 시작하는 글자 → (숫자, 단위, 나머지). '0.3%점인액' → ('0.3', '%', '점인액')"""
    number = NUMBER_PATTERN.match(rest or "")
    if not number:
        return None, "", rest or ""
    after = rest[number.end() :]
    unit = UNIT_TOKEN_PATTERN.match(after)
    unit_text = unit.group(0) if unit else ""
    return number.group(0), unit_text, after[len(unit_text) :]


def digits_of(text):
    return re.findall(r"\d", text or "")


def spelling_check_form(name):
    """제형 비교용. 뿌리기·흡입 낱말을 먼저 본다 ('분무용현탁액'은 시럽이 아니라 흡입·분무 약)."""
    from ocr.ocr_result_formatter import EXTERNAL_ETC_PATTERN, main_drug_name, match_dosage_form  # 순환 import 피하기

    main = main_drug_name(name)
    if EXTERNAL_ETC_PATTERN.search(main):
        return "ETC"
    return match_dosage_form(main)


def forms_agree(read_name, listed_name):
    read, listed = spelling_check_form(read_name), spelling_check_form(listed_name)
    return read is None or listed is None or read == listed


@dataclass(frozen=True)
class PermitDrugName:
    name: str  # 품목명 괄호 앞. '풀미코트레스퓰분무용현탁액0.5mg/2ml'
    strength: tuple[float, str | None] | None
    edi_codes: tuple[str, ...]
    class_name: str | None
    official_form: str | None = None  # 심평원 투여경로·제형 ('내복 LQ'). 소아 다빈도 성분 품목만 있다


@dataclass(frozen=True)
class NameCorrection:
    name: str
    corrected: bool
    items: tuple[PermitDrugName, ...] = field(default=())  # 고친 이름에 맞는 사전 품목
    rules: tuple[str, ...] = ()  # 고칠 때 쓴 규칙 ('R1'~'R5'). 고치지 않았으면 ()
    code_checked: bool = False  # 보험코드가 사전 품목을 가리켰는지
    code_confirmed: bool = False  # 고친 이름의 사전 품목 EDI 코드에 보험코드가 있는지


class PermitDrugNameDictionary:
    def __init__(self, entries):
        self.entries = list(entries)
        self.keys = [compare_key(e.name) for e in self.entries]
        self.by_edi = defaultdict(list)
        for entry in self.entries:
            for code in entry.edi_codes:
                self.by_edi[code].append(entry)
        self._prefix_index = {}
        self._strength_index = None
        self._product_words = None
        self._by_key = None

    def official_forms(self, name, insurance_code=None):
        """보험코드(있으면) 또는 이름이 똑같은 품목들의 심평원 투여경로·제형 집합. 모르는 품목이 섞이면 빈 집합.

        보험코드로 찾은 품목이 있으면 그것만 본다. 이름은 글자가 같은 것만 (비슷한 이름으로 짐작하지 않는다).
        """
        items = self.by_edi.get(insurance_code or "", [])
        if not items:
            if self._by_key is None:
                self._by_key = defaultdict(list)
                for key, entry in zip(self.keys, self.entries, strict=True):
                    self._by_key[key].append(entry)
            items = self._by_key.get(compare_key(name or ""), [])
        forms = {item.official_form for item in items}
        return set() if not forms or None in forms else forms

    def prefixes(self, length):
        """사전 이름 앞 length글자 → 그 품목들. 길이마다 한 번만 만든다."""
        if length not in self._prefix_index:
            index = defaultdict(list)
            for key, entry in zip(self.keys, self.entries, strict=True):
                if len(key) >= length:
                    index[key[:length]].append(entry)
            self._prefix_index[length] = index
        return self._prefix_index[length]

    def strength_parts(self):
        """(사전 상표, 함량 숫자) → [(품목, 단위 글자, 나머지)]. '토브렉스0.3%점안액' → ('토브렉스', '0.3'): '%', '점안액'"""
        if self._strength_index is None:
            index = defaultdict(list)
            for entry in self.entries:
                brand, rest = split_brand_and_rest(re.sub(r"\s", "", entry.name))
                number, unit, tail = split_strength_part(rest)
                if number:
                    index[(compare_key(brand), number)].append((entry, unit, tail))
            self._strength_index = index
        return self._strength_index

    def is_listed_product(self, name):
        """함량 숫자·단위를 뺀 이름 낱말이 사전 품목과 같은지. '토브렉스점안액' ↔ '토브렉스0.3%점안액'"""
        if self._product_words is None:
            self._product_words = {product_words(e.name) for e in self.entries}
        return product_words(name) in self._product_words

    def correct(self, name, insurance_code=None):
        """상표(R1·R4)를 먼저 고치고, 고친(또는 원래) 상표로 함량 뒤 단위(R2)·낱말(R3)을 고친다."""
        brand, rest = split_brand_and_rest(name or "")
        code = re.sub(r"\D", "", str(insurance_code or ""))
        code_items = self.by_edi.get(code, []) if code else []

        new_brand, brand_items, brand_rule = self.correct_brand(name or "", brand, rest, code_items)
        new_rest, rest_items, rest_rules = self.correct_strength_part(new_brand or compare_key(brand), rest, code_items)
        if new_brand is None and new_rest is None:
            if restored := self.restore_form(name or "", code_items):
                return NameCorrection(
                    restored, True, tuple(code_items), rules=("R5",), code_checked=True, code_confirmed=True
                )
            return NameCorrection(name, False, code_checked=bool(code_items))
        items = rest_items or brand_items
        return NameCorrection(
            (new_brand or brand) + (rest if new_rest is None else new_rest),
            True,
            items,
            rules=((brand_rule,) if brand_rule else ()) + rest_rules,
            code_checked=bool(code_items),
            code_confirmed=bool(code) and any(code in item.edi_codes for item in items),
        )

    def correct_brand(self, name, brand, rest, code_items):
        """R1·R4. (고친 상표, 그 상표와 맞는 사전 품목, 규칙). 고치지 않으면 (None, (), None)."""
        brand_key = compare_key(brand)
        if len(brand_key) < MIN_BRAND_LENGTH:
            return None, (), None
        # 읽은 이름이 이미 있는 약이면 상표를 바꾸지 않는다. 보험코드를 잘못 읽어 다른 약을 가리켜도
        # '토브렉스점안액'이 '토브라덱스점안액'(스테로이드 복합)으로 바뀌지 않게.
        if self.is_listed_product(name):
            return None, (), None

        if code_items:
            pool = defaultdict(list)
            for entry in code_items:
                key = compare_key(entry.name)
                if len(key) >= len(brand_key):
                    pool[key[: len(brand_key)]].append(entry)
        else:
            pool = self.prefixes(len(brand_key))

        if brand_key in pool:
            return None, (), None
        candidates = [p for p in pool if close_enough(brand_key, p)]
        if len(candidates) == 1:
            prefix = candidates[0]
            read_strength = parse_strength(rest)
            fitting = tuple(
                e for e in pool[prefix] if strengths_agree(read_strength, e.strength) and forms_agree(name, e.name)
            )
            if fitting:
                return prefix, fitting, "R1"
            return None, (), None
        if code_items:
            return self.correct_brand_by_code(name, brand_key, rest, code_items)
        return None, (), None

    def correct_brand_by_code(self, name, brand_key, rest, code_items):
        """R4: 보험코드 품목의 상표가 하나이고 자음·모음 거리 2 이하, 함량 숫자가 같을 때만 그 상표로 고친다."""
        brands = {compare_key(split_brand_and_rest(e.name)[0]) for e in code_items}
        if len(brands) != 1:
            return None, (), None
        listed = next(iter(brands))
        if listed == brand_key or len(listed) < MIN_BRAND_LENGTH:
            return None, (), None
        if jamo_distance(brand_key, listed, limit=MAX_CODE_CONFIRMED_DISTANCE) > MAX_CODE_CONFIRMED_DISTANCE:
            return None, (), None
        read_number = split_strength_part(rest)[0]
        fitting = tuple(
            e
            for e in code_items
            if (
                read_number is None
                or split_strength_part(split_brand_and_rest(compare_key(e.name))[1])[0] == read_number
            )
            and forms_agree(name, e.name)
        )
        if not fitting:
            return None, (), None
        return listed, fitting, "R4"

    def restore_form(self, name, code_items):
        """R5: 보험코드 품목 이름에서 제형 글자만 빠진 이름이면 그 품목 이름, 아니면 None."""
        key = compare_key(name)
        listed = {PACKAGE_TAIL.sub("", compare_key(e.name)) for e in code_items}
        if len(key) < MIN_BRAND_LENGTH or len(listed) != 1 or self.is_listed_product(name):
            return None
        full = next(iter(listed))
        missing = len(full) - len(key)
        if missing <= 0:
            return None
        for form in RESTORABLE_FORM_WORDS:
            if missing > len(form) or (missing == len(form) and not NUMBER_PATTERN.search(key)):
                continue
            for found in re.finditer(form, full):
                # 제형 낱말의 끝 글자들이 빠진 경우만: '시럽' → '시', '정375' → '375'
                if full[: found.end() - missing] + full[found.end() :] == key:
                    return full
        return None

    def correct_strength_part(self, brand_key, rest, code_items):
        """R2·R3. 함량 숫자는 그대로 두고 단위 글자·나머지 낱말만 사전 글자로 고친다.

        (고친 함량 뒤 글자, 맞는 사전 품목, 규칙들). 고치지 않으면 (None, (), ()).
        """
        number, unit, tail = split_strength_part(rest)
        if number is None or len(brand_key) < MIN_BRAND_LENGTH:
            return None, (), ()
        listed = self.strength_parts().get((brand_key, number), [])
        if not listed:
            return None, (), ()

        new_unit = self.correct_unit(unit, listed, code_items)
        unit_used = unit if new_unit is None else new_unit
        same_unit = [item for item in listed if unit_key(item[1]) == unit_key(unit_used)]
        new_tail = correct_tail(tail, same_unit)
        if new_unit is None and new_tail is None:
            return None, (), ()
        rules = (("R2",) if new_unit is not None else ()) + (("R3",) if new_tail is not None else ())

        tail_used = tail if new_tail is None else new_tail
        fitting = tuple(
            entry
            for entry, listed_unit, listed_tail in same_unit
            if compare_key(listed_tail).startswith(compare_key(tail_used))
        )
        return number + unit_used + tail_used, fitting, rules

    @staticmethod
    def correct_unit(unit, listed, code_items):
        """R2: 단위가 아닌 글자 → 사전 단위 글자. 사전 단위가 하나뿐이고, 알려진 오독이거나 보험코드가 그 품목일 때만."""
        if not unit or standard_unit(unit) is not None:
            return None
        listed_units = {standard_unit(listed_unit) for _, listed_unit, _ in listed}
        if len(listed_units) != 1 or None in listed_units:
            return None
        target = next(iter(listed_units))
        code_confirmed = any(entry in code_items for entry, _, _ in listed)
        if UNIT_MISREADINGS.get(unicodedata.normalize("NFKC", unit).lower()) != target and not code_confirmed:
            return None
        # 사전에 적힌 단위 글자를 그대로 쓴다 ('㎍'). 같은 단위를 여러 모양으로 적었으면 가장 흔한 것.
        spellings = [listed_unit for _, listed_unit, _ in listed]
        return max(sorted(set(spellings)), key=spellings.count)


def correct_tail(tail, same_unit):
    """R3: 함량·단위 뒤 낱말. 사전 품목의 같은 길이 앞부분 중 자음·모음 거리 1이 정확히 하나일 때만 고친다.
    낱말 속 숫자가 바뀌면 고치지 않는다 ('/5mL' → '/2mL' 금지)."""
    tail_key = compare_key(tail)
    if not tail_key:
        return None
    listed = {compare_key(listed_tail)[: len(tail_key)] for _, _, listed_tail in same_unit}
    if tail_key in listed:
        return None
    close = [
        t
        for t in listed
        if len(t) == len(tail_key) and digits_of(t) == digits_of(tail_key) and close_enough(tail_key, t)
    ]
    if len(close) != 1:
        return None
    return close[0]


def product_words(name):
    """함량 숫자·단위를 뺀 이름 낱말. '토브렉스0.3%점안액' → '토브렉스점안액'"""
    brand, rest = split_brand_and_rest(compare_key(name))
    return brand + split_strength_part(rest)[2]


def close_enough(read, listed):
    """같은 길이의 두 글자열이 자음·모음 1개 차이인지. 다른 글자가 3자리 이상이면 재지 않고 넘긴다."""
    if sum(a != b for a, b in zip(read, listed, strict=True)) > 2:
        return False
    return jamo_distance(read, listed, limit=MAX_TYPO_DISTANCE) == MAX_TYPO_DISTANCE


def load_permit_drug_names(path=DICTIONARY_PATH):
    """사전 파일 → PermitDrugName 목록. 파일이 없으면 빈 목록(교정하지 않음)."""
    if not Path(path).exists():
        return []
    with Path(path).open(encoding="utf-8", newline="") as f:
        return [
            PermitDrugName(
                name=row["name"],
                strength=parse_strength(row["strength"]),
                edi_codes=tuple(row["edi_codes"].split()),
                class_name=row["class_name"] or None,
                official_form=row.get("official_form") or None,
            )
            for row in csv.DictReader(f)
        ]


@lru_cache(maxsize=1)
def default_dictionary():
    return PermitDrugNameDictionary(load_permit_drug_names())


def official_forms_of(name, insurance_code=None):
    """PermitDrugNameDictionary.official_forms를 기본 사전으로."""
    return default_dictionary().official_forms(name, insurance_code)


def correct_drug_name(name, insurance_code=None):
    """약 이름 1개 → NameCorrection. 확실하지 않으면 원래 이름 그대로(corrected=False)."""
    return default_dictionary().correct(name, insurance_code)
