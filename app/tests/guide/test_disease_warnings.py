"""병별 위험 신호(DATA-REF-008): 폐렴·세기관지염·크룹·중이염·장염·천식·결막염·아토피피부염 아이에게 그 병의 위험 신호가 붙는지.

- 문장은 표에서 그대로 복사하고, 출처 없는 팀 제안(TODO_SOURCE)은 가이드에 나오지 않는다.
- 병은 보호자 입력 병명과 처방전 질병분류기호로만 찾는다 (약 이름으로 추측하지 않음).
- 가이드 모양(warning_signs.go_to_er·see_doctor 글자 목록)과 화면 '바로 응급실: '·'진료 필요: ' 머리말은 그대로다.
"""

from __future__ import annotations

import json
from typing import Any

import pytest

from app.dtos.guide import LLMGuideOutput
from app.services.guide import disease_warnings, generator, service, view

TABLE = disease_warnings.load_table()
COMMON = generator.load("DATA-REF-006_common.json")


def _fail(_s: str, _u: str) -> str:
    raise ValueError("LLM 없이 기본 가이드")


MEDS = [
    {"medication_id": 1, "name": "타이레놀현탁액", "dose_per_time": 5, "unit": "mL", "daily_count": 3,
     "total_days": 3, "route": "ORAL", "dosage_form": "SYRUP", "usage": "식후 30분"},
]  # fmt: skip


def _guide(name: str | None, codes: str | None = None, birth: str = "2023-06-01") -> dict[str, Any]:
    rx = {
        "prescription_id": 1,
        "prescription_date": "2026-12-03",
        "diagnosis_user_input": name,
        "diagnosis_extracted": codes,
    }
    return service.generate_guide({"birth_date": birth}, rx, MEDS, references={}, call_llm=_fail)


def _text(disease: str, item_id: str) -> str:
    for kind in disease_warnings.KINDS:
        for item in TABLE["diseases"][disease]["warning_signs"].get(kind, []):
            if item["id"] == item_id:
                return item["text"]
    raise KeyError(item_id)


def _live(item: dict) -> bool:
    return not item.get("disabled") and item.get("source") != "TODO_SOURCE"


def _common_texts(kind: str, age_months: int) -> list[str]:
    return [w["text"] for w in COMMON["warning_signs"][kind] if generator.usable(w, age_months)]


# ------------------------------------------------------------------ 표 자체
def test_every_live_sentence_has_a_known_korean_source():
    for disease in TABLE["diseases"].values():
        for kind in disease_warnings.KINDS:
            for item in disease["warning_signs"].get(kind, []):
                assert item["source"] in TABLE["sources"], item["id"]
                if _live(item):
                    title = TABLE["sources"][item["source"]]["title"]
                    assert title.startswith(("질병관리청", "대한")), item["id"]  # 국내 공식 자료만
                    assert item.get("basis"), f"{item['id']}: 원문 근거(basis)를 적어 둔다"


def test_same_id_is_the_same_sentence_everywhere():
    seen: dict[str, dict] = {}
    for disease in TABLE["diseases"].values():
        for kind in disease_warnings.KINDS:
            for item in disease["warning_signs"].get(kind, []):
                if item["id"] in seen:
                    assert item["text"] == seen[item["id"]]["text"]
                    assert item["source"] == seen[item["id"]]["source"]
                seen[item["id"]] = item


def test_llm_output_has_no_warning_field():
    # 위험 신호는 LLM이 쓰지 않는다: LLM 답 스키마에 자리가 없다
    assert not any("warning" in f for f in LLMGuideOutput.model_fields)


