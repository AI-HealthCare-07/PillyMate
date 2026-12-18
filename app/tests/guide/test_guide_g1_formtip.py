"""제형 요령 근거 확인(허가 원문 같은 뜻 문장)과 사용 지시 문장 선별 회귀 테스트. 문장은 합성이며 실제 품목 검증과 따로 본다."""

import copy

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


# #203 리뷰: 품목명 낱말 일부('코대원'의 코, '겔포스'의 겔, '당귀'의 귀)로 경로를 정해 먹는 약의 근거 있는 요령이 지워졌다
@pytest.mark.parametrize(
    ("name", "form"),
    [
        ("코대원포르테시럽", "시럽"),
        ("겔포스엠현탁액", "현탁액"),
        ("당귀작약산엑스과립", "과립"),
        ("뮤코펙트시럽", "시럽"),
        ("티눈이지정", "정"),
    ],
)
def test_oral_route_wins_over_product_name_letters(monkeypatch, name, form):
    tip = ["사용 전 잘 흔들어 먹여 주세요."]
    ref = "사용 전 잘 흔들어 복용한다."
    assert _run(monkeypatch, tip, ref, form=form, route="ORAL", name=name, reference=ref) == tip
    assert _run(monkeypatch, tip, ref, form=form, route="내복", name=name, reference=ref) == tip


@pytest.mark.parametrize(
    ("name", "form", "route", "permit"),
    [
        ("테스트점안액", "점안액", "외용", "점안 전 잘 흔들어 사용한다."),  # 눈 약은 눈 문장이 근거
        ("테스트안연고", "연고", "EXTERNAL", "안연고를 눈에 바르기 전 손을 씻는다."),  # 품목명이 경로를 분명히 말함
        ("테스트점이액", "액", "EXTERNAL", "점이 전 잘 흔들어 사용한다."),
        ("테스트점비액", "액", "EXTERNAL", "분무 전 잘 흔들어 사용한다."),
    ],
)
def test_explicit_route_words_still_set_route(monkeypatch, name, form, route, permit):
    # 같은 경로 문장은 근거가 되고, 먹는 약 문장('복용')은 이 약의 근거가 아니다
    tip = ["사용 전 잘 흔들어 주세요."] if "손" not in permit else ["바르기 전 손을 씻어 주세요."]
    assert _run(monkeypatch, tip, permit, form=form, route=route, name=name) == tip
    oral = ["사용 전 잘 흔들어 먹여 주세요."]
    assert _run(monkeypatch, oral, "사용 전 잘 흔들어 복용한다.", form=form, route=route, name=name) == []


@pytest.mark.parametrize(
    ("form", "route", "name", "want"),
    [
        ("시럽", "내복", "코대원포르테시럽", "먹는"),
        ("현탁액", "내복", "겔포스엠현탁액", "먹는"),
        ("정", "내복", "나잘렌정", "먹는"),  # 이름 안의 '나잘'은 코약이 아니다 (drug_reference.site_of)
        ("크림", "외용", "티눈크림", "피부"),  # '티눈'의 눈은 눈 경로가 아니다
        ("겔", "외용", "계안겔", "피부"),  # '안겔'만으로는 눈약이 아니다 (티눈약)
        ("점안액", "외용", "크리벤트점안액", "눈"),
        ("연고", "외용", "맥시덱스안연고", "눈"),  # 연고 제형이어도 품목명이 눈 경로를 분명히 말함
        ("연고", "외용", "버간점안겔", "눈"),
        ("기타", "외용", "테스트이용액", "귀"),
        ("기타", "외용", "나리타점비액", "코"),
        ("연고", "외용", "후시딘연고", "피부"),
        ("흡입제", "외용", "풀미코트터부헬러", ""),  # 흡입제는 먹는·바르는 경로로 거르지 않는다
        ("시럽", "", "테스트시럽", "먹는"),  # 경로 칸이 비면 제형으로
        ("기타", "", "테스트약", ""),  # 경로·제형 모두 모르면 거르지 않는다
        ("점안액", "내복", "테스트점안액", ""),  # 처방 경로와 제형이 충돌하면 정하지 않는다
    ],
)
def test_card_route_prefers_prescription_route_and_clear_words(form, route, name, want):
    assert service._card_route(form, route, name) == want


