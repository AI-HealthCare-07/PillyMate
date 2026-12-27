"""관리 포인트는 실제 증상 표현만 골라 보호자에게 보일 이름으로 안내한다."""

import pytest

from app.services.guide import generator

FOCUS = generator.load("DATA-REF-006_focus.json")
GROUP_BY_ID = {item["id"]: group for group, items in FOCUS["groups"].items() for item in items}

NEG = {
    "ent.focus.fluid": [
        "토요일 저녁부터 배가 아파요",
        "아토피가 있어요",
        "토마토 먹고 배가 아파요",
        "토마토 두 개 먹었어요",
        "5/3(토)부터 콧물",
        "약물 변경했어요",
        "약물변경했어요",
        "소변이 묽어요",
        "눈에 물 같은 변화",
        "항문 주변이 물처럼 짓물렀어요",
        "입주변이 물 같아요",
        "변이 묽지 않아요",
        "변이 묽진 않았어요",
    ],
    "hfmd.focus.water": [
        "입원했던 적 있어요",
        "입학 준비중",
        "옷을 입고",
        "흡입기 사용해요",
        "흡입이 안 돼요",
        "옷을 입을 때 싫어해요",
    ],
    "extract.focus.swelling": ["부드러운 음식을 먹였어요", "두부 먹었어요", "부작용 걱정", "부딪혀서", "일부만 먹어요"],
    "extract.focus.bleeding": [
        "커피를 쏟았어요",
        "찬 음식은 피해요",
        "피자를 먹었어요",
        "피아노 학원",
        "피검사 했어요",
        "아토피가 있어요",
        "두피가 가려워요",
        "집에서 피부를 긁어요",
        "어린이집에서 피곤해해요",
        "피 검사 했어요",
    ],
    "trauma.focus.checkup": ["분홍색 콧물", "파란색 약", "검은색 변", "피부색이 변했어요", "색소 침착"],
    "trauma.focus.again": ["빠른 시간 안에 왔어요", "빠르게 걸어요", "빠뜨리고 먹었어요"],
    "cold.focus.air": [
        "초코 막 먹었어요",
        "코가 막 흘러요",
        "코 막 비벼요",
        "약 먹일 때 코 막고 먹여요",
        "코가 안 막혀요",
        "코가 막히지는 않아요",
        "코가 막히진 않았어요",
    ],
    "cold.focus.rest": [
        "처지진 않았어요",
        "뒤처지는 것 같아요",
        "뒤처져서 걸어요",
        "뒤쳐져 있어요",
        "발진이 펼쳐져 있어요",
        "치아가 겹쳐져 있어요",
        "옷이 걸쳐진 채로",
        "감기 기운이 없어요",
        "몸살기운 없어요",
        "축쳐지진 않았어요",
        "축쳐지지 않아요",
        "늘어지진 않았어요",
        "약기운이 빠져서 다시 보채요",
        "약 기운 빠지면 다시 울어요",
        "독감 기운은 없대요",
        "중이염 기운은 없대요",
        "폐렴 기운은 없어요",
        "코막힘 없어요",
        "근처진료 받았어요",
    ],
}
POS = {
    "ent.focus.fluid": [
        "토했어요",
        "자꾸 토해요",
        "구토",
        "토하고 설사해요",
        "토할 것 같아요",
        "분수토",
        "토도 했어요",
        "토 두 번",
        "토 많이 해요",
        "밤에 토",
        "토 안 멈춰요",
        "토나와요",
        "토한 적 있어요",
        "토가 나올 것 같대요",
        "토사물",
        "먹으면 토합니다",
        "토많이 해요",  # 조사·횟수 (#240 리뷰)
        # 설사를 평소 말로 적은 것
        "묽은 변을 봐요",
        "묽은변",
        "변이 묽어요",
        "변이묽어요",
        "물똥을 쌌어요",
        "물 같은 변",
        "물같은 변",
        "물같은변",
        "묽은 대변",
        "묽은 똥",
        "묽은 응가를 해요",
        "똥이 묽어요",
        "응가가 묽어요",
        "변이 너무 묽어요",
        "변도 묽고",
        "물 같은 똥",
        "변이 물처럼 나와요",
        "대변이 묽어요",
        "아기변이묽어요",
        "변이 물 같아요",
        "변을 묽게 봐요",
        "똥을 물처럼 싸요",
        "물응가",
    ],
    "hfmd.focus.water": [
        "입안이 헐었어요",
        "입 안이 아파요",
        "입술에 물집",
        "입맛이 없어요",
        "침을 흘려요",
        "입에 물집",
        "입 헐었어요",
        "입 아파해요",
        "입 주변에 수포",
        "입천장에 물집",
        "입가에 물집",
        "입병",
        "입 벌리기 힘들어해요",
        "입도 아파해요",
    ],
    "extract.focus.swelling": [
        "볼이 부었어요",
        "잇몸이 부어요",
        "부기가 있어요",
        "부종",
        "붓기",
        "퉁퉁 부음",
        "부풀었어요",
        "부웠어요",
        "부워요",
        "부으면 아파해요",
        "부을 때",
    ],
    "extract.focus.bleeding": [
        "피가 나요",
        "피 나요",
        "피 났어요",
        "코피가 났어요",
        "피맛이 나요",
        "출혈",
        "피도 나요",
        "피를 흘려요",
        "잇몸에서 피",
        "피 조금 나요",
        "피 많이 나요",
        "피 안 멈춰요",
        "피 섞인 콧물",
        "피섞인 가래",
        "피까지 나요",
        "피흘려요",
        "침에 피",
        "잇몸에서 피납니다",
        "잇몸 피남",
        "피많이 나요",
    ],
    "trauma.focus.checkup": [
        "이가 변색됐어요",
        "앞니 색이 변했어요",
        "노란색 콧물, 앞니 색이 까매졌어요",
        "검진",
        "이 색 변화 있어요",
        "이 색깔이 이상해요",
        "앞니 색이 까맣게 됐어요",
        "이 색이 이상해요",
        "이 색이 누렇게 됐어요",
        "앞니 색이 누래졌어요",
        "이 색이 어둡습니다",
    ],
    "trauma.focus.again": [
        "이가 빠졌어요",
        "또 빠지면",
        "이가 빠져요",
        "앞니 이 빠짐",
        "이가 빠질 것 같아요",
        "이가 빠집니다",
        "앞니가 빠졋어요",
    ],
    # 증상 버튼 이름과 다르게 평소 말로 적은 것
    "cold.focus.air": [
        "코가 막혀요",
        "코가막혀 해요",
        "코 막혀서 못 자요",
        "코막혀요",
        "코막힘이 심해요",
        "기침코막힘",
        "코가 너무 막혀요",
        "코가 꽉 막혔어요",
        "코도 막혀요",
        "코가 막혓어요",
        "코가 심하게 막혀요",
        "코가 너무 꽉 막혔어요",
        "코가 막히고 콜록거려요",
    ],
    "cold.focus.rest": [
        "축 처져요",
        "축처져 있어요",
        "아이가 처졌어요",
        "자꾸 처지고 자요",
        "몸이 처지는 것 같아요",
        "몸이 쳐져요",
        "쳐졌어요",
        "축쳐져요",
        "늘어져 있어요",
        "늘어졌어요",
        "기운이 없어요",
        "기운 없어 해요",
        "기운없음",
        "기운이 너무 없어요",
        "기운도 없어요",
        "기운이 빠져 있어요",
        "축 쳐지고 잠만 자요",
        "축 쳐진 상태예요",
        "축 늘어지고 잠만 자요",
        "자꾸 늘어지는 것 같아요",
        "축 늘어진 상태예요",
        "축 처진 것 같아요",
        "힘이 없어요",
        "힘없이 누워 있어요",
        "무기력해요",
        "기력이 없어요",
        "힘은 없어요",
        "자꾸 늘어지네요",
        "아이가기운없어요",
        "축쳐지고 있어요",
    ],
}
FEVER_NEG = [
    "같은 계열인 약이에요",
    "열흘 전부터 기침",
    "열 살 아이예요",
    "열심히 양치해요",
    "열 번 정도 설사",
    "문을 열었다가",
    "고막 파열 병력",
    "고막 파열이 있어요",
    "치열이 고르지 않아요",
    "열차 타고",
    "이마 열상",
    "열 개 먹었어요",
    "열 시에 먹였어요",
    "열 달 된 아기예요",
    "열 분 뒤에 먹였어요",
    "열 방울 넣었어요",
]
FEVER_POS = [
    "열도 나요",  # 조사가 붙은 말 (#240 리뷰)
    "열은 38.5도",
    "열을 재니 38도",
    "38도 열",
    "열 심해요",
    "열 있어요",  # 말 모양이 더 있었다 (PR 전 diff 검토)
    "기침/열",
    "열이 38도",
    "열 38도",
    "열이 나요",
    "열 나요",
    "발열",
    "고열이에요",
    "미열",
    "해열제 먹였어요",
    "열감이 있어요",
    "열",
    "귀가 후 열이 나요",
    "열 많이 나요",
    "열 안 떨어져요",
    "밤에 열",
    "열 계속 나요",
    "갑자기 열",
    "열 살짝 있어요",
    "열 시작됐어요",
    "기침이랑 열",
    "38도열",
    "열38도",
    "열까지 나요",
    "열만 나요",
    "열꽃이 폈어요",
    "열올라요",
    "열안떨어져요",
    "열기운이 있어요",
    "열 시럽 먹였어요",
    "열 시트 붙였어요",
    "열 살살 나요",
    "열 번갈아 나요",
    "열로 보채요",
    "열과 기침",
    "열때문에 못 자요",
    "밤에 열납니다",
    "열많이 나요",
]
EAR_NEG = [
    "귀가 후 열이 나요",
    "귀가후 열이 나요",
    "귀가 후에 열이 나요",
    "귀가했는데 열이 나요",
    "귀찮아해요",
    "귀여워요",
    "귀국한 지 얼마 안 됐어요",
]
EAR_POS = ["귀가 후끈거려요", "귀가 아파요", "귀 통증", "귀를 만져요", "귀에서 물이 나와요", "귀 아픔"]