# ------------------------------------------------------------------ 병 찾기
@pytest.mark.parametrize(
    ("name", "codes", "age_months", "expected"),
    [
        ("폐렴", None, 40, ["pneumonia"]),
        ("기관지염", "J189", 40, ["pneumonia"]),  # 이름은 기관지염이어도 기호가 폐렴이면 폐렴 위험 신호도
        ("급성 모세기관지염", None, 8, ["bronchiolitis"]),
        ("크룹(급성 폐쇄성 후두염)", None, 40, ["croup"]),
        ("목감기", "J050", 40, ["croup"]),
        ("목감기", "J04.0", 40, ["croup"]),  # 만 6세까지 J04는 크룹으로 본다 (질병관리청 문서 연결표와 같은 기준)
        ("목감기", "J040", 100, []),  # 만 8세 J04는 크룹으로 보지 않는다
        ("급성 후두염", None, 40, ["croup"]),
        ("급성 후두염", None, 100, []),
        ("급성 중이염", None, 40, ["otitis"]),
        ("만성 부비동염", "J329", 160, []),  # 부비동염에는 중이염 위험 신호를 붙이지 않는다
        ("중이염, 장염", None, 40, ["otitis", "enteritis"]),
        ("노로바이러스", None, 40, ["enteritis"]),
        ("감기", "J069", 40, []),
        ("천식", None, 60, ["asthma"]),
        ("알레르기 결막염", None, 60, ["conjunctivitis"]),  # 결막염이면 감염성이 아니어도 시력 신호는 붙인다
        ("아토피피부염", "L209", 60, ["atopic_dermatitis"]),
        ("알레르기 비염", "J304", 60, []),
        (None, None, 40, []),
    ],
)
def test_diseases_of(name: str | None, codes: str | None, age_months: int, expected: list[str]):
    rx = {"diagnosis_user_input": name, "diagnosis_extracted": codes}
    assert disease_warnings.diseases_of(rx, age_months) == expected


def test_no_disease_from_drug_names():
    # 항생제·기침약 처방만으로는 폐렴을 추측하지 않는다 (NFR-SAFE-002)
    guide = _guide("", None)
    assert guide["warning_signs"]["go_to_er"] == _common_texts("go_to_er", 42)
    assert guide["warning_signs"]["see_doctor"] == _common_texts("see_doctor", 42)


# ------------------------------------------------------------------ 가이드에 붙는 문장
def test_pneumonia_without_template_gets_its_own_signs():
    guide = _guide("폐렴", "J189")
    assert guide["disease_group"] == "other"  # 생활 안내 템플릿은 없어도
    doc = guide["warning_signs"]["see_doctor"]
    assert _text("pneumonia", "pn.abx_3d") in doc
    assert _text("pneumonia", "dehyd.signs") in doc
    assert "KDCA_PNEUMONIA" in {s["id"] for s in guide["sources"]}


def test_croup_er_card_has_stridor_and_retraction():
    guide = _guide("크룹(급성 폐쇄성 후두염)", "J050")
    er = guide["warning_signs"]["go_to_er"]
    assert er[: len(_common_texts("go_to_er", 42))] == _common_texts("go_to_er", 42)  # 공통 문장이 먼저
    assert _text("croup", "croup.stridor_rest") in er
    assert _text("croup", "croup.retraction") in er
    assert "KDCA_CROUP" in {s["id"] for s in guide["sources"]}


def _live_texts(disease: str, kind: str) -> list[str]:
    return [i["text"] for i in TABLE["diseases"][disease]["warning_signs"].get(kind, []) if _live(i)]


def _template_sentences():
    def sentences(value):
        if isinstance(value, dict):
            for key, item in value.items():
                if key in ("text", "actions"):
                    yield from item if isinstance(item, list) else [item]
                else:
                    yield from sentences(item)
        elif isinstance(value, list):
            for item in value:
                yield from sentences(item)

    for path in disease_warnings.TEMPLATE_PATH.parent.glob("*.json"):
        yield from sentences(json.loads(path.read_text(encoding="utf-8")))


def test_no_humidification_first_in_templates():
    assert not [t for t in _template_sentences() if "가습하고" in t]


@pytest.mark.parametrize("codes", ["J050", "J051"])
def test_croup_sentence_has_no_home_first_step(codes):
    er = _guide(None, codes)["warning_signs"]["go_to_er"]
    assert _text("croup", "croup.no_improve") == "숨쉬기 힘들어할 때"
    assert "숨쉬기 힘들어할 때" in er
    assert not any("가습" in t for t in er)


def test_epiglottitis_name_only_has_emergency_signs():
    assert _text("croup", "croup.retraction") in _guide("급성 후두개염")["warning_signs"]["go_to_er"]


@pytest.mark.parametrize(("name", "codes"), [("크룹", None), (None, "J050"), (None, "J05"), ("목감기", "J040")])
def test_croup_keeps_every_er_sentence(name: str | None, codes: str | None):
    er = _guide(name, codes)["warning_signs"]["go_to_er"]
    croup = _live_texts("croup", "go_to_er")
    assert _text("croup", "croup.no_improve") in croup
    assert [t for t in er if t in croup] == croup


