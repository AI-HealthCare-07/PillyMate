"""가이드 약 정보(reference) 찾기 — app/services/guide/drug_reference.py

API 서버 이미지(app/Dockerfile)에는 app/ 폴더만 들어간다. 예전에는 코드·데이터가 ai_worker/에 있어서
서버에서는 import가 실패하고 모든 약이 '참조 정보 없음'이 됐다. 그 일이 다시 생기지 않게 확인한다.
"""

import json
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from app.services.guide import drug_reference
from app.services.guide.drug_name_normalize import normalize_name
from app.services.guide.drug_reference import DrugRefIndex, Match, build_references_with_report, summarize
from app.services.guide.permit_ingredient_index import PermitIngredientIndex, PermitItem, ingredient_set
from app.services.guide.service import normalize_medication, references_for
from app.services.prescriptions import guide_inputs

APP_DIR = Path(drug_reference.__file__).resolve().parents[2]  # app/


def test_data_file_is_inside_app_folder():
    """서버 이미지에 함께 들어가려면 데이터가 app/ 안에 있어야 한다."""
    assert drug_reference.DEFAULT_PATH.is_relative_to(APP_DIR)
    assert drug_reference.DEFAULT_PATH.exists()
    assert len(DrugRefIndex().drugs) >= 21


def test_reviewed_drug_gets_reference_by_name():
    refs = references_for([normalize_medication({"medication_id": 1, "name": "비오플250산"})])
    assert refs[1].startswith("[출처: 식약처")
    assert "효능:" in refs[1]
    assert "같은 성분의 다른 제품" not in refs[1]


def test_same_ingredient_product_is_marked():
    """세토펜현탁액은 검수 문서가 없지만 같은 성분(아세트아미노펜) 문서를 쓰고, 그렇다고 표시한다."""
    meds = [normalize_medication({"medication_id": 7, "name": "세토펜현탁액(아세트아미노펜)/100(1)mL/병"})]
    refs, report = build_references_with_report(meds)
    assert report[0].method == "permit_ingredient"  # 허가 CSV로 성분이 같다고 확인함
    assert "같은 성분의 다른 제품 정보" in refs[7]


def test_unknown_drug_is_left_out():
    # 약 정보 파일에도, 허가 CSV 성분 색인에도 없는 약 (트리메부틴은 검수 문서가 생겨 '같은 성분'으로 찾아진다)
    refs = references_for([normalize_medication({"medication_id": 3, "name": "스멕타현탁액"})])
    assert refs == {}


def test_missing_data_file_warns_and_finds_nothing(tmp_path):
    with patch.object(drug_reference.logger, "warning") as warn:
        index = DrugRefIndex(tmp_path / "없음.json")
    assert index.drugs == []
    warn.assert_called_once()


@pytest.mark.parametrize(
    ("match", "expected"),
    [
        (Match(1, "x", "item_seq", same_product=True), True),
        (Match(1, "x", "exact"), True),
        (Match(1, "x", "insurance"), True),
        (Match(1, "x", "permit_item", same_product=True), True),
        (Match(1, "x", "fuzzy"), False),
        (Match(1, "x", "fuzzy", same_product=True), True),
        (Match(1, "x", "permit_ingredient"), False),
        (Match(1, "x", "permit_ingredient", same_product=True), True),
        (Match(1, "x", "ingredient"), False),
        (Match(1, "x", "none"), False),
    ],
)
def test_used_as_same_product_follows_method(match, expected):
    """같은 제품으로 쓰이는지(보관법·제품별 주의를 넣는지)는 method와 same_product로 정한다. 'none'은 문서가 없다."""
    assert match.used_as_same_product is expected


# ------------------------------------------------------------------ 허가 CSV 성분으로 연결하기


def _doc(key, item_seq, forms, status="done", **extra):
    return {
        "key": key,
        "names": [key],
        "ingredient": extra.pop("ingredient", ""),
        "dosage_forms": forms,
        "item_seq": item_seq,
        "efficacy": f"{key} 효능",
        "cautions": f"{key} 주의",
        "source": {"name": "시험"},
        "status": status,
        **extra,
    }


