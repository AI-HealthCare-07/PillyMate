"""남아 있던 알레르기·금기 문제 회귀 테스트 (후속 과제 3·43·82·85·90·113·116·120·142·161). DB·외부 API 없음."""

import json
from functools import cache
from pathlib import Path
from typing import Any

import pytest

from app.services.guide import allergy_class_label as acl
from app.services.guide import final_guards as fg
from app.services.guide import generator as gen
from app.services.guide import taboo_notice as tn
from app.services.guide import unreviewed_drug_reference as udr
from app.services.guide.allergy_entry_split import unknown_names
from app.services.guide.merge import ingredient_of
from app.services.guide.service import generate_guide, medication_ingredient

REFS = Path(__file__).resolve().parents[2] / "data" / "drug_refs.json"


@cache
def _permit_texts() -> udr.PrefetchedSources:
    return udr.load_prefetched(udr.PREFETCHED_PATH)


@pytest.fixture
def permit_texts(monkeypatch: pytest.MonkeyPatch) -> None:
    """저장소에 든 허가 원문 파일을 쓴다 (루트 conftest는 기본으로 빈 파일로 본다)."""
    monkeypatch.setattr(udr, "default_prefetched", _permit_texts)


def _seq(part: str, section_word: str = "") -> tuple[str, Any]:
    for seq, item in _permit_texts().items.items():
        if part in item.doc.item_name and section_word in json.dumps(item.doc.sections, ensure_ascii=False):
            return seq, item.doc
    raise AssertionError(part)


def _med(name: str, form: str = "SYRUP", route: str = "ORAL", **extra: Any) -> dict[str, Any]:
    return {
        "medication_id": 1,
        "name": name,
        "name_on_prescription": name,
        "dose_per_time": 1,
        "unit": "mL",
        "daily_count": 2,
        "total_days": 3,
        "as_needed": False,
        "usage": "식후 30분",
        "route": route,
        "dosage_form": form,
        **extra,
    }


def _card(med: dict[str, Any], allergies: str | None = None, notes: str | None = None) -> dict[str, Any]:
    answer = {
        "summary": "오늘 처방은 약 1가지예요.",
        "medications": [
            {
                "medication_id": 1,
                "purpose": "처방받은 약",
                "how_to_give": ["정해진 양을 쓰세요."],
                "cautions": ["정해진 시간에 맞춰 쓰세요."],
                "storage": None,
                "common_side_effects": [],
                "pharmacist_check": {"needed": False, "reason": None},
            }
        ],
        "home_care": [],
        "daily_focus": "오늘은 편하게 쉬게 해 주세요.",
    }
    guide = generate_guide(
        {"birth_date": "2021-06-15", "weight_kg": 18, "allergies": allergies},
        {
            "prescription_id": 1,
            "prescription_date": "2026-12-15",
            "diagnosis_user_input": "감기",
            "source_type": "PRESCRIPTION",
            "symptom_notes": notes,
        },
        [med],
        call_llm=lambda s, u: answer,
    )
    return guide["medications"][0]


# ------------------------------------------------------------ 85·161 성분
@pytest.mark.parametrize(
    ("name", "want"),
    [
        ("챔프알러논액(세티리진염산염)", "cetirizine"),  # '챔프'만 보면 아세트아미노펜
        ("비오플250산(사카로마이세스보울라르디균)", "saccharomyces boulardii"),
        ("데소덤크림", "desonide"),
        ("데스오웬로션", "desonide"),
    ],
)
def test_ingredient_is_read_before_brand_word(name, want):
    assert medication_ingredient(_med(name)) == want


def test_eye_drop_is_not_called_a_probiotic():
    assert medication_ingredient(_med("비오플록점안액", "EYE_DROPS", "TOPICAL")) != "saccharomyces boulardii"


@pytest.mark.parametrize("name", ["부데소니드", "부데소나이드"])
def test_budesonide_is_not_desonide(name):
    assert ingredient_of(name) != "desonide"


# ------------------------------------------------------------ 3 모르는 낱말
@pytest.mark.parametrize(
    ("entry", "want"),
    [
        ("망고 계란", ["망고"]),
        ("집먼지 진드기", []),
        ("계란 흰자", []),
        ("과당 불내성", []),
        ("계란 먹으면 두드러기", []),
    ],
)
def test_unknown_word_next_to_known_allergy(entry, want):
    assert unknown_names(entry, gen.is_checked_allergy) == want


