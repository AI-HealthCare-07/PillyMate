"""PR #152 추가 리뷰(thgPwls98, 2340431 기준) 회귀 테스트. DB·외부 API 없음.

1 알레르기 둘 이상의 '확인 못 함' 안내  2 정상 용량 '한 번에 두 알'  3 빼먹어도 된다는 문장  4 횟수에 붙은 상한만
5 쉼표 없는 절  6 기저질환 메모 장기 이름
1~5는 부분 함수뿐 아니라 generate_guide 최종 결과로도 본다.
"""

from typing import Any

import pytest

from app.services.guide import allergy_class_label as acl
from app.services.guide import final_guards as fg
from app.services.guide import rx_tips
from app.services.guide.service import generate_guide

RX = {"prescription_id": 1, "prescription_date": "2026-12-11", "diagnosis_user_input": "감기"}
FIXED3 = {"max": None, "fixed": 3, "interval": None, "as_needed": False}
PRN4 = {"max": 4, "fixed": None, "interval": 4, "as_needed": True}


def _llm(how=("정해진 양을 먹여요.",), cautions=(), reason=None):
    def call(system: str, user: str) -> dict[str, Any]:
        return {
            "summary": "오늘 처방은 약 1가지예요.",
            "medications": [
                {
                    "medication_id": 1,
                    "purpose": "처방받은 약이에요",
                    "how_to_give": list(how),
                    "cautions": list(cautions),
                    "common_side_effects": [],
                    "storage": None,
                    "pharmacist_check_needed": bool(reason),
                    "pharmacist_check_reason": reason,
                }
            ],
            "home_care_picks": [],
        }

    return call


def _syrup(**kw):
    med = {"medication_id": 1, "name": "조제시럽", "dose_per_time": 5, "unit": "mL", "daily_count": 3,
           "total_days": 5, "as_needed": False, "max_daily_count": None, "usage": "식후 30분",
           "route": "ORAL", "dosage_form": "SYRUP"}  # fmt: skip
    return {**med, **kw}


_STUB_REF = {1: "[출처: 식약처 허가 사용상의 주의사항, 품목기준코드 000000000] 효능: 감기"}


def _guide(med, llm, allergies=None, references: Any = "stub"):
    """references='stub' → 가짜 참고자료, None → 저장소의 허가·검수 데이터로 만든 실제 참고자료(외부 API 없음)."""
    refs = _STUB_REF if references == "stub" else references
    child = {"birth_date": "2021-01-01", "allergies": allergies}
    return generate_guide(child, RX, [med], references=refs, call_llm=llm)["medications"][0]


# ------------------------------------------------------------ 1. 알레르기 둘 이상
CEFACLOR = _syrup(name="크로세프건조시럽(세파클러수화물)", item_seq="199102139", ingredient="cefaclor")
EGG = "계란: 앱이 이 약의 첨가제를 확인하지 못했어요. 약사에게 꼭 알려 주세요."


@pytest.mark.parametrize("allergies", ["계란, 세팔로스포린", "세팔로스포린, 계란"])
def test_two_allergy_notices_both_survive_in_final_guide(allergies):
    """리뷰 재현: 계란 + 세팔로스포린 + 세파클러 시럽 → 계란 안내가 빠지고 '…알려 주세'로 끝나던 것."""
    check = _guide(dict(CEFACLOR), _llm(), allergies, references=None)["pharmacist_check"]
    assert check["needed"] is True
    assert check["reason"] == f"{EGG}; 세팔로스포린: 허가 문장을 확인하지 못했어요."


@pytest.mark.parametrize("allergies", ["계란, 세팔로스포린", "세팔로스포린, 계란"])
def test_two_allergy_notices_kept_even_with_another_code_reason(allergies):
    """참고자료가 없어 '공식 정보 못 찾음' 이유가 앞에 붙어도 두 알레르기 안내가 첫 문장까지 남는다(머리말만 남기지 않음)."""
    reason = _guide(dict(CEFACLOR), _llm(), allergies, references={})["pharmacist_check"]["reason"]
    assert reason == (
        "공식 정보(연령 금기 등)를 못 찾았어요; 계란: 앱이 이 약의 첨가제를 확인하지 못했어요.; "
        "세팔로스포린: 허가 문장을 확인하지 못했어요."
    )


PRN_CEFACLOR = {**CEFACLOR, "daily_count": None, "as_needed": True, "max_daily_count": None}


