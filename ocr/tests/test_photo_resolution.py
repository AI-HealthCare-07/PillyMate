"""같은 약봉투를 화소 수만 다르게 찍어도 결과가 같은지 확인한다.

CLOVA는 사진의 화소 좌표를 그대로 돌려준다. 칸 경계를 고정 픽셀로 정하면 화소가 많은 휴대폰 원본에서
주의사항이 보관 칸에 섞이거나 1회 양, 횟수, 일수가 빈다.
"""

import json
import math
from pathlib import Path

import pytest

from ocr.medicine_bag_parser import parse
from ocr.ocr_pipeline import PILL_BAG, PRESCRIPTION, build_result_from_fields
from ocr.tests.fake_clova_fields import (
    fake_field,
    fake_medicine_bag_fields,
    fake_prescription_fields,
    rotate_fields,
    scale_fields,
)
from ocr.text_layout_utils import to_boxes

RATIOS = (0.5, 1.5, 2, 2.6, 3.5)
SAVED_RESPONSES = sorted(Path(__file__).resolve().parent.glob("clova_responses*/*.json"))


def bag_with_words_left_of_headers():
    """아래 줄 글자가 칸 머리글이나 첫 줄보다 조금 왼쪽에서 시작하는 약봉투 (실제 약봉투의 가운데 맞춤 칸)."""
    return [
        *fake_medicine_bag_fields(),
        # 약 1의 주의사항 둘째 줄: 첫 단어의 가운데가 '주의사항' 머리글 왼쪽 끝보다 20px 왼쪽이다.
        fake_field("알코올류", 1204, 280),
        fake_field("금지", 1262, 280),
        # 약 2의 복용법 둘째 줄: 첫 줄보다 6px 왼쪽에서 시작한다.
        fake_field("1일최대4회", 1034, 360),
    ]


def test_bag_columns_at_original_resolution():
    first, second, _ = parse(bag_with_words_left_of_headers())["약품"]

    assert (first["보관"], first["주의사항"]) == ("냉장 보관", "설사시 알코올류 금지")
    assert (second["복용법"], second["효능"]) == ("5mL씩 필요시 1일최대4회", None)


@pytest.mark.parametrize("ratio", RATIOS)
@pytest.mark.parametrize("degrees", [0, -0.59, 2, 90])
def test_bag_result_does_not_depend_on_resolution(ratio, degrees):
    fields = rotate_fields(bag_with_words_left_of_headers(), math.radians(degrees))

    scaled = scale_fields(fields, ratio)

    assert parse(scaled) == parse(fields)
    assert build_result_from_fields(scaled, PILL_BAG) == build_result_from_fields(fields, PILL_BAG)


@pytest.mark.parametrize("ratio", RATIOS)
def test_prescription_result_does_not_depend_on_resolution(ratio):
    fields = fake_prescription_fields()

    scaled = build_result_from_fields(scale_fields(fields, ratio), PRESCRIPTION)

    assert scaled == build_result_from_fields(fields, PRESCRIPTION)


@pytest.mark.parametrize("ratio", (1, *RATIOS))
def test_skew_ignores_close_words_at_any_resolution(ratio):
    """가까이 붙은 글자끼리는 좌표가 정수로 반올림돼 기울기가 0으로 보인다. 화소가 많아도 기울기 계산에서 빼야 한다."""
    line = [fake_field("가", 40 + 15 * i, 100) for i in range(30)]
    line += [fake_field("약이름", 530 + 150 * i, 100) for i in range(6)]
    tilted = rotate_fields(line, math.radians(-0.59))
    for field in tilted:
        for vertex in field["boundingPoly"]["vertices"]:
            vertex.update(x=round(vertex["x"]), y=round(vertex["y"]))

    boxes = to_boxes(scale_fields(tilted, ratio))

    assert max(b.cy for b in boxes) - min(b.cy for b in boxes) < 0.2 * boxes[0].h


@pytest.mark.parametrize("path", SAVED_RESPONSES, ids=lambda path: f"{path.parent.name}/{path.stem}")
def test_saved_response_does_not_depend_on_resolution(path):
    saved = json.loads(path.read_text(encoding="utf-8"))
    original = build_result_from_fields(saved["fields"], saved["source_type"])

    for ratio in (0.5, 3.5):
        assert build_result_from_fields(scale_fields(saved["fields"], ratio), saved["source_type"]) == original
