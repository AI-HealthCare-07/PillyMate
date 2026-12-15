"""치과 치료 후 생활 안내 템플릿 (DATA-REF-006_dental_care).

처방 기호가 0-19세 치과 환자 수 상위 기호(K00·K01·K02·K04·K05·K07)면 붙는다.
근거는 그 병의 문서 먼저: 충치 「충치」, 신경치료 「근관치료」. 그 문서에 없는 권고만 「사랑니」·「시린이」에서 (needs_review true).
수면(진정) 치료 뒤 안내는 덧붙임(dental_sedation).
"""

from urllib.parse import urlparse

import pytest

from app.scripts.fix_guide_sources import OFFICIAL_HOSTS
from app.services.guide import generator, service

TEMPLATE = "DATA-REF-006_dental_care.json"
# 다른 대상(사랑니 발치·성인 시린이) 원문을 넓혀 쓰거나 칸 배치를 우리가 정한 문장. 사람이 검수 시트로 확인하면 false로 바꾼다
WIDENED = {"dental.call_if_pain", "dental.infection", "dental.sensitive_persist"}
MEDS = [
    {"medication_id": 1, "name": "부루펜시럽", "dose_per_time": 10, "unit": "mL", "daily_count": None,
     "total_days": 3, "as_needed": True, "usage": "아플 때", "route": "ORAL", "dosage_form": "SYRUP"},
]  # fmt: skip


def _fail(_s: str, _u: str) -> str:
    raise ValueError("LLM 없이 기본 가이드")


def _guide(code: str, diagnosis: str = "", notes: str | None = None) -> dict:
    rx = {"prescription_id": 1, "prescription_date": "2026-12-12", "diagnosis_user_input": diagnosis,
          "diagnosis_extracted": code, "symptom_notes": notes}  # fmt: skip
    return service.generate_guide({"birth_date": "2016-06-01"}, rx, MEDS, references={}, call_llm=_fail)


def _items(tpl: dict) -> list[dict]:
    return [i for s in tpl["sections"] for i in s["items"]] + [
        w for ws in tpl["extra_warning_signs"].values() for w in ws
    ]


def test_every_item_has_official_source_and_review_state():
    tpl = generator.load(TEMPLATE)
    for it in _items(tpl):
        assert urlparse(tpl["sources"][it["source"]]["url"]).hostname in OFFICIAL_HOSTS, it["id"]
        assert it["source_check"] in ("verified", "revised"), it["id"]
        assert it["needs_review"] is (it["id"] in WIDENED), it["id"]
        if it["needs_review"]:
            assert it.get("basis"), it["id"]
    assert "go_to_er" not in tpl["extra_warning_signs"]  # 숨쉬기 힘듦은 공통 위험 신호(바로 응급실)가 맡는다
    text = " ".join(i["text"] for i in _items(tpl))
    for word in ("술", "담배", "복용", "38℃"):
        assert word not in text, word


ROOT_CANAL = {
    "dental.root_canal.no_chew",
    "dental.root_canal.next_visit",
    "dental.root_canal.feel",
    "dental.root_canal.hard_food",
    "dental.flare_up",
    "dental.temp_filling_lost",
}


def _ids(guide: dict) -> set[str]:
    home = {i["template_item_id"] for s in guide["home_care"]["sections"] for i in s["items"]}
    return home | {f["id"] for f in guide["focus_points"]}


@pytest.mark.parametrize("code", ["K02", "K04"])
def test_dental_codes_get_dental_care_guide(code: str):
    guide = _guide(code)
    assert guide["disease_group"] == "dental_care"
    assert guide["home_care"]["template_id"] == "DATA-REF-006/dental_care@0.1"
    # 38℃ 열·진통제로도 안 되는 통증·구토는 수면(진정) 치료 원문이라 수면치료를 받은 날만 나간다
    assert not any("38℃" in w for w in guide["warning_signs"]["see_doctor"])
    assert guide["care_access"]  # 밤·주말 진료 경로(E-Gen, 119 상담)는 공통 문장으로 붙는다