def test_unknown_word_reaches_unchecked_notice():
    assert gen.unchecked_allergies(["망고 계란"]) == ["망고"]


# ------------------------------------------------------------ 82 허가 원문 없는 같은 계열 약
def test_related_class_without_permit_text_is_reported_unchecked(monkeypatch):
    monkeypatch.setattr(acl, "label_items", lambda m: [])
    med = _med("메이액트세립(세프디토렌피복실)", insurance_code="648900000")
    med["ingredient"] = medication_ingredient(med)
    if not acl._same_or_related_class("페니실린", med):
        pytest.skip("허가 색인에서 계열을 읽지 못하는 환경")
    hit, rule = acl.class_unchecked(["페니실린"], med)
    assert hit == ["페니실린"] and rule.notice_only


# ------------------------------------------------------------ 43 로페라미드·케토티펜
@pytest.mark.parametrize(
    ("part", "want"),
    [("로프민캡슐", "출혈성 대장염"), ("나잘렌시럽", "대체 치료제")],
)
def test_taboo_reaches_the_guide_card(permit_texts, part, want):
    seq, doc = _seq(part)
    card = _card(_med(doc.item_name, item_seq=seq))
    assert want in " ".join(card["cautions"])


# ------------------------------------------------------------ 116 괄호 예시
def test_example_parenthesis_is_kept():
    cond = tn._condition("MAO억제제(항우울제, 정신병치료제, 감정조절제, 항파킨슨제 등)를 복용하고 있는 환자", "시럽")
    assert "항우울제" in cond and "항파킨슨제" in cond


def test_patient_word_glued_to_disease_is_not_cut_in_half():
    """셀렉카정 등 174품목: '심장질환자'에서 '환자'만 떼어 '심장질이 있거나 … 뇌혈관 질이 있는 경우'로 나가던 것."""
    item = {"text": "확립된 허혈성 심장질환자, 말초성 동맥질환 환자 및/또는 뇌혈관 질환자", "co_medication": False}
    cond = tn.classify(item, 180, [], "정제")["condition"]
    assert cond == "확립된 허혈성 심장질환이 있거나 말초성 동맥질환이 있거나 뇌혈관 질환이 있는 경우"


def test_heart_note_matches_reviewed_heart_and_vessel_sentence():
    """슈다페드정: 검수 문서의 '심장·혈관 질환'이 심장잡음 메모와 이어지지 않던 것."""
    med = _med("슈다페드정(슈도에페드린염산염)", "TABLET", item_seq="197900575", unit="정")
    assert "아이의 심장잡음이 이 경우에 해당하는지" in " ".join(_card(med, notes="심장잡음이 있대요")["cautions"])
    assert "아이의 심장잡음" not in " ".join(_card(med, notes="코가 막혀요")["cautions"])


def test_word_gloss_parenthesis_is_not_an_example():
    assert tn._condition("체액 저류(고임,쌓임)(부기) 환자", "정제") == "체액 저류(부기)가 있는 경우"


# ------------------------------------------------------------ 113·142 검수 문서
@pytest.mark.parametrize(
    ("key", "words"),
    [
        ("슈다페드정", ["크롬친화세포종", "관상동맥질환", "교감신경흥분제"]),
        ("소론도정", ["항균제가 없는 감염증", "전신 진균"]),
        ("코대원에스시럽", ["MAO억제제", "2주", "하부 요로 폐색", "간·신장", "응고억제제"]),
        ("듀락칸이지시럽", ["과민반응"]),
    ],
)
def test_reviewed_document_has_every_permit_taboo(key, words):
    doc = next(d for d in json.loads(REFS.read_text())["drugs"] if d["key"] == key)
    assert all(w in doc["cautions"] for w in words)


# ------------------------------------------------------------ 142 필수 문장
JAUNDICE = "간염, 황달이 나타날 수 있으므로 관찰을 충분히 하고 이상이 인정되는 경우에는 투여를 중지하는 등 처치를 한다."
STEROID = "밀봉붕대법은 피한다. 소아는 HPA축 억제, 쿠싱증후군, 발육장애가 나타나기 쉽다."


