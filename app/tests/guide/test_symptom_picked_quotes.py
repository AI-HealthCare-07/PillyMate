"""병명 없이 구토, 발진을 고른 처방은 여러 문서에서 그 증상에 맞게 고른 원문만 쓴다. DB와 LLM 없이 돈다."""

import json

import pytest

from app.services.diagnosis_input import SYMPTOM_CHOICES
from app.services.guide import kdca_home_care
from app.services.guide.generator import symptom_coverage
from app.services.guide.kdca_home_care import (
    KDCA_VIEW_URL,
    SECTION_ORDER,
    SYMPTOM_QUOTES_PATH,
    kdca_symptom_template,
    load_prefetched,
)
from app.services.guide.service import generate_guide
from app.services.guide.view import build_life_context, to_view
from app.tests.guide.test_diarrhea_symptom_guide import UNKNOWN, view_of
from app.tests.guide.test_guide_view import CHILD, MEDS, no_llm
from app.tests.guide.test_life_guide_quality import pick_all

QUOTES = json.loads(SYMPTOM_QUOTES_PATH.read_text(encoding="utf-8"))
DOCS = {**load_prefetched(), **QUOTES["docs"]}
PICKED = QUOTES["symptoms"]
ALL = list(SYMPTOM_CHOICES)


def test_every_picked_quote_is_in_its_saved_section():
    for symptom in ("구토", "발진"):
        assert len(PICKED[symptom]) == 3
        for item in PICKED[symptom]:
            sections = DOCS[str(item["sn"])]["sections"]
            assert any(s["name"] == item["section"] and item["text"] in s["text"] for s in sections)


@pytest.mark.parametrize(
    ("symptoms", "sns"),
    [
        (["구토"], [6967, 5804]),
        (["발진"], [6951, 5729]),
        (["구토", "설사"], [6967, 5804]),
        (["발진", "열"], [6951, 5729]),
        (ALL, [6951, 6967, 5722, 5804, 5729]),
    ],
)
def test_only_picked_sentences_follow_the_old_sections(symptoms, sns):
    old = kdca_symptom_template([s for s in symptoms if s not in PICKED], 36)
    expected = {s["key"]: [(i["source"], i["text"]) for i in s["items"]] for s in (old or {}).get("sections", [])}
    for symptom in symptoms:
        for i in PICKED.get(symptom, []):
            expected.setdefault(i["key"], []).append((f"KDCA-{i['sn']}", i["text"]))

    tpl = kdca_symptom_template(symptoms, 36)
    assert tpl is not None
    assert [s["key"] for s in tpl["sections"]] == [key for key in SECTION_ORDER if key in expected]
    assert {s["key"]: [(i["source"], i["text"]) for i in s["items"]] for s in tpl["sections"]} == expected
    assert list(tpl["sources"]) == [f"KDCA-{sn}" for sn in sns]
    assert tpl["template_id"] == "KDCA-" + "-".join(map(str, sns))
    for sn in sns:
        source = tpl["sources"][f"KDCA-{sn}"]
        assert DOCS[str(sn)]["title"] in source["title"]
        assert source["url"] == KDCA_VIEW_URL.format(sn=sn)


def test_ids_do_not_depend_on_other_buttons_and_quotes_are_not_repeated():
    ids = {}
    for symptoms in (["구토"], ["발진"], ALL, [*reversed(ALL), "구토", "발진"]):
        tpl = kdca_symptom_template(symptoms, 36)
        assert tpl is not None
        items = [i for s in tpl["sections"] for i in s["items"]]
        assert len(items) == len({i["id"] for i in items}) == len({i["text"] for i in items})
        for i in items:
            assert i["quote"] and i["id"].startswith(f"kdca.{i['source'].removeprefix('KDCA-')}.")
            assert ids.setdefault(i["text"], i["id"]) == i["id"]


def test_a_quote_already_in_the_fever_document_is_not_added_again():
    quote = PICKED["발진"][0]
    fever = {"title": DOCS["6951"]["title"], "items": [quote]}
    tpl = kdca_symptom_template(["열", "발진"], 36, prefetched={"6951": fever})
    assert tpl is not None
    items = [i for s in tpl["sections"] for i in s["items"]]
    assert [i["text"] for i in items] == [i["text"] for i in PICKED["발진"]]
    assert items[0]["id"] == "kdca.6951.1"
    assert symptom_coverage(["발진"], tpl) == [{"symptom": "발진", "source": "KDCA-6951"}]


def test_picked_quotes_follow_the_same_infant_word_rule(monkeypatch):
    diaper = next(i for i in DOCS["6967"]["items"] if "기저귀" in i["text"])
    monkeypatch.setitem(kdca_home_care.picked_symptom_quotes(), "구토", [{**diaper, "sn": 6967}])
    assert kdca_symptom_template(["구토"], 23) is not None
    assert kdca_symptom_template(["구토"], 24) is None


