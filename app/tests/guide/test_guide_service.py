"""generate_guide(): 확정 API·DB 모양 입력 → 가이드 (가짜 LLM으로, 키 없이)

입력은 AI-1 OCR 예시(해솔소아청소년과의원, 2026-11-12)를 보호자가 확정한 뒤 DB에 저장된 모양으로 적었다.
"""

from __future__ import annotations

import json
from typing import Any

import pytest

from app.services.guide.generator import RESOURCE_DIR, _short
from app.services.guide.service import disease_groups_of, generate_guide, normalize_medication

CHILD = {"birth_date": "2023-04-02", "weight_kg": 16.9, "allergies": "계란, 우유"}
PRESCRIPTION = {
    "prescription_id": 12,
    "prescription_date": "2026-11-12",
    "diagnosis_user_input": "기침감기",
    "symptom_notes": "기침, 콧물",
}
MEDS: list[dict[str, Any]] = [
    {
        "medication_id": 41,
        "name": "세파클러건조시럽(내복)/60(1)mL/병",
        "dose_per_time": 4.2,
        "unit": "mL",
        "daily_count": 3,
        "total_days": 5,
        "as_needed": False,
        "max_daily_count": None,
        "usage": "가루약,물약 따로 식후 30분",
        "route": "ORAL",
        "dosage_form": "DRY_SYRUP",
    },
    {
        "medication_id": 42,
        "name": "세토펜현탁액(아세트아미노펜)/100(1)mL/병",
        "dose_per_time": 5.0,
        "unit": "mL",
        "daily_count": None,
        "total_days": 3,
        "as_needed": True,
        "max_daily_count": 5,
        "usage": "필요시 (5)mL씩복용(사용)하세요",
        "route": "ORAL",
        "dosage_form": "SYRUP",
    },
]


def _fake_llm(system: str, user: str) -> dict[str, Any]:
    return {
        "summary": "3세 7개월 아이의 오늘 처방은 약 2가지예요.",
        "medications": [
            {
                "medication_id": m["medication_id"],
                "purpose": "처방받은 약",
                "how_to_give": ["정해진 양을 먹이세요."],
                "cautions": [],
                "common_side_effects": [],
                "storage": None,
                "pharmacist_check_needed": False,
                "pharmacist_check_reason": None,
            }
            for m in MEDS
        ],
        "home_care_picks": [],
    }


def _guide() -> dict[str, Any]:
    return generate_guide(CHILD, PRESCRIPTION, MEDS, call_llm=_fake_llm)


def test_corrected_respule_name_is_inhaler() -> None:
    """OCR이 '풀미코트레스풀'을 '풀미코트레스퓰'(맞는 이름)로 고쳐도 흡입제로 알아본다. 오타 철자 '레스풀'도 그대로 알아본다."""
    from app.services.guide.drug_reference import route_of_form
    from app.services.guide.merge import _form_of
    from app.services.guide.permit_ingredient_index import form_word

    for name in ("풀미코트레스퓰0.5mg", "풀미코트레스풀0.5mg"):
        m = normalize_medication({"medication_id": 1, "name": name, "route": "EXTERNAL", "dosage_form": "ETC"})
        assert m["dosage_form"] == "흡입제"
        assert _form_of(name)[0] == "흡입제"
    assert form_word("풀미코트레스퓰분무용현탁액0.5mg/2ml(부데소니드)") == "레스퓰"
    assert route_of_form("레스퓰") is None  # 흡입제는 내복·외용 확인을 하지 않는다


def test_codes_become_schema_values() -> None:
    m = normalize_medication(MEDS[0])
    assert (m["route"], m["dosage_form"], m["ingredient"]) == ("내복", "건조시럽", "cefaclor")
    assert MEDS[0]["route"] == "ORAL"  # 원래 값은 그대로


