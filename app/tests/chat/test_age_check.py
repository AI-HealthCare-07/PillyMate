"""아이 나이에 써도 되는지 확인이 필요한 약: 먹이는 법보다 확인을 먼저 말한다."""

import pytest

from app.services.chat.age_check import age_check_note, age_limit

DOSE = "씨펜액은 처방 내용대로 1회 1mL를 아침과 저녁에 먹여 주세요. 먹여도 되는지는 약사에게 확인해 주세요."


def _context(age: str, check: str | None = "1세 미만 아기에게 먹여도 되는지 약사에게 확인해 주세요.", **more) -> dict:
    med = {"name": "씨펜액(레보세티리진염산염)", "pharmacist_check": check, "cautions": [], **more}
    return {"child": {"age_text": age}, "medications": [med]}


@pytest.mark.parametrize(
    ("text", "months", "limit"),
    [
        ("1세 미만 아기에게 먹여도 되는지 약사에게 확인해 주세요.", 2, "1세 미만"),
        ("1세 미만에게는 먹이지 않고, 6세 미만에게는 정제가 아닌 액제를 먹여요.", 2, "1세 미만"),
        ("생후 2개월 아기에게 먹여도 되는지, 2세 미만 금기 여부를 확인해 주세요.", 2, "2세 미만"),
        ("6개월 미만 아기에게는 안전성이 확립되지 않아 약사에게 꼭 확인해 주세요.", 2, "6개월 미만"),
        ("허가사항상 12세 이하에게는 쓰지 않는 약이에요.", 150, "12세 이하"),
        # 나이가 지났거나, 써도 되는 약의 용량·제형 이야기
        ("1세 미만에게는 먹이지 않고, 6세 미만에게는 정제가 아닌 액제를 먹여요.", 36, None),
        ("6개월 미만 아기에게는 안전성이 확립되지 않아 약사에게 꼭 확인해 주세요.", 6, None),
        ("만 2세 미만 아이에게 쓰는 약이라 처방 용량과 간격을 한 번 더 확인해 주세요.", 10, None),
        ("6세 미만은 양을 줄여요. 다른 약과 함께 먹이지 마세요.", 24, None),
    ],
)
def test_age_limit(text, months, limit):
    assert age_limit([text], months) == limit


def test_check_comes_first():
    note = age_check_note(_context("생후 2개월"), "씨펜액 지금 먹여도 돼요?", DOSE, "medication_use", "")
    assert note.startswith("씨펜액: 쓰기 전에 약사나 처방한 의사에게 먼저 확인해 주세요.")
    assert "1세 미만" in note


@pytest.mark.parametrize(
    ("context", "reply", "category", "last_bot"),
    [
        (_context("3세"), DOSE, "medication_use", ""),  # 나이가 지남
        (_context("생후 2개월", check=None), DOSE, "medication_use", ""),  # 나이 이야기가 없음
        (_context("생후 2개월", ended_on="2026-12-01"), DOSE, "medication_use", ""),  # 끝난 약
        (_context("생후 2개월"), DOSE, "home_care", ""),
        (
            _context("생후 2개월"),
            "먹이기 전에 약사에게 먼저 확인해 주세요. 씨펜액은 1회 1mL예요.",
            "medication_use",
            "",
        ),
        ({"child": {}, "medications": _context("3세")["medications"]}, DOSE, "medication_use", ""),  # 나이 모름
    ],
)
def test_no_note(context, reply, category, last_bot):
    assert age_check_note(context, "씨펜액 먹여요?", reply, category, last_bot) == ""


def test_other_medicine_is_not_flagged():
    note = age_check_note(_context("생후 2개월"), "비오플 먹여요?", "비오플은 물에 타서 먹여요.", "medication_use", "")
    assert note == ""


def test_not_repeated_right_after():
    first = age_check_note(_context("생후 2개월"), "씨펜액 먹여요?", DOSE, "medication_use", "")
    assert age_check_note(_context("생후 2개월"), "씨펜액 먹여요?", DOSE, "medication_use", f"{first}\n\n{DOSE}") == ""


def test_urgent_answer_keeps_emergency_note_first():
    question = "씨펜액 먹여요?"
    assert age_check_note(_context("생후 2개월"), question, DOSE, "medication_use", "", urgent=True) == ""
