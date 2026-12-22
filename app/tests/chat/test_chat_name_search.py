"""챗봇 병명 찾기가 약봉투 가이드(docs_by_name)와 같은 문서를 보는지 (#179 남은 일, #177 남은 일, #181 리뷰)."""

import pytest

from app.services.chat import rag
from app.services.diagnosis_code_names import load_easy_names
from app.services.guide.kdca_home_care import allergy_hint_from, docs_by_name, load_prefetched

AGES = [1, 3, 5, 8, 15]


def chat_docs(diagnosis: str, age_months: int | None, codes: list[str] | None = None) -> set[int]:
    passages = rag.kdca_passages(codes or [], age_months, allergy_hint_from(diagnosis), diagnosis)
    return {int(p.id[1:].split("-")[0]) for p in passages}


def guide_docs(diagnosis: str, age_years: int) -> set[int]:
    return {d.sn for d in docs_by_name(diagnosis, age_years, allergy_hint_from(diagnosis), load_prefetched())}


# 리뷰에서 나온 글(#179·#181)과 다른 병·부정·접종 낱말, 병이 둘인 글
NAMES = [
    "중이염", "열", "장염", "수족구", "크룹", "크루프", "변비", "천식", "수두",
    "열성경련", "치열", "파열", "물사마귀", "수두증", "수두 예방접종", "폐렴구균 백신",
    "중이염 아님", "발열 없음", "중이염, 발열 없음", "중이염(고막 천공 아님)", "장염(구토 없음)",
    "감기, 예방접종 후", "모세기관지염 아님, 감기", "수두, 열", "열, 수두", "열성경련, 중이염",
    "위장염(비감염성)", "접촉성 피부염", "접촉성 피부염(알레르기성)", "감기(급성 비인두염)", "목감기(급성 인두염)",
    "굴절이상(근시, 원시, 난시)", "유행각결막염", "유행각결막염, 알레르기 없음", "결막염, 알레르기 없음",
    "알레르기 결막염", "알레르기 비염(코막힘 없음)",
]  # fmt: skip


@pytest.mark.parametrize("diagnosis", NAMES)
@pytest.mark.parametrize("age_years", AGES)
def test_chatbot_finds_the_same_documents_as_the_guide(diagnosis, age_years):
    assert chat_docs(diagnosis, age_years * 12) == guide_docs(diagnosis, age_years)


@pytest.mark.parametrize("age_years", AGES)
def test_every_easy_name_finds_the_same_documents(age_years):
    """쉬운 병명 표의 이름을 그대로 적으면 가이드는 그 코드로 찾는다. 챗봇도 같다."""
    diff = [
        n for n in sorted(set(load_easy_names().values())) if chat_docs(n, age_years * 12) != guide_docs(n, age_years)
    ]
    assert diff == []


@pytest.mark.parametrize(
    "diagnosis",
    ["열성경련", "치열", "파열", "물사마귀", "수두증", "수두 예방접종", "폐렴구균 백신", "중이염 아님", "발열 없음"],
)
def test_other_disease_negation_and_vaccine_words_find_nothing(diagnosis):
    # 전에는 '열성경련'·'치열' → 소아 발열 대처법, '물사마귀' → 사마귀, '수두증' → 수두, '중이염 아님' → 중이염
    assert chat_docs(diagnosis, 60) == set()


@pytest.mark.parametrize(
    ("codes", "diagnosis", "expected"),
    [
        ([], "중이염(고막 천공 아님)", {3568}),  # #181 리뷰: 괄호 안 부정은 그 조각만 뺀다
        ([], "중이염, 발열 없음", {3568}),
        (["J13"], "폐렴, 열 없음", {5474}),  # 연결표에 줄 없는 코드의 병은 병명으로 찾는다
        ([], "감기 아니고 비염", set()),  # 한 조각 안의 부정은 그 조각을 버린다
    ],
)
def test_negation_drops_only_its_piece(codes, diagnosis, expected):
    assert chat_docs(diagnosis, 60, codes) == expected


def test_croup_document_only_up_to_age_six():
    # 5727을 거는 J04·J042 줄이 만 6세 이하라 7세부터는 병명으로도 붙이지 않는다 (전에는 9세에도 인용)
    assert chat_docs("크룹", 36) == {5727}
    assert chat_docs("크루프", 108) == set()
    assert chat_docs("크룹", None) == set()  # 나이를 모르면 나이 조건 문서는 쓰지 않는다


def test_constipation_finds_stool_document():
    assert chat_docs("변비", 60) == {5722}  # 쉬운 병명 K590 → 「대변 이상」
    assert chat_docs("변비가 심해요", 60) == {5722}  # 쉬운 병명 그대로가 아니어도 낱말로


def test_reviewed_none_easy_names_get_no_document():
    # 연결표에서 none으로 정한 병(K52·L23·L25)은 이름으로 와도 문서가 없다 (#179 리뷰). 전에는 챗봇이 5689·6756을 붙였다
    assert chat_docs("접촉성 피부염", 60) == set()
    assert chat_docs("위장염(비감염성)", 60) == set()


