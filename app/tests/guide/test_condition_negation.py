import pytest

from app.services.guide.disease_warnings import diseases_of
from app.services.guide.generator import conditions_of
from app.services.guide.kdca_home_care import docs_by_name, load_prefetched
from app.services.guide.service import _group_templates, disease_groups_of

AGES = (1, 3, 5, 8, 15)
PF = load_prefetched()


@pytest.mark.parametrize(
    ("text", "cond"),
    [
        ("중이염 아님", "otitis"),
        ("중이염 아닙니다", "otitis"),
        ("중이염은 없대요", "otitis"),
        ("천식 아니래요", "asthma"),
        ("부비동염 아님, 감기", "sinusitis"),
        ("충치 예방", "caries"),
    ],
)
def test_negated_word_does_not_turn_on_condition(text, cond):
    assert cond not in conditions_of({"diagnosis_user_input": text})


@pytest.mark.parametrize(
    ("text", "cond"),
    [
        ("중이염", "otitis"),
        ("감기, 중이염", "otitis"),
        ("중이염, 열 없음", "otitis"),
        ("알레르기비염", "rhinitis"),
        ("천식, 비염 아님", "asthma"),
    ],
)
def test_affirmed_word_keeps_condition(text, cond):
    assert cond in conditions_of({"diagnosis_user_input": text})


@pytest.mark.parametrize(
    ("text", "groups"),
    [
        ("중이염 아님", []),
        ("부비동염 아님, 감기", ["cold_bronchitis"]),
        ("천식 아님", []),
        ("아토피 아님", []),
        ("감기, 중이염", ["cold_bronchitis", "otitis_sinusitis"]),
    ],
)
def test_groups_skip_negated_fragments(text, groups):
    assert disease_groups_of(text) == groups


def test_code_still_counts_when_name_is_negated():
    # 기호는 보호자가 '맞아요'를 고른 값만 온다(#207). 병명 부정은 낱말만 끈다
    assert "otitis" in conditions_of({"diagnosis_user_input": "중이염 아님", "diagnosis_extracted": "H66"})


@pytest.mark.parametrize("text", ["귀 두쪽이 아파요", "현재 귀 통증"])
def test_spaced_ear_words_stay_otitis(text):
    assert "otitis" in conditions_of({"diagnosis_user_input": text})


def test_every_template_word_still_picks_its_group():
    # '와·과'로 나눠도 템플릿 낱말이 자기 질환군을 고른다.
    for group, tpl in _group_templates():
        for w in tpl.get("match_user_input", []):
            assert group in disease_groups_of(w), (group, w)


@pytest.mark.parametrize("age", AGES)
def test_negation_without_comma_keeps_cold_everywhere(age):
    text = "중이염 아니고 감기"
    prescription = {"diagnosis_user_input": text}
    assert disease_groups_of(text) == ["cold_bronchitis"]
    assert conditions_of(prescription) == set()
    assert "otitis" not in diseases_of(prescription, age * 12)
    assert [d.sn for d in docs_by_name(text, age, False, PF)] == [5423]


@pytest.mark.parametrize("age", AGES)
@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("중이염(없음)", []),
        ("중이염 (없음), 감기", [("J00", 5423)]),
        ("중이염 아님", []),
        ("굴절이상(근시, 원시, 난시)", [("H52", 5217)]),
        ("충치 통증 없음", [("K02", 6891)]),
        ("예방접종 후 발열, 변비", [("K590", 5722)]),
        # '알레르기'만 남아 5806 「알레르기」 문서가 붙지 않는다 (NOT_ALLERGY와 같은 범위)
        ("알레르기 비염 아님, 감기", [("J00", 5423)]),
        ("알레르기 결막염 아님", []),
        # '의심'·'소견'을 건너뛰고 앞 병명까지 부정한다 (PR 전 diff 검토)
        ("중이염 의심 아님", []),
        ("폐렴 소견 없음", []),
    ],
)
def test_docs_by_name_uses_same_negation(text, expected, age):
    assert [(d.code, d.sn) for d in docs_by_name(text, age, False, PF)] == expected


@pytest.mark.parametrize("text", ["중이염 의심 아님", "폐렴 소견 없음", "알레르기 비염 의심 아님"])
def test_hedge_word_before_negation_negates_the_disease(text):
    # 전에는 '의심'·'소견'만 빠지고 병명이 남았다(#233 알려진 한계). 이제 그 앞 병명까지 부정한다 (PR 전 diff 검토)
    assert disease_groups_of(text) == []
    assert conditions_of({"diagnosis_user_input": text}) == set()
    assert diseases_of({"diagnosis_user_input": text}, 60) == []


@pytest.mark.parametrize(
    ("text", "groups", "cond"),
    [
        ("감기인데 열은 없어요", ["cold_bronchitis"], None),
        ("장염 구토는 없어요", ["enteritis"], None),
        ("충치 통증 없음", ["dental_care"], "caries"),
        ("중이염 재발 예방", ["otitis_sinusitis"], "otitis"),
        ("중이염 열 없음", ["otitis_sinusitis"], "otitis"),
    ],
)
def test_negated_symptom_word_keeps_the_disease(text, groups, cond):
    # 증상만 부정한 글은 부정 말이 든 낱말과 그 바로 앞 낱말만 빠지고 병명은 남는다 (#233 리뷰)
    assert disease_groups_of(text) == groups
    if cond:
        assert cond in conditions_of({"diagnosis_user_input": text})


@pytest.mark.parametrize(
    ("text", "groups"),
    [
        ("감기(급성 비인두염) 아님", []),  # 닫는 괄호 뒤 부정은 괄호 앞 병명까지 (PR 전 diff 검토)
        ("접촉성 피부염(알레르기성) 아님", []),
        ("충치(없음.)", []),  # 치과 치료 후 뺄 말 '충치(없'은 괄호 포함 조각에서 본다
        ("충치(없음, 검진)", []),
        ("중이염·발열 없음", ["otitis_sinusitis"]),  # 부정은 가까운 조각만 (#181과 같음)
        ("중이염(고막 천공 없음)", ["otitis_sinusitis"]),
    ],
)
def test_bracket_negation_and_piece_exclusion(text, groups):
    assert disease_groups_of(text) == groups


@pytest.mark.parametrize("text", ["감기(급성 비인두염) 아님", "접촉성 피부염(알레르기성) 아님"])
def test_bracket_negation_finds_no_kdca_doc(text):
    # 질환군이 없으면 질병관리청 문서 찾기로 가므로 같은 규칙이어야 한다 (PR 전 diff 검토)
    assert docs_by_name(text, 3, False, PF) == []
