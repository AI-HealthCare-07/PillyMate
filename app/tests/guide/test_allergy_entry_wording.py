"""알레르기 입력에 조사·이음말이 붙어도 약 안내와 '확인하지 못한 알레르기' 안내가 빠지지 않는다."""

import pytest

from app.services.chat.bot import _child_for_chat
from app.services.guide.allergy_class_label import class_words
from app.services.guide.generator import allergy_flags, allergy_list, unchecked_allergies

CEFACLOR = {
    "medication_id": 1,
    "name": "시클러건조시럽(세파클러)",
    "ingredient": "cefaclor",
    "atc_code": "J01DC04",
    "route": "내복",
}


@pytest.mark.parametrize(
    "text",
    [
        "세파",
        "세파 알레르기",
        "세파에 알레르기",
        "세파계",
        "세파계 항생제",
        "세파계열",
        "세파를 먹으면 두드러기",
        "세파로스포린",
        "세팔로스포린에 알레르기",
        "세파랑 땅콩",
        "땅콩이랑 세파",
        "우유와 세파계 항생제",
    ],
)
def test_cephalosporin_short_names_flag_cefaclor(text):
    assert 1 in allergy_flags(allergy_list(text), [CEFACLOR])


@pytest.mark.parametrize("text", ["세파콜과립", "세파인정", "세파드록실", "땅콩", "우유랑 계란"])
def test_other_words_are_not_read_as_cephalosporin_short_name(text):
    assert class_words(text) == ()


@pytest.mark.parametrize("text", ["땅콩", "우유랑 계란", "대파랑 양파"])
def test_unrelated_allergy_does_not_flag_cefaclor(text):
    assert allergy_flags(allergy_list(text), [CEFACLOR]) == {}


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("우유랑 계란", ["우유", "계란"]),
        ("계란이랑 우유", ["계란", "우유"]),
        ("우유하고 계란", ["우유", "계란"]),
        ("우유와 계란", ["우유", "계란"]),
        ("계란과 우유", ["계란", "우유"]),
        ("우유 및 계란", ["우유", "계란"]),
        ("우유 랑 계란", ["우유", "계란"]),
        ("우유랑계란", ["우유", "계란"]),
        ("세파랑 땅콩", ["세파", "땅콩"]),
        ("세파랑땅콩", ["세파", "땅콩"]),
        ("대파랑 양파", ["대파", "양파"]),
        ("고양이랑 강아지", ["고양이", "강아지"]),
        ("사과와 복숭아, 우유랑 콩", ["사과", "복숭아", "우유", "콩"]),
        ("콩과 밀", ["콩", "밀"]),
        ("땅콩하고 우유 알레르기", ["땅콩", "우유 알레르기"]),
        ("우유와 계란 먹으면 두드러기와 구토", ["우유", "계란 먹으면 두드러기와 구토"]),
    ],
)
def test_joined_allergies_are_split(text, expected):
    assert allergy_list(text) == expected
    assert allergy_list(allergy_list(text)) == expected


@pytest.mark.parametrize(
    "text",
    [
        "사과",
        "사과 알레르기",
        "모과 알레르기",
        "과일",
        "견과 알레르기",
        "견과류",
        "키위와인",
        "파랑 색소",
        "노랑 색소",
        "고양이 털",
        "치와와 털",
        "콩과 식물",
        "우유와 비슷한 음식",
        "두드러기와 발진",
        "가려워하고 부어요",
        "세파를 먹으면 두드러기와 발진",
        "포도당-갈락토오스 흡수장애",
        "과당 불내성",
    ],
)
def test_words_that_only_look_joined_stay_whole(text):
    assert allergy_list(text) == [text]


@pytest.mark.parametrize(
    ("text", "unchecked"),
    [("우유랑 계란", ["우유"]), ("계란이랑 우유", ["우유"]), ("우유, 계란", ["우유"]), ("세파랑 땅콩", ["세파"])],
)
def test_unchecked_allergy_notice_survives_joining(text, unchecked):
    assert unchecked_allergies(allergy_list(text)) == unchecked


def test_old_guide_with_unsplit_allergy_is_not_reported_as_changed():
    now = {"allergies": allergy_list("우유랑 계란")}
    assert "changed_since_guide" not in _child_for_chat({"allergies": ["우유랑 계란"]}, now)
    assert _child_for_chat({"allergies": ["우유"]}, now)["changed_since_guide"] == ["allergies"]


@pytest.mark.parametrize(
    "text",
    [
        "계란 먹으면 입술과 눈이 부어요",
        "계란 먹으면 얼굴과 목이 빨개져요",
        "약 먹고 배와 다리에 발진",
        "주사 맞고 팔과 다리가 빨개졌어요",
        "우유 마시면 얼굴이랑 목이 빨개져요",
        # 지난 일로 적은 말 (#245 두 번째 리뷰)
        "계란 먹었는데 입술과 눈이 부음",
        "우유 마셨더니 얼굴과 목이 빨개",
        "계란 먹었을 때 얼굴과 목 발진",
        "우유 마신 뒤 얼굴과 목이 빨개짐",
        "약 먹인 뒤 배와 다리 발진",
    ],
)
def test_reaction_after_eating_is_not_split(text):
    # 몸 부위의 '과'에서 나누면 "앱이 확인하지 못한 알레르기예요(눈이 부어요)"가 떴다 (#245 리뷰)
    assert allergy_list(text) == [text]


def test_known_allergens_after_eating_are_still_split():
    assert allergy_list("먹으면 붓는 것은 우유랑 계란") == ["먹으면 붓는 것은 우유", "계란"]
    assert allergy_list("계란 먹었는데 붓고 우유랑 땅콩도 부음") == ["계란 먹었는데 붓고 우유", "땅콩도 부음"]
    assert allergy_list("우유랑 계란 먹으면 얼굴과 목이 빨개져요") == ["우유", "계란 먹으면 얼굴과 목이 빨개져요"]
