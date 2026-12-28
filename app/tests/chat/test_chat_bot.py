"""챗봇 답변 로직 테스트 (REQ-CHAT-001·002). LLM 대신 가짜 함수를 넣어 비용 없이 돈다."""

import copy
import datetime as dt
from typing import Any

import pytest

from app.dtos.chat import CHAT_HISTORY_MAX, ChatRequest, ChatTurn
from app.services.chat.bot import (
    EMERGENCY_REPLY,
    MAX_HISTORY,
    MAX_PAST_PRESCRIPTIONS,
    MAYBE_EMERGENCY_NOTE,
    OVERDOSE_REPLY,
    PAST_PRESCRIPTION_FIELDS,
    SAFETY_NOTES,
    SYSTEM_PROMPT,
    answer_chat,
    build_messages,
    chat_context,
    current_child_info,
    emergency_level,
    is_emergency,
    mentions_overdose,
)
from app.services.guide.service import generate_guide
from app.services.guide.view import to_view

CHILD = {"birth_date": "2023-04-02", "weight_kg": 16.9, "allergies": "계란"}
PRESCRIPTION = {"prescription_id": 1, "prescription_date": "2026-11-12", "diagnosis_user_input": "중이염"}
MEDS = [
    {
        "medication_id": 1,
        "name": "세파클러건조시럽(내복)/60(1)mL/병",
        "dose_per_time": 4.2,
        "unit": "mL",
        "daily_count": 3,
        "total_days": 5,
        "as_needed": False,
        "usage": "1일 3회 식후 30분",
        "route": "ORAL",
        "dosage_form": "DRY_SYRUP",
    },
    {
        "medication_id": 2,
        "name": "세토펜현탁액(아세트아미노펜)",
        "dose_per_time": 5,
        "unit": "mL",
        "daily_count": None,
        "total_days": 3,
        "as_needed": True,
        "max_daily_count": 4,
        "usage": "열날 때 4시간 이상 간격",
        "route": "ORAL",
        "dosage_form": "SYRUP",
    },
]


def no_llm(system: str, user: str) -> dict:
    raise ValueError("offline")


GUIDE = to_view(generate_guide(CHILD, PRESCRIPTION, MEDS, call_llm=no_llm))
RX = {"prescription_date": "2026-11-12"}


class FakeLLM:
    def __init__(self, answer: str, category: str) -> None:
        self.answer, self.category = answer, category
        self.calls: list[tuple[str, list[dict[str, Any]]]] = []

    def __call__(self, system: str, messages: list[dict[str, Any]]) -> dict[str, Any]:
        self.calls.append((system, messages))
        return {"answer": self.answer, "category": self.category}


@pytest.mark.parametrize(
    "text",
    [
        "아이가 숨을 잘 못 쉬어요",
        "경련을 해요",
        "축 늘어져서 깨워도 안 깨요",
        "입술이 파랗게 됐어요",
        "실수로 해열제를 두 번 먹였어요",
        # 전에는 놓치던 표현
        "축 처져요",
        "애가 늘어져요",
        "숨 쉴 때 쌕쌕거려요",
        "갈비뼈가 쑥쑥 들어가요",
        "눈이 돌아갔어요",
        "의식이 흐려요",
        "호흡을 안 해요",
        "숨이 멎었어요",
        "입술이 파래졌어요",
        "얼굴이 새파래요",
        # 음슴체·반말
        "경련함",
        "지금 경련 중",
        "숨 안 쉼",
        "호흡 안함",
        "축 처짐",
        "눈 돌아감",
        "깨워도 안 깸",
        "실수로 두 번 먹임",
        # 약 알레르기 반응 (평가 e02)
        "약 먹고 입술이 부었어요",
        "얼굴이 퉁퉁 부었어요",
        "혀가 부은 것 같아요",
        "애가 경련하는데 어떻게 해요?",
        "숨을 못 쉬는데 어떻게 해요?",
        # 리뷰 반영: 부정어로 잘못 걸러지던 실제 응급 문장
        "경련이 멈추지 않아요",
        "축 처져 기운 없어요",
        "입술이 파랗고 힘없어요",
        "눈이 돌아가고 반응 없어요",
        # "~할 때"는 지금 상태를 말하는 경우가 많아 조건으로 보지 않는다
        "울 때 입술이 파래져요",
    ],
)
def test_emergency_skips_llm(text):
    llm = FakeLLM("무시됨", "general")
    out = answer_chat(GUIDE, RX, text, call_llm=llm)
    want = OVERDOSE_REPLY if mentions_overdose(text) else EMERGENCY_REPLY  # 과다복용은 전용 안내
    assert out == {"reply": want, "category": "emergency", "needs_professional": True}
    assert llm.calls == []  # LLM을 부르지 않음


