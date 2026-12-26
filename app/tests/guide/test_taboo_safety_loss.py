"""금기 문장을 중복으로 보고 뺄 때 안전 정보까지 사라지지 않는가 (남은 문제 84·134·136·137·138·146·147).

LLM·API는 부르지 않는다. 코드 금기 목록은 허가 원문 꼴의 문장으로 taboo_notice.plan이 직접 만든다.
"""

import pytest

from app.services.guide import llm_answer_fixes as lf
from app.services.guide import service
from app.services.guide import taboo_notice as tn

LIST = "1) 간장애 환자 2) 신장애 환자 3) 소화성 궤양 환자 4) 이 약에 과민반응 환자"
HISTORY = "1) 위장관 출혈 병력이 있는 환자 2) 신장애 환자"


def _left(sentence: str, permit: str = LIST, source: str = "") -> str:
    plan = tn.plan([], "투여 금기: " + permit, 96, [], "정", True)["items"]
    rows = [r for r in plan if r["class"] == "unknown" and not r["combination"]]
    return lf._drop_restated_taboo(sentence, [r["keys"] for r in rows], [r["condition"] for r in rows], permit, source)


@pytest.mark.parametrize(
    ("sentence", "permit"),
    [
        # 137: 금기 말 뒤에 다른 안내가 이어진다 (이어 주는 말이 무엇이든)
        ("간장애가 있으면 먹이지 않도록 하며 소변이 줄면 진료를 받아요.", LIST),
        ("신장애가 있으면 먹이지 않게 하되 물을 충분히 마시게 해요.", LIST),
        ("간장애가 있으면 쓰면 안 되는데 눈이 노래지면 바로 진료를 받아요.", LIST),
        # 138: 알레르기 조건 뒤의 응급 안내
        ("이 약에 과민반응이 있었다면 먹이지 말고 숨쉬기 힘들면 바로 119에 연락해요.", LIST),
        # 원문에 없는 조건(구토)이나 행동이 섞일 수 있어 '말고 …상의·진료'는 남긴다
        ("간장애가 있으면 먹이지 말고 의사와 상의해요.", LIST),
        ("간장애나 구토가 있으면 먹이지 말고 진료를 받아요.", LIST),
        # 136: 지금 있는 병 ↔ 지난 병력
        ("위장관 출혈이 있으면 먹이지 마세요.", HISTORY),
        # 134: 뒤의 진료과 상담 문장이 가리키는 이유
        ("신장애나 간장애가 있으면 이 약을 먹지 않아요. 소아신장내과 선생님과 이 약에 대해 꼭 상의해 주세요.", LIST),
    ],
)
def test_sentence_with_other_safety_information_is_kept(sentence, permit):
    assert _left(sentence, permit) == sentence


@pytest.mark.parametrize(
    ("sentence", "permit"),
    [
        ("간장애가 있으면 이 약을 먹이지 마세요.", LIST),
        ("간장애가 있거나 신장애가 있으면 먹이지 않아요.", LIST),
        ("간장애가 있으면 먹이지 않는 것이 좋아요.", LIST),
        ("간장애가 있으면 먹이면 안 돼요.", LIST),
        ("간장애가 있으면 먹이지 않도록 미리 의사에게 알려 주세요.", LIST),
        ("위장관 출혈을 겪은 적이 있으면 먹이지 마세요.", HISTORY),
        ("혈관부종이 있었으면 먹이지 않아요.", "1) 혈관부종 및 그 병력이 있는 환자"),
        ("이 약에 과민반응이 있었다면 먹이지 마세요.", LIST),
        ("이 약에 과민반응이 있었던 적이 있으면 먹이지 말고 약사에게 바로 알려 주세요.", LIST),
        # 원문은 지금 출혈만 말한다: 병력까지 넓힌 금기는 근거가 없어 남기지 않는다 (저장된 답에서 나온 문장)
        ("출혈이 있거나 출혈이 생긴 적이 있으면 먹이지 않아요.", "1) 출혈이 있는 환자"),
        # 카드 목록에 '최근의 두개내 또는 뇌내 출혈 병력'이 따로 있으면 중복이다 (저장된 답에서 나온 문장)
        (
            "두개내 출혈이 있었으면 먹이지 않아요.",
            "1) 최근의 두개내 또는 뇌내 출혈 병력 2) 출혈 위험이 높은 악성 종양이 있는 환자",
        ),
        ("이 약에 알레르기가 있었다면 먹이지 말고 약사에게 알려 주세요.", LIST),
        # 남기면 칸 수 제한 때문에 코드의 '과민증이 나타나면 바로 멈추고 …'가 밀려났다 (저장된 답 1건)
        ("이 약에 과민반응이 있었다면 먹이지 말고 바로 진료를 받아요.", LIST),
        ("소화성 궤양이 있었으면 먹이지 않아요.", LIST),  # LLM이 '있으면'과 섞어 쓰는 말
    ],
)
def test_same_taboo_is_still_dropped(sentence, permit):
    assert _left(sentence, permit) == ""


def test_past_history_is_kept_only_with_permit_source():
    """136: LLM이 병력을 말하면 원문(신중 투여 등)에 그 병의 병력이 있을 때만 다른 조건으로 보고 남긴다."""
    sentence = "소화성 궤양을 앓은 적이 있으면 먹이지 마세요."
    assert _left(sentence) == ""
    assert _left(sentence, source="신중 투여: 소화성 궤양의 병력이 있는 환자") == sentence


