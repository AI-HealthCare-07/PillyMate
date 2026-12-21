"""보관 문장 판단: 다 쓴 약(사용한 패취 등)을 어디에 둘지는 보관 칸이 대신하지 않는다.

'손이 닿지 않는 곳'만 보고 보관 문장으로 지우던 사용한 패취 안내를 남기고, 일반 보관 문장은 전처럼 뺀다.
"""

import pytest

from app.services.guide.llm_answer_fixes import _drop_storage_only


@pytest.mark.parametrize(
    "s",
    [
        "사용한 패취는 아이의 시야와 손이 닿지 않는 곳에 두어야 해요.",
        "떼어 낸 패치는 접어서 아이 손이 닿지 않는 곳에 두어요.",
    ],
)
def test_used_item_placement_kept(s):
    assert _drop_storage_only(s) == s


@pytest.mark.parametrize(
    "s",
    [
        "어린이 손이 닿지 않는 곳에 보관해요.",
        "사용한 뒤에는 뚜껑을 꼭 닫아 보관해요.",
        "사용한 후 실온에 보관해 주세요.",
        "사용한 다음 냉장 보관해요.",
    ],
)
def test_plain_storage_still_dropped(s):
    assert _drop_storage_only(s) == ""


def test_other_sentence_in_same_caution_kept():
    assert _drop_storage_only("실온에서 보관해요. 열이 나면 진료받아요.") == "열이 나면 진료받아요."
