"""검증: 검수 문서(drug_refs.json)가 처방된 허가 품목과 다른 품목에 '같은 제품'으로 붙는지 본다 (2026-12-10).

    uv run --group app --group dev python scripts/rag/check_reference_same_item.py > 결과.txt

타미플루캡슐75mg 처방에 30mg 문서가 같은 제품으로 붙어 30mg 보관법이 나가던 문제를 모든 약에서 센다.
같은 제품 판단은 가이드와 같은 Match.used_as_same_product를 쓴다. 고치기 전후 출력을 diff로 비교한다.

(a) 잘못 붙은 경우: 허가 품목 이름 전체 × 3가지 표기 중, 품목기준코드가 다른 문서에 같은 제품으로 붙은 것
    같은 품목 문서에 같은 제품으로 맞게 붙은 수도 함께 센다 (잘못 붙지 않게 된 약이 제 문서를 찾았는지 보려고).
(b) 바뀌는 것 확인용: 문서 key·별칭의 3가지 표기와 함량을 뗀 형태, 저장 세트의 약마다 한 줄
    출처 \\t 이름 \\t insurance_code \\t item_seq \\t method \\t 문서 key \\t used_as_same_product \\t 채운 성분
    채운 성분은 문서를 찾은 약만 계산한다 (문서가 없는 약은 식약처 API를 부를 수 있다).
"""

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from app.services.guide.drug_name_normalize import normalize_name  # noqa: E402
from app.services.guide.drug_reference import DrugRefIndex  # noqa: E402
from app.services.guide.permit_ingredient_index import default_permit_index  # noqa: E402
from app.services.guide.service import fill_missing_ingredients, references_and_guessed_ids  # noqa: E402

SAVED_SETS = ("expected_results", "expected_results_pediatric_3rd", "expected_results_pediatric_5th")
# 단위 낱말 → 기호. 이 순서로 바꾼다 ('그램'을 먼저 바꾸면 '밀리그램'이 '밀리g'가 된다)
# spellings와 이 표는 app/tests/guide/test_reference_same_item_real_data.py에도 같게 있다. 바꾸면 함께 바꾼다
UNIT_SYMBOLS = (("밀리그램", "mg"), ("밀리그람", "mg"), ("마이크로그램", "mcg"), ("그램", "g"), ("밀리리터", "mL"))


def spellings(item_name: str) -> set[str]:
    """허가 품목명 → 처방전에 나올 법한 표기 3가지: 그대로, 첫 '('·'/' 앞까지, 그 단위 낱말을 기호로."""
    head = re.split(r"[(/]", item_name, maxsplit=1)[0]
    symbol = head
    for word, unit in UNIT_SYMBOLS:
        symbol = symbol.replace(word, unit)
    return {s for s in (item_name, head, symbol) if s}


def wrong_same_product(index: DrugRefIndex) -> tuple[int, int, list[tuple[str, str, str, str]]]:
    """(a) → (넣어 본 이름 수, 같은 품목 문서에 맞게 붙은 수, [(약 이름, 약 품목기준코드, 붙은 문서 key, 문서 품목기준코드)])"""
    tried, right, wrong = 0, 0, []
    for item in index.permit.by_seq.values():
        for name in sorted(spellings(item.item_name)):
            tried += 1
            doc, m = index.find({"medication_id": 1, "name": name})
            if not (doc and m.used_as_same_product):
                continue
            doc_seq = str(doc.get("item_seq") or "")
            if doc_seq == item.item_seq:
                right += 1
            else:
                wrong.append((name, item.item_seq, doc["key"], doc_seq))
    return tried, right, sorted(wrong)


def doc_side_meds(index: DrugRefIndex) -> set[tuple[str, str, str, str]]:
    """문서 key·별칭의 3가지 표기(그대로, 괄호·'/' 앞까지, 단위 기호)와 함량을 뗀 형태 → {(출처, 이름, 보험코드, item_seq)}"""
    names = set()
    for d in index.drugs:
        for n in [d["key"], *d.get("names", [])]:
            names |= spellings(n) | {normalize_name(n)}
    return {("doc", n, "", "") for n in names if n}


def saved_set_meds() -> list[tuple[str, str, str, str]]:
    """저장 세트의 약 → [(폴더/파일명, 이름, 보험코드, item_seq)]. 같은 약이 여러 번 나오면 그대로 둔다."""
    rows = []
    for folder in SAVED_SETS:
        for path in sorted((ROOT / "ocr/tests" / folder).glob("*.json")):
            for med in json.loads(path.read_text(encoding="utf-8")).get("medications", []):
                rows.append(
                    (
                        f"{folder}/{path.name}",
                        med.get("name") or "",
                        str(med.get("insurance_code") or ""),
                        str(med.get("item_seq") or ""),
                    )
                )
    return rows


def describe(index: DrugRefIndex, source: str, name: str, code: str, seq: str) -> str:
    """(b)의 한 줄. 채운 성분은 가이드와 같은 references_and_guessed_ids + fill_missing_ingredients로 구한다.

    문서를 찾은 약만 계산한다: 그 약은 references_and_guessed_ids 안에서도 문서를 찾아 식약처 API를 부르지 않는다
    (index와 references_and_guessed_ids의 기본 색인은 같은 drug_refs.json·허가 CSV로 만든다).
    """
    med = {"medication_id": 1, "name": name}
    if code:
        med["insurance_code"] = code
    if seq:
        med["item_seq"] = seq
    doc, m = index.find(med)
    filled = ""
    if doc:  # 문서가 없으면 references_and_guessed_ids가 식약처 API를 부를 수 있어 계산하지 않는다
        refs, guessed = references_and_guessed_ids([med])
        filled = fill_missing_ingredients([med], refs, guessed)[0].get("ingredient") or ""
    return "\t".join([source, name, code, seq, m.method, m.key or "", str(m.used_as_same_product), filled])


def main() -> None:
    index = DrugRefIndex(permit=default_permit_index())

    tried, right, wrong = wrong_same_product(index)
    print(f"(a) 다른 품목 문서가 같은 제품으로 붙은 경우: {len(wrong)}건 (넣어 본 이름 {tried}개)")
    print(f"    같은 품목 문서가 같은 제품으로 붙은 경우: {right}건")
    for name, seq, key, doc_seq in wrong:
        print(f"  {name} ({seq}) → {key} ({doc_seq})")

    meds = sorted(doc_side_meds(index)) + saved_set_meds()
    lines = sorted(describe(index, *med) for med in meds)
    print(f"\n(b) 약마다 연결 ({len(lines)}줄)")
    print("출처\t이름\tinsurance_code\titem_seq\tmethod\t문서 key\tused_as_same_product\t채운 성분")
    for line in lines:
        print(line)


if __name__ == "__main__":
    main()
