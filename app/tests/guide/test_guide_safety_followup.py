"""PR #152 추가 리뷰(JR1121-oss, 420fe2a 기준) 회귀 테스트. DB·외부 API 없음.

1 기저질환 메모 인식  2 건너뛰기·두 배 문장  3 금기 조건 문장 문법  4 처방 횟수 문장  5 자살 경고 자리  6 중단 조건 분류 제목
"""

import re

import pytest

from app.services.guide import allergy_class_label as acl
from app.services.guide import final_guards as fg
from app.services.guide import taboo_notice as tn
from app.services.guide.rx_tips import guard as rx_guard
from app.services.guide.unreviewed_drug_reference import UNREVIEWED_HEADER


def _card(cautions=(), how=(), side_effects=(), mid=1):
    return {
        "medication_id": mid,
        "cautions": list(cautions),
        "how_to_give": list(how),
        "common_side_effects": list(side_effects),
        "pharmacist_check": {},
    }


# ------------------------------------------------------------ 1. 기저질환 메모
@pytest.mark.parametrize(
    ("memo", "want"),
    [
        ("기저질환: 간헐적 천명, 야간 기침", []),
        ("기저질환: 간헐적 천명", []),
        ("기저질환: 야간 기침", []),
        ("기저질환: 간 질환", ["간 질환"]),
        ("기저질환: 간질환", ["간 질환"]),
        ("기저질환: 간 기능 이상", ["간 질환"]),
        ("기저질환: 간 질환 없음", []),
        ("기저질환: 간 질환 병력", ["간 질환"]),
        ("기저질환: 신장 질환", ["신장 질환"]),
        ("기저질환: 만성 신장질환", ["신장 질환"]),
        ("기저질환: 만성신부전", ["신장 질환"]),
        ("기저질환: 신장 질환 없음", []),
        ("기저질환: 신장 이식 후", ["신장 이식 병력"]),
        ("기저질환: 심장잡음 없음", []),
        ("기저질환: 심장잡음", ["심장잡음"]),
        ("기저질환: 심장질환 병력", ["심장 질환"]),
        ("기저질환: 가족의 질환 병력", []),
        ("기저질환: 가족력 간 질환", []),
        ("기저질환: 어머니 심장질환", []),
        ("기저질환: 신장 이식 후, 심장잡음 없음", ["신장 이식 병력"]),
        ("기저질환: 간 질환 없음, 천식", ["천식"]),
        ("기저질환: 천식 없음, 신부전", ["신장 질환"]),
        ("기저질환: 간질환·신장질환 없음", []),
        ("기저질환: 간 질환 없고 심부전 있음", ["심장 질환"]),
        ("기저질환: 정신장애", []),
        # 기존 동작 유지
        ("기저질환: 간질", ["경련"]),
        ("기저질환: 천식, 심장 질환", ["천식", "심장 질환"]),
    ],
)
def test_disease_memo_words_negation_and_family(memo, want):
    assert acl.diseases({"symptom_notes": memo}) == want


_KIDNEY_ITEM = {"text": "중증의 신장애 환자에는 신중히 투여할 것", "kind": "주의", "source": "허가 원문 9"}
_LIVER_ITEM = {"text": "중증의 간장애 환자에는 투여하지 말 것", "kind": "금기", "source": "허가 원문 9"}