def test_unknown_route_does_not_drop_grounded_tip_by_route(monkeypatch):
    """경로를 모르는 약(제형 '기타', 경로 없음): 바르는 문장을 먹는 약 문장과 달라 근거가 아니라고 지우지 않는다."""
    tip = ["바르기 전 잘 흔들어 주세요."]
    assert _run(monkeypatch, tip, "바르기 전 잘 흔들어 사용한다.", form="기타", route="", name="테스트약") == tip


def test_conflicting_route_and_form_is_not_forced_to_oral(monkeypatch):
    tip = ["사용 전 잘 흔들어 주세요."]
    assert (
        _run(monkeypatch, tip, "점안 전 잘 흔들어 사용한다.", form="점안액", route="내복", name="테스트점안액") == tip
    )


@pytest.mark.parametrize(
    ("tip", "permit"),
    [
        ("병을 흔들어 주세요.", "냉동하거나 흔들지 않는다."),  # 반대 뜻은 경로를 몰라도 지운다
        ("사용 후 흔들어 주세요.", "사용 전 잘 흔들어 사용한다."),  # 다른 때
        ("흔들어 주세요.", "투여직전에 주사용액을 조제하여 충분히 흔들어 투여한다."),  # 주사 문장
    ],
)
def test_unknown_route_keeps_other_checks(monkeypatch, tip, permit):
    assert _run(monkeypatch, [tip], permit, form="기타", route="", name="테스트약") == []


# #203 리뷰 (thgPwls98): 경로·보관·부정 판단과 절 나누기 근거 기준
@pytest.mark.parametrize(
    ("tip", "permit", "form", "route", "name"),
    [
        (
            "흔들지 말고 빛을 피해 보관해 주세요.",
            "흔들지 말고 직사광선을 피하여 보관한다.",
            "현탁액",
            "내복",
            "테스트현탁액",
        ),
        (
            "사용 전 잘 흔들어 발라 주세요.",
            "눈 접촉을 피하고 사용 전 잘 흔들어 사용한다.",
            "로션",
            "외용",
            "테스트로션",
        ),
        ("사용 전 잘 흔들어 먹여 주세요.", "사용 전 잘 흔들어 올바르게 사용한다.", "시럽", "내복", "테스트시럽"),
        ("사용 전 잘 흔들어 발라 주세요.", "사용 전 잘 흔들어 환부에 바른다.", "로션", "외용", "테스트로션"),
    ],
)
def test_avoid_verb_and_correctly_are_not_routes(monkeypatch, tip, permit, form, route, name):
    """'피하여·피하고'(피하다)는 피하주사가 아니고, '올바르게'는 바르는 경로가 아니다."""
    assert _run(monkeypatch, [tip], permit, form=form, route=route, name=name) == [tip]


@pytest.mark.parametrize(
    "permit",
    ["피하주사 전 잘 흔들어 사용한다.", "피하 투여 전 잘 흔들어 사용한다.", "피하에 주입하기 전 잘 흔들어 사용한다."],
)
def test_subcutaneous_injection_is_still_not_evidence(monkeypatch, permit):
    assert _run(monkeypatch, ["사용 전 잘 흔들어 먹여 주세요."], permit) == []


def test_skin_sentence_is_still_other_route_for_oral(monkeypatch):
    assert _run(monkeypatch, ["사용 전 잘 흔들어 먹여 주세요."], "사용 전 잘 흔들어 피부에 바른다.") == []


