"""약 이름 오타 교정 (OCR이 자음·모음 하나를 잘못 읽은 이름을 허가정보 사전 이름으로 고친다).

    '풀미코트레스풀0.5mg' → '풀미코트레스퓰0.5mg'   (ㅜ → ㅠ)
    '멕시부펜시럽'        → '맥시부펜시럽'          (ㅔ → ㅐ)

사전은 식약처 허가정보에서 만든 ocr/data/permit_drug_names.csv다 (ocr/tools/build_permit_drug_name_dictionary.py).

비교 방법
- 이름을 함량 숫자 앞(상표+제형 낱말)과 나머지로 나눈다: '풀미코트레스풀' + '0.5mg'
- 앞부분을 사전 이름의 앞부분(같은 글자 수)과 자음·모음 거리로 비교한다.
  사전 이름이 '풀미코트레스퓰분무용현탁액0.5mg/2ml'처럼 길어도 앞 7글자 '풀미코트레스퓰'과 비교한다.
- 함량은 따로 맞춰 본다.

안전장치 (의료 정보라 확실할 때만 고친다)
- 사전 이름 앞부분에 그대로 있으면 고치지 않는다.
- 거리가 1인 사전 이름 앞부분이 정확히 하나일 때만 고친다. 둘 이상이면 그대로 둔다.
- 앞부분이 4글자 미만이면 고치지 않는다.
- OCR 이름에 함량이 있으면 사전 품목의 함량과 맞아야 한다. 제형이 다르면 고치지 않는다.
- 처방전처럼 보험코드가 있으면 그 코드의 사전 품목과 먼저 비교한다.
  코드 품목을 찾았는데 이름이 맞지 않으면(거리 2 이상) 코드나 이름 중 무엇이 틀렸는지 모르니 고치지 않는다.
  코드가 사전에 없을 때만 이름으로 찾는다.
고친 약은 ocr_result_formatter가 신뢰도를 낮춰 확인 화면(S-04)에 노란 표시가 되게 하고, 원래 읽은 이름을 남긴다.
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


@dataclass(frozen=True)
class NameCorrection:
    name: str
    corrected: bool
    items: tuple[PermitDrugName, ...] = field(default=())  # 고친 이름에 맞는 사전 품목


class PermitDrugNameDictionary:
    def __init__(self, entries):
        self.entries = list(entries)
        self.keys = [compare_key(e.name) for e in self.entries]
        self.by_edi = defaultdict(list)
        for entry in self.entries:
            for code in entry.edi_codes:
                self.by_edi[code].append(entry)
        self._prefix_index = {}

    def prefixes(self, length):
        """사전 이름 앞 length글자 → 그 품목들. 길이마다 한 번만 만든다."""
        if length not in self._prefix_index:
            index = defaultdict(list)
            for key, entry in zip(self.keys, self.entries, strict=True):
                if len(key) >= length:
                    index[key[:length]].append(entry)
            self._prefix_index[length] = index
        return self._prefix_index[length]

    def correct(self, name, insurance_code=None):
        unchanged = NameCorrection(name, False)
        brand, rest = split_brand_and_rest(name or "")
        brand_key = compare_key(brand)
        if len(brand_key) < MIN_BRAND_LENGTH:
            return unchanged

        code = re.sub(r"\D", "", str(insurance_code or ""))
        if code and self.by_edi.get(code):
            pool = defaultdict(list)
            for entry in self.by_edi[code]:
                key = compare_key(entry.name)
                if len(key) >= len(brand_key):
                    pool[key[: len(brand_key)]].append(entry)
        else:
            pool = self.prefixes(len(brand_key))

        if brand_key in pool:
            return unchanged
        candidates = [p for p in pool if close_enough(brand_key, p)]
        if len(candidates) != 1:
            return unchanged

        prefix = candidates[0]
        read_strength = parse_strength(rest)
        fitting = tuple(
            e for e in pool[prefix] if strengths_agree(read_strength, e.strength) and forms_agree(name, e.name)
        )
        if not fitting:
            return unchanged
        return NameCorrection(prefix + rest, True, fitting)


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
            )
            for row in csv.DictReader(f)
        ]


@lru_cache(maxsize=1)
def default_dictionary():
    return PermitDrugNameDictionary(load_permit_drug_names())


def correct_drug_name(name, insurance_code=None):
    """약 이름 1개 → NameCorrection. 확실하지 않으면 원래 이름 그대로(corrected=False)."""
    return default_dictionary().correct(name, insurance_code)
