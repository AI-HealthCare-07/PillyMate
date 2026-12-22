"""기본 가이드(LLM 실패 때 코드만으로 만든 가이드)가 저장된 처방은 다시 만들 수 있다 (DB 없이, 저장소를 가짜로 바꿔 시험)."""

from __future__ import annotations

import contextlib
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

import pytest

from app.models.prescriptions import PrescriptionStatus
from app.services import prescriptions as ps


class FakeRepo:
    def __init__(self, guide: Any = None) -> None:
        self.guide = guide
        self.prescription: Any = None  # _service가 채운다 (저장 직전 병명 비교용 잠금 읽기)
        self.created = 0
        self.updated = 0

    async def get_guide(self, pid: int) -> Any:
        return self.guide

    async def get_guide_for_update(self, pid: int) -> Any:
        return self.guide

    async def lock_prescription(self, pid: int) -> Any:
        return self.prescription

    async def get_medications(self, pid: int) -> list:
        return []

    async def create_guide(self, pid: int, content: dict) -> Any:
        self.created += 1
        self.guide = SimpleNamespace(guide_content=content)
        return self.guide

    async def update_guide_content(self, guide: Any, content: dict) -> Any:
        self.updated += 1
        guide.guide_content = content
        return guide

    async def update_prescription(self, p: Any, values: dict) -> None:
        p.status = values["status"]


def _service(repo: FakeRepo, status: PrescriptionStatus) -> tuple[ps.PrescriptionService, Any]:
    svc = ps.PrescriptionService.__new__(ps.PrescriptionService)
    svc.repo = repo
    p = SimpleNamespace(
        id=1, status=status, child=None, diagnosis_user_input="감기", diagnosis_codes_checked=False, symptoms=None
    )
    repo.prescription = p

    async def _get(pid: int, gid: int) -> Any:
        return p

    svc._get = _get  # type: ignore[method-assign]
    return svc, p


@contextlib.asynccontextmanager
async def _no_tx():
    yield


async def _run(svc: ps.PrescriptionService, result: dict) -> tuple[Any, bool]:
    async def _noop(*a: Any, **k: Any) -> None:
        return None

    with (
        patch.object(ps, "generate_guide", lambda *a, **k: result),
        patch.object(ps, "to_view", lambda g: dict(g)),
        patch.object(ps, "guide_response", lambda g: g.guide_content),
        patch.object(ps, "guide_inputs", lambda *a: ({}, {}, [])),
        patch.object(ps, "discard_prescription_image", _noop),
        patch.object(ps, "in_transaction", _no_tx),
    ):
        return await svc.create_guide(1, 1)


OK = {"status": "ok", "summary": "LLM 가이드"}
FALLBACK = {"status": "fallback", "summary": "기본 가이드"}


async def test_first_failure_still_saves_fallback_guide() -> None:
    repo = FakeRepo()
    svc, p = _service(repo, PrescriptionStatus.CONFIRMED)
    content, created = await _run(svc, FALLBACK)
    assert created and content["status"] == "fallback" and repo.created == 1
    assert p.status == PrescriptionStatus.GUIDE_DONE


async def test_fallback_guide_is_regenerated_when_llm_works_again() -> None:
    repo = FakeRepo(SimpleNamespace(guide_content=dict(FALLBACK)))
    svc, _ = _service(repo, PrescriptionStatus.GUIDE_DONE)
    content, created = await _run(svc, OK)
    assert created and content["status"] == "ok" and repo.updated == 1 and repo.created == 0


async def test_fallback_again_keeps_previous_guide() -> None:
    repo = FakeRepo(SimpleNamespace(guide_content=dict(FALLBACK)))
    svc, _ = _service(repo, PrescriptionStatus.GUIDE_DONE)
    content, created = await _run(svc, FALLBACK)
    assert not created and content["summary"] == "기본 가이드" and repo.updated == 0


async def test_ok_guide_is_not_regenerated() -> None:
    repo = FakeRepo(SimpleNamespace(guide_content=dict(OK)))
    svc, _ = _service(repo, PrescriptionStatus.GUIDE_DONE)
    with (
        patch.object(ps, "guide_response", lambda g: g.guide_content),
        patch.object(ps, "generate_guide", side_effect=AssertionError("LLM을 다시 부르면 안 돼요")),
    ):
        content, created = await svc.create_guide(1, 1)
    assert not created and content["status"] == "ok"


async def test_unconfirmed_without_guide_is_still_409() -> None:
    from fastapi import HTTPException

    svc, _ = _service(FakeRepo(), PrescriptionStatus.OCR_DONE)
    with pytest.raises(HTTPException) as e:
        await _run(svc, OK)
    assert e.value.status_code == 409
