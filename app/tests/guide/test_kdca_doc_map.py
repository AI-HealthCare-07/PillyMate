"""질병분류기호 → 질병관리청 문서 번호 연결표 (app/data/kcd_kdca_map.json)."""

import json

import pytest

from app.services.chat import rag
from app.services.diagnosis_code_names import inherit_blocked, load_no_inherit_codes
from app.services.guide.kdca_doc_map import (
    MAP_PATH,
    doc_for_sn,
    docs_for,
    docs_for_sns,
    focus_of,
    load_map,
    reviewed_none,
)
from app.services.guide.kdca_home_care import kdca_home_care_template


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


# 같은 문서를 더 좁게 거는 줄 → 병명 글자로 찾을 때 쓰는 줄(표에서 먼저 나옴). 좁은 줄은 코드·쉬운 병명으로만 쓰인다.
# S335 허리 염좌: 5441의 팔다리 문장(압박·심장보다 높게·'주로 발목이나 무릎')을 뺀다 (12-22 다음 묶음)
# S134, S136 목, S034 턱, S233 흉추, S434~S437 어깨 둘레 염좌: 안정, 얼음, 온열 금지 문장만 쓴다 (12-25)
NARROWER_ROWS = {
    "S335": "S934",
    **dict.fromkeys(("S134", "S136", "S034", "S233", "S434", "S435", "S436", "S437"), "S934"),
}


def test_each_document_has_one_focus():
    # 여러 줄이 한 문서를 걸면 넣을 말·뺄 말이 같아야 한다 (병명으로 찾은 문서는 문서 번호로만 focus를 고른다)
    focus_by_sn: dict[int, set[str]] = {}
    for e in load_map().values():
        if e["code"] in NARROWER_ROWS:
            continue
        for d in e["docs"]:
            focus_by_sn.setdefault(d["sn"], set()).add(
                json.dumps(focus_of(e, d["sn"]), sort_keys=True, ensure_ascii=False)
            )
    assert {sn: f for sn, f in focus_by_sn.items() if len(f) > 1} == {}


@pytest.mark.parametrize(("narrow", "wide"), NARROWER_ROWS.items())
def test_narrower_rows_only_drop_words(narrow, wide):
    # 좁은 줄은 넓은 줄의 넣을 말 중 일부만 쓰고, 병명 글자로 찾으면 넓은 줄 focus가 걸린다
    table = load_map()
    n, w = table[narrow], table[wide]
    assert n["docs"] == w["docs"]
    assert set(n["focus"]["include"]) < set(w["focus"]["include"])
    assert n["focus"]["exclude"] == w["focus"]["exclude"]
    assert doc_for_sn(w["docs"][0]["sn"]).code == wide


def test_prefetched_documents_are_exactly_the_linked_ones():
    # 연결을 뺀 문서가 원문 파일에 남으면 챗봇 병명 찾기가 제목으로 찾아 걸 줄 없이(거르기 없이) 인용한다
    from app.services.guide.kdca_home_care import load_prefetched

    linked = {str(d["sn"]) for e in load_map().values() for d in e["docs"]}
    assert set(load_prefetched()) == linked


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


@pytest.mark.parametrize("code", ["J051", "J0510", "B010", "J451", "A099", "J030", "H1020", "j05.1", " b01.0 "])
def test_no_inherit_code_and_its_children_get_no_parent_document(code):
    assert ages_sns(code) == set()


@pytest.mark.parametrize(
    ("code", "sn"), [("J069", 5423), ("H001", 5265), ("H109", 5270), ("K5900", 5722), ("H00", 5265), ("B019", 6679)]
)
def test_codes_not_blocked_still_inherit(code, sn):
    assert sn in ages_sns(code)


# 질병관리청 문서 검수(연결표 검수 문서 "쉬운 병명 상속을 막은 코드" 절)에서 문서가 맞다고 본 코드만 자기 줄로 다시 연다
REOPENED = {"H669": 3568, "H6690": 3568, "H6691": 3568, "J042": 5727, "L011": 2087, "H101": 5266}


# 연결표에서 none으로 막은 뒤, 위 코드에 쉬운 병명이 붙어 no_inherit에도 넣은 코드 (쉬운 병명 소아 다빈도 1묶음).
# 이 밖의 막은 코드에 none 줄이 생기면 챗봇이 병명으로 위 코드 문서를 다시 연다(H600 + '외이도염' → 6873)
BLOCKED_NONE_ROWS = {
    "B000", "B003", "B004", "B005", "B007", "B008",
    "H524", "H525",
    "L020", "L032", "L0332",
    "S8342", "S8343", "S8352", "S8353",
    "B303",  # #172 리뷰로 none 줄을 둔 급성 유행성 출혈성 결막염
}  # fmt: skip


def test_only_reviewed_blocked_codes_have_own_rows():
    # 막은 코드 아래 코드(B0100 등)에 줄을 두어도 위 코드 문서가 다시 열리니 함께 본다
    assert load_no_inherit_codes()
    table = load_map()
    own_rows = {code for code in table if inherit_blocked(code)}
    assert own_rows - BLOCKED_NONE_ROWS == set(REOPENED)
    assert own_rows & BLOCKED_NONE_ROWS <= {code for code, e in table.items() if e["match"] == "none"}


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


