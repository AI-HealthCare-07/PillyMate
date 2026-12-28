"""약봉투 복약안내에서 잘린 이름을 같은 봉투 영수증과 허가 사전으로 확인한다."""

import re
from bisect import bisect_right
from collections import defaultdict
from dataclasses import replace
from functools import lru_cache

from ocr.bag_guide_receipt_comparison import COMPARED_FIELDS, are_different_numbers, one_to_one_pairs
from ocr.drug_name_spelling_correction import (
    MIN_BRAND_LENGTH,
    STRENGTH_UNITS,
    NameCorrection,
    compare_key,
    correct_drug_name,
    default_dictionary,
)

# 'm'만 남으면 mg·mcg·ml 모두 후보이다. '밀리'도 밀리그램과 밀리리터를 구분할 수 없다.
UNIT_PREFIXES = defaultdict(set)
for spelling, unit in STRENGTH_UNITS.items():
    if unit not in {"mg", "mcg", "ml", "g"}:
        continue
    for length in range(1, len(spelling)):
        UNIT_PREFIXES[spelling[:length]].add(unit)

END_MARKS = re.compile(r"(?:…|\.{3}|_)+$")
UNIT = re.compile(r"(?<=\d)(" + "|".join(STRENGTH_UNITS) + ")")
PARTIAL_UNIT = re.compile(r"(?<=\d)(" + "|".join(UNIT_PREFIXES) + r")$")
STRENGTH = re.compile(r"(\d+(?:\.\d+)?)(mg|mcg|ml|g|%|iu)")


def name_key(name):
    from ocr.ocr_result_formatter import display_drug_name  # 순환 import 피하기

    key = END_MARKS.sub("", compare_key(display_drug_name(name)).lower())
    return UNIT.sub(lambda match: STRENGTH_UNITS[match[0]], key)


class TruncatedNameIndex:
    def __init__(self, entries):
        self.by_name = defaultdict(list)
        self.by_number = defaultdict(set)
        self.more_digits = set()
        for item in entries:
            key = name_key(item.name)
            # 사전 함량 칸에 '8시간'의 8이 들어가도 단위가 붙은 650mg을 남긴다.
            if strength := STRENGTH.search(key):
                item = replace(item, strength=(float(strength[1]), strength[2]))
            self.by_name[key].append(item)
            for match in STRENGTH.finditer(key):
                self.by_number[key[: match.start(2)]].add(key)
            for match in re.finditer(r"(?<=\d)\d", key):
                self.more_digits.add(key[: match.start()])
        self.sorted_names = sorted(self.by_name)

    def has_longer_name(self, key):
        """사전에 key로 시작하는 더 긴 이름이 있는지. '안플레임정' → '안플레임정200mg'"""
        following = bisect_right(self.sorted_names, key)
        return following < len(self.sorted_names) and self.sorted_names[following].startswith(key)

    def resolve(self, name, receipt_name):
        """영수증의 완전한 이름(R6)이나 숫자가 끝까지 보이는 단위 조각(R7)만 쓴다."""
        key = name_key(receipt_name or name)
        if not key or key[-1].isdigit():
            return None
        if receipt_name and key in self.by_name:
            # 영수증 이름도 함량 앞에서 잘렸을 수 있다. 더 긴 품목이 있으면 어느 함량인지 정하지 않는다.
            if self.has_longer_name(key):
                return None
            printed = END_MARKS.sub("", receipt_name).rstrip()
            return NameCorrection(printed, True, tuple(self.by_name[key]), rules=("R6",))
        partial = PARTIAL_UNIT.search(key)
        if not partial or partial.start() < MIN_BRAND_LENGTH:
            return None

        head = key[: partial.start()]
        units = tuple(UNIT_PREFIXES[partial[0]])
        items = tuple(
            item
            for candidate in self.by_number.get(head, ())
            if candidate.startswith(units, len(head))
            for item in self.by_name[candidate]
        )
        # 비교할 때 뗀 포장 표기까지 포함해 사전 이름이 하나여야 한다.
        if len({item.name for item in items}) != 1:
            return None
        rules = ("R6", "R7") if receipt_name else ("R7",)
        return NameCorrection(items[0].name, True, items, rules=rules)


@lru_cache(maxsize=1)
def default_index():
    return TruncatedNameIndex(default_dictionary().entries)


def receipt_hints(guide_drugs, receipt_drugs):
    """복약안내마다 (짝인 영수증 이름, 더 긴 이름이 있는지). 숫자는 짝을 거를 때만 쓴다."""
    from ocr.ocr_result_formatter import display_drug_name

    guide = {i: name_key(drug.get("명칭")) for i, drug in enumerate(guide_drugs)}
    receipt = {i: name_key(drug.get("명칭")) for i, drug in enumerate(receipt_drugs)}
    same = set(guide.values()) & set(receipt.values())
    remaining = {
        i: key
        for i, key in guide.items()
        if key not in same and len(key) >= MIN_BRAND_LENGTH and key not in default_index().by_name
    }
    longer = {i: key for i, key in receipt.items() if key not in same}
    pairs = one_to_one_pairs(remaining, longer, lambda a, b: b.startswith(a))

    hints = []
    for i, key in guide.items():
        has_longer = bool(key) and any(other != key and other.startswith(key) for other in receipt.values())
        receipt_name = None
        if i in pairs:
            drug = receipt_drugs[pairs[i]]
            if not any(are_different_numbers(guide_drugs[i].get(g), drug.get(r)) for _, g, r in COMPARED_FIELDS):
                receipt_name = display_drug_name(drug["명칭"])
        hints.append((receipt_name, has_longer))
    return hints


def guide_name_correction(name, receipt_name=None, has_longer=False):
    """기존 보정을 우선한다. 확정하지 못하면 이름 칸만 확인할지 함께 돌려준다."""
    spelling = correct_drug_name(name)
    if spelling.corrected or not name:
        return spelling, False
    index = default_index()
    key = name_key(name)
    if key in index.by_name:
        return spelling, False
    if correction := index.resolve(name, receipt_name):
        return correction, False
    truncated = has_longer or bool(PARTIAL_UNIT.search(key)) or key in index.more_digits
    return spelling, truncated
