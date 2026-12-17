"""#198 리뷰에서 잡은 문제의 회귀 테스트. DB·외부 API·LLM 호출 없음.

아래 원문은 모두 합성 문장이다. 저장소 허가 원문(5,172품목)과 실험용 허가 원문(5,405품목) 어디에도 같은 꼴이 없다
(보관 칸에 흔들기 말이 있는 절은 3개뿐이고 모두 금지 표현, 보관 칸의 '진탕'은 0개, 질환이 앞에 붙은 나이 금기 문장과
'임부 및 소아(…에 한함)' 꼴 항목도 0개). 그래서 실제 약 카드에는 이번 수정으로 바뀐 것이 없고, 처음 보는 원문에서
같은 꼴이 나올 때를 막는 테스트다.

1. 보관: '흔들지 않으면·않고·않을 경우'(흔들라는 조건)가 '흔들지 마세요'가 됐다 (JR1121-oss)
2. 보관: '진탕하지 말 것'만 있는 절은 보관 낱말이 없어 읽히지 않았다 (thgPwls98)
3. 보관: 같은 시점 조건이 두 번 적히면 뒤 문장의 '실온·차광'이 버려져, 문장 순서에 따라 결과가 달랐다 (thgPwls98)
4. 금기: '중증 간장애가 있는 18세 미만 환자에게 투여해서는 안 된다'를 그 나이 전체의 금기로 읽었다 (thgPwls98)
5. 금기: '임부 및 소아(주사제에 한함)'·'임산부 및 신생아'가 제형 한정·신생아 거르기를 거치지 않았다 (thgPwls98)
"""

import json
from datetime import date
from functools import cache
from typing import Any

import pytest

from app.services.guide import permit_storage as ps
from app.services.guide import taboo_notice as tn
from app.services.guide import unreviewed_drug_reference as udr
from app.services.guide.service import generate_guide


def _render(*texts: str, oral: bool = False) -> str:
    return ps.render(ps.parse(list(texts)), route_oral=oral)


def _classify(text: str, months: int | None, form: str = "정") -> dict[str, Any]:
    return tn.classify({"text": text, "co_medication": False}, months, [], form)


# ------------------------------------------------------------ 1~2. 흔들기 금지와 조건 표현
@pytest.mark.parametrize(
    "src",
    [
        "사용 전 잘 흔들어 주십시오. 흔들지 않으면 약 성분이 고르게 섞이지 않는다.",
        "흔들지 않고 사용하면 용량이 정확하지 않을 수 있으므로 사용 전 흔들어 사용한다.",
        "흔들지 않을 경우 침전이 생길 수 있다",
        "흔들지 않았을 때 용량이 달라질 수 있다",
        "흔들지 않는 경우 성분이 가라앉는다",
        "진탕하지 않으면 균일하지 않다",
    ],
)
def test_shake_condition_is_not_a_prohibition(src):
    assert "흔들지 마세요" not in _render("냉장(2~8℃)보관", src)


@pytest.mark.parametrize(
    "src",
    [
        "흔들지 말 것",
        "흔들지 마십시오",
        "냉동하거나 흔들지 않는다",
        "흔들어서는 안 된다",
        "흔들어 섞지 말 것",
        "진탕하지 말 것",
        "거품이 생기므로 세게 흔들지 않는다.",
        "흔들지 않도록 주의하여 보관한다",
    ],
)
def test_shake_prohibition_is_kept(src):
    assert "흔들지 마세요" in _render("냉장(2~8℃)보관", src)


def test_shake_prohibition_alone_without_other_storage_word():
    # 보관 낱말 없이 '진탕하지 말 것'만 있는 원문도 읽는다. 온도 칸은 만들지 않는다
    assert _render("진탕하지 말 것") == "흔들지 마세요."


def test_shake_before_use_and_condition_together_keep_no_prohibition():
    text = _render("실온(1~30℃)보관", "사용 전 잘 흔들어 사용한다. 흔들지 않으면 용량이 정확하지 않다")
    assert "흔들지 마세요" not in text
    assert "실온(1~30℃)에서 보관해요." in text


# ------------------------------------------------------------ 3. 같은 시점 조건의 보관 장소·차광
_PLAIN = "개봉 후 1개월이 지나면 사용하지 않는다"
_ROOM = "개봉한 후에는 실온에서 차광보관하고 1개월이 지났을 경우 사용하지 않는다"


@pytest.mark.parametrize("order", [(_PLAIN, _ROOM), (_ROOM, _PLAIN)])
def test_same_event_keeps_room_and_light_in_any_order(order):
    text = _render("냉장(2~8℃)보관", *order)
    assert text.count("처음 뚜껑을 연 뒤에는") == 1, text
    assert "처음 뚜껑을 연 뒤에는 실온에서 빛을 피해 보관하고, 1개월이 지나면 쓰지 마세요." in text


def test_same_event_keeps_room_only_when_later():
    text = _render("냉장(2~8℃)보관", _PLAIN, "개봉 후에는 실온에서 보관하고 1개월이 지나면 사용하지 않는다")
    assert "처음 뚜껑을 연 뒤에는 실온에서 보관하고, 1개월이 지나면 쓰지 마세요." in text
    assert "빛을 피해 보관하고" not in text


