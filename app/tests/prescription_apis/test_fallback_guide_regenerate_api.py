"""기본 가이드(LLM 실패 때 코드만으로 만든 가이드) 다시 만들기 — API 단위 시나리오."""

from __future__ import annotations

import asyncio
from typing import Any
from unittest.mock import patch

from httpx import ASGITransport, AsyncClient
from starlette import status

from app.main import app
from app.models.guides import Guide
from app.models.medications import Medication
from app.models.prescriptions import Prescription, PrescriptionStatus
from app.scripts.seed_prescription import confirm_body_example
from app.tests.prescription_apis.test_prescription_guide_apis import PrescriptionApiBase, offline_generate_guide

TARGET = "app.services.prescriptions.generate_guide"


def ok_generate_guide(*args: Any, **kwargs: Any) -> dict:
    """LLM이 회복된 상황: 코드 결과에 상태만 ok로 (화면 모양은 같다)."""
    g = offline_generate_guide(*args, **kwargs)
    g["status"] = "ok"
    g["summary"] = "LLM 가이드"
    return g


def must_not_call(*args: Any, **kwargs: Any) -> dict:
    raise AssertionError("정상 가이드가 있으면 LLM을 다시 부르면 안 돼요")


class TestFallbackGuideRegenerate(PrescriptionApiBase):
    async def _fallback_saved(self, client: AsyncClient):
        headers, p, meds = await self.prepare(client)
        base = f"/api/v1/prescriptions/{p.id}"
        await client.put(f"{base}/confirm", json=confirm_body_example(meds), headers=headers)
        with patch(TARGET, offline_generate_guide):  # LLM 실패(타임아웃·과부하) → 기본 가이드
            res = await client.post(f"{base}/guide", headers=headers)
        assert res.status_code == status.HTTP_201_CREATED, res.text
        assert res.json()["guide_content"]["status"] == "fallback"
        return headers, p, base

    async def test_regenerates_after_llm_recovers(self):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            headers, p, base = await self._fallback_saved(client)
            meds_before = list(await Medication.filter(prescription_id=p.id).order_by("id").values())
            gid = (await Guide.get(prescription_id=p.id)).id
            with patch(TARGET, ok_generate_guide):
                res = await client.post(f"{base}/guide", headers=headers)
            got = await client.get(f"{base}/guide", headers=headers)
        assert res.status_code == status.HTTP_201_CREATED, res.text
        assert res.json()["guide_content"]["status"] == "ok"
        assert got.json()["guide_content"]["status"] == "ok"
        assert await Guide.filter(prescription_id=p.id).count() == 1
        assert (await Guide.get(prescription_id=p.id)).id == gid  # 같은 가이드를 고쳐 쓴다
        assert (await Prescription.get(id=p.id)).status == PrescriptionStatus.GUIDE_DONE
        assert list(await Medication.filter(prescription_id=p.id).order_by("id").values()) == meds_before

    async def test_ok_guide_is_returned_without_llm(self):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            headers, p, base = await self._fallback_saved(client)
            with patch(TARGET, ok_generate_guide):
                await client.post(f"{base}/guide", headers=headers)
            with patch(TARGET, must_not_call):
                again = await client.post(f"{base}/guide", headers=headers)
        assert again.status_code == status.HTTP_200_OK
        assert again.json()["guide_content"]["status"] == "ok"

    async def test_llm_fails_again_keeps_previous_fallback(self):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            headers, p, base = await self._fallback_saved(client)
            before = (await Guide.get(prescription_id=p.id)).guide_content
            with patch(TARGET, offline_generate_guide):
                res = await client.post(f"{base}/guide", headers=headers)
        assert res.status_code == status.HTTP_200_OK
        assert res.json()["guide_content"]["status"] == "fallback"
        assert (await Guide.get(prescription_id=p.id)).guide_content == before

    async def test_unexpected_error_during_regeneration_returns_saved_fallback(self):
        def boom(*a: Any, **k: Any) -> dict:
            raise RuntimeError("예상 못 한 오류")

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            headers, p, base = await self._fallback_saved(client)
            with patch(TARGET, boom):
                res = await client.post(f"{base}/guide", headers=headers)
            got = await client.get(f"{base}/guide", headers=headers)
        assert res.status_code == status.HTTP_200_OK
        assert res.json()["guide_content"]["status"] == "fallback"
        assert got.json()["guide_content"]["status"] == "fallback"
        assert (await Prescription.get(id=p.id)).status == PrescriptionStatus.GUIDE_DONE

    async def test_unexpected_error_without_any_guide_is_still_502(self):
        def boom(*a: Any, **k: Any) -> dict:
            raise RuntimeError("예상 못 한 오류")

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            headers, p, meds = await self.prepare(client)
            base = f"/api/v1/prescriptions/{p.id}"
            await client.put(f"{base}/confirm", json=confirm_body_example(meds), headers=headers)
            with patch(TARGET, boom):
                res = await client.post(f"{base}/guide", headers=headers)
        assert res.status_code == status.HTTP_502_BAD_GATEWAY
        assert await Guide.filter(prescription_id=p.id).count() == 0
        assert (await Prescription.get(id=p.id)).status == PrescriptionStatus.CONFIRMED

    async def test_repeated_requests_keep_one_guide(self):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            headers, p, base = await self._fallback_saved(client)
            with patch(TARGET, ok_generate_guide):
                r = [await client.post(f"{base}/guide", headers=headers) for _ in range(3)]
            with patch(TARGET, must_not_call):
                after = await client.post(f"{base}/guide", headers=headers)
        assert [x.status_code for x in r] == [status.HTTP_201_CREATED, status.HTTP_200_OK, status.HTTP_200_OK]
        assert await Guide.filter(prescription_id=p.id).count() == 1
        assert after.status_code == status.HTTP_200_OK and after.json()["guide_content"]["status"] == "ok"


