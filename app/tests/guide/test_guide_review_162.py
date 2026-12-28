"""PR #162 리뷰(JR1121-oss·thgPwls98) 회귀 테스트. DB·외부 API 없음.

1 화면에 검수 상태 말('검수 전'·'검토 전')이 나오지 않음  2 '확인됨' 대신 '관련 금기·주의 정보'
3 내부 칸 이름 이유가 묶일 때 무엇을 확인할지 보이는 말  4 체중·용량 걱정 LLM 이유는 중립 약사 확인으로
6 용어를 바꾼 뒤 조사 (네 쌍 밖: 으로/로·이에요/예요·이나/나 …)  7 앞 칸에 기대는 주의 칸이 앞으로 가지 않음
"""

from typing import Any

import pytest

from app.services.guide import final_guards as fg
from app.services.guide import pharmacist_reasons as pr
from app.services.guide import service
from app.services.guide.llm_answer_fixes import DOSE_CHECK_REASON, DOSE_CONCERN
from app.services.guide.service import generate_guide
from app.services.guide.unreviewed_drug_reference import UNREVIEWED_REASON

EGG = "계란: 앱이 이 약의 첨가제를 확인하지 못했어요. 약사에게 꼭 알려 주세요."
CEF = "세팔로스포린 알레르기: 성분 정보에 금기로 적혀 있어요"


def _final(*parts: str) -> str:
    guide = {"medications": [{"pharmacist_check": {"needed": True, "reason": service._merge_reasons(list(parts))}}]}
    return service.finalize_pharmacist_reasons(guide)["medications"][0]["pharmacist_check"]["reason"]


# ------------------------------------------------------------ 1. 검수 상태 말
def test_unreviewed_reason_grouped_has_no_review_status_word():
    reason = _final(UNREVIEWED_REASON, EGG)
    assert reason == "확인 필요: 식약처 원문 요약, 계란 알레르기(첨가제)"
    assert not pr.SCREEN_BANNED.search(reason)


def test_no_rule_label_or_detail_shows_review_status():
    # 묶음 글에 들어가는 모든 글자: 머리말, 규칙의 근거, 짧은 근거
    words = [pr.CONFIRMED, pr.NEEDS_CHECK, *(d for _, _, _, d, _ in pr._RULES), *pr._SHORT_DETAIL.values()]
    assert [w for w in words if pr.SCREEN_BANNED.search(w)] == []


# ------------------------------------------------------------ 2. '확인됨' → '관련 금기·주의 정보'
@pytest.mark.parametrize(
    "parts",
    [
        (CEF, EGG),
        (CEF, "식약처 DUR 6세 미만 연령 금기예요", EGG, service.AS_NEEDED_LIMIT_REASON),
        ("이부프로펜 알레르기: 같은 성분이 들어 있는 약이에요", "천식: 식약처 허가정보에 주의로 적혀 있어요"),
    ],
)
def test_found_label_replaces_confirmed(parts):
    reason = _final(*parts)
    assert reason.startswith("관련 금기·주의 정보: ")
    assert "확인됨" not in reason and len(reason) <= pr.REASON_MAX


def test_found_and_needs_check_both_kept():
    assert _final(CEF, EGG) == "관련 금기·주의 정보: 세팔로스포린 알레르기(금기) / 확인 필요: 계란 알레르기(첨가제)"


# ------------------------------------------------------------ 3. 내부 칸 이름 이유
def test_unknown_field_reason_grouped_says_what_to_check():
    reason = _final(service.UNKNOWN_FIELD_NAME_REASON, EGG)
    assert reason == "확인 필요: 복약 설명 재확인, 계란 알레르기(첨가제)"
    assert "안내 문장" not in reason


def test_unknown_field_reason_alone_keeps_full_sentence():
    assert _final(service.UNKNOWN_FIELD_NAME_REASON) == service.UNKNOWN_FIELD_NAME_REASON


