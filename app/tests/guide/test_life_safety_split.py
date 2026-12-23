"""생활 안내와 '진료가 필요할 때'(lifeSafety)를 나누고, 진료 조건은 후보 단계에서 코드가 정한다 (2026-12-22 개인 실험 ⑧S). DB·LLM 없이 돈다.

- 크루프: 회복 경과·입원 비율 문장('대부분 48시간 내 호전 … 입원 치료가 필요')이 진료 칸 자리를 차지해
  '호흡곤란이 있다면 즉시 병원을 방문하여 …'가 LLM 선택에 따라 빠졌다.
- 진료·관찰 문장은 LLM 후보에서 빼고, LLM 선택·기본 가이드와 상관없이 넣는다. 위험 신호와 같은 말은 위험 신호 쪽에만.
- 근거가 불확실하다고 원문 스스로 말하는 돌봄과 회복 경과·입원 비율 설명은 보이지 않는다.
- 기본 가이드(LLM 실패)는 지금처럼 원문을 넣지 않는다 (PR #78 리뷰).
"""

import json

import pytest

from app.services.guide import kdca_home_care
from app.services.guide.kdca_doc_map import doc_for_sn, load_map
from app.services.guide.kdca_home_care import RESERVED, RESERVED_MAX, doc_items, load_prefetched
from app.services.guide.service import generate_guide
from app.services.guide.view import _similar, build_life_observe, curate, to_view
from app.tests.guide.test_guide_view import CHILD, MEDS, PRESCRIPTION

CROUP = 5727
CROUP_RX = {**PRESCRIPTION, "diagnosis_user_input": "크루프", "symptom_notes": None}
UNKNOWN = {**PRESCRIPTION, "diagnosis_user_input": None, "symptom_notes": None}
BREATH = "호흡곤란이 있다면 즉시 병원을 방문하여"
SEEN: dict = {}


def answer(picks) -> callable:
    def llm(system: str, user: str) -> dict:
        ctx = json.loads(user)
        SEEN["candidates"] = ctx["home_care_candidates"]
        return {
            "summary": "요약",
            "medications": [
                {
                    "medication_id": m["medication_id"],
                    "purpose": "처방받은 약",
                    "how_to_give": ["처방대로 먹여 주세요."],
                    "cautions": [],
                    "common_side_effects": [],
                    "storage": None,
                    "pharmacist_check_needed": False,
                    "pharmacist_check_reason": None,
                }
                for m in ctx["medications"]
            ],
            "home_care_picks": [
                {"template_item_id": c["template_item_id"]} for c in picks(ctx["home_care_candidates"])
            ],
        }

    return llm


def fail(system: str, user: str) -> dict:
    raise ValueError("LLM 실패")


def test_croup_prognosis_sentences_are_not_see_doctor_candidates():
    items = {i["text"]: key for key, _, i in doc_items(doc_for_sn(CROUP), load_prefetched()[str(CROUP)], 25)}
    prognosis = [t for t in items if "48시간 내" in t]
    assert prognosis and all(items[t] == "course" for t in prognosis)
    assert [k for t, k in items.items() if BREATH in t] == ["see_doctor"]


@pytest.mark.parametrize(
    "picks", [lambda c: c[:10], lambda c: c[::2][:10], lambda c: []], ids=["first10", "every_other", "none"]
)
def test_croup_see_doctor_condition_shown_whatever_the_llm_picks(picks):
    v = to_view(generate_guide(CHILD, CROUP_RX, MEDS, call_llm=answer(picks)))
    assert any(BREATH in t for t in v["lifeSafety"])
    assert not any(BREATH in t for t in v["life"])
    # LLM은 진료·관찰 문장을 보지 않는다 (일반 생활 안내만 고른다)
    assert not [c for c in SEEN["candidates"] if c["section"] in RESERVED]
    # 회복 경과·입원 비율, 근거가 불확실한 찬 공기·증기 돌봄은 보이지 않는다
    shown = v["life"] + v["lifeSafety"]
    assert not [t for t in shown if "퍼센트" in t or "48시간 내" in t or "찬 공기" in t or "증기" in t]


def test_fallback_keeps_see_doctor_sentences_but_no_uncertain_care():
    """기본 가이드(LLM 실패)도 질병관리청 진료 문장은 보여 준다. '집에서 돌보기'는 거른 앞 4문장만이라
    근거가 불확실한 찬 공기/증기 돌봄은 들어가지 않는다 (#242)."""
    g = generate_guide(CHILD, CROUP_RX, MEDS, call_llm=fail)
    assert g["status"] == "fallback" and g["home_care"]["template_id"] == "KDCA-5727"
    v = to_view(g)
    assert any("즉시 병원을 방문" in t for t in v["lifeSafety"])
    assert not [t for t in v["life"] + v["lifeSafety"] if "찬 공기" in t or "차가운 공기" in t or "증기" in t]
    assert any("가습하고 안정시켜도" in d for d in v["danger"])


def test_safety_lines_never_repeat_the_danger_card():
    for rx in (CROUP_RX, {**UNKNOWN, "symptoms": ["열"]}, {**PRESCRIPTION, "diagnosis_user_input": "폐렴"}):
        v = to_view(generate_guide(CHILD, rx, MEDS, call_llm=answer(lambda c: c[:10])))
        assert v["lifeSafety"]
        danger = [d.split(": ", 1)[-1] for d in v["danger"]]
        assert not [t for t in v["lifeSafety"] if any(_similar(t, d) for d in danger)]


