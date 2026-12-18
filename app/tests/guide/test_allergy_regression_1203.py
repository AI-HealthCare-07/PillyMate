"""2026-12-03 점검: 같은 성분 알레르기 경고가 빠지거나 후처리에 지워지던 문제.

점검 표를 실제 약 정보 파일(references_and_guessed_ids)로 가이드 생성 끝까지 돌려 고정한다.
LLM이 알레르기를 놓칠 때(quiet)와 짚을 때(names_allergy) 둘 다 본다. 표의 기대값은 바꾸지 않는다.
"""

from __future__ import annotations

import json
from collections.abc import Callable

import pytest

from app.services.guide import service

RX = {"prescription_id": 1, "prescription_date": "2026-12-03", "diagnosis_user_input": "감기"}


def _llm(needed: bool, reason: str | None) -> Callable[[str, str], str]:
    def call(_s: str, user: str) -> str:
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


quiet = _llm(False, None)


def names_allergy(allergy: str) -> Callable[[str, str], str]:
    return _llm(True, f"{allergy} 알레르기가 있어 먹여도 되는지 확인이 필요해요")


def _med(drug: str, route: str = "ORAL", dosage_form: str = "시럽") -> dict:
    return {"medication_id": 1, "name": drug, "name_on_prescription": drug, "dose_per_time": 5, "unit": "mL",
            "daily_count": 3, "total_days": 5, "route": route, "dosage_form": dosage_form, "usage": "1일 3회"}  # fmt: skip


def _card(allergy: str, med: dict, call_llm: Callable[[str, str], str]) -> dict:
    # references를 넘기지 않아 운영과 같은 길(references_and_guessed_ids → 성분 채우기)로 약 정보를 찾는다
    guide = service.generate_guide({"birth_date": "2021-10-01", "allergies": allergy}, RX, [med], None, call_llm)
    return guide["medications"][0]


def _warns(allergy: str, card: dict) -> bool:
    check = card["pharmacist_check"]
    return bool(check["needed"] and allergy in (check["reason"] or ""))


@pytest.fixture(autouse=True)
def _no_mfds_api(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(service, "unreviewed_references", lambda meds, **_: {})


@pytest.mark.parametrize(
    "allergy, drug, quiet_warns, named_warns",
    [
        ("이부프로펜", "부루펜시럽", True, True),
        ("부루펜", "부루펜시럽", True, True),
        ("타이레놀", "챔프시럽", True, True),
        ("아세트아미노펜", "세토펜현탁액", True, True),
        ("세파클러", "세파클러건조시럽", True, True),
        ("페니실린", "아모크라듀오시럽", True, True),
        ("아목시실린", "아모크라듀오시럽", True, True),
        ("페니실린", "오구멘틴시럽", True, True),  # 그대로
        # 12-03에는 범위 밖(False). 검수 문서에 허가 '신중히 투여할 것' 1)을 옮긴 '페니실린 알레르기나 … 꼭 알려요'가 있어
        # 그 문장으로 주의를 건다 (계열 짝 규칙이 아님, 2026-12-17 소아 6차 S4)
        ("페니실린", "세파클러건조시럽", True, True),
        ("페니실린", "세프디어세립", True, True),  # 애니세프세립 검수 문서에 같은 신중 투여 문장을 더함 (12-17)
        ("우유", "세토펜현탁액", False, False),  # 그대로
    ],
)
def test_allergy_check_table_1203(allergy: str, drug: str, quiet_warns: bool, named_warns: bool) -> None:
    med = _med(drug)
    assert _warns(allergy, _card(allergy, med, quiet)) is quiet_warns
    assert _warns(allergy, _card(allergy, med, names_allergy(allergy))) is named_warns


def test_eye_drop_allergy_caution_says_use() -> None:
    card = _card("토브라마이신", _med("토브렉스점안액", route="EXTERNAL", dosage_form="점안액"), quiet)
    assert "쓰기 전에" in card["cautions"][0]
    assert "먹이기" not in card["cautions"][0]


def test_salt_form_reference_fills_ingredient_for_allergy() -> None:
    """씨잘시럽은 성분 표에 없고 약 정보 성분이 'levocetirizine hydrochloride'라 전에는 성분이 비었다 (리뷰 2026-12-03)."""
    assert _warns("레보세티리진", _card("레보세티리진", _med("씨잘시럽"), quiet))
    assert not _warns("세티리진", _card("세티리진", _med("씨잘시럽"), quiet))  # 계열 짝은 아직 없음
