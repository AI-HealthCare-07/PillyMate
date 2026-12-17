"""#197 리뷰에서 잡은 문제의 회귀 테스트. DB·외부 API·LLM 호출 없음.

LLM 답만 정해 두고 generate_guide 전체를 돌린다: 약사 확인 이유가 잘리는 곳은 finalize가 아니라 그 앞의 LLM 답 검증
(generator._shorten)이라 finalize 단위 테스트로는 보이지 않았다. 약 정보는 저장소의 허가 원문 파일을 쓴다.
"""

import json
from datetime import date
from functools import cache
from typing import Any

import pytest

from app.services.guide import llm_answer_fixes as lf
from app.services.guide import service
from app.services.guide import taboo_notice as tn
from app.services.guide import unreviewed_drug_reference as udr
from app.services.guide.service import generate_guide


@cache
def _permit_texts() -> udr.PrefetchedSources:
    return udr.load_prefetched(udr.PREFETCHED_PATH)


@pytest.fixture(autouse=True)
def permit_texts(monkeypatch: pytest.MonkeyPatch) -> None:
    """루트 conftest는 빈 파일로 본다. 여기서는 저장소에 든 허가 원문을 쓴다."""
    monkeypatch.setattr(udr, "default_prefetched", _permit_texts)


def _med(name: str, *, as_needed: bool = False, form: str = "TABLET", medication_id: int = 1, **extra: Any) -> dict:
    return {
        "medication_id": medication_id,
        "name": name,
        "name_on_prescription": name,
        "dose_per_time": 1,
        "unit": "정",
        "daily_count": None if as_needed else 1,
        "total_days": 3,
        "as_needed": as_needed,
        "usage": "필요시" if as_needed else "식후 30분",
        "route": "ORAL",
        "dosage_form": form,
        **extra,
    }


def _guide(
    meds: list[dict],
    reason: str | None = None,
    *,
    months: int = 72,
    cautions: tuple[str, ...] = ("졸음이 올 수 있어요.",),
) -> list[dict]:
    answer = {
        "summary": "오늘 처방 약이에요.",
        "medications": [
            {
                "medication_id": m["medication_id"],
                "purpose": "증상을 줄이는 약이에요.",
                "how_to_give": ["식후 30분에 먹어요."],
                "cautions": list(cautions),
                "common_side_effects": ["소화불량"],
                "storage": "실온에 보관해요.",
                "pharmacist_check_needed": bool(reason),
                "pharmacist_check_reason": reason,
            }
            for m in meds
        ],
        "home_care_picks": [],
    }
    year, month = divmod(2026 * 12 + 11 - months, 12)
    guide = generate_guide(
        {"birth_date": date(year, month + 1, 10).isoformat(), "weight_kg": 20, "allergies": ""},
        {
            "prescription_id": 1,
            "prescription_date": "2026-12-15",
            "diagnosis_user_input": "감기",
            "source_type": "PRESCRIPTION",
        },
        meds,
        call_llm=lambda _system, _user: json.dumps(answer, ensure_ascii=False),
    )
    assert guide["verification"]["generated_by"] == "LLM"  # 기본 가이드로 넘어가면 확인이 늘 통과한다
    return guide["medications"]


def _reason(card: dict) -> str:
    check = card["pharmacist_check"]
    assert check["needed"]
    assert len(check["reason"]) <= service.REASON_MAX and "…" not in check["reason"]
    return check["reason"]


# ------------------------------------------------------------ 1. 약사 확인 이유 80자
GENETIC = "갈락토오스 불내성, 유당분해효소 결핍증 같은 유전 질환이 있는지 약사에게 확인해 주세요."
GROWTH = (
    "소아 청소년기에는 용량 관련 성장지체가 나타날 수 있어 발육과 성장을 주의 깊게 관찰해야 하는지 "
    "약사에게 확인해 주세요."
)