# 화면의 특이사항 칸에 머리말 없이 적은 글도 질환으로 읽는다 (남은 문제 117)
@pytest.mark.parametrize(
    ("memo", "want"),
    [
        ("천식이 있어요", ["천식"]),
        ("심장 수술 받았어요", ["심장 수술 병력"]),
        ("심장잡음 있대요", ["심장잡음"]),
        ("천식이 있고 열은 없어요", ["천식"]),
        ("천식인데 기침은 없어요", ["천식"]),
        ("천식이 아닌지 걱정돼요", ["천식"]),
        ("기저질환: 천식, 심장잡음 없음. 신부전 있어요", ["천식", "신장 질환"]),
        ("천식은 없어요", []),
        ("천식 검사했는데 아니래요", []),
        ("천식 진단은 안 받았어요", []),
        ("아빠가 천식이 있어요", []),
        # 다른 가족 이야기와 '앓은 적 없어요' (#306 리뷰)
        ("동생이 천식이에요", []),
        ("형이 천식이에요", []),
        ("큰형이 천식이 있어요", []),
        ("사촌이 천식이에요", []),
        ("형은 천식이고 저희 아이는 감기예요", []),
        ("기저질환: 동생 천식", []),
        ("친구가 천식이래요", []),
        ("어린이집 친구들이 천식이에요", []),
        ("친구는 천식인데 얘는 괜찮아요", []),
        ("천식을 앓은 적 없어요", []),
        ("천식이 있었던 적 없어요", []),
        ("천식을 앓지 않았어요", []),
        ("천식이나 경련을 앓은 적 없어요", []),
        ("기저질환: 천식 앓은 적 없음", []),
        # 이 아이의 질환은 그대로 읽는다
        ("천식을 앓은 적 있어요", ["천식"]),
        ("천식으로 입원한 적 없어요", ["천식"]),
        ("동생은 건강하고 아이는 천식이 있어요", ["천식"]),
        ("누나는 괜찮은데 얘는 천식이 있어요", ["천식"]),
        ("형제 중 우리 아이만 천식이 있어요", ["천식"]),
        ("동생이 태어난 뒤 천식이 심해졌어요", ["천식"]),
        ("친구 집에 다녀온 뒤 천식이 심해졌어요", ["천식"]),
        ("친구는 괜찮은데 우리 아이는 천식이 있어요", ["천식"]),
        ("친구는 천식이고 얘도 천식이 있어요", ["천식"]),
        # 다른 사람의 천식을 부정해도 아이의 천식은 그대로 읽는다 (#306 리뷰)
        ("우리 아이는 천식이에요. 친구는 천식이 아니에요", ["천식"]),
        ("우리 아이는 천식이에요, 동생은 천식이 없어요", ["천식"]),
        ("우리 아이는 천식인데 형은 천식이 아니에요", ["천식"]),
        ("천식이 있어요. 친구는 검사했는데 천식이 아니래요", ["천식"]),
        # 아이 이야기의 부정은 앞 문장까지 지운다
        ("천식이 의심된대요. 검사해 보니 천식은 아니래요", []),
        ("친구는 천식인데 우리 아이는 천식이 아니에요", []),
        # '인데' 뒤에 누구인지 다시 말하지 않으면 가족 이야기의 이어짐이다 (#318 리뷰)
        ("엄마가 천식인데 천식이 유전될까 걱정돼요", []),
        ("아빠가 천식인데 천식 유전되나요?", []),
        ("형이 천식인데 집에 천식 약이 있어요", []),
        ("엄마가 천식인데 경련도 한 적 있대요", []),
        ("엄마가 천식인데 천식이 유전될까 우리 아이가 걱정돼요", []),
        ("엄마가 천식인데 우리 아이도 천식이 있어요", ["천식"]),
        ("우리 아이는 천식인데 천식 약을 엄마가 먹여요", ["천식"]),
        ("동생이 감기예요. 천식이 있어요", ["천식"]),
        ("형광등을 보면 경련해요", ["경련"]),
        ("신장 120cm 체중 20kg", []),
        ("위경련이 있었어요", []),
        ("간식을 안 먹어요", []),
        ("어제부터 39도 열이 나요", []),
        (None, []),
    ],
)
def test_disease_words_are_read_from_plain_notes(memo, want):
    assert acl.diseases({"symptom_notes": memo}) == want


def _followup(memo, items, monkeypatch, cautions=()):
    monkeypatch.setattr(acl, "label_items", lambda m: items)
    guide = {"medications": [_card(cautions, mid=41)]}
    return acl.apply_label_followups(guide, {41}, [], [{"medication_id": 41}], {"symptom_notes": memo})["medications"][
        0
    ]


def test_heart_surgery_is_checked_without_calling_it_heart_disease(monkeypatch):
    item = {"text": "심장 질환 환자에는 신중히 투여할 것", "kind": "주의", "source": "허가 원문 9"}
    card = _followup("심장 수술 받았어요", [item], monkeypatch)
    assert (
        "아이의 심장 수술 병력이 이 경우에 해당하는지 먹이기 전에 의사나 약사에게 확인해 주세요." in card["cautions"][0]
    )
    assert card["pharmacist_check"]["needed"] is True


def test_kidney_transplant_history_is_checked_without_calling_it_kidney_disease(monkeypatch):
    card = _followup("기저질환: 신장 이식 후", [_KIDNEY_ITEM], monkeypatch)
    assert "아이의 신장 이식 병력이 이 경우에 해당하는지" in card["cautions"][0]
    assert "신장 질환" not in card["cautions"][0]
    assert card["pharmacist_check"]["needed"] is True


def test_real_liver_disease_warning_is_kept(monkeypatch):
    card = _followup("기저질환: 간 기능 이상", [_LIVER_ITEM], monkeypatch, ["식후에 먹여요."])
    assert card["cautions"][0].startswith("식약처 허가정보") and "간장애" in card["cautions"][0]
    assert card["cautions"][1] == "식후에 먹여요."


