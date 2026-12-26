"""가이드 → 프론트 화면 형식(view.to_view) 변환 테스트. DB·LLM 없이 돈다."""

import json
import re

import pytest

from app.services.guide.generator import TEMPLATE_DIR, for_teen_guide, usable
from app.services.guide.service import generate_guide
from app.services.guide.view import SOURCE_NOTE, build_how_to, short_name, split_source_note, to_view

CHILD = {"birth_date": "2023-04-02", "weight_kg": 16.9, "allergies": "계란"}
PRESCRIPTION = {
    "prescription_id": 1,
    "prescription_date": "2026-11-12",
    "diagnosis_user_input": "감기, 급성 기관지염",
    "symptom_notes": "기침",
}
MEDS = [
    {
        "medication_id": 1,
        "name": "세파클러건조시럽(내복)/60(1)mL/병",
        "dose_per_time": 4.2,
        "unit": "mL",
        "daily_count": 3,
        "total_days": 5,
        "as_needed": False,
        "usage": "1일 3회 식후 30분",
        "route": "ORAL",
        "dosage_form": "DRY_SYRUP",
    },
    {
        "medication_id": 2,
        "name": "지르텍시럽",
        "dose_per_time": 2.5,
        "unit": "mL",
        "daily_count": 1,
        "total_days": 5,
        "as_needed": False,
        "usage": "1일 1회 자기 전",
        "route": "ORAL",
        "dosage_form": "SYRUP",
    },
    {
        "medication_id": 3,
        "name": "세토펜현탁액(아세트아미노펜)",
        "dose_per_time": 5,
        "unit": "mL",
        "daily_count": None,
        "total_days": 3,
        "as_needed": True,
        "max_daily_count": 4,
        "usage": "열날 때 4시간 이상 간격",
        "route": "ORAL",
        "dosage_form": "SYRUP",
    },
]


def no_llm(system: str, user: str) -> dict:
    raise ValueError("offline")


def view(prescription: dict = PRESCRIPTION) -> dict:
    return to_view(generate_guide(CHILD, prescription, MEDS, call_llm=no_llm))


def test_short_name_strips_spec():
    assert short_name("세파클러건조시럽(내복)/60(1)mL/병") == "세파클러건조시럽"
    assert short_name("지르텍시럽") == "지르텍시럽"


def test_frontend_keys():
    v = view()
    for key in (
        "schedule",
        "asNeeded",
        "howTo",
        "life",
        "medTips",
        "allergyNotice",
        "danger",
        "summary",
        "disclaimer",
        "detail",
    ):
        assert key in v
    assert v["title"] == "감기, 급성 기관지염"
    assert v["detail"]["schema_version"] == "0.3"


def test_schedule_slots_and_items():
    schedule = {s["slot"]: s["items"] for s in view()["schedule"]}
    assert list(schedule) == ["아침", "점심", "저녁", "자기 전"]
    assert schedule["아침"] == [["세파클러건조시럽", "4.2mL", "5일"]]
    assert schedule["자기 전"] == [["지르텍시럽", "2.5mL", "5일"]]
    assert all("세토펜" not in i[0] for items in schedule.values() for i in items)  # 필요시 약은 시간표에 없음


def test_as_needed_line():
    line = view()["asNeeded"]
    assert line.startswith("세토펜현탁액: 필요할 때만 1회 5mL.")
    assert "4시간" in line and "하루 4번" in line


def test_how_to_life_danger():
    v = view()
    assert [h["name"] for h in v["howTo"]] == [m["name"] for m in MEDS]
    assert all(h["how"] for h in v["howTo"])
    assert 0 < len(v["life"]) <= 8 and len(v["life"]) == len(set(v["life"]))
    assert any(d.startswith("바로 응급실:") for d in v["danger"])


