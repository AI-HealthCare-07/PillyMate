"""퍼지로 붙고 같은 제품인지 모르는 문서의 약: LLM 알레르기 이유 후처리를 가이드 생성 끝까지 돌린다 (2026-12-03 후속).

drop_unsupported_allergy_reasons의 성분 근거 판정이 실제로 쓰이는 경우는 이것 하나다.
이 약은 성분을 채우지 않아(fill_missing_ingredients의 guessed_ids) 코드 알레르기 규칙은 켜지지 않는다.
  - LLM이 알레르기를 짚으면: 참고자료 성분(ibuprofen)을 근거로 그 이유를 남긴다 (약사 확인 켜짐)
  - LLM이 놓치면: 코드 경고도 없다 (퍼지 문서 성분을 믿지 않음)
"""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

import pytest

from app.services.guide import service
from app.services.guide.drug_reference import Match

RX = {"prescription_id": 1, "prescription_date": "2026-12-03", "diagnosis_user_input": "감기"}
IBUPROFEN_REFERENCE = "[출처: 식약처 허가 사용상의 주의사항] 성분: ibuprofen 효능: 열을 내려요."
LLM_REASON = "이부프로펜 알레르기가 있어 먹여도 되는지 확인이 필요해요"
CODE_CAUTION_WORDS = "알레르기가 있다고 입력한 성분이 들어 있는 약이에요"


def _llm(needed: bool, reason: str | None) -> Callable[[str, str], str]:
    def call(_system: str, user: str) -> str:
        meds = json.loads(user)["medications"]
        return json.dumps(
            {
                "summary": "오늘 처방 약을 정리했어요.",
                "medications": [
                    {"medication_id": m["medication_id"], "purpose": "처방받은 약이에요.",
                     "how_to_give": ["처방대로 먹여요."], "cautions": [], "common_side_effects": [],
                     "pharmacist_check_needed": needed, "pharmacist_check_reason": reason}
                    for m in meds
                ],
                "home_care_picks": [],
            },
            ensure_ascii=False,
        )  # fmt: skip

    return call


@pytest.fixture
def fuzzy_unconfirmed_reference(monkeypatch: pytest.MonkeyPatch) -> None:
    """약 정보 찾기를 바꿔치기: 이름이 비슷해서(퍼지) 붙었고 같은 제품인지 확인되지 않은 이부프로펜 문서."""
    match = Match(1, "모르는해열시럽", "fuzzy", "ibu_doc", 0.9, same_product=False)
    monkeypatch.setattr(service, "build_references_with_report", lambda meds: ({1: IBUPROFEN_REFERENCE}, [match]))
    monkeypatch.setattr(service, "unreviewed_references", lambda meds, **_: {})


def _card(call_llm: Callable[[str, str], str]) -> dict[str, Any]:
    med = {"medication_id": 1, "name": "모르는해열시럽", "dose_per_time": 5, "unit": "mL", "daily_count": 3,
           "total_days": 5, "route": "ORAL", "dosage_form": "시럽", "usage": "1일 3회"}  # fmt: skip
    guide = service.generate_guide({"birth_date": "2021-10-01", "allergies": "이부프로펜"}, RX, [med], None, call_llm)
    return guide["medications"][0]


@pytest.mark.usefixtures("fuzzy_unconfirmed_reference")
def test_llm_allergy_reason_is_kept_by_reference_ingredient():
    card = _card(_llm(True, LLM_REASON))
    assert card["pharmacist_check"]["needed"] is True
    assert "이부프로펜 알레르기" in card["pharmacist_check"]["reason"]
    assert not any(CODE_CAUTION_WORDS in c for c in card["cautions"])  # 코드 규칙은 켜지지 않았다


@pytest.mark.usefixtures("fuzzy_unconfirmed_reference")
def test_no_code_warning_when_llm_misses_allergy():
    card = _card(_llm(False, None))
    assert "이부프로펜" not in (card["pharmacist_check"]["reason"] or "")
    assert not any(CODE_CAUTION_WORDS in c for c in card["cautions"])