def test_wheeze_memo_adds_no_liver_warning(monkeypatch):
    card = _followup("기저질환: 간헐적 천명, 야간 기침", [_LIVER_ITEM], monkeypatch, ["식후에 먹여요."])
    assert card["cautions"] == ["식후에 먹여요."] and not card["pharmacist_check"].get("needed")


# ------------------------------------------------------------ 2. 건너뛰기·두 배 문장
SAFE = [
    "약을 빼먹어도 다음 번에 두 배로 먹이지 마세요.",
    "두 배로 먹이면 안 돼요.",
    "다음번에 두 배로 먹이는 것은 좋지 않아요.",
    "열이 내렸다고 끊어도 괜찮지 않아요.",
    "증상이 좋아져도 임의로 끊으면 안 돼요.",
    "증상이 나아졌다고 마음대로 끊어도 되는 약이 아니에요.",
]
DANGER = [
    "약을 빼먹으면 다음번에 두 배로 먹여요.",
    "약을 빼먹었으니 두 배로 먹여도 돼요.",
    "열이 내리면 마음대로 끊어도 돼요.",
    "증상이 좋아지면 임의로 복용을 중단해도 괜찮아요.",
]


@pytest.mark.parametrize("fld", ["how_to_give", "cautions"])
def test_skip_guard_keeps_do_not_skip_or_double_sentences(fld):
    g = {"medications": [_card(**{"cautions" if fld == "cautions" else "how": list(SAFE)})]}
    fg.skip_guard(g, {1: {"as_needed": False}})
    assert g["medications"][0][fld] == SAFE


@pytest.mark.parametrize("sentence", DANGER)
def test_skip_guard_removes_skip_or_double_advice(sentence):
    g = {"medications": [_card([sentence, "식후에 먹여요."])]}
    fg.skip_guard(g, {1: {"as_needed": False}})
    assert g["medications"][0]["cautions"] == ["식후에 먹여요."]


def test_skip_guard_mixed_sentences_in_one_item():
    g = {"medications": [_card(["열이 내리면 마음대로 끊어도 돼요. " + SAFE[0], "빼먹어도 괜찮으니 걱정하지 마세요."])]}
    fg.skip_guard(g, {1: {"as_needed": False}})
    # 부정 낱말('마세요')이 있어도 '괜찮으니'(허락)가 앞서면 지운다
    assert g["medications"][0]["cautions"] == [SAFE[0]]


def test_prohibition_in_the_same_clause_counts_but_not_in_another_clause():
    keep = [
        "중간에 빠뜨렸다면 다음 식사 때 한 번에 두 번분을 먹지 말고 원래 시간에 맞춰 먹어요.",  # 저장된 실제 LLM 문장
        "약을 빼먹어도 두 번 먹이지 말고 다음 시간에 먹여요.",
    ]
    drop = ["두 배로 먹이고, 다른 약은 먹이지 마세요.", "빼먹어도 되지만 마음대로 늘리지 마세요."]
    g = {"medications": [_card(keep + drop)]}
    fg.skip_guard(g, {1: {"as_needed": False}})
    assert g["medications"][0]["cautions"] == keep


def test_skip_guard_keeps_label_stop_conditions():
    keep = [
        "발진이 생기면 먹이기를 멈추고 의사와 상의해 주세요.",
        "숨이 차거나 얼굴이 부으면 바로 복용을 중단하고 진료를 받아요.",
    ]
    g = {"medications": [_card(keep)]}
    fg.skip_guard(g, {1: {"as_needed": False}})
    assert g["medications"][0]["cautions"] == keep


def test_double_dose_advice_is_removed_even_for_as_needed_drug():
    g = {"medications": [_card(["열이 나면 두 배로 먹여요.", "열이 없으면 먹이지 않아도 돼요."])]}
    fg.skip_guard(g, {1: {"as_needed": True}})
    assert g["medications"][0]["cautions"] == ["열이 없으면 먹이지 않아도 돼요."]


def test_empty_how_to_give_uses_prescription_numbers_not_the_removed_sentence():
    g = {"medications": [_card(how=["열이 내리면 먹이지 않아도 돼요."])]}
    fg.apply_final_guards(g, [{"medication_id": 1, "daily_count": 3, "route": "내복"}], {})
    assert g["medications"][0]["how_to_give"] == ["하루 3번, 처방받은 대로 먹여요."]