@pytest.fixture
def ref_index(tmp_path):
    docs = [
        _doc("챔프시럽", "11", ["시럽"]),
        _doc("챔프정", "12", ["정제"]),
        _doc("락티케어로션", "21", ["로션"], ingredient="hydrocortisone"),
        _doc("토브렉스점안액", "31", ["점안액"]),
        _doc("검수전시럽", "41", ["시럽"], status="review"),
        _doc("코대원에스시럽", "51", ["시럽"], dur_age_taboo="12세 미만 소아 금기"),
    ]
    path = tmp_path / "drug_refs.json"
    path.write_text(json.dumps({"drugs": docs}, ensure_ascii=False), encoding="utf-8")
    permit = PermitIngredientIndex(
        [
            PermitItem("11", "챔프시럽(아세트아미노펜)", ingredient_set("[M040353]아세트아미노펜"), ("111111111",)),
            PermitItem("12", "챔프정(아세트아미노펜)", ingredient_set("[M040353]아세트아미노펜"), ()),
            PermitItem("13", "세토펜현탁액(아세트아미노펜)", ingredient_set("[M040353]아세트아미노펜"), ()),
            PermitItem("21", "락티케어로션(히드로코르티손)", ingredient_set("[M040818]히드로코르티손"), ()),
            PermitItem(
                "22", "로코이드크림(히드로코르티손부티레이트)", ingredient_set("[M1]히드로코르티손부티레이트"), ()
            ),
            PermitItem("31", "토브렉스점안액(토브라마이신)", ingredient_set("[M020144]토브라마이신"), ()),
            PermitItem("32", "토브라마이신주사(토브라마이신)", ingredient_set("[M020144]토브라마이신"), ()),
            PermitItem("41", "검수전시럽(돔페리돈)", ingredient_set("[M2]돔페리돈"), ()),
            PermitItem("42", "대원돔페리돈현탁액", ingredient_set("[M2]돔페리돈"), ()),
        ]
    )
    return DrugRefIndex(path, permit=permit)


def test_same_ingredient_by_permit_data(ref_index):
    doc, m = ref_index.find({"medication_id": 1, "name": "세토펜현탁액", "dosage_form": "시럽"})
    assert (m.method, doc["key"]) == ("permit_ingredient", "챔프시럽")


def test_same_ingredient_prefers_same_dosage_form(ref_index):
    doc, _ = ref_index.find({"medication_id": 1, "name": "세토펜현탁액", "dosage_form": "정제"})
    assert doc["key"] == "챔프정"


def test_insurance_code_of_reviewed_product(ref_index):
    doc, m = ref_index.find({"medication_id": 1, "name": "모르는 이름", "insurance_code": "111111111"})
    assert (m.method, doc["key"]) == ("insurance", "챔프시럽")


def test_different_ingredient_is_not_linked_even_if_ingredient_table_says_so(ref_index):
    """성분 표가 예전처럼 'hydrocortisone'이라고 해도 허가 데이터상 성분이 다르면 연결하지 않는다."""
    med = {"medication_id": 1, "name": "로코이드크림(히드로코르티손부티레이트)", "ingredient": "hydrocortisone"}
    doc, m = ref_index.find(med)
    assert doc is None and m.method == "none"


def test_eye_drop_document_is_not_used_for_other_route(ref_index):
    med = {"medication_id": 1, "name": "토브라마이신주사(토브라마이신)", "route": "내복"}
    assert ref_index.find(med)[0] is None
    med["route"] = "외용"
    assert ref_index.find(med)[0]["key"] == "토브렉스점안액"


def test_review_status_document_is_not_used(ref_index):
    assert ref_index.find({"medication_id": 1, "name": "대원돔페리돈현탁액"})[0] is None


def test_summary_includes_dur_age_taboo(ref_index):
    doc, _ = ref_index.find({"medication_id": 1, "name": "코대원에스시럽"})
    assert "연령 금기(DUR): 12세 미만 소아 금기" in summarize(doc)


def test_guide_inputs_pass_insurance_code():
    med = SimpleNamespace(
        id=1, name="세토펜현탁액", insurance_code="649806731", dose_per_time=5, unit="mL", daily_count=3,
        total_days=3, as_needed=False, max_daily_count=None, usage="식후", route=None, dosage_form=None,
    )  # fmt: skip
    child = SimpleNamespace(birth_date=date(2024, 1, 1), weight_kg=None, allergies=None)
    rx = SimpleNamespace(
        id=1, prescription_date=None, hospital_name=None, diagnosis_user_input=None, symptom_notes=None
    )
    _, _, meds = guide_inputs(child, rx, [med])
    assert meds[0]["insurance_code"] == "649806731"