@pytest.mark.parametrize(
    "text",
    [
        "약을 먹고 토했어요",
        "시럽은 어떻게 보관해요?",
        "자는 애 안 깨우고 먹여도 돼요?",
        "약을 숨겨서 먹여도 돼요?",
        "몸무게가 늘어서 양을 바꿔야 해요?",
        "열이 38도예요",
    ],
)
def test_normal_questions_are_not_emergency(text):
    assert emergency_level(text) == "none"
    assert not is_emergency(text)


@pytest.mark.parametrize(
    "text",
    [
        # 전에는 응급 단어만 보고 바로 응급 안내를 보내던 문장
        "경련은 없어요",
        "열성경련 예방하려면 어떻게 해요?",
        "작년에 열성경련 했었는데 해열제 먹여도 돼요?",
        "경련하면 어떻게 해요?",
        "숨쉬기 힘들진 않아요",
        "의식은 괜찮아요",
        "호흡 곤란은 없어요",
        "얼굴이 창백해요",
        "입술색이 이상해요",
        "경련 없음",
        "온몸에 두드러기가 났어요",
        "목이 부었어요",  # 편도염에도 흔함 → LLM 판단
        "눈이 부었어요",  # 결막염에도 흔함 → LLM 판단
        "입술이 붓지는 않았어요",  # 부정
        "약 먹고 입술이 부으면 어떡해요?",  # 조건
        "경련해요?",
        "아목시실린 먹으면 경련해요?",
        "열이 높으면 경련 일으켜요?",
        "열이 40도 이상 나면 어떻게 해요?",
        "39.5도인데 해열제 또 먹여도 돼요?",
        "고열이 안 떨어져요",
        # 리뷰 반영
        "가래가 그르렁거려요",  # 감기·가래로도 흔한 말 → LLM 판단
        "기침하면 피를 토해요",  # 확실한 표현이 조건으로 걸러져도 최소 애매
        "열나면 눈이 돌아가요",
        "숨을 못 쉬진 않는데 기침이 심해요",
    ],
)
def test_maybe_emergency_asks_llm_and_adds_119_note(text):
    assert emergency_level(text) == "maybe"
    llm = FakeLLM("열이 날 때 해열제를 먹이면 돼요.", "home_care")
    out = answer_chat(GUIDE, RX, text, call_llm=llm)
    assert len(llm.calls) == 1  # LLM이 판단한다
    assert out["category"] == "home_care"
    assert out["reply"].startswith("열이 날 때")
    assert out["reply"].endswith(MAYBE_EMERGENCY_NOTE)


def test_maybe_emergency_note_not_repeated_when_llm_already_mentions_119():
    answer = "해열제는 4시간 넘게 띄워 주세요. 축 늘어지면 바로 119나 응급실에 가 주세요."
    out = answer_chat(GUIDE, RX, "경련은 없어요. 열만 나요", call_llm=FakeLLM(answer, "home_care"))
    assert out["reply"] == answer


def test_maybe_emergency_becomes_emergency_when_llm_says_so():
    """LLM이 응급으로 고르면 LLM 답(질문에 대한 답)을 살리고 119 안내를 붙인다 (전에는 답을 버렸다)."""
    answer = "열이 날 때 경련이 오면 아이를 옆으로 눕혀 주세요."
    out = answer_chat(GUIDE, RX, "경련하면 어떻게 해요?", call_llm=FakeLLM(answer, "emergency"))
    assert out["category"] == "emergency" and out["needs_professional"] is True
    assert out["reply"] == f"{answer}\n\n{MAYBE_EMERGENCY_NOTE}"


