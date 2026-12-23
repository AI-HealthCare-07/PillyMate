"""병명에 다른 병의 이름이 들어 있어도 그 병의 안내나 위험 신호를 붙이지 않는다."""

import pytest

from app.services.guide import kdca_home_care
from app.services.guide.disease_warnings import diseases_of
from app.services.guide.generator import conditions_of
from app.services.guide.service import disease_groups_of

PF = kdca_home_care.load_prefetched()

NOT_THESE = [  # 병명, 켜지면 안 되는 질환군, 위험 신호, 문서
    ("맹장염", "enteritis", "enteritis", 6756),
    ("신장염", "enteritis", "enteritis", 6756),
    ("췌장염", "enteritis", "enteritis", 6756),
    ("심장염", "enteritis", "enteritis", 6756),
    ("장염전", "enteritis", "enteritis", 6756),
    ("폐렴구균 접종", None, "pneumonia", None),
    ("모발치료 약물 중독", "tooth_extraction", None, None),
    ("모발 치료", "tooth_extraction", None, None),
    ("폐렴구균 보균", None, "pneumonia", None),  # '접종'처럼 부정 말로 빠지지 않아 목록 자체를 시험한다.
]

REAL = [  # 실제 병명으로 찾던 질환군, 위험 신호, 문서
    ("장염", ["enteritis"], ["enteritis"], [6756]),
    ("로타바이러스 장염", ["enteritis"], ["enteritis"], [6756]),
    ("위장염", ["enteritis"], ["enteritis"], [6756]),
    ("장염, 감기", ["enteritis", "cold_bronchitis"], ["enteritis"], [6756, 5423]),
    ("사랑니 발치", ["tooth_extraction"], [], []),
    ("폐렴", [], ["pneumonia"], [5474]),
    ("마이코플라스마 폐렴", [], ["pneumonia"], [5474]),
]


@pytest.mark.parametrize("age_m", [12, 36, 60, 96, 180])
@pytest.mark.parametrize(("name", "group", "warning", "sn"), NOT_THESE)
def test_lookalike_disease_names_turn_on_nothing(name, group, warning, sn, age_m):
    prescription = {"diagnosis_user_input": name}
    assert conditions_of(prescription) == set()
    if group:
        assert group not in disease_groups_of(name)
    if warning:
        assert warning not in diseases_of(prescription, age_m)
    if sn:
        assert sn not in [d.sn for d in kdca_home_care.docs_by_name(name, age_m // 12, False, PF)]


@pytest.mark.parametrize("age_m", [12, 36, 60, 96, 180])
@pytest.mark.parametrize(("name", "groups", "warnings", "sns"), REAL)
def test_real_disease_names_still_match(name, groups, warnings, sns, age_m):
    prescription = {"diagnosis_user_input": name}
    assert conditions_of(prescription) == set()
    assert disease_groups_of(name) == groups
    assert diseases_of(prescription, age_m) == warnings
    assert [d.sn for d in kdca_home_care.docs_by_name(name, age_m // 12, False, PF)] == sns


@pytest.mark.parametrize("age_m", [12, 36, 60, 96, 180])
@pytest.mark.parametrize("name", ["중이염 아님", "중이염 아니고, 감기", "감기 (중이염 없음)", "중이염 아니고 감기"])
def test_negated_disease_gets_no_warning(name, age_m):
    assert "otitis" not in diseases_of({"diagnosis_user_input": name}, age_m)


def test_one_lookalike_list_for_all_matchers():
    from app.services.guide import disease_lookalike_words

    assert kdca_home_care.drop_other_disease_words is disease_lookalike_words.drop_other_disease_words


@pytest.mark.parametrize(
    ("name", "groups"),
    [  # 띄어쓰기를 지운 뒤 지우면 '치열'·'장염전'이 낱말 사이에서 맞아 진짜 병명이 지워졌다 (PR 전 diff 검토)
        ("사랑니 발치 열", ["tooth_extraction"]),
        ("충치 열", ["dental_care"]),
        ("장염 전염", ["enteritis"]),
        ("장 염전", []),
        ("폐렴 구균", []),
    ],
)
def test_lookalike_words_do_not_cross_spaces(name, groups):
    assert disease_groups_of(name) == groups
