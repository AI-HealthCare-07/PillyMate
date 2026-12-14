"""함께 처방된 약의 병용 금기 안내 (combination_notice)와 '질환 환자 : 세부 병명' 금기 (taboo_notice)."""

import pytest

from app.services.guide import combination_notice as cn
from app.services.guide import taboo_notice as tn

LONG = (
    "2. 다음 환자에는 투여하지 말 것: 1) 과민반응 환자 2) 이 약과 많은 CYP3A4 기질의 병용투여는 금기이다. 구체적인 병용 금기 약물은 다음과 같다. "
    "진통제: 메타돈 항균제: 텔리트로마이신(중증의 신장애 환자) 진정제: 루라시돈, 경구 미다졸람, 피모짓 항히스타민제: 아스테미졸, 미졸라스틴, "
    "테르페나딘 칼슘채널차단제: 베프리딜, 펠로디핀, 레르카니디핀, 니솔디핀 심혈관계 약물: 이바브라딘, 라놀라진 소화기계 약물: 시사프라이드, 돔페리돈 지질조절제: 로바스타틴, 심바스타틴 면역억제제: 보클로스포린 비뇨기계 약물: 아바나필, 다폭세틴, 솔리페나신(중증의 신장애 환자)"
)


def test_long_list_keeps_the_prescribed_name():
    quote, ask, _ = cn.find(LONG, {"돔페리돈"}, "ORAL")
    assert quote == "이 약과 많은 CYP3A4 기질의 병용투여는 금기이다. … 소화기계 약물: … 돔페리돈"
    assert ask == cn.ASK


def test_condition_of_that_drug_is_kept():
    quote, ask, _ = cn.find(LONG, {"텔리트로마이신"}, "ORAL")
    assert quote.endswith("텔리트로마이신(중증의 신장애 환자)")
    assert ask == cn.ASK_CONDITION


def test_route_in_the_text_must_match():
    assert cn.find(LONG, {"미다졸람"}, "INJECTION") is None
    assert "경구 미다졸람" in cn.find(LONG, {"미다졸람"}, "ORAL")[0]
    assert cn.find("1) 케토코나졸을 투여받고 있는 환자", {"케토코나졸"}, "EXTERNAL")[1] == cn.ASK_ROUTE


def test_dose_condition_is_quoted_and_not_lent_to_other_drugs():
    text = (
        "1) 다음의 약을 투여받고 있는 환자: - 이 약을 1일 당 400 mg 이상 반복 투여 받고 있는 환자에게 테르페나딘과의 병용 "
        "- QT 간격 연장 시키는 피모짓, 퀴니딘과의 병용"
    )
    quote, ask, _ = cn.find(text, {"테르페나딘"}, "ORAL")
    assert "400 mg 이상" in quote and ask == cn.ASK_CONDITION
    quote, ask, _ = cn.find(text, {"피모지드"}, "ORAL")  # 표기가 달라도 같은 성분
    assert "400" not in quote and ask == cn.ASK


@pytest.mark.parametrize(
    "text, name",
    [
        ("1) 아스피린에 대하여 천식, 두드러기, 알레르기 반응 병력이 있는 환자", "아스피린"),
        ("1) 페니실린계 항생제에 과민반응 환자(아목시실린과 병용요법 시)", "아목시실린"),
        ("1) 테르페나딘을 투여 받고 있는 환자(클래리트로마이신과 병용 시에 한함.)", "클래리트로마이신"),
        ("1) 레보도파 또는 도파민효능제 병용투여 환자", "도파민"),
        ("1) 이 약은 포도당-갈락토오스 흡수장애 환자에게 투여하면 안 된다.", "포도당"),
    ],
)
def test_same_name_alone_is_not_a_contraindication(text, name):
    assert cn.find(text, {name}, "ORAL") is None


def _card(mid, cautions):
    return {"medication_id": mid, "cautions": cautions}


def test_both_cards_name_the_pair_and_nothing_is_dropped(monkeypatch):
    meds = [
        {"medication_id": 1, "name": "가나정", "route": "ORAL", "ingredient": "이트라코나졸"},
        {"medication_id": 2, "name": "다라시럽", "route": "ORAL", "ingredient": "돔페리돈"},
    ]
    monkeypatch.setattr(cn, "_ingredients", lambda m: {m["ingredient"]})
    monkeypatch.setattr(tn, "full_contraindication", lambda m: LONG if m["medication_id"] == 1 else "")
    guide = {"medications": [_card(1, ["알레르기 금기", "나", "다", "라"]), _card(2, ["가"])]}
    found = cn.apply_prescribed_combinations(guide, meds, keep_first={1})
    a, b = (c["cautions"] for c in guide["medications"])
    assert set(found) == {1, 2}
    assert a[0] == "알레르기 금기" and "다라시럽(돔페리돈)과 관련된 금기" in a[1] and len(a) == 4
    assert all(x in " ".join(a) for x in "나다라")
    assert b[0].startswith("이 약(돔페리돈)과 관련된 금기가 함께 처방된 가나정(이트라코나졸)의") and b[1] == "가"


def test_unrelated_drugs_are_left_alone(monkeypatch):
    meds = [{"medication_id": i, "name": n, "ingredient": n} for i, n in ((1, "이트라코나졸"), (2, "암브록솔"))]
    monkeypatch.setattr(cn, "_ingredients", lambda m: {m["ingredient"]})
    monkeypatch.setattr(tn, "full_contraindication", lambda m: LONG)
    guide = {"medications": [_card(2, ["가"])]}
    assert cn.apply_prescribed_combinations(guide, meds, set()) == {} and guide["medications"][0]["cautions"] == ["가"]


def test_disease_with_detail_list_keeps_names_and_exception():
    text = (
        "1) 중증 심혈관계 질환 환자 : 중증 고혈압, 심부전, 부정맥 및 이온채널 기능장애 환자 "
        "2) 뇌혈관 질환 환자 : 뇌동맥류, 뇌졸중, 위험인자를 지닌 환자(편마비성 뇌성마비 환자는 금기되지 않는다.)"
    )
    conds = [tn.classify(i, 96, [], "정")["condition"] for i in tn.split_items(text)]
    assert conds == [
        "중증 심혈관계 질환(중증 고혈압, 심부전, 부정맥 및 이온채널 기능장애)이 있는 경우",
        "뇌혈관 질환(뇌동맥류, 뇌졸중, 위험인자를 지닌 환자; 편마비성 뇌성마비 환자는 금기되지 않는다)이 있는 경우",
    ]
