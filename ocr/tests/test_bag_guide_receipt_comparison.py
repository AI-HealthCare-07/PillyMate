"""약봉투 복약안내와 영수증의 숫자 대조: 다르면 그 칸만 '확인 필요'로 만들고 값은 바꾸지 않는다.

저장된 약봉투 85장에서 걸리는 칸은 2차 bag2_16 하나다 (둘 다 1.5로 인쇄됐는데 영수증을 15로 읽음).
"""

import json

import pytest

from ocr import medicine_bag_parser
from ocr.bag_guide_receipt_comparison import receipt_mismatched_fields
from ocr.ocr_pipeline import build_result_from_fields
from ocr.ocr_result_formatter import format_medicine_bag_result
from ocr.tools.check_parser_accuracy import ALL_SETS, BAG_ONLY_SETS, TESTS_DIR


def guide(name, dose=None, count=None, days=None):
    return {"명칭": name, "1회용량": dose, "1일횟수": count, "일수": days}


def receipt(name, dose=None, count=None, days=None):
    return {"명칭": name, "투약량": dose, "횟수": count, "일수": days}


@pytest.mark.parametrize(
    ("guides", "receipts", "expected"),
    [
        # 복약안내 쪽이 틀린 경우
        ([guide("레보세티리진정5mg", 25, 3, 10)], [receipt("레보세티리진정5mg", 0.25, None, 10)], [{"dose_per_time"}]),
        # 영수증 쪽이 틀려도 묻는다 (bag2_16)
        ([guide("비오플250산", 1.5)], [receipt("비오플250산", 15)], [{"dose_per_time"}]),
        # 횟수·일수
        ([guide("지르텍시럽", 2, 3, 4)], [receipt("지르텍사럽", 2, 2, 14)], [{"daily_count", "total_days"}]),
        ([guide("지르텍시럽", 2, 3, 4)], [receipt("지르텍시럽", 2, 2, 4)], [{"daily_count"}]),
        # 같으면 묻지 않는다
        ([guide("지르텍시럽", 2.0, 3, 5)], [receipt("지르텍시럽", 2, 3, 5)], [set()]),
        # 연고 '적당량'
        ([guide("후시딘연고", "적당량", 2, 7)], [receipt("후시딘연고", 1, 2, 7)], [set()]),
        # 필요시 약의 빈칸
        ([guide("세토펜현탁액", 5)], [receipt("세토펜현탁액", 5, 2, 3)], [set()]),
        # 영수증에 없는 약, 영수증 표를 못 읽은 봉투
        ([guide("락토엔큐산", 67)], [receipt("지르텍시럽", 2)], [set()]),
        ([guide("락토엔큐산", 67)], [], [set()]),
        # 함량만 다른 같은 상표는 서로 짝이 아니다
        (
            [guide("싱귤레어정5mg", 1), guide("싱귤레어정10mg", 2)],
            [receipt("싱귤레어정10mg", 2), receipt("싱귤레어정5mg", 1)],
            [set(), set()],
        ),
        ([guide("싱귤레어정5mg", 1)], [receipt("싱귤레어정10mg", 2)], [set()]),
        # 이름이 가까운 약이 함께 있어도 똑같은 이름끼리 먼저 짝짓는다
        (
            [guide("세토펜정", 25), guide("스티렌정", 1)],
            [receipt("세토펜정", 0.25), receipt("스티렌정", 1)],
            [{"dose_per_time"}, set()],
        ),
        (
            [guide("토브렉스점안액", 1)],
            [receipt("토브렉스점안액", 2), receipt("토브라덱스점안액", 1)],
            [{"dose_per_time"}],
        ),
        # 똑같은 이름이 없고 후보가 둘이면 비교하지 않는다
        ([guide("토브릭스점안액", 1)], [receipt("토브렉스점안액", 2), receipt("토브라덱스점안액", 2)], [set()]),
        # 영수증 한 줄에 복약안내 약 둘이 걸려도 비교하지 않는다
        ([guide("토브렉스점안액", 1), guide("토브라덱스점안액", 1)], [receipt("토브릭스점안액", 2)], [set(), set()]),
        # 똑같은 이름이 두 줄씩이면 어느 줄끼리인지 몰라 비교하지 않는다
        (
            [guide("세토펜정", 1), guide("세토펜정", 2)],
            [receipt("세토펜정", 2), receipt("세토펜정", 1)],
            [set(), set()],
        ),
        ([guide("세토펜정", 1), guide("세토펜정", 2)], [receipt("세토펜정", 1)], [set(), set()]),
        ([guide("세토펜정", 1)], [receipt("세토펜정", 2), receipt("세토펜정", 1)], [set()]),
        # 이미 짝지은 영수증 줄은 이름이 가까운 다른 약이 다시 쓰지 않는다
        (
            [guide("토브렉스점안액", 1), guide("토브라덱스점안액", 1)],
            [receipt("토브렉스점안액", 2)],
            [{"dose_per_time"}, set()],
        ),
        # 이름이 조금 먼 약(자모 거리 4), 괄호로 시작하는 서로 다른 약은 짝이 아니다
        ([guide("씨잘정", 1)], [receipt("씨잘시럽", 5)], [set()]),
        ([guide("(급여)타이레놀정", 1)], [receipt("(급여)지르텍시럽", 5)], [set()]),
        # 이름을 못 읽은 줄끼리는 같은 약인지 몰라 비교하지 않는다
        ([guide(None, 1)], [receipt(None, 5)], [set()]),
        # 괄호 속 성분은 빼고 짝짓는다
        ([guide("지르텍시럽(세티리진)", 25)], [receipt("지르텍시럽", 2.5)], [{"dose_per_time"}]),
    ],
)
def test_receipt_mismatched_fields(guides, receipts, expected):
    assert receipt_mismatched_fields(guides, receipts) == expected


