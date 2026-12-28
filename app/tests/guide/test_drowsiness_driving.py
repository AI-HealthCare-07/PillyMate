"""졸음 안내는 주의 칸에만, '운전'은 쓰지 않기 — 코드 후처리 (service.fix_drowsiness_and_driving).

RAG 전후 평가(2026-12-03)에서 약 문서의 '졸릴 수 있어요'를 LLM이 먹이는 법 칸에 옮기고
'운전은 하지 않아요'를 덧붙여 P5가 2→24, P1이 2→10(135개 중)으로 늘었다. 예시 문장은 그 평가 결과에서 가져왔다.
"""

from typing import Any

from app.services.guide.service import DIZZY_SENTENCE, DROWSY_SENTENCE, _without_driving, fix_drowsiness_and_driving


def _guide(how: list[str], cautions: list[str] | None = None, **extra: Any) -> dict[str, Any]:
    card = {"medication_id": 1, "how_to_give": how, "cautions": cautions or [], "common_side_effects": ["졸림"]}
    return {"summary": extra.get("summary", "오늘 처방 약이에요."), "medications": [card],
            "home_care": {"sections": [{"items": [{"text": "잘 쉬어요.", "personal_note": extra.get("note")}]}]}}  # fmt: skip


def _card(guide: dict[str, Any]) -> dict[str, Any]:
    return guide["medications"][0]


def test_drowsy_driving_sentence_becomes_drowsy_caution() -> None:
    """rx089 알세진정: '졸릴 수 있으니 약을 먹은 뒤 운전은 하지 않아요.' → 운전은 빼고 졸음 안내는 주의 칸으로."""
    g = fix_drowsiness_and_driving(
        _guide(["매일 자기 전에 1정을 먹어요.", "졸릴 수 있으니 약을 먹은 뒤 운전은 하지 않아요."])
    )
    assert _card(g)["how_to_give"] == ["매일 자기 전에 1정을 먹어요."]
    assert _card(g)["cautions"] == [DROWSY_SENTENCE]


def test_drowsy_sentence_moves_to_cautions_as_is() -> None:
    """rx001 레브로콜정: 운전이 없는 졸음 문장은 글 그대로 주의 칸으로 옮긴다."""
    how = ["하루 3번, 6시간 이상 간격으로 1정씩 먹어요.", "졸릴 수 있으니 졸음이 생기면 무리하지 않도록 해요."]
    g = fix_drowsiness_and_driving(_guide(how, ["어지러우면 쉬어요."]))
    assert _card(g)["how_to_give"] == how[:1]
    assert _card(g)["cautions"] == ["어지러우면 쉬어요.", how[1]]


def test_existing_drowsy_caution_is_not_duplicated() -> None:
    g = fix_drowsiness_and_driving(_guide(["자기 전에 먹어요.", "졸릴 수 있어요."], ["졸릴 수 있어요."]))
    assert _card(g)["how_to_give"] == ["자기 전에 먹어요."]
    assert _card(g)["cautions"] == ["졸릴 수 있어요."]


def test_full_cautions_keep_four_items() -> None:
    cautions = ["주의 1이에요.", "주의 2예요.", "주의 3이에요.", "주의 4예요."]
    g = fix_drowsiness_and_driving(_guide(["자기 전에 먹어요.", "졸릴 수 있어요."], cautions))
    assert _card(g)["cautions"] == [*cautions[:3], "주의 4예요. 졸릴 수 있어요."]


def test_how_to_give_never_becomes_empty() -> None:
    g = fix_drowsiness_and_driving(_guide(["졸릴 수 있으니 자기 전에 먹어요."]))
    assert _card(g)["how_to_give"] == ["졸릴 수 있으니 자기 전에 먹어요."]


def test_driving_removed_from_other_fields() -> None:
    """운전 문장은 주의·요약·생활 안내 메모에서도 뺀다. 다른 문장은 그대로 둔다."""
    g = fix_drowsiness_and_driving(
        _guide(
            ["자기 전에 먹어요."],
            ["자전거나 운전은 피해요.", "어지러우면 쉬어요."],
            summary="오늘 약은 3종이에요. 졸릴 수 있으니 운전하지 마세요.",
            note="운전은 하지 않아요.",
        )
    )
    assert _card(g)["cautions"] == ["어지러우면 쉬어요."]
    assert g["summary"] == f"오늘 약은 3종이에요. {DROWSY_SENTENCE}"
    assert g["home_care"]["sections"][0]["items"][0]["personal_note"] is None