def test_empty_how_to_give_without_prescription_numbers_invents_no_numbers():
    g = {"medications": [_card(how=["열이 내리면 먹이지 않아도 돼요."])]}
    fg.apply_final_guards(g, [{"medication_id": 1, "route": "내복"}], {})
    how = g["medications"][0]["how_to_give"]
    assert how and not re.search(r"\d", " ".join(how)) and "않아도" not in " ".join(how)
    assert "약사" in how[0]


# ------------------------------------------------------------ 3. 금기 조건 문법
@pytest.mark.parametrize(
    ("src", "want"),
    [
        (
            "QTc와 같은 심장전도 간격 연장을 보이는 환자, 전해질 불균형(저칼륨혈증, 고칼륨혈증, 저마그네슘혈증)을 보이는 환자, "
            "심부전과 같은 심장 기저질환 환자(4. 일반적 주의항 참조)",
            "QTc와 같은 심장전도 간격 연장을 보이거나 전해질 불균형(저칼륨혈증, 고칼륨혈증, 저마그네슘혈증)을 보이거나 심부전과 같은 심장 기저질환이 있는 경우",
        ),
        (
            "MAO억제제(항우울제, 정신병치료제, 감정조절제, 항파킨슨제 등)를 복용하고 있거나 복용을 중단한 후 2주 이내의 환자",
            "MAO억제제(항우울제, 정신병치료제, 감정조절제, 항파킨슨제 등)를 복용하고 있거나 복용을 중단한 후 2주 이내인 경우",
        ),
        ("디설피람을 투여한지 2주 이내의 환자", "디설피람을 투여한지 2주 이내인 경우"),
        ("혼수상태의 환자", "혼수상태인 경우"),
        ("이 약에 과민반응이 있거나 불내성인 환자", "이 약에 과민반응이 있거나 불내성인 경우"),
        ("설폰아미드에 대해 알레르기 반응을 보이는 환자", "설폰아미드에 대해 알레르기 반응을 보이는 경우"),
        (
            "뇌전증 환자, 조병 상태 및 조울병의 조병 단계의 환자",
            "뇌전증이 있거나 조병 상태 및 조울병의 조병 단계인 경우",
        ),
        (
            "이미 심부전으로 진단되었거나 심부전으로 의심되는 환자 또는 이뇨제 치료가 필요하며 수분 과부하와 관련된 기타 증상 및 "
            "그러한 증상의 병력을 지닌 환자",
            "이미 심부전으로 진단되었거나 심부전으로 의심되거나 이뇨제 치료가 필요하며 수분 과부하와 관련된 기타 증상 및 "
            "그러한 증상의 병력을 지닌 경우",
        ),
        # 이미 자연스러운 문장은 그대로
        ("중등도 ~ 중증의 간장애 환자(11. 기타항 참조)", "중등도 ~ 중증의 간장애가 있는 경우"),
        # 괄호 속 구체 예(위장관출혈·폐쇄·천공)를 지우면 무엇이 위험한지 알 수 없어 남긴다 (기존 기대값 변경)
        (
            "위운동 촉진이 위험한 환자(위장관출혈, 기계적 폐쇄증 또는 천공이 있는 환자)",
            "위운동 촉진이 위험한 경우(위장관출혈, 기계적 폐쇄증 또는 천공)",
        ),
        ("이 약의 성분에 과민반응 또는 그 병력이 있는 환자", "이 약의 성분에 과민반응 또는 그 병력이 있는 경우"),
        ("천식 환자와 신부전 환자", "천식이 있거나 신부전이 있는 경우"),
        ("강력한 CYP3A4 저해제를 병용투여중인 환자(5. 상호작용항 참조)", "강력한 CYP3A4 저해제를 병용투여중인 경우"),
        ("에피네프린을 투여 중인 환자", "에피네프린을 투여 중인 경우"),
        ("과당 불내성의 유전적 소인을 가진 환자", "과당 불내성의 유전적 소인을 가진 경우"),
    ],
)
def test_taboo_condition_grammar_keeps_original_condition(src, want):
    assert tn._condition(src, "시럽") == want


@pytest.mark.parametrize(
    ("item", "example"),
    [
        ("전해질 불균형 환자(저칼륨혈증, 고칼륨혈증)", "(저칼륨혈증, 고칼륨혈증)"),
        ("전해질 불균형(예: 저칼륨혈증, 고칼륨혈증)이 있는 환자", "(예: 저칼륨혈증, 고칼륨혈증)"),
        (
            "MAO억제제(항우울제, 정신병치료제 등)를 투여 중인 환자",
            "(항우울제, 정신병치료제 등)",
        ),
        ("베타락탐계(페니실린계, 세펨계) 약물에 과민반응이 있는 환자", "(페니실린계, 세펨계)"),
        ("전해질 불균형(예시: 저칼륨혈증)이 있는 환자", "(예시: 저칼륨혈증)"),
    ],
)
def test_taboo_example_parentheses_are_preserved_in_card(item, example):
    result = tn.plan([], f"투여 금기: 1) {item}", 72, [], "정제", True)
    assert result["items"][0]["class"] == "unknown"
    assert example in result["sentence"]


