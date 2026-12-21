"""금기 기간 조건 보존 회귀 테스트 ('심근경색(3개월 이내)', 'MAO억제제 중단 후 14일'). 문장은 합성이며 실제 품목 검증과 따로 본다."""

import pytest

from app.services.guide import taboo_notice as tn


def _cond(text, form="정제", co=False):
    return tn.classify({"text": text, "co_medication": co}, 72, [], form).get("condition")


@pytest.mark.parametrize(
    ("text", "must"),
    [
        ("심근경색(3개월 이내) 환자", "3개월 이내"),  # 괄호 속 기간이 빠지면 모든 심근경색으로 넓어진다
        ("A억제제를 투여하고 있는 환자(A억제제 투여 중단 후 최소 15일이 경과한 뒤 이 약을 투여해야 한다.)", "15일"),
        ("A억제제를 투여중인 환자(A억제제 투여 중지 후 최소 14일이 경과한 후 이 약을 투여할 수 있다.)", "14일"),
        ("A억제제, B 또는 C를 투여받고 있는 환자(A억제제의 중단 후 2주 이내에 이 약을 투여해서는 안된다.)", "2주 이내"),
        (
            "출혈 소인(최근 6개월 이내에 뇌졸중, 3개월 이내에 외과수술)이 있는 환자(출혈을 조장할 우려가 있다)",
            "6개월 이내",
        ),
    ],
)
def test_period_kept_in_condition(text, must):
    cond = _cond(text)
    assert cond and must in cond


def test_two_different_periods_both_kept():
    cond = _cond("출혈 소인(최근 6개월 이내에 뇌졸중, 3개월 이내에 외과수술)이 있는 환자(출혈을 조장할 우려가 있다)")
    assert "6개월 이내" in cond and "3개월 이내" in cond
    assert "우려" not in cond  # 이유 설명 괄호는 전처럼 뺀다


def test_washout_sentence_after_combination_taboo_kept():
    text = "이 약과 A억제제와의 병용투여는 금기이다. 이 약을 투여하기 전 최소 2 주 전에 A억제제 사용이 중지되어야 한다."
    cond = _cond(text)
    assert cond.startswith("이 약과 A억제제와의 병용투여") and "2 주 전" in cond


def test_period_sentence_about_other_drug_not_attached():
    text = "이 약과 A억제제와의 병용투여는 금기이다. B정 복용 후 2주 이내에는 혈중농도를 확인한다."
    assert _cond(text) == "이 약과 A억제제와의 병용투여"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("중증 간장애 환자", "중증 간장애가 있는 경우"),  # 기간 없는 금기는 그대로
        ("심근경색 환자(5. 상호작용항 참조)", "심근경색이 있는 경우"),  # 숫자가 있어도 기간이 아닌 참조 괄호는 뺀다
        (
            "중증 신장애 환자(크레아티닌청소율 30 mL/min 미만)",
            "중증 신장애(크레아티닌청소율 30 mL/min 미만)가 있는 경우",
        ),
    ],
)
def test_conditions_without_period_unchanged(text, expected):
    assert _cond(text) == expected


WASH = "A억제제를 투여중인 환자(A억제제 투여 중지 후 최소 14일이 경과한 후 이 약을 투여할 수 있다.)"
# 병용 금기는 영문 계열 이름(XYZ)으로 LLM이 말했는지 본다 (이름이 없으면 늘 코드가 붙인다)
COMBO = (
    "이 약과 XYZ 억제제와의 병용투여는 금기이다. 이 약을 투여하기 전 최소 2 주 전에 XYZ 억제제 사용이 중지되어야 한다."
)
ANCH = ["A억제제"]


@pytest.mark.parametrize(
    ("sentence", "same"),
    [
        ("A억제제를 끊은 지 14일이 안 됐으면 이 약을 먹이지 마세요.", True),
        ("A억제제를 끊은 지 2주가 안 됐으면 이 약을 먹이지 마세요.", True),  # 14일 = 2주
        ("A억제제를 끊은 지 2주 이내라면 이 약을 먹이지 마세요.", True),
        ("A억제제를 끊고 14일이 지나면 이 약을 먹이지 마세요.", False),  # 이내 ↔ 이후
        ("A억제제를 끊은 지 14일 이상이면 이 약을 먹이지 마세요.", False),  # 안쪽 ↔ 바깥쪽
        ("A억제제를 끊은 지 4일이 안 됐으면 이 약을 먹이지 마세요.", False),  # 길이가 다름
        ("A억제제를 먹기 시작하고 14일 안에는 이 약을 먹이지 마세요.", False),  # 끊은 때 기준이 아님
        ("A억제제를 먹고 있으면 이 약을 먹이지 마세요.", False),  # 기간이 빠짐
        ("A억제제를 먹고 있거나 B제를 끊은 지 2주가 안 됐으면 이 약을 먹이지 마세요.", False),  # 기간이 다른 약에 걸림
    ],
)
def test_period_must_match_length_direction_and_basis(sentence, same):
    cond = _cond(WASH)
    assert tn.period_agrees(sentence, cond, ANCH) is same


