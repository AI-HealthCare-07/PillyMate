import pytest

from app.services.guide.generator import conditions_of
from app.services.guide.service import _group_templates, disease_groups_of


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


def test_comma_less_negation_drops_the_whole_fragment():
    # docs_by_name처럼 쉼표 없이 '중이염 아니고 감기'면 한 조각이라 둘 다 뺀다.
    assert conditions_of({"diagnosis_user_input": "중이염 아니고 감기"}) == set()