@pytest.mark.parametrize(
    ("tip", "permit", "form", "route", "name"),
    [
        ("먹인 뒤 바로 눕히지 말고 앉혀 두세요.", "복용 후 바로 눕지 말고 앉아 있는다.", "정제", "내복", "테스트정"),
        (
            "넣은 뒤 눈 안쪽 구석을 1분간 눌러 두세요.",
            "점안 후 1~5분간 누낭부를 압박한다.",
            "점안액",
            "외용",
            "테스트점안액",
        ),
    ],
)
def test_auxiliary_dua_is_not_storage(monkeypatch, tip, permit, form, route, name):
    """'앉혀 두세요'·'눌러 두세요'는 앞 동작을 이어 가는 말이라 보관 안내가 아니다."""
    assert _run(monkeypatch, [tip], permit, form=form, route=route, name=name) == [tip]


@pytest.mark.parametrize(
    ("clause", "keep"),
    [
        ("어린이 손이 닿지 않는 곳에 두세요.", True),
        ("아이 손이 닿지 않게 두세요.", True),
        ("냉장 보관해 주세요.", True),
        ("먹인 뒤 앉혀 두세요.", False),
        ("1분간 눌러 두세요.", False),
        ("먹는 시간을 정해 두세요.", False),
        ("마개를 잘 닫아 두세요.", False),
        ("정해진 시간을 놓치지 않도록 챙겨 주세요.", False),
    ],
)
def test_keep_means_where_to_put(clause, keep):
    assert bool(service._TIP_KEEP.search(clause)) is keep


def test_storage_sentence_still_needed_for_where_to_put(monkeypatch):
    permit = "어린이의 손이 닿지 않는 곳에 보관한다."
    tip = ["어린이 손이 닿지 않는 곳에 두세요."]
    assert _run(monkeypatch, tip, permit, form="점안액", route="외용", name="테스트점안액") == tip
    assert _run(monkeypatch, ["손이 닿지 않는 곳에서 먹여 주세요."], permit) == []


@pytest.mark.parametrize(
    ("tip", "permit", "kept"),
    [
        ("사용 전 잘 흔들어 먹여 주세요.", "사용 전 잘 흔들어 복용하되, 냉동하지 않는다.", True),
        (
            "흔들지 말고 먹여 주세요.",
            "사용 전 잘 흔들어 복용하되, 냉동하지 않는다.",
            False,
        ),  # 반대 뜻이 통과하지 않는다
        ("병을 흔들어 먹여요.", "냉동하거나 흔들지 않는다.", False),
        ("병을 흔들어 먹여요.", "흔들거나 냉동하지 않는다.", False),  # '거나'는 뒤의 부정을 함께 받는다
        ("흔들지 말고 먹여 주세요.", "흔들지 말고 복용한다.", True),
        ("냉동하지 말고 잘 흔들어 먹여 주세요.", "사용 전 잘 흔들어 복용한다.", True),
    ],
)
def test_negation_is_read_per_action(monkeypatch, tip, permit, kept):
    """긍정·부정은 문장 전체가 아니라 요령 낱말이 든 마디로 본다."""
    assert _run(monkeypatch, [tip], permit, form="현탁액", name="테스트현탁액") == ([tip] if kept else [])


def test_clause_split_uses_reference_like_whole_sentence(monkeypatch):
    """앞 절 근거가 참고자료에만 있어도 뒤 절만 뺀다 (unsupported와 backed의 기준이 같다)."""
    tip = "사용 전 잘 흔들어 먹이고, 물에 녹여 먹여도 돼요."
    out = _run(monkeypatch, [tip], "이 약은 실온 보관한다.", form="현탁액", reference="12) 사용 전 잘 흔들어 투여한다.")
    assert out == ["사용 전 잘 흔들어 먹여요."]


def test_clause_split_keeps_eye_route_allowance(monkeypatch):
    """점안액에 허용하던 요령은 안연고 문장을 나눌 때도 같은 기준으로 남는다. 근거 없는 뒤 절은 빠진다."""
    tip = "용기 끝이 눈에 닿지 않게 하고, 넣은 뒤 눈을 세게 눌러 주세요."
    out = _run(monkeypatch, [tip], "눈꺼풀을 당겨 점안한다.", form="연고", route="외용", name="테스트안연고")
    assert out == ["용기 끝이 눈에 닿지 않게 해요."]


