"""흔들지 말라는 금지의 세기('격렬하게')를 원문 그대로 남긴다. 합성 문장(실제 허가 원문 형태: '격렬하게 흔들어서는 안 된다')."""

import pytest

from app.services.guide.permit_storage import parse, render


def out(*texts: str) -> str:
    return render(parse(list(texts)))


@pytest.mark.parametrize(
    ("text", "want"),
    [
        ("2~8℃에서 보관한다. 격렬하게 흔들어서는 안 된다.", "격렬하게 흔들지 마세요."),
        ("냉장 보관하고, 격렬히 흔들지 말 것.", "격렬히 흔들지 마세요."),
        ("냉장 보관. 심하게 흔들지 마십시오.", "심하게 흔들지 마세요."),
        ("냉장 보관. 세게 진탕하지 말 것.", "세게 흔들지 마세요."),
    ],
)
def test_degree_is_kept(text: str, want: str) -> None:
    assert want in out(text)


def test_plain_ban_stays_plain() -> None:
    got = out("2~8℃에서 보관하고 흔들지 말 것.")
    assert "흔들지 마세요." in got and "격렬" not in got


def test_plain_ban_wins_over_degree() -> None:
    """같은 약에 '흔들지 말 것'(넓은 금지)과 '격렬하게 흔들지 말 것'이 함께 있으면 넓은 쪽."""
    got = out("냉장 보관한다. 흔들지 말 것.", "격렬하게 흔들어서는 안 된다.")
    assert "흔들지 마세요." in got and "격렬하게 흔들지" not in got


def test_condition_is_not_a_ban() -> None:
    got = out("사용 전 잘 흔들어 주십시오. 세게 흔들지 않으면 약이 고르게 섞이지 않는다.")
    assert "흔들지 마세요" not in got
