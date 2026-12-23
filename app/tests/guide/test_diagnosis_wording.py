"""병명 글의 부정 표현과 같은 병의 다른 말을 질환군·세부 병·위험 신호·질병관리청 문서가 똑같이 읽는다."""

import pytest

from app.services.diagnosis_code_names import load_easy_names
from app.services.guide.diagnosis_wording import normalize_diagnosis
from app.services.guide.disease_warnings import diseases_of
from app.services.guide.generator import conditions_of
from app.services.guide.kdca_home_care import allergy_hint_from, docs_by_name, load_prefetched
from app.services.guide.service import disease_groups_of

PF = load_prefetched()
COLD, OTITIS, PNEUMONIA = 5423, 3568, 5474


def found(text):
    rx = {"diagnosis_user_input": text}
    docs = [d.sn for d in docs_by_name(text, 3, allergy_hint_from(text), PF)]
    return disease_groups_of(text), conditions_of(rx), diseases_of(rx, 36), docs


@pytest.mark.parametrize(
    "text",
    [
        "폐렴 없이 기관지염",
        "폐렴 소견은 없고 기관지염",
        "폐렴은 전혀 아니고 기관지염",
        "폐렴은 보이지 않고 기관지염",
    ],
)
def test_denied_pneumonia_leaves_only_bronchitis(text):
    assert found(text) == (["cold_bronchitis"], set(), [], [])


@pytest.mark.parametrize("text", ["폐렴은 아닌 것 같대요", "폐렴 아님", "중이염 의심 아님", "아토피 피부염 아님"])
def test_denied_disease_alone_finds_nothing(text):
    assert found(text) == ([], set(), [], [])


@pytest.mark.parametrize(
    "text",
    [
        "중이염 아닌 감기",
        "중이염 말고 감기",
        "중이염 없는 감기",
        "중이염아닌감기",
        "중이염아니고감기",
        "폐렴이나 중이염은 아니고 감기",
        "열 없는 감기",
        "합병증 없는 감기",
    ],
)
def test_cold_after_denied_word_stays(text):
    assert found(text) == (["cold_bronchitis"], set(), [], [COLD])


@pytest.mark.parametrize(
    "text",
    [
        "기침 없는 중이염",
        "틀림없는 중이염",
        "중이염이 틀림없어요",
        "중이염인데 소견 없음",
        "중이염이 낫지 않아요",
        "중이염이 없어지지 않아요",
        "중이염 아닌지 확인",
    ],
)
def test_otitis_that_is_not_denied_stays(text):
    assert found(text) == (["otitis_sinusitis"], {"otitis"}, ["otitis"], [OTITIS])


def test_not_only_means_both():
    groups, conditions, _, docs = found("감기뿐만 아니라 중이염도")
    assert groups == ["cold_bronchitis", "otitis_sinusitis"]
    assert conditions == {"otitis"}
    assert set(docs) == {COLD, OTITIS}


def test_denied_allergy_is_not_an_allergy_hint():
    assert not allergy_hint_from("알레르기 없는 결막염")
    assert allergy_hint_from("알레르기 결막염인데 유행성은 아니에요")


@pytest.mark.parametrize(
    ("text", "same_as"),
    [
        ("상기도감염", "감기"),
        ("급성 상기도 감염", "감기"),
        ("치아우식증", "충치"),
        ("썩은 이", "충치"),
        ("이가 썩었어요", "충치"),
        ("편도선염", "편도염"),
        ("결막에 염증", "결막염"),
        ("발목을 삐었어요", "발목 염좌"),
        ("발목 접질렸어요", "발목 염좌"),
    ],
)
def test_other_words_for_the_same_disease(text, same_as):
    assert found(text) == found(same_as)
    assert found(text)[3], "질병관리청 문서를 찾는다"


@pytest.mark.parametrize(
    "text",
    [
        "하기도감염",
        "썩은 이유식",
        "썩은 이 없음",
        "치아우식증 없음",
        "상기도감염 아님",
        "발목을 삔 게 아니래요",
        "발목 안 삐었어요",
        "발목을 삐끗했어요",
        "입안에 염증",
    ],
)
def test_similar_words_find_nothing(text):
    assert found(text) == ([], set(), [], [])


def test_inflammation_with_a_verb_reads_like_the_disease_name():
    assert found("결막에 염증이 생겼어요") == found("결막염이 생겼어요")
    assert disease_groups_of("결막에 염증이 생겼어요") == ["conjunctivitis"]


def test_pulled_rotten_tooth_is_still_an_extraction():
    assert "tooth_extraction" in disease_groups_of("썩은 이를 뽑았어요")


def test_easy_names_are_not_rewritten():
    # 쉬운 병명은 글자가 그대로여야 그 코드의 문서를 찾는다
    assert [n for n in load_easy_names().values() if normalize_diagnosis(n) != n] == []


# ---- 병이 있는데 부정으로 읽거나, 부정한 삠·충치를 병명으로 바꾸던 글 (#245 리뷰)


@pytest.mark.parametrize(
    ("text", "same_as"),
    [
        ("중이염 진단받고 기운 없어요", "중이염"),
        ("폐렴 확진인데 기운이 없어요", "폐렴"),
        ("중이염 의심으로 기운 없어요", "중이염"),
        ("중이염 소견으로 약 받았는데 열은 없어요", "중이염"),
        ("천식 말고는 없어요", "천식"),
        ("감기 없었는데 어제 걸렸대요", "감기"),
        ("중이염 없다가 다시 생겼어요", "중이염"),
    ],
)
def test_disease_the_child_has_is_not_dropped(text, same_as):
    assert found(text) == found(same_as) != ([], set(), [], [])


@pytest.mark.parametrize(
    "text",
    [
        "폐렴 소견없음",
        "폐렴 소견은 없어요",
        "폐렴 진단은 아니래요",
        "폐렴 없었어요",
        # 조사가 겹친 말 (#245 두 번째 리뷰)
        "중이염 소견으로는 없대요",
        "중이염 의심까지는 아니래요",
        "중이염 소견으로 보이지 않아요",
    ],
)
def test_denied_with_hedge_word_still_finds_nothing(text):
    assert found(text) == ([], set(), [], [])


@pytest.mark.parametrize(
    "text",
    [
        "발목을 삔 적 없어요",
        "발목을 접질린 적은 없어요",
        "발목을 삔 것 같진 않아요",
        "발목을 삔 건 아니에요",
        "이가 썩은 것 같진 않아요",
        "이가 썩은 적 없어요",
        "이가 썩은 건 아니에요",
    ],
)
def test_denied_sprain_or_cavity_finds_nothing(text):
    assert found(text) == ([], set(), [], [])


@pytest.mark.parametrize(("text", "sn"), [("발목을 삔 것 같아요", 5441), ("이가 썩은 것 같아요", 6891)])
def test_guessed_sprain_or_cavity_is_kept(text, sn):
    assert sn in found(text)[3]
