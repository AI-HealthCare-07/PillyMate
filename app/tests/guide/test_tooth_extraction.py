"""발치 후 생활 안내 템플릿 (DATA-REF-006_tooth_extraction).

처방전 질병분류기호(충치 K02, 맹출장애 K00, 부정교합 K07 등)로는 이를 뽑았는지 알 수 없어,
보호자가 병명 칸에 '발치'·'이 뽑음'을 적었을 때만 붙인다. 유치 발치(6-7세)와 교정 발치(12-14세)에 같은 관리를 안내한다.
근거: 질병관리청 국가건강정보포털 「발치」(유치 발치 절이 있음), 「사랑니」(발치 후 주의사항).
"""

from urllib.parse import urlparse

import pytest

from app.scripts.fix_guide_sources import OFFICIAL_HOSTS
from app.services.guide import generator, service

TEMPLATE = "DATA-REF-006_tooth_extraction.json"
MEDS = [
    {"medication_id": 1, "name": "부루펜시럽", "dose_per_time": 10, "unit": "mL", "daily_count": None,
     "total_days": 3, "as_needed": True, "usage": "통증 시", "route": "ORAL", "dosage_form": "SYRUP"},
]  # fmt: skip


def _fail(_s: str, _u: str) -> str:
    raise ValueError("LLM 없이 기본 가이드")


def _guide(birth: str, diagnosis: str = "유치 발치", code: str = "K02") -> dict:
    rx = {"prescription_id": 1, "prescription_date": "2026-12-12", "diagnosis_user_input": diagnosis,
          "diagnosis_extracted": code}  # fmt: skip
    return service.generate_guide({"birth_date": birth}, rx, MEDS, references={}, call_llm=_fail)


def _items(tpl: dict) -> list[dict]:
    out = [i for s in tpl["sections"] for i in s["items"]]
    return out + [w for ws in tpl["extra_warning_signs"].values() for w in ws]


@pytest.mark.parametrize(
    ("diagnosis", "expected"),
    [
        ("유치 발치", ["tooth_extraction"]),
        ("교정 때문에 이 뽑음", ["tooth_extraction"]),
        ("젖니 뽑았어요", ["tooth_extraction"]),
        ("이 뺐어요", ["tooth_extraction"]),
        ("앞니 뽑았어요", ["tooth_extraction"]),
        ("어금니 뽑음", ["tooth_extraction"]),
        ("사랑니 뽑음", ["tooth_extraction"]),
        ("이빨 뽑았어요", ["tooth_extraction"]),
        ("충치 뽑음", ["dental_care", "tooth_extraction"]),  # 겹치면 decide_group에서 발치 후가 이긴다 (overrides)
        ("젖니 뺌", ["tooth_extraction"]),
        ("치아 발거", ["tooth_extraction"]),
        ("충치", ["dental_care"]),  # 충치 치료만으로는 이를 뽑았는지 모른다 (K02처럼 치과 치료 후 + 발치 질문)
        ("이 빠졌어요", []),  # 저절로 빠진 것은 발치가 아니다
        ("이 빼야 한대요", []),  # 아직 뽑지 않았다
        ("이 뽑아야 한대요", []),
        ("발치 예정", []),
        ("다음 주 발치 예정이에요", []),
        # '예정'만 있으면 이미 뽑은 경우도 빠졌다 (#165 리뷰)
        ("발치했어요. 다음 주 실밥 풀 예정", ["tooth_extraction"]),
        ("사랑니 발치 (반대쪽은 다음 달 예정)", ["tooth_extraction"]),
    ],
)
def test_diagnosis_words_pick_tooth_extraction(diagnosis: str, expected: list[str]):
    assert service.disease_groups_of(diagnosis) == expected


def test_prescription_code_alone_does_not_pick_extraction():
    """기호(K02 충치)만으로는 발치 템플릿을 붙이지 않는다."""
    assert service.disease_groups_for({"diagnosis_user_input": "", "diagnosis_extracted": "K02"}) != [
        "tooth_extraction"
    ]


# 원문을 넓혀 쓰거나 칸 배치를 우리가 정한 문장. 사람이 검수 시트로 확인하면 false로 바꾼다
WIDENED = {
    "extract.bleeding_er",  # 원문은 '응급 상황'. 응급실 칸 배치는 우리가 정함
    # 「발치」에 없고 「사랑니」(만 18세 전후 사랑니 발치)에만 있는 것: 아이 발치에 맞는지 임상 판단 필요
    "extract.no_spit",
    "extract.other_side",
    "extract.pillow",
    "extract.pain_despite_medicine",
    "extract.infection",
}