def _focus_reason(item_id: str, symptoms: str) -> str:
    points = generator.pick_focus_points(GROUP_BY_ID[item_id], 43, {}, symptoms, FOCUS)
    return next(p["reason_for_child"] for p in points if p["id"] == item_id)


@pytest.mark.parametrize(("item_id", "text"), [(item, text) for item, texts in NEG.items() for text in texts])
def test_lookalike_does_not_match(item_id, text):
    assert "보호자가 입력한 증상(" not in _focus_reason(item_id, text)


@pytest.mark.parametrize(("item_id", "text"), [(item, text) for item, texts in POS.items() for text in texts])
def test_symptom_matches(item_id, text):
    assert "보호자가 입력한 증상(" in _focus_reason(item_id, text)


@pytest.mark.parametrize(
    ("item_id", "text", "word"),
    [
        ("cold.focus.air", "코가 막혀요", "코막힘"),
        ("ent.focus.fluid", "묽은 변", "설사"),
        ("cold.focus.rest", "몸이 쳐져요", "처짐"),
    ],
)
def test_plain_words_show_display_word(item_id, text, word):
    assert f"증상({word})" in _focus_reason(item_id, text)


@pytest.mark.parametrize("text", ["열 기운 없어요", "열기운이 없어요", "해열제 기운이 빠졌나 봐요"])
def test_fever_or_medicine_feeling_is_not_lethargy(text):
    """'열'은 부정문이나 '해열'에도 걸리는 지금 동작 그대로 두고, '처짐'만 아닌지 본다."""
    assert "처짐" not in _focus_reason("cold.focus.rest", text)


