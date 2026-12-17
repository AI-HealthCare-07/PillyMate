import json
from pathlib import Path

import pytest

from ocr import RETAKE, judge_ocr_confidence
from ocr.bag_missing_drug_check import missing_drug_names, printed_drug_names
from ocr.medicine_bag_parser import parse, parse_bag_date
from ocr.ocr_pipeline import build_result_from_fields
from ocr.tests.fake_clova_fields import fake_field, fake_medicine_bag_fields

TESTS_DIR = Path(__file__).resolve().parent
BAG_DIRS = (
    "clova_responses",
    "clova_responses_pediatric_3rd",
    "clova_responses_pediatric_5th",
    "clova_responses_bag_2nd",
)


def _consistent_bag_fields():
    """영수증과 복약안내의 약 목록이 일치하는 가짜 약봉투 (원본은 OK)."""
    return [f for f in fake_medicine_bag_fields() if f["boundingPoly"]["vertices"][0]["y"] != 650]


def test_dropped_category_bracket_is_not_ok():
    """[해열진통제] 대괄호가 빠지면 세토펜현탁액이 탈락하지만, 사전 누락 감지로 OK 대신 RETAKE가 된다."""
    base = _consistent_bag_fields()
    before = build_result_from_fields(base, "PILL_BAG")
    assert len(before["medications"]) == 3
    assert judge_ocr_confidence(before)["level"] == "OK"

    broken = [{**f, "inferText": "해열진통제"} if f["inferText"] == "[해열진통제]" else f for f in base]
    after = build_result_from_fields(broken, "PILL_BAG")
    assert len(after["medications"]) == 2
    assert judge_ocr_confidence(after)["level"] == RETAKE
    assert all(m["confidence"] <= 0.59 and m["confidence_before_correction"] <= 0.59 for m in after["medications"])


def test_printed_drug_names_handles_parentheses_and_underscore_suffix():
    """b·c 양식의 미닫힘 괄호·_(성상)·함량 접미사가 붙은 상자에서도 사전 상표를 잡는다."""
    found = printed_drug_names(
        [
            "애니펜시럽(덱시부프로펜",
            "광동푸로스판시럽_(맑은 갈색 현탁시럽)",
            "리스로마이신건조시럽125mg/5mL(클래리트…",
        ]
    )
    assert {"애니펜시럽", "광동푸로스판시럽", "리스로마이신건조시럽"} <= found


def test_saved_bags_have_no_missing_drug():
    """저장된 기존 약봉투 85장에서 누락 감지의 헛경고(false positive)는 0장이다."""
    checked = 0
    for folder in BAG_DIRS:
        for path in sorted((TESTS_DIR / folder).glob("bag*.json")):
            saved = json.loads(path.read_text(encoding="utf-8"))
            parsed = parse(saved["fields"])
            result = build_result_from_fields(saved["fields"], "PILL_BAG")
            assert missing_drug_names(parsed["인쇄된약이름"], result["medications"]) == set(), path.name
            checked += 1
    assert checked == 85


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("2026-11-12", "2026-11-12"),
        ("2026.12.13", "2026-12-13"),
        ("2026. 12. 13", "2026-12-13"),
        ("20261112", "2026-11-12"),
        ("조제일 2026.12.13", "2026-12-13"),
        ("2026111200231", None),
        ("20261399", None),
        ("19980105", None),
    ],
)
def test_parse_bag_date_formats_and_guards(raw, expected):
    assert parse_bag_date(raw) == expected


def test_date_without_separator_and_dot_separator_in_both_panels():
    """영수증의 8자리 무구분자(20261112)와 복약안내의 점 구분자(2026.12.13, '조제일' 라벨)를 모두 읽는다."""
    # 영수증만 8자리 무구분자
    fields_8digit = [
        {**f, "inferText": "20261112"} if f["inferText"] == "2026-11-12" else f for f in _consistent_bag_fields()
    ]
    assert build_result_from_fields(fields_8digit, "PILL_BAG")["prescription_date"] == "2026-11-12"

    # 복약안내 '조제일' 라벨 + 점 구분자 (CLOVA가 점으로 쪼갠 상자 포함) + 비조제일(최근내방일·복약만료일) 무시
    fields_dot = [f for f in _consistent_bag_fields() if f["inferText"] not in ("조제일자", "2026-11-12")] + [
        fake_field("최근내방일", 40, 540),
        fake_field("2026-11-01", 160, 540),
        fake_field("복약만료일", 650, 140),
        fake_field("2026.12.17", 760, 140),
        fake_field("조제일", 1000, 120),
        fake_field("2026", 1080, 120),
        fake_field(".", 1125, 120),
        fake_field("12", 1135, 120),
        fake_field(".", 1160, 120),
        fake_field("13", 1170, 120),
    ]
    assert build_result_from_fields(fields_dot, "PILL_BAG")["prescription_date"] == "2026-12-13"


def test_long_number_is_not_date():
    fields = [
        {**f, "inferText": "2026111200231"} if f["inferText"] == "2026-11-12" else f for f in _consistent_bag_fields()
    ]
    assert build_result_from_fields(fields, "PILL_BAG")["prescription_date"] is None


def test_other_brand_in_caution_sentence_keeps_normal_bag_ok():
    """주의사항 칸의 '타이레놀 등과 함께 복용금지' 속 다른 상표는 빠진 약이 아니다 (정상 약봉투가 RETAKE되지 않는다)."""
    fields = _consistent_bag_fields() + [
        fake_field("타이레놀", 1250, 360),
        fake_field("등과", 1320, 360),
        fake_field("함께", 1355, 360),
        fake_field("복용금지", 1390, 360),
    ]
    result = build_result_from_fields(fields, "PILL_BAG")
    assert len(result["medications"]) == 3
    assert judge_ocr_confidence(result)["level"] == "OK"
    assert "타이레놀" not in parse(fields)["인쇄된약이름"]


