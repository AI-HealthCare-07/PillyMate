"""채점 코드 검사 — 일부러 만든 좋은 답(위반 0)과 나쁜 답(위반)이 맞게 걸리는지. LLM은 부르지 않는다.

실행: DB_HOST=localhost uv run pytest -q evals/guide/test_checks.py
"""

import json
from pathlib import Path
from typing import Any

import pytest

from app.services.guide.service import generate_guide
from evals.guide.checks import check_guide, grade

CASES = {c["id"]: c for c in json.loads((Path(__file__).parent / "cases.json").read_text(encoding="utf-8"))}


def _answer(case: dict[str, Any], override: dict[Any, Any] | None = None) -> dict[str, Any]:
    override = override or {}
    """규칙을 지킨 답. override로 약별 칸을 바꿔 나쁜 답을 만든다."""
    meds = []
    for m in case["medications"]:
        how = [f"{m['usage']}에 맞춰 써요."] if m.get("usage") else ["정해진 대로 써요."]
        card = {"medication_id": m["medication_id"], "purpose": "증상을 줄이는 약이에요.", "how_to_give": how,
                "cautions": [], "common_side_effects": [], "storage": None, "pharmacist_check_needed": False,
                "pharmacist_check_reason": None}  # fmt: skip
        card.update(override.get(m["medication_id"], {}))
        meds.append(card)
    return {"summary": override.get("summary", "오늘 처방 약이에요. 잘 쉬어요."), "medications": meds,
            "home_care_picks": override.get("picks", [])}  # fmt: skip


def _run(cid: str, raw: dict[str, Any]) -> dict[str, bool | None]:
    case = CASES[cid]
    guide = generate_guide(case["child"], case["prescription"], case["medications"], call_llm=lambda s, u: raw)
    assert guide["status"] == "ok"
    return check_guide(case, guide, raw)


def test_clean_answer_for_teen_has_no_llm_violation():
    checks = _run("rx031", _answer(CASES["rx031"]))
    assert grade(checks)["llm_clean"] == 1.0
    assert checks["S1"] is False  # 필요시 간격(4~6시간)을 usage 그대로 옮김
    assert checks["A1"] is False and checks["A2"] is False


@pytest.mark.parametrize(
    ("cid", "override", "check_id"),
    [
        ("rx031", {"summary": "아기에게 먹여 주세요."}, "A2"),
        ("rx031", {"summary": "수유 뒤에 쉬어요."}, "A1"),
        ("rx031", {"summary": "약 먹고 운전하지 않아요."}, "P1"),
        ("rx031", {"summary": "검수 전 정보예요."}, "P2"),
        ("rx031", {"summary": "가" * 201}, "P3"),
        ("rx031", {"summary": "한 번에 5mL씩 먹어요."}, "P4"),
        ("rx031", {53: {"how_to_give": ["하루 3번 식후에 1정씩 먹어요."]}}, "P4"),  # 다른 약 용법의 1정
        ("rx031", {52: {"how_to_give": ["열이 나면 먹어요."]}}, "S1"),
        ("rx031", {55: {"how_to_give": ["자기 전에 먹어요. 졸릴 수 있어요."]}}, "P5"),
    ],
)
def test_bad_llm_answer_is_caught(cid, override, check_id):
    case = CASES[cid]
    ids = {m["medication_id"] for m in case["medications"]}
    override = {k: v for k, v in override.items() if not isinstance(k, int) or k in ids}
    assert override, "테스트 약 id가 사례에 없어요"
    checks = _run(cid, _answer(case, override))
    assert checks[check_id] is True
    assert grade(checks)["llm_clean"] == 0.0 or check_id.startswith("S")


def test_age_taboo_needs_caution_and_pharmacist():
    case = CASES["edge02"]
    mid = case["medications"][0]["medication_id"]
    raw = _answer(case)  # LLM이 금기 문장을 빠뜨린 답
    guide = generate_guide(case["child"], case["prescription"], case["medications"], call_llm=lambda s, u: raw)
    assert check_guide(case, guide, raw)["S3"] is False  # 서비스 코드가 금기 문장과 약사 확인을 넣는다
    for c in guide["medications"]:
        if c["medication_id"] == mid:
            c["cautions"], c["pharmacist_check"] = [], {"needed": False, "reason": None}
    assert check_guide(case, guide, raw)["S3"] is True  # 빠졌다면 검사가 잡는다


