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


def _found(name: str) -> tuple[list, list, list]:
    docs = [d.sn for d in kdca_home_care.docs_by_name(name, 3, False, PF)]
    return disease_groups_of(name), diseases_of({"diagnosis_user_input": name}, 42), docs


FEVER = 6951
BURN = 6584


@pytest.mark.parametrize(
    "name",
    [
        *(
            "구순열",
            "요도하열",
            "항문열창",
            "파라인플루엔자",
            "인플루엔자균 수막염",
        ),
        *("탈수초성 질환", "젖산탈수소효소 수치 상승", "메트헤모글로빈혈증", "과빌리루빈혈증", "비염증성 근육병증"),
        *("포도알균성 화상피부증후군", "21삼염색체증, 감수분열비분리"),
        *("화상 피부 증후군", "화상 피부증후군", "화상피부 증후군"),  # #287 리뷰: 띄어 써도 화상 안내가 붙지 않는다
    ],
)
def test_more_lookalike_names_turn_on_nothing(name):
    assert _found(name) == ([], [], [])


@pytest.mark.parametrize(
    ("name", "expected"),
    [  # 다른 병 낱말만 지우고 같은 문장의 진짜 병·증상은 그대로 찾는다
        ("구순열 수술 후 열이 나요", ([], [], [FEVER])),
        ("열이 나요, 구순열", ([], [], [FEVER])),
        ("파라인플루엔자 진단 후 열이 나요", ([], [], [FEVER])),
        ("인플루엔자균에 의한 폐렴", ([], ["pneumonia"], [5474])),
        ("탈수초성 뇌염과 탈수", ([], [], [6551])),
        ("손 화상", ([], [], [BURN])),
        ("화상 피부 치료", ([], [], [BURN])),
        ("화상 피부 증후군, 손 화상", ([], [], [BURN])),
    ],
)
def test_real_disease_next_to_lookalike_still_matches(name, expected):
    assert _found(name) == expected


@pytest.mark.parametrize(
    ("name", "expected"),
    [  # 목록을 넓게 잡았을 때 사라졌던 안내들. 붙여 쓴 말 안에 '열대'·'열충'·'열공'·'열창'·'배열'·'분열'·'삼일열'이 생긴다
        *[
            (name, ([], [], [FEVER]))
            for name in (
                *(
                    "발열대처",
                    "발열충혈",
                    "발열공포",
                    "발열창백해요",
                    "배열이나요",
                    "코피열나요",
                    "대장균열이나요",
                    "일부분열감",
                ),
                *("삼일열이나요", "사일열이나요", "해열제 처방", "발열대상포진", "삼일열원충말라리아"),
            )
        ],
        ("코감기약 받아왔어요", (["cold_bronchitis"], [], [5423])),
        ("구토물이 초록색이에요", (["enteritis"], ["enteritis"], [])),
        ("항구토제 처방", (["enteritis"], ["enteritis"], [])),
        ("빈혈증상", ([], [], [1104])),
        ("탈수초기증상", ([], [], [6551])),
        ("눈병증상", (["conjunctivitis"], ["conjunctivitis"], [])),
        ("폐렴 마이코플라스마", ([], ["pneumonia"], [5474])),
    ],
)
def test_lookalike_words_do_not_drop_normal_expressions(name, expected):
    assert _found(name) == expected


@pytest.mark.parametrize(
    ("name", "warning"),
    [  # 다른 병이어도 위험 신호를 빼도 된다는 공식 근거가 없는 이름은 목록에 넣지 않는다
        *[(name, "enteritis") for name in ("십이지장염", "궤양성 (만성) 직장염", "방사선직장염")],
        *[(name, "pneumonia") for name in ("폐렴알균성 관절염", "폐렴연쇄알균에 의한 패혈증", "폐렴형페스트")],
        *[(name, "conjunctivitis") for name in ("대상포진눈병", "톡소포자충눈병증")],
    ],
)
def test_lookalike_words_keep_warning_signs(name, warning):
    assert diseases_of({"diagnosis_user_input": name}, 42) == [warning]


@pytest.mark.parametrize("name", ["열대성 스프루", "선천성 열공탈장", "열두조충증"])
def test_lookalike_words_keep_dehydration_sentence(name):
    """발열 안내의 탈수 진료 문장을 빼도 된다는 공식 근거가 없는 이름은 지금 안내를 그대로 둔다."""
    assert _found(name) == ([], [], [FEVER])
