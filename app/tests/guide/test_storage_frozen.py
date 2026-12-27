"""허가 원문이 냉동 보관을 말하면 카드가 '실온'으로 바꾸지 않는다 (멘토링 5차 AI 02 표본에서 찾음). 문장은 만든 예시다."""

import pytest

from app.services.guide.permit_storage import parse, render


@pytest.mark.parametrize(
    "texts",
    [
        ["밀봉용기, 냉동(-15~-25℃) 보관"],
        ["1) 이 약은 -20℃ 이하에서 냉동 보관하고, 사용하기 10분 전에 상온에서 녹여서 사용한다."],
        ["냉동보관", "사용 전 실온에서 해동한다."],
    ],
)
def test_frozen_storage_is_not_turned_into_room_temperature(texts: list[str]) -> None:
    out = render(parse(texts))
    assert "냉동실에 보관해요." in out
    assert "실온에서 보관" not in out
    for number in ("-15~-25℃", "-20℃"):
        assert (number in out) == any(number in t for t in texts)


@pytest.mark.parametrize(
    "text",
    [
        "실온보관. 냉동 보관하지 않는다.",
        "실온보관, 냉동보관 금지",
        "기밀용기, 실온(1~30℃)보관",
        "실온보관. 냉동보관은 피한다.",
        "실온보관. 냉동보관은 하지 않는다.",
        "실온보관. 냉동보관을 금한다.",
    ],
)
def test_do_not_freeze_stays_room_temperature(text: str) -> None:
    out = render(parse([text]))
    assert "냉동실" not in out
    assert "실온" in out


@pytest.mark.parametrize(
    "text",
    [
        "냉장보관(2-8℃), 냉동보관하면 안 됨",
        "냉동보관 불가, 냉장(2-8℃)보관",
        "냉장(2-8℃)보관. 냉동보관해서는 안 된다.",
        "냉장(2-8℃)보관. 냉동 보관하여서는 아니 된다.",
    ],
)
def test_do_not_freeze_stays_in_fridge(text: str) -> None:
    """냉동 금지를 말하는 꼴이 달라도 냉동 보관으로 읽지 않는다 (#260 리뷰)."""
    out = render(parse([text]))
    assert "냉동실" not in out
    assert "냉장고(2~8℃)에 보관해요." in out