def test_allergy_hint_ignores_negated_piece():
    """'알레르기 없음' 조각은 알레르기 조건을 켜지 않는다 (#181 리뷰)."""
    assert not allergy_hint_from("유행각결막염, 알레르기 없음")
    assert not allergy_hint_from("결막염(알레르기 아님)")
    assert allergy_hint_from("알레르기 결막염")
    assert allergy_hint_from("접촉성 피부염(알레르기성)")
    assert chat_docs("유행각결막염, 알레르기 없음", 36) == {5270}  # 5270은 H10 줄 allergy_hint: false (전에는 빠짐)
    # '없습니다'·'없대요'·'아닙니다'도 부정 말
    assert not allergy_hint_from("유행각결막염, 알레르기 없습니다")
    assert not allergy_hint_from("결막염, 알레르기는 없대요")
    assert not allergy_hint_from("결막염(알레르기 아닙니다)")
    assert chat_docs("유행각결막염, 알레르기 없습니다", 36) == {5270}


def test_code_path_uses_the_same_allergy_hint():
    """코드가 있을 때도 같은 기준: H10 + '결막염, 알레르기 없음'은 알레르기결막염(5266)을 받지 않는다 (#181 리뷰)."""
    found = {int(p.id[1:].split("-")[0]) for p in rag.collect_passages(["H10"], 36, "결막염, 알레르기 없음", [])}
    assert 5266 not in found
    found = {int(p.id[1:].split("-")[0]) for p in rag.collect_passages(["H10"], 36, "알레르기 결막염", [])}
    assert 5266 in found


def test_blocked_code_with_own_none_row_does_not_reopen_parent_document():
    # B000 헤르페스습진은 자기 none 줄이 있어 inherited_sns가 비었고, 줄 없는 J13과 같이 처방되면
    # 병명 '헤르페스감염증(단순포진)'으로 위 코드 B00의 5286을 다시 열었다 (#177 남은 일)
    found = chat_docs("헤르페스감염증(단순포진), 폐렴", 60, ["B000", "J13"])
    assert 5286 not in found
    assert 5474 in found  # 줄 없는 J13(폐렴)의 병은 그대로 찾는다


def test_blocked_codes_skip_only_parent_documents_of_own_none_rows():
    """위 코드 문서를 건너뛰게 된 코드는 자기 none 줄이 있고 위 코드에 문서가 걸린 코드뿐이다 (B00x·B303·H524·H525·L020)."""
    pre = load_prefetched()
    assert 5286 in rag.name_docs_owned_by(["B000"], pre)
    assert 5270 in rag.name_docs_owned_by(["B303"], pre)
    assert 5217 in rag.name_docs_owned_by(["H524"], pre)
    assert 5779 in rag.name_docs_owned_by(["L020"], pre)


# 챗봇과 가이드가 같은 함수를 써서 같이 틀려도 위 비교는 통과한다. 주요 병명은 기대 문서 번호를 적는다 (만 3세, #181 리뷰)
EXPECTED = {
    "중이염": {3568},
    "중이염(고막 천공 아님)": {3568},
    "중이염, 발열 없음": {3568},
    "중이염 및 고막 천공 없음": {3568},  # 띄어 쓴 '및'도 병을 나눈다
    "중이염·발열 없음": {3568},  # 가운뎃점도
    "중이염과 발열 없음": {3568},  # '와'·'과'·'그리고'·'&'도
    "장염 그리고 구토 없음": {6756},
    "중이염 & 열 없음": {3568},
    "소아과 진료, 중이염": {3568},  # 낱말 끝 '과'로 나눠도 찾는 글자는 같다
    "장염(구토 없음)": {6756},
    "수족구": {6768},
    "수두, 열": {6679},  # 열은 수두 증상이라 발열 문서를 붙이지 않는다
    "열": {6951},
    "변비": {5722},
    "미열과 변비": {5722, 6951},  # 변비는 열이 나는 병이 아니라 발열 문서도 붙인다
    "변비와 열": {5722, 6951},
    "발열, 변비": {5722, 6951},
    "크룹": {5727},
    "유행각결막염, 알레르기 없음": {5270},
    "접촉성 피부염": set(),  # L25 none
    "위장염(비감염성)": set(),  # K52 none
    "열성경련": set(),
    "물사마귀": set(),
    "수두 예방접종": set(),
    "예방접종 후 발열": set(),  # 접종 조각은 통째로 버린다 (접종 뒤 열은 질병관리청 발열 문서의 대상이 아님)
    "중이염인데 열은 없어요": set(),  # 나누는 자리가 없는 한 조각 안의 부정은 그 조각을 버린다 ('감기 아니고 비염'과 같음)
}


@pytest.mark.parametrize(("diagnosis", "expected"), EXPECTED.items())
def test_expected_documents_by_name(diagnosis, expected):
    assert chat_docs(diagnosis, 36) == expected
    assert guide_docs(diagnosis, 3) == expected


@pytest.mark.parametrize(
    ("diagnosis", "expected"),
    [
        ("알레르기 결막염인데 유행성은 아니에요", 5266),  # 다른 말의 부정은 알레르기를 끄지 않는다
        ("알레르기 결막염", 5266),
        ("결막염, 알레르기 없음", 5270),
        ("알레르기 결막염 아님", 5270),  # '알레르기' 바로 뒤의 부정
    ],
)
def test_allergy_hint_on_code_path(diagnosis, expected):
    found = {int(p.id[1:].split("-")[0]) for p in rag.collect_passages(["H10"], 36, diagnosis, [])}
    assert expected in found
    assert ({5266, 5270} - {expected}).isdisjoint(found)