# ---- 사람이 none으로 정한 코드 (챗봇이 병명으로 다시 찾지 않게)


@pytest.mark.parametrize("code", ["S93", "S930", "S9300", "s93.0", "K52", "L032", "B000", "J20"])
def test_reviewed_none_codes(code):
    assert reviewed_none(code)


@pytest.mark.parametrize("code", ["S934", "S9340", "K02", "H669", "E669", "Z99", "", "J00R509"])
def test_linked_or_unknown_codes_are_not_reviewed_none(code):
    # 문서가 걸렸거나(S934·K02·H669), 연결표에 줄이 없는 코드(E669·Z99)는 none으로 정한 게 아니다
    assert not reviewed_none(code)


def test_reviewed_none_respects_inheritance_block():
    table = {"J05": {"code": "J05", "match": "none", "docs": []}}
    assert reviewed_none("J051", table=table, blocked=frozenset())
    assert not reviewed_none("J051", table=table, blocked=frozenset({"J051"}))


# ---- 병명으로 찾은 문서 번호 → 그 문서를 거는 연결표 줄의 넣을 말·뺄 말


def test_doc_for_sn_carries_map_focus():
    doc = doc_for_sn(6891)
    assert doc and doc.sn == 6891 and "가글" in doc.exclude
    assert doc_for_sn(5441).include == ("얼음", "온열", "압박하는", "심장보다", "안정기간", "재활 치료", "염좌는")
    assert doc_for_sn(5722).extra_sections == ("개요",)


def test_doc_for_sn_without_row_is_none():
    assert doc_for_sn(999999) is None
    assert doc_for_sn(1, table={"X": {"code": "X", "match": "exact", "docs": [{"sn": 1}], "focus": {}}}).exclude == ()


# ---- 병명 글자로 찾은 문서 번호 → 쓸 문서 (Task 5c: 코드 없는 처방의 가이드)

NAME_TABLE = {
    "A01": {"code": "A01", "docs": [{"sn": 1}], "match": "exact"},
    "A02": {"code": "A02", "docs": [{"sn": 1, "when": {"max_age_years": 6}}], "match": "conditional"},
    "A03": {"code": "A03", "docs": [{"sn": 2}], "match": "broader", "focus": {"include": ["수두"]}},
}


def test_docs_for_sns_uses_the_rows_focus():
    docs = docs_for_sns([2], 3, table=NAME_TABLE)
    assert [(d.sn, d.include) for d in docs] == [(2, ("수두",))]


def test_docs_for_sns_needs_every_row_to_pass_when():
    # 문서 1을 거는 줄 둘 중 하나가 만 6세 이하 조건이면, 7세에는 병명으로 붙이지 않는다 (어느 병인지 모르니 보수적으로)
    assert [d.sn for d in docs_for_sns([1], 6, table=NAME_TABLE)] == [1]
    assert docs_for_sns([1], 7, table=NAME_TABLE) == []
    assert docs_for_sns([1], None, table=NAME_TABLE) == []


def test_docs_for_sns_skips_unlinked_documents_and_keeps_order():
    assert [d.sn for d in docs_for_sns([9, 2, 1, 2], 3, table=NAME_TABLE)] == [2, 1]


@pytest.mark.parametrize(("months", "show"), [(0, False), (3, False), (5, False), (6, True), (8, True)])
@pytest.mark.parametrize(
    ("codes", "name"),
    [
        (["B00"], None),
        (["B002"], None),
        ([], "헤르페스감염증"),
        ([], "헤르페스감염증(단순포진)"),
        (["B00"], "헤르페스감염증"),
    ],
)
def test_herpes_doc_needs_six_months(codes, name, months, show):
    rx = {"diagnosis_extracted": ",".join(codes), "diagnosis_user_input": name}
    tpl = kdca_home_care_template(rx, months) or {}
    passages = rag.kdca_passages(codes, months, False, name)
    assert ("KDCA-5286" in tpl.get("sources", {}), any(p.id.startswith("K5286-") for p in passages)) == (show, show)


@pytest.mark.parametrize(("years", "show"), [(None, False), (0, False), (1, True)])
def test_herpes_doc_with_years_only(years, show):
    assert (5286 in sns(["B00"], years)) is show
    assert bool(docs_for_sns([5286], years)) is show


@pytest.mark.parametrize(("months", "show"), [(0, False), (3, False), (6, True), (8, True)])
@pytest.mark.parametrize("code", ["B00", "B002"])
def test_herpes_doc_uses_months_before_years(code, months, show):
    assert bool(docs_for([code], 1, age_months=months)) is show
    assert bool(docs_for_sns([5286], 1, age_months=months)) is show


def test_herpes_chat_without_age_has_no_doc():
    assert not rag.kdca_passages(["B00"], None, False, "헤르페스감염증")