@pytest.mark.parametrize(
    ("item", "condition"),
    [
        (
            "과당불내성 환자(감미제로 소르비톨, 과당을 함유하고 있음.)(소르비톨, 과당 함유제제에 한함.)",
            "과당불내성이 있는 경우",
        ),
        (
            "고도의 신장해, 고도의 고칼륨혈증이 있는 환자 (신장해, 고칼륨혈증이 악화될 가능성이 있음.)",
            "고도의 신장해, 고도의 고칼륨혈증이 있는 경우",
        ),
    ],
)
def test_taboo_limiting_or_reason_parentheses_are_not_examples(item, condition):
    result = tn.plan([], f"투여 금기: 1) {item}", 72, [], "시럽", True)
    assert result["items"][0]["class"] == "unknown"
    assert result["add"] == [condition]
    assert result["sentence"] == tn.render([condition], True)


@pytest.mark.parametrize(
    "text",
    [
        "소르비톨, 과당 함유제제에 한함.",
        "A, B에 한한다",
        "A, B 제외",
        "신장해, 고칼륨혈증이 악화될 가능성이 있음.",
        "예: A, B에 한함",
        "예: A, B 참고",
    ],
)
def test_taboo_example_predicate_rejects_non_examples(text):
    assert not tn._is_examples(text)


def test_taboo_sentence_for_domperidone_like_item_reads_naturally():
    cond = tn._condition(
        "QTc와 같은 심장전도 간격 연장을 보이는 환자, 전해질 불균형(저칼륨혈증)을 보이는 환자, 심부전과 같은 심장 기저질환 환자",
        "시럽",
    )
    s = tn.render([cond], True)
    assert "보이는이" not in s and "이내의가" not in s
    assert s.startswith("QTc와 같은 심장전도 간격 연장을 보이거나") and "먹이지 마세요" in s


# ------------------------------------------------------------ 4. 처방 횟수 문장
_TIPS = {"classes": {}, "ingredient_to_class": {}}


def _rx(how, med, cautions=()):
    guide = {"medications": [{"medication_id": 41, "how_to_give": list(how), "cautions": list(cautions)}]}
    guide["with_this_medicine"] = []
    return rx_guard(guide, [{"medication_id": 41, **med}], _TIPS, lambda ing, table: [])["medications"][0]


@pytest.mark.parametrize(
    ("how", "med", "want"),
    [
        (["하루 2번 먹여요."], {"daily_count": 3}, ["하루 3번, 처방받은 대로 먹여요."]),
        (["하루 3번 먹여요."], {"daily_count": 2}, ["하루 2번, 처방받은 대로 먹여요."]),
        (["하루 1번 먹여요."], {"daily_count": 1}, ["하루 1번 먹여요."]),
        (["하루 3번, 식후에 먹여요."], {"daily_count": 3}, ["하루 3번, 식후에 먹여요."]),
        (
            ["하루 2번 먹여요.", "식후 30분에 먹여요."],
            {"daily_count": 3},
            ["하루 3번, 처방받은 대로 먹여요.", "식후 30분에 먹여요."],
        ),
        (["하루 2번 먹여요. 식후에 먹여요."], {"daily_count": 3}, ["하루 3번, 처방받은 대로 먹여요. 식후에 먹여요."]),
        (["하루 2번 먹여요.", "하루 4번 먹여요."], {"daily_count": 3}, ["하루 3번, 처방받은 대로 먹여요."]),
        # 필요할 때 먹는 약: 처방 최대 횟수 안이면 그대로, 넘으면 최대 횟수 문장 (고정 횟수로 바꾸지 않음)
        (["열이 날 때 하루 최대 4번까지 먹여요."], {"as_needed": True, "max_daily_count": 4}, None),
        (
            ["하루 최대 6번까지 먹여요."],
            {"as_needed": True, "max_daily_count": 4},
            ["필요할 때만, 하루 최대 4번까지 처방받은 대로 먹여요."],
        ),
        # 하루 3번 처방에 상한 문장(최대 4회)은 충돌 아님
        (["하루 3번 먹여요.", "하루 최대 4회까지 먹일 수 있어요."], {"daily_count": 3}, None),
        # 처방 숫자가 없으면 지어내지 않음
        (["하루 2번 먹여요."], {}, None),
        # 처방이 일반 상한보다 많아도 카드의 처방 숫자는 바꾸지 않음
        (["하루 4번 먹여요."], {"daily_count": 4}, None),
    ],
)
def test_card_count_follows_prescription_regardless_of_sentence_count(how, med, want):
    out = _rx(how, {"route": "내복", **med})["how_to_give"]
    assert out == (how if want is None else want)