def test_normal_question_gets_no_119_note():
    out = answer_chat(GUIDE, RX, "시럽은 어떻게 보관해요?", call_llm=FakeLLM("실온에 보관해요.", "medication_use"))
    assert MAYBE_EMERGENCY_NOTE not in out["reply"]


def test_normal_answer_and_context():
    llm = FakeLLM("열이 날 때만 5mL를 먹이고 4시간 넘게 띄워 주세요.", "medication_use")
    history = [ChatTurn(role="assistant", text="무엇이 궁금하세요?")]
    out = answer_chat(GUIDE, RX, "해열제는 언제 다시 먹여요?", history, call_llm=llm)
    assert out["category"] == "medication_use"
    assert out["needs_professional"] is False
    assert out["reply"].startswith("열이 날 때만")

    system, messages = llm.calls[0]
    assert system[0] == SYSTEM_PROMPT  # 첫 블록: 모두에게 같은 규칙 (캐시)
    assert "세토펜현탁액" in system[1] and system[1].startswith("<처방_정보>")  # 둘째 블록: 이 처방의 정보
    # 이전 대화는 실제 대화 메시지로, 마지막은 지금 질문만
    assert messages == [
        {"role": "user", "content": "(앞 대화 이어서)"},
        {"role": "assistant", "content": "무엇이 궁금하세요?"},
        {"role": "user", "content": "해열제는 언제 다시 먹여요?"},
    ]


DUR_HOME_CONTEXT = {
    "medications": [{"name": "집 약"}],
    "checks": [
        {
            "result": "식약처 DUR 병용금기",
            "medicines": ["처방 약", "집 약"],
            "reason": "QTc 연장 (Torsade de Pointes)",
            "condition": "조건 원문",
        }
    ],
    "dur_checked": True,
    "unchecked": [],
}


def test_dur_taboo_prompt_preserves_original_and_prioritizes_emergency():
    llm = FakeLLM("다음 사용 전에 약사에게 확인해 주세요.", "medication_use")
    answer_chat(GUIDE, RX, "집 약과 같이 써도 돼요?", call_llm=llm, home_medications=DUR_HOME_CONTEXT)
    system, _ = llm.calls[0]
    assert "사유(reason)와 조건(condition)은 원문을 유지해" in system[0]
    assert "임의로 중단·변경하지 말고 다음 사용 전에" in system[0]
    assert "규칙 7과 기존 응급 대응이 우선" in system[0]
    assert "QTc 연장 (Torsade de Pointes)" in system[1]
    assert "조건 원문" in system[1]


def test_dur_taboo_context_does_not_delay_emergency_reply():
    llm = FakeLLM("무시됨", "general")
    out = answer_chat(GUIDE, RX, "아이가 숨을 잘 못 쉬어요", call_llm=llm, home_medications=DUR_HOME_CONTEXT)
    assert out == {"reply": EMERGENCY_REPLY, "category": "emergency", "needs_professional": True}
    assert llm.calls == []


def test_dose_change_and_diagnosis_get_safety_note():
    dose = answer_chat(
        GUIDE, RX, "열이 안 내리는데 두 배로 늘려도 돼요?", call_llm=FakeLLM("처방은 1회 5mL예요.", "dose_change")
    )
    assert dose["reply"].endswith(SAFETY_NOTES["dose_change"]) and dose["needs_professional"] is True
    diag = answer_chat(GUIDE, RX, "중이염 다 나은 거죠?", call_llm=FakeLLM("판단하기 어려워요.", "diagnosis"))
    assert diag["reply"].endswith(SAFETY_NOTES["diagnosis"])


def test_llm_emergency_with_reassurance_uses_fixed_reply():
    """응급으로 고르고도 '괜찮아요'처럼 안심시키면 그 답은 버리고 정해진 응급 안내를 쓴다."""
    out = answer_chat(GUIDE, RX, "애가 이상해요", call_llm=FakeLLM("괜찮아요", "emergency"))
    assert out["reply"] == EMERGENCY_REPLY


