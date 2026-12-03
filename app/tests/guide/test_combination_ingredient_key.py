"""복합제 이름이 단일 성분으로 잡히던 문제 (2026-12-03 후속).

이름 낱말('챔프'·'맥시부펜' 등)로 성분 하나를 고르면 감기약 복합제가 엉뚱한 성분으로 잡혔다.
  - 챔프코프액: 아세트아미노펜이 없는데 acetaminophen → 아세트아미노펜 알레르기 경고·해열제 팁이 잘못 붙음
  - 맥시부펜콜드연질캡슐: 이부프로펜이 들었는데 dexibuprofen → 이부프로펜 알레르기를 놓침
같은 제품으로 찾은 허가 품목(permit_ingredient_index.is_same_product_lookup)의 성분이 2개 이상이면 복합 key를 쓴다
(service.permit_combination_ingredient).
"""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

from app.services.guide import generator, service

RX = {"prescription_id": 1, "prescription_date": "2026-12-03", "diagnosis_user_input": "감기"}
PENICILLIN_CAUTION_WORDS = "페니실린 계열 항생제예요"


def _ingredient(name: str) -> str | None:
    return service.normalize_medication({"medication_id": 1, "name": name})["ingredient"]


def _parts(name: str) -> set[str]:
    return set((_ingredient(name) or "").split("/"))


def _quiet_llm(_system: str, user: str) -> str:
    meds = json.loads(user)["medications"]
    return json.dumps(
        {
            "summary": "오늘 처방 약을 정리했어요.",
            "medications": [
                {"medication_id": m["medication_id"], "purpose": "처방받은 약이에요.",
                 "how_to_give": ["처방대로 먹여요."], "cautions": [], "common_side_effects": [],
                 "pharmacist_check_needed": False, "pharmacist_check_reason": None}
                for m in meds
            ],
            "home_care_picks": [],
        },
        ensure_ascii=False,
    )  # fmt: skip


def _guide(allergy: str, name: str, call_llm: Callable[[str, str], str] = _quiet_llm) -> dict[str, Any]:
    med = {"medication_id": 1, "name": name, "dose_per_time": 5, "unit": "mL", "daily_count": 3, "total_days": 5,
           "route": "ORAL", "dosage_form": "시럽", "usage": "1일 3회"}  # fmt: skip
    return service.generate_guide({"birth_date": "2021-10-01", "allergies": allergy}, RX, [med], None, call_llm)


def _warned(guide: dict[str, Any], allergy: str) -> bool:
    card = guide["medications"][0]
    check = card["pharmacist_check"]
    named = bool(check["needed"] and allergy in (check["reason"] or ""))
    return named and any(f"{allergy} 알레르기" in c for c in card["cautions"])


def _tip_ids(guide: dict[str, Any]) -> set[str]:
    return {t["template_item_id"] for t in guide["with_this_medicine"]}


# ---------- 성분 key


def test_cold_combinations_keep_acetaminophen_among_other_components():
    for name in ("챔프콜드시럽", "타이레놀콜드-에스정"):
        key = _ingredient(name)
        assert key != "acetaminophen"
        assert "acetaminophen" in (key or "").split("/")


def test_champ_cough_has_no_acetaminophen():
    """챔프코프액 = dl-메틸에페드린·구아이페네신·티페피딘. '챔프'라서 아세트아미노펜으로 잡으면 안 된다."""
    assert "acetaminophen" not in _parts("챔프코프액")


def test_maxibufen_cold_is_ibuprofen_not_dexibuprofen():
    parts = _parts("맥시부펜콜드연질캡슐")
    assert "ibuprofen" in parts
    assert "dexibuprofen" not in parts


def test_single_ingredient_products_keep_name_key():
    assert _ingredient("챔프시럽") == "acetaminophen"
    assert _ingredient("부루펜시럽") == "ibuprofen"  # 허가 데이터에서 'contains'로 찾음 → 이름 key 그대로


