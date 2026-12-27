"""소아 다빈도 4묶음(8개) 질병관리청 문서 연결 — 검수 근거: docs/drug-data/references/2026-12-13_질병관리청_소아다빈도_검수_thgPwls98.md

가이드(doc_items)와 챗봇(kdca_doc_passages)에 실제로 나가는 문장을 만 1·3·5·8·15세로 확인한다.
이 묶음으로 소아 다빈도 83개 검수가 끝나서, 연결표에 `todo` 줄이 남지 않았는지도 본다.
"""

import json

import pytest

from app.services.chat.rag import kdca_doc_passages
from app.services.guide.kdca_doc_map import MAP_PATH, docs_for, load_map
from app.services.guide.kdca_home_care import doc_items, load_prefetched

AGES = (1, 3, 5, 8, 15)

BATCH4 = "M76 L60 R42 S43 L73 F32 G43 N94".split()

LINKED = {
    "G43": 6557,  # 편두통
    "G430": 6557,
    "G431": 6557,
    "G438": 6557,
}

# 편두통지속상태·합병된 편두통은 응급 진료 대상
BLOCKED = ("G432", "G433")

# 제외 5개 + 보류였다가 제외로 정한 L60·F32
EXCLUDED = "M76 L60 R42 S43 S430 L73 F32 N94".split()

# 어느 나이에도 나가면 안 되는 말: 약 이름·피임·시술
NEVER_SHOWN = ("트립탄", "mg", "경구피임", "자궁내", "페놀", "전기소작", "콘돔", "생식기")

# G43 뺄 말 (#172 리뷰): 어른 대상 문장('직업, 가사, 학업 능률', '명상, 요가'), 그 자리를 채우던 유발 요인 문장('와인, 맥주'),
# 챗봇 문단의 '에스트로겐 용량'
G43_EXCLUDE = ("직업", "명상", "와인", "에스트로겐")

# G43 가이드에 나가는 14문장 (만 1·3·5·8·15세 모두 같음)
G43_GUIDE = [
    "두통 일기를 기록합니다.",
    "언제 두통이 시작되었으며 얼마간 지속되었는지, 어떻게 두통이 완화되었는지를 기록합니다.",
    "편두통 발작이 시작되기 24시간 전부터의 음식 섭취, 스트레스, 하루 중 기분, 두통이 시작될 때 어떤 일을 하고 있었는지도 기록합니다.",
    "매일 30분 이상 긴장을 완화하는 활동을 합니다.",
    "충분한 수면을 취합니다.",
    "수면이 부족해도, 과해도 두통이 생길 수 있습니다.",
    "낮에 피곤하지 않도록 충분하고 적절한 수면을 취하는 것이 중요합니다.",
    "충분한 휴식을 취합니다.",
    "편두통이 시작되면 가급적 조용한 곳에서 휴식을 취합니다.",
    "통증이 느껴지는 부위의 두피를 부드럽게 마사지합니다.",
    # 병원에 가야 할 때(see_doctor)는 문서 끝쪽에 있어도 자리를 먼저 받는다(생활 안내 품질 개선 12-21)
    "평소에 두통이 있었더라도 양상이 변하거나 갑자기 다른 증상이 생겼다면 즉시 병원을 방문해야 합니다.",
    "예방 치료제의 사용 여부와 상관없이 생활 습관을 관리하면 도움이 됩니다.",
    "편두통 유발요인을 제거합니다.",
    "과거에 편두통 발작을 일으켰던 음식을 피하고, 다른 원인이 편두통 발생과 관련이 있었다면 역시 피하는 것이 좋습니다.",
]


def sns(code, age):
    return [d.sn for d in docs_for([code], age)]


def guide_sentences(code, age):
    pre = load_prefetched()
    return [item["text"] for d in docs_for([code], age) for _, _, item in doc_items(d, pre[str(d.sn)], age * 12)]


def test_batch4_rows_are_all_reviewed():
    entries = load_map()
    assert [c for c in BATCH4 if c not in entries] == []


def test_no_todo_rows_left_in_the_map():
    rows = json.loads(MAP_PATH.read_text(encoding="utf-8"))["entries"]
    assert [e["code"] for e in rows if e["status"] != "done"] == []


@pytest.mark.parametrize("age", AGES)
@pytest.mark.parametrize(("code", "sn"), LINKED.items())
def test_confirmed_codes_link_their_document(code, sn, age):
    assert sns(code, age) == [sn]


@pytest.mark.parametrize("code", BLOCKED + tuple(EXCLUDED))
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


def test_migraine_sends_headache_diary_and_sleep():
    texts = guide_sentences("G43", 15)
    assert any("두통 일기" in t for t in texts)
    assert any("충분한 수면" in t for t in texts)


@pytest.mark.parametrize("age", AGES)
def test_migraine_guide_sentences_are_fixed_for_every_age(age):
    assert guide_sentences("G43", age) == G43_GUIDE


@pytest.mark.parametrize("code", LINKED)
def test_migraine_chatbot_passages_have_no_excluded_words(code):
    pre = load_prefetched()
    for age in AGES:
        for d in docs_for([code], age):
            texts = [p.text for p in kdca_doc_passages(d.sn, pre[str(d.sn)], d, age * 12)]
            assert texts, (code, age)
            assert [w for t in texts for w in G43_EXCLUDE if w in t] == [], (code, age)
