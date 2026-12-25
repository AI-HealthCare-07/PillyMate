"""임신예방프로그램 약의 주의 문장: 만 13세(초경 평균 연령) 이상, 남자아이 제외."""

import pytest

from app.services.guide.pregnancy_program_notice import NOTICE, add_pregnancy_program_notice, is_program_drug
from app.services.guide.service import generate_guide

ACNE = {"medication_id": 1, "name": "니메겐연질캡슐", "route": "내복", "dosage_form": "캡슐"}


def cards(gender, months, med=ACNE, cautions=("a",)):
    guide = {"medications": [{"medication_id": 1, "cautions": list(cautions)}]}
    return add_pregnancy_program_notice(guide, [med], gender, months)["medications"][0]["cautions"]


@pytest.mark.parametrize(
    "gender, months, shown",
    [
        ("FEMALE", 155, False),
        ("FEMALE", 156, True),
        ("FEMALE", 227, True),
        ("MALE", 200, False),
        (None, 155, False),
        (None, 156, True),  # 성별을 고르지 않은 아이는 여자아이일 수 있다
    ],
)
def test_from_thirteen_except_boys(gender, months, shown):
    assert (NOTICE in cards(gender, months)) is shown


@pytest.mark.parametrize(
    "name",
    [
        "니메겐연질캡슐(이소트레티노인)",
        "알리톡연질캡슐10밀리그램",
        "네오티가손캡슐10밀리그램",
        "오르필시럽",
        "데파코트서방정250밀리그램",
    ],
)
def test_program_drugs(name):
    assert is_program_drug({"name": name, "route": "내복"})


@pytest.mark.parametrize(
    "med",
    [
        {"name": "타이레놀정500밀리그람", "route": "내복"},
        {"name": "부루펜정200밀리그램(이부프로펜)", "route": "내복"},
        {"name": "투앤티크림0.025%(트레티노인)", "route": "외용"},
        {"name": "트렉마이겔(이소트레티노인)", "route": "외용"},  # 바르는 약
    ],
)
def test_other_and_topical_drugs_are_skipped(med):
    assert not is_program_drug(med)


def test_full_card_keeps_every_sentence():
    got = cards("FEMALE", 180, cautions=("가.", "나.", "다.", "라."))
    assert got[0] == NOTICE and len(got) == 4
    assert all(w in " ".join(got) for w in ("가.", "나.", "다.", "라."))


@pytest.mark.parametrize("gender, shown", [("FEMALE", True), (None, True), ("MALE", False)])
def test_generate_guide_adds_notice_and_never_sends_gender(gender, shown):
    sent = []

    def llm(system, user):
        sent.append(f"{system}{user}")
        raise ValueError("LLM 없음")

    child = {"birth_date": "2011-01-01", "weight_kg": 50, "allergies": None, "gender": gender}
    rx = {
        "prescription_id": 1,
        "prescription_date": "2026-12-01",
        "diagnosis_user_input": "여드름",
        "symptom_notes": None,
    }
    med = {**ACNE, "dose_per_time": 1, "unit": "캡슐", "daily_count": 1, "total_days": 7}
    guide = generate_guide(child, rx, [med], call_llm=llm)
    assert (NOTICE in guide["medications"][0]["cautions"]) is shown
    assert sent and all("FEMALE" not in t and '"gender"' not in t for t in sent)
    assert "gender" not in guide["child"]
