"""제형 요령 근거 확인(허가 원문 같은 뜻 문장)과 사용 지시 문장 선별 회귀 테스트. 문장은 합성이며 실제 품목 검증과 따로 본다."""

import pytest

from app.services.guide import important_info_selection as iis
from app.services.guide import service
from app.services.guide import taboo_notice as tn


def _run(monkeypatch, tips, permit, form="시럽", route="내복", name="테스트약", reference="보관: 실온."):
    monkeypatch.setattr(tn, "permit_sections", lambda med, *a, **k: {"_seq": "1", "적용상의 주의": permit})
    guide = {
        "medications": [{"medication_id": 1, "dosage_form": form, "how_to_give": ["식후 30분에 먹여 주세요.", *tips]}]
    }
    meds = [{"medication_id": 1, "name": name, "dosage_form": form, "route": route, "usage": "식후 30분"}]
    return service.drop_unsupported_form_tips(guide, meds, {1: reference})["medications"][0]["how_to_give"][1:]


# 참고자료(800자)에 빠졌고 원문은 '투여한다', LLM은 '먹여요'라 낱말 대조가 맞지 않던 흔들기 안내
def test_shake_tip_kept_when_permit_says_same(monkeypatch):
    assert _run(monkeypatch, ["사용 전 잘 흔들어 먹여요."], "12) 사용 전 잘 흔들어 투여한다.") == [
        "사용 전 잘 흔들어 먹여요."
    ]


@pytest.mark.parametrize(
    ("tip", "permit"),
    [
        ("병을 흔들어 먹여요.", "냉동하거나 흔들지 않는다."),  # 원문은 금지, 안내는 흔들기
        ("사용 후 흔들어 주세요.", "사용 전 잘 흔들어 투여한다."),  # 때가 다름
        ("흔들어 먹여요.", "투여직전에 주사용액을 조제하여 충분히 흔들어 투여한다."),  # 주사 문장은 근거가 아님
        ("흔들어 먹여요.", "점안 전 잘 흔들어 사용한다."),  # 다른 경로
        ("흔들어 먹여요.", "어린이의 손이 닿지 않는 곳에 보관한다."),  # 근거 없음
        ("우유에 섞어 먹여요.", "이 약은 다른 약물과 혼합해서는 안 된다."),  # 원문은 섞지 말라
        (
            "아이 손이 닿지 않는 곳에서 먹여 주세요.",
            "1) 소아의 손이 닿지 않는 곳에 보관한다.",
        ),  # 보관 문장은 먹이는 요령이 아님
        (
            "연고는 아이 손이 닿지 않는 곳에 두고 발라요.",
            "자극을 일으킬 수 있으므로 안면, 눈 및 점막 등에 닿지 않게 한다.",
        ),  # 닿는 대상이 다름
    ],
)
def test_opposite_or_unrelated_permit_does_not_support(monkeypatch, tip, permit):
    assert _run(monkeypatch, [tip], permit) == []


def test_negative_tip_kept_when_permit_forbids(monkeypatch):
    assert _run(monkeypatch, ["병을 흔들지 마세요."], "냉동하거나 흔들지 않는다.") == ["병을 흔들지 마세요."]
    assert _run(monkeypatch, ["다른 약과 섞지 말고 먹여요."], "이 약은 다른 약물과 혼합해서는 안 된다.") == [
        "다른 약과 섞지 말고 먹여요."
    ]


def test_eye_tips_follow_eye_permit(monkeypatch):
    permit = (
        "점안시 용기의 입구가 직접 눈에 닿지 않도록 주의한다. 1-5분간 눈꺼풀을 닫고 누낭부를 압박시킨 후 눈을 뜬다."
    )
    tips = ["용기 끝이 눈에 닿지 않게 넣어요.", "넣은 뒤 눈구석을 가볍게 눌러 주세요."]
    assert _run(monkeypatch, tips, permit, form="점안액", route="외용") == tips
    # 먹는 약에는 점안 문장이 근거가 되지 않는다
    assert _run(monkeypatch, ["용기 끝이 닿지 않게 먹여요."], permit) == []


def test_eye_ointment_named_by_product(monkeypatch):
    # 제형 칸이 '연고'뿐이어도 품목명이 안연고면 눈에 쓰는 약이다
    permit = "점안시 용기의 입구가 직접 눈에 닿지 않도록 주의한다."
    tip = ["연고를 넣을 때 용기 끝이 눈에 닿지 않도록 해요."]
    assert _run(monkeypatch, tip, permit, form="연고", route="외용", name="테스트안연고") == tip
    assert _run(monkeypatch, tip, permit, form="연고", route="외용", name="테스트연고") == []


def test_supported_clause_kept_unsupported_clause_dropped(monkeypatch):
    permit = "점안시 용기의 입구가 직접 눈에 닿지 않도록 주의한다."
    out = _run(
        monkeypatch,
        ["눈약은 용기 끝이 눈에 닿지 않게 하고, 아래 눈꺼풀을 살짝 당겨 넣어요."],
        permit,
        form="점안액",
        route="외용",
    )
    assert out == ["눈약은 용기 끝이 눈에 닿지 않게 해요."]


def _unit(text, kind, topics):
    return iis.Unit(text=text, field="사용 주의", kind=kind, value=5.0, order=(9, 0), topics=frozenset(topics))