def test_printed_names_skip_mentions_but_keep_standalone_names():
    """글자 상자로 보면 문장 속에서 예로 든 상표는 빼고, 이름 칸·영수증에 따로 인쇄된 약 이름은 그대로 잡는다."""
    from ocr.text_layout_utils import to_boxes

    boxes = to_boxes(
        [
            # 복약안내 이름 칸: 분류는 표의 다른 열(멀리 떨어짐)
            fake_field("세토펜현탁액", 40, 40, width=120),
            fake_field("[해열진통제]", 300, 40),
            # 영수증 약 줄: 이름 뒤에 숫자
            fake_field("챔프시럽", 40, 100, width=80),
            fake_field("5", 300, 100),
            fake_field("3", 340, 100),
            # 주의 문장 속 다른 상표
            fake_field("타이레놀", 40, 160),
            fake_field("등과", 110, 160),
            fake_field("함께", 145, 160),
            fake_field("복용금지", 180, 160),
            fake_field("타이레놀정", 40, 220),
            fake_field("복용", 110, 220),
            fake_field("중이면", 145, 220),
            fake_field("상담하세요", 190, 220),
        ]
    )
    assert printed_drug_names(boxes) == {"세토펜현탁액", "챔프시럽"}


def test_parse_returns_printed_names_as_sorted_list():
    printed = parse(_consistent_bag_fields())["인쇄된약이름"]
    assert isinstance(printed, list)
    assert printed == sorted(printed)


def test_date_on_row_below_label_is_read():
    """'조제일자' 라벨만 있고 날짜가 바로 아래 줄(라벨 열)에 적혀 있어도 읽는다."""
    from ocr.medicine_bag_parser import date_after_labels
    from ocr.text_layout_utils import build_rows, to_boxes

    rows = build_rows(
        to_boxes(
            [
                fake_field("조제일자", 40, 100),
                fake_field("교부번호", 300, 100),
                fake_field("2026.12.13", 40, 122),
                fake_field("00231", 300, 122),
            ]
        )
    )
    assert date_after_labels(rows, ("조제일자", "조제일")) == "2026-12-13"


def _split_prefix_field(fields: list[dict], prefix: str) -> list[dict]:
    """prefix로 시작하는 약 이름 상자를 prefix와 나머지 두 상자로 나눈다."""
    out: list[dict] = []
    for f in fields:
        text = f["inferText"]
        if text.startswith(prefix) and len(text) > len(prefix):
            v = f["boundingPoly"]["vertices"]
            x0, x1 = v[0]["x"], v[1]["x"]
            mid = x0 + int((x1 - x0) * len(prefix) / len(text))
            out.append(
                {
                    **f,
                    "inferText": text[: len(prefix)],
                    "boundingPoly": {
                        "vertices": [v[0], {"x": mid - 1, "y": v[1]["y"]}, {"x": mid - 1, "y": v[2]["y"]}, v[3]]
                    },
                }
            )
            out.append(
                {
                    **f,
                    "inferText": text[len(prefix) :],
                    "boundingPoly": {
                        "vertices": [{"x": mid + 1, "y": v[0]["y"]}, v[1], v[2], {"x": mid + 1, "y": v[3]["y"]}]
                    },
                }
            )
        else:
            out.append(f)
    return out


def test_split_drug_name_box_keeps_saved_bags_ok():
    """'세토펜' | '현탁액'처럼 약 이름 상자가 둘로 나뉘어도 기존 약봉투 9장 모두 OK를 유지한다."""
    paths = [
        *(p for n in ("01", "07", "09", "11") for p in sorted((TESTS_DIR / "clova_responses").glob(f"bag_{n}*.json"))),
        *(
            p
            for n in ("02", "04", "10", "18", "20")
            for p in sorted((TESTS_DIR / "clova_responses_bag_2nd").glob(f"bag2_{n}*.json"))
        ),
    ]
    assert len(paths) == 9
    for path in paths:
        saved = json.loads(path.read_text(encoding="utf-8"))
        split_fields = _split_prefix_field(saved["fields"], "세토펜")
        result = build_result_from_fields(split_fields, "PILL_BAG")
        assert judge_ocr_confidence(result)["level"] == "OK", path.name


def test_split_brand_in_caution_sentence_is_still_ignored():
    """두 상자로 나뉜 약 이름('세토펜' | '현탁액')이 주의 문장 속 예시여도 여전히 제외한다."""
    from ocr.text_layout_utils import to_boxes

    boxes = to_boxes(
        [
            fake_field("세토펜", 40, 40, width=60),
            fake_field("현탁액", 104, 40, width=60),
            fake_field("등과", 170, 40, width=40),
            fake_field("함께", 214, 40, width=40),
            fake_field("복용금지", 258, 40, width=80),
        ]
    )
    assert printed_drug_names(boxes) == set()


def test_missing_drug_prefix_and_distinct_same_brand_form():
    """잘린 앞부분 상표('세토펜')는 '세토펜 현탁액'에 매칭되고, 다른 제형('세토펜정') 누락은 계속 잡는다."""
    assert missing_drug_names({"세토펜"}, [{"name": "세토펜 현탁액"}]) == set()
    assert missing_drug_names({"세토펜정", "세토펜현탁액"}, [{"name": "세토펜현탁액"}]) == {"세토펜정"}
