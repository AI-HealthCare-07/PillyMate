"""허가 원문 '신중히 투여할 것' 단락 (2026-12-17, 소아 6차 S4).

전에는 단락을 고르는 PICK에 신중 투여가 없어, 세프디니르 허가 원문의 '페니실린계 항생물질에 과민반응의 병력이 있는 환자'가
검수 문서·알레르기 확인에 빠졌다. 이 단락은 알레르기·기저질환 확인에만 쓰고 LLM 요약·챗봇에는 아직 넣지 않는다.
"""

from __future__ import annotations

import pytest

from app.services.guide import allergy_class_label as acl
from app.services.guide import drug_reference as dr
from app.services.guide import permit_document_sections as ps
from app.services.guide import unreviewed_drug_reference as udr
from app.services.guide.important_info_selection import articles_of
from app.services.guide.permit_document_sections import PermitDocument

CAREFUL = (
    "2. 다음 환자에는 신중히 투여할 것.: 1) 페니실린계 항생물질에 과민반응의 병력이 있는 환자"
    "(페니실린에 이상반응 병력이 있는 환자의 10 %에서 교차적 과민반응이 일어날 수 있다.) "
    "2) 본인 또는 부모, 형제가 기관지 천식, 발진, 두드러기 등의 알레르기 증상을 일으키기 쉬운 체질인 환자"
)


@pytest.mark.parametrize(
    "title, cat",
    [
        ("2. 다음 환자에는 신중히 투여할 것.", "careful"),
        ("다음과 같은 사람은 이 약을 복용하기 전에 의사, 치과의사, 약사와 상의할 것", "careful"),
        # 예전에 다른 분류로 고르던 단락은 그대로 (careful은 PICK 맨 끝)
        ("1. 경고", "warning"),
        ("1. 다음 환자에는 투여하지 말 것.", "contraindication"),
        ("7. 소아에 대한 투여", "child"),
        ("다음과 같은 경우 이 약의 복용을 즉각 중지하고 의사 또는 약사와 상의할 것", "stop_signs"),
        ("상호작용", None),
    ],
)
def test_careful_title_category(title: str, cat: str | None) -> None:
    assert ps.category_of(title) == cat


def test_llm_summary_articles_skip_careful_section() -> None:
    """LLM 요약에 들어가는 단락은 신중 투여 단락이 생기기 전과 같다."""
    base = {"contraindication": "1. 다음 환자에는 투여하지 말 것.: 1) 이 약에 과민반응 환자"}
    assert articles_of({**base, "careful": CAREFUL}, "세프디어세립") == articles_of(base, "세프디어세립")


def _prefetched(sections: dict[str, str]) -> udr.PrefetchedSources:
    doc = PermitDocument("200709156", "세프디어세립(세프디니르)", "", sections)
    return udr.PrefetchedSources({"200709156": udr.UnreviewedSources(doc, "")})


MED = {"medication_id": 1, "name": "세프디어세립", "item_seq": "200709156", "route": "ORAL", "dosage_form": "세립"}


@pytest.fixture
def no_reviewed_doc(monkeypatch: pytest.MonkeyPatch) -> None:
    """검수 문서(애니세프세립)를 쓰지 않고 허가 원문 길로 가게 한다."""
    idx = dr._default_index()
    monkeypatch.setattr(dr, "_default_index", lambda: idx)
    monkeypatch.setattr(idx, "find", lambda m: (None, type("M", (), {"method": "none"})()))
    acl._label_items.cache_clear()
    yield
    acl._label_items.cache_clear()


def test_penicillin_allergy_hits_permit_careful_item(monkeypatch: pytest.MonkeyPatch, no_reviewed_doc: None) -> None:
    monkeypatch.setattr(udr, "default_prefetched", lambda: _prefetched({"careful": CAREFUL}))
    it = acl.class_hit("페니실린", MED)
    assert it is not None and it["kind"] == "주의" and it["source"] == "허가 원문 200709156"
    assert it["text"].startswith("페니실린계 항생물질에 과민반응의 병력")  # 머리말 줄이 아니라 항목
    _, rule = acl._class_rule("페니실린", it, ["페니실린"], MED)
    assert rule.caution.startswith("등록한 페니실린 알레르기와 관련된 주의가 식약처 허가정보에 있어요")
    assert rule.why == "식약처 허가정보에 주의로 적혀 있어요"


def test_without_careful_section_penicillin_is_not_hit(monkeypatch: pytest.MonkeyPatch, no_reviewed_doc: None) -> None:
    """신중 투여 단락이 없는 예전 파일이면 예전처럼 걸리지 않는다 (짐작하지 않음)."""
    monkeypatch.setattr(
        udr, "default_prefetched", lambda: _prefetched({"contraindication": "1) 이 약에 과민반응 환자"})
    )
    assert acl.class_hit("페니실린", MED) is None


def test_liver_disease_word_is_not_seizure() -> None:
    """'간질환'은 간 질환이지 경련(간질)이 아니다. 신중 투여 단락에 '간질환 환자'가 많아 잘못 걸리던 것 (12-17)."""
    import re

    assert not re.search(acl.DZ["경련"], "간질환 환자 또는 간질환의 병력이 있는 환자")
    assert re.search(acl.DZ["경련"], "간질 환자")
    assert re.search(acl.DZ["간 질환"], "간질환 환자")


def test_careful_heading_is_stripped_from_quote() -> None:
    assert acl.HEAD_RE.sub("", "다음 환자에는 신중히 투여할 것.: 간장애 또는 신부전 환자") == "간장애 또는 신부전 환자"
    assert acl.HEAD_RE.sub("", "다음 환자에는 투여하지 말 것: 이 약 과민") == "이 약 과민"