def test_picked_ingredient_decides_ingredient_key():
    """이름으로는 모르는 약이어도, 고른 제품의 성분으로 약 계열(해열제 팁·알레르기 규칙)을 정한다."""
    med = normalize_medication(
        {
            "medication_id": 1,
            "name": "우리아이해열시럽",
            "picked_ingredient": "아세트아미노펜",
            "route": "ORAL",
            "dosage_form": "SYRUP",
        }
    )
    assert med["ingredient"] == "acetaminophen"


# ------------------------------------------------------------------ 다른 제품 문서에서 제품별 정보 빼기 (A1)

AMBROXOL_ADDITIVE = "아스파탐이 들어 있어 페닐케톤뇨증이면 먹이지 않아요."


@pytest.fixture
def product_index(tmp_path):
    docs = [
        _doc("경보세파클러건조시럽", "61", ["건조시럽"], storage="빛을 피해 실온 보관해요."),
        _doc("소론도정", "71", ["정"], storage="잘 닫힌 용기에 넣어 보관해요."),
        _doc(
            "팜젠암브록솔염산염정",
            "81",
            ["정제"],
            storage="실온 보관해요.",
            product_cautions=[{"kind": "additive", "text": AMBROXOL_ADDITIVE}],
        ),
    ]
    path = tmp_path / "drug_refs.json"
    path.write_text(json.dumps({"drugs": docs}, ensure_ascii=False), encoding="utf-8")
    cefaclor, prednisolone, ambroxol = (
        ingredient_set("[M1]세파클러수화물"),
        ingredient_set("[M2]프레드니솔론"),
        ingredient_set("[M3]암브록솔염산염"),
    )
    permit = PermitIngredientIndex(
        [
            PermitItem("61", "경보세파클러건조시럽25mg/mL(세파클러수화물)", cefaclor, ()),
            PermitItem("62", "유한세파클러건조시럽(세파클러수화물)", cefaclor, ()),
            PermitItem("71", "소론도정(프레드니솔론)", prednisolone, ()),
            PermitItem("72", "다른프레드니솔론정(프레드니솔론)", prednisolone, ()),
            PermitItem("81", "팜젠암브록솔염산염정(암브록솔염산염)", ambroxol, ()),
            PermitItem("82", "뮤코펙트정(암브록솔염산염)", ambroxol, ()),
        ]
    )
    return DrugRefIndex(path, permit=permit)


def test_similar_name_of_other_company_product_drops_storage(product_index):
    """'세파클러건조시럽'이 이름 유사(fuzzy)로 다른 회사 제품 문서에 붙으면 그 제품의 보관법을 넘기지 않는다."""
    refs, report = build_references_with_report([{"medication_id": 1, "name": "세파클러건조시럽"}], product_index)
    assert report[0].method == "fuzzy"
    assert "같은 성분의 다른 제품 정보" in refs[1]
    assert "보관:" not in refs[1]


def test_same_product_found_by_permit_item_keeps_storage(product_index):
    """'소론도정5밀리그램'은 이름 정리 때문에 이름 일치로는 못 찾지만, 허가 품목의 품목기준코드로 문서를 찾아 같은 제품이다."""
    refs, report = build_references_with_report([{"medication_id": 1, "name": "소론도정5밀리그램"}], product_index)
    assert report[0].method == "permit_item"
    assert report[0].same_product
    assert "같은 성분의 다른 제품" not in refs[1]
    assert "보관: 잘 닫힌 용기에 넣어 보관해요." in refs[1]


def test_other_product_drops_product_cautions(product_index):
    refs, report = build_references_with_report(
        [{"medication_id": 1, "name": "뮤코펙트정", "dosage_form": "정제"}], product_index
    )
    assert (report[0].method, report[0].key) == ("permit_ingredient", "팜젠암브록솔염산염정")
    assert AMBROXOL_ADDITIVE not in refs[1]
    assert "보관:" not in refs[1]


def test_same_product_includes_product_cautions(product_index):
    refs, _ = build_references_with_report([{"medication_id": 1, "name": "팜젠암브록솔염산염정"}], product_index)
    assert f"주의: 팜젠암브록솔염산염정 주의 {AMBROXOL_ADDITIVE}" in refs[1]
    assert "보관: 실온 보관해요." in refs[1]