def test_how_to_has_table_facts_for_regular_and_as_needed():
    """약별 복용법 표 칸 — 필요시 약도 1회 양·하루 최대 횟수가 보여야 한다(일정표에 없어서 비던 문제)."""
    how_to = {h["name"]: h for h in view()["howTo"]}
    regular = how_to["세파클러건조시럽(내복)/60(1)mL/병"]
    assert (regular["dose"], regular["perDay"], regular["days"], regular["asNeeded"]) == ("4.2mL", "3번", "5일", False)
    assert regular["timing"].startswith("아침·점심·저녁")
    prn = how_to["세토펜현탁액(아세트아미노펜)"]
    assert (prn["dose"], prn["perDay"], prn["days"], prn["timing"], prn["asNeeded"]) == (
        "5mL",
        "최대 4번",
        "3일",
        "",
        True,
    )


def test_old_view_is_rebuilt_from_detail():
    from app.services.prescriptions import current_view

    new = view()
    old = {k: v for k, v in new.items() if k != "howTo"} | {
        "schema_version": "fe-1",
        "howTo": [{"name": h["name"], "how": h["how"], "note": h["note"]} for h in new["howTo"]],
    }
    rebuilt = current_view(old)
    assert rebuilt["schema_version"] == new["schema_version"]
    assert all("dose" in h for h in rebuilt["howTo"])
    assert current_view({"schema_version": "fe-1", "howTo": []}) == {"schema_version": "fe-1", "howTo": []}


def test_life_has_no_medicine_tips():
    """생활 습관(life)에는 집에서 돌보기·관리 포인트만, 약 계열 팁은 medTips로 따로 나간다."""
    v = view()
    assert v["schema_version"] == "fe-13"
    assert v["life"] and v["medTips"]
    assert not set(v["life"]) & set(v["medTips"])


def test_life_follows_disease_group():
    cold = view()["life"]
    other = view({**PRESCRIPTION, "diagnosis_user_input": "변비"})["life"]  # 템플릿 없는 질환군(other)
    assert cold != other


def test_interval_tip_skipped_when_prescription_has_interval():
    """세토펜 용법에 '4시간 이상 간격'이 있으므로 숫자가 고정된 일반 간격 문장(4~6시간)은 붙이지 않는다."""
    assert not any("4~6시간 간격" in t for t in view()["medTips"])


def test_allergy_rule_flags_matching_medicine():
    from app.services.guide.generator import allergy_flags

    meds = [
        {"medication_id": 1, "name": "리소짐시럽", "ingredient": None},
        {"medication_id": 2, "name": "오구멘틴시럽", "ingredient": "amoxicillin/clavulanate"},
        {"medication_id": 3, "name": "세토펜현탁액", "ingredient": "acetaminophen"},
    ]
    assert set(allergy_flags(["계란"], meds)) == {1}
    assert set(allergy_flags(["페니실린"], meds)) == {2}
    assert allergy_flags(["우유"], meds) == {}  # 규칙에 없는 조합은 추측하지 않는다


def test_allergy_notice():
    assert view()["allergyNotice"] == "약을 받을 때 약사에게 계란 알레르기가 있다고 알려 주세요."


def danger_for(birth_date: str) -> list[str]:
    child = {**CHILD, "birth_date": birth_date}
    return to_view(generate_guide(child, PRESCRIPTION, MEDS, call_llm=no_llm))["danger"]


def test_danger_signs_follow_age():
    """처방일(2026-11-12) 기준 나이에 맞는 위험 신호만 나온다."""
    school = " ".join(danger_for("2016-05-01"))  # 10세
    assert "생후" not in school and "기저귀" not in school
    assert "축 늘어질 때" in school  # 나이와 상관없는 신호는 그대로

    infant = " ".join(danger_for("2026-09-01"))  # 생후 2개월
    assert "생후 3개월 미만" in infant and "기저귀" in infant
    assert "생후 3~6개월" not in infant


