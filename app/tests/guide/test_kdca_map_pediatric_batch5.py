"""소아 다빈도 5묶음(200위 안 연결표에 없던 80개) 질병관리청 문서 연결
— 검수 근거: docs/drug-data/references/2026-12-13_질병관리청_소아다빈도_검수_thgPwls98.md

12-21부터 아이 언급이 없는 문서도 소아 다빈도 순위표에 0~9세 환자가 있으면 '문장 검토'로 넘기고,
사람이 만 1·5·12세에 나갈 문장을 보고 성인 이야기를 뺄 말로 막는다. 그 뺄 말이 실제로 막는지 본다.
"""

import pytest

from app.services.chat.rag import kdca_doc_passages
from app.services.guide.kdca_doc_map import docs_for
from app.services.guide.kdca_home_care import doc_items, load_prefetched

AGES = (1, 3, 5, 8, 12, 15)

LINKED = {
    # 아이 언급이 있거나 소아 문서
    "D50": 1104,  # 철결핍빈혈 → 빈혈 (broader)
    "R47": 6874,
    "P22": 6955,  # 신생아 호흡곤란
    "D18": 6317,
    "J13": 5474,  # 폐렴(소아)
    "S731": 5441,  # 고관절 염좌 → 염좌
    "R31": 6712,  # 혈뇨
    "E23": 5498,  # 뇌하수체기능저하증(소아)
    "Q65": 6563,  # 발달성 고관절 이형성증
    # 12-22 다시 검수: 공식 병명과 제목 글자가 달라 초안이 놓친 문서
    "H90": 5486,  # 청력소실 → 유소아 난청
    "H530": 6279,  # 폐용약시 → 약시(소아)
    "T780": 6684,  # 아나필락시스
    "T782": 6684,
    # 아이 언급은 없지만 아이도 걸리는 병 (문장 검토로 연결)
    "G40": 5961,  # 뇌전증
    "T23": 6584,  # 화상
    "N30": 5968,  # 방광염
    "L84": 5691,  # 굳은살과 티눈
    "L80": 6699,  # 백반증
    "J09": 5232,  # 인플루엔자
    "R01": 6307,  # 심잡음
    "H92": 5708,  # 귀의 통증 및 분비물
    "E86": 6551,  # 탈수
    "S81": 5696,  # 상처관리
    "S91": 5696,
}

# 문서는 있지만 집에서 할 일이 병원 치료뿐이거나 성인 이야기라 막은 코드
# 뒤 9개는 12-22에 다시 검수한 코드 (H53·T78은 세부 코드 H530, T780·T782만 연결)
EXCLUDED = "S02 S42 S52 S82 J41 J42 N76 K06 J37 S73 B37 H53 H531 T78 T781 T784 I88 H02 D23 T17".split()

# 어느 나이에도 나가면 안 되는 말: 술·성관계·약 이름·시술
NEVER_SHOWN = (
    "과음",
    "술자리",
    "금주",
    "절제술",
    "성관계",
    "크렌베리",
    "면도날",
    "피부 이식",
    "엑시머",
    "코데인",
    "길랑",
    "포비돈",
    "과산화수소",
    "항경련제",
    "인공와우",
    "처벌치료",
    "산소(분당",
)


def sns(code, age):
    return [d.sn for d in docs_for([code], age)]


def guide_sentences(code, age):
    pre = load_prefetched()
    return [item["text"] for d in docs_for([code], age) for _, _, item in doc_items(d, pre[str(d.sn)], age * 12)]


@pytest.mark.parametrize("age", AGES)
@pytest.mark.parametrize(("code", "sn"), LINKED.items())
def test_linked_codes_get_their_document(code, sn, age):
    assert sns(code, age) == [sn]


@pytest.mark.parametrize("code", EXCLUDED)
def test_excluded_codes_get_no_document(code):
    for age in AGES:
        assert sns(code, age) == [], (code, age)


@pytest.mark.parametrize("code", LINKED)
def test_guide_sentences_exist_and_have_no_adult_words(code):
    for age in AGES:
        texts = guide_sentences(code, age)
        assert texts, (code, age)
        assert [(w, t) for t in texts for w in NEVER_SHOWN if w in t] == [], (code, age)


@pytest.mark.parametrize("code", LINKED)
def test_chatbot_passages_have_no_adult_words(code):
    pre = load_prefetched()
    for age in AGES:
        for d in docs_for([code], age):
            texts = [p.text for p in kdca_doc_passages(d.sn, pre[str(d.sn)], d, age * 12)]
            assert [w for t in texts for w in NEVER_SHOWN if w in t] == [], (code, age, d.sn)


def test_cystitis_keeps_only_child_habits():
    """방광염 원문은 성인 기준(하루 1.5 L, 성관계 후 배뇨)이라 아이에게 맞는 두 문장만 남긴다."""
    assert guide_sentences("N30", 5) == [
        "규칙적으로 소변을 보고, 소변을 참지 않습니다.",
        "배뇨나 배변 후 세정은 앞에서 뒤로 합니다.",
    ]


def test_burn_sends_cool_water_first_aid():
    texts = guide_sentences("T23", 3)
    assert any("흐르는 찬물로 20분" in t for t in texts)
    assert any("물집은 터뜨리지" in t for t in texts)


def test_hip_dysplasia_sends_brace_and_swaddling_tips_only():
    texts = guide_sentences("Q65", 1)
    assert any("다리를 편 채로 싸매면" in t for t in texts)
    assert not any("정복" in t or "견인" in t for t in texts)


def test_anaphylaxis_sends_119_and_avoidance_without_partial_first_aid():
    """원문 응급처치 순서에서 에피네프린 주사 문장은 약 이름이라 빠진다. 순서가 끊긴 나머지 처치 문장도 내보내지 않는다."""
    texts = guide_sentences("T780", 5)
    assert any("119에 신속히 연락" in t for t in texts)
    assert any("원인이 확인되면 반드시 피해야" in t for t in texts)
    assert not any("다리를 올려" in t or "의식, 맥박" in t for t in texts)