def test_real_cefaclor_prescription_gets_no_other_product_storage():
    refs = references_for([normalize_medication({"medication_id": 1, "name": "세파클러건조시럽(내복)/60(1)mL/병"})])
    assert "같은 성분의 다른 제품 정보" in refs[1]
    assert "보관:" not in refs[1]


def test_product_cautions_are_not_repeated_in_cautions():
    """제품별 주의는 cautions에서 옮긴 문장이다. 같은 문장이 두 칸에 함께 있으면 같은 제품 요약에 두 번 들어간다."""
    moved = [(d, c["text"]) for d in DrugRefIndex().drugs for c in d.get("product_cautions", [])]
    assert moved
    assert all(text not in d["cautions"] for d, text in moved)


# ------------------------------------------------------------------ S-04에서 고른 제품(item_seq)을 보험코드보다 먼저 본다


@pytest.fixture
def picked_index(tmp_path):
    """보험코드 111111111은 챔프시럽(11). 보호자는 다른 제품을 고를 수 있다."""
    docs = [
        _doc("챔프시럽", "11", ["시럽"], storage="실온 보관"),
        _doc("챔프정", "12", ["정제"], storage="냉장 보관"),
    ]
    path = tmp_path / "drug_refs.json"
    path.write_text(json.dumps({"drugs": docs}, ensure_ascii=False), encoding="utf-8")
    acetaminophen = ingredient_set("[M040353]아세트아미노펜")
    permit = PermitIngredientIndex(
        [
            PermitItem("11", "챔프시럽(아세트아미노펜)", acetaminophen, ("111111111",)),
            PermitItem("12", "챔프정(아세트아미노펜)", acetaminophen, ("222222222",)),
            PermitItem("13", "세토펜현탁액(아세트아미노펜)", acetaminophen, ("333333333",)),
        ]
    )
    return DrugRefIndex(path, permit=permit)


def test_picked_product_wins_over_ocr_insurance_code(picked_index):
    """OCR 보험코드는 챔프시럽인데 보호자가 챔프정을 고르면 문서도 챔프정 (성분과 같은 제품 기준)."""
    med = {"medication_id": 1, "name": "챔프시럽", "insurance_code": "111111111", "item_seq": "12"}
    refs, report = build_references_with_report([med], picked_index)
    assert (report[0].method, report[0].key, report[0].same_product) == ("item_seq", "챔프정", True)
    assert "보관: 냉장 보관" in refs[1]  # 같은 제품이라 보관법이 들어간다
    assert "실온 보관" not in refs[1]


def test_ocr_insurance_code_of_other_product_is_skipped_when_picked(picked_index):
    """고른 제품(세토펜) 문서가 없으면 OCR 보험코드의 다른 제품(챔프시럽) 문서를 '같은 제품'으로 쓰지 않는다."""
    med = {"medication_id": 1, "name": "세토펜현탁액", "insurance_code": "111111111", "item_seq": "13"}
    refs, report = build_references_with_report([med], picked_index)
    assert report[0].method != "insurance"
    assert not report[0].same_product
    assert "같은 성분의 다른 제품 정보" in refs[1]
    assert "보관:" not in refs[1]


def test_insurance_code_of_picked_product_is_still_used(picked_index):
    """고른 제품과 같은 제품의 보험코드면 그대로 쓴다 (문서가 고른 제품과 같을 때)."""
    med = {"medication_id": 1, "name": "모르는 이름", "insurance_code": "111111111", "item_seq": "11"}
    _, report = build_references_with_report([med], picked_index)
    assert (report[0].method, report[0].key) == ("item_seq", "챔프시럽")


def test_same_name_but_other_product_than_picked_is_marked(picked_index):
    """이름은 챔프시럽 문서와 같지만 보호자가 세토펜(13)을 골랐으면 '다른 제품'으로 요약한다."""
    med = {"medication_id": 1, "name": "챔프시럽", "item_seq": "13"}
    refs, report = build_references_with_report([med], picked_index)
    assert report[0].method != "exact"
    assert not report[0].same_product
    assert "보관:" not in refs[1]