def _sized(n: int) -> str:
    """참고자료에 근거가 있는 n자 이유 (한 글자 낱말로 길이만 맞춘다)."""
    head, tail = "갈락토오스 불내성, 유당분해효소 결핍증이 있는지 ", "약사에게 확인해 주세요."
    pad = n - len(head) - len(tail)
    return head + "꼭 " * (pad // 2) + " " * (pad % 2) + tail


# 41·42자: 간격 확인 이유와 이어 80자가 되는 경계, 49·50자: 프롬프트 한도, 53~55자: 원문 요약 안내와 이어 80자가 되는 경계
@pytest.mark.parametrize("size", [41, 42, 43, 49, 50, 53, 54, 55, 56, 61, 62, 63, 79, 80])
@pytest.mark.parametrize("as_needed", [True, False])
def test_grounded_llm_reason_is_never_cut(size, as_needed):
    llm = _sized(size)
    assert len(llm) == size
    card = _guide([_med("부광덱사메타손정", as_needed=as_needed)], llm)[0]
    reason = _reason(card)
    if as_needed:
        assert "간격" in reason  # 코드가 찾은 확인 이유가 먼저
    room = service.REASON_MAX - (len("확인 필요: 간격·최대 횟수 / ") if as_needed else 0)
    assert (llm in reason) == (size <= room)  # 온전히 들어가거나, 자리가 없으면 통째로 뺀다 (반 토막은 없음)
    text = " ".join(card["cautions"])
    assert "갈락토오스 불내성" in text and "유당분해효소 결핍증" in text  # 뺀 내용은 금기 목록에 이미 있다


def test_as_needed_interval_and_grounded_reason_are_both_whole():
    reason = _reason(_guide([_med("부광덱사메타손정", as_needed=True)], GENETIC)[0])
    assert reason == f"확인 필요: 간격·최대 횟수 / {GENETIC}"


@pytest.mark.parametrize("as_needed", [True, False])
def test_growth_advice_stays_whole_in_cautions(as_needed):
    """필요할 때 먹는 약은 LLM 이유만 남겨도 간격 이유가 다시 붙어 80자를 넘는다 → 성장 안내는 주의 칸에 남긴다."""
    card = _guide([_med("메치론정", as_needed=as_needed)], GROWTH)[0]
    assert GROWTH in card["cautions"]
    assert ("간격" in _reason(card)) == as_needed


LONG = (
    "갈락토오스 불내성, 유당분해효소 결핍증, 흡수장애 같은 유전적인 문제나 과민증이 있는지 먹이기 전에 "
    "약사에게 확인해 주세요."
)


def test_long_grounded_reason_survives_as_needed_interval_reason():
    """간격 이유가 뒤에 붙어 이유 칸에 들어가지 않는 LLM 이유: generate_guide 끝에서 사라지지 않고 주의 칸에 온전히 남는다."""
    llm = "소화성 궤양, 위장관 출혈, 췌장염, 복부 팽만감, 식욕부진 등이 나타날 수 있는 약인지 약사에게 확인해 주세요."
    assert 61 < len(llm) <= service.REASON_MAX
    card = _guide([_med("부광덱사메타손정", as_needed=True)], llm)[0]
    assert "간격" in _reason(card)
    assert llm in _reason(card) + " ".join(card["cautions"])


def test_grounded_reason_without_room_moves_to_cautions():
    """80자 안이지만 뒤에 붙는 간격 이유와 함께는 들어가지 않는 이유: 주의 칸에 없던 내용이면 그대로 옮긴다."""
    card = {"medication_id": 1, "cautions": ["가.", "나.", "다.", "라."], "pharmacist_check": {"reason": "간격 확인"}}
    ref = {
        1: "[식약처 원문 요약] 투여 금기: 과민증 환자, 갈락토오스 불내성, 유당분해효소 결핍증, 흡수장애 등의 유전적인 문제"
    }
    assert 61 < len(LONG) <= service.REASON_MAX
    out = lf.keep_dropped_reasons({"medications": [card]}, {1: f"간격 확인; {LONG}"}, ref)["medications"][0]
    assert out["cautions"][:3] == ["가.", "나.", "다."] and out["cautions"][3].startswith("라.")
    assert LONG in out["cautions"][3]
    again = lf.keep_dropped_reasons({"medications": [out]}, {1: f"간격 확인; {LONG}"}, ref)["medications"][0]
    assert " ".join(again["cautions"]).count(LONG) == 1
    other = {"medication_id": 1, "cautions": ["가."], "pharmacist_check": {"reason": "간격 확인"}}
    lf.keep_dropped_reasons({"medications": [other]}, {1: f"간격 확인; {LONG}"}, {1: "[식약처 원문 요약] 효능: 감기."})
    assert other["cautions"] == ["가."]  # 참고자료에 없는 내용은 옮기지 않는다


def test_permit_summary_note_returns_when_llm_reason_gives_way():
    """원문 요약 안내를 비켜 두고 남긴 LLM 이유가 병용 금기 이유에 밀려 빠지면, 안내까지 함께 사라지지 않는다."""
    combo = service.COMBINATION_DUR_REASON
    ref = {
        1: "[식약처 원문 요약] 투여 금기: 과민증 환자, 갈락토오스 불내성, 유당분해효소 결핍증, 흡수장애 등의 유전적인 문제"
    }
    joined = {1: f"{LONG}; {combo}"}
    card = {"medication_id": 1, "cautions": ["가."], "pharmacist_check": {"needed": True, "reason": joined[1]}}
    guide = lf.keep_dropped_reasons(service.finalize_pharmacist_reasons({"medications": [card]}), joined, ref)
    card = guide["medications"][0]
    assert "함께 처방된 약 금기(DUR)" in _reason(card) and "식약처 원문 요약" in _reason(card)
    assert LONG in card["cautions"]


def test_growth_advice_does_not_push_out_other_cautions():
    first = tuple(f"{n}째 주의예요." for n in ("첫", "둘", "셋", "넷"))
    card = _guide([_med("메치론정", as_needed=True)], GROWTH, cautions=first)[0]
    text = " ".join(card["cautions"])
    assert len(card["cautions"]) <= lf.MAX_CAUTIONS
    assert all(c in text for c in first) and GROWTH in text and "전신 진균 감염증" in text


def test_dose_check_is_not_cut_behind_permit_summary_reason():
    reason = _reason(_guide([_med("부광덱사메타손정")], "1회 용량이 아이에게 많아 보여요. 약사에게 확인해 주세요.")[0])
    assert "1회 용량" in reason


# ------------------------------------------------------------ 2. 병용 머리말 아래 약 이름
FLUCONAZOLE = {"name": "디푸루칸캡슐50밀리그람", "form": "CAPSULE", "item_seq": "200511060"}


def test_drug_names_are_not_shown_as_general_taboo():
    text = " ".join(_guide([_med(**FLUCONAZOLE)], months=30)[0]["cautions"])
    assert "에르고타민, 디히드로에르고타민을 투여받고 있는 경우" in text
    assert "400 mg 또는 그 이상" in text and "피모짓, 퀴니딘과 함께 사용하는 경우" in text
    assert "에르고타민을 투여받고 있는 경우, 갈락토오스 불내성" in text  # 다음 항목에는 병용 조건이 붙지 않는다


# ------------------------------------------------------------ 3. 같은 나이 금기 반복
@pytest.mark.parametrize(
    "caution",
    [
        "12세 미만 소아가 먹으면 안 돼요.",
        "12세 미만 소아는 복용하면 안 되는 약이에요.",
        "12세 미만에게는 사용하면 안 됩니다.",
        "12세 미만에게 투여해서는 안 된다고 해요.",
    ],
)
def test_same_age_taboo_is_not_repeated(caution):
    card = _guide(
        [_med("벨라제정")], "12세 미만 소아가 먹으면 안 되는 약이라 약사에게 확인해 주세요.", cautions=(caution,)
    )[0]
    assert sum("12세 미만" in c for c in card["cautions"]) == 1
    assert _reason(card).count("12세 미만") == 1


@pytest.mark.parametrize(
    "caution",
    [
        "12세 미만 소아가 먹으면 안전한지 확인되지 않았어요.",
        "12세 미만은 수술 뒤에 먹으면 안 돼요.",
        "2세 미만 소아가 먹으면 안 돼요.",
        "12세 이하 소아가 먹으면 안 돼요.",
    ],
)
def test_different_or_weaker_age_sentence_does_not_replace_label_taboo(caution):
    card = _guide([_med("벨라제정")], None, cautions=(caution,))[0]
    assert "허가정보상 12세 미만에게는 먹이지 않는 약이에요." in card["cautions"]
    assert "12세 미만" in _reason(card)


@pytest.mark.parametrize("text", ["12세 미만이 먹으면 안전한가요?", "12세 미만이 먹으면 안 좋을 수 있어요."])
def test_safety_question_is_not_a_prohibition(text):
    assert not service.states_same_age_taboo(text, "12세미만")


# ------------------------------------------------------------ 4. 신생아·미숙아만 가리키는 금기
def test_newborn_taboo_is_not_shown_to_fifteen_year_old():
    text = " ".join(_guide([_med("페니라민정")], months=180)[0]["cautions"])
    assert "신생아" not in text and "미숙아" not in text
    assert "녹내장" in text and "MAO 억제제" in text


@pytest.mark.parametrize(
    ("item", "months", "excluded"),
    [
        ("미숙아 및 신생아", 11, False),  # 12개월 기준은 그대로
        ("미숙아 및 신생아", 12, True),
        ("미숙아 및 신생아", None, False),  # 나이를 모르면 빼지 않는다
        ("핵황달이 있는 신생아", 180, True),
        ("신생아, 영아", 180, False),
        ("핵황달 환자 또는 신생아", 180, False),
        ("고빌리루빈혈증, 신생아", 180, False),
        ("황달 환자(신생아)", 180, False),  # 괄호 안에만 있음
    ],
)
def test_newborn_only_item_by_age(item, months, excluded):
    row = tn.classify(tn.split_items(f"1) {item}")[0], months, [], "정제")
    assert (row["class"] == "not_applicable") == excluded


# ------------------------------------------------------------ 5. 참고자료에 없는 병 이름
def test_ungrounded_disease_is_not_shown():
    card = _guide([_med("부광덱사메타손정")], "갈락토오스 불내성, 유당분해효소 결핍증, 뇌전증이 있는지 확인해 주세요.")[
        0
    ]
    assert "뇌전증" not in _reason(card) + " ".join(card["cautions"])


def test_ungrounded_disease_is_not_moved_to_cautions():
    card = _guide([_med("메치론정")], "성장지체와 뇌전증이 나타날 수 있는지 약사에게 확인해 주세요.")[0]
    assert "뇌전증" not in _reason(card) + " ".join(card["cautions"])


REF = "[식약처 원문 요약] 투여 금기: 유당 불내성 등의 유전적인 문제가 있는 환자(아스파탐 함유). 고혈당 환자."


@pytest.mark.parametrize(
    ("reason", "missing"),
    [
        ("심장 기능 장애나 고마그네슘혈증이 있는지 확인해 주세요.", False),  # 허가 문서는 '심기능 장애'로 줄여 쓴다
        ("신장 장애가 있는지 확인해 주세요.", False),
        ("당뇨나 녹내장이 있는지 확인해 주세요.", True),
        ("천식이나 고혈압이 있는지 확인해 주세요.", True),
    ],
)
def test_organ_names_match_permit_abbreviations(reason, missing):
    ref = "투여 금기: 신장애 환자. 심기능 장애, 고마그네슘혈증 환자는 의사 또는 약사와 상의하십시오."
    assert bool(lf._unsupported_diseases(reason, ref)) is missing
    assert lf._unsupported_diseases("심장 질환이 있는지 확인해 주세요.", "투여 금기: 신장애 환자.") == ["심장"]


@pytest.mark.parametrize(
    ("reason", "grounded"),
    [
        ("유당 불내성 등 유전적 문제가 있는지 약사에게 확인해 주세요.", True),
        ("유당 불내성, 유전적인 문제 여부와 아스파탐 함유를 확인해 주세요.", True),
        ("유당 불내성, 아스파탐, 카페인 문제가 있는지 확인해 주세요.", False),  # 성분 이름
        ("유당 불내성, 유전적 문제, 고혈압이 있는지 확인해 주세요.", False),  # '고혈당'과 앞 두 글자가 같음
        ("6세 아이에게 먹여도 되는지 약사에게 확인해 주세요.", False),
    ],
)
def test_every_medical_word_needs_reference(reason, grounded):
    assert lf._reason_in_reference(reason, REF) is grounded


# ------------------------------------------------------------ 6. 2차 리뷰 (bf31946)
@pytest.mark.parametrize(
    ("text", "same"),
    [
        ("12세 이하 소아는 필요 시에도 먹이지 마세요.", True),  # '필요' 뒤에서 끊으면 나이와 금지 말이 갈라졌다
        ("12세 이하 소아에게는 주요 성분 때문에 먹이면 안 돼요.", True),
        ("12세 이하 소아는 치료 중 먹이지 마세요.", True),
        ("12세 이하 소아는 필요 시 수술 뒤에 먹이지 마세요.", False),  # 다른 조건은 전처럼 금지를 대신하지 못한다
        ("12세 이하 소아는 필요 시 안전성이 확립되지 않았어요.", False),
    ],
)
def test_noun_ending_in_yo_does_not_split_age_sentence(text, same):
    assert service.states_same_age_taboo(text, "12세이하") is same


@pytest.mark.parametrize(
    ("text", "parts"),
    [
        ("12세 이하 소아에게는 먹이지 마세요. 열이 나면 쉬어요.", 2),
        ("열이 나면 먹여요 12세 이하 소아는 확립되지 않았어요.", 2),  # 마침표 없이 끝난 해요체는 전처럼 끊는다
        ("12세 이하에게는 먹이지 않아요 수술 뒤에는 바로 진료받으세요.", 2),
        ("필요 시 주요 성분과 중요 정보를 확인해요.", 1),
    ],
)
def test_age_sentence_split_keeps_sentence_endings(text, parts):
    assert len(service._AGE_SENTENCE_SPLIT.split(text)) == parts


def test_label_age_taboo_not_added_twice_after_noun_ending_in_yo():
    taboo = {1: service.LabelAgeTaboo("12세", "허가정보상 12세 이하에게는 먹이지 않는 약이에요.", op="이하")}
    card = {
        "medication_id": 1,
        "cautions": ["12세 이하 소아는 필요 시에도 먹이지 마세요."],
        "pharmacist_check": {"needed": False, "reason": None},
    }
    out = service.apply_reference_age_taboos({"medications": [card]}, taboo)["medications"][0]
    assert out["cautions"] == ["12세 이하 소아는 필요 시에도 먹이지 마세요."]


GROWTH_REF = "주의: 소아의 성장 지연이 보고됐어요."


def test_growth_reason_already_in_cautions_counts_as_handled():
    """같은 주제가 이미 주의 칸에 있으면 True: 호출부가 이 이유를 이유 칸에 다시 잇지 않는다."""
    card = {"cautions": ["오래 쓰면 성장을 살펴봐요."]}
    assert lf._demote_to_caution(card, "키 성장이 느려질 수 있어 약사에게 물어보세요.", GROWTH_REF) is True
    assert card["cautions"] == ["오래 쓰면 성장을 살펴봐요."]
    other = {"cautions": ["코피가 나면 쉬어요."]}
    assert lf._demote_to_caution(other, "열이 나면 약사에게 물어보세요.", GROWTH_REF) is False  # 주제가 아니면 그대로
    assert other["cautions"] == ["코피가 나면 쉬어요."]


@pytest.mark.parametrize("as_needed", [True, False])
def test_growth_advice_already_in_cautions_is_not_repeated(as_needed):
    caution = "오래 먹으면 키 성장이 늦어질 수 있어 성장을 살펴 주세요."
    card = _guide([_med("메치론정", as_needed=as_needed)], GROWTH, cautions=(caution,))[0]
    text = " ".join(card["cautions"])
    assert caution in text and GROWTH not in text
    assert GROWTH not in _reason(card)
    assert ("간격" in _reason(card)) == as_needed


def test_duplicate_taboo_items_keep_first_position():
    """원문에 두 번 나온 금기('이 약 … 과민반응')는 한 번만 쓰되 첫 자리에 둔다 (예전: 목록 맨 뒤로 밀림)."""
    card = _guide([_med("뮤코세린캅셀(아세틸시스테인)", form="CAPSULE", item_seq="199600087")], None)[0]
    text = " ".join(card["cautions"])
    assert text.count("과민반응") == 1
    assert text.index("과민반응") < text.index("십이지장궤양") < text.index("갈락토오스")
