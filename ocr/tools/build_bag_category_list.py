"""약봉투 분류 목록(ocr/data/bag_category_names.txt)을 만든다. 샘플 응답이나 허가정보가 바뀌면 다시 돌린다.

    uv run python -m ocr.tools.build_bag_category_list

모으는 곳
1) 저장한 약봉투 CLOVA 응답의 복약안내 '분류' 값 (파서 결과 그대로, 교정 전)
   - tests/clova_responses/bag_*.json (1·2차 샘플 15장)
   - tests/clova_responses_pediatric_3rd/bag*.json (3차 소아청소년 25장. 21종 모두 생성 스크립트 원문과 같음을 확인)
2) 약 이름 사전(ocr/data/permit_drug_names.csv)의 class_name ('[01310]부신호르몬제' → '부신호르몬제')
   2026-11-30 기준 허가정보 CSV의 CLASS_NAME이 모두 비어 있어 지금은 1)만 들어간다.
사진과 대조해 OCR 오타로 확인한 값은 목록에 넣지 않고, 사진에 인쇄된 값을 넣는다 (CONFIRMED_MISREADS).
"""

import csv
import json
import re
from pathlib import Path

from ocr import medicine_bag_parser
from ocr.bag_category_spelling_correction import CATEGORY_LIST_PATH
from ocr.drug_name_spelling_correction import DICTIONARY_PATH

TESTS_DIR = Path(__file__).resolve().parent.parent / "tests"
RESPONSES_DIRS = (TESTS_DIR / "clova_responses", TESTS_DIR / "clova_responses_pediatric_3rd")
# OCR이 읽은 값 → 사진에 인쇄된 값 (사진을 직접 보고 확인한 것만)
CONFIRMED_MISREADS = {
    "흠입용 스테로이드": "흡입용 스테로이드",  # bag_10_photo 풀미코트레스퓰
}


def categories_from_saved_responses(responses_dirs=RESPONSES_DIRS):
    found = set()
    for path in sorted(p for d in responses_dirs for p in d.glob("bag*.json")):
        saved = json.loads(path.read_text(encoding="utf-8"))
        for drug in medicine_bag_parser.parse(saved["fields"]).get("약품") or []:
            category = (drug.get("분류") or "").strip()
            if category:
                found.add(CONFIRMED_MISREADS.get(category, category))
    return found


def categories_from_permit_classes(dictionary_path=DICTIONARY_PATH):
    if not Path(dictionary_path).exists():
        return set()
    with Path(dictionary_path).open(encoding="utf-8", newline="") as f:
        return {re.sub(r"^\[\d+\]", "", row["class_name"]).strip() for row in csv.DictReader(f) if row["class_name"]}


def main():
    categories = sorted(categories_from_saved_responses() | categories_from_permit_classes())
    header = [
        "# 약봉투 분류 목록 — ocr/tools/build_bag_category_list.py로 만든다. 손으로 고치지 말 것.",
        "# 출처: 샘플 약봉투 응답의 분류(사진으로 확인한 오타는 인쇄된 값으로) + 허가정보 class_name",
    ]
    CATEGORY_LIST_PATH.write_text("\n".join([*header, *categories]) + "\n", encoding="utf-8")
    print(f"{len(categories)}개 분류 → {CATEGORY_LIST_PATH}")


if __name__ == "__main__":
    main()