def test_more_and_less_are_different():
    cond = "A제를 14일 이상 쓰고 있는 경우"
    assert tn.period_agrees("A제를 14일 넘게 쓰고 있으면 먹이지 마세요.", cond, ["A제"])
    assert not tn.period_agrees("A제를 14일 미만으로 쓰고 있으면 먹이지 마세요.", cond, ["A제"])


def test_before_dosing_washout_is_not_after_dosing():
    cond = _cond(COMBO)
    anchors = ["XYZ"]
    assert tn.period_agrees("XYZ 억제제를 끊은 지 2주가 안 됐으면 이 약을 먹이지 마세요.", cond, anchors)
    assert not tn.period_agrees("이 약을 먹인 뒤 2주가 지나면 XYZ 억제제와 함께 먹이지 마세요.", cond, anchors)


def test_unknown_direction_in_permit_is_never_taken_as_said():
    cond = "A억제제 투여 14일과 관련된 경우"  # 방향을 알 수 없는 기간
    assert not tn.period_agrees("A억제제를 끊은 지 14일이 안 됐으면 먹이지 마세요.", cond, ANCH)


@pytest.mark.parametrize(
    ("llm", "code_adds"),
    [
        ("XYZ 억제제를 끊은 지 2주가 안 됐으면 이 약을 먹이지 마세요.", False),  # 같은 뜻이면 LLM 문장을 쓴다
        ("XYZ 억제제를 끊고 2주가 지나면 이 약을 먹이지 마세요.", True),  # 반대 방향은 말한 것이 아니다
        ("XYZ 억제제와 함께 먹이지 마세요.", True),  # 기간이 빠짐
    ],
)
def test_combination_taboo_added_unless_llm_said_same_period(llm, code_adds):
    rows = tn.plan([llm], f"투여 금기: 1) {COMBO}", 72, [], "정제", True)["items"]
    row = next(r for r in rows if r.get("combination"))
    assert (not row["already_in_llm"]) is code_adds


def test_conflicting_llm_sentence_dropped_when_code_adds_permit_period():
    row = {"condition": _cond(WASH), "keys": [["A억제제를"]]}
    caution = (
        "A억제제를 끊고 14일이 지나면 이 약을 먹이지 마세요. 어지러우면 진료를 받아요. "
        "A억제제를 끊은 지 2주가 안 됐으면 이 약을 먹이지 마세요. 2주 넘게 열이 나면 진료를 받아요."
    )
    assert tn.drop_period_conflicts(caution, [row]) == (
        "어지러우면 진료를 받아요. A억제제를 끊은 지 2주가 안 됐으면 이 약을 먹이지 마세요. 2주 넘게 열이 나면 진료를 받아요."
    )


def test_rows_without_period_drop_nothing():
    row = {"condition": "중증 간장애가 있는 경우", "keys": [["간장애"]]}
    caution = "간장애가 있으면 3일 이상 먹이지 마세요."
    assert tn.drop_period_conflicts(caution, [row]) == caution


def test_which_drug_was_stopped_matters():
    cond = "이 약 투여 중단 후 14일 이내에 MAO저해제를 투여하는 경우"
    anchors = ["MAO", "MAO저해제"]
    assert tn.period_agrees("이 약을 끊은 지 14일이 안 됐으면 MAO 저해제를 먹이지 마세요.", cond, anchors)
    assert not tn.period_agrees("MAO 저해제를 끊은 지 14일이 안 됐으면 이 약을 먹이지 마세요.", cond, anchors)
    # 끊은 약만 다른 문장은 원문과 반대 뜻이 아니어서 지우지는 않는다
    assert not tn.period_conflict("MAO 저해제를 끊은 지 14일이 안 됐으면 이 약을 먹이지 마세요.", cond, anchors)