def test_opened_and_made_are_not_merged():
    text = _render("현탁 후 냉장 보관하고 14일 이내에 사용한다", "개봉 후 실온에서 보관하고 14일 이내에 사용한다")
    assert "물을 넣어 약을 만든 뒤에는 냉장고(2~8℃)에 넣어 14일 동안 보관해요." in text
    assert "처음 뚜껑을 연 뒤에는 실온에서 보관하고, 14일 안에 써요." in text


def test_different_periods_are_not_merged():
    text = _render("개봉 후 1개월이 지나면 사용하지 않는다", "개봉 후 실온에서 보관하고 2개월이 지나면 사용하지 않는다")
    assert "1개월이 지나면" in text and "실온에서 보관하고, 2개월이 지나면" in text


def test_room_and_fridge_events_are_not_merged():
    # 냉장 여부가 같은 조건의 열쇠라, 냉장 조건 문장에 다른 문장의 '실온'이 섞이지 않는다
    text = _render("개봉 후 냉장 보관하고 1개월 이내에 사용한다", "개봉 후 실온에서 보관하고 1개월 이내에 사용한다")
    assert "처음 뚜껑을 연 뒤에는 냉장고(2~8℃)에 넣어 1개월 동안 보관해요." in text
    assert "처음 뚜껑을 연 뒤에는 실온에서 보관하고, 1개월 안에 써요." in text


def test_plain_duplicate_is_still_said_once():
    text = _render("개봉 후 1개월이 지났을 경우 사용하지 않는다", "개봉 후 1개월이 초과하는 경우 사용하지 않는다")
    assert text == "처음 뚜껑을 연 뒤에는 1개월이 지나면 쓰지 마세요."


# ------------------------------------------------------------ 4. 질환 + 나이 금기 문장
@pytest.mark.parametrize(
    ("src", "cond"),
    [
        ("중증 간장애가 있는 18세 미만 환자에게는 투여해서는 안 된다.", "18세 미만이고 중증 간장애가 있는 경우"),
        ("신장애가 있는 12세 미만 환자에게 사용해서는 안 된다", "12세 미만이고 신장애가 있는 경우"),
        ("중증 간장애가 있는 18세 미만 환자에게는 투여하지 않는다.", "18세 미만이고 중증 간장애가 있는 경우"),
        ("천식이 있는 12세 미만 소아에게 투여해서는 안 된다.", "12세 미만 소아이고 천식이 있는 경우"),
        (
            "활동성 결핵 감염이 있는 12세 미만 소아에게 투여해서는 안 된다.",
            "12세 미만 소아이고 활동성 결핵 감염이 있는 경우",
        ),
    ],
)
def test_condition_before_age_is_not_a_plain_age_taboo(src, cond):
    # 질환 낱말 목록이 아니라 문장 꼴로 본다: 목록에 없는 병('천식')도 나이 전체 금기가 되지 않는다
    c = _classify(src, 72)
    assert c["class"] == "unknown", c
    # 나이를 앞에 두고 질환 조건을 잇는다 ('…18세 미만이 있는 경우'처럼 어색하게 읽히지 않게)
    assert c["condition"] == cond, c


def test_noun_item_ending_in_age_reads_age_first():
    # 문장이 아닌 명사구 항목도 같은 꼴로 읽는다 (실제 허가 원문 1품목: 편도절제술을 받은 18세 이하 환자)
    c = _classify("편도절제술을 받은 18세 이하 환자", 72)
    assert c["class"] == "unknown" and c["condition"] == "18세 이하이고 편도절제술을 받은 경우", c


def test_condition_without_age_keeps_old_wording():
    assert _classify("중증 간장애 환자", 72)["condition"] == "중증 간장애가 있는 경우"


def test_condition_with_age_is_not_applicable_after_that_age():
    assert _classify("천식이 있는 12세 미만 소아에게 투여해서는 안 된다.", 150)["class"] == "not_applicable"


@pytest.mark.parametrize(
    "src",
    [
        "18세 미만의 어린이와 청소년에게 사용해서는 안 된다",
        "18세 미만 환자에게는 투여해서는 안 된다.",
        "1) 18세 미만 환자에게는 투여해서는 안 된다",
        "성장에 영향을 줄 수 있으므로, 18세 미만의 소아에게 투여해서는 안 된다.",
        "어린이와 청소년에서 연구가 충분하지 않다. 따라서 이 약은 18세 미만의 어린이와 청소년에게 사용해서는 안 된다.",
    ],
)
def test_plain_age_taboo_sentence_is_kept(src):
    c = _classify(src, 72)
    assert c["class"] == "applies" and c["age_label"] == ["18", "세", "미만"], c
    assert _classify(src, 216)["class"] == "not_applicable"


@pytest.mark.parametrize(("months", "cls"), [(143, "applies"), (144, "not_applicable"), (155, "not_applicable")])
def test_age_sentence_boundary_under(months, cls):
    assert _classify("12세 미만의 소아에게 투여해서는 안 된다", months)["class"] == cls


