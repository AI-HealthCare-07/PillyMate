"""청소년(만 13세 이상)에게만 나가는 안내: 연결표 min_age_years, 문서별 focus, 템플릿의 청소년 문장."""

import json

import pytest

from app.services.guide.generator import TEMPLATE_DIR
from app.services.guide.kdca_doc_map import doc_for_sn, docs_for, docs_from_text, load_map
from app.services.guide.kdca_home_care import docs_by_name, kdca_home_care_template, load_prefetched

TEEN_ONLY = {
    "R51": [5830, 6615],
    "G442": [5830, 6615],
    "K297": [6777],
    "K21": [2057],
    "R55": [5853],
    "M545": [3796],
}
# 문서는 어린아이에게도 쓰지만 덧붙는 청소년 문서는 만 13세부터
TEEN_EXTRA = {"L700": (6969, 6622), "E669": (6886, 6620)}
NEVER = ("술", "금주", "피임", "자궁내", "소금", "보조기", "제산제", "담배를")


def sns(code: str, age: int | None) -> list[int]:
    return [d.sn for d in docs_for([code], age)]


def texts(code: str, age: int) -> list[str]:
    tpl = kdca_home_care_template({"diagnosis_extracted": code}, age * 12) or {"sections": []}
    return [i["text"] for s in tpl["sections"] for i in s["items"]]


@pytest.mark.parametrize("code", TEEN_ONLY)
def test_teen_documents_start_at_thirteen(code):
    assert sns(code, 12) == []
    assert sns(code, None) == []  # 나이를 모르면 나이 조건 문서는 쓰지 않는다
    assert sns(code, 13) == sns(code, 18) == TEEN_ONLY[code]


@pytest.mark.parametrize("code", TEEN_EXTRA)
def test_extra_teen_document_is_added_at_thirteen(code):
    base, extra = TEEN_EXTRA[code]
    assert sns(code, 12) == [base]
    assert sns(code, 13) == [base, extra]


@pytest.mark.parametrize("code", [*TEEN_ONLY, *TEEN_EXTRA, "N944", "N946"])
def test_teen_sentences_exist_and_have_no_adult_advice(code):
    got = texts(code, 15)
    assert len(got) >= 3
    assert [t for t in got for w in NEVER if w in t] == []


def test_each_document_uses_its_own_focus():
    caffeine = doc_for_sn(6615)
    headache = doc_for_sn(5830)
    assert caffeine and headache and caffeine.include != headache.include
    assert any("카페인 최대 일일 섭취 권고량" in t for t in texts("R51", 15))


def test_scoliosis_and_amenorrhea_stay_unlinked():
    # 척추측만증 문서는 '보조기 22시간'뿐이라 보조기가 필요 없는 아이에게도 나간다
    assert {load_map()[c]["match"] for c in ("M41", "N91", "N92")} == {"none"}
    assert sns("N911", 15) == []


@pytest.mark.parametrize("code", ["N913", "N914", "N915", "N921", "N922", "N925", "N926"])
def test_irregular_or_heavy_period_codes_stay_unlinked(code):
    """6613·6620에서 고른 문장이 '극단적인 다이어트…' 같은 원인 짐작뿐이라 연결하지 않는다 (#238 리뷰)."""
    assert sns(code, 12) == sns(code, 15) == []
    assert texts(code, 15) == []


@pytest.mark.parametrize(("name", "sn"), [("월경통", 5698), ("요통", 3796)])
def test_feverless_teen_documents_keep_the_fever_document(name, sn):
    """월경통·요통은 열이 나는 병이 아니다. 문서를 연결해도 '월경통, 열'의 발열 문서는 그대로 나간다."""
    assert [d.sn for d in docs_by_name(f"{name}, 열", 15, False, load_prefetched())] == [sn, 6951]


def test_migraine_does_not_pick_the_headache_document():
    pre = load_prefetched()
    assert [d.sn for d in docs_by_name("편두통", 15, False, pre)] == [6557]
    assert set(docs_from_text("편두통, 두통", pre)) >= {6557, 5830}  # 둘 다 적으면 둘 다 찾는다


@pytest.mark.parametrize(
    "name, item_id",
    [
        ("dermatitis", "derm.teen.cosmetics_share"),
        ("dermatitis", "derm.teen.cosmetics_stop"),
        ("conjunctivitis", "conj.teen.lens"),
    ],
)
def test_template_teen_items_are_only_for_teens(name, item_id):
    from app.services.guide.generator import usable

    tpl = json.loads((TEMPLATE_DIR / f"DATA-REF-006_{name}.json").read_text(encoding="utf-8"))
    item = next(i for s in tpl["sections"] for i in s["items"] if i["id"] == item_id)
    assert not usable(item, 155)
    assert usable(item, 156) and usable(item, 227)
    assert item["source"] in tpl["sources"]
