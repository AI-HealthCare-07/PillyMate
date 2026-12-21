"""저장해 둔 CLOVA 응답을 파서로 정리해서 정답 파일과 비교하고, 항목별 정확도를 출력한다.

인터넷 연결이나 CLOVA 키 없이 돌아가므로 파서를 고칠 때마다 반복해서 실행한다.

    uv run python -m ocr.tools.check_parser_accuracy            # 전체 요약
    uv run python -m ocr.tools.check_parser_accuracy --details  # 틀린 값까지 출력
    uv run python -m ocr.tools.check_parser_accuracy --all-sets # 다른 양식 처방전까지 모든 저장 응답

- CLOVA 응답: ocr/tests/clova_responses/<사진 이름>.json (save_clova_responses로 만든다)
- 정답:       ocr/tests/expected_results/<사진 이름>.json (API 명세 형식)

틀린 칸은 셋으로 나눠 센다 (classify_wrong, 2026-12-08). 주 지표는 '조용한 오류'다.
- 빈칸(empty): 값을 못 읽음 → 확인 화면(S-04)에 '비어 있음'으로 보인다.
- 확인 표시(flagged): 화면이 '확인 필요'로 묻는다. BE ocr_snapshot.field_checks(low_fields)와 같은 규칙이고,
  고친 이름(name_review가 묻는다)과 짐작한 단위(unit_inferred로 알린다)도 여기에 든다.
  as_needed는 칸 신뢰도가 없어서, 화면에서 같은 줄인 하루 횟수·하루 최대·용법 중 하나가 묻히면 확인 표시로 본다.
- 조용한 오류(silent): 값이 있는데 틀렸고 아무도 묻지 않는다. 처방일·제형·경로·보험코드는 칸별 확인 표시가 없어 언제나 여기다.
세지 않는 칸: usage(자유롭게 쓰는 글. 3차·5차 약봉투 정답은 null이다. 2차 약봉투의 용법 빈칸은 항목별 표와 --details에만 나온다),
  hospital_name·diagnosis_extracted(가이드는 보호자 입력 병명을 쓴다).
"""

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Literal, NamedTuple

from ocr import OcrError
from ocr.ocr_pipeline import build_result_from_fields

TESTS_DIR = Path(__file__).resolve().parent.parent / "tests"
DEFAULT_RESPONSES_DIR = TESTS_DIR / "clova_responses"
DEFAULT_EXPECTED_DIR = TESTS_DIR / "expected_results"
# --all-sets: (이름, CLOVA 응답 폴더, 정답 폴더)
ALL_SETS = (
    ("기존", "clova_responses", "expected_results"),
    ("소아 3차", "clova_responses_pediatric_3rd", "expected_results_pediatric_3rd"),
    ("소아 5차", "clova_responses_pediatric_5th", "expected_results_pediatric_5th"),
)
# 약봉투만 있는 세트. ALL_SETS를 쓰는 단계별 측정(measure_stage_outputs_by_set)의 세트 표를 바꾸지 않으려고 따로 둔다.
BAG_ONLY_SETS = (("2차 약봉투", "clova_responses_bag_2nd", "expected_results_bag_2nd"),)
OTHER_FORM_SETS = (
    ("다른 양식 처방전", "clova_responses_other_form", "expected_results_other_form"),
    ("다른 양식 약봉투 b", "clova_responses_bag_form_b", "expected_results_bag_form_b"),
    ("다른 양식 약봉투 c", "clova_responses_bag_form_c", "expected_results_bag_form_c"),
)

DOCUMENT_FIELDS = ("prescription_date", "hospital_name", "diagnosis_extracted")
MEDICATION_FIELDS = (
    "name",
    "insurance_code",
    "dose_per_time",
    "unit",
    "daily_count",
    "total_days",
    "max_daily_count",
    "as_needed",
    "usage",
    "route",
    "dosage_form",
)


