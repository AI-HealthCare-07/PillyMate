"""오늘 확인할 것 4개 상한과 나이별 주의 화면 표시 (개선사항 2절 REQ-GUIDE-002).

- 오늘 확인할 것은 4개까지 (요구사항 3~4개). 관찰 1개는 늘 남고, 복약이 많으면 '그 밖의 약 N가지' 한 줄로 묶는다.
- 필요할 때 먹는 약(먹인 시각 적어 두기)은 앞에 두고, '시간표대로' 묶음 줄에 넣지 않는다 (많으면 따로 묶는다).
- 저장된 예전 가이드(최대 8개)도 화면에서는 4개로 보인다.
- 나이별 주의는 화면(ageNotes)에 나오고, 위험 신호 카드와 같은 문장은 다시 나오지 않는다.
"""

from __future__ import annotations

import json
from typing import Any

import pytest

from app.services.guide import generator as g
from app.services.guide.service import generate_guide
from app.services.guide.view import to_view

FOCUS = json.loads((g.RESOURCE_DIR / "templates" / "DATA-REF-006_focus.json").read_text(encoding="utf-8"))
COMMON = g.load("DATA-REF-006_common.json")


def _focus(*ids: str) -> list[dict]:
    items = {it["id"]: it for group in FOCUS["groups"].values() for it in group}
    return [{"id": i, "actions": items[i]["actions"], "_check": items[i].get("check")} for i in ids]


def _med(name: str, as_needed: bool = False) -> dict[str, Any]:
    if as_needed:
        schedule = {"type": "as_needed", "slots": ["필요할 때"], "min_interval_hours": 4}
    else:
        schedule = {"type": "fixed", "slots": ["아침", "저녁"], "daily_count": 2}
    return {"name": name, "dosage_form": "시럽", "schedule": schedule}


LIFE = _focus("ent.focus.fluid", "ent.focus.eat")


def _texts(items: list[dict]) -> list[str]:
    return [i["text"] for i in items]


# ------------------------------------------------------------------ 오늘 확인할 것
@pytest.mark.parametrize("n_meds", [0, 1, 2, 3, 5, 8])
@pytest.mark.parametrize("band", ["영아", "학령기", "청소년"])
def test_checklist_has_at_most_four_and_always_observe(n_meds: int, band: str):
    meds = [_med(f"약{i}시럽") for i in range(n_meds)]
    items = g.build_checklist(meds, LIFE, band)
    assert 1 <= len(items) <= g.MAX_CHECKLIST
    assert items[-1]["category"] == "관찰"
    assert sum(i["category"] == "관찰" for i in items) == 1


def test_one_medicine_leaves_room_for_two_life_items():
    items = g.build_checklist([_med("약0시럽")], LIFE, "학령기")
    assert [i["category"] for i in items] == ["복약", "생활", "생활", "관찰"]


def test_many_medicines_fold_into_one_line():
    meds = [_med(f"약{i}시럽") for i in range(5)]
    items = g.build_checklist(meds, LIFE, "학령기")
    assert [i["category"] for i in items] == ["복약", "복약", "생활", "관찰"]
    assert items[0]["text"].startswith("약0시럽:")
    assert items[1]["text"] == g.REST_MEDS_CHECK.format(n=4)


def test_as_needed_medicine_is_never_folded():
    meds = [_med(f"약{i}시럽") for i in range(4)] + [_med("해열시럽", as_needed=True)]
    texts = _texts(g.build_checklist(meds, LIFE, "학령기"))
    assert texts[0].startswith("해열시럽: 먹였다면 시각 적어 두기")
    assert texts[1] == g.REGULAR_MEDS_CHECK.format(n=4)  # 정해진 약이 따로 안 보이면 '그 밖의 약'으로 쓰지 않는다


def _schedule_line_meds(texts: list[str]) -> list[str]:
    """'시간표대로' 묶음 줄 (정해진 시간에 먹는 약만 들어가야 한다)."""
    return [t for t in texts if "시간표대로" in t]