def test_liquid_and_class_tips_are_attached() -> None:
    tip_ids = {t["template_item_id"] for t in _guide()["with_this_medicine"]}
    assert "form.liquid.separate" in tip_ids  # 시럽 → 제형 팁
    assert "abx.finish" in tip_ids  # 세파클러 → 항생제 팁 (성분은 이름에서 찾음)
    assert "apap.interval" in tip_ids  # 세토펜 → 해열제 간격


def test_allergies_are_not_split_into_letters() -> None:
    assert _guide()["child"]["allergies"] == ["계란", "우유"]


def test_age_uses_prescription_date() -> None:
    assert _guide()["child"]["age_months"] == 43  # 2023-04-02 → 2026-11-12


@pytest.mark.parametrize(
    ("text", "groups"),
    [
        ("기침감기", ["cold_bronchitis"]),
        ("목감기, 접촉성 피부염", ["cold_bronchitis", "dermatitis"]),
        ("중이염", ["otitis_sinusitis"]),
        ("열이 나요", []),
    ],
)
def test_disease_group_from_guardian_input(text: str, groups: list[str]) -> None:
    assert disease_groups_of(text) == groups


def test_matches_schema() -> None:
    schema_path = RESOURCE_DIR / "schema" / "guide_content.schema.json"
    jsonschema = pytest.importorskip("jsonschema")
    jsonschema.validate(_guide(), json.loads(schema_path.read_text(encoding="utf-8")))


# ------------------------------------------------------------------ 카드 보관: 근거(참고자료 '보관:'·약봉투 보관)가 없거나 비면 안내 문구

GENERIC_STORAGE = "약 포장이나 설명서에 적힌 방법대로 보관해 주세요."


def _llm_writes_storage(system: str, user: str) -> dict[str, Any]:
    """LLM이 근거와 상관없이 모든 약에 보관법을 쓴 경우."""
    answer = _fake_llm(system, user)
    for card in answer["medications"]:
        card["storage"] = "실온에 보관해요."
    return answer


def _llm_fails(system: str, user: str) -> dict[str, Any]:
    raise ValueError("offline")


def _storage_of(references: dict[int, str], meds: list[dict[str, Any]] = MEDS, call_llm=_llm_writes_storage) -> dict:
    guide = generate_guide(CHILD, PRESCRIPTION, meds, references=references, call_llm=call_llm)
    return {c["medication_id"]: c["storage"] for c in guide["medications"]}


def test_llm_storage_without_reference_storage_gets_generic_text() -> None:
    """다른 제품 문서라 '보관:'이 빠진 참고자료(A1)·참고자료가 없는 약 → LLM이 쓴 보관법 대신 안내 문구."""
    storage = _storage_of(
        {41: "[출처: 경보세파클러건조시럽] (같은 성분의 다른 제품 정보 — 제품별 차이는 약사 확인) 효능: 세균 감염"}
    )
    assert storage == {41: GENERIC_STORAGE, 42: GENERIC_STORAGE}


def test_llm_storage_with_reference_storage_is_kept() -> None:
    storage = _storage_of({41: "[출처: 세파클러] 효능: 세균 감염 보관: 냉장 보관해요.", 42: "효능: 해열"})
    assert storage == {41: "실온에 보관해요.", 42: GENERIC_STORAGE}


@pytest.mark.parametrize("call_llm", [_fake_llm, _llm_fails], ids=["llm_left_storage_empty", "llm_failed"])
def test_empty_storage_gets_generic_text_even_with_reference_storage(call_llm) -> None:
    """참고자료에 '보관:'이 있어도 LLM이 비웠거나 실패하면 안내 문구 (참고자료 글자를 옮겨 쓰지 않는다)."""
    storage = _storage_of({41: "[출처: 세파클러] 효능: 세균 감염 보관: 냉장 보관해요."}, call_llm=call_llm)
    assert storage == {41: GENERIC_STORAGE, 42: GENERIC_STORAGE}


def test_pharmacy_bag_storage_is_kept() -> None:
    from app.services.guide.pharmacy_bag import pharmacy_fields

    meds = [{**MEDS[0], **pharmacy_fields({"storage": "냉장보관"})}, MEDS[1]]
    assert _storage_of({}, meds)[41] == "냉장보관"
    assert _storage_of({}, meds, call_llm=_llm_fails)[41] == "냉장보관"


