"""오늘 체크리스트 문장 (평가 v2 사람 채점 rx060·rx016, 코드 검사 A3).

- 청소년은 본인이 읽으므로 '먹였나요·챙겨 줬나요'를 본인 말투로, 관찰 문장은 '보호자에게 알리기'로
- 같은 관찰 문장(관리 포인트 common.focus.observe와 고정 문장)이 두 번 나오지 않게
- 템플릿 행동 문장을 그대로 바꾸면 앞뒤가 안 맞는 항목은 템플릿의 check 문장을 쓴다
"""

import json

from app.services.guide import generator as g

FOCUS = json.loads((g.RESOURCE_DIR / "templates" / "DATA-REF-006_focus.json").read_text(encoding="utf-8"))
MED = {"name": "하이드라섹산30mg(라세카도트릴)", "dosage_form": "산제",
       "schedule": {"type": "fixed", "slots": ["아침", "점심", "저녁"], "daily_count": 3}}  # fmt: skip


def _focus(*ids: str) -> list[dict]:
    items = {it["id"]: it for group in FOCUS["groups"].values() for it in group}
    return [{"id": i, "actions": items[i]["actions"], "_check": items[i].get("check")} for i in ids]


def test_teen_checklist_is_in_own_voice_and_observe_once():
    focus = _focus("ent.focus.fluid", "ent.focus.eat", "common.focus.observe")
    texts = [it["text"] for it in g.build_checklist([MED], focus, "청소년")]
    assert texts == [
        "하이드라섹산30mg: 아침·점심·저녁 3번 먹었나요?",
        "경구수액을 처방받았다면 먹어서 수분을 채웠나요?",
        "탈수가 나아지면 평소처럼 먹었나요?",
        g.TEEN_OBSERVE_CHECK,
    ]


def test_guardian_checklist_keeps_guardian_voice():
    focus = _focus("common.focus.observe", "ent.focus.fluid")
    texts = [it["text"] for it in g.build_checklist([MED], focus, "학령기")]
    assert texts == [
        "하이드라섹산30mg: 아침·점심·저녁 3번 먹였나요?",
        "경구수액을 처방받았다면 먹여서 수분을 채워 줬나요?",
        g.OBSERVE_CHECK,
    ]


def test_every_focus_action_reads_well_for_teen():
    """모든 관리 포인트 체크 문장이 질문형이고, 청소년용에 보호자 말투가 남지 않는다."""
    for group in FOCUS["groups"].values():
        for it in group:
            text = it.get("check") or g.as_check(it["actions"][0])
            assert text.endswith("?"), text
            teen = g.for_teen(text)
            assert not any(w in teen for w in ("먹였", "먹여", "줬나요", "해 줬")), teen


def test_short_name_drops_nested_brackets():
    assert g._short("크라맥스정625밀리그램(아목시실린·클라불란산칼륨(4:1))") == "크라맥스정625밀리그램"