# ------------------------------------------------------------ 4. 체중·용량 걱정
@pytest.mark.parametrize(
    ("text", "hit"),
    [
        ("체중에 비해 1회 용량이 많아 보여요. 약사에게 확인해 주세요.", True),
        ("1회 용량이 아이에게 적어 보여요.", True),
        ("한 번에 먹는 양이 많아요.", True),
        ("10kg 아이에게 5mL는 많을 수 있어요.", True),
        ("만 2세 미만 아기에게 먹여도 되는지, 체중 기준 용량을 확인해 주세요.", True),
        # 일반 질문·일반 주의는 예전처럼 근거 규칙만 본다
        ("처방 용량이 맞는지 약사에게 확인해 주세요.", False),
        ("용량이 적절한지 확인해 주세요.", False),
        ("하루 최대 용량을 넘지 않게 해 주세요.", False),
        ("1회 5mL를 먹여요.", False),
        ("과량 복용 시 진료받아요.", False),
        # 부정·조건·금지·정상 안내 (#162 리뷰 후속 확인)
        ("용량이 많지 않아요.", False),
        ("용량이 많으면 나눠 먹여요.", False),
        ("용량이 많다면 진료받은 곳에 문의해요.", False),
        ("정해진 용량보다 많이 먹이지 마세요.", False),
        ("1회 용량을 초과하지 마세요.", False),
        ("먹는 양이 적으면 다시 먹이지 마세요.", False),
        ("적정 용량을 지켜 주세요.", False),
        ("처방전에 적힌 용량대로 먹여요.", False),
        ("체중에 따라 용량이 달라요.", False),
        ("1회 용량은 5mL예요.", False),
        ("2정을 넘지 않게 먹여요.", False),
        ("용량이 많지 않은지 약사에게 확인해 주세요.", True),
        ("몸무게에 맞는 용량인지 확인해 주세요.", True),
        ("처방 용량이 허가 용량보다 높아 보여요.", True),
    ],
)
def test_dose_concern_pattern(text, hit):
    assert bool(DOSE_CONCERN.search(text)) is hit


def _two_med_llm(reason: str | None, cautions=()):
    def call(system: str, user: str) -> dict[str, Any]:
        card = lambda i, purpose: {  # noqa: E731
            "medication_id": i,
            "purpose": purpose,
            "how_to_give": ["정해진 양을 먹여요."],
            "cautions": [],
            "common_side_effects": [],
            "storage": None,
            "pharmacist_check_needed": False,
            "pharmacist_check_reason": None,
        }
        first = {**card(1, "열을 내려요"), "cautions": list(cautions)}
        first.update(pharmacist_check_needed=bool(reason), pharmacist_check_reason=reason)
        return {
            "summary": "오늘 처방은 약 2가지예요.",
            "home_care_picks": [],
            "medications": [first, card(2, "기침을 줄여요")],
        }

    return call


def _med(i: int, name: str, **kw) -> dict[str, Any]:
    med = {"medication_id": i, "name": name, "dose_per_time": 10, "unit": "mL", "daily_count": 3, "total_days": 5,
           "as_needed": False, "max_daily_count": None, "usage": "식후 30분", "route": "ORAL", "dosage_form": "SYRUP"}  # fmt: skip
    return {**med, **kw}


_REFS = {
    1: "[출처: 식약처 허가 사용상의 주의사항, 품목기준코드 000000000] 효능: 해열",
    2: "[출처: 식약처 허가 사용상의 주의사항, 품목기준코드 000000001] 효능: 기침",
}
_CHILD = {"birth_date": "2024-01-01", "weight_kg": 11.0, "allergies": None}
_RX = {"prescription_id": 1, "prescription_date": "2026-12-11", "diagnosis_user_input": "감기"}


def _first_card(llm, meds=None) -> dict[str, Any]:
    meds = meds or [_med(1, "조제해열시럽"), _med(2, "조제기침시럽")]
    return generate_guide(_CHILD, _RX, meds, references=_REFS, call_llm=llm)["medications"][0]


