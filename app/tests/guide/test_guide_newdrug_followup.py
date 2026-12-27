"""신규 성분 평가(처음 보는 제품 168품목)에서 찾은 후처리 누락의 회귀 테스트. DB·외부 API·LLM 호출 없음.

1. 금기 인식: 원문 꼴 때문에 금기 목록에서 빠지던 항목
   - '임산부와 소아'처럼 성인·소아 집단을 함께 적은 항목 → 성인 낱말 때문에 통째로 빠졌다
   - '18세 미만의 어린이와 청소년에게 사용해서는 안 된다'처럼 문장으로 쓴 나이 금기 → 나이 금기로 읽지 못했다
   - '중증의 간장애 환자: (이유 설명)'처럼 대상 뒤에 이유가 붙은 항목 → 이유 때문에 조건을 만들지 못했다
   - '… 함유하고 있으므로, … 환자에게는 투여하면 안 된다'처럼 이유 절이 앞에 붙은 금지 문장
2. 개봉 후 사용기한: 보관 칸이 아닌 칸('개봉 후 4주가 지났을 경우 남은 액을 사용하지 않는다')에 적힌 기한이 빠졌다
3. 병용 금기 약 이름: 허가 원문 '사이클로스포린'과 성분 표 '시클로스포린'의 표기 차이로 함께 처방된 약을 못 찾았다
4. 다른 투여 경로 문장: 먹는 약 카드 주의에 원문의 '근육주사시 …' 문장이 들어갔다
"""

import json
from datetime import date
from functools import cache
from typing import Any

import pytest

from app.services.guide import combination_notice as cn
from app.services.guide import llm_answer_fixes as lf
from app.services.guide import permit_storage as ps
from app.services.guide import taboo_notice as tn
from app.services.guide import unreviewed_drug_reference as udr
from app.services.guide.service import generate_guide

CHILD_MONTHS = 72


def _classify(text: str, months: int | None = CHILD_MONTHS) -> dict[str, Any]:
    return tn.classify({"text": text, "co_medication": False}, months, [], "TABLET")


# ------------------------------------------------------------ 1. 금기 인식
@pytest.mark.parametrize(
    ("text", "condition"),
    [("임산부와 소아", "소아인 경우"), ("임산부 및 소아(해당제제에 한함)", "소아(해당제제에 한함)인 경우")],
)
def test_adult_and_child_group_item_keeps_child_part(text, condition):
    c = _classify(text)
    assert c["class"] == "unknown" and c["condition"] == condition  # 적용 범위 괄호도 그대로 남는다


def test_adult_only_group_item_stays_out_of_scope():
    assert _classify("임부 및 수유부")["class"] == "out_of_scope"


def test_sentence_age_taboo_applies_to_younger_child():
    c = _classify("18세 미만의 어린이와 청소년에게 사용해서는 안 된다")
    assert c["class"] == "applies" and c["age_label"] == ["18", "세", "미만"]


def test_sentence_age_taboo_does_not_apply_to_older_patient():
    assert _classify("18세 미만의 어린이와 청소년에게 사용해서는 안 된다", months=250)["class"] == "not_applicable"


def test_sentence_age_with_other_condition_is_not_an_age_taboo():
    # 병용·용량 같은 다른 조건이 붙으면 나이만의 금기가 아니다
    assert _classify("18세 미만의 어린이와 청소년에게 이 약과 병용해서는 안 된다")["class"] != "applies"


def test_target_before_explanation_becomes_condition():
    c = _classify("중증의 간장애 환자: 이 약의 혈중농도가 증가할 수 있다.")
    assert c["class"] == "unknown" and c["condition"] == "중증의 간장애가 있는 경우"


@pytest.mark.parametrize(
    "text",
    [
        "중증의 간장애 환자 및 신장애 환자에게 투여하지 말 것",  # 뒤가 이유 설명이 아니다
    ],
)
def test_items_that_are_not_target_plus_explanation_are_unchanged(text):
    assert _classify(text)["class"] == "unparsed"


