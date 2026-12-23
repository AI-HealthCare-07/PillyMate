"""006·007·008의 빈 곳을 공식 원문으로 채운 것 (2026-12-11).

- 006 장염: 노로바이러스 등원·등교 기준 (교육부 학교 감염병 매뉴얼 표 3-3).
- 006 중이염·부비동염: 원문에 근거가 없는 빈 칸(등원·외출, 쉬기·잠)은 빼서 보관했다.
- 007: 덱시부프로펜은 이부프로펜 문장('이부프로펜 해열제는 6-8시간 간격')을 받지 않고 자기 계열 팁을 받는다.
  세프디니르·레보세티리진·히드록시진은 이미 있는 항생제·항히스타민제 계열 팁을 받는다.
- 008: 천식·결막염·아토피피부염 위험 신호 (질병관리청 국가건강정보포털).
"""

from __future__ import annotations

import json
from typing import Any

import pytest

from app.services.guide import disease_warnings, generator, service

TEMPLATES = generator.RESOURCE_DIR / "templates"
TIPS = generator.load("DATA-REF-007_med_tips.json")
TABLE = disease_warnings.load_table()


def _fail(_s: str, _u: str) -> str:
    raise ValueError("LLM 없이 기본 가이드")


def _med(i: int, name: str, daily: int = 3) -> dict[str, Any]:
    return {"medication_id": i, "name": name, "dose_per_time": 5, "unit": "mL", "daily_count": daily,
            "total_days": 3, "route": "ORAL", "dosage_form": "시럽", "usage": "식후 30분"}  # fmt: skip


def _guide(diagnosis: str, meds: list[dict], birth: str = "2021-06-01", codes: str | None = None) -> dict[str, Any]:
    rx = {"prescription_id": 1, "prescription_date": "2026-12-11", "diagnosis_user_input": diagnosis,
          "diagnosis_extracted": codes}  # fmt: skip
    return service.generate_guide({"birth_date": birth}, rx, meds, references={}, call_llm=_fail)


def _tip_ids(guide: dict[str, Any]) -> list[str]:
    return [t["template_item_id"] for t in guide["with_this_medicine"]]


# ------------------------------------------------------------------ 006
@pytest.mark.parametrize("path", sorted(TEMPLATES.glob("DATA-REF-006_*.json")), ids=lambda p: p.stem)
def test_no_section_is_left_empty(path):
    data = json.loads(path.read_text(encoding="utf-8"))
    for sec in data.get("sections", []):
        live = [i for i in sec["items"] if not i.get("disabled") and i.get("source") != "TODO_SOURCE"]
        assert live, f"{path.name} {sec['key']}: 가이드에 나올 문장이 없는 칸"


# R11 구토: 질병관리청에 아이용 문서가 없어(연결표 none) 공통 안내만 나가던 병명. 장염 템플릿이 '토해요'와 같은 일을 맡는다.
@pytest.mark.parametrize("name", ["구토", "구토, 설사"])
def test_vomiting_uses_the_enteritis_template(name: str):
    guide = _guide(name, [], codes="R11")
    assert guide["disease_group"] == "enteritis"
    assert guide["home_care"]["sections"]


@pytest.mark.parametrize(("birth", "place"), [("2021-06-01", "어린이집·유치원"), ("2016-06-01", "학교")])
def test_enteritis_daycare_rule_is_the_norovirus_48h_rule(birth: str, place: str):
    sec = next(
        s for s in _guide("노로바이러스 장염", [], birth)["home_care"]["sections"] if s["key"] == "daycare_outing"
    )
    (text,) = [i["text"] for i in sec["items"]]
    assert "48시간" in text and place in text


# ------------------------------------------------------------------ 007
def test_dexibuprofen_gets_its_own_tips_not_the_ibuprofen_interval():
    prn = {**_med(1, "맥시부펜시럽"), "as_needed": True, "daily_count": None, "usage": "열날 때"}
    ids = _tip_ids(_guide("감기", [prn]))
    assert {"dexibu.max", "dexibu.same_family"} <= set(ids)
    assert "ibu.interval" not in ids  # '이부프로펜 해열제는 6-8시간 간격'은 덱시부프로펜 원문 숫자가 아니다


