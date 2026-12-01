"""식약처 허가정보 CSV → 약 이름 사전(ocr/data/permit_drug_names.csv). 허가정보가 바뀌면 다시 돌린다.

    uv run python -m ocr.tools.build_permit_drug_name_dictionary            # 기본: app/data/drug_permit.csv
    uv run python -m ocr.tools.build_permit_drug_name_dictionary --permit-csv 다른/경로.csv

ocr 패키지는 app 코드를 import하지 않으므로, 허가정보에서 필요한 칸만 뽑아 ocr/ 안에 파일로 둔다.
- name:       품목명 괄호 앞 ('풀미코트레스퓰분무용현탁액0.5mg/2ml(부데소니드(미분화))' → '풀미코트레스퓰분무용현탁액0.5mg/2ml')
- strength:   이름에 적힌 첫 함량 ('0.5mg'). 없으면 빈칸
- edi_codes:  보험코드(EDI) 공백으로 구분. 없으면 빈칸
- class_name: 약효 분류 ('[01310]부신호르몬제'). 약봉투 분류 교정(O3)에 쓴다
허가가 취소된 품목(CANCEL_DATE가 있는 것)은 뺀다.
"""

import argparse
import csv
import re
from pathlib import Path

from ocr.drug_name_spelling_correction import (
    DICTIONARY_PATH,
    format_strength,
    parse_strength,
    split_brand_and_rest,
)

DEFAULT_PERMIT_CSV = Path(__file__).resolve().parents[2] / "app" / "data" / "drug_permit.csv"
COLUMNS = ("name", "strength", "edi_codes", "class_name")


def dictionary_row_from_permit_row(row):
    """허가정보 한 줄 → 사전 한 줄. 취소된 품목이거나 이름이 없으면 None."""
    if (row.get("CANCEL_DATE") or "").strip():
        return None
    name = re.split(r"[(（]", row.get("ITEM_NAME") or "", maxsplit=1)[0].strip()
    if not name:
        return None
    return {
        "name": name,
        "strength": format_strength(parse_strength(split_brand_and_rest(name)[1])),
        "edi_codes": " ".join(re.findall(r"\d{9}", row.get("EDI_CODE") or "")),
        "class_name": (row.get("CLASS_NAME") or "").strip(),
    }


def build_dictionary(permit_csv, output):
    with Path(permit_csv).open(encoding="utf-8-sig", newline="") as f:
        rows = [r for r in (dictionary_row_from_permit_row(row) for row in csv.DictReader(f)) if r]
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    return len(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--permit-csv", type=Path, default=DEFAULT_PERMIT_CSV)
    parser.add_argument("--output", type=Path, default=DICTIONARY_PATH)
    args = parser.parse_args()
    count = build_dictionary(args.permit_csv, args.output)
    print(f"{count}개 품목 → {args.output}")


if __name__ == "__main__":
    main()
