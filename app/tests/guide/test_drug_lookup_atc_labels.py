"""확정 경로(drug_lookup.atc_label)가 조회 경로와 같은 ATC 표(drug_efficacy.label_from_atc)를 쓰는지. DB 없이 돈다.

ATC 코드는 3차 세트 처방전 약의 허가정보 값이다. 품목 데이터는 테스트용으로 만든 것이다.
"""

import pytest

from app.services import drug_efficacy
from app.services.drug_lookup import (
    ATC_LABELS_MISSING_FROM_QUERY_TABLE,
    CLASS_LABEL_BY_NO,
    CLASS_LABEL_BY_PREFIX,
    EFFICACY_WORDS,
    DrugIndex,
    DrugRecord,
    Efficacy,
    atc_label,
    find_by_insurance_code,
    find_by_name,
)


@pytest.mark.parametrize(
    ("atc", "label"),
    [
        # 예전 확정 표(11줄)에 없어 처방전 약효가 빈칸이던 계열
        ("R03AC02", "기관지·천식약"),  # 벤토린 (살부타몰)
        ("R03DC03", "기관지·천식약"),  # 몬테루카스트
        ("R01AD09", "코 막힘약"),  # 나조넥스 (모메타손)
        ("J05AH02", "항바이러스제"),  # 타미플루 (오셀타미비르)
        ("S01BA07", "안약"),  # 오큐메토론 (플루오로메톨론)
        ("H02AB06", "스테로이드제"),  # 소론도 (프레드니솔론)
        ("A06AD11", "변비약"),  # 듀락칸이지 (락툴로오스)
        ("D11AH02", "아토피 피부염약"),  # 엘리델 (피메크로리무스)
        # 예전 확정 표에서 이름이 바뀐 계열
        ("R05CB06", "가래약(거담제)"),
        ("R05DB27", "기침약(진해제)"),
        ("S01AA12", "항생제 안약"),
        ("D07AB08", "피부 스테로이드제"),
        ("M01AB05", "소염진통제"),
        # 예전과 같은 이름
        ("M01AE01", "해열진통소염제"),
        ("J01CR02", "항생제"),
    ],
)
def test_atc_label_uses_query_table_name(atc, label):
    assert atc_label(atc) == label


def test_atc_not_in_any_table_is_none():
    assert atc_label("N05BB01") is None  # 유시락스 (히드록시진): 조회 표에도 보충 표에도 없다


@pytest.mark.parametrize(
    "atc",
    [
        "R03AC02, N02BE01",  # 계열이 다른 두 코드
        "R03AC02, N05BB01",  # 한 코드는 표에 없음 — 조회 경로와 달리 None을 버리지 않는다
    ],
)
def test_multiple_codes_must_all_agree(atc):
    assert atc_label(atc) is None


def test_same_insurance_code_with_different_classes_is_none():
    idx = DrugIndex(
        [
            DrugRecord("가나다정", edi_code="600000101", atc_code="R03AC02"),
            DrugRecord("가나다시럽", edi_code="600000101", atc_code="N02BE01"),
        ]
    )
    assert find_by_insurance_code(idx, "600000101") is None


def test_insurance_code_gives_query_table_name():
    idx = DrugIndex([DrugRecord("벤토린에보할러", edi_code="650000471", atc_code="R03AC02")])
    assert find_by_insurance_code(idx, "650000471") == Efficacy("기관지·천식약", "insurance_code", "code")


# ------------------------------------------------------------------ 효능 문장 거르기 (EFFICACY_WORDS)


def test_efficacy_words_keys_are_labels_the_tables_give():
    """키가 표의 낱말과 글자가 다르면 거르기가 조용히 꺼진다."""
    labels = (
        set(drug_efficacy.ATC_LABELS.values())
        | set(ATC_LABELS_MISSING_FROM_QUERY_TABLE.values())
        | set(CLASS_LABEL_BY_NO.values())
        | set(CLASS_LABEL_BY_PREFIX.values())
    )
    assert set(EFFICACY_WORDS) <= labels


@pytest.mark.parametrize(
    ("atc", "matching_text", "other_text"),
    [
        ("R05CB06", "가래를 묽게 해요", "열을 내려요"),
        ("R05DB27", "기침을 줄여요", "가래를 묽게 해요"),
        ("M01AB05", "통증과 염증을 줄여요", "기침을 줄여요"),  # 소염진통제: 해열진통소염제 낱말을 그대로 옮김
    ],
)
def test_name_lookup_checks_efficacy_text_with_new_name(atc, matching_text, other_text):
    idx = DrugIndex([DrugRecord("가나다시럽", atc_code=atc)])
    label = atc_label(atc)
    assert find_by_name(idx, "가나다시럽", efficacy_text=matching_text).efficacy == Efficacy(
        label, "name_lookup", "exact"
    )
    r = find_by_name(idx, "가나다시럽", efficacy_text=other_text)
    assert r.efficacy is None and label in r.reason


# ------------------------------------------------------------------ 보충 표 (조회 표에 없는 계열, Task 3 결정: 유지)


@pytest.mark.parametrize(("atc", "label"), [("A01AB03", "구강소독제"), ("R02AA05", "인후소독제")])
def test_families_missing_from_query_table_keep_old_name(atc, label):
    assert atc_label(atc) == label
    assert label in EFFICACY_WORDS  # 가글 거르기 낱말도 그대로


@pytest.mark.parametrize("prefix", sorted(ATC_LABELS_MISSING_FROM_QUERY_TABLE))
def test_supplement_table_is_removed_once_query_table_has_it(prefix):
    """조회 표가 이 계열에 이름을 주기 시작하면 실패한다 → 보충 표에서 지우고 이 테스트도 정리한다."""
    real_codes = {"A01AB": "A01AB03", "R02AA": "R02AA05"}
    assert drug_efficacy.label_from_atc(prefix) is None
    assert drug_efficacy.label_from_atc(real_codes.get(prefix, prefix)) is None


# ------------------------------------------------------------------ 확정 이름 = 조회 이름


def _query_label(atc: str) -> str | None:
    found = drug_efficacy.efficacy_of_item({"ATC_CODE": atc})
    return found.label if found else None


QUERY_TABLE_CODES = sorted(drug_efficacy.ATC_LABELS) + [
    "R03AC02", "R03DC03", "R03BA02", "R01AD09", "R01BA02", "J05AH02", "S01BA07", "S02AA16", "H02AB06",
    "A06AD11", "A03AA05", "D11AH02", "R05FA02", "R05CB06", "R05DB27", "M01AE01", "M01AB05", "J01CR02",
    "S01AA12", "S01AE05", "D07AB08", "R06AE09", "A07FA02", "N02BE01", "N05BB01",
]  # fmt: skip


@pytest.mark.parametrize("atc", QUERY_TABLE_CODES)
def test_confirmed_name_equals_query_name(atc):
    # 보충 표 계열(A01AB·R02AA)은 조회 표에 없어서 여기서 비교하지 않는다. 목록에 넣지 않는다.
    assert not any(atc.startswith(p) for p in ATC_LABELS_MISSING_FROM_QUERY_TABLE)
    assert atc_label(atc) == _query_label(atc)
