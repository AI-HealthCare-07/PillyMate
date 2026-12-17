"""서비스 가이드가 GUIDE_FEW_SHOT_ENABLED면 좋은 답 예시를 붙이는지 (2026-12-17).

111건 평가 위반 0개 비율 86% → 95%로 서비스에 켰다. call_llm을 넘기는 곳(평가·비교 API·테스트)은 예시를 스스로 정한다.
"""

from __future__ import annotations

from typing import Any

import pytest

from app.core import config
from app.services.guide import service
from app.services.guide.few_shot import HEADER


def _recorder() -> tuple[list[str], Any]:
    seen: list[str] = []

    def haiku(system: str, user: str) -> dict[str, Any]:
        seen.append(system)
        return {}

    return seen, haiku


@pytest.mark.parametrize("enabled", [True, False])
def test_service_llm_adds_examples_only_when_enabled(monkeypatch: pytest.MonkeyPatch, enabled: bool) -> None:
    monkeypatch.setattr(config, "GUIDE_FEW_SHOT_ENABLED", enabled)
    seen, haiku = _recorder()
    service._service_llm(haiku)("규칙", "입력")
    assert seen[0].startswith("규칙")
    assert (HEADER in seen[0]) is enabled
    assert ("<예시 1:" in seen[0]) is enabled


def test_few_shot_is_on_by_default() -> None:
    assert type(config).model_fields["GUIDE_FEW_SHOT_ENABLED"].default is True


def test_examples_are_same_text_every_call(monkeypatch: pytest.MonkeyPatch) -> None:
    """요청마다 시스템 프롬프트 글자가 같아야 프롬프트 캐시가 맞는다."""
    monkeypatch.setattr(config, "GUIDE_FEW_SHOT_ENABLED", True)
    seen, haiku = _recorder()
    call = service._service_llm(haiku)
    call("규칙", "입력 1")
    call("규칙", "입력 2")
    assert seen[0] == seen[1]


def test_passed_call_llm_is_not_wrapped(monkeypatch: pytest.MonkeyPatch) -> None:
    """테스트·평가가 넘긴 call_llm에는 예시를 붙이지 않는다."""
    monkeypatch.setattr(config, "GUIDE_FEW_SHOT_ENABLED", True)
    seen: list[str] = []

    def fake(system: str, user: str) -> dict[str, Any]:
        seen.append(system)
        raise ValueError("테스트")

    child = {"birth_date": "2020-01-01", "weight_kg": 20.0, "allergies": ""}
    rx = {"prescription_id": 1, "prescription_date": "2026-12-01", "diagnosis_user_input": "감기", "symptom_notes": ""}
    med = {"medication_id": 1, "name": "테스트시럽", "dosage_form": "시럽", "route": "내복", "dose_per_time": 5.0,
           "unit": "mL", "daily_count": 3, "total_days": 3, "as_needed": False, "max_daily_count": None,
           "usage": "1일 3회"}  # fmt: skip
    service.generate_guide(child, rx, [med], references={1: "참조 정보 없음"}, call_llm=fake)
    assert seen and all(HEADER not in s for s in seen)