def test_danger_signs_keep_both_levels_for_every_age():
    """스키마상 go_to_er·see_doctor는 1개 이상이어야 한다. 나이로 걸러도 둘 다 남는지 확인."""
    for birth in ("2026-09-01", "2026-06-01", "2023-04-02", "2016-05-01", "2010-01-01"):
        danger = danger_for(birth)
        assert any(d.startswith("바로 응급실:") for d in danger), birth
        assert any(d.startswith("진료 필요:") for d in danger), birth


# ------------------------------------------------------------------ 필요시 약의 복용 간격: 인쇄된 범위를 줄이지 않기


def test_interval_range_text_keeps_printed_range():
    from app.services.guide.merge import interval_hours, interval_range_text

    assert interval_range_text("필요시 4~6시간 간격") == "4~6"
    assert interval_range_text("발열시 4 ~ 6시간 간격, 1일 최대 4회") == "4~6"
    # 범위가 아니면 None (기존 문장을 그대로 쓴다)
    assert interval_range_text("필요시 간격 4시간") is None
    assert interval_range_text("6시간 이상 간격") is None
    assert interval_range_text(None) is None
    # 숫자 칸(min_interval_hours)은 그대로 인쇄된 최소 간격
    assert interval_hours("필요시 4~6시간 간격") == 4


def _guide_with_fever_usage(usage: str) -> dict:
    meds = [{**MEDS[2], "usage": usage}]
    return generate_guide(CHILD, PRESCRIPTION, meds, call_llm=no_llm)


def test_as_needed_line_shows_printed_interval_range():
    """'4~6시간'을 '4시간 넘게'로 줄이면 더 자주 먹여도 되는 것처럼 읽힌다."""
    line = to_view(_guide_with_fever_usage("필요시 4~6시간 간격"))["asNeeded"]
    assert "다음 번까지 4~6시간 띄워 주세요." in line
    assert "4시간 넘게" not in line


def test_as_needed_line_without_range_is_unchanged():
    line = to_view(_guide_with_fever_usage("열날 때 4시간 이상 간격"))["asNeeded"]
    assert "다음 번까지 4시간 넘게 띄워 주세요." in line


def test_new_guide_has_no_today_checklist():
    """오늘 체크리스트는 뺐다: 새 가이드에도 화면 형식에도 없다."""
    guide = _guide_with_fever_usage("필요시 4~6시간 간격")
    assert "today_checklist" not in guide
    assert "checklist" not in to_view(guide)


# ------------------------------------------------------------ 청소년 말투 (#171 리뷰: view.py 안에 있어 pytest가 돌리지 않았다)
def test_teen_guide_uses_self_care_tone_and_keeps_kdca_quote() -> None:
    guide = {
        "child": {"age_band": "청소년"},
        "home_care": {
            "sections": [
                {
                    "key": "home_environment",
                    "items": [
                        {"template_item_id": "cold.humidity", "text": "실내가 건조하지 않게 습도를 조절해 주세요."},
                        {"template_item_id": "kdca.123.1", "text": "충분히 쉬게 해 주세요."},
                    ],
                }
            ]
        },
        "focus_points": [],
        "with_this_medicine": [
            {
                "template_item_id": "abx.finish",
                "text": "증상이 나아 보여도 처방받은 기간 동안 정해진 양을 끝까지 먹이세요.",
            }
        ],
    }
    view = to_view(guide)
    assert view["life"] == ["실내가 건조하지 않게 습도를 조절하세요.", "충분히 쉬게 해 주세요."]
    assert view["medTips"] == ["증상이 나아 보여도 처방받은 기간 동안 정해진 양을 끝까지 먹으세요."]


