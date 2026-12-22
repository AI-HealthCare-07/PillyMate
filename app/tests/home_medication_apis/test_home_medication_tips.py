"""집에서 쓰는 약의 주의점: 공식 자료 문장만, 횟수·간격 없이, 제형에 맞게."""

import pytest
from starlette import status
from tortoise.contrib.test import TestCase

from app.services.guide.generator import load
from app.services.guide.rx_tips import nums
from app.services.home_medication_tips import home_medication_tips
from app.tests.home_medication_apis.test_home_medication_api import login, make_child, make_ready_child, path, send

COLDAEWON, BEPANTHEN = "201702784", "200510975"
AGE_5 = 60


def texts(name: str, seq: str | None = None, age: int | None = AGE_5) -> list[str]:
    return [t.text for t in home_medication_tips(name, seq, age).tips]


def test_fever_medicine_gets_class_and_liquid_tips_without_counts():
    found = home_medication_tips("콜대원키즈펜시럽(아세트아미노펜)", COLDAEWON, AGE_5)
    joined = " ".join(t.text for t in found.tips)
    assert found.ingredients == ["아세트아미노펜"] and found.has_ingredient_tips
    assert "처방받은 약에 해열제 성분이 들어 있는지" in joined
    assert "번갈아 먹이는 방법은 일반적으로 권하지 않아요" in joined and "계량컵" in joined
    assert "하루 5회" not in joined and not nums(joined)
    assert all(t.source_title and (t.source_url or "").startswith("https://") for t in found.tips)


def test_bepanthen_uses_its_own_permit_sentences_only():
    found = home_medication_tips("비판텐연고(덱스판테놀)", BEPANTHEN, AGE_5)
    assert found.has_ingredient_tips and len(found.tips) == 3
    assert all(BEPANTHEN in t.source_title for t in found.tips)
    assert not any("먹이" in t.text or "1일" in t.text for t in found.tips)


@pytest.mark.parametrize("name", ["비사진나잘스프레이(덱스판테놀)", "판덱스정(덱스판테놀)", "아무도모르는영양제"])
def test_other_products_fall_back_to_the_leaflet(name: str):
    found = home_medication_tips(name, None, AGE_5)
    assert found.tips == [] and not found.has_ingredient_tips


def test_sentences_only_for_prescriptions_are_left_out():
    data = load("DATA-REF-007_med_tips.json")
    all_items = [i for items in data["classes"].values() for i in items]
    finish = next(i["text"] for i in all_items if i["id"] == "abx.finish")
    got = texts("클래리시드건조시럽125mg/5mL(클래리트로마이신)")
    assert finish not in got
    unreviewed = {i["text"] for i in all_items if i["needs_review"]}
    assert not unreviewed & set(got)


def test_teen_reads_in_own_tone():
    got = texts("콜대원키즈펜시럽(아세트아미노펜)", COLDAEWON, 15 * 12)
    assert got and not any("먹이" in t for t in got)


class TestHomeMedicationTipsApi(TestCase):
    async def test_tips_for_active_medicines_only_and_owner_only(self) -> None:
        owner = await login("home-tips@example.com")
        child_id = await make_ready_child(owner)
        for body in (
            {"name": "콜대원키즈펜시럽", "item_seq": COLDAEWON},
            {"name": "아무도모르는영양제"},
            {"name": "비판텐연고", "item_seq": BEPANTHEN, "started_on": "2026-01-01"},
        ):
            added = await send("POST", path(child_id), json=body, headers=owner)
            assert added.status_code == status.HTTP_201_CREATED, added.text
        ended = await send(
            "PATCH",
            f"{path(child_id)}/{added.json()['home_medication_id']}",
            json={"ended_on": "2026-01-05"},
            headers=owner,
        )
        assert ended.status_code == status.HTTP_200_OK, ended.text

        res = await send("GET", f"{path(child_id)}/tips", headers=owner)
        assert res.status_code == status.HTTP_200_OK, res.text
        first, second = res.json()
        assert first["name"] == "콜대원키즈펜시럽" and first["has_ingredient_tips"] and first["tips"][0]["source_url"]
        assert second["tips"] == [] and second["has_ingredient_tips"] is False

        other = await login("home-tips-other@example.com")
        await make_child(other)
        assert (await send("GET", f"{path(child_id)}/tips", headers=other)).status_code == status.HTTP_404_NOT_FOUND
