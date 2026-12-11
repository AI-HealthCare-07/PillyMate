"""질병분류기호 → 질병관리청 문서 번호 연결표 (app/data/kcd_kdca_map.json)."""

import json

import pytest

from app.services.diagnosis_code_names import inherit_blocked, load_no_inherit_codes
from app.services.guide.kdca_doc_map import MAP_PATH, docs_for, load_map


def sns(codes, age=9, allergy=False):
    return [d.sn for d in docs_for(codes, age, allergy)]


def test_map_file_is_valid():
    raw = json.loads(MAP_PATH.read_text(encoding="utf-8"))["entries"]
    codes = [e["code"] for e in raw]
    assert len(codes) == len(set(codes))
    for e in raw:
        assert e["match"] in {"exact", "broader", "conditional", "none"}
        assert (e["match"] == "none") == (not e["docs"])
        if e["match"] == "conditional":
            assert all(d.get("when") for d in e["docs"])


def test_exact_and_prefix_lookup():
    assert sns(["H00"]) == [5265]  # 다래끼 (앱 테스트: 생활 습관이 비던 병)
    assert sns(["H001"]) == [5265]  # 세부 코드는 앞 세 자리로
    assert sns(["K5900"]) == [5722]  # 변비는 성인 문서 대신 아기·소아 대변 문서


def test_none_and_unknown_codes_give_nothing():
    assert sns(["R10", "J20", "Z00"]) == []


def test_age_condition_croup():
    assert sns(["J04"], age=4) == [5727]
    assert sns(["J04"], age=9) == []
    assert sns(["J04"], age=None) == []  # 나이를 모르면 나이 조건 문서는 쓰지 않는다


def test_allergy_condition_conjunctivitis():
    assert sns(["H10"], allergy=True) == [5266]
    assert sns(["H10"], allergy=False) == [5270]


def test_same_document_once_in_code_order():
    assert sns(["J06", "J00", "H66"]) == [5423, 3568]


def test_only_done_rows_are_used(tmp_path):
    p = tmp_path / "map.json"
    p.write_text(
        json.dumps({"entries": [{"code": "H00", "docs": [{"sn": 5265}], "match": "exact", "status": "review"}]}),
        encoding="utf-8",
    )
    assert docs_for(["H00"], 9, table=load_map.__wrapped__(p)) == []


def test_focus_fields_reach_documents():
    [chickenpox] = docs_for(["B01"], 5)
    assert chickenpox.include == ("수두",) and chickenpox.exclude == ("대상포진",)
    [constipation] = docs_for(["K5900"], 5)
    assert constipation.extra_sections == ("개요",)


# ---- 쉬운 병명 상속을 막은 코드(no_inherit)는 위 코드 문서도 받지 않는다 (상속 검수표 2026-12-11)


def ages_sns(code: str) -> set[int]:
    return {d.sn for age in (0, 3, 9, 15) for allergy in (False, True) for d in docs_for([code], age, allergy)}


@pytest.mark.parametrize("code", ["J051", "J0510", "B010", "J451", "A099", "J030", "H101", "j05.1", " b01.0 "])
def test_no_inherit_code_and_its_children_get_no_parent_document(code):
    assert ages_sns(code) == set()


@pytest.mark.parametrize(
    ("code", "sn"), [("J069", 5423), ("H001", 5265), ("H109", 5270), ("K5900", 5722), ("H00", 5265), ("B019", 6679)]
)
def test_codes_not_blocked_still_inherit(code, sn):
    assert sn in ages_sns(code)


# 질병관리청 문서 검수(연결표 검수 문서 "쉬운 병명 상속을 막은 코드" 절)에서 문서가 맞다고 본 코드만 자기 줄로 다시 연다
REOPENED = {"H669": 3568, "H6690": 3568, "H6691": 3568, "J042": 5727, "L011": 2087}


def test_only_reviewed_blocked_codes_have_own_rows():
    # 막은 코드 아래 코드(B0100 등)에 줄을 두어도 위 코드 문서가 다시 열리니 함께 본다
    assert load_no_inherit_codes()
    assert {code for code in load_map() if inherit_blocked(code)} == set(REOPENED)


@pytest.mark.parametrize(("code", "sn"), REOPENED.items())
def test_reopened_codes_get_reviewed_document(code, sn):
    assert ages_sns(code) == {sn}


def test_reopened_croup_code_keeps_age_condition():
    assert sns(["J042"], age=4) == [5727]
    assert sns(["J042"], age=9) == []


def test_own_row_wins_over_block():
    table = {
        "J05": {"code": "J05", "match": "exact", "docs": [{"sn": 1}]},
        "J051": {"code": "J051", "match": "exact", "docs": [{"sn": 2}]},
    }
    blocked = frozenset({"J051"})
    assert [d.sn for d in docs_for(["J051"], 3, table=table, blocked=blocked)] == [2]
    # 자기 줄이 있는 위 코드(J051)에서 받는다
    assert [d.sn for d in docs_for(["J0510"], 3, table=table, blocked=blocked)] == [2]
    assert [d.sn for d in docs_for(["J052"], 3, table=table, blocked=blocked)] == [1]


def test_empty_block_list_inherits_parent_document():
    assert [d.sn for d in docs_for(["B010"], 5, blocked=frozenset())] == [6679]


def test_unreadable_block_list_keeps_inheriting(monkeypatch):
    monkeypatch.setattr("app.services.guide.kdca_doc_map.load_no_inherit_codes", lambda: None)
    assert [d.sn for d in docs_for(["B010"], 5)] == [6679]


def test_non_code_shape_does_not_climb_to_parent():
    # 코드 모양이 아니면 위로 올라가지 않는다 (#157과 같은 규칙). 자기 줄이 있으면 그 줄은 쓴다
    assert sns(["J00R509"]) == []
    table = {"J00R509": {"code": "J00R509", "match": "exact", "docs": [{"sn": 1}]}}
    assert [d.sn for d in docs_for(["J00R509"], 3, table=table)] == [1]
