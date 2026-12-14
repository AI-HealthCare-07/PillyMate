"""치아 외상 뒤 생활 안내 템플릿 (DATA-REF-006_dental_trauma).

머리·얼굴 외상 기호는 치과(구강외과)·이비인후과·성형외과가 함께 쓴다. 치과 문장이 다른 과 처방에 나가지 않게
- 이를 다친 것이 확실한 기호(S025x 치아 파절, S032x 치아 탈구, S0152 잇몸 상처)만 바로 붙이고
- 입술·입 안·볼·턱 기호는 병원 이름이 치과이거나 모를 때만 '이(치아)를 다쳤나요?'를 묻는다.
근거: 질병관리청 국가건강정보포털 「치아외상(치아손상)」 하나.
"""

from urllib.parse import urlparse

import pytest

from app.scripts.fix_guide_sources import OFFICIAL_HOSTS
from app.services.guide import generator, service

TEMPLATE = "DATA-REF-006_dental_trauma.json"
ASK = "dental_trauma.injured"
MEDS = [
    {"medication_id": 1, "name": "부루펜시럽", "dose_per_time": 10, "unit": "mL", "daily_count": None,
     "total_days": 3, "as_needed": True, "usage": "통증 시", "route": "ORAL", "dosage_form": "SYRUP"},
]  # fmt: skip


def _fail(_s: str, _u: str) -> str:
    raise ValueError("LLM 없이 기본 가이드")


def _rx(code: str | None = None, hospital: str | None = None, diagnosis: str = "", answers: dict | None = None) -> dict:
    rx = {"diagnosis_user_input": diagnosis, "diagnosis_extracted": code, "hospital_name": hospital}
    if answers is not None:
        rx["guide_answers"] = answers
    return rx


def _asked(rx: dict) -> bool:
    return ASK in {q["id"] for q in service.decide_group(rx).questions}


def _items(tpl: dict) -> list[dict]:
    out = [i for s in tpl["sections"] for i in s["items"]]
    return out + [w for ws in tpl["extra_warning_signs"].values() for w in ws]


@pytest.mark.parametrize(
    ("name", "kind"),
    [
        ("밝은미소치과의원", "dental"),
        ("OO대학교 치과병원", "dental"),
        ("서울 어린이 치과", "dental"),
        ("OO구강악안면외과의원", "dental"),  # '외과'가 들어 있어도 치과
        ("튼튼이비인후과의원", "other"),
        ("OO성형외과", "other"),
        ("OO소아청소년과의원", "other"),
        ("OO대학교병원", "unknown"),  # 종합병원은 과가 이름에 없다
        ("튼튼어린이의원", "unknown"),
        ("", "unknown"),
        (None, "unknown"),
    ],
)
def test_place_kind(name: str | None, kind: str):
    assert service.place_kind(name) == kind


@pytest.mark.parametrize(
    "code",
    ["S0252", "S0253", "S0259", "S025", "S0320", "S0322", "S0328", "S0152"],
)
def test_tooth_codes_pick_trauma_at_any_hospital(code: str):
    """이를 다친 것이 확실한 기호는 병원 이름과 상관없이 바로 붙인다."""
    for hospital in ("OO치과", "OO이비인후과", None):
        d = service.decide_group(_rx(code, hospital))
        assert (d.group, d.reason) == ("dental_trauma", f"처방 기호 {code}"), hospital


@pytest.mark.parametrize(
    "code",
    ["S005", "S0150", "S0151", "S0153", "S0158", "S0159", "S015", "S014", "S0247", "S02660", "S030", "S034",
     "S00", "S01", "S02", "S03"],
)  # fmt: skip
def test_shared_codes_ask_only_at_dental_or_unknown_hospital(code: str):
    """입술·입 안·볼·턱 기호는 바로 붙이지 않는다. 치과·병원 이름 모름이면 묻고, 다른 과면 묻지 않는다."""
    assert service.decide_group(_rx(code, "OO치과")).group != "dental_trauma"
    assert _asked(_rx(code, "OO치과"))
    assert _asked(_rx(code, None))
    assert _asked(_rx(code, "OO대학교병원"))
    assert not _asked(_rx(code, "OO이비인후과"))
    assert not _asked(_rx(code, "OO성형외과"))


@pytest.mark.parametrize("code", ["S000", "S001", "S003", "S004", "S010", "S0120", "S0130", "S0220", "S0230", "S031"])
def test_non_dental_codes_never_ask(code: str):
    """두피·눈·코·귀 기호는 치과에서도 묻지 않는다. 3자리 S00·S01은 같은 기호일 때만 (앞자리로 보면 S000까지 걸린다)."""
    assert not _asked(_rx(code, "OO치과"))
    assert service.decide_group(_rx(code, "OO치과")).group != "dental_trauma"