# ------------------------------------------------------------------ 처방전 용법에 인쇄된 보관 (M3 남은 문제 1번)
# 처방전 용법 '식후 즉시, 냉장보관'이 있는데 카드 보관은 같은 제품 문서의 '1~25℃'·'실온'이 나가던 문제.
# 인쇄된 보관 글자를 카드에 그대로 쓰고, 같은 카드의 먹이는 법·주의에서 인쇄된 보관과 다른 보관 온도 문장을 뺀다.
# 문서 보관과 낱말이 달라도 약사 확인은 켜지 않는다: 문서 '1~25℃'는 범위라 냉장을 포함할 수 있고,
# 문서는 물에 타기 전 가루, 처방전은 탄 시럽 기준일 수 있어 낱말만 보고 '다르다'고 하면 오탐이다.

AUGMENTIN_REF = (
    "[출처: 오구멘틴듀오시럽] 효능: 세균 감염 흔한 부작용: 설사 "
    "보관: 1~25℃에 보관해요. 물에 탄 시럽은 약국 안내대로 보관해요."
)
CEFACLOR_REF = "[출처: 경보세파클러건조시럽] 효능: 세균 감염 보관: 빛을 피해 실온 보관해요."


@pytest.mark.parametrize(
    ("usage", "printed"),
    [
        ("식후 즉시, 냉장보관", "냉장보관"),
        ("식후 30분, 냉장 보관", "냉장 보관"),  # 인쇄된 띄어쓰기 그대로
        ("냉장보관 금지, 식후 30분", "냉장보관 금지"),  # '냉장보관'으로 줄이지 않는다
        ("차광, 실온보관", "차광, 실온보관"),
        ("식후 30분", None),
        ("서늘한 곳에 보관", None),  # 정해 둔 낱말 밖은 꺼내지 않는다
        (None, None),
        # 인쇄 글자째 꺼내면 '냉장보관'이 되어 뜻이 뒤집힌다 → '냉장 금지'로 꺼낸다 (#127 리뷰)
        ("식후 30분, 냉장보관하지 마세요", "냉장 금지"),
        ("냉장 보관하지 마십시오", "냉장 금지"),
        ("냉장보관하지 않도록 하세요", "냉장 금지"),
        ("차광, 냉장보관하지 마세요", "차광, 냉장 금지"),
        # 금지인지 확실하지 않으면 꺼내지 않는다 (허락이거나 냉장하라는 뜻이라 '냉장보관'도 '냉장 금지'도 확신할 수 없다)
        ("냉장보관하지 않아도 됩니다", None),
        ("차광, 냉장보관하지 않으면 효과가 떨어집니다", "차광"),
    ],
)
def test_storage_printed_in_usage(usage: str | None, printed: str | None) -> None:
    from app.services.guide.service import storage_printed_in_usage

    assert storage_printed_in_usage(usage) == printed


@pytest.mark.parametrize(
    ("text", "words"),
    [
        ("냉장보관", {"냉장"}),
        ("냉장보관 금지", {"냉장 금지"}),
        ("냉장 보관하지 말고, 빛을 피해 실온에 보관해요.", {"냉장 금지", "실온"}),  # '냉장'으로 보지 않는다
        ("빛을 피해 실온(1~30℃) 보관해요.", {"실온"}),  # '빛을 피해'를 '차광'으로 바꿔 읽지 않는다
        ("차광, 실온보관", {"차광", "실온"}),
        ("1~25℃에 보관해요.", set()),
        ("냉장보관하지 마세요", {"냉장 금지"}),  # '하지 마'도 금지 (2026-12-08)
        ("냉장 보관하지 마십시오", {"냉장 금지"}),
        ("냉장 보관하지 않도록 해요", {"냉장 금지"}),
        # 약봉투 카드용(좁게): 확실한 금지 표현(금지·하지 말·하지 마·하지 않도록)만 금지로 본다 (재리뷰)
        ("냉장보관하지 않으면 효과가 떨어져요", {"냉장"}),
        ("냉장 보관하지 않아도 돼요", {"냉장"}),
    ],
)
def test_bag_storage_words(text: str, words: set[str]) -> None:
    from app.services.guide.storage_wording import bag_storage_words

    assert bag_storage_words(text) == words