def test_without_picked_product_insurance_code_works_as_before(picked_index):
    med = {"medication_id": 1, "name": "모르는 이름", "insurance_code": "111111111"}
    refs, report = build_references_with_report([med], picked_index)
    assert (report[0].method, report[0].key) == ("insurance", "챔프시럽")
    assert "보관: 실온 보관" in refs[1]


# --- 같은 성분 문서가 여럿일 때 같은 제품 먼저 (M3 13-4절 bag3_16 풀미코트터부헬러) ---


def test_unit_symbols_are_removed_from_name():
    """'㎍'·'㎎'·'㎖' 한 글자 단위도 함량으로 보고 뗀다."""
    assert normalize_name("풀미코트터부헬러200㎍") == "풀미코트터부헬러"
    assert normalize_name("풀미코트터부헬러200㎍/dose") == "풀미코트터부헬러dose"
    assert normalize_name("어떤시럽5㎎/㎖") == "어떤시럽"
    assert normalize_name("풀미코트터부헬러200mcg") == normalize_name("풀미코트터부헬러200㎍")


def test_corrected_bag_name_of_turbuhaler_gets_turbuhaler_document():
    """OCR 교정 뒤 약봉투 이름 '풀미코트터부헬러200㎍'(제형 흡입제)이 레스퓰 문서가 아니라 터부헬러 문서에 붙는다."""
    med = normalize_medication(
        {"medication_id": 1, "name": "풀미코트터부헬러200㎍", "dosage_form": "ETC", "route": "EXTERNAL"}
    )
    doc, m = DrugRefIndex(permit=drug_reference.default_permit_index()).find(med)
    assert doc["key"] == "풀미코트터부헬러200㎍/dose"
    assert m.method == "exact"


@pytest.fixture
def inhaler_index(tmp_path):
    docs = [_doc("흡입액문서", "61", ["흡입제"]), _doc("분말흡입기문서", "62", ["터부헬러"])]
    path = tmp_path / "drug_refs.json"
    path.write_text(json.dumps({"drugs": docs}, ensure_ascii=False), encoding="utf-8")
    permit = PermitIngredientIndex(
        [
            PermitItem("61", "부데흡입액(부데소니드)", ingredient_set("[M3]부데소니드"), ()),
            PermitItem("62", "부데분말(부데소니드)", ingredient_set("[M3]부데소니드"), ()),
        ]
    )
    return DrugRefIndex(path, permit=permit)


def test_same_product_document_is_found_by_permit_item_before_dosage_form(inhaler_index):
    """제형 '흡입제'가 흡입액 문서와 같아도, 허가 품목이 같은 분말 흡입기 문서를 품목기준코드로 먼저 쓴다."""
    doc, m = inhaler_index.find({"medication_id": 1, "name": "부데분말", "dosage_form": "흡입제"})
    assert (m.method, doc["key"], m.same_product) == ("permit_item", "분말흡입기문서", True)


def test_same_ingredient_without_known_product_still_uses_dosage_form(inhaler_index):
    """같은 제품을 모르면 예전처럼 제형이 같은 문서."""
    doc, m = inhaler_index.find({"medication_id": 1, "name": "모르는흡입약(부데소니드)", "dosage_form": "흡입제"})
    assert doc["key"] == "흡입액문서"
    assert not m.same_product


# ------------------------------------------------------------------ 이름 일치는 허가 품목을 확인하고, 아니면 품목기준코드로 찾기


@pytest.fixture
def tamiflu_index(tmp_path):
    """30mg 문서(함량 붙은 별칭 '타미플루캡슐30mg')와 75mg 문서. 45mg 문서는 없다."""
    docs = [
        _doc("타미플루캡슐30밀리그램", "30", ["캡슐"], names=["타미플루캡슐30mg"], storage="30mg 보관"),
        _doc("타미플루캡슐75밀리그램", "75", ["캡슐"], storage="75mg 보관"),
    ]
    path = tmp_path / "drug_refs.json"
    path.write_text(json.dumps({"drugs": docs}, ensure_ascii=False), encoding="utf-8")
    oseltamivir = ingredient_set("[M1]인산오셀타미비르")
    permit = PermitIngredientIndex(
        [PermitItem(seq, f"타미플루캡슐{seq}밀리그램(인산오셀타미비르)", oseltamivir, ()) for seq in ("30", "45", "75")]
    )
    return DrugRefIndex(path, permit=permit)


