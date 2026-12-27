"""알레르기·불내성 확인을 식약처 허가정보(첨가제 칸·주의사항 문장)로 코드가 한다 (allergy_label_rules).

실제 식약처 허가 상세 응답(fixtures/mfds_permit_allergy.json, 2026-12-03 조회)으로 확인한다.
  애니세프세립 200704063: 첨가제 적색3호·백당·향 → 계란·불내성 어디에도 안 걸림
  광동클래리트로마이신건조시럽 201206325: 첨가제 아스파탐 → 페닐케톤뇨증 (경고 문장)
      문서의 '유당 … 갈락토오스 불내성 … (서방정에 한함)'은 건조시럽이라 걸리지 않아야 한다
  뮤코브이시럽 200100163: 첨가제 D-소르비톨액·파라벤 → 과당불내성 ('소르비톨 함유제제에 한함' 문장)
  비오플250산 201006974: 첨가제 과당 → 과당불내성, 금기 문장의 유당 → 갈락토오스 불내성 (첨가제 칸에는 유당이 없음)
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any
from unittest.mock import Mock

import httpx
import pytest

from app.services.guide import allergy_permit_facts, generator, unreviewed_drug_reference
from app.services.guide.allergy_label_rules import (
    CATEGORY_BY_KEY,
    PermitFacts,
    categories_of,
    permit_facts,
    quote_of,
    scope_applies,
)
from app.services.guide.allergy_permit_facts import ALLERGY_FACTS_KEY, attach_allergy_facts, fetch_facts
from app.services.guide.mfds_drug_info_api import MfdsApiError
from app.services.guide.permit_document_sections import PermitDocument
from app.services.guide.service import generate_guide
from app.services.guide.view import build_allergy_notice

RAW: dict[str, dict] = json.loads(
    (Path(__file__).parent / "fixtures" / "mfds_permit_allergy.json").read_text(encoding="utf-8")
)["items"]
ANYCEF, CLARI, MUCOV, BIOFLOR = "200704063", "201206325", "200100163", "201006974"
LYSOZYME, CLANZA, ACTIFED = "198100261", "200201436", "197600174"
KIDS_BRUFEN, UCERAX, NELSON = "198601920", "200605269", "199501735"  # 가상 처방 데이터 점검에서 찾은 오탐 사례
FOUR = (ANYCEF, CLARI, MUCOV, BIOFLOR)
MID = {
    ANYCEF: 1,
    CLARI: 2,
    MUCOV: 3,
    BIOFLOR: 4,
    LYSOZYME: 5,
    CLANZA: 6,
    ACTIFED: 7,
    KIDS_BRUFEN: 10,
    UCERAX: 11,
    NELSON: 12,
}


def facts(seq: str) -> PermitFacts:
    return permit_facts(RAW[seq])


def med(seq: str, route: str = "내복", **extra: Any) -> dict[str, Any]:
    """허가정보를 붙인 약 (service.generate_guide가 attach_allergy_facts로 붙이는 모양)."""
    f = facts(seq)
    return {
        "medication_id": MID[seq],
        "name": f.item_name,
        "route": route,
        "ingredient": None,
        ALLERGY_FACTS_KEY: f,
        **extra,
    }


def flagged(allergies: list[str], seqs: tuple[str, ...] = FOUR) -> set[str]:
    by_mid = {MID[s]: s for s in seqs}
    return {by_mid[mid] for mid in generator.allergy_flags(allergies, [med(s) for s in seqs])}


# ------------------------------------------------------------------ ① 입력 정리


@pytest.mark.parametrize(
    ("text", "keys"),
    [
        ("계란", ["egg"]),
        ("달걀 흰자", ["egg"]),
        ("페닐케톤뇨증", ["pku"]),
        ("PKU", ["pku"]),
        ("과당 불내성", ["fructose"]),
        ("유전성 과당불내증", ["fructose"]),
        ("갈락토오스 불내성", ["galactose"]),
        ("유당불내증", ["galactose"]),
        ("포도당-갈락토오스 흡수장애", ["glucose_galactose"]),  # 갈락토오스 불내성과 다른 질환
        ("땅콩", ["peanut"]),  # '콩'(대두)에 또 걸리지 않는다
        ("땅콩, 콩", ["peanut", "soy"]),
        ("황색 4호", ["tartrazine"]),
        ("파라벤", ["paraben"]),
        ("콩팥 질환", []),
        ("우유", []),  # 식약처 허가 문장을 찾지 못한 후보는 넣지 않았다
        ("집먼지진드기", []),
    ],
)
def test_categories_of_maps_free_text_to_standard_categories(text: str, keys: list[str]) -> None:
    assert [c.key for c in categories_of(text)] == keys


def test_every_category_records_mfds_source_with_item_seq() -> None:
    for cat in CATEGORY_BY_KEY.values():
        assert cat.sources, cat.key
        assert all(s[:9].isdigit() and "'" in s for s in cat.sources), cat.key  # 품목기준코드 + 인용 문장


# ------------------------------------------------------------------ ②·③ 실제 식약처 데이터 4개 약


def test_excipients_read_from_permit_ingr_name() -> None:
    assert facts(CLARI).excipients is not None and "아스파탐" in facts(CLARI).excipients
    assert "D-소르비톨액 70%" in (facts(MUCOV).excipients or ())
    assert facts(BIOFLOR).excipients == ("과당", "콜로이드성이산화규소", "튜티후루티향")
    assert facts(ANYCEF).excipients == ("적색3호", "백당", "베리믹스향 분말-YH", "딸기향 분말 LFY-0976")


@pytest.mark.parametrize(
    ("allergy", "expected"),
    [
        ("계란", set()),
        ("페닐케톤뇨증", {CLARI}),
        ("과당불내성", {MUCOV, BIOFLOR}),
        ("갈락토오스 불내성", {BIOFLOR}),  # 클래리의 유당 문장은 '(서방정에 한함)'
        ("파라벤", {MUCOV}),
        ("우유", set()),
    ],
)
def test_four_real_drugs(allergy: str, expected: set[str]) -> None:
    assert flagged([allergy]) == expected


def test_label_sentence_becomes_caution_and_reason() -> None:
    meds = [med(s) for s in FOUR]
    flags = generator.allergy_flags(["과당불내성"], meds)
    cautions = generator.allergy_cautions(["과당불내성"], meds)
    # 페닐케톤뇨증·불내성은 알레르기가 아니라 '과당불내성 알레르기'라고 쓰지 않는다
    assert flags[MID[BIOFLOR]] == "과당불내성: 식약처 허가정보에 금기·주의로 적혀 있어요"
    assert cautions[MID[BIOFLOR]] == (
        "식약처 허가정보: “이 약은 과당을 함유하고 있으므로, 과당불내성 등의 유전적인 문제가 있는 환자에게는 투여하면 안 된다.”"
    )
    assert cautions[MID[MUCOV]] == "식약처 허가정보: “과당 불내성의 유전적 소인을 가진 환자(소르비톨 함유제제에 한함)”"
    assert all(len(c) <= 80 for c in cautions.values())  # 스키마: 주의 문장 80자
    assert all(len(r) <= 80 for r in flags.values())  # 스키마: 약사 확인 이유 80자


def test_pku_caution_quotes_warning_section() -> None:
    caution = generator.allergy_cautions(["페닐케톤뇨증"], [med(CLARI)])[MID[CLARI]]
    assert "페닐케톤뇨증 환자에는 투여하지 않아야 한다" in caution
    assert len(caution) <= 80


def test_excipient_only_hit_names_the_excipient() -> None:
    """허가 문장이 없고 첨가제만 걸리면 첨가제 이름을 보여 준다 (뮤코브이: 파라벤 문장 없음)."""
    meds = [med(MUCOV)]
    assert generator.allergy_flags(["파라벤"], meds)[MID[MUCOV]] == ("파라벤 알레르기: 첨가제에 프로필파라벤이 있어요")
    assert generator.allergy_cautions(["파라벤"], meds)[MID[MUCOV]].startswith(
        "이 약의 식약처 허가정보 첨가제에 프로필파라벤이 들어 있어요."
    )


def test_scope_in_label_sentence() -> None:
    galactose_item = next(it for it in facts(CLARI).label_items if "갈락토오스 불내성" in it)
    assert "(서방정에 한함)" in galactose_item
    assert not scope_applies(galactose_item, facts(CLARI), "건조시럽")
    assert scope_applies(galactose_item, facts(CLARI), "서방정")
    sorbitol_item = next(it for it in facts(MUCOV).label_items if "과당 불내성" in it)
    assert scope_applies(sorbitol_item, facts(MUCOV), "시럽")  # 첨가제에 D-소르비톨액이 있다
    no_sorbitol = PermitFacts("0", "다른시럽", (), ("백당",), ())
    assert not scope_applies(sorbitol_item, no_sorbitol, "시럽")
    unknown_excipients = PermitFacts("0", "다른시럽", (), None, ())
    assert scope_applies(sorbitol_item, unknown_excipients, "시럽")  # 모르면 약사 확인 쪽으로
    both = "6) 과당 불내성 등의 유전적인 문제가 있는 환자(말티톨 함유 제제에 한함)(시럽제에 한함)"
    assert scope_applies(both, PermitFacts("0", "x", (), ("말티톨액",), ()), "건조시럽")
    assert not scope_applies(both, PermitFacts("0", "x", (), ("말티톨액",), ()), "정")


def test_quote_is_trimmed_with_ellipsis() -> None:
    item = next(it for it in facts(BIOFLOR).label_items if "갈락토오스 불내성" in it)
    quote = quote_of(item, CATEGORY_BY_KEY["galactose"].label_pattern)
    assert quote.startswith("이 약은 유당을 함유하고 있으므로, 갈락토오스 불내성")
    assert quote.endswith("환자에게는 투여하면 안 된다.")
    assert "galactose" not in quote and " … " in quote and len(quote) <= 66


def test_same_formulation_scope_needs_stated_substance() -> None:
    """'이 약은 유당을 함유하고 있으므로 … (해당제제에 한함)': 유당이 든 제제에만 건다.

    가상 처방 데이터 점검(2026-12-03)에서 유당이 없는 어린이부루펜시럽이 갈락토오스 불내성에 걸리던 오탐.
    """
    assert "(해당제제에 한함)" in next(it for it in facts(KIDS_BRUFEN).label_items if "갈락토오스 불내성" in it)
    assert not any("유당" in e for e in facts(KIDS_BRUFEN).excipients or ())
    assert flagged(["갈락토오스 불내성"], (KIDS_BRUFEN, NELSON)) == {NELSON}  # 넬슨정은 첨가제에 유당수화물


def test_sucrose_sentence_is_not_galactose_intolerance() -> None:
    """백당 문장의 '포도당-갈락토오스 흡수장애'는 갈락토오스 불내성(유당)이 아니다 (유시락스시럽 오탐)."""
    assert flagged(["갈락토오스 불내성"], (UCERAX,)) == set()
    assert flagged(["유당불내증"], (UCERAX,)) == set()
    assert flagged(["포도당-갈락토오스 흡수장애"], (UCERAX, BIOFLOR)) == {UCERAX, BIOFLOR}
    assert flagged(["과당불내성"], (UCERAX,)) == {UCERAX}  # 같은 문장의 과당불내성은 그대로 건다


# ------------------------------------------------------------------ 계란(리소짐)·대두·땅콩·황색4호·파라벤 문장


def test_egg_rule_uses_ingredient_and_label_sentence() -> None:
    meds = [med(LYSOZYME)]
    assert generator.allergy_cautions(["달걀"], meds)[MID[LYSOZYME]] == (
        "식약처 허가정보: “난백 알레르기 환자(아나필락시성 쇽을 포함한 과민반응이 보고되었다.)”"
    )
    assert generator.allergy_flags(["달걀"], meds)[MID[LYSOZYME]].startswith("달걀 알레르기: ")


def test_egg_rule_by_drug_name_without_permit_info() -> None:
    """허가정보를 조회하지 않은 약(칸 없음)도 이름에 리소짐이 보이면 건다 (예전 규칙과 같게). 허가정보라고 쓰지 않는다."""
    lysozyme_syrup = {"medication_id": 9, "name": "리소짐시럽", "ingredient": None}
    assert generator.allergy_flags(["계란"], [lysozyme_syrup]) == {9: "계란 알레르기: 리소짐이 들어 있는 약이에요"}
    assert "허가정보" not in generator.allergy_cautions(["계란"], [lysozyme_syrup])[9]


@pytest.mark.parametrize(
    ("allergy", "quote_part"),
    [
        ("대두", "대두유에 과민하거나 알레르기 병력이 있는 환자"),
        ("땅콩", "콩 또는 땅콩에 과민증이 있는 환자"),
        ("타르트라진", "황색4호(타르트라진)를 함유하고 있으므로"),
    ],
)
def test_soy_peanut_tartrazine_label_sentences(allergy: str, quote_part: str) -> None:
    assert quote_part in generator.allergy_cautions([allergy], [med(CLANZA)])[MID[CLANZA]]


def test_paraben_scope_sentence() -> None:
    assert generator.allergy_cautions(["메틸파라벤"], [med(ACTIFED)])[MID[ACTIFED]] == (
        "식약처 허가정보: “메틸파라벤에 과민반응 환자(메틸파라벤 함유제제에 한함)”"
    )


# ------------------------------------------------------------------ 확인하지 못한 경우: 조용히 넘기지 않는다


def test_drug_without_permit_info_gets_generic_notice() -> None:
    """약국 조제 가루약처럼 같은 제품 허가정보가 없는 약 → '확인하지 못했어요' 약사 확인 (주의 문장은 없음)."""
    compounded = {"medication_id": 8, "name": "조제산제", "route": "내복", "ingredient": None, ALLERGY_FACTS_KEY: None}
    meds = [compounded, med(ANYCEF)]
    assert generator.allergy_flags(["계란"], meds) == {
        8: "계란: 앱이 이 약의 첨가제를 확인하지 못했어요. 약사에게 꼭 알려 주세요."
    }
    assert generator.allergy_cautions(["계란"], meds) == {}
    assert generator.allergy_hit_words(["계란"], meds) == []  # 걸린 것이 아니라 LLM 알레르기 주의를 지우지 않는다


def test_generic_notice_when_only_label_text_known() -> None:
    """미리 받은 파일처럼 첨가제 칸이 없는 허가정보: 문장에 안 걸려도 첨가제를 모르니 안내를 남긴다."""
    label_only = {**med(ANYCEF), ALLERGY_FACTS_KEY: PermitFacts(ANYCEF, "애니세프세립", (), None, ("1) 쇼크",))}
    assert set(generator.allergy_flags(["페닐케톤뇨증"], [label_only])) == {MID[ANYCEF]}


def test_oral_only_categories_skip_external_drugs() -> None:
    cream = {"medication_id": 8, "name": "크림", "route": "외용", "ingredient": None, ALLERGY_FACTS_KEY: None}
    assert generator.allergy_flags(["페닐케톤뇨증"], [cream]) == {}
    assert set(generator.allergy_flags(["계란"], [cream])) == {8}  # 음식 알레르기는 외용약도 안내


def test_unchecked_allergy_inputs_and_view_notice() -> None:
    inputs = ["우유", "계란", "이부프로펜", "페니실린", "집먼지진드기", "과당불내성"]
    assert generator.unchecked_allergies(inputs) == ["우유", "집먼지진드기"]
    notice = build_allergy_notice({"child": {"allergies": ["계란", "우유"]}})
    assert notice == (
        "약을 받을 때 약사에게 계란, 우유 알레르기가 있다고 알려 주세요. "
        "앱이 확인하지 못한 알레르기예요(우유). 약사에게 꼭 알려 주세요."
    )
    assert (
        build_allergy_notice({"child": {"allergies": ["계란"]}})
        == "약을 받을 때 약사에게 계란 알레르기가 있다고 알려 주세요."
    )


# ------------------------------------------------------------------ 허가정보 붙이기 (attach_allergy_facts)


def _rx(seq: str, name: str, mid: int) -> dict[str, Any]:
    return {"medication_id": mid, "name": name, "item_seq": seq, "route": "내복"}


def test_attach_skips_lookup_without_label_allergy() -> None:
    called: list[str] = []
    meds = [_rx(BIOFLOR, "비오플250산", 4)]
    assert attach_allergy_facts(meds, ["이부프로펜", "우유"], fetch=lambda s: called.append(s)) is meds
    assert called == []


def test_attach_uses_only_same_product() -> None:
    called: list[str] = []

    def fake_fetch(seq: str) -> PermitFacts:
        called.append(seq)
        return facts(seq)

    meds = [_rx(BIOFLOR, "비오플250산", 4), {"medication_id": 8, "name": "아세트아미노펜 조제산", "route": "내복"}]
    out = attach_allergy_facts(meds, ["과당불내성"], fetch=fake_fetch)
    assert called == [BIOFLOR]
    assert out[0][ALLERGY_FACTS_KEY] == facts(BIOFLOR)
    assert out[1][ALLERGY_FACTS_KEY] is None  # 같은 제품을 못 찾음 → '확인 못 함'
    assert ALLERGY_FACTS_KEY not in meds[0]  # 원래 목록은 바꾸지 않는다


@pytest.mark.parametrize("error", [httpx.ReadTimeout("느림"), MfdsApiError("403")])
def test_fetch_facts_remembers_error_for_two_minutes(monkeypatch: pytest.MonkeyPatch, error: Exception) -> None:
    fetch = Mock(side_effect=error)
    monkeypatch.setattr(unreviewed_drug_reference, "lookup_enabled", lambda: True)
    monkeypatch.setattr(allergy_permit_facts, "_cache", {})
    monkeypatch.setattr(allergy_permit_facts, "fetch_permit_document", fetch)
    assert fetch_facts("77") is None and fetch_facts("77") is None
    fetch.assert_called_once()
    remaining = allergy_permit_facts._cache["77"][0] - time.monotonic()
    assert 115 < remaining <= allergy_permit_facts.ERROR_TTL == 120


def test_fetch_facts_without_api_uses_prefetched_label_only(monkeypatch: pytest.MonkeyPatch) -> None:
    """식약처 API를 못 쓰면 미리 받은 원문 파일의 주의사항 단락만 쓴다. 첨가제는 모른다(None) → '확인 못 함' 안내 대상."""
    doc = PermitDocument(
        "77", "테스트시럽", sections={"contraindication": "투여하지 말 것: 1) 페닐케톤뇨증 환자 2) 쇼크"}
    )
    prefetched = unreviewed_drug_reference.PrefetchedSources({"77": unreviewed_drug_reference.UnreviewedSources(doc)})
    monkeypatch.setattr(unreviewed_drug_reference, "default_prefetched", lambda: prefetched)
    monkeypatch.setattr(allergy_permit_facts, "_cache", {})
    got = fetch_facts("77")
    assert got is not None and got.excipients is None
    assert got.label_items == ("투여하지 말 것:", "1) 페닐케톤뇨증 환자", "2) 쇼크")
    assert fetch_facts("88") is None
    flags = generator.allergy_flags(
        ["페닐케톤뇨증"], [{"medication_id": 1, "name": "테스트시럽", ALLERGY_FACTS_KEY: got}]
    )
    assert flags[1].startswith("페닐케톤뇨증: 식약처 허가정보에 금기·주의로")


# ------------------------------------------------------------------ generate_guide 전체


def _fake_llm(system: str, user: str) -> dict[str, Any]:
    return {
        "summary": "오늘 처방은 약 2가지예요.",
        "medications": [
            {
                "medication_id": mid,
                "purpose": "처방받은 약",
                "how_to_give": ["정해진 양을 먹이세요."],
                "cautions": [
                    "과당불내성이 있으면 조심해서 먹여요."
                ],  # 먹어도 된다는 전제의 LLM 문장 → 코드 문장으로 바뀜
                "common_side_effects": [],
                "storage": None,
                "pharmacist_check_needed": False,
                "pharmacist_check_reason": None,
            }
            for mid in (MID[MUCOV], MID[ANYCEF])
        ],
        "home_care_picks": [],
    }


def test_generate_guide_turns_on_pharmacist_check_from_permit_info(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(allergy_permit_facts, "fetch_facts", facts)
    base = {"dose_per_time": 5, "unit": "mL", "daily_count": 3, "total_days": 3, "as_needed": False,
            "max_daily_count": None, "usage": "식후 30분", "route": "ORAL"}  # fmt: skip
    meds = [
        {**base, "medication_id": MID[MUCOV], "name": "뮤코브이시럽", "item_seq": MUCOV, "dosage_form": "SYRUP"},
        {**base, "medication_id": MID[ANYCEF], "name": "애니세프세립", "item_seq": ANYCEF, "dosage_form": "POWDER"},
    ]
    refs = {
        m["medication_id"]: f"[출처: 식약처 허가 사용상의 주의사항, 품목기준코드 {m['item_seq']}] 효능: 기침"
        for m in meds
    }
    guide = generate_guide(
        {"birth_date": "2022-01-01", "allergies": "과당불내성"},
        {"prescription_id": 1, "prescription_date": "2026-12-03", "diagnosis_user_input": "기침감기"},
        meds,
        references=refs,
        call_llm=_fake_llm,
    )
    cards = {c["medication_id"]: c for c in guide["medications"]}
    mucov, anycef = cards[MID[MUCOV]], cards[MID[ANYCEF]]
    assert mucov["pharmacist_check"]["needed"] is True
    assert mucov["pharmacist_check"]["reason"].startswith("과당불내성: 식약처 허가정보에 금기·주의로 적혀 있어요")
    assert mucov["cautions"] == ["식약처 허가정보: “과당 불내성의 유전적 소인을 가진 환자(소르비톨 함유제제에 한함)”"]
    assert anycef["pharmacist_check"] == {"needed": False, "reason": None}
    applied = next(p for p in guide["basis"]["personalization"] if p["factor"] == "알레르기")["applied"]
    assert "식약처 허가정보" in applied and "확인하지 못한" not in applied


# ------------------------------------------------------------------ PR #88 리뷰 회귀


def test_same_ingredient_allergy_is_not_hidden_by_excipient_rule() -> None:
    """리뷰 1번: ['이부프로펜', '과당불내성'] + 어린이부루펜시럽 → 약 성분 알레르기 경고가 첨가제 불내성 경고에 가려지면 안 된다.

    어린이부루펜시럽 198601920: 주성분 이부프로펜, 첨가제 D-소르비톨액. 걸린 이유는 모두 보이고(남은 문제 90)
    같은 성분(SAME_INGREDIENT_RULE)이 첨가제 규칙보다 앞에 온다.
    """
    meds = [med(KIDS_BRUFEN, ingredient="ibuprofen")]
    same_ingredient = "이부프로펜 알레르기: 같은 성분이 들어 있는 약이에요"
    fructose = "과당불내성: 첨가제에 D-소르비톨액이 있어요"
    for allergies in (["이부프로펜", "과당불내성"], ["과당불내성", "이부프로펜"], ["이부프로펜"]):
        both = len(allergies) == 2
        want = f"{same_ingredient}; {fructose}" if both else same_ingredient
        assert generator.allergy_flags(allergies, meds) == {MID[KIDS_BRUFEN]: want}
        assert generator.allergy_cautions(allergies, meds)[MID[KIDS_BRUFEN]].startswith(
            "이부프로펜 알레르기가 있다고 입력한 성분이 들어 있는 약이에요."
        )
        words = generator.allergy_hit_words(allergies, meds)
        assert set(words) == ({"이부프로펜", "과당불내성"} if both else {"이부프로펜"})
    # 과당불내성만 있으면 첨가제 규칙이 그대로 걸린다 (이유는 30자 안팎)
    assert generator.allergy_flags(["과당불내성"], meds) == {
        MID[KIDS_BRUFEN]: "과당불내성: 첨가제에 D-소르비톨액이 있어요"
    }


def _egg_llm(system: str, user: str) -> dict[str, Any]:
    return {
        "summary": "오늘 처방은 약 1가지예요.",
        "medications": [
            {
                "medication_id": 8,
                "purpose": "처방받은 약",
                "how_to_give": ["정해진 양을 먹이세요."],
                "cautions": [],
                "common_side_effects": [],
                "storage": None,
                "pharmacist_check_needed": True,
                "pharmacist_check_reason": "계란 알레르기 아이는 이 약을 피하세요",  # 참고자료에 계란이 없다
            }
        ],
        "home_care_picks": [],
    }


def test_unchecked_drug_still_drops_unsupported_llm_allergy_reason(monkeypatch: pytest.MonkeyPatch) -> None:
    """리뷰 3번: 계란 + 허가정보 없는 약 → LLM이 근거 없이 쓴 계란 이유는 지우고, 코드의 '확인 못 함' 이유는 남긴다.

    '확인 못 함'(UNCHECKED_RULE)은 걸린 것이 아니라서 drop_unsupported_allergy_reasons를 건너뛰지 않는다 (#88 전과 같게).
    """
    monkeypatch.setattr(allergy_permit_facts, "fetch_facts", facts)
    compounded = {"medication_id": 8, "name": "조제산제", "dose_per_time": 1, "unit": "포", "daily_count": 3,
                  "total_days": 3, "as_needed": False, "max_daily_count": None, "usage": "식후 30분",
                  "route": "ORAL", "dosage_form": "POWDER"}  # fmt: skip
    guide = generate_guide(
        {"birth_date": "2022-01-01", "allergies": "계란"},
        {"prescription_id": 1, "prescription_date": "2026-12-03", "diagnosis_user_input": "기침감기"},
        [compounded],
        references={8: "[출처: 식약처 허가 사용상의 주의사항, 품목기준코드 000000000] 효능: 기침"},
        call_llm=_egg_llm,
    )
    check = guide["medications"][0]["pharmacist_check"]
    assert check["needed"] is True
    assert check["reason"] == "계란: 앱이 이 약의 첨가제를 확인하지 못했어요. 약사에게 꼭 알려 주세요."


def test_rule_medication_ids_skip_notice_only() -> None:
    """drop_unsupported_allergy_reasons가 건너뛰는 약: 규칙에 걸린 약만. '확인 못 함' 안내만 붙은 약은 넣지 않는다."""
    compounded = {"medication_id": 8, "name": "조제산제", "route": "내복", "ingredient": None, ALLERGY_FACTS_KEY: None}
    meds = [compounded, med(LYSOZYME)]
    assert set(generator.allergy_flags(["계란"], meds)) == {8, MID[LYSOZYME]}
    assert generator.allergy_rule_medication_ids(["계란"], meds) == {MID[LYSOZYME]}
