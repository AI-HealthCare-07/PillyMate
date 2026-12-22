"""수족구병 생활 안내 템플릿 (DATA-REF-006_hfmd).

전에는 템플릿이 없어 '기타'로 처리되고, 질병관리청 포털 원문 후보에서 생활 안내를 골랐다.
근거: 질병관리청 국가건강정보포털 「수족구병(손발입병)」, 질병관리청 보도참고자료(2026.8.3.)
「수족구병 유행 지속, 아프면 어린이집·유치원 등원하지 마세요!」.
"""

from urllib.parse import urlparse

import pytest

from app.scripts.fix_guide_sources import OFFICIAL_HOSTS
from app.services.guide import generator, service

TEMPLATE = "DATA-REF-006_hfmd.json"
MEDS = [
    {"medication_id": 1, "name": "타이레놀현탁액", "dose_per_time": 5, "unit": "mL", "daily_count": 3,
     "total_days": 3, "route": "ORAL", "dosage_form": "SYRUP", "usage": "식후 30분"},
]  # fmt: skip


def _fail(_s: str, _u: str) -> str:
    raise ValueError("LLM 없이 기본 가이드")


def _guide(birth: str, diagnosis: str = "수족구병") -> dict:
    rx = {"prescription_id": 1, "prescription_date": "2026-12-11", "diagnosis_user_input": diagnosis,
          "diagnosis_extracted": "B084"}  # fmt: skip
    return service.generate_guide({"birth_date": birth}, rx, MEDS, references={}, call_llm=_fail)


def test_diagnosis_words_pick_hfmd_group():
    assert service.disease_groups_of("수족구병") == ["hfmd"]
    assert service.disease_groups_of("손발입병") == ["hfmd"]
    assert service.disease_groups_of("감기, 수족구") == ["cold_bronchitis", "hfmd"]


def test_every_item_has_official_source_and_is_checked():
    tpl = generator.load(TEMPLATE)
    items = [i for s in tpl["sections"] for i in s["items"]]
    items += [w for ws in tpl["extra_warning_signs"].values() for w in ws]
    tpl_er = {w["id"] for w in tpl["extra_warning_signs"]["go_to_er"]}
    focus = generator.load("DATA-REF-006_focus.json")
    items += focus["groups"]["hfmd"]
    for it in items:
        src = tpl["sources"].get(it["source"]) or focus["sources"][it["source"]]
        assert urlparse(src["url"]).hostname in OFFICIAL_HOSTS, it["id"]
        assert it["source_check"] in ("verified", "revised"), it["id"]
        # false = 문장 내용과 권고가 원문에 있음. 응급실 칸 배치를 우리가 정한 위험 신호만 true이고, 근거를 적어 둔다
        if it["id"] in tpl_er:
            assert it["needs_review"] is True and it.get("basis"), it["id"]
        else:
            assert it["needs_review"] is False, it["id"]
        assert not it.get("disabled"), it["id"]
    text = " ".join(i.get("text", "") for i in items)
    assert "아스피린" not in text  # 약 이야기는 생활 안내에 넣지 않는다 (약 안내는 DATA-REF-007)


@pytest.mark.parametrize(
    ("birth", "expect", "not_expect"),
    [
        ("2023-06-01", "어린이집·유치원에 보내지 마세요", "학교에 가지 않는"),  # 3세
        ("2016-01-01", "학교에 가지 않는", "어린이집·유치원에 보내지 마세요"),  # 10세
    ],
)
def test_guide_uses_hfmd_template_and_age_fits_daycare_or_school(birth: str, expect: str, not_expect: str):
    guide = _guide(birth)
    assert guide["home_care"]["template_id"] == "DATA-REF-006/hfmd@0.1"
    assert guide["disease_group"] == "hfmd"
    # 화면(build_life)은 개수를 잘라 보여 주므로, 가이드에 들어간 생활 안내 전체로 본다
    home = " ".join(i["text"] for s in guide["home_care"]["sections"] for i in s["items"])
    assert expect in home
    assert not_expect not in home
    assert any(f["id"].startswith("hfmd.focus.") for f in guide["focus_points"])


