"""소아 다빈도 1묶음(25개) 질병관리청 문서 연결 — 검수 근거: docs/drug-data/references/2026-12-13_질병관리청_소아다빈도_검수_thgPwls98.md

가이드(doc_items)와 챗봇(kdca_doc_passages)에 실제로 나가는 문장을 만 1·3·5·8·15세로 확인한다.
"""

import pytest

from app.services.chat.rag import kdca_doc_passages
from app.services.guide.kdca_doc_map import docs_for, load_map
from app.services.guide.kdca_home_care import doc_items, load_prefetched

AGES = (1, 3, 5, 8, 15)

BATCH1 = "K00 K02 H52 K05 B08 K59 S93 K04 E30 R62 S63 K29 T14 S00 S01 L03 J34 H61 H50 H16 J22 B00 L08 U07 F90".split()

LINKED = {
    "K02": 6891,  # 충치 (6884 구강병 예방 대신)
    "K0211": 6891,
    "H52": 5217,  # 굴절이상
    "H521": 5217,
    "S934": 5441,  # 염좌 4자리만
    "S9340": 5441,
    "S935": 5441,
    "S936": 5441,
    "S635": 5441,
    "S636": 5441,
    "S637": 5441,
    "L03": 5238,  # 연조직염
    "L031": 5238,
    "H50": 6772,  # 사시
    "H500": 6772,
    "B00": 5286,  # 단순포진 (아이 언급이 증상 절에만 있어 #165 규칙의 예외로 둠)
    "B002": 5286,
    "B001": 5286,  # 얼굴·입술 단순포진 (WHO ICD-10 B00.1)
    "B009": 5286,  # 단순포진 상세불명
}

# 위 코드 문서를 받으면 오안내가 되는 세부 코드 (응급도·병이 다름)
BLOCKED = (
    "K05 K0500 K051 K0510 K052 "  # 급성 연쇄알균치은구내염·치주농양, 잇몸병 문서(5716)는 아이 언급이 없음
    "S93 S930 S932 S63 S630 S634 "  # 탈구·인대 파열
    "H524 H525 "  # 노년시·조절 장애
    "L032 L0332 "  # 얼굴·배꼽 연조직염
    "B000 B003 B004 B005 B007 B008 "  # 헤르페스습진·수막염·뇌염·눈·파종성, 기타 형태(헤르페스 간염 포함)
    "U07 U070 U071 U072"  # 전자담배 관련 장애, 코로나19 문서(6677)는 아이 근거가 한 문장뿐이라 뺌
).split()

# 제외 15개 + 보류였다가 제외로 정한 4개(S01, K006, B085, L080)
EXCLUDED = (
    "K00 K006 B08 B085 K59 K591 K04 E30 E301 R62 K29 K290 T14 S00 S01 S010 J34 H61 H612 H16 J22 L08 L080 F90"
).split()

# 어느 나이에도 나가면 안 되는 말: 성인 약·생식기·수복 재료·삼킴 위험·수술 합병증·각막교정술
NEVER_SHOWN = (
    "양성자펌프", "제산제", "술, 담배", "콘돔", "생식기", "아말감", "가글", "껌", "림프부종",
    "마스크", "공막", "부족교정", "고혈압약", "치근활택", "각막교정", "특수한 디자인",
)  # fmt: skip


def sns(code, age):
    return [d.sn for d in docs_for([code], age)]


def guide_sentences(code, age):
    pre = load_prefetched()
    return [item["text"] for d in docs_for([code], age) for _, _, item in doc_items(d, pre[str(d.sn)], age * 12)]


def test_batch1_rows_are_all_reviewed():
    done = load_map()
    assert [c for c in BATCH1 if c not in done] == []


@pytest.mark.parametrize("age", AGES)
@pytest.mark.parametrize(("code", "sn"), LINKED.items())
def test_confirmed_codes_link_their_document(code, sn, age):
    assert sns(code, age) == [sn]


@pytest.mark.parametrize("code", BLOCKED + EXCLUDED)
def test_blocked_and_excluded_codes_get_no_document(code):
    for age in AGES:
        assert sns(code, age) == [], (code, age)


@pytest.mark.parametrize("code", LINKED)
def test_outgoing_guide_sentences_have_no_unsafe_words(code):
    for age in AGES:
        texts = guide_sentences(code, age)
        assert texts, (code, age)
        assert [(w, t) for t in texts for w in NEVER_SHOWN if w in t] == [], (code, age)


@pytest.mark.parametrize("code", LINKED)
def test_chatbot_passages_have_no_unsafe_words(code):
    pre = load_prefetched()
    for age in AGES:
        for d in docs_for([code], age):
            texts = [p.text for p in kdca_doc_passages(d.sn, pre[str(d.sn)], d, age * 12)]
            assert [w for t in texts for w in NEVER_SHOWN if w in t] == [], (code, age, d.sn)


@pytest.mark.parametrize("sn", sorted(set(LINKED.values())))
def test_chatbot_name_lookup_uses_the_same_filter(sn, monkeypatch):
    # 처방에 코드가 없으면 챗봇은 병명 글자로 문서를 찾는다. 그때도 연결표의 넣을 말·뺄 말이 걸려야 한다
    from app.services.chat import rag
    from app.services.guide import kdca_home_care

    # 챗봇은 병명 찾기를 가이드(kdca_home_care.docs_by_name)와 같이 쓴다 (#181)
    monkeypatch.setattr(kdca_home_care, "docs_from_text", lambda *_a, **_k: [sn])
    for age in AGES:
        texts = [p.text for p in rag.kdca_passages([], age * 12, False, "진단")]
        assert texts, (sn, age)
        assert [w for t in texts for w in NEVER_SHOWN if w in t] == [], (sn, age)


@pytest.mark.parametrize("age", AGES)
def test_refractive_error_keeps_early_eye_check_for_teens_too(age):
    # 만 13세부터 렌즈 문장이 열리는데, 각막교정술 문장이 14자리를 차지해 조기검진 문장을 밀어냈다 (12-12 15세 확인)
    assert any("조기검진" in t for t in guide_sentences("H52", age))


def test_sprain_codes_send_rest_ice_compression_elevation():
    texts = guide_sentences("S934", 5)
    assert any("얼음" in t for t in texts)
    assert any("심장보다" in t for t in texts)
    assert any("온열치료를 해서는 안" in t for t in texts)