@pytest.mark.parametrize("code", ["K00", "K01", "K05", "K07"])
def test_codes_without_child_sentences_do_not_use_the_template(code: str):
    """맹출장애·매복치·치주질환·부정교합은 맞는 아이 원문이 없어 이 템플릿을 쓰지 않는다 (#165 리뷰: K07에 신경치료 문장).
    이를 뽑았는지는 여전히 묻는다 (유치 잔존·매복치·교정 발치)."""
    d = service.decide_group({"diagnosis_user_input": "", "diagnosis_extracted": code})
    assert d.group != "dental_care"
    assert "tooth_extraction.today" in {q["id"] for q in d.questions}
    guide = _guide(code)
    assert not any("신경치료" in w for w in guide["warning_signs"]["see_doctor"])


def test_caries_alone_has_no_root_canal_sentences():
    """K02만 있으면 시림·다시 충치가 생기지 않게만. 신경치료 문장·포인트는 K04나 '신경치료'를 적었을 때만."""
    caries = _ids(_guide("K02"))
    assert not caries & (ROOT_CANAL | {"dental.focus.treated_tooth", "dental.focus.pain"})
    assert "dental.focus.prevent" in caries
    assert not any("임시로 막아 둔" in w for w in _guide("K02")["warning_signs"]["see_doctor"])
    for guide in (_guide("K04"), _guide("K02", "신경치료")):
        assert ROOT_CANAL & _ids(guide)
        assert any("임시로 막아 둔" in w for w in guide["warning_signs"]["see_doctor"])


def test_painkiller_tips_come_from_the_prescription():
    """'아플 때' 먹는 진통제는 약 안내(DATA-REF-007)에서 간격 팁이 나간다. 생활 안내는 '먹어도 아프면 치과에 연락'만."""
    guide = _guide("K04", "신경치료")
    assert "ibu.interval" in {t["template_item_id"] for t in guide["with_this_medicine"]}
    home = " ".join(i["text"] for s in guide["home_care"]["sections"] for i in s["items"])
    assert "치과에 연락" in home


def test_focus_points_for_dental_care():
    guide = _guide("K04", "신경치료")
    assert {"dental.focus.treated_tooth", "dental.focus.pain"} <= {f["id"] for f in guide["focus_points"]}


def test_sentences_come_from_the_disease_documents_first():
    """충치·신경치료 문장은 「충치」·「근관치료」가 근거. 레진·인레이처럼 처방전으로 알 수 없는 치료 문서는 쓰지 않는다."""
    tpl = generator.load(TEMPLATE)
    used = {i["source"] for i in _items(tpl)}
    assert {"KDCA_CARIES", "KDCA_ROOT_CANAL"} <= used
    assert not used & {"KDCA_RESIN", "KDCA_INLAY", "KDCA_DENTAL_SEDATION"}
    for it in _items(tpl):
        if it["source"] == "KDCA_WISDOM_TOOTH":
            assert it["needs_review"] is True, it["id"]  # 사랑니 발치 원문은 넓혀 쓴 것


@pytest.mark.parametrize(("birth", "shown"), [("2024-06-01", True), ("2016-06-01", False)])
def test_toddler_toothpaste_amount_only_under_3(birth: str, shown: bool):
    rx = {"prescription_id": 1, "prescription_date": "2026-12-12", "diagnosis_user_input": "",
          "diagnosis_extracted": "K02"}  # fmt: skip
    guide = service.generate_guide({"birth_date": birth}, rx, MEDS, references={}, call_llm=_fail)
    home = " ".join(i["text"] for s in guide["home_care"]["sections"] for i in s["items"])
    assert ("쌀알 크기" in home) is shown


DENTAL_QUESTIONS = ["tooth_extraction.today", "dental_sedation.today"]


