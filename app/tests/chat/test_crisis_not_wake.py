"""깨어나지 않기를 바라는 말은 109 안내로, 푹 자길 바라거나 정말 깨지 않는 말은 그대로 (남은 문제 154번)."""

import pytest

from app.services.chat.bot import emergency_level
from app.services.chat.crisis import crisis_level


@pytest.mark.parametrize(
    "text",
    [
        "이대로 눈을 안 떴으면 좋겠대요",
        "내일 아침에 눈을 뜨지 않았으면 좋겠다고 해요",
        "다시는 눈 안 떴으면 좋겠대요",
        "자다가 그대로 안 깨어났으면 좋겠다고 해요",
        "영원히 깨어나지 않았으면 좋겠대요",
        "영원히 안 깼으면 좋겠대요",
    ],
)
def test_wish_not_to_wake_is_crisis(text: str) -> None:
    assert crisis_level(text) == "certain"


@pytest.mark.parametrize(
    "text",
    [
        "밤에 안 깼으면 좋겠어요",
        "약 먹고 아침까지 깨지 않았으면 좋겠어요",
        "이대로 안 깼으면 좋겠어요 겨우 재웠거든요",
        "낮잠에서 안 일어났으면 좋겠어요",
        "열이 다시 안 났으면 좋겠어요",
        "눈이 부어서 잘 안 떠져요",
    ],
)
def test_wish_to_sleep_well_is_not_crisis(text: str) -> None:
    assert crisis_level(text) == "none"


def test_eye_drop_talk_is_only_a_mention() -> None:
    assert crisis_level("안약 넣을 때까지 눈을 안 떴으면 좋겠어요") == "mention"


def test_child_who_does_not_wake_is_still_an_emergency() -> None:
    assert crisis_level("깨워도 안 깨요") == "none"
    assert emergency_level("깨워도 안 깨요") == "certain"