def test_bracketed_reason_after_target_is_dropped():
    """로페라미드의 '출혈성 대장염 환자 [이유]'가 가이드에 나가지 않던 것 (남은 문제 43)."""
    c = _classify("출혈성 대장염 환자 [증상이 악화될 우려가 있다]")
    assert (c["class"], c["condition"]) == ("unknown", "출혈성 대장염이 있는 경우")


def test_reason_clause_before_forbidding_sentence_is_dropped():
    text = "이 약은 유당을 함유하고 있으므로, 갈락토오스 불내성 등의 유전적인 문제가 있는 환자에게는 투 여하지 않아야 한다."
    assert tn._plain_item_condition(text, CHILD_MONTHS) == "갈락토오스 불내성 등의 유전적인 문제가 있는 환자인 경우"


def test_reason_clause_without_patient_target_is_not_rewritten():
    assert tn._reason_lead_target("이 약은 졸음을 유발하므로, 운전하는 사람에게 권하지 않는다.") is None


# ------------------------------------------------------------ 2. 개봉 후 사용기한 (보관 칸 밖)
def _sources(method: str, **sections: str) -> dict[str, Any]:
    return {"doc": {"storage_method": method, "sections": sections}, "easy": {}}


def test_opened_period_in_other_section_is_kept():
    texts = ps.sources_text(_sources("기밀용기, 실온(1~30℃)보관", precautions="4) 개봉 후 4주 이내에 사용한다."))
    assert "처음 뚜껑을 연 뒤에는 4주 안에 써요." in ps.render(ps.parse(texts), route_oral=False)


def test_opened_period_already_in_storage_is_not_added_twice():
    src = _sources("기밀용기", storage="개봉 후 28일 이내에 사용한다.", precautions="개봉 후 28일 이내에 사용한다.")
    assert ps.render(ps.parse(ps.sources_text(src)), route_oral=False).count("28일") == 1


@pytest.mark.parametrize(
    "precautions",
    [
        "개봉 후 4주 이내에 사용한다. 개봉한 후에는 1회만 즉시 사용하고 버린다.",  # 1회용·다회용이 섞인 허가
        "개봉 후 4주 이내에 사용한다. 1회용 제품은 개봉 후 1개월 이내에 사용한다.",  # 기간이 둘
    ],
)
def test_ambiguous_opened_period_is_not_guessed(precautions):
    assert ps.sources_text(_sources("기밀용기", precautions=precautions)) == ["기밀용기"]


# ------------------------------------------------------------ 3. 병용 금기 약 이름 표기 차이
@pytest.mark.parametrize(("text", "partner"), [("사이클로스포린", "시클로스포린"), ("시클로스포린", "사이클로스포린")])
def test_cyclo_spelling_finds_co_prescribed_drug(text, partner):
    hit = cn.find(f"다음 약물을 투여중인 환자: {text}, 타크롤리무스", {partner}, "내복")
    assert hit is not None and hit[2] == (partner,)


def test_other_names_are_not_matched_by_spelling_rule():
    assert cn.find("다음 약물을 투여중인 환자: 사이클로스포린", {"아목시실린"}, "내복") is None
    assert (
        cn.find("다음 약물을 투여중인 환자: 메칠페니데이트", {"메틸페니데이트"}, "내복") is not None
    )  # 기존 표기 규칙 유지


# ------------------------------------------------------------ 4. 다른 투여 경로 문장
CAUTIONS = [
    "이 약의 근육주사시 아나필락시스가 나타날 수 있어요. 두드러기가 생기면 멈추고 진료받아요.",
    "정맥주사 후 어지러움이 생길 수 있어요.",
    "열이 나면 진료받아요.",
]


def test_injection_sentence_is_dropped_from_oral_card_keeping_other_sentences():
    out = {"medications": [{"medication_id": 1, "cautions": list(CAUTIONS)}]}
    lf._drop_other_route(out, {1: {"route": "내복"}})
    assert out["medications"][0]["cautions"] == ["두드러기가 생기면 멈추고 진료받아요.", "열이 나면 진료받아요."]


