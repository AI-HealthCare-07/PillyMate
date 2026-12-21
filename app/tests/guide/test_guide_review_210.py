"""PR #210 리뷰: 약 이름의 글자 일부로 제형을 정하던 오탐, 금기 기간과 상관없는 기간 때문에 진료 안내가 지워지던 문제.

약 이름·ATC 코드는 실제 허가 품목(app/data/drug_permit.csv), 금기 원문과 LLM 문장은 만든 글이다.
"""

import csv
import re

import pytest

from app.services.drug_lookup import DRUG_DATA_PATH
from app.services.guide import taboo_notice as tn
from app.services.guide.llm_answer_fixes import fix_llm_answer
from app.services.guide.pharmacy_bag import USAGE_FORM_REASON, usage_form_conflict_reason
from app.services.guide.service import UNREVIEWED_HEADER


def _reason(name, usage, route=None, form=None):
    return usage_form_conflict_reason({"name": name, "usage": usage, "route": route, "dosage_form": form})


@pytest.mark.parametrize(
    ("name", "usage", "route", "form"),
    [
        ("겔포스엠현탁액", "1일 3회 식후 30분 복용", "ORAL", "SYRUP"),
        ("알마겔정", "1일 3회 식후 복용", "ORAL", "TABLET"),
        ("알마겔정", "1일 3회 식후 복용", None, None),  # 경로 칸이 비어도 이름 끝 제형이 정제
        ("겔포스엠", "1일 3회 식후 복용", "EXTERNAL", "ETC"),  # OCR은 제형 말이 없고 '겔'이 든 이름을 외용으로 넣는다
        ("사포겔SR정300밀리그램", "1일 1회 복용", None, None),
        ("겔포스현탁액(인산알루미늄겔)", "1일 3회 복용", None, None),  # 괄호 속 성분 이름은 제형이 아니다
        ("조인트콘드로맥스경구용겔", "1일 1회 복용", "ORAL", None),
        ("삼아세프프로질정", "1일 2회 식후 30분 복용", "ORAL", "TABLET"),
        ("아리페질정10밀리그램", "1일 1회 취침 전 복용", "ORAL", "TABLET"),
        ("카네스텐질정", "1일 1회 질내 삽입", "ORAL", "TABLET"),  # 진짜 질정도 OCR은 ORAL로 넣는다
        ("허가목록에없는질정", "1일 1회 질내 삽입", "ORAL", "TABLET"),  # 어느 쪽인지 모르면 켜지 않는다
        ("허가목록에없는질정", "1일 2회 복용", "ORAL", "TABLET"),
        ("박트리안연고", "1일 2회 환부에 바름", "EXTERNAL", "OINTMENT"),  # '안연고'로 읽히던 피부 연고
    ],
)
def test_correct_usage_is_not_flagged_by_letters_in_the_name(name, usage, route, form):
    assert _reason(name, usage, route, form) is None


@pytest.mark.parametrize(
    ("name", "usage", "route", "form"),
    [
        ("카네스텐질정", "1일 1회 식후 복용", "ORAL", "TABLET"),
        ("케프겔", "1일 3회 식후 복용", "EXTERNAL", "ETC"),
        ("디비겔0.1%겔", "1일 1회 복용", "EXTERNAL", "ETC"),
        ("알마겔정", "환부에 얇게 도포", "ORAL", "TABLET"),
        ("삼아세프프로질정", "1일 1회 질내 삽입", "ORAL", "TABLET"),
        ("제일핫파프(노닐산바닐아미드카타플라스마제)", "환부에 얇게 도포", None, None),  # 제형이 괄호 안에만 있는 파스
        ("후시딘연고", "1일 3회 식후 복용", "ORAL", "OINTMENT"),
        ("타리비드안연고", "1일 3회 식후 복용", "EXTERNAL", "OINTMENT"),
    ],
)
def test_real_mismatch_is_still_flagged(name, usage, route, form):
    assert _reason(name, usage, route, form) == USAGE_FORM_REASON