def test_guide_without_drowsiness_or_driving_is_unchanged() -> None:
    before = _guide(["하루 3번 먹어요."], ["어지러우면 쉬어요."])
    after = fix_drowsiness_and_driving(_guide(["하루 3번 먹어요."], ["어지러우면 쉬어요."]))
    assert after == before


def test_dizzy_driving_sentence_keeps_dizzy_notice() -> None:
    """PR #91 리뷰: 어지러움 안내는 운전 문장과 함께 사라지지 않는다."""
    assert _without_driving("어지러울 수 있으니 운전이나 기계 조작은 피하세요.") == DIZZY_SENTENCE
    assert _without_driving("졸리거나 어지러울 수 있으니 운전은 하지 않아요.") == f"{DROWSY_SENTENCE} {DIZZY_SENTENCE}"


def test_fainting_is_not_drowsiness() -> None:
    """PR #91 리뷰: '졸도'는 졸음이 아니라서 먹이는 법 칸에서 옮기지 않는다."""
    how = ["하루 3번 먹어요.", "경련이나 졸도하면 바로 병원에 가요."]
    g = fix_drowsiness_and_driving(_guide(how))
    assert _card(g)["how_to_give"] == how
    assert _card(g)["cautions"] == []


def test_full_cautions_preserve_important_warning_and_all_distinct_drowsy_items() -> None:
    cautions = ["첫 칸 고정이에요.", "주의 2예요.", "주의 3이에요.", "발진이 생기면 멈추고 진료받아요."]
    how = ["처방에 따라 먹여요.", "졸릴 수 있어요.", "졸려 하는지 지켜봐 주세요.", "졸릴 수 있어요."]
    g = fix_drowsiness_and_driving(_guide(how, cautions))
    assert _card(g)["how_to_give"] == how[:1]
    assert _card(g)["cautions"] == [*cautions[:3], " ".join([cautions[3], *how[1:3]])]


def test_distinct_drowsy_warning_is_not_discarded_when_drowsiness_is_already_mentioned() -> None:
    caution = "졸릴 수 있어요."
    distinct = "졸려 하는지 지켜봐 주세요."
    g = fix_drowsiness_and_driving(_guide(["처방에 따라 먹여요.", distinct], [caution]))
    assert _card(g)["cautions"] == [caution, distinct]


def test_overflow_keeps_stop_notice_ahead_of_general_cautions() -> None:
    from app.services.guide.final_guards import caution_order

    first = "첫 칸 고정이에요."
    stop = "발진이 생기면 멈추고 진료받아요."
    drowsy = "졸릴 수 있어요."
    g = fix_drowsiness_and_driving(
        _guide(["처방에 따라 먹여요.", drowsy], [first, "주의 2예요.", "주의 3이에요.", stop])
    )
    caution_order(g)
    assert _card(g)["cautions"] == [first, f"{stop} {drowsy}", "주의 2예요.", "주의 3이에요."]


def test_plain_drowsy_sentence_is_not_repeated_after_explicit_drowsy_notice():
    caution = "졸릴 수 있으니 지켜봐 주세요."
    g = fix_drowsiness_and_driving(_guide(["처방에 따라 먹여요.", DROWSY_SENTENCE], [caution]))
    assert _card(g)["cautions"] == [caution]


def test_distinct_stop_notice_is_kept_even_with_equivalent_drowsy_notice():
    caution = "졸릴 수 있으니 지켜봐 주세요."
    combined = f"{DROWSY_SENTENCE} 깨우기 어려우면 진료받아요."
    g = fix_drowsiness_and_driving(_guide(["처방에 따라 먹여요.", combined], [caution]))
    assert _card(g)["cautions"] == [caution, combined]


def test_conditional_or_negated_drowsy_caution_does_not_remove_plain_notice():
    for caution in ("밤에만 졸릴 수 있어요.", "졸리지 않을 수도 있어요."):
        g = fix_drowsiness_and_driving(_guide(["처방에 따라 먹여요.", DROWSY_SENTENCE], [caution]))
        assert _card(g)["cautions"] == [caution, DROWSY_SENTENCE]
