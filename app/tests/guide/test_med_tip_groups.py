"""함께 챙길 것(medTips)을 약 계열·제형별로 묶는 테스트 (웹 검증 A7). DB·LLM 없이 돈다.

문장 내용은 바꾸지 않고, 어느 약 이야기인지만 붙는지 본다.
"""

from app.services.guide.generator import CLASS_KO, load
from app.services.guide.service import generate_guide
from app.services.guide.view import build_med_tip_groups, build_med_tips, short_name, to_view
from app.tests.guide.test_guide_view import CHILD, MEDS, PRESCRIPTION, no_llm


def _guide() -> dict:
    return generate_guide(CHILD, PRESCRIPTION, MEDS, call_llm=no_llm)


def test_groups_keep_same_sentences_as_med_tips():
    """묶어도 문장이 빠지거나 바뀌지 않는다(순서만 묶음별)."""
    v = to_view(_guide())
    flat = [t for g in v["medTipGroups"] for t in g["items"]]
    assert sorted(flat) == sorted(v["medTips"])
    assert len(flat) == len(set(flat))


def test_antibiotic_tip_names_the_antibiotic_only():
    """'끝까지 먹이세요'는 항생제 묶음에 있고, 그 약 이름(세파클러)만 붙는다. 필요시 해열제(세토펜)는 붙지 않는다."""
    groups = to_view(_guide())["medTipGroups"]
    abx = next(g for g in groups if g["label"] == "항생제")
    assert any("끝까지" in t for t in abx["items"])
    assert abx["medicines"] == ["세파클러건조시럽"]
    others = [t for g in groups if g["label"] != "항생제" for t in g["items"]]
    assert not any("끝까지" in t for t in others)


def test_liquid_and_common_groups_come_last():
    groups = to_view(_guide())["medTipGroups"]
    labels = [g["label"] for g in groups]
    assert labels.index("시럽·물약") < labels.index("모든 약")
    assert labels[-1] == "모든 약"
    common = groups[-1]
    assert common["medicines"] == []  # 모든 약 공통 팁에는 약 이름을 붙이지 않는다
    liquid = next(g for g in groups if g["label"] == "시럽·물약")
    assert set(liquid["medicines"]) == {"세파클러건조시럽", "지르텍시럽", "세토펜현탁액"}


def test_antihistamine_tip_names_the_drug():
    """'졸리거나 어지러울 수 있어요'에 어느 약인지(지르텍) 붙는다."""
    ah = next(g for g in to_view(_guide())["medTipGroups"] if g["label"] == "항히스타민제")
    assert ah["medicines"] == ["지르텍시럽"]


def test_old_guide_without_medicine_names_still_groups():
    """약 이름을 저장하기 전에 만든 가이드도 템플릿 id로 묶음 이름은 붙고, 약 이름은 비어 있다."""
    old = {
        "with_this_medicine": [
            {
                "template_item_id": "abx.finish",
                "text": "증상이 나아 보여도 처방받은 기간 동안 정해진 양을 끝까지 먹이세요.",
            },
            {
                "template_item_id": "ibu.same_family",
                "text": "이부프로펜과 덱시부프로펜은 이름은 달라도 같은 계열 해열제예요. 둘을 번갈아 먹이지 마세요.",
            },
            {"template_item_id": "common.storage", "text": "아이 손이 닿지 않는 곳에 두세요."},
            {"template_item_id": "om.course.abx", "text": "질환 템플릿의 약 문장"},
        ]
    }
    groups = build_med_tip_groups(old)
    assert [(g["label"], g["medicines"]) for g in groups] == [
        ("항생제", []),
        ("해열제", []),
        ("모든 약", []),
        (None, []),  # 템플릿에 없는 id는 묶음 이름 없이 맨 뒤
    ]
    assert [t for g in groups for t in g["items"]] != []
    assert sorted(t for g in groups for t in g["items"]) == sorted(build_med_tips(old))


def test_same_sentence_from_two_classes_lists_both_medicines():
    """이부프로펜·덱시부프로펜 '같은 종류' 문장은 한 번만, 해당 약 이름은 둘 다."""
    meds = [
        {
            **MEDS[2],
            "medication_id": 11,
            "name": "어린이부루펜시럽(이부프로펜)",
            "usage": "열날 때",
            "max_daily_count": 4,
        },
        {
            **MEDS[2],
            "medication_id": 12,
            "name": "맥시부펜시럽(덱시부프로펜)",
            "usage": "열날 때",
            "max_daily_count": 4,
        },
    ]
    guide = generate_guide(CHILD, PRESCRIPTION, meds, call_llm=no_llm)
    same = [t for t in guide["with_this_medicine"] if "같은 종류" in t["text"]]
    assert len(same) == 1
    assert len(same[0].get("medicines") or []) == 2