@pytest.mark.parametrize("as_needed", [False, True])
@pytest.mark.parametrize("references", [None, {}])
@pytest.mark.parametrize("llm_reason", [None, "아이 나이에 맞는 용량인지 확인이 필요해요"])
@pytest.mark.parametrize(
    "allergies",
    ["계란", "세팔로스포린", "계란, 세팔로스포린", "계란, 우유, 세팔로스포린", "계란, 땅콩, 세팔로스포린, 베타락탐"],
)
def test_allergy_names_and_interval_reason_survive_80_chars(as_needed, references, llm_reason, allergies):
    """알레르기 1·2·3개 이상 × 정해진·필요할 때 × 참고자료 있음·없음 × LLM 이유 있음·없음:
    80자 안에서 걸린 알레르기 이름이 모두 남고, 계열 '확인 못 함'이 붙은 필요할 때 먹는 약은 간격·최대 횟수 이유도 남는다."""
    med = dict(PRN_CEFACLOR if as_needed else CEFACLOR)
    reason = _guide(med, _llm(reason=llm_reason), allergies, references=references)["pharmacist_check"]["reason"]
    assert len(reason) <= 80
    for name in ("계란", "땅콩", "세팔로스포린", "베타락탐"):
        if name in allergies:
            assert name in reason
    if as_needed and "세팔로스포린" in allergies:
        assert "간격" in reason and "최대 횟수" in reason
    for part in reason.split("; "):  # 문장 중간에서 자르지 않음: 문장 끝, 짧은 문구('…확인'), 알레르기 이름만
        assert part.endswith(("요", "요.", "확인")) or part in (
            "계란",
            "계란, 땅콩",
            "세팔로스포린",
            "세팔로스포린, 베타락탐",
        )


def test_code_reasons_win_over_llm_reason_when_80_chars_run_out():
    """코드 이유(알레르기 안내·간격 확인)를 머리말만 남기고 LLM 이유를 두지 않는다: 넘치면 LLM 이유부터 뺀다."""
    reason = _guide(
        dict(PRN_CEFACLOR),
        _llm(reason="아이 나이에 맞는 용량인지 확인이 필요해요"),
        "계란, 세팔로스포린",
        references=None,
    )["pharmacist_check"]["reason"]
    assert reason == (
        "계란: 앱이 이 약의 첨가제를 확인하지 못했어요.; 세팔로스포린: 허가 문장을 확인하지 못했어요.; "
        "먹이는 간격·하루 최대 횟수 확인"
    )


def test_single_allergy_reason_unchanged():
    assert _guide(dict(CEFACLOR), _llm(), "계란", references=None)["pharmacist_check"]["reason"] == EGG


def test_unsupported_llm_allergy_reason_still_removed_next_to_code_reasons():
    """코드 이유를 조각으로 보더라도 근거 없는 LLM 알레르기 이유는 예전처럼 지운다."""
    check = _guide(_syrup(), _llm(reason="계란 알레르기 아이는 이 약을 피하세요"), "계란")["pharmacist_check"]
    assert check["reason"] == EGG


def test_long_reasons_are_shortened_by_parts_not_cut_mid_sentence():
    from app.services.guide import generator

    long_reason = "계란: 앱이 이 약의 첨가제를 확인하지 못했어요. 약사에게 꼭 알려 주세요.; " + (
        "세팔로스포린: 허가 문장을 확인하지 못했어요. 약사에게 알려 주세요; 다른 이유가 아주 길게 이어지는 LLM 문장이에요."
    )
    out = generator._fit_reason(long_reason)
    assert len(out) <= 80 and out.startswith(EGG) and "세팔로스포린" in out and "주세;" not in out


# ------------------------------------------------------------ 2·3. 두 배·빼먹어도
@pytest.mark.parametrize(
    "sentence",
    [
        "한 번에 두 알씩 먹여요.",
        "한 번에 두 스푼씩 먹여요.",
        "한 번에 두 포를 물에 녹여 먹여요.",
        "두 배로 먹이지 마세요.",
        "두 배로 먹이지 않아요.",
        "한 번에 두 번 분량을 먹이지 말고 다음 시간에 한 번 양만 먹여요.",
        "증상이 나아졌다고 마음대로 끊어도 되는 약이 아니에요.",
        "열이 내렸다고 그만 먹여도 되는 게 아니에요, 끝까지 먹여요.",
        "건너뛰어도 안 돼요.",
        "빼먹어도 두 배로 먹이지 마세요.",
        "끊어도 괜찮지 않아요.",
        "두 배로 먹여도 되는 게 아니에요.",
        "마음대로 끊으면 안 돼요.",
    ],
)
def test_normal_dose_and_do_not_skip_sentences_are_kept(sentence):
    assert not fg._double_advice(sentence) and not fg._skip_advice(sentence)


@pytest.mark.parametrize(
    "sentence",
    [
        "한 번 빼먹어도 큰 문제는 아니에요.",
        "한두 번 건너뛰어도 효과가 크게 달라지지 않아요.",
        "빼먹어도 걱정하지 마세요.",
        "먹이지 않아도 돼요.",
        "열이 내리면 중단해도 괜찮아요.",
        "다음번에 두 배로 먹여요.",
        "잊었으면 두 번 분량을 한 번에 먹여도 돼요.",
        "한 번에 두 번 먹여도 돼요.",
        "건너뛰어도 상관없어요.",
    ],
)
def test_skip_or_double_advice_is_removed(sentence):
    assert fg._double_advice(sentence) or fg._skip_advice(sentence)


