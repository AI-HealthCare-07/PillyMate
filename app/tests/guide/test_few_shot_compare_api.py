"""few-shot 비교 API(로컬 전용)의 안전장치와 두 가이드의 차이: 로컬이 아니면 404, 저장·상태 변경 없음,
few-shot 쪽만 시스템 프롬프트에 예시가 붙음, 옮긴 예시 문장을 알려 줌.

DB와 LLM 없이 PrescriptionService의 처방 읽기(_get)·저장소(repo)·Haiku 호출만 가짜로 바꾼다.
"""

from types import SimpleNamespace
from typing import Any

import pytest
from fastapi import HTTPException

from app.core import config
from app.core.config import Env
from app.models.prescriptions import PrescriptionStatus
from app.services import prescriptions as ps
from app.services.guide import llm_client
from app.services.guide.few_shot import HEADER, copied_sentences, load_examples

COPIED = "열이 날 때 열을 내려 주는 해열제예요."  # 예시 1의 약 설명 문장


class RecordingRepo:
    """부른 메서드 이름을 남긴다. get_medications만 값을 돌려주고, 나머지(create_guide 등)는 부르면 남기만 한다."""

    def __init__(self) -> None:
        self.called: list[str] = []

    def __getattr__(self, name: str) -> Any:
        async def method(*args: Any, **kwargs: Any) -> Any:
            self.called.append(name)
            return [] if name == "get_medications" else None

        return method


def _service(monkeypatch: pytest.MonkeyPatch, status: PrescriptionStatus) -> ps.PrescriptionService:
    svc = ps.PrescriptionService()
    svc.repo = RecordingRepo()  # type: ignore[assignment]
    svc.read: list[int] = []  # type: ignore[attr-defined]

    async def fake_get(prescription_id: int, guardian_id: int) -> Any:
        svc.read.append(prescription_id)  # type: ignore[attr-defined]
        return SimpleNamespace(id=prescription_id, child=None, status=status)

    monkeypatch.setattr(svc, "_get", fake_get)
    monkeypatch.setattr(ps, "guide_inputs", lambda child, p, meds: ({}, {}, [{"medication_id": 1}]))
    return svc


@pytest.mark.parametrize("env", [Env.DEV, Env.PROD])
async def test_not_local_is_404_before_reading_prescription(monkeypatch: pytest.MonkeyPatch, env: Env) -> None:
    svc = _service(monkeypatch, PrescriptionStatus.CONFIRMED)
    monkeypatch.setattr(config, "ENV", env)
    with pytest.raises(HTTPException) as exc:
        await svc.compare_few_shot(1, 2)
    assert exc.value.status_code == 404
    assert svc.read == [] and svc.repo.called == []  # type: ignore[attr-defined]


async def test_not_confirmed_is_409(monkeypatch: pytest.MonkeyPatch) -> None:
    svc = _service(monkeypatch, PrescriptionStatus.OCR_DONE)
    monkeypatch.setattr(config, "ENV", Env.LOCAL)
    with pytest.raises(HTTPException) as exc:
        await svc.compare_few_shot(1, 2)
    assert exc.value.status_code == 409


async def test_only_few_shot_gets_examples_and_nothing_is_saved(monkeypatch: pytest.MonkeyPatch) -> None:
    svc = _service(monkeypatch, PrescriptionStatus.GUIDE_DONE)
    monkeypatch.setattr(config, "ENV", Env.LOCAL)
    systems: dict[bool, str] = {}

    def fake_haiku(system: str, user: str) -> dict[str, Any]:
        has_examples = HEADER in system
        systems[has_examples] = system
        return {"summary": COPIED if has_examples else "직접 쓴 요약이에요."}

    def fake_generate(child: Any, prescription: Any, medications: Any, call_llm: Any) -> dict[str, Any]:
        answer = call_llm("규칙", "입력")
        return {"status": "ok", "summary": answer["summary"]}

    monkeypatch.setattr(llm_client, "call_haiku", fake_haiku)
    monkeypatch.setattr(ps, "generate_guide", fake_generate)
    out = await svc.compare_few_shot(1, 2)

    assert systems[False] == "규칙"  # 예시 없는 쪽은 서비스 프롬프트 그대로
    assert systems[True].startswith("규칙\n\n[좋은 답 예시]")
    assert out["base"]["guide"]["summary"] == "직접 쓴 요약이에요."
    assert out["base"]["copied_example_sentences"] == []
    assert out["few_shot"]["copied_example_sentences"] == [COPIED]
    assert out["examples"] == [ex["title"] for ex in load_examples()]
    # 저장소에서는 약 목록만 읽는다 (create_guide·update_prescription 등을 부르지 않음)
    assert svc.repo.called == ["get_medications"]  # type: ignore[attr-defined]


async def test_llm_failure_is_502_not_500(monkeypatch: pytest.MonkeyPatch) -> None:
    # ANTHROPIC_API_KEY가 없으면 call_haiku가 예외를 던진다. 두 번을 같이 부르는 task group이 ExceptionGroup으로 묶어 500이 났다.
    svc = _service(monkeypatch, PrescriptionStatus.CONFIRMED)
    monkeypatch.setattr(config, "ENV", Env.LOCAL)

    def fail_haiku(system: str, user: str) -> dict[str, Any]:
        raise RuntimeError("ANTHROPIC_API_KEY 없음")

    def fake_generate(child: Any, prescription: Any, medications: Any, call_llm: Any) -> dict[str, Any]:
        return call_llm("규칙", "입력")

    monkeypatch.setattr(llm_client, "call_haiku", fail_haiku)
    monkeypatch.setattr(ps, "generate_guide", fake_generate)
    with pytest.raises(HTTPException) as exc:
        await svc.compare_few_shot(1, 2)
    assert exc.value.status_code == 502
    assert exc.value.detail == ps.MSG_GUIDE_FAILED
    assert svc.repo.called == ["get_medications"]  # type: ignore[attr-defined]


def test_copied_sentences_ignore_spaces_and_keep_original_text() -> None:
    assert copied_sentences({"purpose": "열이 날 때  열을 내려 주는 해열제예요."}) == [COPIED]
    assert copied_sentences("이 약은 열을 내려요.") == []
