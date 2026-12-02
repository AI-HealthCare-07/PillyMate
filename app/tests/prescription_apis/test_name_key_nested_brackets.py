"""허가 품목명의 중첩 괄호 — name_key가 바깥 닫는 괄호를 남겨 정상 조합을 보험코드 불일치로 보던 문제.

'크라맥스정625밀리그램(아목시실린-클라불란산칼륨(4:1))'의 이름 키가 '크라맥스정)'가 되어, OCR 이름 '크라맥스정625밀리그램'
(키 '크라맥스정')과 다른 제품으로 보였다(name_review = required / code_conflict, 약 정보·약효 조회에서 보험코드도 빠짐).
실제 허가정보(app/data/drug_permit.csv)로 확인한다.
"""

from types import SimpleNamespace

import pytest

from app.services.guide import permit_ingredient_index as permit
from app.services.guide.permit_ingredient_index import name_key
from app.services.ocr_snapshot import insurance_code_for_lookup, name_review

CRAMAX_625_CODE = "643203210"  # 크라맥스정625밀리그램(아목시실린-클라불란산칼륨(4:1))


@pytest.fixture(autouse=True)
def real_permit_index():
    permit.default_permit_index.cache_clear()
    if not permit.DRUG_DATA_PATH.exists():
        pytest.skip("허가정보 파일이 없어요.")
    yield
    permit.default_permit_index.cache_clear()


@pytest.mark.parametrize(
    ("name", "key"),
    [
        ("크라맥스정625밀리그램(아목시실린-클라불란산칼륨(4:1))", "크라맥스정"),  # 중첩 괄호
        ("타치온정50밀리그램(글루타티온(환원형))", "타치온정"),
        ("명인할로페리돌정10밀리그램(수출명:로펠-엠정(할로페리돌))", "명인할로페리돌정"),
        ("아목크라네오시럽(아목시실린-클라불란산칼륨(14:1)", "아목크라네오시럽"),  # 닫는 괄호가 빠진 허가 품목명
        # 지금까지와 같은 결과
        ("크라맥스정625밀리그램", "크라맥스정"),
        ("소론도정5밀리그램(프레드니솔론)/1정", "소론도정"),
        ("챔프시럽(아세트아미노펜) 32mg/mL", "챔프시럽"),
        ("풀미코트레스퓰분무용현탁액0.5mg/2ml(부데소니드)", "풀미코트레스퓰분무용현탁액"),
        ("", ""),
        (None, ""),
    ],
)
def test_name_key_removes_nested_brackets(name, key):
    assert name_key(name) == key


def medication(name: str, code: str | None) -> SimpleNamespace:
    snapshot = {"name": name, "name_before_correction": None, "insurance_code": code}
    return SimpleNamespace(name=name, insurance_code=code, ocr_value_snapshot=snapshot)


def test_cramax_625_with_its_code_is_not_a_conflict():
    med = medication("크라맥스정625밀리그램", CRAMAX_625_CODE)

    assert name_review(med) == ("none", None)
    assert insurance_code_for_lookup(med) == CRAMAX_625_CODE  # 약 정보·약효 조회에 코드를 그대로 쓴다


def test_cramax_other_strength_with_625_code_is_still_a_conflict():
    """같은 상표라도 함량이 다르면 같은 제품으로 보지 않는다."""
    med = medication("크라맥스정375밀리그램", CRAMAX_625_CODE)

    assert name_review(med) == ("required", "code_conflict")
    assert insurance_code_for_lookup(med) is None


def test_other_drug_with_cramax_code_is_still_a_conflict():
    med = medication("맥시부펜시럽", CRAMAX_625_CODE)

    assert name_review(med) == ("required", "code_conflict")
    assert insurance_code_for_lookup(med) is None