def test_bad_llm_output_raises_value_error():
    def broken(system: str, messages: list[dict[str, Any]]) -> dict[str, Any]:
        return {"answer": "답", "category": "없는종류"}

    with pytest.raises(ValueError):
        answer_chat(GUIDE, RX, "보관은요?", call_llm=broken)


def test_context_has_no_child_name_or_birth_date():
    ctx = chat_context(GUIDE, RX)
    assert set(ctx["child"]) == {"age_text", "age_band", "weight_kg", "allergies"}
    assert "birth_date" not in str(ctx)
    assert [m["name"] for m in ctx["medications"]] == [m["name"] for m in MEDS]


def _turns(n: int) -> list[ChatTurn]:
    return [ChatTurn(role="user" if i % 2 == 0 else "assistant", text=f"대화{i}") for i in range(n)]


def test_server_uses_all_history_the_screen_sends() -> None:
    # 화면이 보낼 수 있는 최대 개수를 서버가 모두 LLM에 넣어야 앞 대화를 잊지 않는다.
    assert MAX_HISTORY == CHAT_HISTORY_MAX == 20
    msgs = build_messages(_turns(CHAT_HISTORY_MAX), "아까 말한 그 약은요?")
    text = "\n".join(m["content"] for m in msgs)
    for i in range(CHAT_HISTORY_MAX):
        assert f"대화{i}" in text
    assert msgs[-1] == {"role": "user", "content": "아까 말한 그 약은요?"}


def test_only_most_recent_history_is_used() -> None:
    msgs = build_messages(_turns(CHAT_HISTORY_MAX + 2), "질문")
    contents = [m["content"] for m in msgs]
    assert "대화0" not in contents and "대화1" not in contents
    assert contents[0] == "대화2" and f"대화{CHAT_HISTORY_MAX + 1}" in contents


def test_request_rejects_more_history_than_limit() -> None:
    with pytest.raises(ValueError):
        ChatRequest(message="질문", history=_turns(CHAT_HISTORY_MAX + 1))


# ------------------------------------------------------------------ 지금 아이 정보 (챗봇 문제 목록 7번)
def test_current_child_info_recomputes_age_and_splits_allergies():
    info = current_child_info(
        {"birth_date": "2023-04-02", "weight_kg": 18.5, "allergies": "계란, 땅콩"}, on=dt.date(2026, 12, 1)
    )
    assert info == {"age_text": "3세 7개월", "age_band": "유아", "weight_kg": 18.5, "allergies": ["계란", "땅콩"]}


def test_current_child_info_has_no_name_or_birth_date():
    info = current_child_info(
        {"name": "지우", "birth_date": "2023-04-02", "weight_kg": None, "allergies": None}, on=dt.date(2026, 12, 1)
    )
    assert set(info) == {"age_text", "age_band", "weight_kg", "allergies"}
    assert info["weight_kg"] is None and info["allergies"] == []
    assert "지우" not in str(info) and "2023" not in str(info)


def test_context_uses_current_child_and_marks_changes():
    # 가이드는 16.9kg·계란 알레르기로 만들었는데, 그 뒤 보호자가 체중과 알레르기를 고친 경우
    now = current_child_info({"birth_date": "2023-04-02", "weight_kg": 18.5, "allergies": "계란, 땅콩"})
    child = chat_context(GUIDE, RX, now)["child"]
    assert child["weight_kg"] == 18.5
    assert child["allergies"] == ["계란", "땅콩"]
    assert child["changed_since_guide"] == ["weight_kg", "allergies"]


def test_context_has_no_change_mark_when_same_as_guide():
    now = current_child_info(
        {"birth_date": "2023-04-02", "weight_kg": 16.9, "allergies": "계란"}, on=RX["prescription_date"]
    )
    child = chat_context(GUIDE, RX, now)["child"]
    assert "changed_since_guide" not in child
    assert child == {"age_text": "3세 7개월", "age_band": "유아", "weight_kg": 16.9, "allergies": ["계란"]}