def test_weight_dose_llm_reason_becomes_neutral_pharmacist_check():
    card = _first_card(_two_med_llm("체중에 비해 1회 용량이 많아 보여요. 약사에게 확인해 주세요."))
    assert card["pharmacist_check"] == {"needed": True, "reason": DOSE_CHECK_REASON}
    # LLM의 '많아 보여요' 판단은 화면에 옮기지 않는다
    assert not any("많아 보" in c for c in card["cautions"])


def test_general_dose_question_still_dropped():
    # 근거 없는 일반 질문은 #162처럼 약사 확인을 켜지 않는다 (용량 걱정 규칙이 일반 질문까지 되살리지 않게)
    card = _first_card(_two_med_llm("처방 용량이 맞는지 약사에게 확인해 주세요."))
    assert card["pharmacist_check"]["needed"] is False


def test_dose_concern_kept_with_other_code_reason():
    meds = [_med(1, "조제해열시럽", as_needed=True), _med(2, "조제기침시럽")]
    card = _first_card(_two_med_llm("1회 용량이 아이 체중보다 많아 보여요."), meds)
    reason = card["pharmacist_check"]["reason"]
    assert card["pharmacist_check"]["needed"] is True
    assert "체중·나이별 1회 용량" in reason or DOSE_CHECK_REASON in reason
    assert "간격" in reason  # 필요할 때 먹는 약의 간격·최대 횟수 이유도 함께 남는다


# ------------------------------------------------------------ 6. 조사
@pytest.mark.parametrize(
    ("before", "after"),
    [
        ("신장애로 약을 줄여요.", "신장 기능 이상으로 약을 줄여요."),
        ("중증 신장애나 간장애가 있으면", "심한 신장 기능 이상이나 간 기능 이상이 있으면"),
        ("쇽으로 이어질 수 있어요.", "쇼크로 이어질 수 있어요."),
        ("쇽이에요.", "쇼크예요."),
        ("쇽이나 호흡곤란", "쇼크나 호흡곤란"),
        ("구갈로 불편하면", "목마름으로 불편하면"),
        ("구갈이나 변비", "목마름이나 변비"),
        ("신장애예요.", "신장 기능 이상이에요."),
        ("신장애라도", "신장 기능 이상이라도"),
        ("간장애로 인해", "간 기능 이상으로 인해"),
        ("오심이나 구토", "메스꺼움이나 구토"),
        # 예전에도 맞던 네 쌍·붙는 말은 그대로
        ("신장애가 있으면", "신장 기능 이상이 있으면"),
        ("신장애와 간장애", "신장 기능 이상과 간 기능 이상"),
        ("쇽과 발진", "쇼크와 발진"),
        ("신장애도 주의", "신장 기능 이상도 주의"),
        ("쇽의 징후", "쇼크의 징후"),
        ("병용하지 마세요.", "함께 사용하지 마세요."),
        ("병용금기", "함께 사용 금기"),
        ("소양감이 있으면", "가려움이 있으면"),
    ],
)
def test_josa_after_plain_term(before, after):
    assert fg.gloss(before) == after


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ("쇽이다가 회복돼요.", "쇼크다가 회복돼요."),
        ("쇽이라는 반응", "쇼크라는 반응"),
        ("구갈이라는 증상", "목마름이라는 증상"),
        # 조사처럼 시작하지만 낱말이 이어지면 조사로 보지 않는다 (예전처럼 띄운다)
        ("오심과다 증상", "메스꺼움 과다 증상"),
        ("병용이 필요하면", "함께 사용이 필요하면"),
        ("신장애 환자", "신장 기능 이상 환자"),
    ],
)
def test_josa_not_confused_with_following_word(before, after):
    assert fg.gloss(before) == after


def test_josa_rule_for_rieul_final():
    # '으로' 무리는 받침이 없거나 ㄹ이면 '로'
    assert fg._josa_for("입마름", "로") == "으로"
    assert fg._josa_for("쇼크", "으로") == "로"
    assert fg._josa_for("구갈", "으로") == "로"