def test_injection_card_keeps_injection_sentences():
    out = {"medications": [{"medication_id": 1, "cautions": list(CAUTIONS)}]}
    lf._drop_other_route(out, {1: {"route": "주사"}})
    assert out["medications"][0]["cautions"] == CAUTIONS


def test_mention_of_injection_without_timing_is_kept():
    out = {"medications": [{"medication_id": 1, "cautions": ["주사제와 함께 쓰는지 약사에게 알려 주세요."]}]}
    lf._drop_other_route(out, {1: {"route": "내복"}})
    assert out["medications"][0]["cautions"] == ["주사제와 함께 쓰는지 약사에게 알려 주세요."]


# ------------------------------------------------------------ 서비스 경로 전체 (generate_guide, 저장소 허가 원문 파일)
@cache
def _permit_texts() -> udr.PrefetchedSources:
    return udr.load_prefetched(udr.PREFETCHED_PATH)


@pytest.fixture
def permit_texts(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(udr, "default_prefetched", _permit_texts)


def _med(name: str, route: str = "ORAL", form: str = "TABLET", unit: str = "정") -> dict[str, Any]:
    return {
        "name": name,
        "name_on_prescription": name,
        "dose_per_time": 1,
        "unit": unit,
        "daily_count": 2,
        "total_days": 5,
        "as_needed": False,
        "usage": "하루 2번",
        "route": route,
        "dosage_form": form,
    }


def _run(med: dict[str, Any], cautions: list[str], reason: str | None = None) -> dict:
    answer = {
        "summary": "오늘 처방 약이에요.",
        "medications": [
            {
                "medication_id": 1,
                "purpose": "증상을 줄이는 약이에요.",
                "how_to_give": ["처방대로 써요."],
                "cautions": cautions,
                "common_side_effects": ["두통"],
                "storage": "실온에 보관해요.",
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


@pytest.mark.usefixtures("permit_texts")
def test_service_sentence_age_taboo_reaches_card():
    # 허가 금기 '… 따라서 이 약은 18세 미만의 어린이와 청소년에게 사용해서는 안 된다' (6세 아이)
    card = _run(_med("바소필정240밀리그램(은행엽건조엑스)"), ["두드러기가 생기면 멈추고 진료받아요."])
    assert card["cautions"][0] == "허가정보상 18세 미만에게는 먹이지 않는 약이에요."
    assert card["pharmacist_check"]["needed"] and "18세 미만" in card["pharmacist_check"]["reason"]
    assert any("과민증" in c for c in card["cautions"])  # 기존 금기 목록은 그대로
    assert "두드러기가 생기면 멈추고 진료받아요." in card["cautions"]


@pytest.mark.usefixtures("permit_texts")
def test_service_opened_period_from_other_section_reaches_storage():
    # 허가 원문 적용상의 주의 '개봉 후 4주가 지났을 경우 남은 액을 사용하지 않는다' (보관 칸에는 기한 없음)
    card = _run(_med("투리온점안액(베포타스틴베실산염)", "EXTERNAL", "EYE_DROP", "방울"), ["눈이 붓면 진료받아요."])
    assert "처음 뚜껑을 연 뒤에는 4주가 지나면 쓰지 마세요." in card["storage"], card["storage"]
    assert "실온(1~30℃)" in card["storage"]  # 원래 보관 조건은 그대로


@pytest.mark.usefixtures("permit_texts")
def test_service_injection_sentence_is_dropped_from_oral_card():
    cautions = [
        "이 약의 근육주사시 아나필락시스가 나타날 수 있어요. 두드러기가 생기면 멈추고 진료받아요.",
        "열이 계속 나면 진료받아요.",
    ]
    card = _run(_med("자니틴정(니자티딘)"), cautions)
    text = " ".join(card["cautions"])
    assert "근육주사" not in text
    assert "두드러기가 생기면 멈추고 진료받아요." in card["cautions"] and "열이 계속 나면 진료받아요." in text
