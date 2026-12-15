"""챗봇 병명 찾기가 약봉투 가이드(docs_by_name)와 같은 문서를 보는지 (#179 남은 일, #177 남은 일)."""

import pytest

from app.services.chat import rag
from app.services.guide.kdca_home_care import docs_by_name, load_prefetched


def chat_docs(diagnosis: str, age_months: int | None, codes: list[str] | None = None) -> set[int]:
    return {int(p.id[1:].split("-")[0]) for p in rag.kdca_passages(codes or [], age_months, False, diagnosis)}


@pytest.mark.parametrize(
    "diagnosis",
    ["열성경련", "치열", "파열", "물사마귀", "수두증", "수두 예방접종", "폐렴구균 백신", "중이염 아님", "발열 없음"],
)
def test_other_disease_negation_and_vaccine_words_find_nothing(diagnosis):
    # 전에는 '열성경련'·'치열' → 소아 발열 대처법, '물사마귀' → 사마귀, '수두증' → 수두, '중이염 아님' → 중이염
    assert chat_docs(diagnosis, 60) == set()


@pytest.mark.parametrize(
    "diagnosis",
    [
        "중이염",
        "열",
        "장염",
        "수족구",
        "크룹",
        "크루프",
        "변비",
        "천식",
        "수두",
        "열성경련, 중이염",
        "중이염 아님",
        "물사마귀",
        "중이염, 발열 없음",
        "수두 예방접종, 열",
    ],
)
@pytest.mark.parametrize("age_years", [1, 3, 5, 8, 15])
def test_chatbot_finds_the_same_documents_as_the_guide(diagnosis, age_years):
    guide = {d.sn for d in docs_by_name(diagnosis, age_years, False, load_prefetched())}
    assert chat_docs(diagnosis, age_years * 12) == guide


def test_croup_document_only_up_to_age_six():
    # 5727을 거는 J04·J042 줄이 만 6세 이하라 7세부터는 병명으로도 붙이지 않는다 (전에는 9세에도 인용)
    assert chat_docs("크룹", 36) == {5727}
    assert chat_docs("크루프", 108) == set()
    assert chat_docs("크룹", None) == set()  # 나이를 모르면 나이 조건 문서는 쓰지 않는다


def test_constipation_finds_stool_document():
    assert chat_docs("변비", 60) == {5722}  # 「대변 이상」, K590 줄과 같은 문서


def test_blocked_code_with_own_none_row_does_not_reopen_parent_document():
    # B000 헤르페스습진은 자기 none 줄이 있어 inherited_sns가 비었고, 줄 없는 J13과 같이 처방되면
    # 병명 '헤르페스감염증(단순포진)'으로 위 코드 B00의 5286을 다시 열었다 (#177 남은 일)
    found = chat_docs("헤르페스감염증(단순포진), 폐렴", 60, ["B000", "J13"])
    assert 5286 not in found
    assert 5474 in found  # 줄 없는 J13(폐렴)의 병은 그대로 찾는다


@pytest.mark.parametrize(
    ("codes", "diagnosis", "expected"),
    [
        ([], "중이염, 발열 없음", {3568}),  # 부정 조각만 버린다 (전에는 글 전체를 버려 중이염도 빠짐)
        (["J13"], "폐렴, 열 없음", {5474}),  # 줄 없는 코드의 병
        ([], "중이염 아님, 감기", {5423}),
        ([], "감기 아니고 비염", set()),  # 한 조각 안의 부정은 그 조각을 버린다
    ],
)
def test_negation_drops_only_its_part(codes, diagnosis, expected):
    assert chat_docs(diagnosis, 60, codes) == expected


def test_blocked_codes_skip_only_parent_documents_of_own_none_rows():
    """위 코드 문서를 건너뛰게 된 코드는 자기 none 줄이 있고 위 코드에 문서가 걸린 코드뿐이다 (B00x·B303·H524·H525·L020)."""
    from app.services.chat.rag import name_docs_owned_by

    pre = load_prefetched()
    assert name_docs_owned_by(["B000"], pre) >= {5286}
    assert 5270 in name_docs_owned_by(["B303"], pre)
    assert 5217 in name_docs_owned_by(["H524"], pre)
    assert 5779 in name_docs_owned_by(["L020"], pre)