def test_every_item_has_official_source_and_is_checked():
    tpl = generator.load(TEMPLATE)
    focus = generator.load("DATA-REF-006_focus.json")
    items = _items(tpl) + focus["groups"]["tooth_extraction"]
    for it in items:
        src = tpl["sources"].get(it["source"]) or focus["sources"][it["source"]]
        assert urlparse(src["url"]).hostname in OFFICIAL_HOSTS, it["id"]
        assert it["source_check"] in ("verified", "revised"), it["id"]
        assert it["needs_review"] is (it["id"] in WIDENED), it["id"]
        if it["needs_review"]:
            assert it.get("basis"), it["id"]  # 왜 넓혀 썼는지 원문과 함께 적어 둔다
        assert not it.get("disabled"), it["id"]
    assert all(w.get("basis") for ws in tpl["extra_warning_signs"].values() for w in ws)
    # 응급실 칸은 '피가 멈추지 않는데 치과에 연락이 닿지 않을 때' 하나만
    assert [w["id"] for w in tpl["extra_warning_signs"]["go_to_er"]] == ["extract.bleeding_er"]


def test_no_drinking_smoking_or_medicine_talk():
    """원문의 '술과 담배는 1주일 이상 삼가십시오'·'음주와 흡연은 언제부터'는 미성년자 보호자 안내라 넣지 않는다.
    진통제 미리 먹이기 같은 약 이야기도 넣지 않는다 (약 안내는 DATA-REF-007)."""
    tpl = generator.load(TEMPLATE)
    texts = [i["text"] for i in _items(tpl)]
    texts += [
        t
        for f in generator.load("DATA-REF-006_focus.json")["groups"]["tooth_extraction"]
        for t in [f["why"], *f["actions"], f["check"]]
    ]
    for word in ("술", "담배", "음주", "흡연", "진통제", "복용"):
        assert not any(word in t for t in texts), word


@pytest.mark.parametrize("birth", ["2019-06-01", "2013-06-01"])  # 만 7세 유치 발치, 만 13세 교정 발치
def test_guide_uses_extraction_template(birth: str):
    guide = _guide(birth, "교정 발치" if birth.startswith("2013") else "유치 발치")
    assert guide["home_care"]["template_id"] == "DATA-REF-006/tooth_extraction@0.1"
    assert guide["disease_group"] == "tooth_extraction"
    home = " ".join(i["text"] for s in guide["home_care"]["sections"] for i in s["items"])
    assert "거즈" in home and "빨대" in home
    assert any(f["id"].startswith("extract.focus.") for f in guide["focus_points"])
    tpl = generator.load(TEMPLATE)
    dry_socket = next(w["text"] for w in tpl["extra_warning_signs"]["see_doctor"] if w["id"] == "extract.dry_socket")
    assert dry_socket in guide["warning_signs"]["see_doctor"]


def test_painkiller_prescription_still_gets_medicine_tips():
    """발치 후 진통제(아플 때 먹는 이부프로펜)는 약 안내가 따로 나간다. 생활 안내 템플릿은 약 이야기를 하지 않는다."""
    tips = {t["template_item_id"] for t in _guide("2019-06-01")["with_this_medicine"]}
    assert "ibu.interval" in tips


def test_bleeding_again_tells_how_to_bite_gauze_and_when_to_go_to_er():
    """피가 다시 나면 받아 온 거즈로 꽉 물어 누르기 (「발치」 합병증 출혈 원문), 그래도 많이 나고 치과에 연락이 안 되면 응급실.
    다시 물 때의 시간은 원문에 없어 적지 않는다 (약 30분은 「사랑니」의 발치 직후 첫 거즈 시간)."""
    guide = _guide("2019-06-01")
    home = " ".join(i["text"] for s in guide["home_care"]["sections"] for i in s["items"])
    assert "받아 온 거즈" in home and "꽉 물어 눌러" in home
    assert "약 30분" not in home
    assert any("치과에 연락이 닿지 않을 때" in w for w in guide["warning_signs"]["go_to_er"])


def test_extraction_document_comes_before_wisdom_tooth_document():
    """「발치」(유치 발치 절 있음)에 있는 내용은 「발치」를 근거로. 「사랑니」만 근거인 문장은 모두 검수 필요."""
    tpl = generator.load(TEMPLATE)
    for it in _items(tpl):
        if it["source"] == "KDCA_WISDOM_TOOTH":
            assert it["needs_review"] is True, it["id"]
    by_id = {i["id"]: i for i in _items(tpl)}
    for i in ("extract.course.pain", "extract.brush", "extract.swelling_worse", "extract.jaw"):
        assert by_id[i]["source"] == "KDCA_EXTRACTION", i