def test_two_antipyretics_do_not_share_a_header():
    """세토펜(아세트아미노펜)+부루펜(이부프로펜): 이부프로펜 문장이 세토펜 이름 아래 보이지 않는다."""
    meds = [
        {**MEDS[2], "medication_id": 21, "name": "세토펜현탁액", "usage": "열날 때"},
        {**MEDS[2], "medication_id": 22, "name": "부루펜시럽", "usage": "열날 때"},
    ]
    groups = to_view(generate_guide(CHILD, PRESCRIPTION, meds, call_llm=no_llm))["medTipGroups"]
    fever = [g for g in groups if g["label"] == "해열제"]
    both = ("세토펜현탁액", "부루펜시럽")  # 번갈아 먹이기 안내처럼 두 약에 모두 해당하는 문장만 모인다
    assert {tuple(g["medicines"]) for g in fever} == {("세토펜현탁액",), ("부루펜시럽",), both}
    assert all("해열제" in t for g in fever if tuple(g["medicines"]) == both for t in g["items"])
    for g in fever:
        if g["medicines"] == ["세토펜현탁액"]:
            assert not any("이부프로펜" in t for t in g["items"])


def test_retired_switch_tip_in_a_saved_guide_stays_with_fever_medicine():
    """템플릿에서 뺀 '다른 계열로 바꾸려면' 팁이 저장된 가이드에 있어도 '모든 약' 아래로 밀리지 않는다."""
    old = {
        "with_this_medicine": [
            {"template_item_id": "ibu.switch", "text": "저장된 옛 문장", "medicines": ["부루펜시럽"]}
        ]
    }
    assert build_med_tip_groups(old) == [{"label": "해열제", "medicines": ["부루펜시럽"], "items": ["저장된 옛 문장"]}]


def test_daily_max_tip_names_only_the_as_needed_drug():
    """타이레놀(하루 3번)+세토펜(열날 때): '하루 5회' 문장에는 세토펜만 붙는다. 타이레놀도 5번까지로 읽히지 않게 (#222 리뷰)."""
    meds = [
        {
            **MEDS[2],
            "medication_id": 31,
            "name": "타이레놀현탁액",
            "as_needed": False,
            "daily_count": 3,
            "max_daily_count": None,
            "usage": "1일 3회 식후 30분",
        },
        # 처방에 최대 횟수가 적혀 있으면 rx_tips가 '하루 5회' 문장을 숨기므로, 리뷰 예시처럼 '열날 때'만 적힌 처방
        {**MEDS[2], "medication_id": 32, "max_daily_count": None, "usage": "열날 때"},
    ]
    guide = generate_guide(CHILD, PRESCRIPTION, meds, call_llm=no_llm)
    daily_max = next(t for t in guide["with_this_medicine"] if t["template_item_id"] == "apap.interval")
    assert daily_max["medicines"] == ["세토펜현탁액(아세트아미노펜)"]
    groups = to_view(guide)["medTipGroups"]
    regular = [g for g in groups if "타이레놀현탁액" in g["medicines"]]
    assert regular and not any("하루 5회" in t for g in regular for t in g["items"])


def test_every_header_names_only_the_drugs_of_its_sentences():
    """묶음 머리의 약 이름 = 그 묶음 모든 문장의 해당 약 (생성 값과 같다)."""
    guide = _guide()
    by_text = {t["text"]: set(t.get("medicines") or []) for t in guide["with_this_medicine"]}
    for g in to_view(guide)["medTipGroups"]:
        for text in g["items"]:
            assert {short_name(n) for n in by_text[text]} == set(g["medicines"])


def test_every_tip_class_has_a_group_label():
    """DATA-REF-007에 새 약 계열을 더하면 CLASS_KO에도 이름이 있어야 한다.

    없으면 그 계열 팁이 '그 밖에 챙길 것'으로 '모든 약' 아래에 묶인다(#223 철분제에서 확인)."""
    classes = set(load("DATA-REF-007_med_tips.json")["classes"]) - {"common"}
    assert classes <= set(CLASS_KO), sorted(classes - set(CLASS_KO))