def test_tooth_loss_code_asks_at_any_hospital():
    """K081(사고·발치·치주병에 의한 치아 상실)은 원인을 몰라 병원과 상관없이 묻는다."""
    assert _asked(_rx("K081", "OO이비인후과"))
    assert _asked(_rx("K081", "OO치과"))
    assert service.decide_group(_rx("K081", "OO치과")).group == "other"


def test_answer_decides_and_stops_asking():
    yes = service.decide_group(_rx("S0150", "OO치과", answers={ASK: True}))
    assert (yes.group, yes.reason) == ("dental_trauma", "보호자 답")
    assert not _asked(_rx("S0150", "OO치과", answers={ASK: True}))
    # 아니요라고 답하면 이를 다친 기호가 있어도 붙이지 않는다 (보호자 답이 먼저)
    assert service.decide_group(_rx("S0253", "OO치과", answers={ASK: False})).group != "dental_trauma"


@pytest.mark.parametrize(
    ("diagnosis", "expected"),
    [
        ("치아 외상", ["dental_trauma"]),
        ("넘어져서 앞니가 깨졌어요", ["dental_trauma"]),
        ("이가 부러졌어요", ["dental_trauma"]),
        ("미끄럼틀에서 이를 다쳤어요", ["dental_trauma"]),
        ("이빨 깨짐", ["dental_trauma"]),
        ("치아 탈구", ["dental_trauma"]),
        ("이 빠졌어요", []),  # 젖니가 저절로 빠진 것일 수 있다
        ("앞니가 빠졌어요", []),
        ("아이가 다쳤어요", []),  # '아이 다쳤'에 '이다쳤'이 들어 있어도 이를 다친 말은 아니다
        ("아이가 부러워해요", []),
        ("어깨를 다쳤어요", []),
    ],
)
def test_diagnosis_words(diagnosis: str, expected: list[str]):
    assert service.disease_groups_of(diagnosis) == expected


@pytest.mark.parametrize(
    ("rx", "group"),
    [
        (_rx("K021, S0253", "OO치과"), "dental_trauma"),  # 치아 외상이 치과 치료 후를 이긴다
        (_rx("S0253, K021", "OO치과"), "dental_trauma"),
        (_rx("S0322", "OO치과", diagnosis="이 뽑았어요"), "tooth_extraction"),  # 발치 후가 치아 외상을 이긴다
        (_rx("J00, S0253", "OO치과"), "cold_bronchitis"),  # 기호 순서대로 (#165 규칙)
        (_rx("S0253", "OO치과", diagnosis="감기"), "cold_bronchitis"),  # 보호자 병명이 먼저
    ],
)
def test_order_with_other_groups(rx: dict, group: str):
    assert service.decide_group(rx).group == group


def test_sedation_addon_attaches_to_trauma():
    rx = _rx("S0253", "OO치과", diagnosis="수면치료")
    assert service.decide_group(rx).addons == ("dental_sedation",)
    assert "dental_sedation.today" in {q["id"] for q in service.decide_group(_rx("S0253", "OO치과")).questions}


SEDATION_ASK = "dental_sedation.today"


@pytest.mark.parametrize(
    ("rx", "asked"),
    [
        (_rx("S0250", "OO치과"), True),
        (_rx("S0250", "OO병원"), True),  # 병원 이름에 과가 없으면 묻는다
        (_rx("S0250", "OO성형외과"), False),  # 다른 과 처방에 '치과에서'를 묻지 않는다 (#169 리뷰)
        (_rx("S0250", "OO이비인후과"), False),
        (_rx("S0150", "OO치과", answers={ASK: True}), True),  # 입술 기호 + 이를 다쳤다는 답 (#169 리뷰)
        (_rx("S0150", "OO치과"), False),  # 아직 치아 외상 뒤로 정해지지 않았다 (덧붙임은 주 질환군이 있어야)
        (_rx("S0150", "OO이비인후과", answers={ASK: True}), False),
    ],
)
def test_sedation_question_follows_hospital_for_injury_codes(rx: dict, asked: bool):
    """치아 외상 기호(S코드)는 병원이 치과·모름일 때만 '치과에서 수면(진정) 치료를 받았나요?'를 묻는다.
    치과 치료 후·발치 후의 K코드(when_codes)는 그대로 병원과 상관없이 묻는다."""
    assert (SEDATION_ASK in {q["id"] for q in service.decide_group(rx).questions}) is asked


