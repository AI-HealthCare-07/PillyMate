"""수면(진정) 치료 뒤 덧붙임 템플릿 (DATA-REF-006_dental_sedation).

치과 치료 후·발치 후 위에 붙는다. 보호자 답(오늘 수면(진정) 치료를 받았나요?)이나 병명·특이사항 낱말로 정한다.
근거: 질병관리청 국가건강정보포털 「치과진정법」 치료 후 관리 (참고문헌: 대한소아치과학회 진정법 가이드라인).
"""

from urllib.parse import urlparse

import pytest

from app.scripts.fix_guide_sources import OFFICIAL_HOSTS
from app.services.guide import generator, service

TEMPLATE = "DATA-REF-006_dental_sedation.json"
ASK = "dental_sedation.today"


def _fail(_s: str, _u: str) -> str:
    raise ValueError("LLM 없이 기본 가이드")


def _rx(code: str | None = "K02", diagnosis: str = "", notes: str | None = None, answers: dict | None = None) -> dict:
    rx = {"prescription_id": 1, "prescription_date": "2026-12-12", "diagnosis_user_input": diagnosis,
          "diagnosis_extracted": code, "symptom_notes": notes}  # fmt: skip
    if answers is not None:
        rx["guide_answers"] = answers
    return rx


def _items(tpl: dict) -> list[dict]:
    return [i for s in tpl["sections"] for i in s["items"]] + [
        w for ws in tpl["extra_warning_signs"].values() for w in ws
    ]


def test_every_item_is_from_the_sedation_original():
    """모든 문장이 「치과진정법」 치료 후 관리에 있는 내용과 권고라 needs_review false. 술·운전은 넣지 않는다."""
    tpl = generator.load(TEMPLATE)
    for it in _items(tpl):
        assert it["source"] == "KDCA_DENTAL_SEDATION", it["id"]
        assert urlparse(tpl["sources"][it["source"]]["url"]).hostname in OFFICIAL_HOSTS, it["id"]
        assert it["needs_review"] is False, it["id"]
        assert it["source_check"] in ("verified", "revised"), it["id"]
    assert all(w.get("basis") for ws in tpl["extra_warning_signs"].values() for w in ws)
    text = " ".join(i["text"] for i in _items(tpl))
    for word in ("술", "운전", "담배", "복용"):
        assert word not in text, word


@pytest.mark.parametrize(
    ("rx", "addons"),
    [
        (_rx(notes="치과공포증이 있어요. 최근에 소아치과 가서 수면치료 받고 왔어요"), ("dental_sedation",)),
        (_rx(notes="수면 치료 했어요"), ("dental_sedation",)),  # 띄어 써도
        (_rx(notes="웃음가스로 치료"), ("dental_sedation",)),
        (_rx(diagnosis="유치 발치", notes="진정치료"), ("dental_sedation",)),  # 발치 후 위에도 붙는다
        (_rx(answers={ASK: True}), ("dental_sedation",)),
        (_rx(notes="수면치료 받고 왔어요", answers={ASK: False}), ()),  # 보호자 답이 먼저
        (_rx(code="J00", diagnosis="감기", notes="수면치료 받고 왔어요"), ()),  # 치과 질환군이 아니면 붙이지 않는다
        (_rx(), ()),
    ],
)
def test_sedation_addon_is_decided_with_the_main_group(rx: dict, addons: tuple):
    assert service.decide_group(rx).addons == addons


def test_dental_code_asks_about_sedation_until_answered():
    asked = {q["id"] for q in service.decide_group(_rx()).questions}
    assert asked == {"tooth_extraction.today", ASK}
    assert ASK not in {q["id"] for q in service.decide_group(_rx(answers={ASK: False})).questions}
    assert ASK not in {q["id"] for q in service.decide_group(_rx(notes="수면치료")).questions}
    assert service.decide_group(_rx(code="J00")).questions == []


def test_sedation_guide_adds_24_hour_care_and_warning_signs():
    meds: list[dict] = []
    guide = service.generate_guide(
        {"birth_date": "2020-06-01"}, _rx(notes="수면치료 받고 왔어요"), meds, references={}, call_llm=_fail
    )
    assert guide["disease_group"] == "dental_care"
    titles = [s["title"] for s in guide["home_care"]["sections"]]
    assert "수면(진정) 치료 뒤 24시간" in titles
    home = " ".join(i["text"] for s in guide["home_care"]["sections"] for i in s["items"])
    assert "혼자 두지" in home
    see = " ".join(guide["warning_signs"]["see_doctor"])
    assert "38℃" in see and "물도 못 마실" in see