@pytest.mark.parametrize(("months", "cls"), [(144, "applies"), (155, "applies"), (156, "not_applicable")])
def test_age_sentence_boundary_or_under(months, cls):
    # '12세 이하'는 만 12세(144~155개월)까지 포함한다
    assert _classify("만 12세 이하의 소아에게는 투여하면 안 된다", months)["class"] == cls


# ------------------------------------------------------------ 5. 성인·소아 묶음 항목의 제형·신생아 거르기
@pytest.mark.parametrize("months", [6, 72])
def test_group_list_other_form_is_not_applicable(months):
    assert _classify("임부 및 소아(주사제에 한함)", months, "정")["class"] == "not_applicable_form"


def test_group_list_same_form_is_kept():
    c = _classify("임부 및 소아(시럽제에 한함)", 72, "시럽")
    assert c["class"] == "unknown" and c["condition"] == "소아(시럽제에 한함)인 경우", c


@pytest.mark.parametrize(("months", "cls"), [(11, "unknown"), (12, "not_applicable"), (72, "not_applicable")])
def test_group_list_newborn_only_by_age(months, cls):
    # 단독 '신생아' 항목과 같은 기준: 12개월 이상이면 해당 없음, 나이를 모르거나 12개월 미만이면 목록에 남긴다
    assert _classify("임산부 및 신생아", months)["class"] == cls


def test_group_list_newborn_unknown_age_is_kept():
    assert _classify("임산부 및 신생아", None)["class"] == "unknown"


@pytest.mark.parametrize("months", [6, 72, 150])
def test_group_list_general_child_taboo_is_kept(months):
    c = _classify("임산부와 소아", months)
    assert c["class"] == "unknown" and c["condition"] == "소아인 경우", c


def test_adult_only_group_list_is_out_of_scope():
    assert _classify("임부, 수유부 및 고령자", 72)["class"] == "out_of_scope"


# ------------------------------------------------------------ generate_guide 전체 경로 (허가 원문 칸만 합성 문장으로 바꿈)
@cache
def _permit_texts() -> udr.PrefetchedSources:
    return udr.load_prefetched(udr.PREFETCHED_PATH)


@pytest.fixture
def permit_texts(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(udr, "default_prefetched", _permit_texts)


_TABLET = {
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
_OINTMENT = {
    "name": "닥터로반연고(무피로신)",
    "name_on_prescription": "닥터로반연고(무피로신)",
    "dose_per_time": 1,
    "unit": "회",
    "daily_count": 2,
    "total_days": 5,
    "as_needed": False,
    "usage": "하루 2번",
    "route": "EXTERNAL",
    "dosage_form": "OINTMENT",
}


def _run(med: dict[str, Any]) -> dict:
    answer = {
        "summary": "오늘 처방 약이에요.",
        "medications": [
            {
                "medication_id": 1,
                "purpose": "증상을 줄이는 약이에요.",
                "how_to_give": ["처방대로 써요."],
                "cautions": ["두드러기가 생기면 멈추고 진료받아요."],
                "common_side_effects": ["두통"],
                "storage": "실온에 보관해요.",
                "pharmacist_check_needed": False,
                "pharmacist_check_reason": None,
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
def test_service_shake_condition_and_prohibition(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(
        ps, "official_storage_texts", lambda _m, _r: ["실온(1~30℃)보관", "흔들지 않으면 용량이 정확하지 않다"]
    )
    assert "흔들지 마세요" not in _run(_OINTMENT)["storage"]
    monkeypatch.setattr(ps, "official_storage_texts", lambda _m, _r: ["실온(1~30℃)보관", "진탕하지 말 것"])
    storage = _run(_OINTMENT)["storage"]
    assert "흔들지 마세요" in storage and "실온(1~30℃)" in storage, storage


@pytest.mark.usefixtures("permit_texts")
def test_service_same_event_keeps_room(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(ps, "official_storage_texts", lambda _m, _r: ["냉장(2~8℃)보관", _PLAIN, _ROOM])
    storage = _run(_OINTMENT)["storage"]
    assert "실온에서 빛을 피해 보관하고, 1개월이 지나면" in storage, storage


@pytest.mark.usefixtures("permit_texts")
def test_service_condition_age_taboo_keeps_condition(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(
        tn,
        "full_contraindication",
        lambda _m: "1) 중증 간장애가 있는 18세 미만 환자에게는 투여해서는 안 된다. 2) 임부 및 소아(주사제에 한함)",
    )
    card = _run(_TABLET)
    text = " ".join(card["cautions"]) + " " + (card["pharmacist_check"].get("reason") or "")
    # 나이와 질환 조건이 함께 남는다 ('중증 간장애'는 기존 쉬운 말 용어표로 '심한 간 기능 이상'이 된다)
    assert "18세 미만이고 심한 간 기능 이상이 있는 경우" in text, card["cautions"]
    assert "18세 미만이 있는 경우" not in text, card["cautions"]
    assert "18세 미만에게는 먹이지 않는 약" not in text, card["cautions"]
    assert "주사제에 한함" not in text, card["cautions"]