@pytest.mark.parametrize("daily", [3, 4])
def test_dexibuprofen_max_count_is_not_shown_for_a_fixed_schedule(daily: int):
    # #159 리뷰: 하루 3번으로 먹는 처방에 '하루 4회를 넘기지 마세요'가 붙으면 4번까지 먹여도 된다고 읽힌다
    ids = _tip_ids(_guide("감기", [_med(1, "맥시부펜시럽", daily=daily)]))
    assert "dexibu.max" not in ids
    assert "dexibu.same_family" in ids


def test_same_family_sentence_shows_once_with_both_ibuprofen_and_dexibuprofen():
    guide = _guide("감기", [_med(1, "부루펜시럽"), _med(2, "맥시부펜시럽")])
    texts = [t["text"] for t in guide["with_this_medicine"]]
    same = next(t["text"] for t in TIPS["classes"]["antipyretic_ibu"] if t["id"] == "ibu.same_family")
    assert texts.count(same) == 1


ONE_AT_A_TIME = "해열제는 한 번에 한 가지만 먹이세요. (식약처 안내)"
ALTERNATE = "열이 안 떨어진다고 마음대로 다른 해열제를 번갈아 먹이지 마세요. 아이가 많이 힘들어하면 의사와 먼저 상의하세요. (질병관리청 안내)"
ALTERNATE_RX = "의사가 해열제를 번갈아 먹이라고 했으면 정해 준 간격을 지키세요. (식약처 안내)"
SAME_FAMILY = "이부프로펜과 덱시부프로펜은 같은 종류의 약이에요. 함께 먹이거나 번갈아 먹이지 마세요. (식약처 안내)"
FEVER_TIPS = (ONE_AT_A_TIME, ALTERNATE, ALTERNATE_RX, SAME_FAMILY)


@pytest.mark.parametrize(
    ("names", "expected"),
    [
        (["세토펜현탁액"], [ONE_AT_A_TIME, ALTERNATE, ALTERNATE_RX]),
        (["부루펜시럽"], [ONE_AT_A_TIME, ALTERNATE, ALTERNATE_RX, SAME_FAMILY]),
        (["맥시부펜시럽"], [ONE_AT_A_TIME, ALTERNATE, ALTERNATE_RX, SAME_FAMILY]),
        (["세토펜현탁액", "부루펜시럽"], [ONE_AT_A_TIME, ALTERNATE, ALTERNATE_RX, SAME_FAMILY]),
        (["부루펜시럽", "세토펜현탁액"], [ONE_AT_A_TIME, ALTERNATE, ALTERNATE_RX, SAME_FAMILY]),
        (["부루펜시럽", "맥시부펜시럽"], [ONE_AT_A_TIME, ALTERNATE, ALTERNATE_RX, SAME_FAMILY]),
    ],
)
def test_fever_medicine_tips_show_once_in_order(names: list[str], expected: list[str]):
    guide = _guide("감기", [_med(i, name) for i, name in enumerate(names, 1)])
    tips = [t for t in guide["with_this_medicine"] if t["text"] in FEVER_TIPS]
    assert [t["text"] for t in tips] == expected
    assert all(len(t["medicines"]) == len(names) for t in tips[:3])  # 두 계열이 함께면 약 이름은 둘 다
    assert not any(t["template_item_id"].endswith(".switch") for t in guide["with_this_medicine"])
    assert "https://www.korea.kr/multi/visualNewsView.do?newsId=148957155" in {s["url"] for s in guide["sources"]}


@pytest.mark.parametrize(
    ("name", "tip"),
    [("옴니세프세립", "abx.finish"), ("유시락스시럽", "ah.sleepy"), ("휴니즈레보세티리진염산염정", "ah.sleepy")],
)
def test_recognized_ingredients_get_their_class_tip(name: str, tip: str):
    assert tip in _tip_ids(_guide("감기", [_med(1, name)]))


def test_every_class_tip_has_a_known_source():
    for cls, tips in TIPS["classes"].items():
        for t in tips:
            assert t["source"] in TIPS["sources"], (cls, t["id"])


