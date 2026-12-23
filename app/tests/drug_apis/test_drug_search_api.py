"""약 검색 API (S-04 약 카드에서 제품 고르기). 허가정보 파일 app/data/drug_permit.csv를 그대로 쓴다."""

from urllib.parse import urlencode

import pytest
from starlette import status
from tortoise.contrib.test import TestCase

from app.services.drug_search import MAX_LIMIT, search_drugs
from app.tests.auth_apis.helpers import get, post, verified_signup_payload


async def login(email: str = "drug@example.com") -> dict[str, str]:
    await post("/auth/signup", json=await verified_signup_payload(email=email))
    res = await post("/auth/login", json={"email": email, "password": "pilly1234!"})
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def search_path(**params: object) -> str:
    """한글 검색어를 주소에 넣을 수 있게 바꾼다. q='에이씰린' → /drugs/search?q=%EC%97%90..."""
    return f"/drugs/search?{urlencode(params)}"


@pytest.mark.parametrize(
    ("query", "name"),
    [
        ("듀오넥스", "듀오넥스건조시럽"),  # '듀오넥스건조시럽[(아목시실린.클라불란산칼륨(7:1)]'
        ("에이씰린", "에이씰린캡슐250밀리그램"),
        ("글루코반스", "글루코반스정500/2.5밀리그램"),  # 복합제 함량은 자르지 않는다 (500/5와 구별)
    ],
)
def test_candidate_name_stops_at_bracket(query: str, name: str) -> None:
    names = [candidate.name for candidate in search_drugs(query)]

    assert name in names
    assert not [n for n in names if "[" in n or "(" in n]


class TestDrugSearchApi(TestCase):
    async def test_search_by_brand_name(self) -> None:
        headers = await login()
        res = await get(search_path(q="에이씰린"), headers=headers)

        assert res.status_code == status.HTTP_200_OK
        body = res.json()
        assert [d["item_seq"] for d in body] == ["197500272", "197500274"]
        assert body[0] == {
            "item_seq": "197500272",
            "name": "에이씰린캡슐250밀리그램",
            "official_name": "에이씰린캡슐250밀리그램(아목시실린수화물)",
            "ingredient": "아목시실린",
        }

    async def test_search_by_ingredient(self) -> None:
        """상표가 목록에 없어도 성분 이름 일부로 같은 성분 제품을 찾는다."""
        headers = await login()
        res = await get(search_path(q="스멕타"), headers=headers)

        assert res.status_code == status.HTTP_200_OK
        assert res.json()
        assert {d["ingredient"] for d in res.json()} == {"디옥타헤드랄스멕타이트"}

    async def test_short_query_returns_empty(self) -> None:
        headers = await login()
        res = await get(search_path(q="아"), headers=headers)

        assert res.status_code == status.HTTP_200_OK
        assert res.json() == []

    async def test_limit_over_max_422(self) -> None:
        headers = await login()
        res = await get(search_path(q="세토펜", limit=MAX_LIMIT + 1), headers=headers)

        assert res.status_code == 422  # starlette 버전마다 상수 이름이 달라 숫자로 쓴다 (prescriptions.py와 같게)

    async def test_requires_login(self) -> None:
        res = await get(search_path(q="에이씰린"))

        assert res.status_code == status.HTTP_401_UNAUTHORIZED


def test_export_only_items_are_excluded() -> None:
    """수출용 품목은 국내 처방에 나오지 않아 후보에서 뺀다 (DB 없이 도는 테스트)."""
    names = [c.official_name for c in search_drugs("슈멕톤", MAX_LIMIT)]

    assert names == ["슈멕톤현탁액(디옥타헤드랄스멕타이트)(수출명:DOSMECTINE)"]
