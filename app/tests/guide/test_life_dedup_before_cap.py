"""생활 안내: 위험 신호와 같은 문장을 8개로 자르기 전에 뺀다 (2026-12-22). DB·LLM 없이 돈다.

예전에는 8개로 자른 뒤 위험 신호와 같은 문장을 빼서, 뺀 만큼 칸이 비고 9번째 이후 문장이 들어오지 못했다
(중이염 템플릿 가이드: 생활 안내 7 → 6개). 문장 내용·순서와 8개 상한은 그대로다.
"""

from app.services.guide.view import MAX_LIFE, VIEW_SCHEMA_VERSION, build_danger, build_life, to_view
from app.services.prescriptions import current_view

DANGER_ER = "잘 깨지 않거나 축 늘어질 때"
DANGER_DOCTOR = "열이 5일 넘게 이어질 때"


def _guide(n_items: int) -> dict:
    """위험 신호와 같은 문장 2개를 맨 앞에 두고, 그 뒤에 서로 다른 생활 안내 n_items개."""
    items = [
        {"template_item_id": "t.dup1", "text": "잘 깨지 않거나 축 늘어지는지 살펴보세요."},
        {"template_item_id": "t.dup2", "text": "열이 5일 넘게 이어질 때는 진료를 받으세요."},
    ]
    topics = ["물", "잠", "옷", "방 온도", "손 씻기", "음식", "목욕", "외출", "장난감", "이불", "창문", "신발"]
    items += [
        {"template_item_id": f"t.{i}", "text": f"{topics[i]} 관리 {i}번째 안내를 지켜 주세요."} for i in range(n_items)
    ]
    return {
        "status": "ok",
        "diagnosis_label": "중이염",
        "home_care": {"sections": [{"key": "home", "items": items}]},
        "focus_points": [],
        "warning_signs": {"go_to_er": [DANGER_ER], "see_doctor": [DANGER_DOCTOR]},
        "medications": [],
    }


def test_danger_duplicates_are_removed_before_the_cap():
    guide = _guide(10)
    life = to_view(guide)["life"]

    assert len(life) == MAX_LIFE  # 예전: 앞 8개 중 2개를 빼서 6개
    assert not any("축 늘어지" in t or "5일 넘게" in t for t in life)
    expected = [i["text"] for i in guide["home_care"]["sections"][0]["items"][2:10]]
    assert life == expected  # 원래 순서 그대로, 9·10번째 문장이 빈 칸을 채운다


def test_cap_and_contents_stay_the_same_when_nothing_overflows():
    guide = _guide(3)
    life = to_view(guide)["life"]

    assert life == [i["text"] for i in guide["home_care"]["sections"][0]["items"][2:]]
    assert build_life(guide) == life  # 화면과 build_life가 같은 목록을 쓴다


def test_danger_card_is_unchanged():
    guide = _guide(10)
    view = to_view(guide)

    assert view["danger"] == build_danger(guide)
    joined = " ".join(view["danger"])
    assert DANGER_ER in joined and DANGER_DOCTOR in joined


def test_stored_fe9_guide_is_rebuilt_with_the_new_order():
    """fe-9로 저장된 가이드는 조회할 때 원본(detail)으로 다시 만들어 빈 칸이 채워진다 (LLM·DB 없이)."""
    guide = _guide(10)
    old = to_view(guide) | {"schema_version": "fe-9", "life": ["예전에 잘려 남은 6개"]}

    view = current_view(old)

    assert view["schema_version"] == VIEW_SCHEMA_VERSION == "fe-13"
    assert len(view["life"]) == MAX_LIFE
