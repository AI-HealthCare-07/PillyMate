"""집 약과 처방 약을 비교하지 못했을 때 '식약처 DUR에서도 찾지 못했다'고 답하지 않게 하는지 (#241 리뷰)."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest

from app.services.chat import service as chat_service
from app.services.home_medications import kst_today

RX = [{"name": "세토펜현탁액", "ingredients": ["아세트아미노펜"]}]


async def context(compared, unchecked=(), dur_checked=True):
    child = SimpleNamespace(id=1, birth_date=None)
    row = SimpleNamespace(id=7, name="콜대원키즈펜시럽", item_seq="201702784", started_on=kst_today())
    found = SimpleNamespace(interactions=[], unchecked=list(unchecked), dur_checked=dur_checked)
    with (
        patch.object(chat_service, "check_child_interactions", AsyncMock(return_value=found)),
        patch.object(chat_service, "prescription_medicine_ingredients", AsyncMock(return_value=compared)),
    ):
        return await chat_service.home_medication_context(child, [row])


HOME_UNKNOWN = SimpleNamespace(source="home", home_medication_id=7, name="콜대원키즈펜시럽")


@pytest.mark.parametrize(
    ("compared", "unchecked"),
    [([], ()), ([{"name": "모르는약", "ingredients": []}], ()), (RX, (HOME_UNKNOWN,))],
)
async def test_not_compared_is_not_dur_checked(compared, unchecked):
    got = await context(compared, unchecked)
    assert got["same_ingredient_check"]["result"] == "비교하지 못함" and got["dur_checked"] is False


@pytest.mark.parametrize("dur_checked", [True, False])
async def test_compared_keeps_dur_result(dur_checked):
    got = await context(RX, dur_checked=dur_checked)
    assert got["same_ingredient_check"]["result"] == "겹치는 성분을 찾지 못함"
    assert got["dur_checked"] is dur_checked