def test_amoxicillin_clavulanate_keeps_existing_key():
    """페니실린 규칙(ALLERGY_RULES)이 이 key 문자열을 쓴다."""
    assert _ingredient("아모크라듀오시럽") == "amoxicillin/clavulanate"


def test_diluted_clavulanate_product_keeps_existing_key():
    """크라목스는 허가 성분이 '희석클라불란산'이다. 그대로 두면 'amoxicillin/희석클라불란산'이 된다."""
    assert _ingredient("크라목스듀오시럽") == "amoxicillin/clavulanate"


def test_combination_key_is_sorted_and_stable():
    """성분 이름은 허가 데이터 갱신으로 바뀔 수 있어 전체 문자열 대신 모양만 본다: 글자 순서, 성분마다 한 번, 늘 같은 값."""
    key = _ingredient("챔프콜드시럽") or ""
    parts = key.split("/")
    assert len(parts) >= 2
    assert parts == sorted(set(parts))
    assert _ingredient("챔프콜드시럽") == key


def test_combination_key_has_each_component_once():
    """아목시실린+클라불란산은 성분 표 key 문자열 그대로, 다른 성분이 더 있으면 성분마다 한 번씩."""
    assert service.combination_ingredient_key({"아목시실린", "클라불란산"}) == "amoxicillin/clavulanate"
    assert (
        service.combination_ingredient_key({"클라불란산", "아목시실린", "설박탐"}) == "amoxicillin/clavulanate/설박탐"
    )


def test_clavulanate_without_amoxicillin_does_not_add_amoxicillin():
    """테오클주(티카실린·클라불란산): '클라불란산'을 성분 표 key(amoxicillin/clavulanate)로 바꿔 나누면 아목시실린이 끼어든다."""
    assert service.combination_ingredient_key({"클라불란산", "티카실린"}) == "clavulanate/티카실린"


def test_picked_product_missing_from_permit_index_is_not_replaced_by_other_product():
    """고른 제품(item_seq)이 허가 색인에 없으면(성분 칸이 빈 품목) 보험코드·이름으로 찾은 다른 품목의 성분을 쓰지 않는다.
    drug_reference도 제품을 골랐으면 그 제품의 보험코드만 쓴다."""
    med = {"medication_id": 1, "name": "챔프콜드시럽", "item_seq": "000000000"}
    assert service.normalize_medication(med)["ingredient"] == "acetaminophen"  # 이름 key (전과 같음)


def test_brand_or_company_name_lookup_is_not_used(monkeypatch):
    """상표·회사명으로 찾은 품목(lookup의 'stem'·'contains')은 다른 회사 제품이 섞여 쓰지 않는다."""

    class FakeIndex:
        def lookup(self, _med: dict) -> tuple[frozenset[str], list, str]:
            return frozenset({"아세트아미노펜", "클로르페니라민"}), [], "stem"

    monkeypatch.setattr(service, "default_permit_index", lambda: FakeIndex())
    assert _ingredient("챔프어떤시럽") == "acetaminophen"


def test_given_ingredient_is_not_replaced():
    med = {"medication_id": 1, "name": "챔프콜드시럽", "ingredient": "acetaminophen"}
    assert service.normalize_medication(med)["ingredient"] == "acetaminophen"


# ---------- 알레르기 규칙


def test_acetaminophen_allergy_still_warns_on_champ_cold():
    assert _warned(_guide("아세트아미노펜", "챔프콜드시럽"), "아세트아미노펜")


def test_acetaminophen_allergy_does_not_warn_on_champ_cough():
    assert not _warned(_guide("아세트아미노펜", "챔프코프액"), "아세트아미노펜")


def test_ibuprofen_allergy_warns_on_maxibufen_cold():
    assert _warned(_guide("이부프로펜", "맥시부펜콜드연질캡슐"), "이부프로펜")


def test_penicillin_allergy_warns_on_amoxicillin_clavulanate():
    card = _guide("페니실린", "아모크라듀오시럽")["medications"][0]
    assert PENICILLIN_CAUTION_WORDS in card["cautions"][0]