def test_eye_allowance_not_extended_to_other_routes(monkeypatch):
    """눈 경로가 아닌 바르는 약에는 '닿지 않게'를 근거 없이 남기지 않는다."""
    tip = "얼굴에 닿지 않게 하고, 넣은 뒤 세게 눌러 주세요."
    assert _run(monkeypatch, [tip], "환부에 바른다.", form="연고", route="외용", name="테스트연고") == []


def test_clause_split_still_drops_unbacked_clauses(monkeypatch):
    tip = "사용 전 잘 흔들어 먹이고, 물에 녹여 먹여도 돼요."
    assert _run(monkeypatch, [tip], "이 약은 실온 보관한다.", form="현탁액") == []


# 커밋 전 확인 (#203): 허가 원문 전체에서 근거를 찾으면서 다른 뜻 낱말로 '물에 녹여' 등이 통과하던 것
@pytest.mark.parametrize(
    ("tip", "permit"),
    [
        ("물에 녹여 먹여 주세요.", "1) 이 약은 정해진 용량을 사용해야 한다."),  # '사용해야'의 '용해'
        ("물에 녹여 먹여 주세요.", "1) 스티븐스-존슨 증후군, 독성 표피 괴사 용해(TEN)가 보고되었다."),  # 병 이름
        ("귓바퀴를 뒤로 당겨 주세요.", "1) 상당기간 투여하는 경우 정기적으로 검사한다."),  # '상당기간'의 '당기'
        ("넣은 뒤 눈 안쪽 구석을 눌러 주세요.", "1) 전신의 압박감이 나타날 수 있다."),  # 증상
        (
            "고개를 옆으로 기울여 넣어 주세요.",
            "1) 다른 치료로 전환할 수 있도록 모든 노력을 기울여야 한다.",
        ),  # 관용 표현
        ("물에 녹여 먹여 주세요.", "씹거나 녹이거나 부수면 치명적일 수 있다."),  # 녹이면 해롭다는 경고
        ("물에 녹여 먹여 주세요.", "이 약을 홍차와 섞으면 침전이 생길 수 있다."),
    ],
)
def test_other_meaning_words_are_not_evidence(monkeypatch, tip, permit):
    assert _run(monkeypatch, [tip], permit, form="정제", name="테스트정") == []


@pytest.mark.parametrize(
    ("tip", "permit", "form"),
    [
        ("물에 녹여 먹여 주세요.", "3) 삼킴곤란이 있는 환자에게는 적당량의 물에 용해하여 복용시킨다.", "정제"),
        ("넣은 뒤 눈 안쪽 구석을 눌러 주세요.", "점안 후 1~5분간 누낭부를 압박시킨 후 눈을 뜬다.", "점안액"),
        ("물에 녹이지 말고 그대로 먹여 주세요.", "씹거나 녹이거나 부수면 치명적일 수 있다.", "정제"),
    ],
)
def test_real_use_of_words_is_still_evidence(monkeypatch, tip, permit, form):
    route = "외용" if form == "점안액" else "내복"
    assert _run(monkeypatch, [tip], permit, form=form, route=route, name=f"테스트{form}") == [tip]


def test_side_effect_section_is_not_tip_evidence(monkeypatch):
    """이상반응 칸은 먹이는 방법의 근거가 아니다. 같은 문장이 사용 칸에 있으면 근거다."""
    tip = ["물에 녹여 먹여 주세요."]
    guide = {
        "medications": [{"medication_id": 1, "dosage_form": "정제", "how_to_give": ["식후 30분에 먹여 주세요.", *tip]}]
    }
    meds = [{"medication_id": 1, "name": "테스트정", "dosage_form": "정제", "route": "내복", "usage": "식후 30분"}]
    for key, kept in (("side_effects", []), ("general", tip)):
        monkeypatch.setattr(
            tn, "permit_sections", lambda med, *a, _k=key, **k: {"_seq": "1", _k: "물에 용해하여 복용한다."}
        )
        out = service.drop_unsupported_form_tips(copy.deepcopy(guide), meds, {1: "보관: 실온."})
        assert out["medications"][0]["how_to_give"][1:] == kept