def test_use_instruction_not_penalized_as_same_reaction():
    p = iis._Picker([], {"연령 금기(DUR)": "", "보관": ""}, 800)
    p.topics = {"눈·귀"}
    told = _unit("용기 끝이 눈에 닿지 않도록 한다.", "사용 주의", {"눈·귀"})
    reaction = _unit("일시적으로 눈이 흐려질 수 있다.", "사용 주의", {"눈·귀"})
    assert p.worth(told) == pytest.approx(5.0)
    assert p.worth(reaction) == pytest.approx(5.0 - iis._SAME_TOPIC)


def test_same_target_supported(monkeypatch):
    tip = ["패치는 아이 손이 닿지 않는 곳에 붙여 주세요."]
    permit = "3) 이 약을 떼어 낼 가능성이 있는 소아는 손이 닿지 않는 부위에 붙이는 것이 권장된다."
    assert _run(monkeypatch, tip, permit, form="패취", route="외용") == tip


def test_eye_gel_tip_contact_allowed_like_eye_drops(monkeypatch):
    # 점안액에 근거 없이 허용하던 '용기 끝이 닿지 않게'는 품목명으로 눈에 쓰는 약이면 제형 칸이 연고여도 같다
    tip = ["용기 끝이 눈꺼풀이나 속눈썹에 닿지 않게 넣어 주세요."]
    assert (
        _run(
            monkeypatch,
            tip,
            "1) 어린이의 손이 닿지 않는 곳에 보관한다.",
            form="연고",
            route="외용",
            name="테스트점안겔",
        )
        == tip
    )


def test_press_object_must_match(monkeypatch):
    # 원문은 눈물주머니(눈 안쪽 구석)를 누르라 한다: 같은 곳을 누르는 안내만 남기고 눈(눈알)을 누르라는 안내는 뺀다
    permit = "1~5분간 눈을 감고 눈물주머니를 압박시킨 후에 눈을 뜨게 한다."
    corner = ["넣은 뒤에는 눈을 감고 안쪽 모서리를 1~2분 가볍게 눌러 주세요."]
    assert _run(monkeypatch, corner, permit, form="점안액", route="외용") == corner
    assert _run(monkeypatch, ["보호자가 손으로 눈을 가볍게 눌러 주세요."], permit, form="점안액", route="외용") == []


def test_keep_place_not_backed_by_attach_place(monkeypatch):
    # 원문은 '손이 닿지 않는 부위에 붙인다'(붙이는 곳): '손이 닿지 않게 두고'(두는 곳)의 근거가 아니다
    permit = "3) 이 약을 떼어 낼 가능성이 있는 소아는 손이 닿지 않는 부위에 붙이는 것이 권장된다."
    assert _run(monkeypatch, ["패치는 아이 손이 닿지 않게 두고 써요."], permit, form="패취", route="외용") == []


def test_clause_losing_its_timing_is_not_kept(monkeypatch):
    # '먹은 뒤'가 든 절만 빠지면 '잠시 앉아 있게'가 언제인지 잃는다: 문장째 뺀다
    permit = "1) 서거나 앉은 자세로 복용하고 적어도 취침 1시간 전에 복용한다."
    assert _run(monkeypatch, ["먹은 뒤 바로 눕히지 말고 잠시 앉아 있게 해 주세요."], permit, form="정제") == []


def test_clause_before_timing_is_kept(monkeypatch):
    # '넣은 뒤'는 뒤 절의 때라 앞 절('용기 끝이 눈에 닿지 않게 눈 위에서 넣고')은 남긴다
    permit = "점안시 용기의 입구가 직접 눈에 닿지 않도록 주의한다."
    out = _run(
        monkeypatch,
        ["용기 끝이 눈에 닿지 않게 눈 위에서 넣고, 넣은 뒤에는 눈꺼풀을 살짝 눌러 주세요."],
        permit,
        form="점안액",
        route="외용",
    )
    assert out == ["용기 끝이 눈에 닿지 않게 눈 위에서 넣어요."]


# LLM이 한글 자리에 섞어 쓴 한자('눈头')는 원문에 없는 글자라 기계로 고칠 수 없다. 새 근거 확인으로 살리지 않고 전과 같이 판단한다
def test_foreign_han_tip_not_restored_by_new_grounding(monkeypatch):
    permit = "1-5분간 눈꺼풀을 닫고 누낭부를 압박시킨 후 눈을 뜬다."
    assert (
        _run(
            monkeypatch,
            ["넣은 뒤 눈을 감고 눈头 안쪽 눈구석을 가볍게 눌러 주세요."],
            permit,
            form="점안액",
            route="외용",
        )
        == []
    )
    # 같은 뜻의 한글 문장은 그대로 근거가 인정된다
    assert _run(
        monkeypatch, ["넣은 뒤 눈을 감고 안쪽 눈구석을 가볍게 눌러 주세요."], permit, form="점안액", route="외용"
    ) == ["넣은 뒤 눈을 감고 안쪽 눈구석을 가볍게 눌러 주세요."]


def test_han_written_in_permit_is_not_foreign():
    assert service._foreign_han("눈头을 눌러 주세요.", "누낭부를 압박한다.")
    assert not service._foreign_han("어린선(魚鱗癬)이 있으면 발라요.", "어린선(魚鱗癬) 환자에게 사용한다.")
    assert not service._foreign_han("눈구석을 눌러 주세요.", "누낭부를 압박한다.")