def test_reason_shows_display_word_once():
    assert "증상(구토)과" in _focus_reason("ent.focus.fluid", "토했어요, 자꾸 토해요")


def test_no_unreviewed_one_letter_keyword():
    one = {
        word
        for items in FOCUS["groups"].values()
        for item in items
        for word in item.get("symptom_keywords", [])
        # 이번 범위에서 제외한 근관치료 항목의 기존 '씹'만 허용한다.
        if len(word) == 1 and (item["id"], word) != ("dental.focus.treated_tooth", "씹")
    }
    assert one <= {"침", "숨", "귀", "열"}


@pytest.mark.parametrize(
    ("pick", "item_id", "word"),
    [
        ("열", "common.focus.observe", "열"),
        ("기침, 열", "common.focus.observe", "열"),
        ("구토", "ent.focus.fluid", "구토"),
        ("귀 아픔", "om.focus.followup", "귀"),
    ],
)
def test_symptom_buttons_still_match(pick, item_id, word):
    assert f"증상({word})" in _focus_reason(item_id, pick)


@pytest.mark.parametrize("text", FEVER_NEG)
def test_fever_lookalike_does_not_match(text):
    assert "증상(열" not in _focus_reason("common.focus.observe", text)


@pytest.mark.parametrize("text", FEVER_POS)
def test_fever_matches(text):
    assert "증상(열" in _focus_reason("common.focus.observe", text)


@pytest.mark.parametrize("text", EAR_NEG)
def test_ear_lookalike_does_not_match(text):
    assert "증상(귀" not in _focus_reason("om.focus.followup", text)


@pytest.mark.parametrize("text", EAR_POS)
def test_ear_matches(text):
    assert "증상(귀" in _focus_reason("om.focus.followup", text)
