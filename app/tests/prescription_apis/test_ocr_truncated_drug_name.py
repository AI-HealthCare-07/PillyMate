"""잘린 약 이름을 채우면 보호자가 이름을 고르고 허가 성분을 찾을 수 있다."""

from types import SimpleNamespace

import pytest

from app.services.guide.permit_ingredient_index import default_permit_index
from app.services.ocr_snapshot import name_review
from ocr.ocr_result_formatter import format_medicine_bag_result


@pytest.mark.parametrize("receipt", ["트라몰8시간서방정650m", "트라몰8시간서방정650mg"])
def test_review_and_permit_lookup(receipt):
    short = "트라몰8시간서방정6"
    result = format_medicine_bag_result(
        {"약품": [{"명칭": short, "신뢰도": 0.97}], "영수증": {"약품내역": [{"명칭": receipt}]}}
    )
    (med,) = result["medications"]
    assert name_review(SimpleNamespace(ocr_value_snapshot=med, insurance_code=None)) == ("required", "name_only")
    index = default_permit_index()
    ingredients, _, how = index.lookup({"name": med["name"]})
    assert how == "name"
    assert ingredients == {"아세트아미노펜"}
    assert index.lookup({"name": short})[2] == "none"