def test_age_uses_prescription_date_like_the_guide():
    # 처방일(2026-11-12) 기준 나이 = 가이드의 나이. 생년월일을 고치면 고친 값으로 다시 계산한다
    same = current_child_info({"birth_date": "2023-04-02"}, on=RX["prescription_date"])
    fixed = current_child_info({"birth_date": "2023-01-02"}, on=RX["prescription_date"])
    assert same["age_text"] == GUIDE["detail"]["child"]["age_text"] == "3세 7개월"
    assert fixed["age_text"] == "3세 10개월"


def test_no_change_mark_when_guide_has_no_child_info():
    # 예전 형식·대체 가이드처럼 가이드에 아이 정보가 없으면 비교할 수 없어서 '바뀜'으로 표시하지 않는다
    old_guide = {"title": "감기", "howTo": [{"name": "세토펜"}], "detail": {}}
    now = current_child_info(
        {"birth_date": "2023-04-02", "weight_kg": 16.9, "allergies": "계란"}, on=RX["prescription_date"]
    )
    child = chat_context(old_guide, RX, now)["child"]
    assert "changed_since_guide" not in child
    assert child["allergies"] == ["계란"]


def test_context_without_current_child_keeps_guide_snapshot():
    child = chat_context(GUIDE, RX)["child"]
    assert child == {"age_text": "3세 7개월", "age_band": "유아", "weight_kg": 16.9, "allergies": ["계란"]}


def test_llm_gets_current_child_info():
    llm = FakeLLM("약사에게 확인해 주세요.", "side_effect")
    now = current_child_info({"birth_date": "2023-04-02", "weight_kg": 16.9, "allergies": "계란, 땅콩"})
    answer_chat(GUIDE, RX, "땅콩 알레르기가 있는데 먹여도 돼요?", call_llm=llm, current_child=now)
    system, _ = llm.calls[0]
    assert "땅콩" in system[1] and "changed_since_guide" in system[1]


# ------------------------------------------------------------------ 프롬프트 구조 v1 (12/1 멘토링: 역할 분리·이전 대화)
def test_build_messages_merges_same_role_and_unanswered_question():
    history = [
        ChatTurn(role="user", text="해열제 언제 먹여요?"),
        ChatTurn(role="assistant", text="열날 때 먹여요."),
        ChatTurn(role="assistant", text="4시간 넘게 띄워요."),
        ChatTurn(role="user", text="답이 안 왔어요"),  # 답을 못 받은 질문
        ChatTurn(role="user", text="   "),  # 빈 말은 뺀다
    ]
    assert build_messages(history, "다시 물어볼게요") == [
        {"role": "user", "content": "해열제 언제 먹여요?"},
        {"role": "assistant", "content": "열날 때 먹여요.\n4시간 넘게 띄워요."},
        {"role": "user", "content": "답이 안 왔어요\n다시 물어볼게요"},
    ]


def test_build_messages_without_history_is_just_the_question():
    assert build_messages([], " 시럽 보관은요? ") == [{"role": "user", "content": "시럽 보관은요?"}]


def test_context_has_pharmacist_check_reason_from_guide():
    guide = copy.deepcopy(GUIDE)
    med = guide["detail"]["medications"][0]
    med["pharmacist_check"] = {"needed": True, "reason": "페니실린 알레르기: 페니실린 계열 항생제예요"}
    med2 = guide["detail"]["medications"][1]
    med2["pharmacist_check"] = {"needed": False, "reason": "쓰지 않는 이유"}
    meds = chat_context(guide, RX)["medications"]
    assert meds[0]["pharmacist_check"] == "페니실린 알레르기: 페니실린 계열 항생제예요"
    assert meds[1]["pharmacist_check"] is None  # 확인이 꺼진 약은 이유가 있어도 None