@pytest.fixture
def unknown_name_index(tmp_path):
    """허가 CSV 없이 이름으로만 찾는 색인 (허가 CSV가 모르는 이름과 같다)."""
    path = tmp_path / "drug_refs.json"
    docs = [_doc("가상점안액0.02%", None, ["점안액"], storage="가상 보관")]
    path.write_text(json.dumps({"drugs": docs}, ensure_ascii=False), encoding="utf-8")
    return DrugRefIndex(path)


def test_name_with_strength_gets_document_of_that_strength(tamiflu_index):
    refs, report = build_references_with_report([{"medication_id": 1, "name": "타미플루캡슐75mg"}], tamiflu_index)
    assert (report[0].method, report[0].key) == ("permit_item", "타미플루캡슐75밀리그램")
    assert "보관: 75mg 보관" in refs[1]


def test_other_strength_without_document_is_other_product_of_same_ingredient(tamiflu_index):
    refs, report = build_references_with_report([{"medication_id": 1, "name": "타미플루캡슐45mg"}], tamiflu_index)
    assert report[0].method == "permit_ingredient"
    assert not report[0].used_as_same_product
    assert "같은 성분의 다른 제품 정보" in refs[1]
    assert "보관:" not in refs[1]


def test_name_without_strength_and_several_items_is_other_product(tamiflu_index):
    refs, report = build_references_with_report([{"medication_id": 1, "name": "타미플루캡슐"}], tamiflu_index)
    assert report[0].method == "permit_ingredient"
    assert "보관:" not in refs[1]


def test_name_unknown_to_permit_with_other_strength_is_not_same_product(unknown_name_index):
    refs, report = build_references_with_report([{"medication_id": 1, "name": "가상점안액0.1%"}], unknown_name_index)
    assert report[0].method == "fuzzy"  # 함량이 부딪쳐 exact 거절 → 같은 키라 점수 1.0 fuzzy
    assert not report[0].used_as_same_product
    assert "보관:" not in refs[1]


def test_name_unknown_to_permit_keeps_exact_when_strength_agrees(unknown_name_index):
    refs, report = build_references_with_report([{"medication_id": 1, "name": "가상점안액0.02%"}], unknown_name_index)
    assert report[0].method == "exact"
    assert "보관: 가상 보관" in refs[1]


@pytest.fixture
def mixed_index(tmp_path):
    """이름은 같은 키가 되지만 성분이 다른 품목, 허가 품목명에만 함량이 있는 문서."""
    docs = [
        _doc("가나시럽", "91", ["시럽"], storage="가나시럽 보관"),
        _doc("다라점안액", "95", ["점안액"], names=["다라점안액", "다라안약"], storage="다라 보관"),
    ]
    path = tmp_path / "drug_refs.json"
    path.write_text(json.dumps({"drugs": docs}, ensure_ascii=False), encoding="utf-8")
    permit = PermitIngredientIndex(
        [
            PermitItem("91", "가나시럽(성분가)", ingredient_set("[M1]성분가"), ()),
            PermitItem("92", "가나시럽5밀리그램(성분나)", ingredient_set("[M2]성분나"), ()),
            PermitItem("95", "다라점안액0.3%(성분다)", ingredient_set("[M3]성분다"), ()),
        ]
    )
    return DrugRefIndex(path, permit=permit)


def test_rejected_name_match_of_other_ingredient_is_not_used(mixed_index):
    """이름이 같아 거절된 문서라도 성분이 다르면 '같은 성분의 다른 제품'으로도 붙이지 않는다 (다른 약 성분이 채워지지 않게)."""
    refs, report = build_references_with_report([{"medication_id": 1, "name": "가나시럽5mg"}], mixed_index)
    assert report[0].method == "none"
    assert refs == {}


def test_strength_conflict_with_permit_item_name_is_not_same_product(mixed_index):
    """허가 CSV가 모르는 이름이 함량 없는 문서 key와 맞아도, 문서 허가 품목명의 함량(0.3%)과 부딪치면 같은 제품이 아니다."""
    refs, report = build_references_with_report([{"medication_id": 1, "name": "다라안약0.1%"}], mixed_index)
    assert not report[0].used_as_same_product
    assert "보관:" not in refs[1]


# ------------------------------------------------------------------ 이름·보험코드 불일치 (OCR이 다른 제품을 가리킴)
AMOX_CLAV = "[M1]아목시실린|[M2]클라불란산칼륨"


