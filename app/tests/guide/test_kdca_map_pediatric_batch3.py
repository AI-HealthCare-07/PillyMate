"""소아 다빈도 3묶음(25개) 질병관리청 문서 연결 — 검수 근거: docs/drug-data/references/2026-12-13_질병관리청_소아다빈도_검수_thgPwls98.md

가이드(doc_items)와 챗봇(kdca_doc_passages)에 실제로 나가는 문장을 만 1·3·5·8·15세로 확인한다.
"""

import pytest

from app.services.chat.rag import kdca_doc_passages
from app.services.guide.kdca_doc_map import docs_for, load_map
from app.services.guide.kdca_home_care import doc_items, load_prefetched

AGES = (1, 3, 5, 8, 15)

BATCH3 = "S83 P07 S06 E34 B30 R04 S80 M25 S61 L21 R51 K21 M65 S92 B35 S62 K07 K01 S13 M54 R07 K58 S33 M77 R68".split()

LINKED = {
    "S834": 5441,  # 무릎은 염좌 4자리만
    "S8340": 5441,
    "S835": 5441,
    "S8350": 5441,
    "S836": 5441,
    "S335": 5441,  # 허리 염좌 4자리만 (12-22 다음 묶음: 팔다리 문장을 뺀 좁은 focus)
    "S3350": 5441,
    "S3351": 5441,
    "L21": 6880,  # 지루 피부염
    "L210": 6880,
    "B353": 5693,  # 발 백선(무좀)만
    "B30": 5270,  # 유행각결막염 (아이 언급이 규칙 밖 절에만 있어 예외로 둠)
    "B300": 5270,
    "S134": 5441,  # 목 염좌: 안정, 얼음, 온열 금지 문장만 (12-25)
}

# 위 코드 문서를 받으면 오안내가 되는 세부 코드 (응급도·병이 다름)
BLOCKED = (
    "S83 S830 S831 S832 S833 S837 "  # 무릎 탈구·반달연골·관절연골 찢김·다발 손상
    "S8342 S8343 S8352 S8353 "  # 염좌 4자리 아래의 인대 파열
    "B35 B350 B351 B354 "  # 두피·손발톱·몸 백선 (맞는 문서 없음)
    "B303"  # 급성 유행성 출혈성 결막염: 원인이 5270과 달라 기간 문장을 확인할 수 없음 (#172 리뷰)
).split()

# R51·K21은 만 13세부터 고른 문장만 연결해서 뺐다 (test_teen_guide_content.py)
# 제외 20개 + 보류였다가 제외로 정한 P07. S335는 12-22 다음 묶음에서 좁은 focus로 다시 열었다(LINKED)
EXCLUDED = (
    "P07 S06 E34 E343 R04 S80 M25 S61 M65 S92 S62 K07 K01 S13 M54 R07 K58 S33 S330 S331 S336 S337 M77 R68".split()
)

# 어느 나이에도 나가면 안 되는 말: 약 용량·항진균제·약용 샴푸·면역 조절 연고·성인 기저질환·생식기
NEVER_SHOWN = (
    "mg", "항진균제", "약용 샴푸", "케토코나졸", "칼시뉴린", "타크로리무스", "파킨슨",
    "콘돔", "생식기", "양성자펌프", "제산제", "술, 담배",
)  # fmt: skip


def sns(code, age):
    return [d.sn for d in docs_for([code], age)]


def guide_sentences(code, age):
    pre = load_prefetched()
    return [item["text"] for d in docs_for([code], age) for _, _, item in doc_items(d, pre[str(d.sn)], age * 12)]


def test_batch3_rows_are_all_reviewed():
    entries = load_map()
    assert [c for c in BATCH3 if c not in entries] == []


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


def test_acute_hemorrhagic_conjunctivitis_gets_no_document_even_by_name():
    # B303은 none이라 챗봇이 공식 병명 글자로 문서를 다시 찾지도 않는다 (#172 리뷰: 5270의 기간 문장)
    from app.services.chat import rag

    for age in AGES:
        assert rag.kdca_passages(["B303"], age * 12, False, "급성 유행성 출혈성 결막염") == [], age


def test_knee_sprain_uses_the_same_rest_ice_lines_as_ankle():
    assert guide_sentences("S834", 8) == guide_sentences("S934", 8)


def test_athletes_foot_tells_parents_to_be_treated_too():
    assert any("부모도 같이 치료" in t for t in guide_sentences("B353", 8))


def test_viral_conjunctivitis_warns_against_eye_patch_and_salt_water():
    texts = guide_sentences("B30", 5)
    assert any("안대는 하지 않는" in t for t in texts)
    assert any("수영장" in t for t in texts)