def test_dose_different_from_receipt_is_asked_but_not_changed():
    saved = json.loads((TESTS_DIR / "clova_responses_bag_2nd" / "bag2_16_photo.json").read_text(encoding="utf-8"))
    medications = build_result_from_fields(saved["fields"], "PILL_BAG")["medications"]
    medication = next(m for m in medications if m["name"] == "비오플250산")

    assert medication["dose_per_time"] == 1.5
    assert medication["field_confidence"]["dose_per_time"] == 0.79
    assert medication["confidence"] >= 0.8  # 약 한 줄 신뢰도·재촬영 판정은 그대로


def test_all_three_fields_are_capped_but_never_raised():
    """다른 칸만 0.79 이하로 낮춘다. 원래 더 낮은 신뢰도를 올리지 않고, 값과 약 한 줄 신뢰도는 그대로다."""
    drug = guide("지르텍시럽", 25, 3, 14) | {
        "단위": "mL",
        "신뢰도": 0.95,
        "칸신뢰도": {"1회용량": 0.99, "단위": 0.98, "1일횟수": 0.5, "일수": None},
    }
    parsed = {"약품": [drug], "영수증": {"약품내역": [receipt("지르텍시럽", 2.5, 2, 4)]}}

    medication = format_medicine_bag_result(parsed)["medications"][0]

    keys = ("dose_per_time", "daily_count", "total_days")
    assert [medication[key] for key in keys] == [25.0, 3, 14]
    assert [medication["field_confidence"][key] for key in keys] == [0.79, 0.5, 0.79]
    assert medication["field_confidence"]["unit"] == 0.98
    assert medication["confidence"] == 0.95


def test_only_one_dose_is_asked_in_all_saved_bags():
    """맞는 값까지 묻기 시작하면 여기서 드러난다 (check_parser_accuracy는 틀린 칸만 센다)."""
    bags, asked = 0, []
    for _, folder, _ in ALL_SETS + BAG_ONLY_SETS:
        for path in sorted((TESTS_DIR / folder).glob("*.json")):
            saved = json.loads(path.read_text(encoding="utf-8"))
            if saved["source_type"] != "PILL_BAG":
                continue
            bags += 1
            parsed = medicine_bag_parser.parse(saved["fields"])
            found = receipt_mismatched_fields(parsed["약품"], parsed["영수증"]["약품내역"])
            asked += [(path.stem, d["명칭"], d["1회용량"], f) for d, f in zip(parsed["약품"], found, strict=True) if f]

    assert bags == 85
    assert asked == [
        ("bag2_16_photo", "비오플250산", 1.5, {"dose_per_time"}),  # 맞는 값인데 영수증을 잘못 읽어 묻는다
    ]


def test_receipt_mismatch_names_fields():
    parsed = {"약품": [guide("지르텍시럽", 2, 3, 5)], "영수증": {"약품내역": [receipt("지르텍시럽", 2, 2, 4)]}}
    assert format_medicine_bag_result(parsed)["medications"][0]["number_mismatch_fields"] == [
        "daily_count",
        "total_days",
    ]
    del parsed["약품"]
    med = format_medicine_bag_result(parsed)["medications"][0]
    assert med["number_mismatch_fields"] == []
    assert med["as_needed_check"] is False


@pytest.mark.parametrize(("total", "mismatch"), [(10, False), (40, True)])
def test_other_layout_total_mismatch_names_fields(total, mismatch):
    from ocr.medicine_bag_other_layout_parser import _merged_drug

    item = receipt("비오플250산", 1, 2, 5) | {"총투": total, "칸신뢰도": {"투약량": 0.79}}
    drug = _merged_drug({"명칭": "비오플250산"}, item)
    med = format_medicine_bag_result({"약품": [drug]})["medications"][0]
    assert med["number_mismatch_fields"] == (["daily_count", "dose_per_time", "total_days"] if mismatch else [])


@pytest.mark.parametrize(("usage", "moved"), [("식후", False), ("필요시", True), ("필요시 1일 최대 3회", False)])
def test_prescription_total_mismatch_names_fields(usage, moved):
    from ocr.ocr_result_formatter import format_prescription_medication

    drug = {"명칭": "가나다정", "용법": usage, "1회투약량": 1, "1일투여횟수": 3, "총투약일수": 3, "총량": 12}
    expected = ["daily_count", "dose_per_time", "total_days"]
    if moved:
        expected.append("max_daily_count")
    assert format_prescription_medication(drug)["number_mismatch_fields"] == sorted(expected)