def test_penicillin_allergy_warns_on_diluted_clavulanate_product():
    card = _guide("페니실린", "크라목스듀오시럽")["medications"][0]
    assert PENICILLIN_CAUTION_WORDS in card["cautions"][0]


def test_penicillin_allergy_warns_on_amoxicillin_sulbactam():
    """썰타목스정 = 아목시실린·설박탐피복실. 복합 key 'amoxicillin/설박탐피복실'도 페니실린 규칙에 걸려야 한다."""
    assert "amoxicillin" in _parts("썰타목스정500mg")
    card = _guide("페니실린", "썰타목스정500mg")["medications"][0]
    assert PENICILLIN_CAUTION_WORDS in card["cautions"][0]


def test_combination_allergy_key_hits_drug_key_with_extra_components():
    """아모크라주처럼 허가 성분에 '아목시실린-클라불란산'이 한 덩어리로 더 붙은 key에도 '오구멘틴' 알레르기(amoxicillin/clavulanate)가 걸린다."""
    drug = "amoxicillin/clavulanate/아목시실린-클라불란산"
    assert generator.has_allergy_ingredient(drug, "amoxicillin/clavulanate")
    assert generator.has_allergy_ingredient("amoxicillin/clavulanate/설박탐", "amoxicillin/clavulanate")
    assert not generator.has_allergy_ingredient("amoxicillin/설박탐", "amoxicillin/clavulanate")
    meds = [{"medication_id": 1, "name": "아모크라주0.6그램", "ingredient": drug}]
    assert generator.allergy_hit_words(["오구멘틴"], meds) == ["오구멘틴"]


def test_penicillin_rule_compares_each_component():
    meds = [{"medication_id": 1, "name": "썰타목스정", "ingredient": "amoxicillin/설박탐피복실"}]
    assert PENICILLIN_CAUTION_WORDS in generator.allergy_cautions(["페니실린"], meds)[1]


# ---------- 약 계열 팁


def test_champ_cold_gets_antipyretic_tips():
    assert "apap.dup" in _tip_ids(_guide("", "챔프콜드시럽"))


def test_champ_cough_gets_no_antipyretic_tips():
    assert not {"apap.dup", "apap.interval"} & _tip_ids(_guide("", "챔프코프액"))


def test_classes_of_combination_key():
    table = {"acetaminophen": "antipyretic_apap", "amoxicillin/clavulanate": "antibiotic", "amoxicillin": "antibiotic"}
    assert generator.ingredient_classes("acetaminophen/클로르페니라민", table) == ["antipyretic_apap"]
    assert generator.ingredient_classes("amoxicillin/clavulanate", table) == ["antibiotic"]
    assert generator.ingredient_classes("amoxicillin/설박탐피복실", table) == ["antibiotic"]
    assert generator.ingredient_classes(None, table) == []


def test_combination_key_does_not_change_reference_lookup():
    """drug_reference.find 5)는 약 성분 key로 문서를 찾는다. 복합 key가 생기는 약은 허가 성분을 알아서
    성분이 다른 문서는 _conflicts가 막는다 → 이름 key였을 때와 찾는 문서가 같다."""
    from app.services.guide import merge
    from app.services.guide.drug_reference import build_references_with_report

    names = [
        "챔프콜드시럽",
        "챔프코프액",
        "맥시부펜콜드연질캡슐",
        "타이레놀콜드-에스정",
        "썰타목스정500mg",
        "크라목스듀오시럽",
    ]
    new = [service.normalize_medication({"medication_id": i, "name": n}) for i, n in enumerate(names)]
    old = [{**m, "ingredient": merge.ingredient_of(m["name"])} for m in new]
    assert [m["ingredient"] for m in new] != [m["ingredient"] for m in old]

    def found(meds: list[dict]) -> list[tuple]:
        refs, report = build_references_with_report(meds)
        return [(r.method, r.key, refs.get(r.medication_id)) for r in report]

    assert found(new) == found(old)