@pytest.fixture
def mismatch_index(tmp_path):
    """보험코드 '200000001'은 A시럽, 이름 'B건조시럽'은 다른 제품. C정은 성분이 다른 약."""
    docs = [
        _doc("A시럽", "201", ["시럽"], storage="1~25℃에 보관해요.", insurance_codes=["200000001"]),
        _doc("C정", "203", ["정제"], storage="실온 보관해요.", insurance_codes=["200000003"]),
    ]
    path = tmp_path / "drug_refs.json"
    path.write_text(json.dumps({"drugs": docs}, ensure_ascii=False), encoding="utf-8")
    permit = PermitIngredientIndex(
        [
            PermitItem("201", "A시럽(아목시실린·클라불란산칼륨)", ingredient_set(AMOX_CLAV), ("200000001",)),
            PermitItem("202", "B건조시럽(아목시실린·클라불란산칼륨)", ingredient_set(AMOX_CLAV), ("200000002",)),
            PermitItem("203", "C정(세티리진)", ingredient_set("[M3]세티리진염산염"), ("200000003",)),
        ]
    )
    return DrugRefIndex(path, permit=permit)


def test_code_name_mismatch_same_ingredient_is_other_product_without_storage(mismatch_index):
    """이름(B)과 보험코드(A 제품)가 다르면 A 문서를 같은 제품으로 쓰지 않는다. 성분이 같으니 '다른 제품'으로만, 보관법 뺌."""
    med = {"medication_id": 1, "name": "B건조시럽", "insurance_code": "200000001", "dosage_form": "시럽"}
    ingredients, items, how = mismatch_index.permit.lookup(med)
    assert how == "code_name_mismatch" and items == [] and ingredients == ingredient_set(AMOX_CLAV)
    refs, report = build_references_with_report([med], mismatch_index)
    assert report[0].method == "permit_ingredient" and not report[0].used_as_same_product
    assert "같은 성분의 다른 제품" in refs[1] and "보관:" not in refs[1] and "1~25℃" not in refs[1]


def test_code_name_mismatch_different_ingredient_attaches_nothing(mismatch_index):
    """두 제품의 성분이 다르면 어느 쪽 문서도 붙이지 않는다 (같은 성분 근거가 없으므로)."""
    med = {"medication_id": 1, "name": "B건조시럽", "insurance_code": "200000003", "dosage_form": "시럽"}
    ingredients, _, how = mismatch_index.permit.lookup(med)
    assert how == "code_name_mismatch" and ingredients is None
    refs, report = build_references_with_report([med], mismatch_index)
    assert report[0].method == "none" and 1 not in refs


@pytest.mark.parametrize(
    "med",
    [
        {"name": "A시럽", "insurance_code": "200000001"},  # 이름과 보험코드가 같은 제품
        {"name": "A시럽(아목시실린·클라불란산칼륨)", "insurance_code": "200000001"},
        {"name": "모르는이름시럽", "insurance_code": "200000001"},  # 허가 색인에 없는 이름은 판단하지 않음
        {"name": "B건조시럽", "insurance_code": "200000001", "item_seq": "201"},  # 보호자가 고른 제품이 먼저
    ],
)
def test_code_name_mismatch_is_not_flagged_when_name_agrees_or_is_unknown(mismatch_index, med):
    med = {"medication_id": 1, "dosage_form": "시럽", **med}
    assert mismatch_index.permit.lookup(med)[2] != "code_name_mismatch"
    doc, m = mismatch_index.find(med)
    assert doc["key"] == "A시럽" and m.used_as_same_product


def test_code_name_mismatch_turns_on_pharmacist_check():
    from app.services.guide.service import CODE_NAME_MISMATCH_REASON, require_pharmacist_check

    guide = {"medications": [{"medication_id": 1, "pharmacist_check": {"needed": False, "reason": None}}]}
    out = require_pharmacist_check(guide, {1}, CODE_NAME_MISMATCH_REASON)
    assert out["medications"][0]["pharmacist_check"] == {"needed": True, "reason": CODE_NAME_MISMATCH_REASON}
    assert len(CODE_NAME_MISMATCH_REASON) <= 80