def test_teen_guide_age_notes_use_self_care_tone() -> None:
    """#201 리뷰: 해열제 몸무게 문장은 227개월까지 나가는데 나이별 주의만 보호자 말투('먹여 주세요')로 남았다."""
    text = "해열제 양은 몸무게에 맞춰 정해요. 처방받은 양대로 먹여 주세요."
    teen = {"child": {"age_band": "청소년"}, "age_notes": [text]}
    assert to_view(teen)["ageNotes"] == ["해열제 양은 몸무게에 맞춰 정해요. 처방받은 양대로 먹으세요."]
    assert to_view({"child": {"age_band": "학령기"}, "age_notes": [text]})["ageNotes"] == [text]


TEEN_MONTHS = (156, 180, 227)  # 만 13세, 15세, 18세 직전
# 바꾼 뒤에도 남으면 안 되는 보호자 말투. 아이 행동을 시키는 말('만지지 않게 하세요')도 본인에게 하는 말로 바꾼다
GUARDIAN_TONE = re.compile(
    r"주세요|먹여|먹이|먹일|굶긴|해 줘|게 해|(만지|비비|씹|보|타|쓰|하|풀)지 않게 하세요|쓰게 하세요|취하게 하세요|아이를|아이와|아이가"
)


def _teen_ok(it: dict) -> bool:
    return not it.get("disabled") and any(usable(it, m) for m in TEEN_MONTHS)


def _walk_tips(o: object, out: dict[str, str]) -> None:
    if isinstance(o, dict):
        if "text" in o and "id" in o and _teen_ok(o):
            out[o["text"]] = o["id"]
        for v in o.values():
            _walk_tips(v, out)
    elif isinstance(o, list):
        for v in o:
            _walk_tips(v, out)


def _teen_reachable_sentences() -> dict[str, str]:
    """청소년에게 나갈 수 있는 템플릿 문장 (생활 안내·관리 포인트·나이별 주의·약 팁). 문장 → id."""
    out: dict[str, str] = {}
    for path in sorted(TEMPLATE_DIR.glob("DATA-REF-006_*.json")):
        d = json.loads(path.read_text(encoding="utf-8"))
        if path.name.endswith("focus.json"):
            out.update(
                {a: it["id"] for items in d["groups"].values() for it in items if _teen_ok(it) for a in it["actions"]}
            )
        else:
            out.update(
                {it["text"]: it["id"] for s in d.get("sections", []) for it in s.get("items", []) if _teen_ok(it)}
            )
            out.update({a["text"]: a["id"] for a in d.get("age_notes", []) if _teen_ok(a)})  # 나이별 주의 (#201 리뷰)
    _walk_tips(json.loads((TEMPLATE_DIR / "DATA-REF-007_med_tips.json").read_text(encoding="utf-8")), out)
    return out


def test_every_teen_sentence_is_in_self_care_tone():
    """#171 리뷰: 일부만 바뀌어 한 화면에 '손을 씻어 주세요'와 '하세요'가 섞였다."""
    texts = _teen_reachable_sentences()
    assert len(texts) > 100
    left = {i: for_teen_guide(t) for t, i in texts.items() if GUARDIAN_TONE.search(for_teen_guide(t))}
    assert left == {}


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ("손으로 눈을 비비거나 만지지 않게 해 주세요.", "손으로 눈을 비비거나 만지지 마세요."),
        ("수건, 세면도구, 침구는 따로 쓰게 해 주세요.", "수건, 세면도구, 침구는 따로 쓰세요."),
        (
            "처방받은 경구수액이 있으면 먹여서 잃은 수분을 채워 주세요.",
            "처방받은 경구수액이 있으면 먹어서 잃은 수분을 채우세요.",
        ),
        ("쉬는 시간을 충분히 주세요.", "충분히 쉬세요."),
        (
            "열이 안 떨어진다고 마음대로 다른 해열제를 번갈아 먹이지 마세요. 아이가 많이 힘들어하면 의사와 먼저 상의하세요. (질병관리청 안내)",
            "열이 안 떨어진다고 마음대로 다른 해열제를 번갈아 먹지 마세요. 많이 힘들면 의사와 먼저 상의하세요. (질병관리청 안내)",
        ),
        (
            "의사가 해열제를 번갈아 먹이라고 했으면 정해 준 간격을 지키세요. (식약처 안내)",
            "의사가 해열제를 번갈아 먹으라고 했으면 정해 준 간격을 지키세요. (식약처 안내)",
        ),
        (
            "실내 온도가 갑자기 바뀌지 않게 해 주세요.",
            "실내 온도가 갑자기 바뀌지 않게 하세요.",
        ),  # 주어가 사람이 아니면 그대로
    ],
)
def test_teen_tone_examples(before: str, after: str):
    assert for_teen_guide(before) == after