@pytest.mark.parametrize("band", ["학령기", "청소년"])
def test_two_as_needed_medicines_stay_out_of_schedule_line(band: str):
    """필요할 때 먹는 약 2개 + 정해진 약 2개: 필요할 때 먹는 약은 약마다 간격과 함께 보이고 '시간표대로' 줄에 없다."""
    meds = [_med("해열시럽", as_needed=True), _med("진통시럽", as_needed=True), _med("기침시럽"), _med("가래시럽")]
    texts = _texts(g.build_checklist(meds, LIFE, band))
    assert len(texts) == g.MAX_CHECKLIST
    assert texts[0].startswith("해열시럽:") and "4시간" in texts[0]
    assert texts[1].startswith("진통시럽:") and "4시간" in texts[1]
    assert texts[2] == g.REGULAR_MEDS_CHECK.format(n=2)  # 정해진 약 2가지만 세고, '그 밖의 약'으로 쓰지 않는다
    assert texts[3] in (g.OBSERVE_CHECK, g.TEEN_OBSERVE_CHECK)


def test_many_as_needed_medicines_fold_into_their_own_line():
    """필요할 때 먹는 약이 자리보다 많으면 따로 묶고, 정해진 약 자리 1개는 남긴다."""
    meds = [_med(f"필요{i}시럽", as_needed=True) for i in range(3)] + [_med("기침시럽")]
    texts = _texts(g.build_checklist(meds, LIFE, "학령기"))
    assert texts[0].startswith("필요0시럽: 먹였다면 시각 적어 두기")
    assert texts[1] == g.REST_AS_NEEDED_CHECK.format(n=2, verb="먹였다면")
    assert texts[2].startswith("기침시럽: 아침·저녁 2번")
    assert not _schedule_line_meds(texts)


def test_only_as_needed_medicines_never_say_schedule():
    meds = [_med(f"필요{i}시럽", as_needed=True) for i in range(5)]
    texts = _texts(g.build_checklist(meds, LIFE, "청소년"))
    assert len(texts) == g.MAX_CHECKLIST
    assert not _schedule_line_meds(texts)
    assert texts[2] == g.REST_AS_NEEDED_CHECK.format(n=3, verb="먹었다면")  # 청소년 말투


def test_old_saved_guide_keeps_as_needed_lines_out_of_schedule_line():
    """예전 가이드는 정해진 약이 먼저 저장돼 있다. 화면에서는 필요할 때 먹는 약을 앞에 두고 '시간표대로'로 묶지 않는다."""
    old = [{"text": f"약{i}: 아침·저녁 2번 먹였나요?", "category": "복약"} for i in range(3)]
    old += [
        {"text": "해열시럽: 먹였다면 시각 적어 두기 (4시간 이상 간격)", "category": "복약"},
        {"text": "진통시럽: 먹였다면 시각 적어 두기 (6시간 이상 간격)", "category": "복약"},
        {"text": "물을 마셨나요?", "category": "생활"},
        {"text": g.OBSERVE_CHECK, "category": "관찰"},
    ]
    view = to_view({"today_checklist": old, "medications": [], "age_notes": []})
    assert view["checklist"] == [
        "해열시럽: 먹였다면 시각 적어 두기 (4시간 이상 간격)",
        "진통시럽: 먹였다면 시각 적어 두기 (6시간 이상 간격)",
        g.REGULAR_MEDS_CHECK.format(n=3),
        g.OBSERVE_CHECK,
    ]


def test_no_medicine_shows_life_items():
    items = g.build_checklist([], LIFE, "학령기")
    assert [i["category"] for i in items] == ["생활", "생활", "관찰"]


def test_limit_checklist_when_only_one_medicine_slot():
    items = [{"text": f"약{i}", "category": "복약"} for i in range(3)] + [{"text": "관찰", "category": "관찰"}]
    assert _texts(g.limit_checklist(items, limit=2)) == [g.ALL_MEDS_CHECK.format(n=3), "관찰"]


def test_old_saved_guide_with_eight_items_shows_four():
    """저장된 예전 가이드(복약 5 + 생활 2 + 관찰 1)도 화면 형식으로 다시 만들 때 4개로 줄인다."""
    old = [{"text": f"약{i}: 아침·저녁 2번 먹였나요?", "category": "복약"} for i in range(5)]
    old += [{"text": "물을 마셨나요?", "category": "생활"}, {"text": "잘 먹었나요?", "category": "생활"}]
    old += [{"text": g.OBSERVE_CHECK, "category": "관찰"}]
    view = to_view({"today_checklist": old, "medications": [], "age_notes": []})
    assert view["checklist"] == [
        "약0: 아침·저녁 2번 먹였나요?",
        g.REST_MEDS_CHECK.format(n=4),
        "물을 마셨나요?",
        g.OBSERVE_CHECK,
    ]