# ------------------------------------------------------------------ 008
@pytest.mark.parametrize(
    ("name", "codes", "disease", "kind", "item_id"),
    [
        ("천식", None, "asthma", "go_to_er", "asthma.cannot_breathe"),
        ("기관지염", "J4590", "asthma", "see_doctor", "asthma.plan_fail"),
        ("유행성 각결막염", None, "conjunctivitis", "see_doctor", "eye.glare_vision"),
        ("아토피 피부염", None, "atopic_dermatitis", "see_doctor", "atopic.infection"),
        ("복통", None, "abdominal_pain", "go_to_er", "abd.appendicitis"),
        ("", "R104", "abdominal_pain", "go_to_er", "abd.appendicitis"),
    ],
)
def test_new_disease_signs_show(name: str, codes: str | None, disease: str, kind: str, item_id: str):
    item = next(i for i in TABLE["diseases"][disease]["warning_signs"][kind] if i["id"] == item_id)
    assert item["text"] in _guide(name, [], codes=codes)["warning_signs"][kind]
    assert TABLE["sources"][item["source"]]["title"].startswith("질병관리청")


# 복통(R10): 생활 안내는 공통 안내만이지만, 창자겹침증 신호는 만 6세까지, 충수염 신호는 나이와 상관없이 붙는다
@pytest.mark.parametrize(("birth", "intussusception"), [("2022-06-01", True), ("2016-06-01", False)])
def test_abdominal_pain_signs_by_age(birth: str, intussusception: bool):
    er = _guide("배가 아파요", [], birth)["warning_signs"]["go_to_er"]
    table = {i["id"]: i["text"] for i in TABLE["diseases"]["abdominal_pain"]["warning_signs"]["go_to_er"]}
    assert table["abd.appendicitis"] in er
    assert (table["ent.belly_pain"] in er) is intussusception


def test_enteritis_with_abdominal_pain_shows_the_shared_sign_once():
    er = _guide("장염, 복통", [], "2022-06-01")["warning_signs"]["go_to_er"]
    text = next(
        i["text"] for i in TABLE["diseases"]["enteritis"]["warning_signs"]["go_to_er"] if i["id"] == "ent.belly_pain"
    )
    assert er.count(text) == 1


# #159 리뷰 확인 2: 처방전에 B084만 있고 병명 칸이 비면 수족구 안내가 붙지 않았다
@pytest.mark.parametrize(
    ("name", "codes", "group"),
    [
        ("", "B084", "hfmd"),
        (None, "B0840", "hfmd"),  # 표에 없는 하위 코드는 위 코드 이름을 물려받는다
        ("열이 나요", "B084", "hfmd"),  # 보호자 입력에 맞는 질환군이 없으면 기호로
        ("중이염", "B084", "otitis_sinusitis"),  # 보호자 입력이 먼저
        ("", "Z29", None),  # 쉬운 병명 표에 없는 코드는 짐작하지 않는다
        ("", None, None),
    ],
)
def test_disease_group_falls_back_to_the_prescription_code(name, codes, group):
    rx = {"diagnosis_user_input": name, "diagnosis_extracted": codes}
    assert (service.disease_groups_for(rx) or [None])[0] == group
    if group == "hfmd" and not name:
        assert _guide("", [], codes=codes)["disease_group"] == "hfmd"


# 이부프로펜·아세트아미노펜 간격 팁도 하루 최대 횟수가 들어 있어 같은 규칙 (#159 리뷰 확인 3과 같은 종류)
@pytest.mark.parametrize(("name", "tip"), [("세토펜현탁액", "apap.interval"), ("부루펜시럽", "ibu.interval")])
def test_antipyretic_interval_tip_only_for_as_needed(name: str, tip: str):
    fixed = _tip_ids(_guide("감기", [_med(1, name, daily=3)]))
    prn = {**_med(1, name), "as_needed": True, "daily_count": None, "usage": "열날 때"}
    assert tip not in fixed
    assert tip in _tip_ids(_guide("감기", [prn]))
