"""집에서 쓰는 약의 주의점: 공식 자료 문장만, 횟수·간격 없이, 제형에 맞게."""

import csv

import pytest
from starlette import status
from tortoise.contrib.test import TestCase

from app.services.guide.generator import load
from app.services.guide.rx_tips import nums
from app.services.home_medication_tips import LIQUID_WORDS, _route, home_medication_tips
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
    # 문장마다 그 문장의 출처를 보여 준다: 의사가 번갈아 먹이라고 한 경우는 식약처 안내 (#253 리뷰)
    rx = next(t for t in found.tips if "의사가 해열제를 번갈아 먹이라고 했으면" in t.text)
    assert "식품의약품안전처" in (rx.source_title or "")
    assert "마음대로 다른 해열제를 번갈아 먹이지 마세요" in joined and "계량컵" in joined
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


@pytest.mark.parametrize("name", ["풀미코트레스퓰분무용현탁액", "벤토린네뷸", "박스터세보플루란흡입액"])
def test_inhaled_medicine_gets_no_liquid_tips(name: str):
    """'현탁액'이어도 들이마시는 약이면 계량컵·시럽 문장이 나가지 않는다 (#241 리뷰)."""
    assert _route(name) == "inhaled" and not any("계량컵" in t or "시럽" in t for t in texts(name))


def test_oral_gel_products_keep_oral_tips():
    """이름에 '겔'이 든 먹는 약을 바르는 약으로 보지 않는다 (#241 리뷰)."""
    advil = home_medication_tips("애드빌리퀴겔연질캡슐", None, AGE_5)
    assert advil.has_ingredient_tips and any("해열제" in t.text for t in advil.tips)
    for name in ("알마겔현탁액", "포타겔현탁액"):
        assert any("계량컵" in t for t in texts(name)), name


def test_no_permitted_skin_liquid_gets_drinking_tips():
    """피부·두피에 쓰는 허가 품목(ATC D)은 이름이 '현탁액'이어도 계량컵·시럽 문장이 나가지 않는다 (#241 검수)."""
    with open("app/data/drug_permit.csv", encoding="utf-8-sig") as f:
        rows = [
            (r["ITEM_NAME"], r["ITEM_SEQ"])
            for r in csv.DictReader(f)
            if r["ATC_CODE"].startswith("D") and any(w in r["ITEM_NAME"].split("(")[0] for w in LIQUID_WORDS)
        ]
    assert rows  # 락티손에이취씨현탁액, 진크피현탁액, 아치온현탁액
    for name, seq in [*rows, ("락티손에이취씨현탁액", None)]:
        found = texts(name, seq)
        assert not any("계량컵" in t or "시럽" in t or "먹이" in t for t in found), (name, found)


@pytest.mark.parametrize(
    ("name", "route"),
    [
        ("겔포스더블액션정", "oral"),
        ("애드빌리퀴겔연질캡슐", "oral"),
        ("콜대원키즈펜시럽", "oral"),
        ("스피리바흡입용캡슐", "inhaled"),
        ("나조넥스나잘스프레이", "other"),
        ("나리스타점비액", "other"),
        ("한국노바티스시프로바이점이현탁액", "other"),
        ("엘라좁점안현탁액", "eye"),
        ("비판텐연고", "skin"),
        ("경남피록시캄겔", "skin"),
    ],
)
def test_route_by_product_name(name: str, route: str):
    assert _route(name) == route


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