def test_permit_names_with_gel_or_vaginal_letters():
    """허가 품목 전체: 이름 끝이 먹는 제형이고 질정(ATC G)이 아닌 약에는 '복용'으로 켜지지 않고, 질정에는 모두 켜진다."""
    with open(DRUG_DATA_PATH, encoding="utf-8-sig") as f:
        rows = [(r["ITEM_NAME"], r["ATC_CODE"] or "") for r in csv.DictReader(f)]
    oral_tail = re.compile(r"(?:정|캡슐|현탁액|시럽)(?:\d[\d.,/]*\s*(?:밀리그[램람]|mg))?$")
    stems = [(re.split(r"[(\[]", n)[0].strip(), n, atc) for n, atc in rows if re.search(r"겔|질정", n)]
    oral = [n for s, n, atc in stems if oral_tail.search(s) and not atc.startswith("G") and "분무" not in s]
    vaginal = [n for s, n, atc in stems if "질정" in s and atc.startswith("G")]
    assert len(oral) > 100 and len(vaginal) > 20
    assert [n for n in oral if _reason(n, "1일 2회 식후 복용", "ORAL")] == []
    assert [n for n in vaginal if not _reason(n, "1일 2회 식후 복용", "ORAL")] == []


ROW = {
    "condition": "MAO억제제를 투여중인 경우(MAO억제제 투여 중지 후 최소 14일이 경과한 후 이 약을 투여할 수 있다)",
    "keys": [["MAO억제제"]],
}


@pytest.mark.parametrize(
    "caution",
    [
        "MAO억제제와 함께 먹이지 말고, 3일 넘게 두통이 이어지면 진료를 받아요.",
        "3일 넘게 두통이 이어지면 진료를 받고, MAO억제제와 함께 먹이지 마세요.",
        "MAO억제제와 함께 먹이지 말고, 이 약은 3일 넘게 먹이지 마세요.",
        "MAO억제제를 끊은 지 2주가 안 됐으면 먹이지 말고, 3일 넘게 두통이 이어지면 진료를 받아요.",
        # 다른 금기가 '거나'로 묶였거나, 잘라 내면 앞말이 끝나지 않는 문장은 지우지 않는다
        "MAO억제제를 끊고 14일이 지났거나 녹내장이 있으면 먹이지 마세요.",
        "열이 나면 진료를 받고, MAO억제제를 끊고 14일이 지나면 먹이지 마세요.",
    ],
)
def test_other_advice_in_the_same_sentence_is_kept(caution):
    assert tn.drop_period_conflicts(caution, [ROW]) == caution


def test_only_the_conflicting_clause_is_removed():
    caution = "MAO억제제를 끊고 14일이 지나면 먹이지 말고, 3일 넘게 두통이 이어지면 진료를 받아요."
    assert tn.drop_period_conflicts(caution, [ROW]) == "3일 넘게 두통이 이어지면 진료를 받아요."


def test_sentence_with_only_the_conflict_is_still_dropped():
    assert tn.drop_period_conflicts("MAO억제제를 끊고 14일이 지나면 먹이지 마세요.", [ROW]) == ""


def test_symptom_period_is_not_taken_as_the_taboo_period():
    """진료 안내의 '2주 넘게'를 금기 기간으로 읽으면 코드가 원문 금기를 붙이지 않는다."""
    cond = "A제를 14일 이상 쓰고 있는 경우"
    assert not tn.period_agrees("A제와 함께 먹이지 말고, 2주 넘게 두통이 이어지면 진료를 받아요.", cond, ["A제"])
    assert tn.period_agrees("A제를 2주 넘게 쓰고 있으면 먹이지 말고, 두통이 나면 진료를 받아요.", cond, ["A제"])


PERMIT_TEXT = "MAO억제제를 투여중인 환자(MAO억제제 투여 중지 후 최소 14일이 경과한 후 이 약을 투여할 수 있다.)"


def test_reviewed_case_through_answer_fixes():
    """리뷰 재현 사례: LLM 답을 고치는 경로를 다 거쳐도 진료 안내가 남고, 원문 기간 금기도 함께 나온다."""
    advice = "MAO억제제와 함께 먹이지 말고, 3일 넘게 두통이 이어지면 진료를 받아요."
    raw = {"medications": [{"medication_id": 1, "cautions": [advice], "storage": "실온에 보관해요."}]}
    med = {"medication_id": 1, "name": "시험용가짜약정", "route": "ORAL", "dosage_form": "TABLET"}
    out = fix_llm_answer(
        raw,
        {"birth_date": "2016-12-10", "weight_kg": 30, "allergies": ""},
        {"prescription_id": 1, "prescription_date": "2026-12-15"},
        [med],
        {1: f"{UNREVIEWED_HEADER}\n투여 금기: 1) 녹내장 환자 2) {PERMIT_TEXT}"},
        set(),
    )
    cautions = " ".join(out["medications"][0]["cautions"])
    assert "3일 넘게 두통이 이어지면 진료를 받아요" in cautions, cautions
    assert "최소 14일이 경과한 후" in cautions, cautions