# 조용한 오류를 세는 칸 (위 docstring의 '세지 않는 칸' 참고)
WRONG_DOCUMENT_FIELDS = ("prescription_date",)
WRONG_MEDICATION_FIELDS = (
    "name",
    "insurance_code",
    "dose_per_time",
    "unit",
    "daily_count",
    "max_daily_count",
    "total_days",
    "as_needed",
    "route",
    "dosage_form",
)
# 칸 신뢰도가 없는 칸 → 화면에서 같은 줄에 있어 함께 확인되는 칸
FLAG_PROXY_FIELDS = {"as_needed": ("daily_count", "max_daily_count", "usage")}
WrongKind = Literal["empty", "flagged", "silent"]


class WrongField(NamedTuple):
    field: str  # 'prescription_date' 또는 'medications[i].<칸>'
    actual: Any
    expected: Any
    kind: WrongKind


def flagged_fields(medication):
    """S-04가 확인을 묻는 칸 (BE field_checks와 같은 규칙). 칸 신뢰도가 없는 예전 결과는 빈 집합."""
    from app.services.ocr_snapshot import FIELD_KEYS, field_checks  # ocr 모듈만 불러오는 가벼운 모듈 (DB 없음)

    row = SimpleNamespace(ocr_value_snapshot=medication, **{k: medication.get(k) for k in FIELD_KEYS})
    low, unit_inferred = field_checks(row)
    flagged = set(low or [])
    if medication.get("name_before_correction"):
        flagged.add("name")  # 고친 이름은 name_review가 따로 묻는다
    if unit_inferred:
        flagged.add("unit")  # 짐작한 단위는 unit_inferred로 알린다
    for field, proxies in FLAG_PROXY_FIELDS.items():
        if flagged & set(proxies):
            flagged.add(field)
    return flagged


def _kind(actual_value, flagged):
    if actual_value is None or actual_value == "":
        return "empty"
    return "flagged" if flagged else "silent"


def classify_wrong(actual, expected):
    """정답과 다른 칸 → [WrongField]. 약은 순서대로 짝짓는다 (compare_result와 같다)."""
    wrong = [
        WrongField(field, actual.get(field), expected.get(field), _kind(actual.get(field), False))
        for field in WRONG_DOCUMENT_FIELDS
        if actual.get(field) != expected.get(field)
    ]
    actual_meds = actual.get("medications") or []
    for i, expected_med in enumerate(expected.get("medications") or []):
        actual_med = actual_meds[i] if i < len(actual_meds) else {}
        flagged = flagged_fields(actual_med) if actual_med else set()
        for field in WRONG_MEDICATION_FIELDS:
            value = actual_med.get(field)
            if value != expected_med.get(field):
                wrong.append(
                    WrongField(
                        f"medications[{i}].{field}", value, expected_med.get(field), _kind(value, field in flagged)
                    )
                )
    return wrong


def compare_result(actual, expected):
    """(항목 이름, 맞았는지, 실제 값, 정답) 목록. 약은 순서대로 짝지어 비교한다."""
    checks = [
        (field, actual.get(field) == expected.get(field), actual.get(field), expected.get(field))
        for field in DOCUMENT_FIELDS
    ]
    actual_meds, expected_meds = actual.get("medications", []), expected.get("medications", [])
    checks.append(("medications.count", len(actual_meds) == len(expected_meds), len(actual_meds), len(expected_meds)))
    for i, expected_med in enumerate(expected_meds):
        actual_med = actual_meds[i] if i < len(actual_meds) else {}
        for field in MEDICATION_FIELDS:
            checks.append(
                (
                    f"medications.{field}",
                    actual_med.get(field) == expected_med.get(field),
                    actual_med.get(field),
                    expected_med.get(field),
                )
            )
    return checks


