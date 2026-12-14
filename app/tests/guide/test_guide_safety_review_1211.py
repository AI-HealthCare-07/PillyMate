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


def _groups(reason: str) -> dict[str, str]:
    """약사 확인 이유 묶음 글 → {'관련 금기·주의 정보': …, '확인 필요': …, '기타': [LLM 문장 등]} (S11 후속 3차 이유 구조화)."""
    out: dict = {"관련 금기·주의 정보": "", "확인 필요": "", "기타": []}
    for g in reason.split(" / "):
        for k in ("관련 금기·주의 정보", "확인 필요"):
            if g.startswith(f"{k}: "):
                out[k] = g[len(k) + 2 :]
                break
        else:
            out["기타"].append(g)
    return out


@pytest.mark.parametrize("allergies", ["계란, 세팔로스포린", "세팔로스포린, 계란"])
def test_two_allergy_notices_both_survive_in_final_guide(allergies):
    """리뷰 재현: 계란 + 세팔로스포린 + 세파클러 시럽 → 계란 안내가 빠지고 '…알려 주세'로 끝나던 것."""
    check = _guide(dict(CEFACLOR), _llm(), allergies, references=None)["pharmacist_check"]
    assert check["needed"] is True
    # 크로세프는 같은 성분 검수 문서의 '세팔로스포린계 … 과민반응이 있었으면 먹이지 않아요'로 확인된다 (S11 후속: 예전에는
    # '허가 문장을 확인하지 못했어요'와 주의 칸 금기 문장이 함께 나와 모순)
    # 이유가 둘 이상이면 상태별로 묶는다: 금기가 확인된 것과 정보가 없어 확인이 필요한 것을 나눠 보인다 (S11 후속 3차)
    assert check["reason"] == "관련 금기·주의 정보: 세팔로스포린 알레르기(금기) / 확인 필요: 계란 알레르기(첨가제)"