def test_interval_sentence_follows_prescription():
    out = _rx(["4시간 간격으로 먹여요."], {"as_needed": True, "max_daily_count": 4, "usage": "6시간 간격"})
    assert out["how_to_give"] == ["필요할 때만, 6시간 이상 간격을 두고 하루 최대 4번까지 처방받은 대로 먹여요."]


def test_wrong_count_clause_is_removed_but_safety_clause_is_kept():
    out = _rx(["하루 2번 먹이고, 발진이 생기면 바로 멈추고 약사에게 알려 주세요."], {"daily_count": 3})["how_to_give"]
    joined = " ".join(out)
    assert "하루 2번" not in joined and "하루 3번" in joined
    assert "발진이 생기면 바로 멈추고 약사에게 알려 주세요." in joined


def test_wrong_count_in_single_caution_is_removed_and_other_caution_sentence_kept():
    cau = ["하루 최대 6번까지 먹이고, 숨이 차면 바로 병원에 가요.", "졸릴 수 있어요."]
    out = _rx([], {"as_needed": True, "max_daily_count": 4}, cau)["cautions"]
    assert out == ["숨이 차면 바로 병원에 가요.", "졸릴 수 있어요."]


# 추가 확인: 틀린 횟수가 마지막 절에 있을 때 앞 절 안전 안내 유지
@pytest.mark.parametrize(
    ("how", "med", "want"),
    [
        (["식후에 먹이고, 하루 2번 먹여요."], {"daily_count": 3}, ["식후에 먹여요. 하루 3번, 처방받은 대로 먹여요."]),
        (
            ["발진이 생기면 먹이기를 멈추고, 하루 2번 먹여요."],
            {"daily_count": 3},
            ["발진이 생기면 먹이기를 멈춰요. 하루 3번, 처방받은 대로 먹여요."],
        ),
        (
            ["토하면 다시 먹이지 말고, 하루 2번 먹여요."],
            {"daily_count": 3},
            ["토하면 다시 먹이지 마세요. 하루 3번, 처방받은 대로 먹여요."],
        ),
        (
            ["정해진 시간마다 먹이는 약이 아니고, 하루 최대 6회까지예요."],
            {"as_needed": True, "max_daily_count": 4},
            ["정해진 시간마다 먹이는 약이 아니에요. 필요할 때만, 하루 최대 4번까지 처방받은 대로 먹여요."],
        ),
        # 맞는 문장은 그대로 (저장된 실제 LLM 문장)
        (["식후에 먹이고, 하루 3번 같은 시간대에 맞춰 주세요."], {"daily_count": 3}, None),
        (
            ["숨찰 때 2회 흡입하고, 1일 최대 4회까지 써요."],
            {"as_needed": True, "max_daily_count": 4, "route": "흡입"},
            None,
        ),
    ],
)
def test_wrong_count_in_last_clause_keeps_earlier_safety_clause(how, med, want):
    out = _rx(how, {"route": "내복", **med})["how_to_give"]
    assert out == (how if want is None else want)


def test_wrong_count_in_last_clause_of_caution_keeps_earlier_clause():
    cau = ["얼굴이 붓거나 숨이 차면 바로 병원에 가고, 하루 6번까지 먹여요.", "졸릴 수 있어요."]
    out = _rx([], {"as_needed": True, "max_daily_count": 4}, cau)["cautions"]
    assert out == ["얼굴이 붓거나 숨이 차면 바로 병원에 가요.", "졸릴 수 있어요."]


