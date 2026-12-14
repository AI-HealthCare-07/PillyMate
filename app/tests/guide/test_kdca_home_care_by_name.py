"""질병분류기호가 없는 처방(약봉투)도 보호자가 적은 병명으로 질병관리청 생활 안내를 찾는다 (Task 5c).

전에는 코드가 없으면 kdca_home_care_template이 바로 None이라, 받아 둔 문서가 있어도 공통 안내만 나갔다.
병명으로 찾은 문서에도 연결표의 넣을 말·뺄 말(focus)과 나이·알레르기 조건(when)을 건다.
"""

import json

import pytest

from app.services.guide import service
from app.services.guide.kdca_doc_map import MAP_PATH, docs_for, docs_for_sns, docs_from_text
from app.services.guide.kdca_home_care import kdca_home_care_template, load_prefetched


def by_name(name, months=36, codes=""):
    return kdca_home_care_template({"diagnosis_extracted": codes, "diagnosis_user_input": name}, months)


def texts(tpl):
    return [i["text"] for s in tpl["sections"] for i in s["items"]]


def test_hand_foot_mouth_without_code_quotes_kdca():
    tpl = by_name("수족구병")
    assert tpl and tpl["template_id"] == "KDCA-6768"
    assert len(texts(tpl)) >= 2


def test_chickenpox_without_code_uses_the_map_focus():
    # 6679 「수두와 대상포진」은 연결표 B01 줄의 넣을 말 '수두'·뺄 말 '대상포진'이 걸려야 한다
    tpl = by_name("수두")
    assert tpl and tpl["template_id"] == "KDCA-6679"
    assert not any("대상포진" in t for t in texts(tpl))


def test_name_with_no_document_gives_nothing():
    assert by_name("위식도역류") is None


@pytest.mark.parametrize(
    ("codes", "name"),
    [
        ("E669", "수두"),  # 연결표에 줄이 없는 코드
        ("K219", "위식도역류"),  # 연결표 none
        ("J051", "급성 후두개염"),  # 쉬운 병명 상속을 막은 코드
    ],
)
def test_any_code_means_no_name_lookup(codes, name):
    assert by_name(name, codes=codes) is None


def test_code_comes_before_name():
    tpl = by_name("수두", codes="J00")
    assert tpl and tpl["template_id"] == "KDCA-5423"  # 감기 문서만


@pytest.mark.parametrize(
    "name",
    [
        "수두증",  # 머리에 물이 차는 병
        "폐렴구균 예방접종",
        "구내염 아님",
        "발열 없음",
        "열성경련",
        "물사마귀",  # 전염성 물렁종: 사마귀(6537)와 다른 바이러스
        "열린상처",  # '열' 낱말이 발열 문서에 걸리던 말
        "치열 교정",
        "인대 파열",
    ],
)
def test_words_that_point_to_another_disease_give_nothing(name):
    assert by_name(name) is None


def test_name_still_found_next_to_a_blocked_word():
    tpl = by_name("수두, 열성경련")
    assert tpl and tpl["template_id"] == "KDCA-6679"


@pytest.mark.parametrize(
    ("name", "order"),
    [("폐렴, 수두", ["5474", "6679"]), ("수두, 폐렴", ["6679", "5474"])],
)
def test_documents_follow_the_order_the_parent_wrote(name, order):
    tpl = by_name(name)
    assert tpl and tpl["template_id"] == "KDCA-" + "-".join(order)


def test_croup_document_keeps_the_age_condition():
    assert by_name("크루프", months=36)["template_id"] == "KDCA-5727"
    assert by_name("크루프", months=96) is None  # J04 줄이 만 6세 이하일 때만


def test_review_status_tells_name_lookup_apart():
    from_code = kdca_home_care_template({"diagnosis_extracted": "B01"}, 36)
    from_name = by_name("수두")
    assert from_code["template_id"] == from_name["template_id"] == "KDCA-6679"
    assert from_code["review_status"] != from_name["review_status"]
    assert "병명" in from_name["review_status"]


def _easy_names_without_template():
    names = json.loads((MAP_PATH.parent / "kcd_easy_names.json").read_text(encoding="utf-8"))["names"]
    out = []
    for code, name in names.items():
        if not service.decide_group({"diagnosis_user_input": name, "diagnosis_extracted": ""}).groups:
            out.append((code, name))
    return out


@pytest.mark.parametrize(("code", "name"), _easy_names_without_template())
def test_name_lookup_never_finds_a_document_the_code_would_not(code, name):
    # 쉬운 병명으로 찾은 문서는 그 병의 코드로 찾은 문서 안에 있어야 한다 (병명 글자가 다른 병에 걸리지 않게)
    prefetched = load_prefetched()
    for age in (3, 8):
        by_text = {d.sn for d in docs_for_sns(docs_from_text(name, prefetched), age)}
        by_code = {d.sn for d in docs_for([code], age)}
        assert by_text <= by_code, (code, name, age, by_text, by_code)
