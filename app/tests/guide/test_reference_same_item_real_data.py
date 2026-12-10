"""실제 데이터(drug_refs.json + 허가 CSV)로 참고 문서가 다른 허가 품목에 '같은 제품'으로 붙지 않는지 본다.

타미플루캡슐75mg 처방에 30mg 문서가 같은 제품으로 붙어 30mg 보관법이 나가던 문제 (2026-12-10).
한 약만 고치지 않고, 검수 문서와 이름이 겹치는 모든 허가 품목을 넣어 확인한다.
측정 스크립트 scripts/rag/check_reference_same_item.py의 (a)와 같은 표기를 쓴다.
"""

import re
from collections import defaultdict

import pytest

from app.services.guide.drug_name_normalize import normalize_name
from app.services.guide.drug_reference import DrugRefIndex
from app.services.guide.permit_ingredient_index import default_permit_index, name_key

# 단위 낱말 → 기호. 이 순서로 바꾼다 ('그램'을 먼저 바꾸면 '밀리그램'이 '밀리g'가 된다)
# spellings와 이 표는 scripts/rag/check_reference_same_item.py에도 같게 있다. 바꾸면 함께 바꾼다
UNIT_SYMBOLS = (("밀리그램", "mg"), ("밀리그람", "mg"), ("마이크로그램", "mcg"), ("그램", "g"), ("밀리리터", "mL"))


def spellings(item_name: str) -> set[str]:
    """허가 품목명 → 처방전에 나올 법한 표기 3가지: 그대로, 첫 '('·'/' 앞까지, 그 단위 낱말을 기호로."""
    head = re.split(r"[(/]", item_name, maxsplit=1)[0]
    symbol = head
    for word, unit in UNIT_SYMBOLS:
        symbol = symbol.replace(word, unit)
    return {s for s in (item_name, head, symbol) if s}


@pytest.fixture(scope="module")
def index():
    return DrugRefIndex(permit=default_permit_index())  # 허가 CSV 로드에 1초쯤 걸려 한 번만 만든다


def _candidates(index):
    """검수 문서마다, 그 문서와 이름이 겹치지만 품목기준코드가 다른 허가 품목들 → [(문서, 허가 품목)]."""
    by_name_key, by_normalized = defaultdict(list), defaultdict(list)
    for it in index.permit.by_seq.values():
        by_name_key[name_key(it.item_name)].append(it)
        for spelled in {normalize_name(s) for s in spellings(it.item_name)}:  # '75밀리그램'·'75mg' 표기 모두
            by_normalized[spelled].append(it)
    out = []
    for doc in index.drugs:
        doc_item = index.permit.by_seq.get(str(doc.get("item_seq") or ""))
        if not doc_item:
            continue
        found = list(by_name_key[name_key(doc_item.item_name)])  # (a) 문서 품목명과 name_key가 같은 품목
        # (b) 품목명 표기의 normalize_name이 문서 이름·별칭 키와 같은 품목 (별칭에서 생긴 키까지)
        for n in {normalize_name(n) for n in [doc["key"], *doc.get("names", [])]}:
            found += by_normalized[n]
        out += [(doc, it) for it in {it.item_seq: it for it in found}.values() if it.item_seq != doc_item.item_seq]
    return out


def test_no_reviewed_document_is_same_product_for_another_permit_item(index):
    """검수 문서와 함량·품목만 다른 허가 품목 이름이 그 문서에 '같은 제품'으로 붙지 않는다 (타미플루캡슐75mg → 30mg 문서)."""
    candidates = _candidates(index)
    # 처음 문제(타미플루캡슐75밀리그램 → 30mg 문서)가 후보에 있어야 한다. 빠지면 이 테스트는 그 문제를 확인하지 않는다
    assert any(item.item_seq == "200008798" for _, item in candidates)
    wrong = set()
    for _, item in candidates:
        for name in spellings(item.item_name):
            doc, m = index.find({"medication_id": 1, "name": name})
            if doc and str(doc.get("item_seq") or "") != item.item_seq and m.used_as_same_product:
                wrong.add((name, doc["key"]))
    assert sorted(wrong) == []


def test_name_with_undecidable_strength_is_not_same_product(index):
    """처방된 함량의 품목을 정할 수 없는 이름(타미플루캡슐 → 30·45·75mg)은 어느 문서에도 '같은 제품'으로 붙지 않는다."""
    names = sorted(k for k in index.by_name if index.permit.lookup({"name": k})[2] == "name_strength_unknown")
    assert names  # 대상이 비면 이 테스트는 아무것도 확인하지 않는다
    assert [n for n in names if index.find({"medication_id": 1, "name": n})[1].used_as_same_product] == []