@pytest.mark.parametrize(
    ("text", "words"),
    [
        ("냉장보관", {"냉장"}),
        ("냉장 보관하지 말고, 빛을 피해 실온에 보관해요.", {"냉장 금지", "실온"}),
        ("냉장보관하지 마세요", {"냉장 금지"}),
        # 가이드 문장 검사용(넓게): '하지 않'도 금지 쪽으로 읽는다. 확실하지 않으면 문장을 빼야 안전하다 (재리뷰 2)
        ("냉장 보관하지 않아도 돼요", {"냉장 금지"}),
        ("냉장 보관하지 않고 실온에 둬요", {"냉장 금지", "실온"}),
    ],
)
def test_guide_sentence_storage_words(text: str, words: set[str]) -> None:
    from app.services.guide.storage_wording import guide_sentence_storage_words

    assert guide_sentence_storage_words(text) == words


def _rx_med(usage: str, **extra: Any) -> dict[str, Any]:
    return {**MEDS[0], "usage": usage, **extra}


def _card(
    meds: list[dict[str, Any]],
    references: dict[int, str],
    call_llm=_llm_writes_storage,
    child: dict[str, Any] = CHILD,
    **rx: Any,
) -> dict:
    """첫 약(41) 카드. 가짜 LLM이 MEDS 두 약 모두에 답하므로 42(해열제)도 함께 넘긴다."""
    guide = generate_guide(child, {**PRESCRIPTION, **rx}, [*meds, MEDS[1]], references=references, call_llm=call_llm)
    return guide["medications"][0]


@pytest.mark.parametrize("reference", [AUGMENTIN_REF, CEFACLOR_REF], ids=["temperature_range", "room_temperature"])
def test_printed_refrigeration_wins_over_reference_without_pharmacist_check(reference: str) -> None:
    # 알레르기 없는 아이: CHILD의 계란은 허가정보로 확인하는 알레르기라, 테스트(식약처 API 끔)에서는 '확인 못 함' 약사 확인이 켜진다
    card = _card([_rx_med("식후 즉시, 냉장보관")], {41: reference}, child={**CHILD, "allergies": None})
    assert card["storage"] == "냉장보관"  # LLM이 옮긴 문서 보관('실온에 보관해요.') 대신 인쇄된 글자
    assert card["pharmacist_check"] == {"needed": False, "reason": None}  # 낱말 비교로 약사 확인을 켜지 않는다


@pytest.mark.parametrize("call_llm", [_fake_llm, _llm_fails], ids=["llm_left_storage_empty", "llm_failed"])
def test_printed_storage_used_when_llm_wrote_nothing(call_llm) -> None:
    assert _card([_rx_med("식후 30분, 냉장보관")], {}, call_llm=call_llm)["storage"] == "냉장보관"


def test_printed_no_fridge_is_not_turned_into_fridge() -> None:
    """용법 '냉장보관하지 마세요' → 카드 보관이 '냉장보관'으로 나가 뜻이 반대가 되던 것 (#127 리뷰)."""
    assert _card([_rx_med("식후 30분, 냉장보관하지 마세요")], {})["storage"] == "냉장 금지"


def test_pharmacy_bag_storage_conflict_turns_on_pharmacist_check() -> None:
    """약봉투 보관 칸 '냉장보관'과 주의 칸 '냉장 금지'가 반대면 보관 칸은 그대로 두고 약사 확인을 켠다 (#127 리뷰)."""
    from app.services.guide.pharmacy_bag import STORAGE_CONFLICT_REASON, pharmacy_fields

    meds = [_rx_med("식후 30분", **pharmacy_fields({"storage": "냉장보관", "caution": "냉장 금지"}))]
    card = _card(meds, {41: CEFACLOR_REF}, child={**CHILD, "allergies": None})
    assert card["storage"] == "냉장보관"
    assert card["pharmacist_check"] == {"needed": True, "reason": STORAGE_CONFLICT_REASON}