# ------------------------------------------------------------------ 나이별 주의
def test_repeated_age_notes_match_a_warning_sign_exactly():
    """same_as_warning이 붙은 나이별 주의는 그 위험 신호와 나이 조건이 같아야 화면에서 빼도 안전하다."""
    warnings = {w["id"]: w for ws in COMMON["warning_signs"].values() for w in ws}
    repeated = [a for a in COMMON["age_notes"] if a.get("same_as_warning")]
    assert repeated
    for a in repeated:
        w = warnings[a["same_as_warning"]]
        assert (w.get("min_months", 0), w.get("max_months", 227)) == (a["min_months"], a["max_months"]), a["id"]


MEDS = [
    {"medication_id": 1, "name": "타이레놀현탁액", "dose_per_time": 5, "unit": "mL", "daily_count": 3,
     "total_days": 3, "route": "ORAL", "dosage_form": "SYRUP", "usage": "식후 30분"},
]  # fmt: skip


def _fail(_s: str, _u: str) -> str:
    raise ValueError("LLM 없이 기본 가이드")


def _view(birth: str) -> dict[str, Any]:
    rx = {"prescription_id": 1, "prescription_date": "2026-12-03", "diagnosis_user_input": "감기"}
    guide = generate_guide({"birth_date": birth}, rx, MEDS, references={}, call_llm=_fail)
    return to_view(guide)


@pytest.mark.parametrize(("birth", "age"), [("2026-11-01", "1개월"), ("2026-08-01", "4개월"), ("2023-06-01", "3세")])
def test_age_notes_are_shown_without_repeating_danger(birth: str, age: str):
    view = _view(birth)
    weight = next(a["text"] for a in COMMON["age_notes"] if a["id"] == "age.measure_by_weight")
    assert weight in view["ageNotes"], age
    # 위험 신호와 같은 문장은 나이별 주의에 다시 나오지 않고, 위험 신호 카드에는 그대로 있다
    repeated = {a["text"] for a in COMMON["age_notes"] if a.get("same_as_warning")}
    assert not repeated & set(view["ageNotes"]), age
    assert len(view["ageNotes"]) == len(set(view["ageNotes"]))


def test_infant_warning_still_on_danger_card():
    view = _view("2026-11-01")  # 생후 1개월
    under3m = next(w["text"] for w in COMMON["warning_signs"]["go_to_er"] if w["id"] == "er.under3m_fever")
    assert f"바로 응급실: {under3m}" in view["danger"]


# ------------------------------------------------------------------ 새 공통 문장 (꿀·수면 자세·밤·주말·회복 경과)
def _age_text(note_id: str) -> str:
    return next(a["text"] for a in COMMON["age_notes"] if a["id"] == note_id)


def test_new_common_sentences_have_kdca_sources():
    items = [a for a in COMMON["age_notes"] if a["id"] in ("age.honey_under1y", "age.sleep_on_back")]
    items += COMMON["care_access"] + [COMMON["course_note"]]
    assert len(items) == 5
    for it in items:
        src = COMMON["sources"][it["source"]]
        assert src["url"].startswith("https://health.kdca.go.kr/"), it["id"]
        assert it["needs_review"] is True  # 원문과 문장을 맞춰 보기 전 (#115)


@pytest.mark.parametrize(("birth", "infant"), [("2026-11-01", True), ("2026-01-10", True), ("2025-11-01", False)])
def test_honey_and_sleep_notes_only_before_first_birthday(birth: str, infant: bool):
    notes = set(_view(birth)["ageNotes"])  # 처방일 2026-12-03 기준: 1개월, 10개월, 13개월
    assert (_age_text("age.honey_under1y") in notes) is infant
    assert (_age_text("age.sleep_on_back") in notes) is infant


@pytest.mark.parametrize("birth", ["2026-11-01", "2023-06-01", "2012-01-01"])
def test_night_weekend_care_is_shown_with_danger(birth: str):
    view = _view(birth)
    assert view["careAccess"] == [c["text"] for c in COMMON["care_access"]]
    fever = next(s for s in view["sources"] if s["id"] == "KDCA_FEVER")
    assert "진료 안내" in fever["used_for"]


def test_moonlight_hospital_is_explained_with_official_search_link():
    """밤·주말 안내 밑에 달빛어린이병원 설명과, 질병관리청 원문이 안내하는 응급의료포털(E-Gen) 링크가 붙는다."""
    view = _view("2023-06-01")
    about = next(c["text"] for c in COMMON["care_access"] if c["id"] == "care.moonlight_about")
    assert view["careAccess"][-1] == about
    assert view["careLinks"] == [
        {"label": "응급의료포털(E-Gen)에서 문을 연 곳 찾기", "url": "https://www.e-gen.or.kr/"}
    ]


