"""약봉투 복약안내의 분류(pharmacy_info.category) 오타 교정. '흠입용 스테로이드' → '흡입용 스테로이드'

분류 목록은 ocr/data/bag_category_names.txt다 (ocr/tools/build_bag_category_list.py로 만든다).
목록에 없는 분류는 자음·모음 거리 1인 목록 값이 정확히 하나일 때만 고친다. 4글자 미만(공백 빼고)은 고치지 않는다.
약 이름 교정(drug_name_spelling_correction)과 같은 규칙이고, 고친 원래 값은 pharmacy_info.category_before_correction에 남는다.
분류는 복용량과 상관없어서 신뢰도는 낮추지 않는다.
"""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

from ocr.hangul_jamo_distance import jamo_distance

CATEGORY_LIST_PATH = Path(__file__).resolve().parent / "data" / "bag_category_names.txt"
MIN_CATEGORY_LENGTH = 4
MAX_TYPO_DISTANCE = 1


def category_key(text):
    return re.sub(r"\s", "", text or "")


class BagCategoryList:
    def __init__(self, categories):
        self.by_key = {category_key(c): c for c in categories if category_key(c)}

    def correct(self, category):
        """분류 1개 → (값, 고쳤는지). 확실하지 않으면 원래 값 그대로."""
        key = category_key(category)
        if not key or key in self.by_key or len(key) < MIN_CATEGORY_LENGTH:
            return category, False
        close = [c for k, c in self.by_key.items() if jamo_distance(key, k, limit=MAX_TYPO_DISTANCE) == 1]
        if len(close) != 1:
            return category, False
        return close[0], True


def load_bag_categories(path=CATEGORY_LIST_PATH):
    """한 줄에 분류 하나. '#'으로 시작하는 줄은 설명. 파일이 없으면 빈 목록(교정하지 않음)."""
    if not Path(path).exists():
        return []
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    return [line.strip() for line in lines if line.strip() and not line.startswith("#")]


@lru_cache(maxsize=1)
def default_category_list():
    return BagCategoryList(load_bag_categories())


def correct_bag_category(category):
    return default_category_list().correct(category)