def test_storage_conflict_reason_follows_pill_bag_mismatch() -> None:
    from app.services.guide.pharmacy_bag import STORAGE_CONFLICT_REASON, pharmacy_fields

    fields = pharmacy_fields({"storage": "냉장보관", "caution": "냉장 금지"})
    meds = [_rx_med("식후 30분", pill_bag_mismatch="하루 횟수가 약봉투와 달라요", **fields)]
    card = _card(meds, {41: CEFACLOR_REF}, child={**CHILD, "allergies": None})
    assert STORAGE_CONFLICT_REASON  # 처방전·약봉투 차이와 보관 안내 차이가 모두 '확인 필요'로 남는다  # S11 후속 3차: 이유가 둘 이상이면 상태별 묶음('관련 금기·주의 정보: … / 확인 필요: …')
    assert card["pharmacist_check"]["reason"] == "확인 필요: 하루 횟수가 약봉투와 달라요, 보관 방법"


def test_pharmacy_bag_storage_comes_before_printed_usage() -> None:
    from app.services.guide.pharmacy_bag import pharmacy_fields

    meds = [_rx_med("식후 30분, 냉장보관", **pharmacy_fields({"storage": "실온보관"}))]
    assert _card(meds, {41: CEFACLOR_REF})["storage"] == "실온보관"


def _llm_writes_sentences(how_to_give: list[str], cautions: list[str]):
    def call(system: str, user: str) -> dict[str, Any]:
        answer = _llm_writes_storage(system, user)
        answer["medications"][0].update(how_to_give=how_to_give, cautions=cautions)
        return answer

    return call


def test_reference_storage_sentence_that_differs_from_printed_is_dropped() -> None:
    """M3 rx3_03: 주의에 문서의 '1~25℃에 보관해요.'가 남아 카드 보관 '냉장보관'과 한 카드 안에서 달라지던 것."""
    call = _llm_writes_sentences(
        ["식후 바로 먹여요.", "냉장 보관하고, 처방 기간 동안 끝까지 먹여요."],
        [
            "1~25℃에 보관해요.",
            "빛을 피해 실온에 보관해요.",
            "어린이 손이 닿지 않는 곳에 보관해요.",
            "설사가 심하면 상담해요.",
        ],
    )
    card = _card([_rx_med("식후 즉시, 냉장보관")], {41: AUGMENTIN_REF}, call_llm=call)
    assert card["how_to_give"] == ["식후 바로 먹여요.", "냉장 보관하고, 처방 기간 동안 끝까지 먹여요."]
    assert card["cautions"] == ["어린이 손이 닿지 않는 곳에 보관해요.", "설사가 심하면 상담해요."]


def test_how_to_give_is_kept_when_every_sentence_would_be_dropped() -> None:
    call = _llm_writes_sentences(["실온에 보관해요."], [])
    card = _card([_rx_med("식후 즉시, 냉장보관")], {41: AUGMENTIN_REF}, call_llm=call)
    assert card["how_to_give"] == ["실온에 보관해요."]


def test_pharmacy_bag_card_sentences_are_not_touched() -> None:
    from app.services.guide.pharmacy_bag import pharmacy_fields

    call = _llm_writes_sentences(["정해진 양을 먹이세요."], ["1~25℃에 보관해요."])
    meds = [_rx_med("식후 30분", **pharmacy_fields({"storage": "냉장보관"}))]
    assert _card(meds, {41: AUGMENTIN_REF}, call_llm=call)["cautions"] == ["1~25℃에 보관해요."]