def check_one_response(response_path, expected_path, totals, show_details, wrong_kinds=None):
    """사진 한 장의 결과를 정답과 비교해 totals에 더한다. wrong_kinds: (source_type, kind) → [(사진, WrongField)]."""
    saved = json.loads(response_path.read_text(encoding="utf-8"))
    expected = json.loads(expected_path.read_text(encoding="utf-8"))
    source_type = saved["source_type"]
    success = totals[(source_type, "정리 성공")]
    success[1] += 1
    try:
        actual = build_result_from_fields(saved["fields"], source_type)
    except OcrError as error:
        print(f"{response_path.stem}: 실패 ({type(error).__name__})")
        return
    success[0] += 1

    wrong = []
    for field, ok, actual_value, expected_value in compare_result(actual, expected):
        totals[(source_type, field)][0] += ok
        totals[(source_type, field)][1] += 1
        if not ok:
            wrong.append(f"    {field}: {actual_value!r} (정답 {expected_value!r})")
    if show_details and wrong:
        print(f"{response_path.stem}:")
        print("\n".join(wrong))
    if wrong_kinds is not None:
        for item in classify_wrong(actual, expected):
            wrong_kinds[(source_type, item.kind)].append((response_path.stem, item))


def print_summary(totals, wrong_kinds=None, show_details=False):
    print()
    for source_type in sorted({key[0] for key in totals}):
        print(f"[{source_type}]")
        for (kind, field), (correct, count) in totals.items():
            if kind == source_type:
                print(f"  {field:28} {correct:4}/{count:<4} {correct / count:6.1%}")
        if wrong_kinds is None:
            continue
        empty, flagged, silent = (wrong_kinds[(source_type, k)] for k in ("empty", "flagged", "silent"))
        total = len(empty) + len(flagged) + len(silent)
        print(f"  틀린 칸 {total} = 빈칸 {len(empty)} + 확인 표시 {len(flagged)} + 조용한 오류 {len(silent)}")
        if show_details:
            for photo, item in silent:
                print(f"    조용한 오류 {photo} {item.field}: {item.actual!r} (정답 {item.expected!r})")


def check_set(responses_dir, expected_dir, show_details):
    """폴더 하나를 돌아 요약을 출력한다. 응답이 없으면 False."""
    response_paths = sorted(responses_dir.glob("*.json"))
    if not response_paths:
        print(f"{responses_dir}에 저장된 CLOVA 응답이 없어요. save_clova_responses를 먼저 실행해 주세요.")
        return False

    totals = defaultdict(lambda: [0, 0])  # (source_type, 항목) → [맞은 수, 전체 수]
    wrong_kinds = defaultdict(list)  # (source_type, kind) → [(사진, WrongField)]
    for response_path in response_paths:
        expected_path = expected_dir / response_path.name
        if expected_path.exists():
            check_one_response(response_path, expected_path, totals, show_details, wrong_kinds)
        else:
            print(f"{response_path.stem}: 정답 파일이 없어 건너뜀")
    print_summary(totals, wrong_kinds, show_details)
    return True


def main(argv=None):
    parser = argparse.ArgumentParser(description="저장한 CLOVA 응답으로 파서 정확도를 확인해요.")
    parser.add_argument("--responses-dir", type=Path, default=DEFAULT_RESPONSES_DIR)
    parser.add_argument("--expected-dir", type=Path, default=DEFAULT_EXPECTED_DIR)
    parser.add_argument("--details", action="store_true", help="틀린 값과 조용한 오류를 사진별로 출력")
    parser.add_argument("--all-sets", action="store_true", help="다른 양식 처방전까지 모든 저장 응답을 차례로 확인")
    args = parser.parse_args(argv)

    if not args.all_sets:
        return 0 if check_set(args.responses_dir, args.expected_dir, args.details) else 1
    ok = True
    for name, responses, expected in ALL_SETS + BAG_ONLY_SETS + OTHER_FORM_SETS:
        print(f"\n===== {name} ({responses}) =====")
        ok = check_set(TESTS_DIR / responses, TESTS_DIR / expected, args.details) and ok
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