def test_teen_guide_eat_word():
    assert for_teen_guide("끝까지 먹이세요.") == "끝까지 먹으세요."


# ------------------------------------------------------------ 청소년 약 카드 말투
# 검수 문서·코드 금기 문장은 보호자 말투('먹이지 않아요')라, 생활 안내만 바꾸던 때는 약 카드에 그대로 남았다
FEED_TONE = re.compile(r"먹여|먹였|먹이|먹일|먹인(?![가-힣])")


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ("이 약에 알레르기가 있었으면 먹이지 않아요.", "이 약에 알레르기가 있었으면 먹지 않아요."),
        ("좋아져도 처방 기간 동안 끝까지 먹여요.", "좋아져도 처방 기간 동안 끝까지 먹어요."),
        ("다른 해열제와 함께 먹이면 안 돼요.", "다른 해열제와 함께 먹으면 안 돼요."),
        ("먹이기 전에 약사에게 물어봐 주세요.", "먹기 전에 약사에게 물어보세요."),
        ("먹이는 동안 술은 피해요.", "먹는 동안 술은 피해요."),
        ("먹이거나 바르기 전에 확인해요.", "먹거나 바르기 전에 확인해요."),
        ("이미 먹인 약이 있으면 알려요.", "이미 먹은 약이 있으면 알려요."),
        ("먹일 때는 물과 함께요.", "먹을 때는 물과 함께요."),
        ("먹였다면 바로 병원에 가요.", "먹었다면 바로 병원에 가요."),
        ("잘 흔들어 주세요.", "잘 흔들어서 쓰세요."),
    ],
)
def test_teen_feed_conjugations(before: str, after: str):
    assert for_teen_guide(before) == after


def _strings(o: object) -> list[str]:
    if isinstance(o, str):
        return [o]
    if isinstance(o, dict):
        return [s for v in o.values() for s in _strings(v)]
    if isinstance(o, list):
        return [s for v in o for s in _strings(v)]
    return []


def test_every_reviewed_drug_sentence_drops_feed_tone():
    """검수 문서(drug_refs.json)의 모든 문장을 바꿔도 '먹이·먹여'가 남지 않는다 (약 카드 주의·부작용 칸에 그대로 들어간다)."""
    from app.services.guide.drug_reference import DEFAULT_PATH

    drugs = json.loads(DEFAULT_PATH.read_text(encoding="utf-8"))["drugs"]
    texts = {t for t in _strings(drugs) if FEED_TONE.search(t)}
    assert len(texts) >= 40  # 문장 수가 줄면 검사 범위가 줄었는지 본다
    assert {t: for_teen_guide(t) for t in texts if FEED_TONE.search(for_teen_guide(t))} == {}


def _card_guide(age_band: str) -> dict:
    return {
        "child": {"age_band": age_band},
        "medications": [
            {
                "medication_id": 1,
                "name": "어린이타이레놀현탁액",
                "dosage_form": "현탁액",
                "route": "내복",
                "dose_text": "10mL",
                "schedule": {"type": "regular", "daily_count": 3, "slots": ["아침", "점심", "저녁"], "total_days": 3},
                "purpose": "열을 내리는 약이에요.",
                "how_to_give": ["잘 흔들어 주세요.", "식후에 먹여요."],
                "cautions": ["아세트아미노펜이 든 다른 해열제·감기약과 함께 먹이지 않아요."],
                "common_side_effects": ["드물게 발진이 생기면 먹이기를 멈춰요."],
                "storage": "실온에 보관해 주세요.",
                "pharmacist_check": {"needed": True, "reason": "다른 해열제를 먹이고 있는지 약사에게 물어봐 주세요."},
            }
        ],
    }