@pytest.mark.parametrize("months", [0, 5, 6])
def test_vomiting_uses_only_the_doctor_quotes_before_six_months(months):
    tpl = kdca_symptom_template(["구토"], months)
    assert tpl is not None
    expected = [i for i in PICKED["구토"] if months >= 6 or i["key"] == "see_doctor"]
    assert [i["text"] for s in tpl["sections"] for i in s["items"]] == [i["text"] for i in expected]
    assert list(tpl["sources"]) == (["KDCA-5804"] if months < 6 else ["KDCA-6967", "KDCA-5804"])
    assert symptom_coverage(["구토"], tpl) == [{"symptom": "구토", "source": f"KDCA-{expected[0]['sn']}"}]


@pytest.mark.parametrize("llm", [pick_all, no_llm])
@pytest.mark.parametrize("symptoms", [["구토"], ["발진"], ALL])
def test_picked_doctor_quotes_reach_the_screen(symptoms, llm):
    v = view_of(symptoms, llm)
    assert v["lifeScope"] == "symptom" and v["title"] is None
    sources = {src["id"] for src in v["sources"]}
    assert v["status"] == ("fallback" if llm is no_llm else "ok")
    for s in symptoms:
        if s in PICKED:
            for item in PICKED[s]:
                if item["key"] == "see_doctor":
                    assert v["lifeSafety"].count(item["text"]) == 1
                    assert f"KDCA-{item['sn']}" in sources
            assert {"symptom": s, "hasDoc": True, "hasGuide": True} in v["lifeContext"]["symptoms"]
    if symptoms == ["구토"]:
        assert PICKED["구토"][0]["text"] in v["life"]


@pytest.mark.parametrize(("other", "symptom"), [("설사", "구토"), ("열", "발진")])
def test_shared_document_alone_does_not_cover_a_symptom(other, symptom):
    tpl = kdca_symptom_template([other], 36)
    assert symptom_coverage([symptom], tpl) == [{"symptom": symptom, "source": None}]
    guide = generate_guide(CHILD, {**UNKNOWN, "symptoms": [other]}, MEDS, call_llm=no_llm)
    guide["symptoms"].append(symptom)
    guide["life_symptoms"].append({"symptom": symptom, "source": f"KDCA-{PICKED[symptom][0]['sn']}"})
    for status in ("ok", "fallback"):
        ctx = build_life_context({**guide, "status": status}, "symptom", None)
        assert ctx["symptoms"][-1] == {"symptom": symptom, "hasDoc": True, "hasGuide": False}


def test_fallback_needs_a_picked_sentence_on_screen():
    guide = generate_guide(CHILD, {**UNKNOWN, "symptoms": ["구토"]}, MEDS, call_llm=no_llm)
    guide["home_care"]["sections"] = [s for s in guide["home_care"]["sections"] if s["key"] == "home"]
    guide["focus_points"] = [{"id": "first", "actions": [f"안내 {n}" for n in range(8)]}]
    v = to_view(guide)
    assert PICKED["구토"][0]["text"] not in v["life"]
    assert v["lifeContext"]["symptoms"] == [{"symptom": "구토", "hasDoc": True, "hasGuide": False}]


def test_old_symptom_guide_predates_vomiting_and_rash():
    ctx = build_life_context({"status": "ok", "symptoms": ALL}, "symptom", None)
    assert [s["symptom"] for s in ctx["symptoms"] if s["hasGuide"]] == ["열", "설사", "변비"]
    assert [s["symptom"] for s in ctx["symptoms"] if s["hasDoc"]] == ["열", "설사", "구토", "발진", "변비"]


@pytest.mark.parametrize("diagnosis", [{"diagnosis_user_input": "감기"}, {"diagnosis_extracted": "R50"}])
def test_diagnosis_keeps_its_own_home_care(diagnosis):
    v = view_of(["구토", "발진"], **diagnosis)
    assert v["lifeScope"] == "disease"
    assert v["detail"]["home_care"] == view_of([], **diagnosis)["detail"]["home_care"]


def test_saved_fe12_guide_knows_about_new_docs_without_adding_quotes():
    from app.services.prescriptions import current_view

    old = view_of(["설사"])
    old["schema_version"] = "fe-12"
    old["detail"]["symptoms"].append("구토")
    old["detail"]["life_symptoms"].append({"symptom": "구토", "source": None})
    old["lifeContext"]["symptoms"].append({"symptom": "구토", "hasDoc": False, "hasGuide": False})
    rebuilt = current_view(old)
    assert rebuilt["lifeContext"]["symptoms"][-1] == {"symptom": "구토", "hasDoc": True, "hasGuide": False}
    assert rebuilt["lifeSafety"] == old["lifeSafety"]


def test_doctor_quotes_do_not_depend_on_llm_picks():
    """진료 문장은 LLM 후보가 아니라 서버가 넣는다. LLM이 생활 안내를 하나도 고르지 않아도 빠지지 않는다."""

    def pick_none(system: str, user: str) -> dict:
        return {**pick_all(system, user), "home_care_picks": []}

    v = view_of(["구토", "발진"], pick_none)
    assert v["status"] == "ok"
    for symptom in ("구토", "발진"):
        for item in PICKED[symptom]:
            if item["key"] == "see_doctor":
                assert item["text"] in v["lifeSafety"]