@pytest.mark.parametrize(
    ("tip", "kept"),
    [
        ("사용 전 잘 흔들어 주세요.", True),
        ("사용 후에는 흔들지 마세요.", True),
        ("사용 후 흔들어 주세요.", False),  # 원문은 사용 후에는 흔들지 말라
        ("사용 전에는 흔들지 마세요.", False),  # 원문은 사용 전에는 흔들라
        ("흔들지 마세요.", False),  # 조건을 잃은 부정
    ],
)
def test_same_action_both_ways_keeps_each_condition(monkeypatch, tip, kept):
    """한 문장이 같은 행동을 하라고도 하지 말라고도 하면, 때가 맞는 같은 쪽 마디만 근거다."""
    permit = "사용 전에는 잘 흔들고, 사용 후에는 흔들지 않는다."
    assert _run(monkeypatch, [tip], permit, form="현탁액", name="테스트현탁액") == ([tip] if kept else [])


def test_storage_sentence_misfiled_in_side_effects_still_counts(monkeypatch):
    tip = ["어린이 손이 닿지 않는 곳에 두세요."]
    guide = {
        "medications": [{"medication_id": 1, "dosage_form": "정제", "how_to_give": ["식후 30분에 먹여 주세요.", *tip]}]
    }
    meds = [{"medication_id": 1, "name": "테스트정", "dosage_form": "정제", "route": "내복", "usage": "식후 30분"}]
    side = "어지러움이 나타날 수 있다. 보관 및 취급상의 주의사항 1) 소아의 손이 닿지 않는 곳에 보관한다."
    monkeypatch.setattr(tn, "permit_sections", lambda med, *a, **k: {"_seq": "1", "side_effects": side})
    out = service.drop_unsupported_form_tips(guide, meds, {1: "효능: 기침"})
    assert out["medications"][0]["how_to_give"][1:] == tip


@pytest.mark.parametrize(
    "permit",
    [
        "4) 혀 밑에 용해시켜 구강 점막으로 흡수되어 빠른 효과를 나타내므로 내복으로는 효과가 없다.",  # 설하정: 녹이는 곳이 혀 밑
        "물 없이 혀 위에서 녹여 복용한다.",
        "1) 표선의 2/3가량까지 물을 부어 잘 섞은 다음, 표선까지 물을 채우고 충분히 흔들어 사용한다.",  # 건조시럽 조제
        "일단 용해시에는 실온에서 5일 안에 사용한다.",
        "이 약 22 g은 물 24 mL에 용해시킨 후 사용하며, 일단 현탁한 용액은 실온에서 14일간 유효하다.",
    ],
)
def test_dissolve_tip_needs_same_place_and_dosing_time(monkeypatch, permit):
    """'물에 녹여 먹여 주세요'는 녹이는 곳(혀 밑)이나 때(처음 조제할 때)가 다른 문장을 근거로 삼지 않는다."""
    assert _run(monkeypatch, ["물에 녹여 먹여 주세요."], permit, form="정제", name="테스트정") == []


def test_dissolve_tip_kept_when_permit_says_dissolve_to_take(monkeypatch):
    tip = ["물에 녹여 먹여 주세요."]
    permit = "3) 삼킴곤란이 있는 환자에게는 적당량의 물 또는 다른 적절한 용액에 용해하여 복용시킨다."
    assert _run(monkeypatch, tip, permit, form="정제", name="테스트정") == tip


def test_preparation_tip_can_use_preparation_sentence(monkeypatch):
    tip = ["처음 조제할 때 표선까지 물을 채우고 잘 흔들어 주세요."]
    permit = "1) 표선의 2/3가량까지 물을 부어 잘 섞은 다음, 표선까지 물을 채우고 충분히 흔들어 사용한다."
    assert _run(monkeypatch, tip, permit, form="시럽", name="테스트건조시럽") == tip
