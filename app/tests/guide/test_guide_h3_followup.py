"""H3 독립 평가(처음 보는 성분 58품목)에서 찾은 후처리 오류의 회귀 테스트. DB·외부 API·LLM 호출 없음.

1. 보관: 원문 '첫 개봉 후 45일 안에 사용해야 한다'의 '사용해야' 속 '용해'를 '물을 넣어 약을 만든 뒤'로 읽었다
2. 보관: '개봉한 후에는 실온에서 차광보관하고 1개월이 지나면 사용하지 않는다'에서 '실온 보관'이 빠지고 기간 문장이 되풀이됐다
3. 보관: 원문이 '희석'만 말해도(주사제·소독약) '주스나 우유 등에 더 섞었다면 바로 먹여요'가 붙었다
4. 보관: 원문의 '흔들지 않는다'가 보관 칸을 허가 원문으로 다시 쓰면서 지워졌다
5. 약사 확인 이유: 허가 나이 금기 이유가 LLM 이유 앞에 붙어 80자를 넘으면 LLM 답 검증에서 '…확인해…'로 잘렸다
"""

import json
from datetime import date
from functools import cache
from typing import Any

import pytest

from app.services.guide import llm_answer_fixes as lf
from app.services.guide import permit_storage as ps
from app.services.guide import service
from app.services.guide import unreviewed_drug_reference as udr
from app.services.guide.service import generate_guide


def _render(*texts: str, oral: bool = True) -> str:
    return ps.render(ps.parse(list(texts)), route_oral=oral)


# ------------------------------------------------------------ 1~4. 보관 문장 (허가 원문 → 정해진 쉬운 말)
@pytest.mark.parametrize("verb", ["사용해야 한다", "복용해야 한다", "사용해 주십시오"])
def test_use_verb_is_not_reconstitution(verb):
    text = _render("기밀용기, 실온(1~30℃)보관", f"이 약은 첫 개봉 후 45일 안에 {verb}")
    assert "물을 넣어" not in text
    assert "처음 뚜껑을 연 뒤에는 45일 안에" in text


@pytest.mark.parametrize("src", ["현탁 후 냉장 보관하고 14일 이내에 사용한다", "물에 용해한 후 7일 이내에 사용한다"])
def test_real_reconstitution_keeps_made_term(src):
    assert "물을 넣어 약을 만든 뒤에는" in _render(src)


def test_room_storage_after_opening_is_kept_and_not_repeated():
    text = _render(
        "차광한 기밀용기, 냉장(2~8℃)보관",
        "개봉한 후에는 실온에서 차광보관하고 개봉 후 1개월이 지났을 경우 남은 액을 사용하지 않는다",
        "실온에서 보관 시 개봉 후 1개월이 초과하는 경우 사용하지 않는다",
        oral=False,
    )
    assert "냉장고(2~8℃)에 보관해요" in text
    assert "처음 뚜껑을 연 뒤에는 실온에서 빛을 피해 보관하고, 1개월이 지나면 쓰지 마세요." in text
    assert text.count("1개월") == 1


def test_exceeding_period_means_do_not_use_after():
    text = _render("첫 개봉 후 28일을 초과하는 경우 사용하지 않는다", oral=False)
    assert "28일이 지나면 쓰지 마세요" in text


def test_plain_dilution_is_not_juice_or_milk():
    text = _render("살균하지 않은 희석액은 만든 즉시 사용하며 잔여분은 버린다", oral=False)
    assert "주스" not in text and "우유" not in text and "먹여요" not in text
    assert "희석한 뒤에는 바로 쓰고, 남은 약은 버려요." in text


def test_juice_dilution_keeps_juice_term():
    assert "주스나 우유 등에 더 섞었다면 바로 먹여요" in _render("주스나 우유에 섞은 경우 즉시 복용한다")


def test_dilution_with_two_periods_stays_verbatim():
    src = "희석 후 제품은 2°C-8°C에서 최대 24시간, 실온에서 최대 4시간까지 보관 가능하다"
    text = _render("밀봉용기, 차광하여 냉장(2~8°C)보관", src, oral=False)
    assert f"(설명서: {src})" in text  # 조건마다 기간이 달라 틀로 줄이지 않는다
    assert "원문대로 다뤄요" not in text


@pytest.mark.parametrize(
    "src", ["냉동하거나 흔들지 않는다", "조제 시 바이알을 흔들지 말 것", "흔들어서는 안된다", "흔들어 섞지 마십시오"]
)
def test_do_not_shake_is_kept(src):
    assert "흔들지 마세요." in _render("밀봉용기, 냉장(2~8℃)보관", src, oral=False)


def test_shake_before_use_is_not_a_storage_rule():
    assert "흔들지" not in _render("실온(1~30℃)보관", "잘 흔들어 사용한다")