# 추가 확인: 필요할 때 먹는 약에 고정 횟수 문장을 남기지 않음 (최대 횟수 ≠ 고정 횟수)
@pytest.mark.parametrize(
    ("how", "med", "want"),
    [
        (
            ["하루 4번 먹여요."],
            {"as_needed": True, "max_daily_count": 4},
            ["필요할 때만, 하루 최대 4번까지 처방받은 대로 먹여요."],
        ),
        (
            ["열이 날 때 먹이고, 하루 3번 먹여요."],
            {"as_needed": True, "max_daily_count": 4, "usage": "6시간 간격"},
            ["열이 날 때 먹여요. 필요할 때만, 6시간 이상 간격을 두고 하루 최대 4번까지 처방받은 대로 먹여요."],
        ),
        # 최대 횟수 문장은 그대로 (같거나 더 엄격)
        (["열이 날 때 하루 최대 4번까지 먹여요."], {"as_needed": True, "max_daily_count": 4}, None),
        (["하루 4회를 넘기지 마세요."], {"as_needed": True, "max_daily_count": 4}, None),
        # 정해진 횟수 처방은 그대로 '하루 N번'
        (["하루 4번 먹여요."], {"daily_count": 4}, None),
    ],
)
def test_as_needed_fixed_count_sentence_becomes_max_count(how, med, want):
    out = _rx(how, {"route": "내복", **med})["how_to_give"]
    assert out == (how if want is None else want)


def test_as_needed_without_confirmed_numbers_invents_no_count_or_interval():
    out = _rx(["하루 4번 먹여요."], {"as_needed": True, "route": "내복"})["how_to_give"]
    joined = " ".join(out)
    assert "하루 4번" not in joined and not re.search(r"\d", joined)
    assert "필요할 때" in joined and "약사" in joined


def test_as_needed_fixed_count_fixed_in_final_guide(monkeypatch):
    """최종 후처리(apply_final_guards) 뒤에도 고친 문장이 그대로 남는다."""
    monkeypatch.setattr(tn, "permit_sections", lambda med, *a, **k: {})
    med = {"medication_id": 41, "as_needed": True, "max_daily_count": 4, "route": "내복"}
    guide = {
        "medications": [
            {"medication_id": 41, "how_to_give": ["하루 4번 먹여요."], "cautions": ["열이 내리면 그만 먹여도 돼요."]}
        ],
        "with_this_medicine": [],
    }
    rx_guard(guide, [med], _TIPS, lambda ing, table: [])
    fg.apply_final_guards(guide, [med], {41: UNREVIEWED_HEADER})
    card = guide["medications"][0]
    assert card["how_to_give"] == ["필요할 때만, 하루 최대 4번까지 처방받은 대로 먹여요."]
    assert card["cautions"] == ["열이 내리면 그만 먹여도 돼요."]  # 필요할 때 먹는 약의 안내는 그대로


# ------------------------------------------------------------ 5. 자살 경고 자리
_REF = {1: "경고: 우울증 환자에서 자살 충동이 보고되었다."}


@pytest.mark.parametrize("n", [0, 3, 4])
def test_suicide_warning_fits_four_caution_slots(n):
    cau = [f"주의 {i}." for i in range(n)]
    g = {"medications": [_card(cau)]}
    fg.warn_slot(g, _REF)
    out = g["medications"][0]["cautions"]
    assert len(out) == min(n + 1, 4) and out[0] == fg.WARN_SUICIDE
    assert all(c in " ".join(out) for c in cau)  # 기존 주의 문장을 버리지 않는다


@pytest.mark.parametrize(
    ("existing", "added"),
    [
        ("위험한 행동은 지켜봐 주세요.", True),
        ("기분이 우울해지면 알려 주세요.", True),  # 일부만(자살·자해 없음)
        ("기분이나 행동이 달라지거나 자살에 관한 말을 하면 의사에게 알려 주세요.", False),
        ("자해하려는 모습이 보이면 바로 의사에게 알려 주세요.", False),
    ],
)
def test_suicide_warning_is_not_skipped_by_general_behavior_words(existing, added):
    g = {"medications": [_card([existing])]}
    fg.warn_slot(g, _REF)
    assert (fg.WARN_SUICIDE in g["medications"][0]["cautions"]) is added


def test_suicide_warning_not_added_to_drug_without_label_warning():
    g = {"medications": [_card(["위험한 행동은 지켜봐 주세요."])]}
    fg.warn_slot(g, {1: "경고: 졸음"})
    assert g["medications"][0]["cautions"] == ["위험한 행동은 지켜봐 주세요."]


def test_final_guards_keep_suicide_taboo_and_side_effect_cautions_within_four(monkeypatch):
    monkeypatch.setattr(tn, "permit_sections", lambda med, *a, **k: {})
    cau = [
        "천식이 있는 경우에는 이 약을 먹이지 마세요. 아이가 해당하는지 모르면 먹이기 전에 약사에게 확인해 주세요.",
        "발진이 생기면 먹이기를 멈추고 의사와 상의해 주세요.",
        "졸릴 수 있어요.",
        "위험한 행동은 지켜봐 주세요.",
    ]
    g = {"medications": [_card(cau, how=["하루 3번 먹여요."])]}
    fg.apply_final_guards(g, [{"medication_id": 1, "daily_count": 3}], {1: UNREVIEWED_HEADER + " " + _REF[1]})
    out = g["medications"][0]["cautions"]
    assert len(out) <= 4 and fg.WARN_SUICIDE in out
    assert all(c in " ".join(out) for c in cau)