@pytest.mark.parametrize(
    ("text", "want"),
    [
        (JAUNDICE, True),
        ("간염, 황달, AST 상승 (빈도 불명)", False),
        ("황달이 나타난 경우 투여를 중단한 후 소실되었다.", False),
        ("황달, 간염 신장 가끔 BUN 상승, 신장애가 나타나는 경우 투여를 중지한다.", False),
    ],
)
def test_jaundice_stop_is_read_only_when_permit_says_so(text, want):
    assert fg._jaundice_stops({"side_effects": text}) is want


def test_nasal_steroid_is_not_a_skin_steroid():
    assert fg._steroid_growth({"child": STEROID}) is True
    assert fg._steroid_growth({"child": "코에 쓰는 스테로이드는 성장 지연과 부신 억제가 보고되었다."}) is False


def _slot(monkeypatch, cautions, permits, ref=""):
    monkeypatch.setattr(fg, "_candidate_sections", lambda m: permits)
    guide = {"medications": [{"medication_id": 1, "cautions": list(cautions)}]}
    fg.required_slot(guide, {1: ref}, {1: {"medication_id": 1}})
    return guide["medications"][0]["cautions"]


def test_required_sentences_only_for_products_whose_permit_says_so(monkeypatch):
    assert _slot(monkeypatch, ["물과 먹여요."], [{"side_effects": JAUNDICE}]) == ["물과 먹여요.", fg.JAUNDICE_STOP]
    assert _slot(monkeypatch, ["얇게 발라요."], [{"child": STEROID}]) == ["얇게 발라요.", fg.STEROID_GROWTH]
    assert _slot(monkeypatch, ["물과 먹여요."], [{"side_effects": "졸음"}]) == ["물과 먹여요."]
    # 어느 제품인지 모르면 후보가 모두 그렇게 말할 때만
    assert _slot(monkeypatch, ["물과 먹여요."], [{"side_effects": JAUNDICE}, {"side_effects": "졸음"}]) == [
        "물과 먹여요."
    ]


def test_required_sentence_comes_from_reviewed_document_and_is_not_repeated(monkeypatch):
    assert _slot(monkeypatch, [], [], ref=f"주의: 물과 먹여요. {fg.JAUNDICE_STOP}") == [fg.JAUNDICE_STOP]
    said = "피부가 노래지면 먹이기를 멈추고 진료를 받으세요."
    assert _slot(monkeypatch, [said], [{"side_effects": JAUNDICE}]) == [said]


def test_required_sentence_does_not_push_out_other_cautions(monkeypatch):
    out = _slot(monkeypatch, ["가.", "나.", "다.", "라."], [{"side_effects": JAUNDICE}])
    assert len(out) == 4 and out[:3] == ["가.", "나.", "다."] and out[3].endswith("라.") and fg.JAUNDICE_STOP in out[3]


def test_reviewed_document_sentences_match_the_code():
    docs = {d["key"]: d for d in json.loads(REFS.read_text())["drugs"]}
    texts = {k: [c["text"] for c in d.get("product_cautions", [])] for k, d in docs.items()}
    assert fg.STEROID_GROWTH in texts["데소덤크림"]
    assert sum(fg.JAUNDICE_STOP in t for t in texts.values()) == 8


def test_plain_note_reaches_the_guide_card(permit_texts):
    """특이사항에 '천식이 있어요'라고만 적어도 허가 문장과 이어진다 (후속 과제 117)."""
    seq, doc = _seq("동화록소닌정")
    med = _med(doc.item_name, "TABLET", item_seq=seq)
    assert "아이의 천식" in " ".join(_card(med, notes="천식이 있어요")["cautions"])
    assert "아이의 천식" not in " ".join(_card(med, notes="천식은 없어요")["cautions"])


@pytest.mark.parametrize(
    ("note", "expected"),
    [
        ("간 질환 의심", ["간 질환"]),
        ("심장 수술 병력이 있어요", ["심장 수술 병력"]),
        ("심장잡음이 있대요", ["심장잡음"]),
        ("천식이 있어요", ["천식"]),
        ("천식은 없어요", []),
        ("동생이 천식이에요", []),
    ],
)
def test_underlying_condition_input_examples(note, expected):
    """처방 등록 기저질환 입력 예시가 기존 메모 인식 규칙과 맞는지 확인한다 (117)."""
    assert acl.diseases({"symptom_notes": note}) == expected