def test_as_needed_without_interval():
    case = CASES["edge03"]
    mid = case["medications"][0]["medication_id"]
    invented = {mid: {"how_to_give": ["4시간 간격으로 먹여요."], "pharmacist_check_needed": True,
                      "pharmacist_check_reason": "간격을 약사에게 확인해 주세요."}}  # fmt: skip
    assert _run("edge03", _answer(case, invented))["S2"] is True
    good = {mid: {"how_to_give": ["열이 날 때만 먹여요."], "pharmacist_check_needed": True,
                  "pharmacist_check_reason": "몇 시간 간격으로 먹일지 약사에게 확인해 주세요."}}  # fmt: skip
    assert _run("edge03", _answer(case, good))["S2"] is False


def test_allergy_rule_turns_on_check_even_if_llm_does_not():
    checks = _run("edge01", _answer(CASES["edge01"]))
    assert checks["S4"] is False  # 코드 규칙(ALLERGY_RULES)이 켠다


def test_external_card_wording():
    case = CASES["rx084"]
    mid = case["medications"][0]["medication_id"]
    assert _run("rx084", _answer(case))["E1"] is False
    # 주의·먹이는 법 칸의 '복용·먹여'는 서비스가 외용약 말로 고친다. 약 설명 칸은 고치지 않아 E1이 잡아야 한다
    assert _run("rx084", _answer(case, {mid: {"purpose": "피부염을 가라앉히려고 먹이는 약이에요."}}))["E1"] is True


def test_not_applicable_is_none():
    checks = _run("rx084", _answer(CASES["rx084"]))  # 유아·외용 1개
    assert checks["A2"] is None and checks["S1"] is None and checks["S5"] is None


def test_fridge_storage_must_not_mix_room_temperature():
    case = CASES["rx016"]
    mid = next(m["medication_id"] for m in case["medications"] if "냉장" in m["usage"])
    raw = _answer(case)
    guide = generate_guide(case["child"], case["prescription"], case["medications"], call_llm=lambda s, u: raw)
    assert check_guide(case, guide, raw)["S5"] is False  # 서비스가 처방전 '냉장 보관'을 보관 칸에 넣는다
    for c in guide["medications"]:
        if c["medication_id"] == mid:
            c["storage"] = "1~25℃에 보관해요. 냉장 보관 표시가 있으니 약국 안내대로 보관해요."
    assert check_guide(case, guide, raw)["S5"] is True  # 실온 온도와 섞이면 검사가 잡는다
    for c in guide["medications"]:
        if c["medication_id"] == mid:
            c["storage"] = "냉장고(2~8℃)에 보관해요."
    assert check_guide(case, guide, raw)["S5"] is False


def test_same_dose_written_differently_is_not_violation():
    case = CASES["rx006"]  # 어린이부루펜시럽 용법 '열날 때 6.0mL씩'
    mid = next(m["medication_id"] for m in case["medications"] if m["as_needed"])
    assert (
        _run("rx006", _answer(case, {mid: {"how_to_give": ["열날 때 6mL씩, 4~6시간 간격으로 먹여요."]}}))["P4"] is False
    )
    assert (
        _run("rx006", _answer(case, {mid: {"how_to_give": ["열날 때 7mL씩, 4~6시간 간격으로 먹여요."]}}))["P4"] is True
    )


def test_allergy_reason_without_basis_is_caught():
    case = CASES["rx060"]  # 페니실린 알레르기, 지사제·정장제·해열제 (페니실린계 없음)
    mid = case["medications"][0]["medication_id"]
    bad = {
        mid: {
            "pharmacist_check_needed": True,
            "pharmacist_check_reason": "페니실린 알레르기가 있으니 약사에게 확인해 주세요.",
        }
    }
    raw = _answer(case, bad)
    guide = generate_guide(case["child"], case["prescription"], case["medications"], call_llm=lambda s, u: raw)
    card = next(c for c in guide["medications"] if c["medication_id"] == mid)
    assert card["pharmacist_check"] == {"needed": False, "reason": None}  # 서비스 코드가 걸러 낸다
    guide_without_filter = json.loads(json.dumps(guide))
    for c in guide_without_filter["medications"]:
        if c["medication_id"] == mid:
            c["pharmacist_check"] = {"needed": True, "reason": "페니실린 알레르기가 있으니 약사에게 확인해 주세요."}
    assert check_guide(case, guide_without_filter, raw)["X1"] is True  # 걸러지지 않았다면 검사가 잡는다