@pytest.mark.parametrize("allergies", ["계란, 세팔로스포린", "세팔로스포린, 계란"])
def test_two_allergy_notices_kept_even_with_another_code_reason(allergies):
    """참고자료가 없어 '공식 정보 못 찾음' 이유가 앞에 붙어도 두 알레르기 안내가 첫 문장까지 남는다(머리말만 남기지 않음)."""
    reason = _guide(dict(CEFACLOR), _llm(), allergies, references={})["pharmacist_check"]["reason"]
    assert (
        reason == "관련 금기·주의 정보: 세팔로스포린 알레르기(금기) / 확인 필요: 공식 정보 없음, 계란 알레르기(첨가제)"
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
    if as_needed:  # 다른 이유가 있어도 간격·최대 횟수 이유가 남는다 (S11 후속: 계란만 있을 때도)
        assert "간격" in reason and "최대 횟수" in reason
    g = _groups(reason)
    if "세팔로스포린" in allergies:  # 검수 문서 금기 문장으로 찾음: '확인 필요'가 아니라 '관련 금기·주의 정보 … (금기)'
        assert "허가 문장" not in reason
        assert (
            "세팔로스포린" in g["관련 금기·주의 정보"]
            and "(금기)" in g["관련 금기·주의 정보"]
            or reason.startswith("세팔로스포린 알레르기: 성분 정보에 금기")
        )
    for name in ("계란", "땅콩"):  # 첨가제를 확인하지 못한 알레르기는 '확인 필요'에 (이름만 남지 않는다)
        if name in allergies and g["확인 필요"]:
            assert name in g["확인 필요"] and "(첨가제)" in g["확인 필요"]
    for part in g["기타"]:  # 묶음이 아닌 조각은 온전한 문장 (문장 중간에서 자르지 않음)
        assert part.endswith(("요", "요.")), part


def test_code_reasons_win_over_llm_reason_when_80_chars_run_out():
    """코드 이유(알레르기·간격 확인)를 짧은 모양으로 줄여 모두 남기고, 자리가 남으면 LLM 이유도 둔다."""
    reason = _guide(
        dict(PRN_CEFACLOR),
        _llm(reason="아이 나이에 맞는 용량인지 확인이 필요해요"),
        "계란, 세팔로스포린",
        references=None,
    )["pharmacist_check"]["reason"]
    # 80자가 모자라면 LLM 문장부터 뺀다 (모두 보이려면 이유 목록 칸이 필요: 스키마 변경 제안)
    assert (
        reason
        == "관련 금기·주의 정보: 세팔로스포린 알레르기(금기) / 확인 필요: 계란 알레르기(첨가제), 먹이는 간격·하루 최대 횟수"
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
    from app.services.guide import service

    # 단계 중간(_fit_reason)에서는 줄이지 않고 잇기만 한다. 80자는 끝(finalize_pharmacist_reasons)에서 맞춘다
    assert generator._fit_reason(long_reason) == long_reason
    card = {"medications": [{"pharmacist_check": {"needed": True, "reason": long_reason}}]}
    out = service.finalize_pharmacist_reasons(card)["medications"][0]["pharmacist_check"]["reason"]
    assert out == (
        "확인 필요: 계란 알레르기(첨가제), 세팔로스포린 알레르기(허가 문장 못 찾음) / 다른 이유가 아주 길게 이어지는 LLM 문장이에요."
    )
    assert len(out) <= 80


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


# ------------------------------------------------------------ S11 후속: 계열 알레르기·기저질환 이유
def test_class_allergy_found_in_reviewed_doc_is_not_reported_unchecked():
    """크로세프: 같은 성분 검수 문서의 세팔로스포린 금기 문장으로 확인한다. '허가 문장을 확인하지 못했어요'와 주의 칸 금기가
    함께 나오던 모순이 없어지고, 인용 출처를 '식약처 허가정보'라고 쓰지 않는다."""
    card = _guide(dict(CEFACLOR), _llm(), "세팔로스포린", references=None)
    assert card["pharmacist_check"]["reason"] == "세팔로스포린 알레르기: 성분 정보에 금기로 적혀 있어요"
    assert card["cautions"][0].startswith("등록한 세팔로스포린 알레르기와 관련된 금기가 이 약 성분 정보에 있어요")
    assert "식약처 허가정보" not in card["cautions"][0]


def test_class_allergy_unrelated_to_reviewed_doc_still_reported_unchecked():
    """정상 사례: 검수 문서에 그 계열 문장이 없으면(세파클러 + 퀴놀론) 예전처럼 '확인 못 함'으로 남긴다."""
    card = _guide(dict(CEFACLOR), _llm(), "퀴놀론", references=None)
    assert card["pharmacist_check"]["reason"] == "퀴놀론: 허가 문장을 확인하지 못했어요. 약사에게 알려 주세요"
    assert not any("퀴놀론" in c for c in card["cautions"])


def test_disease_reason_is_fitted_to_80_chars(monkeypatch):
    """기저질환 이유를 길이 확인 없이 앞에 붙여 80자를 넘기던 것(#152 남은 문제 2): 이유 단위로 줄인다."""
    from app.services.guide import allergy_class_label as acl

    item = {"text": "천식 환자에게는 신중히 투여한다.", "kind": "주의", "source": "허가 원문 1"}
    monkeypatch.setattr(acl, "dz_hit", lambda dz, m: item)
    long = "계란: 앱이 이 약의 첨가제를 확인하지 못했어요. 약사에게 꼭 알려 주세요.; 먹이는 간격·하루 최대 횟수 확인"
    guide = {
        "medications": [{"medication_id": 1, "cautions": [], "pharmacist_check": {"needed": True, "reason": long}}]
    }
    from app.services.guide import service

    out = acl.apply_label_followups(guide, set(), [], [{"medication_id": 1}], {"symptom_notes": "기저질환: 천식"})
    reason = service.finalize_pharmacist_reasons(out)["medications"][0]["pharmacist_check"]["reason"]
    assert (
        reason
        == "관련 금기·주의 정보: 천식(허가정보 금기·주의) / 확인 필요: 계란 알레르기(첨가제), 먹이는 간격·하루 최대 횟수"
    )


# ------------------------------------------------------------ 가독성: 어려운 용어 풀이
@pytest.mark.parametrize(
    ("text", "want"),
    [
        ("이 약 성분에 과민증이 있었으면 쓰지 않아요.", "이 약 성분에 과민증(알레르기 등)이 있었으면 쓰지 않아요."),
        ("중증신장애 환자에게는 먹이지 않아요.", "심한 신장 기능 이상 환자에게는 먹이지 않아요."),
        # 뜻이 같고 용어를 남길 필요가 없으면 쉬운 말로 바로 바꾼다. 뒤 조사는 쉬운 말에 맞춘다
        # (S11 후속 3차: 예전 '구갈(입마름)'·'입마름(구갈)' → 괄호 없이)
        ("구갈", "입이 마르는 증상"),
        ("신장애가 있으면 먹이지 않아요.", "신장 기능 이상이 있으면 먹이지 않아요."),
        ("다른 약과 병용하지 않아요.", "다른 약과 함께 사용하지 않아요."),
        ("병용금기 약이 있어요.", "함께 사용 금기 약이 있어요."),
        ("쇽이 나타나면 먹이지 말고 바로 진료받아요.", "쇼크가 나타나면 먹이지 말고 바로 진료받아요."),
        # 의학적으로 남겨야 하는 용어는 그대로 두고 풀이만
        ("아나필락시스가 생기면 바로 진료받아요.", "아나필락시스(심한 알레르기 반응)가 생기면 바로 진료받아요."),
        # 뒤에 '반응'이 오면 풀이에서 '반응'을 겹쳐 쓰지 않는다
        ("아나필락시스 반응이 생기면 바로 진료받아요.", "아나필락시스(심한 알레르기) 반응이 생기면 바로 진료받아요."),
        # 인용 안(허가 원문)은 바꾸지 않는다
        ("식약처 허가정보: “과민반응 환자에게 투여하지 말 것”", "식약처 허가정보: “과민반응 환자에게 투여하지 말 것”"),
        # 다른 낱말 속, 이미 풀이가 있는 경우는 그대로
        ("정신장애가 있으면 상담해요.", "정신장애가 있으면 상담해요."),
        ("과민반응(알레르기)이 생기면 멈춰요.", "과민반응(알레르기)이 생기면 멈춰요."),
    ],
)
def test_plain_term_gloss_keeps_original_term_and_quotes(text, want):
    from app.services.guide.final_guards import gloss

    assert gloss(text) == want


def test_plain_term_gloss_respects_side_effect_length():
    from app.services.guide.final_guards import gloss

    assert gloss("가" * 36 + "구갈", 40) == "가" * 36 + "입마름"  # 40자를 넘으면 더 짧은 쉬운 말
    s = "가" * 38 + "구갈"
    assert gloss(s, 40) == s  # 그래도 넘치면 그대로


def test_plain_term_explained_once_per_card():
    """바꾸는 말은 모든 곳에서 바꾸고, 풀이를 붙이는 용어는 카드에서 처음 한 번만. 숫자·금기 문장은 그대로."""
    from app.services.guide.final_guards import plain_terms

    guide = {"medications": [{"how_to_give": ["1회 5mL씩 하루 3번 먹여요."],
                              "cautions": ["이상반응이 생기면 멈춰요.", "중증 이상반응 시 먹이지 않아요."],
                              "common_side_effects": ["이상반응: 구역"]}]}  # fmt: skip
    plain_terms(guide)
    card = guide["medications"][0]
    assert card["cautions"] == ["부작용이 생기면 멈춰요.", "중증 부작용 시 먹이지 않아요."]  # 바꾸는 말은 모든 곳
    assert card["common_side_effects"] == ["부작용: 구역"]
    guide = {"medications": [{"cautions": ["과민증이 있으면 먹이지 않아요.", "과민반응이 생기면 멈춰요."]}]}
    plain_terms(guide)
    assert guide["medications"][0]["cautions"] == [
        "과민증(알레르기 등)이 있으면 먹이지 않아요.",
        "과민반응이 생기면 멈춰요.",
    ]
    assert card["how_to_give"] == ["1회 5mL씩 하루 3번 먹여요."]


# ------------------------------------------------------------ S11 후속 2차: 약사 확인 근거·구조
def test_no_reference_two_class_allergies_and_prn_keep_every_status():
    """참고자료 없음 + 계열 알레르기 둘 + 필요할 때 먹는 약: '세팔로스포린, 베타락탐 알레르기'처럼 상태가 빠지지 않는다.
    고정 문구 '공식 정보(연령 금기 등)를 못 찾았어요'도 짧은 모양('공식 정보 확인 필요')으로 줄일 수 있게 했다."""
    reason = _guide(dict(PRN_CEFACLOR), _llm(), "계란, 땅콩, 세팔로스포린, 베타락탐", references={})[
        "pharmacist_check"
    ]["reason"]
    # #162 리뷰: 머리말이 '확인됨'보다 길어져('관련 금기·주의 정보') 80자에 맞추려 근거를 짧은 말로 쓴다. 상태와 대상은 그대로
    assert reason == (
        "관련 금기·주의 정보: 세팔로스포린·베타락탐 알레르기(금기) / 확인 필요: 공식 정보 없음, 계란·땅콩 알레르기(첨가제), 간격·최대 횟수"
    )
    assert len(reason) <= 80


def test_prn_with_interval_in_usage_text_does_not_turn_on_check():
    """용법 글에 간격('4~6시간 간격')과 하루 최대 횟수가 있으면 '간격 확인' 약사 확인을 켜지 않는다.
    예전 규칙은 없는 키(min_interval_hours)를 봐서 간격이 적힌 해열제도 늘 켰다(저장 답 재생 54카드)."""
    med = _syrup(name="어린이해열시럽", daily_count=None, as_needed=True, max_daily_count=4,
                 usage="발열시 4~6시간 간격, 1일 최대 4회")  # fmt: skip
    check = _guide(med, _llm())["pharmacist_check"]
    assert check["needed"] is False
    no_interval = {**med, "usage": "열날 때", "max_daily_count": None}
    check = _guide(no_interval, _llm())["pharmacist_check"]
    assert check["needed"] is True and "간격" in check["reason"]


ITCH = {"name": "시네츄라시럽"}
COUGH_REF = "약국 안내(약봉투): [진해거담제] 기침을 줄이고 가래 배출을 돕는 약입니다."
ANTIBIOTIC_REF = "약국 안내(약봉투): [항생제] 세균 감염을 치료하는 항생제입니다."


@pytest.mark.parametrize(
    ("reason", "ref", "other_refs", "months", "patient", "want"),
    [
        # 함께 처방된 약의 종류: 기침약이 실제로 있을 때만
        ("다른 기침약과 겹치지 않는지 확인해 주세요.", "", [COUGH_REF], 84, "", True),
        ("다른 기침약과 겹치지 않는지 확인해 주세요.", "", [ANTIBIOTIC_REF], 84, "", False),
        # 나이: 참고자료의 나이 조건에 이 아이가 해당할 때만
        (
            "생후 10개월 아기에게 먹여도 되는지 확인해 주세요.",
            "주의: 만 2세 미만은 의사 지시 없이는 먹이지 않아요.",
            [],
            10,
            "",
            True,
        ),
        (
            "7세 아이에게 쓰는 것이 맞는지 확인해 주세요.",
            "주의: 만 2세 미만은 의사 지시 없이는 먹이지 않아요.",
            [],
            84,
            "",
            False,
        ),
        ("3세 아이에게 쓰지 않도록 정해진 연령 금기 약이에요.", "효능: 두드러기", [], 40, "", False),  # 참고자료에 없음
        # 제품 차이: 참고자료가 같은 성분 다른 제품이라고 적었을 때만
        (
            "같은 성분 제품의 제품별 차이를 약사에게 확인해 주세요.",
            "(같은 성분의 다른 제품 정보 — 제품별 차이는 약사 확인)",
            [],
            90,
            "",
            True,
        ),
        ("같은 성분 제품의 제품별 차이를 약사에게 확인해 주세요.", "[출처: 식약처 허가] 효능: 비염", [], 90, "", False),
        # 스테로이드 끊는 방법: 참고자료에 '갑자기 중단' 근거가 있을 때만
        ("끊는 방법을 약사에게 확인해 보세요.", "주의: 갑자기 중단하지 말고 서서히 줄여요.", [], 60, "", True),
        ("끊는 방법을 약사에게 확인해 보세요.", "효능: 감기", [], 60, "", False),
        # 아이 질환 메모
        ("신장 질환이 있어 용량을 확인해 주세요.", "", [], 60, "기저질환: 신장 질환", True),
        ("정제를 삼키기 어려우면 어떻게 먹일지 물어보세요.", "", [], 60, "", False),  # 일반 팁
    ],
)
def test_llm_pharmacist_reason_kept_only_with_grounds(reason, ref, other_refs, months, patient, want):
    from app.services.guide.llm_answer_fixes import _grounded_llm_reason

    assert _grounded_llm_reason(reason, ref, patient, {"name": "약"}, [ITCH], other_refs, months) is want


def test_dropped_growth_reason_moves_to_cautions_when_missing():
    """약사 확인에서 뺀 성장 주의(코 스테로이드)는 참고자료 근거가 있고 주의 칸에 없으면 주의 칸에 남긴다."""
    from app.services.guide.llm_answer_fixes import _demote_to_caution

    card = {"cautions": ["코피가 나면 쉬어요."]}
    _demote_to_caution(card, "키 성장이 느려질 수 있어 약사에게 물어보세요.", "주의: 소아의 성장 지연이 보고됐어요.")
    assert card["cautions"][-1] == "키 성장이 느려질 수 있어 약사에게 물어보세요."
    kept = {"cautions": ["오래 쓰면 성장을 살펴봐요."]}
    _demote_to_caution(kept, "키 성장이 느려질 수 있어 약사에게 물어보세요.", "주의: 소아의 성장 지연이 보고됐어요.")
    assert kept["cautions"] == ["오래 쓰면 성장을 살펴봐요."]  # 이미 있으면 겹쳐 넣지 않음


def test_caution_order_puts_stop_sentences_before_general_and_side_effect_lines():
    """금기·중단 문장이 일반 주의·부작용 목록 줄 뒤에 묻히지 않게 순서만 바꾼다. 첫 칸(코드 자리)과 글자는 그대로."""
    from app.services.guide.final_guards import caution_order

    first = "식약처 연령 금기(DUR): 6세 미만 정제 금기."
    merged = ("1주일 먹여도 나아지지 않으면 진료받아요. 드물게 나타날 수 있는 증상: 설사, 구역 "
              "고름 같은 가래가 나오면 먹이기를 멈추고 의사와 상의해요.")  # fmt: skip
    guide = {"medications": [{"cautions": [first, "졸릴 수 있어요.", merged, "과당불내성이 있으면 먹이지 않아요."]}]}
    caution_order(guide)
    cau = guide["medications"][0]["cautions"]
    assert cau[0] == first
    assert cau[1] == "과당불내성이 있으면 먹이지 않아요."
    assert cau[2] == "졸릴 수 있어요."
    assert sorted(" ".join(cau).split()) == sorted(
        " ".join([first, "졸릴 수 있어요.", merged, "과당불내성이 있으면 먹이지 않아요."]).split()
    )


@pytest.mark.parametrize(
    "item",
    [
        "두드러기가 나면 멈춰요. 그럴 때는 바로 진료받아요.",  # 앞 문장에 기대는 문장 → 순서 그대로
        "식약처 허가정보: “과민반응 환자에게 투여하지 말 것”. 드물게 졸릴 수 있어요.",  # 인용 → 나누지 않음
    ],
)
def test_caution_order_keeps_dependent_or_quoted_items(item):
    from app.services.guide.final_guards import _order_sentences

    assert _order_sentences(item) == item


# ------------------------------------------------------------ S11 후속 3차: 약사 확인 이유 구조화
@pytest.mark.parametrize(
    ("part", "status", "detail"),
    [
        ("세팔로스포린 알레르기: 성분 정보에 금기로 적혀 있어요", "관련 금기·주의 정보", "금기"),
        ("이부프로펜 알레르기: 같은 성분이 들어 있는 약이에요", "관련 금기·주의 정보", "같은 성분"),
        ("천식: 식약처 허가정보에 금기·주의로 적혀 있어요", "관련 금기·주의 정보", "허가정보 금기·주의"),
        (
            "천식: 성분 정보에 주의 문장이 있어요",
            "관련 금기·주의 정보",
            "성분 정보 주의",
        ),  # 첨가제 규칙('…에 X이 있어요')에 걸리지 않음
        ("식약처 DUR 6세 미만 연령 금기예요", "관련 금기·주의 정보", "6세 미만 연령 금기(DUR)"),
        ("세팔로스포린: 허가 문장을 확인하지 못했어요. 약사에게 알려 주세요", "확인 필요", "허가 문장 못 찾음"),
        ("계란: 앱이 이 약의 첨가제를 확인하지 못했어요. 약사에게 꼭 알려 주세요.", "확인 필요", "첨가제"),
        (
            "이 약의 공식 정보(연령 금기 등)를 찾지 못했어요. 복용하기 전에 약사에게 꼭 확인해 주세요.",
            "확인 필요",
            "공식 정보 없음",
        ),
        (
            "처방전의 약 이름과 보험코드가 서로 다른 제품을 가리켜요. 어떤 약인지 약사에게 확인해 주세요.",
            "확인 필요",
            "약 이름·보험코드 불일치",
        ),
        ("1일 횟수가 처방전(3)과 약봉투(2)에서 달라요", "확인 필요", "1일 횟수가 처방전(3)과 약봉투(2)에서 달라요"),
        ("정해진 간격과 하루 최대 횟수를 지켜 먹이는지 물어보세요.", "질문", ""),  # LLM 문장은 코드 이유로 읽지 않음
    ],
)
def test_reason_items_separate_confirmed_from_needs_check(part, status, detail):
    from app.services.guide.pharmacist_reasons import classify

    item = classify(part)
    assert (item.status, item.detail) == (status, detail)


def test_single_reason_keeps_original_sentence_and_lone_code_reason_gets_long_form():
    from app.services.guide import service

    def fin(reason):
        card = {"medications": [{"pharmacist_check": {"needed": True, "reason": reason}}]}
        return service.finalize_pharmacist_reasons(card)["medications"][0]["pharmacist_check"]["reason"]

    assert fin(EGG) == EGG
    assert fin(service.AS_NEEDED_LIMIT_REASON) == service.AS_NEEDED_LIMIT_REASON
    # 짧은 코드 문구 + 들어가지 않는 긴 LLM 문장 → 코드 이유의 원래 문장
    assert fin(f"{service.NO_OFFICIAL_REFERENCE_REASON_SHORT}; {'가' * 70}") == service.NO_OFFICIAL_REFERENCE_REASON


def test_guide_llm_failed_reason_keeps_semicolon_join_for_chat():
    """챗봇(chat.bot._pharmacist_reason)은 ';'로 나눠 '자동 설명을 만들지 못했어요'만 뺀다 → 그 문구가 있으면 예전 이음."""
    from app.services.chat.bot import _pharmacist_reason
    from app.services.guide import service

    reason = f"{service.AS_NEEDED_LIMIT_REASON_SHORT}; 자동 설명을 만들지 못했어요"
    card = {"medications": [{"pharmacist_check": {"needed": True, "reason": reason}}]}
    out = service.finalize_pharmacist_reasons(card)["medications"][0]["pharmacist_check"]
    assert _pharmacist_reason(out) == service.AS_NEEDED_LIMIT_REASON_SHORT


def test_name_code_mismatch_reason_kept_next_to_llm_reason():
    """약 이름·보험코드 불일치 안내는 LLM 이유가 있어도 빠지지 않는다 (예전에는 이유가 이미 있으면 붙이지 않았다)."""
    from app.services.guide import service

    guide = {"medications": [{"medication_id": 1, "pharmacist_check": {"needed": True, "reason": "졸릴 수 있어요."}}]}
    out = service.require_pharmacist_check(guide, {1}, service.CODE_NAME_MISMATCH_REASON)
    reason = service.finalize_pharmacist_reasons(out)["medications"][0]["pharmacist_check"]["reason"]
    assert reason == f"{service.CODE_NAME_MISMATCH_REASON} / 졸릴 수 있어요."
    # 검수 전 안내는 예전처럼 다른 이유가 없을 때만
    guide = {"medications": [{"medication_id": 1, "pharmacist_check": {"needed": True, "reason": "졸릴 수 있어요."}}]}
    assert (
        service.require_pharmacist_check(guide, {1})["medications"][0]["pharmacist_check"]["reason"]
        == "졸릴 수 있어요."
    )


def test_condition_subject_is_not_called_allergy():
    from app.services.guide import service

    reason = "천식: 성분 정보에 주의 문장이 있어요; 세팔로스포린: 허가 문장을 확인하지 못했어요.; 먹이는 간격·하루 최대 횟수 확인"
    card = {"medications": [{"pharmacist_check": {"needed": True, "reason": reason}}]}
    out = service.finalize_pharmacist_reasons(card)["medications"][0]["pharmacist_check"]["reason"]
    assert out == (
        "관련 금기·주의 정보: 천식(성분 정보 주의) / 확인 필요: 세팔로스포린 알레르기(허가 문장 못 찾음), 먹이는 간격·하루 최대 횟수"
    )


def test_kidney_disorder_spelling_variants_are_plain_and_quotes_kept():
    from app.services.guide.final_guards import gloss

    text = "다음 경우에는 먹이지 마세요: 중증 신장장애(크레아티닌청소율이<25 mL/min), 신장장애가 있는 경우. “중증 신장장애”"
    out = gloss(text, None, set())
    assert out == (
        "다음 경우에는 먹이지 마세요: 심한 신장 기능 이상(크레아티닌청소율이<25 mL/min), 신장 기능 이상이 있는 경우. “중증 신장장애”"
    )
    assert gloss("정신장애가 있는 경우", None, set()) == "정신장애가 있는 경우"