def test_guide_without_weight() -> None:
    """몸무게를 모르는 아이(측정 도구의 --cases, 몸무게 입력 전 아이)도 가이드가 만들어지고, 생성 근거에 '입력 안 됨'으로 적힌다."""
    guide = generate_guide({**CHILD, "weight_kg": None}, PRESCRIPTION, MEDS, call_llm=_fake_llm)

    assert guide["status"] == "ok"
    weight = next(p for p in guide["basis"]["personalization"] if p["factor"] == "체중")
    assert weight["value"] == "입력 안 됨"


def test_multiple_disease_groups_merge_home_care_sections() -> None:
    child = {"birth_date": "2022-05-01", "weight_kg": 16.0, "allergies": ""}
    rx = {
        "prescription_id": 99,
        "prescription_date": "2026-12-01",
        "diagnosis_user_input": "감기, 중이염",
        "symptom_notes": "기침, 귀 통증",
    }
    meds = [{"medication_id": 1, "name": "아목시실린시럽", "route": "ORAL", "dosage_form": "SYRUP"}]

    guide = generate_guide(child, rx, meds, references={1: "효능: 세균 감염 치료"}, call_llm=lambda s, u: "{}")
    item_ids = {i["template_item_id"] for sec in guide["home_care"]["sections"] for i in sec["items"]}

    assert guide["disease_group"] == "cold_bronchitis"
    assert any(i.startswith("cold.") for i in item_ids)
    assert any(i.startswith("om.") for i in item_ids)


# ------------------------------------------------------------ 여러 질환군 합치기는 decide_group 결과대로 (#171 리뷰)
def _fail(system: str, user: str) -> str:
    return "{}"  # 형식에 맞지 않는 답 → fallback 가이드


def _merged_ids(
    diagnosis: str, codes: str = "", answers: dict | None = None, notes: str = ""
) -> tuple[set[str], list[str]]:
    child = {"birth_date": "2021-05-01", "weight_kg": 18.0, "allergies": ""}
    rx = {"prescription_id": 1, "prescription_date": "2026-12-14", "diagnosis_user_input": diagnosis,
          "diagnosis_extracted": codes, "guide_answers": answers or {}, "symptom_notes": notes}  # fmt: skip
    meds = [{"medication_id": 1, "name": "아목시실린시럽", "route": "ORAL", "dosage_form": "SYRUP"}]
    guide = generate_guide(child, rx, meds, references={1: "효능: 세균 감염 치료"}, call_llm=_fail)
    items = {i["template_item_id"] for sec in guide["home_care"]["sections"] for i in sec["items"]}
    return items, [f["id"] for f in guide["focus_points"]]


@pytest.mark.parametrize(
    ("diagnosis", "codes", "answers", "must", "must_not"),
    [
        ("감기, 이 뽑았어요", "", {"tooth_extraction.today": False}, "cold.", "extract."),  # '아니요' 답을 지킨다
        ("신경치료, 발치", "", None, "extract.", "dental."),  # 발치 후가 치과 치료 후를 이긴다 (overrides)
        ("", "J00, H660", None, "om.", None),  # 기호로만 잡힌 복합 질환도 합친다
    ],
)
def test_merged_groups_follow_decide_group(diagnosis, codes, answers, must, must_not):
    items, _ = _merged_ids(diagnosis, codes, answers)
    assert any(i.startswith(must) for i in items)
    if must_not:
        assert not any(i.startswith(must_not) for i in items)


def test_focus_points_come_from_every_merged_group():
    """관리 포인트도 합친 질환군 모두에서 고른다. 대표 질환군 하나만 넘기면 증상에 '귀 통증'이 있어도 감기 것만 나왔다."""
    _, focus = _merged_ids("감기, 중이염", notes="기침, 귀 통증")
    assert any(f.startswith("cold.") for f in focus)
    assert any(f.startswith("om.") for f in focus)


def test_short_name_drops_nested_brackets() -> None:
    """화면용 짧은 약 이름은 괄호 안 괄호까지 뺀다 (오늘 체크리스트 테스트 파일을 지우면서 옮김, #201 리뷰)."""
    assert _short("크라맥스정625밀리그램(아목시실린·클라불란산칼륨(4:1))") == "크라맥스정625밀리그램"