def test_bronchiolitis_apnea_only_for_young_infants():
    young = _guide("급성 모세기관지염", "J219", birth="2026-10-20")  # 생후 1개월
    older = _guide("급성 모세기관지염", "J219", birth="2026-04-01")  # 생후 8개월
    apnea = _text("bronchiolitis", "bro.apnea")
    assert apnea in young["warning_signs"]["go_to_er"]
    assert apnea not in older["warning_signs"]["go_to_er"]
    assert _text("bronchiolitis", "bro.retraction") in older["warning_signs"]["go_to_er"]


def test_otitis_and_enteritis_moved_sentences_still_show():
    otitis = _guide("급성 중이염", "H660")
    assert _text("otitis", "om.ear_discharge") in otitis["warning_signs"]["see_doctor"]
    assert _text("otitis", "om.mastoid") in otitis["warning_signs"]["go_to_er"]
    enteritis = _guide("장염", "A099")
    assert _text("enteritis", "ent.severe_dehyd") in enteritis["warning_signs"]["see_doctor"]
    assert _text("enteritis", "ent.blood_black") in enteritis["warning_signs"]["go_to_er"]


# 템플릿(DATA-REF-006)에서 표(DATA-REF-008)로 옮긴 문장이 있는 질환군: 템플릿 → 표의 병.
# 템플릿 match_user_input으로 질환군이 정해지는 입력이면 옮긴 문장도 그대로 나와야 한다 (PR #91 리뷰: '설사'·'토해요').
MOVED_FROM_TEMPLATE = {"DATA-REF-006_enteritis.json": "enteritis", "DATA-REF-006_otitis_sinusitis.json": "otitis"}
# 부비동염·축농증: 옮긴 문장(om.ear_discharge, 귀 고름)이 중이염 신호라 중이염 표 전체를 붙이지 않는다
NOT_THE_SAME_DISEASE = {"부비동염", "축농증"}


@pytest.mark.parametrize(("template", "disease"), MOVED_FROM_TEMPLATE.items())
def test_template_words_all_find_the_moved_disease(template: str, disease: str):
    words = generator.load(template)["match_user_input"]
    table_words = TABLE["diseases"][disease]["words"]
    missing = [w for w in words if w not in NOT_THE_SAME_DISEASE and w.replace(" ", "") not in table_words]
    assert missing == []


@pytest.mark.parametrize("name", ["설사", "토해요", "구토"])
def test_symptom_words_still_get_dehydration_sentence(name: str):
    guide = _guide(name)
    assert _text("enteritis", "ent.severe_dehyd") in guide["warning_signs"]["see_doctor"]


def test_second_disease_also_gets_its_signs():
    # 생활 안내는 첫 질환군(중이염) 하나지만, 위험 신호는 장염 것도 붙는다
    guide = _guide("중이염, 장염")
    assert guide["disease_group"] == "otitis_sinusitis"
    assert _text("enteritis", "ent.blood_black") in guide["warning_signs"]["go_to_er"]


def test_todo_source_sentences_never_show():
    todo = {
        item["text"]
        for d in TABLE["diseases"].values()
        for kind in disease_warnings.KINDS
        for item in d["warning_signs"].get(kind, [])
        if not _live(item)
    }
    assert todo  # 팀 제안 중 출처 없는 문장은 표에 남겨 두되
    for name, codes in [
        ("폐렴", "J189"),
        ("크룹", "J050"),
        ("중이염", "H660"),
        ("장염", "A099"),
        ("모세기관지염", "J219"),
    ]:
        guide = _guide(name, codes)
        shown = set(guide["warning_signs"]["go_to_er"]) | set(guide["warning_signs"]["see_doctor"])
        assert not shown & todo, name


def test_cold_is_unchanged_and_shape_is_the_same():
    guide = _guide("감기", "J069")
    assert set(guide["warning_signs"]) == {"go_to_er", "see_doctor"}
    assert guide["warning_signs"]["go_to_er"] == _common_texts("go_to_er", 42)
    assert guide["warning_signs"]["see_doctor"] == _common_texts("see_doctor", 42)


def test_view_danger_prefixes_stay():
    guide = _guide("크룹", "J050")
    danger = view.build_danger(guide)
    assert all(d.startswith(("바로 응급실: ", "진료 필요: ")) for d in danger)
    assert f"바로 응급실: {_text('croup', 'croup.stridor_rest')}" in danger