def test_no_document_has_more_see_doctor_sentences_than_reserved_slots(monkeypatch):
    """문서당 진료·관찰 칸은 RESERVED_MAX개. 새 문서가 이보다 많으면 진료 조건이 후보에서 밀릴 수 있어 사람이 봐야 한다."""
    monkeypatch.setattr(kdca_home_care, "RESERVED_MAX", 99)
    monkeypatch.setattr(kdca_home_care, "MAX_PER_DOC", 999)
    pre = load_prefetched()
    over = []
    for sn in sorted({d["sn"] for e in load_map().values() for d in e["docs"]}):
        doc, raw = doc_for_sn(sn), pre.get(str(sn))
        if not doc or not raw:
            continue
        for age in (12, 36, 96, 156):
            n = sum(1 for key, _, _ in doc_items(doc, raw, age) if key in RESERVED)
            if n > RESERVED_MAX:
                over.append((sn, age, n))
    assert over == []


def test_curate_only_touches_kdca_quotes():
    cold = "증상이 경미한 경우는 차가운 공기를 흡입하면 … 경험적 치료로서 확실한 근거는 없으며 …"
    assert curate(cold, "kdca.5727.7") == "hide"
    assert curate("소아에서 효과에 대해 논란이 있으나, … 두드리는 것이 도움이 될 수 있습니다.", "kdca.5474.9") == "hide"
    # 말끝으로 '할 일 없는 설명'을 거르지 않는다 (다래끼 더운 찜질 안내까지 빠졌다)
    stye = "다래끼는 시간이 지나면서 저절로 좋아지지만 더운 찜질이 효과적이고 자주 사용되는 치료 방법입니다."
    assert curate(stye, "kdca.5265.1") == "show"
    assert curate("미지근한 환경을 유지하는 것이 더 안전합니다.", "kdca.6951.3") == "show"
    assert (
        curate("이러한 대증치료에도 증상이 호전되지 않으면 즉시 병원을 방문해야 합니다.", "kdca.5727.10", safety=True)
        == "show"
    )
    assert curate("대부분 48시간 내에 호전되나 심한 경우 입원 치료가 필요합니다.", "kdca.5727.1", safety=True) == "hide"
    # 하지 말라·효과가 없다고 알려 주는 원문은 남긴다 (안전 정보)
    powder = "베이비 파우더(활석 분말)는 항균 효과가 없고 유아가 가루 입자를 흡입할 위험이 있으므로 권하지 않습니다."
    assert curate(powder, "kdca.6514.9") == "show"
    saline = "식염수로 코를 세척하는 것은 효과가 없거나 근거가 불명확하며, 코막힘 등의 증상 완화에 가열식 가습기의 사용이 도움이 된다는 증거는 부족합니다."
    assert curate(saline, "kdca.5651.3") == "show"
    # 팀이 검토한 템플릿 문장은 그대로
    assert curate("감기는 대부분 1주일 안에 좋아져요.", "cold.course") == "show"


def test_stored_guide_with_prognosis_in_see_doctor_is_cleaned_on_read():
    """예전에 저장된 가이드(진료 칸에 경과 문장이 있음)도 다시 보여 줄 때 경과 문장은 빠지고 진료 문장은 lifeSafety로 간다."""
    guide = {
        "status": "ok",
        "diagnosis_label": "크루프",
        "home_care": {
            "sections": [
                {
                    "key": "home",
                    "items": [
                        {"template_item_id": "kdca.5727.6", "text": "환자가 안정을 취할 수 있도록 도와주어야 합니다."}
                    ],
                },
                {
                    "key": "see_doctor",
                    "items": [
                        {
                            "template_item_id": "kdca.5727.1",
                            "text": "대부분 48시간 내에 호전되나 심한 경우 입원 치료가 필요합니다.",
                        },
                        {
                            "template_item_id": "kdca.5727.5",
                            "text": "호흡곤란이 있다면 즉시 병원을 방문하여 적절한 치료를 받아야 합니다.",
                        },
                    ],
                },
            ]
        },
        "focus_points": [],
        "warning_signs": {"go_to_er": [], "see_doctor": []},
        "medications": [],
    }
    v = to_view(guide)
    assert v["life"] == ["환자가 안정을 취할 수 있도록 도와주어야 합니다."]
    assert v["lifeSafety"] == ["호흡곤란이 있다면 즉시 병원을 방문하여 적절한 치료를 받아야 합니다."]


def test_observe_reason_only_when_fever_was_picked():
    focus = {
        "id": "common.focus.observe",
        "title": "아이 상태 살펴보기",
        "why": "열 숫자보다 …",
        "actions": [],
        "reason_for_child": "해열제",
    }
    base = {"focus_points": [focus], "home_care": {"sections": []}, "warning_signs": {}}
    assert build_life_observe({**base, "symptoms": []}, "unknown")["why"] is None  # 해열제만 처방
    assert build_life_observe({**base, "symptoms": ["열"]}, "unknown")["why"] == "열 숫자보다 …"