def test_sedation_question_covers_every_trauma_code():
    """수면 질문의 S코드 = 바로 붙는 기호(S025·S032·S0152) + 치아 외상 질문의 겹침 기호. 한쪽만 고치면 어긋난다."""
    trauma = generator.load(TEMPLATE)["ask"]["when_place_codes"]
    sedation = generator.load("DATA-REF-006_dental_sedation.json")["ask"]
    assert not any(c.startswith("S") for c in sedation["when_codes"])
    by_place = sedation["when_place_codes"]
    assert by_place["places"] == trauma["places"]
    assert set(by_place["prefixes"]) == {"S025", "S032", "S0152", *trauma["prefixes"]}
    assert by_place["exact"] == trauma["exact"]


# 원문을 넓혀 쓰거나 행동 문장으로 바꾼 것. 사람이 검수 시트로 확인하면 false로 바꾼다
WIDENED = {
    "trauma.course.splint",  # 원문은 영구치·유치를 나누지 않는다 (완전탈구 재식은 영구치만)
    "trauma.tetanus",  # '물어봐 주세요'는 우리가 정함
    "trauma.gray",  # 원문은 치과의 근관치료 판단 기준
}


def test_every_item_has_official_source_and_is_checked():
    tpl = generator.load(TEMPLATE)
    focus = generator.load("DATA-REF-006_focus.json")
    items = _items(tpl) + focus["groups"]["dental_trauma"]
    for it in items:
        src = tpl["sources"].get(it["source"]) or focus["sources"][it["source"]]
        assert urlparse(src["url"]).hostname in OFFICIAL_HOSTS, it["id"]
        assert src["url"].endswith("cntnts_sn=6704"), it["id"]
        assert it["source_check"] in ("verified", "revised"), it["id"]
        assert it["needs_review"] is (it["id"] in WIDENED), it["id"]
        if it["needs_review"]:
            assert it.get("basis"), it["id"]
        assert not it.get("disabled"), it["id"]
    assert all(w.get("basis") for ws in tpl["extra_warning_signs"].values() for w in ws)
    assert "go_to_er" not in tpl["extra_warning_signs"]  # 원문에 응급실 신호가 없다


def test_no_reimplant_steps_antibiotics_or_food_talk():
    """현장에서 영구치를 다시 끼우는 순서는 진료 뒤라 필요 없고 유치에는 하면 안 된다.
    원문의 항생제 답은 처방약과 부딪치고, 식사·양치는 원문에 없다."""
    tpl = generator.load(TEMPLATE)
    texts = [i["text"] for i in _items(tpl)]
    texts += [t for f in generator.load("DATA-REF-006_focus.json")["groups"]["dental_trauma"]
              for t in [f["why"], *f["actions"], f["check"]]]  # fmt: skip
    for word in ("항생제", "재식", "끼워", "넣어 주", "근관치료", "음식", "양치", "칫솔"):
        assert not any(word in t for t in texts), word
    assert any("젖니(유치)라면 다시 끼우지 않아요" in t for t in texts)
    # #169 리뷰: '더러우면 억지로 끼우지 말고'만 나가면 깨끗한 젖니는 끼워도 된다고 읽힌다 (끼우는 순서를 뺀 것과 맞춤)
    assert not any("더러우면" in t or "억지로" in t for t in texts)


def test_saliva_is_always_spat_into_a_cup():
    """#169 리뷰: '침'만 있으면 빠진 이를 아이 입에 물고 가라는 뜻으로 읽혀, 삼키거나 숨길로 넘길 수 있다.
    원문 예방 및 대처 2) '타액(용기에 뱉어서 사용)'."""
    tpl = generator.load(TEMPLATE)
    texts = [i["text"] for i in _items(tpl)]
    texts += [a for f in generator.load("DATA-REF-006_focus.json")["groups"]["dental_trauma"] for a in f["actions"]]
    saliva = [t for t in texts if "침" in t and "보관액" in t]
    assert len(saliva) == 2  # 생활 안내 trauma.again.storage, 관리 포인트 trauma.focus.again
    assert all("침(그릇에 뱉어서)" in t for t in saliva)


@pytest.mark.parametrize("birth", ["2020-06-01", "2015-06-01"])  # 만 6세 젖니, 만 11세 영구치
def test_guide_uses_trauma_template(birth: str):
    rx = {"prescription_id": 1, "prescription_date": "2026-12-14", "diagnosis_user_input": "",
          "diagnosis_extracted": "S0253", "hospital_name": "OO어린이치과의원"}  # fmt: skip
    guide = service.generate_guide({"birth_date": birth}, rx, MEDS, references={}, call_llm=_fail)
    assert guide["home_care"]["template_id"] == "DATA-REF-006/dental_trauma@0.1"
    assert guide["disease_group"] == "dental_trauma"
    home = " ".join(i["text"] for s in guide["home_care"]["sections"] for i in s["items"])
    assert "추적 검사" in home
    assert "깨진 이가 시릴 때" in guide["warning_signs"]["see_doctor"]
    assert any(f["id"].startswith("trauma.focus.") for f in guide["focus_points"])
