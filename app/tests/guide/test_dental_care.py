"""치과 치료 후 생활 안내 템플릿 (DATA-REF-006_dental_care).

처방 기호가 0-19세 치과 환자 수 상위 기호(K00·K01·K02·K04·K05·K07)면 붙는다.
근거: 질병관리청 국가건강정보포털 「근관치료」·「레진치료」·「사랑니」. 수면(진정) 치료 뒤 안내는 덧붙임(dental_sedation).
"""

from urllib.parse import urlparse

import pytest

from app.scripts.fix_guide_sources import OFFICIAL_HOSTS
from app.services.guide import generator, service

TEMPLATE = "DATA-REF-006_dental_care.json"
# 다른 치료(레진·사랑니 발치) 원문을 넓혀 쓴 문장. 사람이 검수 시트로 확인하면 false로 바꾼다
WIDENED = {"dental.sensitive", "dental.call_if_pain", "dental.infection"}
MEDS = [
    {"medication_id": 1, "name": "부루펜시럽", "dose_per_time": 10, "unit": "mL", "daily_count": None,
     "total_days": 3, "as_needed": True, "usage": "아플 때", "route": "ORAL", "dosage_form": "SYRUP"},
]  # fmt: skip


def _fail(_s: str, _u: str) -> str:
    raise ValueError("LLM 없이 기본 가이드")


def _guide(code: str, diagnosis: str = "", notes: str | None = None) -> dict:
    rx = {"prescription_id": 1, "prescription_date": "2026-12-12", "diagnosis_user_input": diagnosis,
          "diagnosis_extracted": code, "symptom_notes": notes}  # fmt: skip
    return service.generate_guide({"birth_date": "2016-06-01"}, rx, MEDS, references={}, call_llm=_fail)


def _items(tpl: dict) -> list[dict]:
    return [i for s in tpl["sections"] for i in s["items"]] + [
        w for ws in tpl["extra_warning_signs"].values() for w in ws
    ]


def test_every_item_has_official_source_and_review_state():
    tpl = generator.load(TEMPLATE)
    for it in _items(tpl):
        assert urlparse(tpl["sources"][it["source"]]["url"]).hostname in OFFICIAL_HOSTS, it["id"]
        assert it["source_check"] in ("verified", "revised"), it["id"]
        assert it["needs_review"] is (it["id"] in WIDENED), it["id"]
        if it["needs_review"]:
            assert it.get("basis"), it["id"]
    assert "go_to_er" not in tpl["extra_warning_signs"]  # 숨쉬기 힘듦은 공통 위험 신호(바로 응급실)가 맡는다
    text = " ".join(i["text"] for i in _items(tpl))
    for word in ("술", "담배", "복용", "38℃"):
        assert word not in text, word


@pytest.mark.parametrize("code", ["K00", "K01", "K02", "K04", "K05", "K07"])
def test_dental_codes_get_dental_care_guide(code: str):
    guide = _guide(code)
    assert guide["disease_group"] == "dental_care"
    assert guide["home_care"]["template_id"] == "DATA-REF-006/dental_care@0.1"
    # 38℃ 열·진통제로도 안 되는 통증·구토는 수면(진정) 치료 원문이라 수면치료를 받은 날만 나간다
    assert not any("38℃" in w for w in guide["warning_signs"]["see_doctor"])
    assert guide["care_access"]  # 밤·주말 진료 경로(E-Gen, 119 상담)는 공통 문장으로 붙는다


def test_painkiller_tips_come_from_the_prescription():
    """'아플 때' 먹는 진통제는 약 안내(DATA-REF-007)에서 간격 팁이 나간다. 생활 안내는 '먹어도 아프면 치과에 연락'만."""
    guide = _guide("K04", "신경치료")
    assert "ibu.interval" in {t["template_item_id"] for t in guide["with_this_medicine"]}
    home = " ".join(i["text"] for s in guide["home_care"]["sections"] for i in s["items"])
    assert "치과에 연락" in home


def test_focus_points_for_dental_care():
    guide = _guide("K04", "신경치료")
    assert {"dental.focus.treated_tooth", "dental.focus.pain"} <= {f["id"] for f in guide["focus_points"]}