def _after_allergy(caution: str) -> list[str]:
    guide = {"medications": [{"medication_id": 1, "cautions": [caution]}]}
    return service.apply_allergy_cautions(guide, {1: "규칙 문장."}, ["페니실린"])["medications"][0]["cautions"][1:]


@pytest.mark.parametrize(
    "caution",
    [
        "숨쉬기 힘들거나 얼굴이 부으면 심한 알레르기 반응일 수 있으니 바로 응급실에 가세요.",
        "알레르기 반응이 나타나면 먹이기를 멈추고 진료받으세요.",
        "다른 알레르기 약과 함께 먹이지 마세요.",
        # #291 리뷰
        "알레르기 반응이 심하면 119에 연락해요.",
        "알레르기 반응이 심해지면 바로 응급실에 가요.",
        "알레르기 반응이 나타나면 안전을 위해 바로 진료받아요.",
        "얼굴이 부으면 알레르기 반응일 수 있으니 괜찮아 보여도 바로 병원에 가요.",
        "발진이나 두드러기 같은 알레르기 증상이 있으면 바로 병원에 가요.",
        "알레르기 반응이 있으면 바로 진료받아요.",
        "알레르기 반응이 의심되면 먹이는 것을 멈추고 진료받아요.",
        "입술이 붓거나 숨이 차면 알레르기 반응이니 바로 119에 연락해요.",
        "다른 알레르기 약과 함께 먹이면 더 졸려요.",
        "알레르기 약과 같이 먹이지 말고 약사에게 물어보세요.",
        "알레르기 반응이 생기면 계속 먹이지 말고 진료받아요.",
        "알레르기 반응이 생기면 계속 먹이면 안 되니 병원에 가요.",
        "알레르기 반응이 나타나면 멈추고 진료받은 뒤에 먹이세요.",
        "다른 알레르기 약과 함께 먹이면 더 졸리니 시간을 두고 먹이세요.",
        "알레르기 반응이 생기면 바로 의사에게 알려 주세요.",
        "알레르기 반응이 나타나면 의료진에게 연락하세요.",
        "입술이 부어오르면 알레르기 반응이니 119에 전화해요.",
    ],
)
def test_warning_not_about_allergy_history_is_kept(caution):
    assert _after_allergy(caution) == [caution]


@pytest.mark.parametrize(
    "caution",
    [
        "페니실린 알레르기가 있으니 두드러기가 생기면 멈추고 진료받아요.",
        "알레르기가 있으니 약사에게 확인해요.",
        "알레르기 체질이면 조심해서 먹여요.",
        "알레르기 약은 이미 확인된 약이므로 약사와 상의해 주세요.",  # 저장된 답에서 나온 문장
        "알레르기 걱정 없이 먹여도 돼요.",
        "알레르기는 괜찮으니 두드러기가 생기면 그때 진료받아요.",
        "약에 알레르기 반응이 있었다면 약사에게 알려 주세요.",
        "알레르기가 심하면 진료받고 먹여요.",  # 아이의 이력을 전제로 한 말
        "알레르기 반응이 나타나도 안전한 약이니 진료 없이 먹여도 돼요.",
        "페니실린 알레르기가 있으니 안전을 위해 두드러기가 생기면 진료받아요.",
        "알레르기가 있으면 진료받고 먹여요.",
        "알레르기 반응이 있었다면 진료받고 먹여요.",
        "알레르기 증상이 있었으니 진료받고 먹여요.",
        "알레르기가 있으니 입술이 붓거나 숨이 차면 병원에 가요.",
        "다른 알레르기 약과 함께 먹여도 졸리지 않아요.",
        "알레르기 반응이 생기면 그때 멈추고 진료받으면 되니 먹이세요.",
        "알레르기 반응이 없으면 계속 먹이고, 반응이 생기면 멈춰요.",
        "알레르기 반응이 생기면 그때 멈추면 되니 먹이면 돼요.",
        "알레르기 반응이 생기면 그때 멈추면 되니 먹여 주세요.",
        "알레르기가 있으면 의사에게 알려 주세요.",
        "알레르기 반응이 있었다면 의사에게 알려 주세요.",
        "알레르기 반응이 생기면 의사에게 알리면 되니 먹이세요.",
    ],
)
def test_sentence_about_allergy_history_is_still_replaced(caution):
    assert _after_allergy(caution) == []


@pytest.mark.parametrize(
    ("reason", "flipped"),
    [
        ("갈락토오스 불내성이 있으면 약사에게 확인해 주세요.", False),
        ("갈락토오스 불내성이 없으면 약사에게 확인해 주세요.", True),
        ("갈락토오스 불내성이 없는 아이는 약사에게 확인해 주세요.", True),
        ("갈락토오스 불내성이 없는지 약사에게 확인해 주세요.", False),  # 확인을 권하는 정상 질문
    ],
)
def test_reason_must_not_flip_the_condition(reason, flipped):
    assert lf._flips_condition(reason, "투여 금기: 갈락토오스 불내성 환자에게는 투여하지 않는다.") is flipped


def test_no_indication_is_not_a_missing_disease():
    assert not lf._flips_condition("소아 적응증이 없는 약이니 확인해 주세요.", "소아에 대한 사용경험이 없다.")