def test_teen_medication_card_uses_self_tone_and_keeps_saved_guide():
    guide = _card_guide("청소년")
    card = to_view(guide)["howTo"][0]
    shown = [card["purpose"], *card["steps"], *card["cautions"], *card["sideEffects"], card["storage"]]
    shown.append(card["pharmacistCheck"])
    assert not [t for t in shown if FEED_TONE.search(t) or "주세요" in t]
    assert card["cautions"] == ["아세트아미노펜이 든 다른 해열제·감기약과 함께 먹지 않아요."]
    assert not FEED_TONE.search(card["note"])  # 예전 화면용 note도 같은 글
    assert guide["medications"][0]["cautions"] == ["아세트아미노펜이 든 다른 해열제·감기약과 함께 먹이지 않아요."]
    assert card["dose"] == "10mL"  # 처방 숫자는 그대로


def test_child_medication_card_keeps_guardian_tone():
    card = to_view(_card_guide("학령기"))["howTo"][0]
    assert card["cautions"] == ["아세트아미노펜이 든 다른 해열제·감기약과 함께 먹이지 않아요."]


UNREVIEWED = "식약처 허가 문서를 쉽게 풀어 쓴 내용이에요. 복용하기 전에 약사에게 확인해 주세요."


@pytest.mark.parametrize(
    ("reason", "rest"),
    [
        (UNREVIEWED, None),  # 원문 요약 이유뿐이면 경고 없음
        (UNREVIEWED.replace("복용하기", "사용하기"), None),  # 외용약 문구
        ("세팔로스포린 알레르기: 금기; 식약처 허가 문서를 쉽게 풀어 쓴 내용이에요", "세팔로스포린 알레르기: 금기"),
        (
            "관련 금기·주의 정보: 페니실린 알레르기(금기) / 확인 필요: 식약처 원문 요약, 계란(첨가제)",
            "관련 금기·주의 정보: 페니실린 알레르기(금기) / 확인 필요: 계란(첨가제)",
        ),
        ("확인 필요: 원문 요약 / 열이 계속 나면 물어보세요", "열이 계속 나면 물어보세요"),
    ],
)
def test_source_reason_moves_to_source_note(reason, rest):
    """식약처 원문 요약 이유는 경고(pharmacistCheck)에서 빼고 출처 안내(sourceNote)로. 다른 이유는 경고에 남는다."""
    assert split_source_note(reason) == (rest, SOURCE_NOTE)


def test_other_reasons_stay_as_warning():
    reason = "이 약의 공식 정보(연령 금기 등)를 찾지 못했어요. 복용하기 전에 약사에게 꼭 확인해 주세요."
    assert split_source_note(reason) == (reason, None)
    assert split_source_note(None) == (None, None)


def test_how_to_card_shows_source_note_instead_of_warning():
    card = {
        "medication_id": 1,
        "name": "디푸루칸건조시럽",
        "purpose": "곰팡이 감염을 치료하는 약이에요",
        "how_to_give": [],
        "pharmacist_check": {"needed": True, "reason": UNREVIEWED},
        "schedule": {"type": "regular", "daily_count": 1, "total_days": 7, "slots": ["아침"]},
        "dose_text": "1회 3mL",
    }
    h = build_how_to([card])[0]
    assert (h["pharmacistCheck"], h["sourceNote"]) == (None, SOURCE_NOTE)
    assert "약사 확인 필요" not in h["note"]
