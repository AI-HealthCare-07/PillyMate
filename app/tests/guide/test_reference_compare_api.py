"""가이드 비교 API(로컬 전용)의 안전장치: 로컬이 아니면 404, 가이드 저장·상태 변경 없음, 검색 준비가 안 되면 503 (#175 리뷰).

DB 없이 PrescriptionService의 처방 읽기(_get)와 저장소(repo)만 가짜로 바꾼다.
"""

from types import SimpleNamespace
from typing import Any

import pytest
from fastapi import HTTPException

from app.core import config
from app.core.config import Env
from app.models.prescriptions import PrescriptionStatus
from app.services import prescriptions as ps
from app.services.guide import reference_compare as rc

MID = 7


class RecordingRepo:
    """부른 메서드 이름을 남긴다. get_medications만 값을 돌려주고, 나머지(create_guide 등)는 부르면 남기만 한다."""

    def __init__(self) -> None:
        self.called: list[str] = []

    def __getattr__(self, name: str) -> Any:
        async def method(*args: Any, **kwargs: Any) -> Any:
            self.called.append(name)
            return [] if name == "get_medications" else None

        return method


@pytest.fixture
def service(monkeypatch: pytest.MonkeyPatch) -> ps.PrescriptionService:
    svc = ps.PrescriptionService()
    svc.repo = RecordingRepo()  # type: ignore[assignment]
    svc.read: list[int] = []  # type: ignore[attr-defined]

    async def fake_get(prescription_id: int, guardian_id: int) -> Any:
        svc.read.append(prescription_id)  # type: ignore[attr-defined]
        return SimpleNamespace(id=prescription_id, child=None, status=PrescriptionStatus.CONFIRMED)

    monkeypatch.setattr(svc, "_get", fake_get)
    monkeypatch.setattr(ps, "guide_inputs", lambda child, p, meds: ({}, {}, [{"medication_id": MID}]))
    return svc


async def _call(svc: ps.PrescriptionService, api: str) -> Any:
    if api == "refs":
        return await svc.compare_guide_references(1, 2, MID, "질문")
    return await svc.compare_guides(1, 2, MID, "질문")


@pytest.mark.parametrize("env", [Env.DEV, Env.PROD])
@pytest.mark.parametrize("api", ["refs", "full"])
async def test_not_local_is_404_before_reading_prescription(
    service: ps.PrescriptionService, monkeypatch: pytest.MonkeyPatch, env: Env, api: str
) -> None:
    monkeypatch.setattr(config, "ENV", env)
    with pytest.raises(HTTPException) as exc:
        await _call(service, api)
    assert exc.value.status_code == 404
    assert service.read == [] and service.repo.called == []  # type: ignore[attr-defined]


async def test_full_does_not_save_guide_or_change_status(
    service: ps.PrescriptionService, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(config, "ENV", Env.LOCAL)
    refs = {
        "item_seq": "1",
        "embedding_model": "e5",
        "mode": "vector",
        "search_ms": 0.0,
        "selected": [],
        "rules_refs": {MID: "규칙"},
        "vector_refs": {MID: "벡터"},
    }
    monkeypatch.setattr(ps, "build_compare_refs", lambda *a, **k: refs)
    monkeypatch.setattr(ps, "generate_guide", lambda *a, **k: {"guide": "만든 가이드"})
    out = await service.compare_guides(1, 2, MID, "질문")
    assert out["rules"]["reference"] == "규칙" and out["vector"]["reference"] == "벡터"
    # 저장소에서는 약 목록만 읽는다 (create_guide·update_prescription 등을 부르지 않음)
    assert service.repo.called == ["get_medications"]  # type: ignore[attr-defined]


@pytest.mark.parametrize("api", ["refs", "full"])
async def test_search_not_ready_is_503(
    service: ps.PrescriptionService, monkeypatch: pytest.MonkeyPatch, api: str
) -> None:
    monkeypatch.setattr(config, "ENV", Env.LOCAL)

    def not_ready(*args: Any, **kwargs: Any) -> Any:
        raise rc.SearchUnavailableError(rc.SETUP_HINT)

    monkeypatch.setattr(ps, "compare_reference", not_ready)
    monkeypatch.setattr(ps, "build_compare_refs", not_ready)
    with pytest.raises(HTTPException) as exc:
        await _call(service, api)
    assert exc.value.status_code == 503
    assert "uv sync --group rag" in exc.value.detail


def test_store_setup_errors_become_search_unavailable(monkeypatch: pytest.MonkeyPatch) -> None:
    """rag 그룹이 없거나(ImportError) OpenAI 키가 없으면(RuntimeError) 500, e5 모델을 못 받으면(ValueError) 422 대신 안내로 바꾼다."""

    def no_fastembed(name: str) -> Any:
        raise ModuleNotFoundError("No module named 'fastembed'")

    def no_key(name: str) -> Any:
        raise RuntimeError("OPENAI_API_KEY가 비어 있어요")

    def no_download(name: str) -> Any:
        raise ValueError("Could not load model intfloat/multilingual-e5-small from any source.")

    monkeypatch.setattr(config, "CHAT_OPENAI_QUESTIONS_CONSENTED", True)
    for fail, model in ((no_fastembed, "e5"), (no_key, "openai"), (no_download, "e5")):
        monkeypatch.setattr(rc, "make_embedder", fail)
        rc.comparison_store.cache_clear()
        with pytest.raises(rc.SearchUnavailableError, match="uv sync --group rag"):
            rc.comparison_store(model)
    rc.comparison_store.cache_clear()


def test_openai_without_consent_sends_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    """챗봇 get_store()처럼 동의 설정이 false면 OpenAI 임베딩을 열지 않는다 (질문 글을 보내지 않음)."""
    opened: list[str] = []
    monkeypatch.setattr(config, "CHAT_OPENAI_QUESTIONS_CONSENTED", False)
    monkeypatch.setattr(rc, "make_embedder", lambda name: opened.append(name) or name)
    monkeypatch.setattr(rc, "open_store", lambda embedder, path: embedder)
    rc.comparison_store.cache_clear()
    with pytest.raises(rc.SearchUnavailableError, match="CHAT_OPENAI_QUESTIONS_CONSENTED"):
        rc.comparison_store("openai")
    assert opened == []
    assert rc.comparison_store("e5") == "intfloat/multilingual-e5-small"  # 로컬 모델은 그대로
    rc.comparison_store.cache_clear()
