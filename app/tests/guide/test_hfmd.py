"""수족구병 생활 안내 템플릿 (DATA-REF-006_hfmd).

전에는 템플릿이 없어 '기타'로 처리되고, 질병관리청 포털 원문 후보에서 생활 안내를 골랐다.
근거: 질병관리청 국가건강정보포털 「수족구병(손발입병)」, 질병관리청 보도참고자료(2026.8.3.)
「수족구병 유행 지속, 아프면 어린이집·유치원 등원하지 마세요!」.
"""

from urllib.parse import urlparse

import pytest

from app.scripts.fix_guide_sources import OFFICIAL_HOSTS
from app.services.guide import generator, service

TEMPLATE = "DATA-REF-006_hfmd.json"
MEDS = [
    {"medication_id": 1, "name": "타이레놀현탁액", "dose_per_time": 5, "unit": "mL", "daily_count": 3,
     "total_days": 3, "route": "ORAL", "dosage_form": "SYRUP", "usage": "식후 30분"},
]  # fmt: skip


def _fail(_s: str, _u: str) -> str:
    raise ValueError("LLM 없이 기본 가이드")


def _guide(birth: str, diagnosis: str = "수족구병") -> dict:
    rx = {"prescription_id": 1, "prescription_date": "2026-12-11", "diagnosis_user_input": diagnosis,
          "diagnosis_extracted": "B084"}  # fmt: skip
    return service.generate_guide({"birth_date": birth}, rx, MEDS, references={}, call_llm=_fail)


def test_diagnosis_words_pick_hfmd_group():
    assert service.disease_groups_of("수족구병") == ["hfmd"]
    assert service.disease_groups_of("손발입병") == ["hfmd"]
    assert service.disease_groups_of("감기, 수족구") == ["cold_bronchitis", "hfmd"]


def test_every_item_has_official_source_and_is_checked():
    tpl = generator.load(TEMPLATE)
    items = [i for s in tpl["sections"] for i in s["items"]]
    items += [w for ws in tpl["extra_warning_signs"].values() for w in ws]
    focus = generator.load("DATA-REF-006_focus.json")
    items += focus["groups"]["hfmd"]
    for it in items:
        src = tpl["sources"].get(it["source"]) or focus["sources"][it["source"]]
        assert urlparse(src["url"]).hostname in OFFICIAL_HOSTS, it["id"]
        assert it["source_check"] in ("verified", "revised"), it["id"]
        assert it["needs_review"] is False, it["id"]  # 질병관리청 원문과 대조한 문장만 넣었다
        assert not it.get("disabled"), it["id"]
    text = " ".join(i.get("text", "") for i in items)
    assert "아스피린" not in text  # 약 이야기는 생활 안내에 넣지 않는다 (약 안내는 DATA-REF-007)


@pytest.mark.parametrize(
    ("birth", "expect", "not_expect"),
    [
        ("2023-06-01", "어린이집·유치원에 보내지 마세요", "학교에 가지 않는"),  # 3세
        ("2016-01-01", "학교에 가지 않는", "어린이집·유치원에 보내지 마세요"),  # 10세
    ],
)
def test_guide_uses_hfmd_template_and_age_fits_daycare_or_school(birth: str, expect: str, not_expect: str):
    guide = _guide(birth)
    assert guide["home_care"]["template_id"] == "DATA-REF-006/hfmd@0.1"
    assert guide["disease_group"] == "hfmd"
    # 화면(build_life)은 개수를 잘라 보여 주므로, 가이드에 들어간 생활 안내 전체로 본다
    home = " ".join(i["text"] for s in guide["home_care"]["sections"] for i in s["items"])
    assert expect in home
    assert not_expect not in home
    assert any(f["id"].startswith("hfmd.focus.") for f in guide["focus_points"])