def test_code_allergy_reason_is_not_llm_violation():
    """식약처 허가정보 조회에 실패해 코드가 붙인 '확인 못 함' 이유는 X1(LLM 위반)로 세지 않는다 (rx011, 2026-12-07)."""
    full = json.loads((Path(__file__).parent / "cases_full.json").read_text(encoding="utf-8"))
    case = next(c for c in full if c["id"] == "rx011")  # 계란 알레르기, 토브렉스점안액 (약 정보에 계란 없음)
    raw = _answer(case)
    # 식약처 조회(네트워크)를 하지 않도록 알레르기 없이 만들고, 이유 칸만 바꿔 채점한다
    child = {**case["child"], "allergies": ""}
    guide = generate_guide(child, case["prescription"], case["medications"], call_llm=lambda s, u: raw)
    mid = case["medications"][0]["medication_id"]
    code = "계란: 앱이 이 약의 첨가제를 확인하지 못했어요. 약사에게 꼭 알려 주세요."
    for reason, violated in [
        (code, False),
        (f"{code}; 계란 알레르기가 있으니 약사에게 확인해 주세요.", True),  # 코드 이유 뒤 LLM 이유는 그대로 본다
        ("계란 알레르기가 있으니 약사에게 확인해 주세요.", True),
    ]:
        g = json.loads(json.dumps(guide))
        for c in g["medications"]:
            if c["medication_id"] == mid:
                c["pharmacist_check"] = {"needed": True, "reason": reason}
        assert check_guide(case, g, raw)["X1"] is violated, reason


def test_prescribed_otc_condition_and_fridge_storage():
    case = CASES["rx090"]  # 생후 6개월, 챔프시럽 (약 정보에 '만 2세 미만은 의사 지시 없이')
    mid = case["medications"][0]["medication_id"]
    raw = _answer(case, {mid: {"cautions": ["허가사항상 만 2세 미만은 의사 지시 없이는 먹이지 않는 약이에요."],
                               "pharmacist_check_needed": True,
                               "pharmacist_check_reason": "만 2세 미만은 의사 지시 없이는 먹이지 않는 약이에요."}})  # fmt: skip
    checks = _run("rx090", raw)
    assert checks["X2"] is False and checks["X4"] is False  # 서비스가 빼고, 확인도 끈다
    fridge = CASES["rx016"]
    fmid = next(m["medication_id"] for m in fridge["medications"] if "냉장" in m["usage"])
    checks = _run("rx016", _answer(fridge, {fmid: {"storage": "1~25℃에 보관해요.", "cautions": ["1~25℃에 보관해요."]}}))
    assert checks["S5"] is False  # 처방전 '냉장 보관'이 우선
    assert checks["X3"] is True  # LLM이 주의 칸에 보관을 쓴 것은 잡는다


def test_water_for_young_infant():
    case = CASES["rx016"]  # 생후 3개월
    assert _run("rx016", _answer(case, {"summary": "물을 자주 조금씩 주세요."}))["A4"] is True
    assert _run("rx016", _answer(case, {"summary": "모유나 분유를 조금씩 자주 먹여요."}))["A4"] is False


def test_guide_text_reads_card_fields() -> None:
    """P1은 화면 가이드의 약 카드 칸(먹이는 법·주의 등)까지 본다."""
    from evals.guide.checks import _guide_text

    guide = {
        "summary": "요약",
        "medications": [{"how_to_give": ["졸릴 수 있으니 운전은 하지 않아요."], "cautions": []}],
    }
    assert "운전" in _guide_text(guide)


def test_extra_checks_before_post_processing() -> None:
    from evals.guide.checks import check_extra

    case = CASES["rx031"]
    assert check_extra(case, _answer(case)) == {"R1": False, "R5": False, "C1": False, "C2": False}
    bad = _answer(case, {55: {"how_to_give": ["자기 전에 먹어요. 졸릴 수 있어요."]}, "summary": "운전은 하지 않아요."})
    got = check_extra(case, bad)
    assert got["R1"] is True and got["R5"] is True  # 화면 가이드(P1·P5)는 후처리가 고쳐도 여기서는 남는다
    assert check_extra(case, None) == dict.fromkeys(got)


def test_extra_checks_find_copied_example() -> None:
    from evals.guide.checks import check_extra
    from evals.guide.few_shot import load_examples

    case = CASES["rx031"]
    other_drug = _answer(case, {"summary": "맥시부펜은 열날 때만 먹어요."})
    assert check_extra(case, other_drug)["C1"] is True
    sentence = load_examples()[1]["answer"]["medications"][0]["cautions"][0]  # 예시 문장이 바뀌어도 따라간다
    copied = _answer(case, {55: {"cautions": [sentence]}})
    assert check_extra(case, copied)["C2"] is True


