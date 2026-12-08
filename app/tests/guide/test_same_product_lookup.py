"""'처방된 그 제품인가' 판단을 한 기준(permit_ingredient_index.is_same_product_lookup)으로 맞춘다 (2026-12-03, PR #88과 합쳐 본 점검).

보호자가 고른 제품(item_seq)이 허가 색인에 없으면 lookup이 보험코드·이름으로 넘어간다. 그때 찾은 품목은 고른 제품과 다를 수 있다.
복합제 성분 key(service.permit_combination_ingredient)는 이 경우를 같은 제품으로 보지 않았지만,
검수 전 정보·첨가제 허가정보(unreviewed_drug_reference.target_item)와 검수 문서의 같은 제품 표시(drug_reference._permit_lookup)는
같은 제품으로 봐서, 다른 제품의 보관법·첨가제 정보가 붙을 수 있었다.
"""

from __future__ import annotations

import json

import pytest

from app.services.guide.drug_reference import DrugRefIndex, build_references_with_report
from app.services.guide.permit_ingredient_index import (
    PermitIngredientIndex,
    PermitItem,
    ingredient_set,
    is_same_product_lookup,
)
from app.services.guide.unreviewed_drug_reference import target_item

ACETAMINOPHEN = ingredient_set("[M040353]아세트아미노펜")


@pytest.fixture
def permit():
    """보험코드 111111111은 챔프시럽(11). 보호자가 고른 99는 허가 색인에 없는 품목."""
    return PermitIngredientIndex(
        [
            PermitItem("11", "챔프시럽(아세트아미노펜)", ACETAMINOPHEN, ("111111111",)),
            PermitItem("13", "세토펜현탁액(아세트아미노펜)", ACETAMINOPHEN, ("333333333",)),
        ]
    )


@pytest.mark.parametrize(
    ("med", "how", "same"),
    [
        ({"item_seq": "11"}, "seq", True),  # 고른 제품으로 찾음
        ({"item_seq": "99"}, "code", False),  # 고른 제품을 못 찾고 보험코드로 넘어감
        ({"item_seq": "99"}, "name", False),
        ({"item_seq": " "}, "code", True),  # 빈 칸은 고르지 않은 것
        ({}, "code", True),
        ({}, "name", True),
        ({}, "name_strength_unknown", False),  # 이름은 같지만 처방된 함량의 품목을 정할 수 없음
        ({}, "stem", False),  # 상표로 찾은 후보는 여러 회사 제품이 섞인다
        ({}, "contains", False),
        ({}, "bracket", False),
    ],
)
def test_is_same_product_lookup(med, how, same):
    assert is_same_product_lookup(med, how) is same


def test_target_item_without_picked_product_by_insurance_code_is_same(permit):
    item, same = target_item({"name": "챔프시럽", "insurance_code": "111111111"}, permit)
    assert (item.item_seq, same) == ("11", True)


def test_target_item_picked_product_missing_from_index_is_not_same(permit):
    """보호자가 고른 99를 색인에서 못 찾고 보험코드로 챔프시럽(11)을 찾으면, 문서는 쓰되 같은 제품으로 보지 않는다.
    PR #88의 첨가제 확인은 같은 제품일 때만 그 품목의 첨가제를 쓰므로 '확인 못 함' 안내로 간다."""
    item, same = target_item({"name": "챔프시럽", "insurance_code": "111111111", "item_seq": "99"}, permit)
    assert (item.item_seq, same) == ("11", False)


def _doc(name: str, item_seq: str, storage: str) -> dict:
    """test_drug_reference._doc과 같은 모양."""
    return {
        "key": name,
        "names": [name],
        "ingredient": "",
        "dosage_forms": ["시럽"],
        "item_seq": item_seq,
        "efficacy": f"{name} 효능",
        "cautions": f"{name} 주의",
        "source": {"name": "시험"},
        "status": "done",
        "storage": storage,
    }


def test_reviewed_doc_of_other_product_is_not_marked_same_when_picked_product_is_missing(tmp_path, permit):
    """검수 문서도 같은 기준: 고른 99를 못 찾고 보험코드로 찾은 챔프시럽(11) 문서는 '다른 제품'으로 요약한다 (보관법 빠짐)."""
    path = tmp_path / "drug_refs.json"
    path.write_text(json.dumps({"drugs": [_doc("챔프시럽", "11", "실온 보관")]}, ensure_ascii=False), encoding="utf-8")
    med = {"medication_id": 1, "name": "챔프시럽", "insurance_code": "111111111", "item_seq": "99"}
    refs, report = build_references_with_report([med], DrugRefIndex(path, permit=permit))
    assert report[0].key == "챔프시럽"
    assert not report[0].same_product
    assert "보관:" not in refs[1]


FEXOFENADINE = ingredient_set("[M1]펙소페나딘염산염")


@pytest.fixture
def allegra():
    return PermitIngredientIndex(
        [
            PermitItem("199801016", "알레그라정120밀리그람(펙소페나딘염산염)", FEXOFENADINE, ()),
            PermitItem("200001279", "알레그라정180밀리그람(펙소페나딘염산염)", FEXOFENADINE, ()),
            PermitItem("200100865", "알레그라정30밀리그람(펙소페나딘염산염)", FEXOFENADINE, ()),
        ]
    )


def test_target_item_by_name_uses_same_strength(allegra):
    """이름으로 찾은 약은 함량이 같은 품목만 같은 제품이다 (5차 15번 알레그라 약봉투, P2)."""
    item, same = target_item({"name": "알레그라정30밀리그람"}, allegra)
    assert (item.item_seq, same) == ("200100865", True)


def test_target_item_by_name_without_strength_is_not_same(allegra):
    assert target_item({"name": "알레그라정"}, allegra)[1] is False