@pytest.mark.parametrize(
    ("diagnosis", "hospital"),
    [
        ("충치", None),
        ("충치", "튼튼치과의원"),
        ("충치", "튼튼소아청소년과의원"),
        ("충치, 신경치료", None),
        ("신경치료", None),
    ],
)
def test_caries_word_without_code_matches_k02(diagnosis: str, hospital: str | None):
    """기호 없이 병명에 '충치'만 적어도 K02와 같게 치과 치료 후 + 발치·수면 질문 (#179 남은 일, 템플릿 담당 결정).

    예전에는 '충치'가 병명 낱말에 없어 기타가 됐고, '충치, 신경치료'는 치과 치료 후인데 질문이 없었다
    (발치·수면 질문이 when_codes로만 걸렸다). 병원 이름은 보지 않는다 (K02도 소아과에서 같은 질문을 받는다)."""
    k02 = service.decide_group({"diagnosis_extracted": "K02", "hospital_name": hospital})
    by_word = service.decide_group({"diagnosis_user_input": diagnosis, "hospital_name": hospital})
    assert by_word.groups == k02.groups == ["dental_care"]
    assert [q["id"] for q in by_word.questions] == [q["id"] for q in k02.questions] == DENTAL_QUESTIONS


@pytest.mark.parametrize(
    "diagnosis",
    [
        "충치 없음",
        "충치(없음)",
        "충치 아님",
        "충치는 아니고 잇몸",
        "충치가 없대요",
        "충치 예방",
        "충치 치료 예정",
        "다음 주 충치 치료 받을 예정",
        "신경치료 예정",
    ],
)
def test_caries_word_not_treated_yet_gets_no_dental_care(diagnosis: str):
    """충치가 아니라는 글, 예방, 아직 치료 전이면 치과 치료 후 안내도 발치·수면 질문도 없다 (#182 리뷰)."""
    d = service.decide_group({"diagnosis_user_input": diagnosis, "hospital_name": None})
    assert d.groups == []
    assert d.questions == []


@pytest.mark.parametrize("diagnosis", ["충치 치료, 통증 없음", "감기, 충치 치료함"])
def test_other_negation_keeps_dental_care(diagnosis: str):
    """다른 말의 부정('통증 없음')으로는 치과 치료 후를 빼지 않는다."""
    assert "dental_care" in service.decide_group({"diagnosis_user_input": diagnosis, "hospital_name": None}).groups


def test_caries_negation_keeps_other_groups():
    assert service.decide_group({"diagnosis_user_input": "감기, 충치 없음"}).groups == ["cold_bronchitis"]


def test_caries_word_follows_answers_like_k02():
    """'충치'에 '이를 뽑았나요?' 예면 발치 후가 이기고(overrides), 수면 치료 예면 덧붙임이 붙는다."""
    pulled = service.decide_group({"diagnosis_user_input": "충치", "guide_answers": {"tooth_extraction.today": True}})
    assert pulled.groups == ["tooth_extraction"]
    assert [q["id"] for q in pulled.questions] == ["dental_sedation.today"]
    sedated = service.decide_group(
        {
            "diagnosis_user_input": "충치",
            "guide_answers": {"tooth_extraction.today": False, "dental_sedation.today": True},
        }
    )
    assert sedated.groups == ["dental_care"] and sedated.addons == ("dental_sedation",)
    assert service.decide_group({"diagnosis_user_input": "충치 뽑음"}).groups == ["tooth_extraction"]


def test_caries_word_gets_caries_sentences_only():
    """'충치'만 적으면 K02처럼 충치 문장만 (신경치료 문장은 '신경치료'·K04일 때만)."""
    guide = _guide("", "충치")
    assert guide["disease_group"] == "dental_care"
    assert _ids(guide) == _ids(_guide("K02"))


def test_question_groups_stay_in_sync():
    """발치·수면 질문의 when_groups는 치과 치료 후만. 두 템플릿이 어긋나지 않게."""
    for name in ("DATA-REF-006_tooth_extraction.json", "DATA-REF-006_dental_sedation.json"):
        assert generator.load(name)["ask"]["when_groups"] == ["dental_care"], name