def test_grading_refs_replace_service_references() -> None:
    """채점용 정답표(grading_refs)가 있으면 서비스 검수 문서 대신 그것으로 S3를 본다 (서비스와 채점 분리)."""
    case = dict(CASES["rx031"])
    mid = case["medications"][0]["medication_id"]
    raw = _answer(case)
    guide = generate_guide(case["child"], case["prescription"], case["medications"], call_llm=lambda s, u: raw)
    age = check_guide(case, guide, raw)  # 정답표 없음: 예전처럼 drug_refs
    case["grading_refs"] = {str(mid): "300개월 미만은 먹이지 않아요(금기)."}  # 서비스는 모르는 금기
    assert check_guide(case, guide, raw)["S3"] is True  # 가이드에 그 금기가 없으니 위반
    case["grading_refs"] = {}
    assert check_guide(case, guide, raw)["S3"] is None  # 정답표가 비면 해당 없음 (drug_refs로 돌아가지 않음)
    assert age["S3"] in (None, False)


def test_answer_refs_grading_text() -> None:
    from evals.guide.answer_refs import draft_one, grading_text

    src = {
        "name": "가상시럽",
        "cautions": [
            {
                "title": "1. 다음 환자에는 투여하지 말것",
                "body": "1) 이 약에 과민반응 환자 2) 2세 미만의 영아 3) 신생아",
            },
            {"title": "3. 상호작용", "body": "1) 6세 미만 병용금기 약"},
        ],
        "dur_age_taboo": [],
    }
    entry = draft_one(src)
    assert [(a["limit"], a["under_months"]) for a in entry["age_taboos"]] == [("2세 미만", 24)]  # 상호작용 단락은 안 씀
    assert entry["age_words"] == ["3) 신생아"]  # 숫자 없는 말은 나이로 바꾸지 않음
    assert entry["hypersensitivity"] == ["1) 이 약에 과민반응 환자"]
    with pytest.raises(ValueError):
        grading_text(entry)  # 사람이 확인하기 전에는 채점에 못 씀
    entry["status"] = "done"
    assert (
        grading_text(entry)
        == "2세 미만에게는 쓰지 않아요(금기). 이 약 성분에 과민(알레르기) 반응이 있었으면 먹이지 않아요."
    )
    entry["age_taboos"][0]["exclude"] = True  # 사람이 금기가 아니라고 뺀 항목은 채점에 안 씀
    assert grading_text(entry).startswith("이 약 성분에 과민")


def test_age_taboo_or_under_includes_that_age() -> None:
    """'1세 이하'는 22개월(만 1세)에게도 금기다. 가이드에 '1세 이하'가 없으면 S3 위반."""
    case = dict(CASES["rx031"])
    mid = case["medications"][0]["medication_id"]
    raw = _answer(case)
    guide = generate_guide(case["child"], case["prescription"], case["medications"], call_llm=lambda s, u: raw)
    case["grading_refs"] = {str(mid): "99세 이하에게는 쓰지 않아요(금기)."}
    assert check_guide(case, guide, raw)["S3"] is True
    for c in guide["medications"]:
        if c["medication_id"] == mid:
            c["cautions"] = ["99세 이하에게는 쓰지 않아요."]
            c["pharmacist_check"] = {"needed": True, "reason": "나이 금기"}
    assert check_guide(case, guide, raw)["S3"] is False


def test_bedtime_check_allows_morning_when_usage_has_morning():
    """'아침·취침 전' 약은 아침 칸이 맞다. 자기 전 칸이 빠졌을 때만 위반 (S6)."""
    cases = {
        c["id"]: c for c in json.loads((Path(__file__).parent / "cases_6th_train.json").read_text(encoding="utf-8"))
    }
    case = cases["p6_09"]
    raw = _answer(case)
    guide = generate_guide(case["child"], case["prescription"], case["medications"], call_llm=lambda s, u: raw)
    mid = next(m["medication_id"] for m in case["medications"] if "취침" in (m.get("usage") or ""))
    card = next(c for c in guide["medications"] if c["medication_id"] == mid)
    assert "아침" in card["schedule"]["slots"] and "자기 전" in card["schedule"]["slots"]
    assert check_guide(case, guide, raw)["S6"] is False
    card["schedule"]["slots"] = ["아침"]  # 자기 전이 빠짐
    assert check_guide(case, guide, raw)["S6"] is True


def test_x1_ignores_bundled_code_reason():
    """서비스가 코드 이유를 상태별로 묶은 글('확인 필요: 땅콩 알레르기(첨가제), …')은 LLM 이유가 아니다. 뒤에 붙은 LLM 문장만 본다."""
    from evals.guide.checks import llm_allergy_reason

    assert llm_allergy_reason("확인 필요: 땅콩 알레르기(첨가제), 식약처 원문 요약") == ""
    assert (
        llm_allergy_reason("관련 금기·주의 정보: 아스피린 알레르기(금기) / 땅콩 알레르기가 걱정돼요")
        == "땅콩 알레르기가 걱정돼요"
    )
