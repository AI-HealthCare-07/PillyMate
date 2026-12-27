"""식약처 허가정보 CSV → 약 이름 사전(ocr/data/permit_drug_names.csv). 허가정보가 바뀌면 다시 돌린다.

    uv run python -m ocr.tools.build_permit_drug_name_dictionary            # 기본: app/data/drug_permit.csv
    uv run python -m ocr.tools.build_permit_drug_name_dictionary --permit-csv 다른/경로.csv

ocr 패키지는 app 코드를 import하지 않으므로, 허가정보에서 필요한 칸만 뽑아 ocr/ 안에 파일로 둔다.
- name:       품목명 괄호·대괄호 앞 ('풀미코트레스퓰분무용현탁액0.5mg/2ml(부데소니드(미분화))' → '풀미코트레스퓰분무용현탁액0.5mg/2ml')
- strength:   이름에 적힌 첫 함량 ('0.5mg'). 없으면 빈칸
- edi_codes:  보험코드(EDI) 공백으로 구분. 없으면 빈칸
- class_name: 약효 분류 ('[01310]부신호르몬제'). 약봉투 분류 교정(O3)에 쓴다
- official_form: 심평원 주성분코드의 투여경로·제형 ('내복 LQ'). app/data/pediatric_drug_ranking_2025.csv(소아 다빈도 성분)에
  품목기준코드가 있는 품목만 채운다. 이름만으로 제형을 정하지 못하는 '~액' 약을 먹는 물약인지 확인하는 데 쓴다
  (ocr_result_formatter.official_dosage_form). 한 품목이 두 제형에 걸려 있으면 비운다.
같은 명령으로 질에 넣는 약과 이름이 비슷한 먹는 약 목록(ocr/data/vaginal_medicine_names.csv)도 만든다.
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
from ocr.vaginal_medicine_names import VAGINAL_LIST_PATH, looks_vaginal, vaginal_mark

APP_DATA = Path(__file__).resolve().parents[2] / "app" / "data"
DEFAULT_PERMIT_CSV = APP_DATA / "drug_permit.csv"
DEFAULT_RANKING_CSV = APP_DATA / "pediatric_drug_ranking_2025.csv"
COLUMNS = ("name", "strength", "edi_codes", "class_name", "official_form")


def official_forms_by_item_seq(ranking_csv):
    """소아 다빈도 성분 표 → {품목기준코드: '투여경로 제형코드'}. 두 제형에 걸린 품목은 뺀다."""
    forms = {}
    with Path(ranking_csv).open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            form = f"{row['투여경로'].strip()} {row['제형코드'].strip()}"
            for item_seq in (row.get("품목기준코드") or "").split():
                forms.setdefault(item_seq, set()).add(form)
    return {item_seq: next(iter(found)) for item_seq, found in forms.items() if len(found) == 1}


def dictionary_row_from_permit_row(row, official_forms=None):
    """허가정보 한 줄 → 사전 한 줄. 취소된 품목이거나 이름이 없으면 None.

    official_forms: official_forms_by_item_seq 결과. 없으면 official_form을 비운다.
    """
    if (row.get("CANCEL_DATE") or "").strip():
        return None
    # 화면 이름(ocr_result_formatter.main_drug_name)과 같은 곳에서 자른다: '(' '[' (전각 포함)
    name = re.split(r"[(\[（［]", row.get("ITEM_NAME") or "", maxsplit=1)[0].strip()
    if not name:
        return None
    return {
        "name": name,
        "strength": format_strength(parse_strength(split_brand_and_rest(name)[1])),
        "edi_codes": " ".join(re.findall(r"\d{9}", row.get("EDI_CODE") or "")),
        "class_name": (row.get("CLASS_NAME") or "").strip(),
        "official_form": (official_forms or {}).get((row.get("ITEM_SEQ") or "").strip(), ""),
    }


def build_dictionary(permit_csv, output, ranking_csv=DEFAULT_RANKING_CSV):
    official_forms = official_forms_by_item_seq(ranking_csv)
    with Path(permit_csv).open(encoding="utf-8-sig", newline="") as f:
        rows = [r for r in (dictionary_row_from_permit_row(row, official_forms) for row in csv.DictReader(f)) if r]
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    return len(rows)


def build_vaginal_list(permit_csv, output=VAGINAL_LIST_PATH):
    """허가정보 → '질정'이 든 약 목록. mark: Y 질에 넣는 약, N 먹는 약, 빈칸 ATC 코드가 없어 모름."""
    rows = []
    with Path(permit_csv).open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            found = dictionary_row_from_permit_row(row)
            if not found:
                continue
            mark = vaginal_mark(found["name"], row.get("ATC_CODE"))
            if mark or looks_vaginal(found["name"]):
                rows.append({"name": found["name"], "edi_codes": found["edi_codes"], "mark": mark})
    with output.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=("name", "edi_codes", "mark"), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    return len(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--permit-csv", type=Path, default=DEFAULT_PERMIT_CSV)
    parser.add_argument("--ranking-csv", type=Path, default=DEFAULT_RANKING_CSV)
    parser.add_argument("--output", type=Path, default=DICTIONARY_PATH)
    args = parser.parse_args()
    count = build_dictionary(args.permit_csv, args.output, args.ranking_csv)
    print(f"{count}개 품목 → {args.output}")
    print(f"{build_vaginal_list(args.permit_csv)}개 품목 → {VAGINAL_LIST_PATH}")


if __name__ == "__main__":
    main()