# ------------------------------------------------------------ 5. 약사 확인 이유 80자 (LLM 답 검증 전에 맞춤)
def test_long_joined_reason_is_fit_before_validation():
    llm = (
        "18세 이하 소아에 대한 효과와 안전성이 확립되지 않았다고 되어 있어, 6세에게 써도 되는지 약사에게 확인해 주세요."
    )
    card = {
        "medication_id": 1,
        "cautions": ["허가정보상 18세 이하에게는 먹이지 않는 약이에요."],
        "pharmacist_check_needed": True,
        "pharmacist_check_reason": service._merge_reasons(["허가사항상 18세 이하 금기예요", llm]),
    }
    assert len(card["pharmacist_check_reason"]) > service.REASON_MAX
    lf._fit_reason_before_validation({"medications": [card]}, {1: ""})
    reason = card["pharmacist_check_reason"]
    assert len(reason) <= service.REASON_MAX and "…" not in reason
    assert reason.startswith("허가사항상 18세 이하")  # 코드가 찾은 금기는 남는다


def test_short_joined_reason_is_untouched():
    reason = service._merge_reasons(["허가사항상 18세 이하 금기예요", "함께 먹는 약이 있는지 확인해 주세요."])
    card = {"medication_id": 1, "cautions": [], "pharmacist_check_needed": True, "pharmacist_check_reason": reason}
    lf._fit_reason_before_validation({"medications": [card]}, {1: ""})
    assert card["pharmacist_check_reason"] == reason


# ------------------------------------------------------------ 서비스 경로 전체 (generate_guide, 저장소 허가 원문 파일)
@cache
def _permit_texts() -> udr.PrefetchedSources:
    return udr.load_prefetched(udr.PREFETCHED_PATH)


@pytest.fixture
def permit_texts(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(udr, "default_prefetched", _permit_texts)


def _run(med: dict[str, Any], reason: str | None, storage: str = "실온에 보관해요.") -> dict:
    answer = {
        "summary": "오늘 처방 약이에요.",
        "medications": [
            {
                "medication_id": 1,
                "purpose": "증상을 줄이는 약이에요.",
                "how_to_give": ["처방대로 써요."],
                "cautions": ["두드러기가 생기면 멈추고 진료받아요."],
                "common_side_effects": ["두통"],
                "storage": storage,
                "pharmacist_check_needed": bool(reason),
                "pharmacist_check_reason": reason,
            }
        ],
        "home_care_picks": [],
    }
    guide = generate_guide(
        {"birth_date": date(2020, 12, 10).isoformat(), "weight_kg": 20, "allergies": ""},
        {
            "prescription_id": 1,
            "prescription_date": "2026-12-15",
            "diagnosis_user_input": "감기",
            "source_type": "PRESCRIPTION",
        },
        [dict(med, medication_id=1)],
        call_llm=lambda _system, _user: json.dumps(answer, ensure_ascii=False),
    )
    assert guide["verification"]["generated_by"] == "LLM"
    return guide["medications"][0]


def _external(name: str, form: str) -> dict:
    return {
        "name": name,
        "name_on_prescription": name,
        "dose_per_time": 1,
        "unit": "방울",
        "daily_count": 2,
        "total_days": 5,
        "as_needed": False,
        "usage": "하루 2번",
        "route": "EXTERNAL",
        "dosage_form": form,
    }


@pytest.mark.usefixtures("permit_texts")
def test_service_same_storage_event_is_said_once():
    # 원문 '치료 후 남은 약은 폐기하십시오'와 '… 폐기할 것'이 두 칸에 있어 같은 문장이 두 번 붙었다
    card = _run(_external("닥터로반연고(무피로신)", "OINTMENT"), None)
    assert card["storage"].count("치료가 끝나고 남은 약은 버려요") == 1, card["storage"]


@pytest.mark.usefixtures("permit_texts")
def test_service_antiseptic_has_no_juice_or_milk():
    card = _run(_external("그린헥시딘액5%(클로르헥시딘글루콘산염액)", "SOLUTION"), None)
    assert "주스" not in card["storage"] and "먹여요" not in card["storage"], card["storage"]


@pytest.mark.usefixtures("permit_texts")
def test_service_permit_age_reason_is_not_cut():
    # 허가 금기 '15세 미만의 어린이'(나이만 있는 항목) + LLM 이유 67자 → 예전: '허가사항상 15세 미만 금기예요; … 꼭 확…'
    med = {
        "name": "자니틴정(니자티딘)",
        "name_on_prescription": "자니틴정(니자티딘)",
        "dose_per_time": 1,
        "unit": "정",
        "daily_count": 2,
        "total_days": 3,
        "as_needed": False,
        "usage": "하루 2번",
        "route": "ORAL",
        "dosage_form": "TABLET",
    }
    llm = "15세 미만 어린이에게는 안전성이 확립되지 않았다고 되어 있어, 6세 아이에게 먹여도 되는지 약사에게 꼭 확인해 주세요."
    card = _run(med, llm)
    reason = card["pharmacist_check"]["reason"]
    assert card["pharmacist_check"]["needed"]
    assert len(reason) <= service.REASON_MAX and "…" not in reason, reason
    assert "15세 미만" in reason
    assert card["cautions"][0] == "허가정보상 15세 미만에게는 먹이지 않는 약이에요."  # 주의 칸의 나이 금기는 그대로
