"""약효 딱지가 확정(7번)·상세(6번)·돌보미 화면에서 같은 순서로 찾은 같은 값인지 (테스트용 MySQL DB에서 돈다).

예전에는 확정 응답과 돌보미 화면이 내부 CSV만 보고, 상세(홈)는 CSV에 없는 약을 식약처 API까지 찾아서
같은 약의 딱지가 화면마다 달랐다. 찾는 순서 자체는 app/tests/drug_efficacy/test_query_efficacy_csv_first.py.
"""

from unittest.mock import AsyncMock, patch

from httpx import ASGITransport, AsyncClient
from starlette import status

from app.main import app
from app.scripts.seed_prescription import confirm_body_example
from app.services.drug_efficacy import Efficacy
from app.tests.auth_apis.helpers import BASE_URL
from app.tests.prescription_apis.test_prescription_guide_apis import PrescriptionApiBase
from app.tests.temporary_share_apis.test_temporary_share_api import PUBLIC, authenticate, create_link, prepare

QUERY = "app.services.prescription_query"
FROM_API = Efficacy(label="해열진통제", atc_code="N02BE01", source="mfds_atc")
FROM_API_JSON = {"label": "해열진통제", "atc_code": "N02BE01", "source": "mfds_atc"}


def api_finds_all() -> AsyncMock:
    """식약처 API가 받은 약을 모두 찾았다고 답한다."""
    return AsyncMock(side_effect=lambda meds: {m.id: FROM_API for m in meds})


class TestEfficacySameSourceApi(PrescriptionApiBase):
    async def test_confirm_response_matches_detail_for_api_only_drug(self) -> None:
        # 내부 CSV에 없는 약(efficacy_of → None)도 확정 응답이 상세와 같은 식약처 API 값을 준다
        with (
            patch(f"{QUERY}.efficacy_of", return_value=None),
            patch(f"{QUERY}.efficacy_for_medications", api_finds_all()),
        ):
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                headers, p, meds = await self.prepare(client, "efficacy-confirm@example.com")
                confirmed = await client.put(
                    f"/api/v1/prescriptions/{p.id}/confirm", json=confirm_body_example(meds), headers=headers
                )
                detail = await client.get(f"/api/v1/prescriptions/{p.id}", headers=headers)

        assert confirmed.status_code == status.HTTP_200_OK, confirmed.text
        assert detail.status_code == status.HTTP_200_OK, detail.text
        confirm_badges = {m["medication_id"]: m["efficacy"] for m in confirmed.json()["medications"]}
        detail_badges = {m["medication_id"]: m["efficacy"] for m in detail.json()["medications"]}
        assert confirm_badges == detail_badges
        assert set(map(str, confirm_badges.values())) == {str(FROM_API_JSON)}

    async def test_share_screen_uses_same_lookup(self) -> None:
        # 돌보미 화면도 내부 CSV에 없는 약을 식약처 API로 찾는다 ('테스트 약'은 CSV에 없음)
        headers, path, payload, _, _, _ = await prepare()
        link = await create_link(headers, path, payload)
        with patch(f"{QUERY}.efficacy_for_medications", api_finds_all()) as api:
            async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE_URL) as client:
                assert (await authenticate(client, link)).status_code == status.HTTP_200_OK
                response = await client.get(f"{PUBLIC}/detail", params={"share_id": link["share_id"]})

        assert response.status_code == status.HTTP_200_OK, response.text
        assert [item["efficacy"] for item in response.json()["items"]] == [FROM_API_JSON]
        api.assert_awaited_once()