# ------------------------------------------------------------ 7. 앞 칸에 기대는 주의 칸
def _order(cautions: list[str]) -> list[str]:
    guide = {"medications": [{"cautions": list(cautions)}]}
    fg.caution_order(guide)
    return guide["medications"][0]["cautions"]


@pytest.mark.parametrize(
    "follow",
    [
        "이런 증상이 보이면 멈추고 진료받아요.",
        "이 증상이 심하면 먹이지 말고 진료받아요.",
        "이러한 반응이 나타나면 바로 진료받아요.",
        "위와 같은 증상이 나타나면 중단하고 진료받아요.",
        "그러면 바로 진료받아요.",
        "이와 같은 증상이 있으면 먹이지 말아요.",
    ],
)
def test_back_reference_item_stays_after_its_antecedent(follow):
    out = _order(["첫 칸 고정이에요.", "드물게 두드러기가 생길 수 있어요.", follow])
    assert out == ["첫 칸 고정이에요.", "드물게 두드러기가 생길 수 있어요.", follow]


def test_back_reference_block_moves_together_before_general_items():
    out = _order(
        [
            "첫 칸 고정이에요.",
            "졸릴 수 있어요.",
            "드물게 발진이 생길 수 있어요.",
            "이런 증상이 보이면 멈추고 진료받아요.",
        ]
    )
    assert out == [
        "첫 칸 고정이에요.",
        "드물게 발진이 생길 수 있어요.",
        "이런 증상이 보이면 멈추고 진료받아요.",
        "졸릴 수 있어요.",
    ]


def test_independent_stop_item_still_moves_forward():
    out = _order(["첫 칸 고정이에요.", "졸릴 수 있어요.", "숨쉬기 힘들면 바로 먹이기를 멈추고 진료받아요."])
    assert out == ["첫 칸 고정이에요.", "숨쉬기 힘들면 바로 먹이기를 멈추고 진료받아요.", "졸릴 수 있어요."]


def test_back_reference_inside_one_item_keeps_order():
    item = "드물게 두드러기가 생길 수 있어요. 이런 증상이 보이면 멈추고 진료받아요."
    assert _order(["첫 칸 고정이에요.", item]) == ["첫 칸 고정이에요.", item]


@pytest.mark.parametrize(
    "unrelated",
    [
        "그대로 삼키지 말고 씹어 먹여요.",
        "그냥 두지 말고 진료받아요.",
        "그림 설명서를 함께 보세요.",
        "이상하면 바로 진료받아요.",
    ],
)
def test_unrelated_item_is_not_tied_to_previous(unrelated):
    # '그대로·그냥·그림·이상하면'은 앞 칸을 가리키지 않는다: 칸끼리 묶지 않고 중요도대로 둔다
    assert fg._refers_back(unrelated, strict=True) is False
    out = _order(["첫 칸 고정이에요.", "숨쉬기 힘들면 바로 먹이기를 멈추고 진료받아요.", "졸릴 수 있어요.", unrelated])
    assert out[:2] == ["첫 칸 고정이에요.", "숨쉬기 힘들면 바로 먹이기를 멈추고 진료받아요."]


def test_merged_dependent_stop_item_has_priority_without_breaking_context():
    item = "드물게 두드러기가 생길 수 있어요. 이런 증상이 보이면 멈추고 진료받아요."
    original = ["첫 칸 고정이에요.", "졸릴 수 있어요.", "보관법을 확인해요.", item]
    assert _order(original) == [original[0], item, *original[1:3]]


def test_merged_caution_priority_keeps_side_effect_list_last_and_is_idempotent():
    item = "드물게 두드러기가 생길 수 있어요. 이런 증상이 보이면 멈추고 진료받아요."
    original = ["첫 칸 고정이에요.", "허가정보에 적힌 부작용: 졸음", "일반 주의예요.", item]
    ordered = _order(original)
    assert ordered == [original[0], item, original[2], original[1]]
    assert _order(ordered) == ordered