def test_final_guide_keeps_normal_dose_and_removes_skip_advice():
    cautions = ["한 번 빼먹어도 큰 문제는 아니에요.", "빼먹어도 걱정하지 마세요.", "마음대로 끊으면 안 돼요."]
    card = _guide(_syrup(), _llm(how=["한 번에 두 알씩 먹여요.", "다음번에 두 배로 먹여요."], cautions=cautions))
    assert "한 번에 두 알씩 먹여요." in card["how_to_give"]
    assert not any("두 배로 먹여요" in s for s in card["how_to_give"])
    joined = " ".join(card["cautions"])
    assert "빼먹어도" not in joined and "마음대로 끊으면 안 돼요." in joined


# ------------------------------------------------------------ 4. 횟수에 붙은 상한만
@pytest.mark.parametrize(
    ("text", "rx", "conflict"),
    [
        ("하루 5번, 증상이 나아질 때까지 먹여요.", FIXED3, True),
        ("식후 30분 이내에 하루 4번 먹여요.", FIXED3, True),
        ("하루 최대 5번까지 먹일 수 있어요.", FIXED3, False),
        ("하루 5번을 넘기지 마세요.", FIXED3, False),
        ("하루 4번까지만 먹여요.", FIXED3, False),
        ("하루 4번 이상 먹이지 마세요.", FIXED3, False),
        ("하루 3번, 열이 내릴 때까지 먹여요.", FIXED3, False),
        ("하루 3번, 식후 30분 이내에 먹여요.", FIXED3, False),
        ("하루 최대 4번까지 먹여요.", PRN4, False),
        ("하루 5번을 넘기지 마세요.", PRN4, True),
        ("하루 6번, 열이 내릴 때까지 먹여요.", PRN4, True),
    ],
)
def test_cap_words_count_only_when_attached_to_the_count(text, rx, conflict):
    assert rx_tips.card_conflict(text, rx) is conflict


def test_final_guide_removes_wrong_counts_with_unattached_cap_words():
    how = ["하루 5번, 증상이 나아질 때까지 먹여요.", "식후 30분 이내에 하루 4번 먹여요."]
    card = _guide(_syrup(), _llm(how=how))
    joined = " ".join(card["how_to_give"])
    assert "하루 5번" not in joined and "하루 4번" not in joined and "하루 3번" in joined


# ------------------------------------------------------------ 5. 쉼표 없는 절
@pytest.mark.parametrize(
    ("text", "want"),
    [
        ("하루 2번 먹이고 발진이 생기면 멈춰요.", "발진이 생기면 멈춰요."),
        ("하루 2번 먹이며 숨쉬기 힘들면 바로 진료받아요.", "숨쉬기 힘들면 바로 진료받아요."),
        ("발진이 생기면 멈추고 하루 2번 먹여요.", "발진이 생기면 멈춰요."),
        ("하루 2번 먹이고, 발진이 생기면 멈춰요.", "발진이 생기면 멈춰요."),
        # 남는 절 안의 이음은 원래 글자 그대로 (쉼표를 새로 넣지 않음)
        (
            "하루 2번 먹이고, 발진이 생기면 바로 멈추고 약사에게 알려 주세요.",
            "발진이 생기면 바로 멈추고 약사에게 알려 주세요.",
        ),
    ],
)
def test_clause_without_comma_keeps_safety_clause(text, want):
    out, _ = rx_tips._drop_conflicts(text, FIXED3, None)
    assert want in out and "하루 2번" not in out


def test_final_guide_keeps_safety_clause_without_comma():
    card = _guide(_syrup(), _llm(cautions=["하루 2번 먹이고 발진이 생기면 멈춰요."]))
    joined = " ".join(card["cautions"])
    assert "발진이 생기면 멈춰요." in joined and "하루 2번" not in joined


# ------------------------------------------------------------ 6. 기저질환 메모 장기 이름
@pytest.mark.parametrize(
    ("memo", "want"),
    [
        ("간", ["간 질환"]),
        ("신장", ["신장 질환"]),
        ("콩팥", ["신장 질환"]),
        ("간·신장 질환", ["간 질환", "신장 질환"]),
        ("간, 신장", ["간 질환", "신장 질환"]),
        ("간과 신장 질환", ["간 질환", "신장 질환"]),
        ("만성 신장", ["신장 질환"]),
        ("간질환(없음)", []),
        ("간질환 (없음), 천식", ["천식"]),
        ("신장질환(-)", []),
        ("신장 (-)", []),
        ("간·신장 질환 없음", []),
        ("간 없음", []),
        # 기존 동작 유지
        ("간 수치 정상", []),
        ("간 수치 이상", ["간 질환"]),
        ("간헐적 천식", ["천식"]),
        ("야간 기침", []),
        ("간식 알레르기", []),
        ("신장 180cm", []),
        ("간질", ["경련"]),
        ("간질성 폐렴", []),
        ("엄마 간질환", []),
        ("간 이식 병력", ["간 이식 병력"]),
        ("정신장애", []),
    ],
)
def test_disease_memo_organ_names(memo, want):
    assert sorted(acl.diseases({"symptom_notes": f"기저질환: {memo}"})) == sorted(want)
