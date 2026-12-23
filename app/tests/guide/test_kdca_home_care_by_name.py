"""질병분류기호가 없는 처방(약봉투)도 보호자가 적은 병명으로 질병관리청 생활 안내를 찾는다 (Task 5c).

전에는 코드가 없으면 kdca_home_care_template이 바로 None이라, 받아 둔 문서가 있어도 공통 안내만 나갔다.
병명으로 찾은 문서에도 연결표의 넣을 말·뺄 말(focus)과 나이·알레르기 조건(when)을 건다.
"""

import json

import pytest

from app.services.diagnosis_code_names import load_easy_names
from app.services.guide import kdca_home_care, service
from app.services.guide.kdca_doc_map import MAP_PATH, docs_for, docs_for_sns, docs_from_text
from app.services.guide.kdca_home_care import docs_by_name, kdca_home_care_template, load_prefetched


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
        ("E661", "수두"),  # 연결표에 줄이 없는 코드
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
        "급성 인후두염",  # '후두염' 낱말이 크루프 문서(5727)에 걸리던 말 (#181 리뷰)
        "맹장염",  # '장염' 낱말이 위장관염 문서(6756)에 걸리던 말
        "대장염",
        "이마 열상",  # '열' 낱말이 발열 문서(6951)에 걸리던 말
        "구개열",
    ],
)
def test_words_that_point_to_another_disease_give_nothing(name):
    assert by_name(name) is None


def test_name_still_found_next_to_a_blocked_word():
    tpl = by_name("수두, 열성경련")
    assert tpl and tpl["template_id"] == "KDCA-6679"


def sns_by_name(name, age=3):
    return [d.sn for d in docs_by_name(name, age, "알레르기" in name, load_prefetched())]


@pytest.mark.parametrize(
    ("name", "sns"),
    [
        ("중이염, 열 없음", [3568]),
        ("중이염(고막 천공 아님)", [3568]),
        ("장염(구토 없음)", [6756]),
        ("감기, 예방접종 후", [5423]),
        ("모세기관지염 아님, 감기", [5423]),  # '아님'이 붙은 모세기관지염(6736)만 빠진다
        ("수두, 예방접종 후", [6679]),
        ("중이염 아닙니다", []),  # '아닙니다'·'없습니다'·'없대요'도 부정 말 (#181 리뷰)
        ("중이염 없습니다, 감기", [5423]),
        ("장염은 없대요, 감기", [5423]),
    ],
)
def test_negation_drops_only_its_own_piece(name, sns):
    # 부정·접종 낱말은 쉼표·괄호로 나눈 그 조각만 뺀다. 전에는 글 전체를 막아 다른 병 문서도 빠졌다 (#179 리뷰)
    assert sns_by_name(name) == sns


@pytest.mark.parametrize(
    ("name", "sns"),
    [
        ("열", [6951]),
        ("발열 상태", [6951]),  # '열상'(찢어진 상처)을 지울 때 '발열상태'의 글자는 남긴다
        ("수두, 열", [6679]),  # '수두'는 쉬운 병명이라 코드로 찾는다. 그래도 '열'은 다른 병이 없을 때만 발열 문서
        ("감기(급성 비인두염), 열", [5423]),
        ("위장염(비감염성), 열", []),  # K52 none: 병은 적었으니 '열'만으로 발열 문서를 붙이지 않는다
    ],
)
def test_fever_word_only_when_no_other_disease(name, sns):
    assert sns_by_name(name) == sns


def test_negation_in_a_name_without_template_keeps_the_other_disease():
    # 질환군이 없는 병(수두)은 가이드가 이 길을 실제로 쓴다
    tpl = by_name("수두, 예방접종 후")
    assert tpl and tpl["template_id"] == "KDCA-6679"


def _codes_by_easy_name():
    out = {}
    for code, name in load_easy_names().items():
        out.setdefault(name, []).append(code)
    return sorted(out.items())


@pytest.mark.parametrize(("name", "codes"), _codes_by_easy_name())
@pytest.mark.parametrize("age", [1, 3, 5, 8, 15])
def test_easy_name_finds_exactly_what_its_code_finds(name, codes, age):
    # 쉬운 병명을 그대로 적으면 그 코드로 찾는다: none이면 문서 없음, 코드와 다른 문서가 붙지 않음 (#179 리뷰)
    by_code = [d.sn for d in docs_for(codes, age, "알레르기" in name)]
    assert sns_by_name(name, age) == by_code


@pytest.mark.parametrize(
    ("name", "sns"),
    [
        ("위장염(비감염성)", []),  # K52 none (전에는 '위장염' 낱말로 6756)
        ("접촉성 피부염(알레르기성)", []),  # L23 none (전에는 5689·5806)
        ("접촉성 피부염", []),  # L25 none (전에는 5689)
        ("감기(급성 비인두염)", [5423]),  # J00 (전에는 '인두염' 낱말로 5726도)
        ("목감기(급성 인두염)", [5726]),  # J02 (전에는 '감기' 제목으로 5423도)
    ],
)
def test_review_examples_follow_the_code(name, sns):
    assert sns_by_name(name) == sns


def test_easy_name_with_commas_is_not_split(monkeypatch):
    # #177 뒤 '굴절이상(근시, 원시, 난시)'처럼 괄호 안에 쉼표가 든 이름이 있다. 조각으로 나누기 전에 이름부터 맞춘다
    names = {**load_easy_names(), "K52": "위장염(비감염성, 구토)"}
    monkeypatch.setattr(kdca_home_care, "load_easy_names", lambda: names)
    assert sns_by_name("위장염(비감염성, 구토)") == []  # 나눴다면 '위장염' 조각이 6756을 찾는다
    assert sns_by_name("위장염(비감염성, 구토), 수두") == [6679]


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
