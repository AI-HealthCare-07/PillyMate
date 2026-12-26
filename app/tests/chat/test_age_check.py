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
        ("12세 미만 소아가 먹으면 안 되는 약이라 약사에게 확인해 주세요.", 2, "12세 미만"),
        ("12세 미만에게는 먹이면 안 돼요.", 2, "12세 미만"),
        # 나이 기준('미만·이하') 없이 이 아이에게 써도 되는지 묻는 이유 (#302 리뷰, t7rx18 카드)
        ("생후 8개월 아기에게 먹여도 되는지 약사에게 확인해 주세요.", 8, "이 나이의"),
        ("소아에게는 복용하지 않도록 정해져 있어요. 아이 나이에 맞는지 약사에게 꼭 확인해 주세요.", 8, "이 나이의"),
        ("소아에게 먹이는 것이 맞는지 약사에게 확인해 주세요.", 53, "이 나이의"),
        ("소아는 과민반응이나 활동항진이 나타날 수 있어요.", 48, None),
        ("영유아에게 쓸 때는 사용법을 정확히 익혀 상태를 잘 살펴봐요.", 11, None),
        ("아이가 해당하는지 모르면 먹이기 전에 약사에게 확인해 주세요.", 8, None),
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


def test_check_whether_it_is_ok_counts_as_check_first():
    reply = "먹여도 되는지 약사에게 먼저 확인해 주세요. 씨펜액은 1회 1mL예요."
    assert age_check_note(_context("생후 2개월"), "씨펜액 먹여도 돼요?", reply, "medication_use", "") == ""


def test_other_medicine_is_not_flagged():
    note = age_check_note(_context("생후 2개월"), "비오플 먹여요?", "비오플은 물에 타서 먹여요.", "medication_use", "")
    assert note == ""


def test_not_repeated_right_after():
    first = age_check_note(_context("생후 2개월"), "씨펜액 먹여요?", DOSE, "medication_use", "")
    assert age_check_note(_context("생후 2개월"), "씨펜액 먹여요?", DOSE, "medication_use", f"{first}\n\n{DOSE}") == ""


def test_urgent_answer_keeps_emergency_note_first():
    question = "씨펜액 먹여요?"
    assert age_check_note(_context("생후 2개월"), question, DOSE, "medication_use", "", urgent=True) == ""


@pytest.mark.parametrize(
    "reply",
    [
        "씨펜액은 1회 1mL를 먹이되, 먹여도 되는지 약사에게 확인해 주세요.",
        "처방한 의사 지시대로 1회 1mL 먹이고, 궁금하면 약사에게 문의하세요.",
        "네, 처방받은 대로 먹여도 되지만 약사에게 한 번 확인해 주세요.",
        "처방받은 약이라 먹여도 되고, 걱정되면 약사에게 물어봐 주세요.",
        "먹여도 돼요, 다만 약사에게 확인해 주세요.",
    ],
)
def test_dose_before_check_in_the_same_sentence(reply):
    """첫 문장에 확인이 있어도 먹이는 법이 먼저면 안내를 붙인다 (#302 리뷰)."""
    assert age_check_note(_context("생후 2개월"), "씨펜액 먹여요?", reply, "medication_use", "").startswith("씨펜액:")


@pytest.mark.parametrize(
    "question", ["약 지금 먹여도 돼요?", "약국에서 받은 약 먹여도 돼요?", "지금 먹여도 돼요?", "이 약은 언제 먹여요?"]
)
def test_question_without_medicine_name(question):
    """약 이름이 질문에도 답에도 없으면 확인이 필요한 처방 약을 모두 알린다 (#302 리뷰)."""
    reply = "처방대로 아침과 저녁에 먹여 주세요."
    assert age_check_note(_context("생후 2개월"), question, reply, "medication_use", "").startswith("씨펜액:")


@pytest.mark.parametrize(
    "question",
    ["집에 있는 약 먹여도 돼요?", "지난 약 또 먹여도 돼요?", "약국에서 산 약 먹여도 돼요?", "타이레놀 먹여도 돼요?"],
)
def test_question_about_other_medicine(question):
    reply = "처방 약이 아니라서 답하기 어려워요."
    assert age_check_note(_context("생후 2개월"), question, reply, "medication_use", "") == ""
