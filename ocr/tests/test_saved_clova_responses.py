"""저장해 둔 실제 CLOVA 응답(tests/clova_responses)으로 파서 결과를 정답 파일과 비교한다.

응답 파일은 save_clova_responses 도구로 만든다. 파일이 없으면 이 테스트는 건너뛴다.
정확도를 퍼센트로 보고 싶으면 `python -m ocr.tools.check_parser_accuracy`를 쓴다.

약 이름은 CLOVA가 글자 한두 개를 잘못 읽는 경우가 있다(예: 밀리그램 → 밀리그림).
이건 파서가 아니라 인식 단계의 오류라서, 이름은 거의 같으면 통과시키고 나머지 항목은 정확히 비교한다.
이름이 칸 경계를 잘못 잡아 크게 달라지면(다른 칸 글자가 섞이는 등) 실패한다.

2차 약봉투(tests/clova_responses_bag_2nd)는 이름까지 정확히 비교하고, 알려진 틀린 칸만 남아 있는지 본다.
"""

import json
from difflib import SequenceMatcher
from pathlib import Path

import pytest

from ocr.ocr_pipeline import build_result_from_fields
from ocr.personal_info_masking import DUMMY_RESIDENT_NUMBER, RESIDENT_NUMBER
from ocr.tools.check_parser_accuracy import compare_result

TESTS_DIR = Path(__file__).resolve().parent
RESPONSE_PATHS = sorted((TESTS_DIR / "clova_responses").glob("*.json"))
NAME_SIMILARITY_THRESHOLD = 0.85
# 약 이름은 괄호·'/' 앞까지만 남기므로(예: '돔페리돈현탁액1mg') 짧다. 짧은 이름은 두 글자만 틀려도
# 비율이 0.85 아래로 떨어지니, 다른 글자가 두 개 이하면 비율과 상관없이 통과시킨다.
MAX_MISREAD_CHARACTERS = 2


def is_close_name(actual, expected):
    if not (actual and expected):
        return False
    matcher = SequenceMatcher(None, actual, expected)
    matched = sum(block.size for block in matcher.get_matching_blocks())
    misread = max(len(actual), len(expected)) - matched
    return misread <= MAX_MISREAD_CHARACTERS or matcher.ratio() >= NAME_SIMILARITY_THRESHOLD


@pytest.mark.skipif(
    not RESPONSE_PATHS, reason="저장된 CLOVA 응답이 없어요 (ocr.tools.save_clova_responses로 만들 수 있어요)."
)
@pytest.mark.parametrize("response_path", RESPONSE_PATHS, ids=lambda path: path.stem)
def test_saved_response_matches_expected_result(response_path):
    expected_path = TESTS_DIR / "expected_results" / response_path.name
    if not expected_path.exists():
        pytest.skip("정답 파일이 없어요.")
    saved = json.loads(response_path.read_text(encoding="utf-8"))
    expected = json.loads(expected_path.read_text(encoding="utf-8"))

    actual = build_result_from_fields(saved["fields"], saved["source_type"])

    wrong = [
        f"{field}: {a!r} != {e!r}"
        for field, ok, a, e in compare_result(actual, expected)
        if not ok and not (field == "medications.name" and is_close_name(a, e))
    ]
    assert not wrong, "\n".join(wrong)


@pytest.mark.parametrize("response_path", RESPONSE_PATHS, ids=lambda path: path.stem)
def test_saved_response_has_only_dummy_resident_numbers(response_path):
    text = response_path.read_text(encoding="utf-8")

    assert set(RESIDENT_NUMBER.findall(text)) <= {DUMMY_RESIDENT_NUMBER}


def wrong_fields(actual, expected):
    """틀린 칸 목록: '<정답의 약 이름> <칸>: 실제 != 정답'."""
    drug, wrong = "문서", []
    for field, ok, a, e in compare_result(actual, expected):
        if field == "medications.name":  # 약마다 이름 칸이 맨 앞이다
            drug = e
        if not ok:
            wrong.append(f"{drug} {field.removeprefix('medications.')}: {a!r} != {e!r}")
    return wrong


# 2차 약봉투에서 아직 틀리는 칸 (CLOVA가 못 읽은 체크 표시·소수점, 필요시 약의 일수). 좋아지면 지운다.
BAG_2ND_KNOWN_WRONG = {
    "bag2_04_scan": [
        "세토펜현탁액 total_days: None != 3",
    ],
    "bag2_08_photo": [
        "써스펜좌약125mg total_days: None != 14",
    ],
    "bag2_09_photo": [
        "비오플250산 usage: None != '식후 30분'",
    ],
    "bag2_10_scan": [
        "세토펜현탁액 total_days: None != 3",
    ],
    "bag2_11_photo": [
        "레보세티리진정5mg dose_per_time: 25.0 != 0.25",
    ],
    "bag2_13_photo": [
        "페니라민시럽 usage: None != '식후 30분'",
        "레보세티리진정5mg usage: None != '식후 30분'",
    ],
    "bag2_14_photo": [
        "돔페리돈현탁액 usage: None != '식후 30분'",
        "뮤코펙트시럽 usage: None != '식후 30분'",
        "레보세티리진정5mg usage: None != '식후 30분'",
    ],
    "bag2_15_photo": [
        "락토엔큐산 dose_per_time: 67.0 != 0.67",
        "락토엔큐산 usage: None != '식후 30분'",
    ],
    "bag2_16_photo": [
        "레보세티리진정5mg usage: None != '식전 30분'",
        "뮤코펙트시럽 usage: None != '식전 30분'",
        "락토엔큐산 usage: None != '식전 30분'",
        "비오플250산 usage: None != '식전 30분'",
        "돔페리돈현탁액 usage: None != '식전 30분'",
    ],
    "bag2_20_photo": [
        "세파클러건조시럽 usage: None != '식전 30분'",
        "지르텍시럽 usage: None != '식전 30분'",
        "써스펜좌약125mg total_days: None != 3",
        "세토펜현탁액 usage: None != '식전 30분'",
        "뮤코펙트시럽 usage: None != '식전 30분'",
    ],
}
BAG_2ND_PATHS = sorted((TESTS_DIR / "clova_responses_bag_2nd").glob("*.json"))


@pytest.mark.parametrize("response_path", BAG_2ND_PATHS, ids=lambda path: path.stem)
def test_second_bag_set_has_only_known_wrong_fields(response_path):
    saved = json.loads(response_path.read_text(encoding="utf-8"))
    expected = json.loads((TESTS_DIR / "expected_results_bag_2nd" / response_path.name).read_text(encoding="utf-8"))

    actual = build_result_from_fields(saved["fields"], saved["source_type"])

    assert wrong_fields(actual, expected) == BAG_2ND_KNOWN_WRONG.get(response_path.stem, [])