def test_warning_signs_follow_portal_summary():
    """포털 요약문: '심한 탈수, 경련, 의식 변화, 호흡 곤란 등이 있으면 즉시 병원 진료가 필요합니다.'

    공통 경련 문장은 '5분 넘게'뿐이라, 수족구병은 시간 조건 없는 경련을 바로 응급실 칸에 더한다.
    """
    tpl = generator.load(TEMPLATE)
    seizure = next(w["text"] for w in tpl["extra_warning_signs"]["go_to_er"] if w["id"] == "hfmd.seizure")
    dehydration = next(w["text"] for w in tpl["extra_warning_signs"]["see_doctor"] if w["id"] == "hfmd.dehydration")
    guide = _guide("2023-06-01")
    assert seizure in guide["warning_signs"]["go_to_er"]
    assert dehydration in guide["warning_signs"]["see_doctor"]
    # 의식 변화·호흡 곤란은 공통 위험 신호가 맡는다
    common = {w["id"]: w["text"] for w in generator.load("DATA-REF-006_common.json")["warning_signs"]["go_to_er"]}
    assert common["er.lethargy"] in guide["warning_signs"]["go_to_er"]
    assert common["er.breathing"] in guide["warning_signs"]["go_to_er"]


def _focus_reason(group: str, item_id: str, symptoms: str) -> str:
    focus_tpl = generator.load("DATA-REF-006_focus.json")
    points = generator.pick_focus_points(group, 43, {}, symptoms, focus_tpl)
    return next(p["reason_for_child"] for p in points if p["id"] == item_id)


@pytest.mark.parametrize(
    ("group", "item_id", "symptoms", "word"),
    [
        ("hfmd", "hfmd.focus.water", "기침, 콧물, 미열", "침"),  # 실제 가이드 눈 확인에서 나온 문장
        ("tooth_extraction", "extract.focus.swelling", "어제부터 피부가 가렵고 뽑은 부위가 아파요", "부기"),
        ("tooth_extraction", "extract.focus.bleeding", "피곤해해요, 피부가 가려워요", "출혈"),
        ("dental_trauma", "trauma.focus.checkup", "노란색 콧물이 나요", "이 색 변화"),
        ("dental_trauma", "trauma.focus.checkup", "초록색 가래, 안색이 안 좋아요", "이 색 변화"),
        # #231 리뷰: 같은 종류로 남아 있던 말
        ("hfmd", "hfmd.focus.water", "어제 아침부터 열이 나요", "침"),
        ("hfmd", "hfmd.focus.water", "침대에서 잠을 못 자요", "침"),
        ("tooth_extraction", "extract.focus.bleeding", "피로해해요", "출혈"),
        ("tooth_extraction", "extract.focus.swelling", "전부 토했어요", "부기"),
        ("tooth_extraction", "extract.focus.swelling", "복부 통증", "부기"),
        ("dental_trauma", "trauma.focus.checkup", "흰색 콧물", "이 색 변화"),
        ("dental_trauma", "trauma.focus.checkup", "갈색 가래", "이 색 변화"),
    ],
)
def test_one_letter_symptom_word_ignores_longer_symptom_words(group: str, item_id: str, symptoms: str, word: str):
    """'기침'의 '침', '어제부터'의 '부', '피곤'의 '피', '노란색 콧물'의 '색'을 증상으로 잡지 않는다."""
    assert f"증상({word})" not in _focus_reason(group, item_id, symptoms)


@pytest.mark.parametrize(
    ("group", "item_id", "symptoms", "word"),
    [
        ("hfmd", "hfmd.focus.water", "침을 흘려요", "침"),
        ("hfmd", "hfmd.focus.water", "기침, 침 흘림", "침"),
        ("tooth_extraction", "extract.focus.swelling", "볼이 부었어요", "부기"),
        ("tooth_extraction", "extract.focus.bleeding", "피가 나요", "출혈"),
        ("dental_trauma", "trauma.focus.checkup", "다친 이 색이 변했어요", "이 색 변화"),
        ("dental_trauma", "trauma.focus.checkup", "노란색 콧물, 앞니 색이 까매졌어요", "이 색 변화"),
        ("hfmd", "hfmd.focus.water", "아침부터 침을 흘려요", "침"),
        ("tooth_extraction", "extract.focus.swelling", "전부 토했고 볼이 부었어요", "부기"),
        ("tooth_extraction", "extract.focus.bleeding", "피로해하고 피가 나요", "출혈"),
        ("dental_trauma", "trauma.focus.checkup", "흰색 콧물, 앞니 색이 변했어요", "이 색 변화"),
    ],
)
def test_real_one_letter_symptom_still_matches(group: str, item_id: str, symptoms: str, word: str):
    assert f"증상({word})" in _focus_reason(group, item_id, symptoms)
