"""약 알레르기·과다복용 응급 판단 (certain: 바로 응급 안내 / maybe: LLM 판단 + 119 한 줄 / none: 보통 질문)."""

import pytest

from app.services.chat.bot import SYSTEM_PROMPT, emergency_level


@pytest.mark.parametrize(
    "text",
    [
        # 과다복용: 실수·두 배·한꺼번에
        "약 실수로 2번 먹였어",
        "해열제를 실수로 두 번 먹였어요",
        "약을 2배로 먹였어요",
        "약을 두 배로 먹였어요",
        "깜빡하고 한 번 더 먹였어요",
        "중복으로 먹였어요",
        "시럽을 한 병 다 마셨어요",
        # 다른 사람 약
        "다른 아이 약을 먹였어요",
        "형 약을 먹였어요",
        "어른 감기약을 먹였어요",
        "엄마 약을 애가 먹었어요",
        # 아이가 몰래·혼자 먹음
        "애가 몰래 시럽을 다 마셨어요",
        # 약 알레르기 (아나필락시스 신호)
        "약 먹고 입술이 부었어요",
        "목이 조이는 것 같대요",
        "침을 못 삼켜요",
        "숨이 막혀요",
        "두드러기 나고 토했어요",
        "토하고 온몸에 두드러기가 났어요",
        # 지난 일로 시작해도 지금까지 이어짐
        "어제 약 먹고 입술이 부었는데 지금도 부어 있어요",
        "어제부터 입술이 계속 부어 있어요",
    ],
)
def test_allergy_and_overdose_certain(text):
    assert emergency_level(text) == "certain"


@pytest.mark.parametrize(
    "text",
    [
        # "두 번 먹였어요"만으로는 정상 복용과 구분이 안 됨 → LLM 판단 + 119 한 줄
        "해열제를 두 번 먹였어요",
        "2번 먹였어요",
        "한 번 더 먹였어요",
        "과다복용하면 어떻게 돼요?",
        # 지난 일이면 지금 응급인지 모름
        "어제 실수로 두 번 먹였는데 괜찮았어요",
        "어제 약 먹고 입술이 부었어요",
        # 약 알레르기일 수 있는 말
        "약 먹고 알레르기가 난 것 같아요",
        "항생제 먹고 몸이 빨갛게 올라왔어요",
        "연고 바르고 빨갛게 부었어요",
        "온몸에 두드러기가 났어요",
        "아나필락시스 증상이 뭐예요?",
        "목이 막혀요",
        # 조건·질문은 확실하지 않음
        "침을 못 삼키면 어떡해요?",
    ],
)
def test_allergy_and_overdose_maybe(text):
    assert emergency_level(text) == "maybe"


@pytest.mark.parametrize(
    "text",
    [
        "하루 두 번 먹였는데 열이 안 내려요",  # 처방대로 먹인 횟수
        "1일 3번 먹였어요",
        "약을 두 번 먹여도 돼요?",  # 아직 안 먹인 질문
        "형이랑 같은 약 먹여도 돼요?",
        "페니실린 알레르기가 있는데 이 약 먹여도 돼요?",  # 알레르기 정보 질문 → pharmacist_check로 LLM이 답함
        "알레르기 비염약인가요?",
        "아이 알레르기 정보를 바꿨어요",
        "제형이 시럽이에요",  # '형'이 낱말 속에 있음
        # 많이 먹은 게 아니라 빠뜨림·못 먹임
        "깜빡하고 약을 안 먹였어요",
        "실수로 약을 못 먹였어요",
        "실수로 한 번 빼먹었어요",
        # 보호자가 숨겨서 먹임 (아이가 몰래 먹은 게 아님)
        "약을 몰래 음식에 섞어 먹였어요",
    ],
)
def test_allergy_and_overdose_not_emergency(text):
    assert emergency_level(text) == "none"


def test_prompt_tells_llm_overdose_and_throat_are_emergency():
    assert "다른 사람 약" in SYSTEM_PROMPT
    assert "목이 조인다" in SYSTEM_PROMPT