def test_sources_found_on_second_search():
    # 2차 출처 찾기(12-03)로 살린 문장: 뇌수막염 신호(중이염), 창자겹침증 신호(장염), 6시간 소변(만 3세 이상)
    otitis = _guide("급성 중이염", "H660")
    assert _text("otitis", "om.neck_stiff") in otitis["warning_signs"]["go_to_er"]
    assert "KDCA_MENINGITIS" in {s["id"] for s in otitis["sources"]}

    young = _guide("장염", "A099")  # 만 3세
    older = _guide("장염", "A099", birth="2016-06-01")  # 만 10세: 창자겹침증 나이(5개월~6세)가 아님
    belly = _text("enteritis", "ent.belly_pain")
    assert belly in young["warning_signs"]["go_to_er"]
    assert belly not in older["warning_signs"]["go_to_er"]
    assert _text("enteritis", "ent.vomit_no_fluids") in young["warning_signs"]["see_doctor"]

    pneumonia = _guide("폐렴", "J189")  # 만 3세: 기저귀 문장(만 3세 미만) 대신 6시간 소변 문장
    assert _text("pneumonia", "no_urine_6h") in pneumonia["warning_signs"]["see_doctor"]
    assert "기저귀가 6시간 넘게 젖지 않을 때" not in pneumonia["warning_signs"]["see_doctor"]


# ------------------------------------------------------------------ LLM이 고르는 생활 안내와 따로 붙는지 (#107 리뷰)
# #107에서 생활 안내 후보 중 see_doctor(병원에 가야 할 때)는 증상과 관련된 것만 1개까지 고르게 했다.
# 필수 위험 신호(바로 응급실·진료 필요)는 이 고르기와 상관없이 나이·병명으로만 붙어야 한다.
SYMPTOM_NOTES = [None, "", "열이 나요", "열이 나고 토하고 설사해요, 숨이 차고 처져요"]


def _llm_picks(pick_see_doctor: bool):
    """약 설명만 쓰는 LLM. pick_see_doctor면 see_doctor 후보 1개만 고르고, 아니면 생활 안내를 하나도 고르지 않는다."""

    def call(_s: str, user: str) -> str:
        ctx = json.loads(user)
        see_doctor = [c for c in ctx["home_care_candidates"] if c["section"] == "see_doctor"]
        picks = [{"template_item_id": see_doctor[0]["template_item_id"]}] if pick_see_doctor and see_doctor else []
        meds = [
            {"medication_id": m["medication_id"], "purpose": "처방받은 약이에요.", "how_to_give": ["처방대로 먹여요."],
             "cautions": [], "common_side_effects": [], "pharmacist_check_needed": False}
            for m in ctx["medications"]
        ]  # fmt: skip
        return json.dumps({"summary": "정리했어요.", "medications": meds, "home_care_picks": picks}, ensure_ascii=False)

    return call


def _guide_with(name: str | None, codes: str | None, notes: str | None, call_llm, birth: str) -> dict[str, Any]:
    rx = {
        "prescription_id": 1,
        "prescription_date": "2026-12-03",
        "diagnosis_user_input": name,
        "diagnosis_extracted": codes,
        "symptom_notes": notes,
    }
    return service.generate_guide({"birth_date": birth}, rx, MEDS, references={}, call_llm=call_llm)


@pytest.mark.parametrize("birth", ["2026-10-01", "2023-06-01", "2016-01-01"])  # 2개월, 3세, 10세
@pytest.mark.parametrize(
    ("name", "codes"),
    [("감기", "J069"), ("중이염, 장염", None), ("폐렴", "J189"), ("수족구병", "B084"), (None, "J30"), (None, None)],
)
def test_warning_signs_do_not_depend_on_llm_picks_or_symptoms(name: str | None, codes: str | None, birth: str):
    expected = _guide_with(name, codes, None, _fail, birth)["warning_signs"]  # LLM 없이(fallback) 붙는 위험 신호
    assert expected["go_to_er"] and expected["see_doctor"]
    for notes in SYMPTOM_NOTES:
        for call_llm in (_llm_picks(False), _llm_picks(True), _fail):
            guide = _guide_with(name, codes, notes, call_llm, birth)
            assert guide["warning_signs"] == expected, (notes, call_llm)
            assert len(view.build_danger(guide)) == len(expected["go_to_er"]) + len(expected["see_doctor"])