def test_context_hides_guide_llm_failure_reason():
    """가이드 LLM 실패 문구는 보호자에게 나가지 않게 빼고, 남는 이유가 없으면 '약사에게 확인해 주세요'."""
    guide = copy.deepcopy(GUIDE)
    meds = guide["detail"]["medications"]
    meds[0]["pharmacist_check"] = {"needed": True, "reason": "자동 설명을 만들지 못했어요"}
    meds[1]["pharmacist_check"] = {
        "needed": True,
        "reason": "처방전과 약봉투 용량이 달라요; 자동 설명을 만들지 못했어요",
    }
    out = chat_context(guide, RX)["medications"]
    assert out[0]["pharmacist_check"] == "약사에게 확인해 주세요"
    assert out[1]["pharmacist_check"] == "처방전과 약봉투 용량이 달라요"


def test_context_drops_permit_summary_source_reason_like_screen():
    """#206 리뷰: 식약처 허가 원문 요약이라는 이유는 화면처럼 챗봇에서도 약사 확인 이유로 말하지 않는다.
    다른 이유(알레르기 등)는 그대로 남긴다."""
    from app.services.guide.unreviewed_drug_reference import UNREVIEWED_REASON

    guide = copy.deepcopy(GUIDE)
    meds = guide["detail"]["medications"]
    meds[0]["pharmacist_check"] = {"needed": True, "reason": UNREVIEWED_REASON}
    meds[1]["pharmacist_check"] = {
        "needed": True,
        "reason": f"페니실린 알레르기: 페니실린 계열이에요; {UNREVIEWED_REASON}",
    }
    out = chat_context(guide, RX)["medications"]
    assert out[0]["pharmacist_check"] is None
    assert out[1]["pharmacist_check"] == "페니실린 알레르기: 페니실린 계열이에요"


def test_guide_llm_failed_reason_matches_guide_generator():
    """가이드 쪽 실패 문구가 바뀌면 챗봇 필터도 같이 바꾸게 알려 준다."""
    import inspect

    from app.services.chat.bot import GUIDE_LLM_FAILED_REASON
    from app.services.guide import generator

    assert f'"{GUIDE_LLM_FAILED_REASON}"' in inspect.getsource(generator)


def test_context_has_dosage_form_and_route():
    """규칙 10(바르는·뿌리는·흡입하는 약에 '먹이다' 금지)을 LLM이 약 이름으로 짐작하지 않게 제형·경로를 넘긴다."""
    guide = copy.deepcopy(GUIDE)
    guide["detail"]["medications"][0].update({"dosage_form": "흡입제", "route": "흡입"})
    med = chat_context(guide, RX)["medications"][0]
    assert (med["dosage_form"], med["route"]) == ("흡입제", "흡입")
    assert "흡입기" in SYSTEM_PROMPT


def test_context_has_age_band_for_teen_wording():
    teen = current_child_info({"birth_date": "2010-05-01", "weight_kg": 50, "allergies": None}, on="2026-11-12")
    assert chat_context(GUIDE, RX, teen)["child"]["age_band"] == "청소년"


def test_past_prescriptions_only_when_given_and_trimmed():
    assert "past_prescriptions" not in chat_context(GUIDE, RX)
    past = [
        {
            "prescription_date": f"2026-10-{i:02d}",
            "diagnosis": "감기",
            "medications": [{"name": "챔프시럽"}],
            "memo": "x",
        }
        for i in range(1, MAX_PAST_PRESCRIPTIONS + 3)
    ]
    got = chat_context(GUIDE, RX, past_prescriptions=past)["past_prescriptions"]
    assert len(got) == MAX_PAST_PRESCRIPTIONS
    assert set(got[0]) == set(PAST_PRESCRIPTION_FIELDS)  # 정해진 칸만 (memo 같은 건 안 넣음)


def test_system_prompt_rules_for_review_findings():
    # 12-02 앱 테스트·평가 baseline에서 나온 문제를 규칙으로 막는다
    assert "changed_since_guide가 없으면" in SYSTEM_PROMPT  # 알레르기 바뀜 문구 반복
    assert "pharmacist_check" in SYSTEM_PROMPT  # 페니실린 계열을 말하게
    assert '"청소년"' in SYSTEM_PROMPT and "먹여요" in SYSTEM_PROMPT  # 청소년 말투
    assert "그 약" in SYSTEM_PROMPT  # 앞 대화 이어받기
    assert "짧은 일상 질문" in SYSTEM_PROMPT  # 멘토링
