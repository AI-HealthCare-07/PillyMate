"""병마다 따로 붙는 위험 신호 (DATA-REF-008).

공통 위험 신호(소아 발열 대처법)만으로는 폐렴·크룹·중이염·장염 아이에게 같은 문장만 보였다.
이 모듈은 병명·질병분류기호로 병을 찾아 그 병의 위험 신호를 돌려준다. generator.assemble이 공통 문장 뒤에 붙인다.

- 생활 안내 템플릿(disease_group)과 따로 찾는다. 그래서 템플릿이 없는 폐렴·크룹·세기관지염도 위험 신호를 받고,
  '중이염, 장염'처럼 병이 둘이면 두 병의 위험 신호를 모두 받는다 (생활 안내는 지금처럼 첫 질환군 하나).
- 문장은 템플릿 그대로 복사한다. LLM은 위험 신호를 쓰지도 고치지도 않는다 (NFR-SAFE-001·002).
- 약 이름으로 병을 추측하지 않는다 (NFR-SAFE-002). 보호자 입력 병명과 처방전 질병분류기호만 본다.
"""

from __future__ import annotations

import json
from functools import cache
from pathlib import Path
from typing import Any

from app.services.guide.disease_lookalike_words import drop_other_disease_words
from app.services.guide.kdca_home_care import affirmed_fragments
from app.services.kcd_master import normalize_code

TEMPLATE_PATH = (
    Path(__file__).resolve().parents[2]
    / "resources"
    / "guide"
    / "templates"
    / "DATA-REF-008_disease_warning_signs.json"
)
KINDS = ("go_to_er", "see_doctor")


@cache
def load_table() -> dict[str, Any]:
    return json.loads(TEMPLATE_PATH.read_text(encoding="utf-8"))


def _codes(prescription: dict) -> list[str]:
    raw = str(prescription.get("diagnosis_extracted") or "")
    return [code for c in raw.split(",") if (code := normalize_code(c))]


def _hit(entry: dict, text: str, codes: list[str], age_months: int) -> bool:
    if any(w in text for w in entry.get("words", [])):
        return True
    if any(w in text and age_months <= m for w, m in entry.get("words_max_months", {}).items()):
        return True
    if any(c.startswith(p) for c in codes for p in entry.get("kcd", [])):
        return True
    return any(c.startswith(p) and age_months <= m for c in codes for p, m in entry.get("kcd_max_months", {}).items())


def diseases_of(prescription: dict, age_months: int, table: dict | None = None) -> list[str]:
    """위험 신호를 붙일 병 (표 순서). 보호자 입력 병명의 낱말 또는 처방전 질병분류기호로 찾는다."""
    table = load_table() if table is None else table
    # 부정한 병('폐렴 없이 기관지염'의 폐렴)과 다른 병 낱말은 빼고 본다. 질환군·문서 찾기와 같은 함수를 쓴다
    raw = prescription.get("diagnosis_user_input")
    text = "|".join(drop_other_disease_words(f) for f in affirmed_fragments(raw))
    codes = _codes(prescription)
    return [key for key, entry in table["diseases"].items() if _hit(entry, text, codes, age_months)]


def _excluded(item: dict, codes: list[str]) -> bool:
    """처방 코드가 문장의 not_for_kcd 앞자리에 걸리는지 (J05로 크룹 신호를 받는 J051 급성 후두개염에는 '가습하고…'를 빼려고)."""
    return any(c.startswith(p) for c in codes for p in item.get("not_for_kcd", []))


def disease_warning_signs(prescription: dict, age_months: int, table: dict | None = None) -> dict[str, list[dict]]:
    """{go_to_er: [item], see_doctor: [item]}. 같은 id는 한 번만 (여러 병이 탈수 문장을 함께 쓴다).

    나이·출처 거르기(usable)는 부르는 쪽(generator.assemble)이 공통 문장과 같은 규칙으로 한다.
    """
    table = load_table() if table is None else table
    out: dict[str, list[dict]] = {k: [] for k in KINDS}
    seen: set[str] = set()
    codes = _codes(prescription)
    for key in diseases_of(prescription, age_months, table):
        for kind in KINDS:
            for item in table["diseases"][key]["warning_signs"].get(kind, []):
                if item["id"] not in seen and not _excluded(item, codes):
                    seen.add(item["id"])
                    out[kind].append(item)
    return out