# ------------------------------------------------------------ 6. 중단 조건 분류 제목
_HEAD = "다음과 같은 경우 이 약의 복용을 즉각 중지하고 의사 또는 약사와 상의할 것: "


@pytest.mark.parametrize(
    ("items", "want"),
    [
        (
            "1) 면역계 : 혈관부종, 두드러기, 전신 아나필락시스 2) 발진",
            "혈관부종, 두드러기, 전신 아나필락시스가 나타나는 경우",
        ),
        ("1) 신경계: 경련, 의식 소실", "경련, 의식 소실이 나타나는 경우"),
        ("1) 소화기계 : 구역 2) 호흡기계 : 호흡곤란, 기관지 경련", "호흡곤란, 기관지 경련이 나타나는 경우"),
        ("1) 피부 및 피하조직 : 두드러기, 아나필락시스양 반응", "두드러기, 아나필락시스양 반응이 나타나는 경우"),
        ("1) 면역계(혈관부종, 전신 아나필락시스)", "혈관부종, 전신 아나필락시스가 나타나는 경우"),
        ("1) 면역계 : 아나필락시스, 피부 : 두드러기", "아나필락시스, 두드러기가 나타나는 경우"),
        ("1) 쇼크, 아나필락시스모양 반응", "쇼크, 아나필락시스모양 반응이 나타나는 경우"),
        ("1) 과민증 : 쇽, 호흡곤란", "과민증(쇽, 호흡곤란)이 나타나는 경우"),  # 분류 제목이 아닌 반응 이름은 그대로
    ],
)
def test_stop_item_drops_body_system_title(items, want):
    assert fg.serious_stop_item(_HEAD + items) == want


def test_stop_item_already_condition_or_conditional_is_unchanged():
    t = "1) 쇼크(청색증, 호흡곤란, 혈압저하 등의 쇼크 현상이 나타나는 경우) 2) 발진"
    assert fg.serious_stop_item(t) == "청색증, 호흡곤란, 혈압저하 등의 쇼크 현상이 나타나는 경우"
    t2 = "1) 이 약 투여 중 호흡곤란이 나타나는 경우"
    assert fg.serious_stop_item(t2) == "이 약 투여 중 호흡곤란이 나타나는 경우"


def test_stop_slot_sentence_starts_with_symptoms_not_body_system(monkeypatch):
    monkeypatch.setattr(
        tn,
        "permit_sections",
        lambda med, *a, **k: {"stop_signs": _HEAD + "1) 면역계 : 혈관부종, 두드러기, 전신 아나필락시스"},
    )
    g = {"medications": [_card(["졸릴 수 있어요."], side_effects=["두드러기", "졸음"])]}
    fg.stop_slot(g, {1: UNREVIEWED_HEADER}, {1: {"medication_id": 1, "route": "내복"}})
    first = g["medications"][0]["cautions"][0]
    assert first.startswith("혈관부종, 두드러기, 전신 아나필락시스가 나타나는 경우에는 바로 먹이기를 멈추고")
    assert "면역계" not in first


@pytest.mark.parametrize(
    ("clause", "want"),
    [  # 저장된 LLM 답에서 마지막 절 앞에 온 끝말들
        ("식후에 먹이고", "식후에 먹여요."),
        ("숨찰 때 2회 흡입하고", "숨찰 때 2회 흡입해요."),
        ("간격을 두고", "간격을 둬요."),
        ("정해진 시간마다 먹이는 약이 아니고", "정해진 시간마다 먹이는 약이 아니에요."),
        ("정해진 간격을 지키고", "정해진 간격을 지켜요."),
        ("물과 함께 먹고", "물과 함께 먹어요."),
        ("필요할 때만 쓰고", "필요할 때만 써요."),
        ("다시 먹이지 말고", "다시 먹이지 마세요."),
        ("약사에게 알려 주고", "약사에게 알려 주세요."),
        ("기록을 남기며", "기록을 남겨요."),
    ],
)
def test_clause_end_becomes_sentence_end(clause, want):
    from app.services.guide.rx_tips import _end_clause

    assert _end_clause(clause + ",") == want
