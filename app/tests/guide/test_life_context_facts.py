"""생활 안내 위 '확인된 정보'와 회복 기간 문장 (실제 LLM 생성 38개에서 찾은 문제, LLM 호출 없음)."""

import pytest

from app.services.guide.view import COURSE_NOTE_ID, build_life, build_life_context

NOTE = "이가 부러져서 병원에 갔어요"
COURSE = (
    "위 기간은 보통의 경우라 아이에 따라 다를 수 있어요. 나아지지 않거나 새로운 증상이 생기면 다시 진료를 받으세요."
)
TAIL = "나아지지 않거나 새로운 증상이 생기면 다시 진료를 받으세요."


def _guide(**k):
    return {"child": {"age_text": "8세"}, "medications": [{}, {}], "symptoms": [], "status": "ok", **k}


def _labels(ctx):
    return [k["label"] for k in ctx["known"]]


def test_written_note_is_shown_as_written_not_as_confirmed():
    ctx = build_life_context(_guide(symptom_notes=NOTE), "unknown", None)
    assert ctx["written"] == NOTE
    assert ctx["unknown"] == ["병명", "선택한 증상"]
    assert _labels(ctx) == ["나이", "처방 약"]  # 적은 글을 확인된 병명·증상으로 올리지 않는다
    assert ctx["symptoms"] == []


@pytest.mark.parametrize("note", ["천식이 있어요", "간 질환 의심", "심장 수술 병력이 있어요", "눈곱이 생겼어요"])
def test_note_does_not_confirm_current_symptoms(note):
    ctx = build_life_context(_guide(symptom_notes=note), "unknown", None)
    assert ctx["written"] == note
    assert ctx["unknown"] == ["병명", "선택한 증상"]
    assert "고른 증상" not in _labels(ctx)


def test_selected_symptom_and_history_are_shown_separately():
    ctx = build_life_context(_guide(symptom_notes="심장 수술 병력이 있어요", symptoms=["열"]), "symptom", None)
    assert ctx["written"] == "심장 수술 병력이 있어요"
    assert ctx["unknown"] == ["병명"]
    assert {"label": "고른 증상", "value": "열"} in ctx["known"]


@pytest.mark.parametrize("notes", [None, "", "  "])
def test_without_note_symptom_is_unknown(notes):
    ctx = build_life_context(_guide(symptom_notes=notes), "unknown", None)
    assert ctx["written"] is None and ctx["unknown"] == ["병명", "증상"]


def test_code_only_disease_guide_says_which_code():
    g = _guide(basis={"diagnosis_codes": ["S0253"]}, symptom_notes=NOTE)
    ctx = build_life_context(g, "disease", None)
    code = next(k["value"] for k in ctx["known"] if k["label"] == "질병분류기호")
    assert code.startswith("S0253") and ctx["unknown"] == ["병명"] and ctx["written"] == NOTE


def test_unchecked_code_is_not_shown_as_confirmed():
    """basis에는 확인하지 않은 기호도 들어 있다. 병명 미확인 범위에서는 보여 주지 않는다."""
    for scope in ("unknown", "symptom"):
        ctx = build_life_context(_guide(basis={"diagnosis_codes": ["S0253"]}), scope, None)
        assert "질병분류기호" not in _labels(ctx)


def test_typed_diagnosis_with_disease_guide_has_no_context():
    assert build_life_context(_guide(basis={"diagnosis_codes": ["S0253"]}), "disease", "치아외상") is None


def _course(*texts, key="recovery_course"):
    items = [{"template_item_id": f"x.{n}", "text": t, "personal_note": None} for n, t in enumerate(texts)]
    items.append({"template_item_id": COURSE_NOTE_ID, "text": COURSE, "personal_note": None})
    return _guide(home_care={"sections": [{"key": key, "title": "회복 과정", "items": items}]})


def test_period_sentence_is_dropped_when_no_period_is_shown():
    life = build_life(_course("이가 깨져 깨진 면이 드러나면 시릴 수 있어요."))
    assert life == ["이가 깨져 깨진 면이 드러나면 시릴 수 있어요.", TAIL]  # 다시 진료받으라는 말은 남는다


@pytest.mark.parametrize(
    "text",
    [
        "감기 증상은 처음 1~3일에 가장 심하고, 보통 7~10일 정도 이어져요.",
        "부기는 발치 뒤 2~3일에 가장 심하고, 1주일 정도 갈 수 있어요.",
        "이를 고정했다면 보통 완전히 빠졌던 이는 약 2주 고정해요.",
    ],
)
def test_period_sentence_is_kept_when_period_is_shown(text):
    assert build_life(_course(text)) == [text, COURSE]


def test_age_is_not_a_period():
    assert build_life(_course("6개월 미만 아기는 증상이 다르게 보일 수 있어요."))[-1] == TAIL


def test_teen_guide_follows_the_same_rule():
    g = _course("이가 깨져 깨진 면이 드러나면 시릴 수 있어요.")
    g["child"] = {"age_text": "15세", "age_months": 180, "age_band": "청소년"}
    life = build_life(g)
    assert life and not any("위 기간은" in t for t in life)