class TestOverlappingGuideRequests(PrescriptionApiBase):
    """LLM을 기다리는 동안 다른 요청이 먼저 저장한 경우 (#211 리뷰). generate_guide 안에서 저장해 순서를 정한다.

    TestCase는 모든 요청을 트랜잭션 하나(연결 하나)로 묶어 asyncio.gather로는 실제 동시 요청을 흉내 낼 수 없다.
    """

    async def _run(self, saved_before: str | None, saved_meanwhile: str, late: str):
        loop = asyncio.get_running_loop()

        def content(state: str, who: str) -> dict:
            return {"status": state, "summary": who}

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            headers, p, meds = await self.prepare(client)
            base = f"/api/v1/prescriptions/{p.id}"
            await client.put(f"{base}/confirm", json=confirm_body_example(meds), headers=headers)
            if saved_before:
                await Guide.create(prescription_id=p.id, guide_content=content(saved_before, "처음"))

            async def other_request_saves() -> None:
                if await Guide.filter(prescription_id=p.id).exists():
                    g = await Guide.get(prescription_id=p.id)
                    g.guide_content = content(saved_meanwhile, "먼저")
                    await g.save()
                else:
                    await Guide.create(prescription_id=p.id, guide_content=content(saved_meanwhile, "먼저"))

            def slow(*a: Any, **k: Any) -> dict:
                asyncio.run_coroutine_threadsafe(other_request_saves(), loop).result(timeout=10)
                if late == "error":
                    raise RuntimeError("예상 못 한 오류")
                return content(late, "늦음")

            with patch(TARGET, slow), patch("app.services.prescriptions.to_view", lambda g: g):
                res = await client.post(f"{base}/guide", headers=headers)
        assert await Guide.filter(prescription_id=p.id).count() == 1
        return res, (await Guide.get(prescription_id=p.id)).guide_content

    async def test_late_ok_guide_replaces_fallback_saved_first(self):
        res, saved = await self._run(None, "fallback", "ok")
        assert saved["summary"] == "늦음"
        assert res.status_code == status.HTTP_201_CREATED and res.json()["guide_content"]["summary"] == "늦음"

    async def test_late_fallback_returns_ok_guide_saved_first(self):
        for before in (None, "fallback"):
            res, saved = await self._run(before, "ok", "fallback")
            assert saved["summary"] == "먼저"
            assert res.status_code == status.HTTP_200_OK and res.json()["guide_content"]["summary"] == "먼저"

    async def test_late_ok_guide_does_not_overwrite_ok_guide(self):
        for before in (None, "fallback"):
            res, saved = await self._run(before, "ok", "ok")
            assert saved["summary"] == "먼저"
            assert res.status_code == status.HTTP_200_OK and res.json()["guide_content"]["summary"] == "먼저"

    async def test_late_error_returns_ok_guide_saved_first(self):
        res, saved = await self._run("fallback", "ok", "error")
        assert saved["summary"] == "먼저"
        assert res.status_code == status.HTTP_200_OK and res.json()["guide_content"]["summary"] == "먼저"
