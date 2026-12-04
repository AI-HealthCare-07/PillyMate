"""질병분류기호 → 질병관리청 문서 번호 연결표 (app/data/kcd_kdca_map.json)."""

import json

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
