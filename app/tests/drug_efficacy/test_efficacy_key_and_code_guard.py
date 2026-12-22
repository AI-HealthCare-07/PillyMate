"""식약처 약효 조회의 인증키 처리와, 보험코드를 검증 없이 직접 읽는 코드가 새로 생기지 않는지 지키는 테스트.

- .env에 Encoding 키('%2B…')를 넣어도 한 번만 인코딩되어 요청된다(두 번 인코딩되면 403).
- 실패 로그에 요청 주소(serviceKey 포함)를 남기지 않는다.
- 약 정보·약효 조회는 ocr_snapshot.insurance_code_for_lookup()으로 검증한 보험코드만 쓴다.
  medication.insurance_code(DB 원래 OCR 값)를 직접 읽는 곳은 API 응답 두 곳뿐이어야 한다(팀 협의 전까지 응답 구조 유지).
"""

import asyncio
import re
from pathlib import Path
from unittest.mock import patch

import httpx
import pytest

from app.services import drug_efficacy

ENCODED_KEY = "abc%2Bdef%2F%3D%3D"  # Encoding 키 모양 (가짜)
DECODED_KEY = "abc+def/=="


# asyncio.run()은 테스트 전체가 함께 쓰는 이벤트 루프를 닫아 뒤 테스트(DB API)를 깨뜨려서, async 테스트로 쓴다(asyncio_mode=auto).
async def test_encoded_key_is_sent_decoded_once():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["key"] = request.url.params.get("serviceKey")
        return httpx.Response(200, json={"body": {"items": []}})

    with (
        patch.object(drug_efficacy.config, "MFDS_API_KEY", ENCODED_KEY),
        patch.object(drug_efficacy.config, "MFDS_PERMIT_URL", "https://example.test/svc"),
    ):
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            assert await drug_efficacy._fetch_items(client, "맥시부펜시럽", asyncio.Semaphore(1)) == []
    assert seen["key"] == DECODED_KEY  # 서버가 받는 값 = 원래 키 (두 번 인코딩되지 않음)


async def test_failure_log_does_not_contain_key_or_url():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(403, text="Forbidden")

    drug_efficacy._cache.clear()
    with (
        patch.object(drug_efficacy.config, "MFDS_API_KEY", ENCODED_KEY),
        patch.object(drug_efficacy.config, "MFDS_PERMIT_URL", "https://example.test/svc"),
        patch.object(drug_efficacy.logger, "warning") as warning,
    ):
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            assert await drug_efficacy.find_efficacy(client, asyncio.Semaphore(1), "키노출확인시럽", None) is None
    text = warning.call_args.args[0] % warning.call_args.args[1:]
    assert text.endswith("HTTP 403")
    assert "serviceKey" not in text and "abc" not in text and "example.test" not in text


@pytest.mark.parametrize(
    "body",
    [
        {"body": "SERVICE ERROR"},
        {"header": {"resultCode": "99"}},
        {"body": {"items": "없음"}},
        {"body": {"items": {"item": "없음"}}},
        ["목록"],
    ],
)
async def test_odd_200_response_is_not_found_not_error(body):
    """200인데 모양이 다른 응답은 '못 찾음'으로 끝나고 오류를 내지 않는다 (#219 리뷰: AttributeError로 확정이 500)."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=body)

    drug_efficacy._cache.clear()
    with (
        patch.object(drug_efficacy.config, "MFDS_API_KEY", ENCODED_KEY),
        patch.object(drug_efficacy.config, "MFDS_PERMIT_URL", "https://example.test/svc"),
    ):
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            assert await drug_efficacy.find_efficacy(client, asyncio.Semaphore(1), "모양다른응답시럽", None) is None


def test_single_item_dict_is_still_read():
    item = {"ITEM_NAME": "한알"}
    assert drug_efficacy._items_of({"body": {"items": {"item": item}}}) == [item]
    assert drug_efficacy._items_of({"body": {"items": [item]}}) == [item]


def test_insurance_code_is_read_directly_only_in_api_responses():
    """새 기능이 medication.insurance_code를 그대로 쓰면 이름과 다른 제품을 가리키는 코드를 쓸 수 있다.
    약 정보·약효 조회에는 insurance_code_for_lookup()을 쓰고, 직접 읽는 곳이 늘면 이 테스트가 알려 준다."""
    services = Path(drug_efficacy.__file__).resolve().parent
    allowed = {
        ("prescription_query.py", "insurance_code=medication.insurance_code,"),  # 6번·5번 응답 (DB 원래 값)
        ("prescriptions.py", "insurance_code=m.insurance_code,"),  # 7번 확정 응답 (DB 원래 값)
    }
    found = set()
    for path in services.rglob("*.py"):
        for line in path.read_text(encoding="utf-8").splitlines():
            if re.search(r"\b\w+\.insurance_code\b", line) and not line.lstrip().startswith("#"):
                found.add((path.name, line.strip()))
    assert found == allowed