@pytest.mark.parametrize(
    ("name", "mismatch"),
    [
        ("아목시실린클라불란산네오시럽", False),  # 성분명 처방: 이름 속 성분이 보험코드 제품과 같다 → 보험코드 그대로
        ("아목시실린시럽", False),  # 복합제 성분 일부만 적힌 이름은 모순이 아니다
        ("세티리진시럽", True),  # 이름 속 성분(세티리진)이 보험코드 제품(아목시실린·클라불란산)과 관련 없음
        ("알수없는시럽", False),  # 이름에서 성분을 알 수 없으면 판단하지 않는다 (이름 유사도로 막지 않음)
    ],
)
def test_name_unknown_to_permit_is_checked_by_ingredients_in_name(mismatch_index, name, mismatch):
    med = {"medication_id": 1, "name": name, "insurance_code": "200000001", "dosage_form": "시럽"}
    ingredients, _, how = mismatch_index.permit.lookup(med)
    assert (how == "code_name_mismatch") is mismatch
    refs, report = build_references_with_report([med], mismatch_index)
    if mismatch:
        assert ingredients is None and 1 not in refs  # 어느 제품 정보도 붙이지 않는다
    else:
        assert report[0].method == "insurance" and "1~25℃" in refs[1]


# 허가 목록에 없는 이름의 성분 비교: 허가 데이터의 표기 흔들림·염 낱말 순서·숫자 괄호로 정상 처방을 막지 않는다
@pytest.mark.parametrize(
    ("a", "b"),
    [
        ("아테놀올", "아테놀롤"),  # 한 글자 표기 차이
        ("모메타손푸로에이트", "모메타손프로에이트"),
        ("베실산암로디핀", "암로디핀베실산염"),  # 염 낱말 앞뒤
        ("에스오메프라졸마그네슘", "에스오메프라졸장용코팅펠렛22.85%"),
        ("디클로페낙베타디메틸아미노에탄올", "디클로페낙β-디메틸아미노에탄올"),  # 그리스 문자
        ("글리클라짓", "글리클라지드"),  # -ide의 두 가지 한글 표기
    ],
)
def test_spelling_variants_of_same_ingredient_are_related(a, b):
    from app.services.guide.permit_ingredient_index import _ingredients_related

    assert _ingredients_related(frozenset([a]), frozenset([b]))


@pytest.mark.parametrize(
    ("a", "b"), [("세티리진", "아목시실린"), ("세파클러", "세프락솔"), ("이부프로펜", "아세트아미노펜")]
)
def test_different_ingredients_stay_unrelated(a, b):
    from app.services.guide.permit_ingredient_index import _ingredients_related

    assert not _ingredients_related(frozenset([a]), frozenset([b]))


def _unknown_name_index():
    return PermitIngredientIndex(
        [
            PermitItem("301", "태극팜시클로버정(팜시클로비르)", ingredient_set("[M1]팜시클로비르"), ("300000001",)),
            PermitItem(
                "302", "다파정(다파글리플로진프로판디올수화물)", ingredient_set("[M2]다파글리플로진"), ("300000002",)
            ),
            PermitItem("303", "메트정(메트포르민염산염)", ingredient_set("[M3]메트포르민염산염"), ("300000003",)),
        ]
    )


def test_unknown_name_with_brand_spelling_follows_insurance_code():
    """허가 목록에 없는 이름의 성분 낱말('팜시클로버')이 보험코드 품목 이름에 있으면 같은 상표로 보고 보험코드를 따른다."""
    med = {"medication_id": 1, "name": "새한팜시클로버정", "insurance_code": "300000001"}
    assert _unknown_name_index().lookup(med)[2] == "code"


def test_unknown_combo_name_with_single_ingredient_code_is_mismatch():
    """이름이 말하는 성분(메트포르민)이 보험코드 품목(다파글리플로진 단일제)에 없으면 어느 제품 정보도 쓰지 않는다."""
    med = {"medication_id": 1, "name": "새한다파메트정(다파글리플로진, 메트포르민)", "insurance_code": "300000002"}
    ingredients, _, how = _unknown_name_index().lookup(med)
    assert how == "code_name_mismatch" and ingredients is None


def test_number_in_bracket_is_not_an_ingredient_in_name(mismatch_index):
    assert mismatch_index.permit.ingredients_in_name("대한포도당주사액(5%)") is None or "5%" not in (
        mismatch_index.permit.ingredients_in_name("대한포도당주사액(5%)") or ()
    )