def test_kdca_see_doctor_pick_is_extra_not_the_warning_card(monkeypatch):
    # 병명 없이 질병분류기호만 있으면(J30) 질병관리청 원문 후보를 쓰고, 그 후보(5806 알레르기)에 see_doctor가 있다.
    # LLM이 1개를 골라도 생활 안내에만 들어가고, 위험 신호 카드는 고르지 않았을 때와 같다.
    # 질병관리청 원문의 병원에 가야 할 때(see_doctor)는 LLM이 고르지 않아도 최대 3개까지 생활 안내에 남는다
    # (생활 안내 품질 개선 12-21: 안전 문장이 LLM 선택에 따라 빠지지 않게).
    # J30은 쉬운 병명('알레르기 비염')으로 천식·비염 템플릿을 쓰므로 쉬운 병명 표를 비워 원문 길을 본다.
    # (J300은 상속을 막은 코드라 위 코드 J30의 문서를 받지 않는다: 질병관리청 문서 연결표 검수 12-11)
    monkeypatch.setattr("app.services.diagnosis_code_names.load_easy_names", lambda: {})
    picked = _guide_with(None, "J30", "콧물이 나요", _llm_picks(True), "2023-06-01")
    none = _guide_with(None, "J30", "콧물이 나요", _llm_picks(False), "2023-06-01")
    assert picked["home_care"]["template_id"].startswith("KDCA-")
    life = {s["key"]: s["items"] for s in picked["home_care"]["sections"]}
    life_none = {s["key"]: s["items"] for s in none["home_care"]["sections"]}
    assert 1 <= len(life.get("see_doctor", [])) <= 3
    assert life_none.get("see_doctor") == life["see_doctor"]
    assert picked["warning_signs"] == none["warning_signs"]


def test_no_antibiotic_assumption_in_templates():
    assert not [t for t in _template_sentences() if "항생제를 먹이기" in t]


@pytest.mark.parametrize(
    ("code", "disease", "item_id"),
    [("J18", "pneumonia", "pn.abx_3d"), ("H669", "otitis", "om.abx_2to3d")],
)
def test_followup_sentences_do_not_assume_antibiotic(code, disease, item_id):
    warnings = _guide(None, code)["warning_signs"]["see_doctor"]
    sentence = _text(disease, item_id)
    assert sentence in warnings
    assert "약을 먹이기" in sentence
    assert not any("항생제를 먹이기" in t for t in warnings)


def test_otitis_life_guide_does_not_assume_antibiotic():
    care = _guide("중이염", "H669")["home_care"]
    items = {i["template_item_id"]: i["text"] for s in care["sections"] for i in s["items"]}
    assert not any("항생제를 먹이기" in t for t in items.values())
    assert items["om.course.abx"] == "항생제를 처방받았다면 증상이 나아 보여도 받은 기간 동안 끝까지 먹여야 해요."
    assert "약을 먹이기" in items["om.course.recheck"]


# 원문이 정밀 검사가 필요할 수 있다고만 해서 진료 필요 칸에 둔다 (12-25)
NECK_NERVE = "마비나 저림 같은 신경 증상이 있을 때"


@pytest.mark.parametrize(
    ("name", "codes"),
    [
        ("목 염좌", None),
        ("경추 염좌", None),
        ("경부 염좌", None),
        ("목과 발목 염좌", None),
        (None, "S134"),
        (None, "S13.6"),
        (None, "S136,S934"),
    ],
)
def test_neck_sprain_adds_nerve_warning(name, codes):
    guide = _guide(name, codes)
    assert NECK_NERVE in guide["warning_signs"]["see_doctor"]
    assert NECK_NERVE not in guide["warning_signs"]["go_to_er"]
    assert any(s["id"] == "KDCA_SPINE" for s in guide["sources"])


@pytest.mark.parametrize(
    ("name", "codes"),
    [("발목 염좌", None), ("목감기", None), ("어깨 염좌", None), ("목 염좌 아님, 발목 염좌", None), (None, "S934")],
)
def test_other_diagnoses_have_no_neck_nerve_warning(name, codes):
    assert NECK_NERVE not in _guide(name, codes)["warning_signs"]["see_doctor"]