def test_old_saved_guide_without_care_links():
    assert to_view({"today_checklist": [], "medications": [], "age_notes": []})["careLinks"] == []


def test_course_note_follows_usual_recovery_section():
    sections = {s["key"]: s for s in _view("2023-06-01")["detail"]["home_care"]["sections"]}
    course = sections["recovery_course"]["items"]
    assert course[-1]["text"] == COMMON["course_note"]["text"]
    assert sum(i["template_item_id"] == COMMON["course_note"]["id"] for i in course) == 1


def test_course_note_not_on_long_term_care_sections():
    rx = {"prescription_id": 1, "prescription_date": "2026-12-03", "diagnosis_user_input": "아토피피부염"}
    guide = generate_guide({"birth_date": "2023-06-01"}, rx, MEDS, references={}, call_llm=_fail)
    texts = [i["text"] for s in guide["home_care"]["sections"] for i in s["items"]]
    assert COMMON["course_note"]["text"] not in texts  # '보통 이렇게 관리해요' 칸은 기간 이야기가 아니다


def test_old_saved_guide_without_care_access():
    assert to_view({"today_checklist": [], "medications": [], "age_notes": []})["careAccess"] == []


# ------------------------------------------------------------------ 나이대에 맞는 말 (13세에게 '등원'·약 없는 몸무게 문장)
def _guide(birth: str, diagnosis: str, meds: list[dict] = MEDS) -> dict[str, Any]:
    rx = {"prescription_id": 1, "prescription_date": "2026-12-03", "diagnosis_user_input": diagnosis}
    return generate_guide({"birth_date": birth}, rx, meds, references={}, call_llm=_fail)


def _daycare_section(guide: dict[str, Any]) -> dict[str, Any]:
    return next(s for s in guide["home_care"]["sections"] if s["key"] == "daycare_outing")


@pytest.mark.parametrize(
    ("birth", "title", "place", "not_place"),
    [
        ("2026-01-10", "등원·외출", "어린이집·유치원", "학교"),  # 10개월
        ("2021-06-01", "등원·외출", "어린이집·유치원", "학교"),  # 5세
        ("2019-06-01", "등교·외출", "학교", "어린이집"),  # 7세
        ("2013-06-01", "등교·외출", "학교", "어린이집"),  # 13세
    ],
)
@pytest.mark.parametrize("diagnosis", ["감기", "결막염", "장염", "수족구"])
def test_daycare_section_speaks_to_the_childs_age(birth: str, title: str, place: str, not_place: str, diagnosis: str):
    section = _daycare_section(_guide(birth, diagnosis))
    assert section["title"] == title
    texts = [i["text"] for i in section["items"]]
    assert len(texts) == 1 and place in texts[0] and not_place not in texts[0]


def test_llm_sees_the_age_band_section_title():
    seen: list[str] = []

    def capture(_s: str, user: str) -> str:
        seen.append(user)
        raise ValueError("LLM 없이 기본 가이드")

    rx = {"prescription_id": 1, "prescription_date": "2026-12-03", "diagnosis_user_input": "감기"}
    generate_guide({"birth_date": "2013-06-01"}, rx, MEDS, references={}, call_llm=capture)
    assert "등교·외출" in seen[0] and "등원·외출" not in seen[0]


NO_FEVER_MEDS = [
    {"medication_id": 2, "name": "코푸시럽", "dose_per_time": 10, "unit": "mL", "daily_count": 3,
     "total_days": 5, "route": "ORAL", "dosage_form": "SYRUP", "usage": "식후 30분"},
]  # fmt: skip
WEIGHT = next(a["text"] for a in COMMON["age_notes"] if a["id"] == "age.measure_by_weight")


@pytest.mark.parametrize("birth", ["2023-06-01", "2013-06-01"])
def test_weight_dosing_note_only_when_a_fever_medicine_is_prescribed(birth: str):
    assert WEIGHT in _guide(birth, "감기", MEDS)["age_notes"]  # 타이레놀현탁액 = 아세트아미노펜
    assert WEIGHT not in _guide(birth, "감기", NO_FEVER_MEDS)["age_notes"]


def test_dexibuprofen_counts_as_a_fever_medicine():
    meds = [{**NO_FEVER_MEDS[0], "name": "맥시부펜시럽"}]
    assert WEIGHT in _guide("2023-06-01", "감기", meds)["age_notes"]
