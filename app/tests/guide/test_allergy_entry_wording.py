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


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("우유 계란", ["우유", "계란"]),
        ("우유 계란 새우", ["우유", "계란", "새우"]),
        ("우유 페니실린", ["우유", "페니실린"]),
        ("우유 항생제", ["우유", "항생제"]),
        ("게 새우", ["게", "새우"]),
        ("굴 전복 홍합", ["굴", "전복", "홍합"]),
        ("조개류 아황산류", ["조개류", "아황산류"]),
        ("꽃가루 집먼지 진드기 고양이", ["꽃가루", "집먼지 진드기", "고양이"]),
        ("우유 계란이랑 새우", ["우유", "계란", "새우"]),
        ("우유 계란 알레르기", ["우유", "계란 알레르기"]),
        ("고양이 강아지 털", ["고양이", "강아지 털"]),
    ],
)
def test_known_names_with_only_spaces_are_split(text, expected):
    assert allergy_list(text) == expected
    assert allergy_list(", ".join(expected)) == expected


@pytest.mark.parametrize(
    "text",
    [
        "집먼지 진드기",
        "고양이 털",
        "복숭아 털",
        "우유 단백질",
        "계란 흰자",
        "계란 알레르기",
        "페니실린 항생제",
        "항생제 페니실린",
        "아스피린 소염진통제",
        "망고 계란",  # 모르는 이름이 섞이면 서버는 나누지 않고, 입력 화면이 묻는다
        "계란 먹으면 두드러기",
    ],
)
def test_one_name_with_space_stays_whole(text):
    assert allergy_list(text) == [text]


# 「식품 등의 표시·광고에 관한 법률 시행규칙」 별표 2 Ⅰ.1.가 알레르기 유발물질 (개정 2024. 12. 30., 2026-12-25 확인)
OFFICIAL_FOOD_ALLERGENS = (
    "알류 우유 메밀 땅콩 대두 밀 고등어 게 새우 돼지고기 복숭아 토마토 아황산류 호두 닭고기 쇠고기 오징어 조개류 굴 전복 홍합 잣"
).split()


def test_official_food_allergens_are_all_known():
    assert allergy_list(" ".join(OFFICIAL_FOOD_ALLERGENS)) == OFFICIAL_FOOD_ALLERGENS


def test_unchecked_notice_survives_spaces():
    assert unchecked_allergies(allergy_list("우유 계란")) == ["우유"]
    assert unchecked_allergies(allergy_list("우유 페니실린")) == ["우유"]


@pytest.mark.parametrize(
    "text",
    [
        "없음", "없어요", "없습니다.", "아직 없어요", "딱히 없어요", "해당없음", "특이사항 없음", "알레르기 없음", "알레르기는 없어요",
        "알러지 없음", "약 알레르기 없음", "음식 알레르기는 아직 없어요", "현재까지 없음", "괜찮아요", "다 괜찮아요", "-",
    ],
)  # fmt: skip
def test_saying_no_allergy_is_not_an_allergy(text):
    assert allergy_list(text) == []
    assert allergy_list([text]) == []  # 예전 가이드에 목록으로 저장된 글
    assert allergy_list(f"{text}, 계란") == ["계란"]


@pytest.mark.parametrize(
    "text",
    [
        "페니실린 알레르기 없음",
        "페니실린은 괜찮아요",
        "페니실린 먹으면 안 괜찮아요",
        "페니실린 말고는 없어요",
        "페니실린 외에는 없음",
        "페니실린 빼고 다 괜찮아요",
        "페니실린 알레르기 없는 줄 알았는데 두드러기",
    ],
)
def test_named_allergy_with_denial_keeps_warning(text):
    # 이름이 있으면 서버는 빼지 않는다. 잘못 빼면 경고가 사라져서 입력 화면이 보호자에게 묻는다 (#279 리뷰)
    amoxicillin = {"medication_id": 1, "name": "아목시실린캡슐", "ingredient": "amoxicillin", "route": "내복"}
    assert allergy_list(text) == [text]
    assert 1 in allergy_flags(allergy_list(text), [amoxicillin])


@pytest.mark.parametrize("text", ["모름", "아직 모르겠어요", "무", "안 괜찮아요", "없는 줄 알았어요"])
def test_unclear_words_are_not_read_as_no_allergy(text):
    assert allergy_list(text) == [text]
