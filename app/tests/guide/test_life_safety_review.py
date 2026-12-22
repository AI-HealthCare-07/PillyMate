"""진료·관찰 문장이 챗봇·여러 병명·기본 가이드에서 빠지지 않는지 (#243 리뷰). DB·LLM 없이 돈다.

- 챗봇이 life만 읽어 lifeSafety·lifeObserve로 옮긴 문장을 받지 못했다.
- 여러 문서의 합계 상한(MAX_TOTAL)이 뒤 문서의 진료 문장을 잘랐다.
- 기본 가이드면 원문이 보여도 hasGuide가 늘 False였다.
- '정확한 근거 없이 제한하면 …'(함부로 하지 말라는 주의)을 근거가 불확실한 돌봄으로 보고 숨겼다.
"""

from itertools import permutations

import pytest

from app.services.chat.bot import chat_context
from app.services.guide.kdca_doc_map import SYMPTOM_DOCS, doc_for_sn, docs_for
from app.services.guide.kdca_home_care import (
    MAX_TOTAL,
    RESERVED,
    _template_from_docs,
    doc_items,
    kdca_home_care_template,
    load_prefetched,
)
from app.services.guide.service import generate_guide
from app.services.guide.view import build_life, build_life_context, build_life_safety, curate, to_view
from app.tests.guide.test_guide_view import CHILD, MEDS
from app.tests.guide.test_life_safety_split import BREATH, CROUP_RX, UNKNOWN, answer, fail

DEHYDRATION = "소변량이 현저히 줄거나"
FEVER_SN = SYMPTOM_DOCS["열"]


def chat_of(rx: dict, llm=None) -> tuple[dict, dict]:
    view = to_view(generate_guide(CHILD, rx, MEDS, call_llm=llm or answer(lambda c: c[:10])))
    return view, chat_context(view, {})


# ---- 1. 챗봇


@pytest.mark.parametrize(
    "rx, sentence",
    [(CROUP_RX, BREATH), ({**UNKNOWN, "symptoms": ["열"]}, DEHYDRATION)],
    ids=["croup_breath", "fever_dehydration"],
)
def test_chat_gets_see_doctor_sentences(rx, sentence):
    view, ctx = chat_of(rx)
    assert any(sentence in t for t in view["lifeSafety"]) and not any(sentence in t for t in view["life"])
    assert any(sentence in t for t in ctx["home_care"])
    # 생활 안내는 그대로 앞에 있고, 화면의 진료 문장은 하나도 빠지지 않는다
    assert ctx["home_care"][: len(view["life"])] == view["life"]
    assert set(view["lifeSafety"]) <= set(ctx["home_care"])


def test_chat_gets_observe_actions():
    view, ctx = chat_of(UNKNOWN)
    assert view["lifeObserve"]["actions"]
    assert set(view["lifeObserve"]["actions"]) <= set(ctx["home_care"])


def test_chat_home_care_has_no_repeated_sentence():
    ctx = chat_context(
        {
            "life": ["가", "나"],
            "lifeObserve": {"title": "t", "why": None, "actions": ["나", "다"]},
            "lifeSafety": ["다", "라"],
        },
        {},
    )
    assert ctx["home_care"] == ["가", "나", "다", "라"]


@pytest.mark.parametrize("extra", [{}, {"lifeObserve": None, "lifeSafety": None}], ids=["missing", "null"])
def test_chat_reads_guides_stored_without_the_new_fields(extra):
    assert chat_context({"life": ["쉬게 해 주세요."], **extra}, {})["home_care"] == ["쉬게 해 주세요."]
    assert chat_context(extra, {})["home_care"] == []


# ---- 2. 여러 병명


def reserved_ids(docs, age_months: int) -> set[str]:
    pre = load_prefetched()
    return {
        i["id"]
        for d in docs
        if str(d.sn) in pre
        for key, _, i in doc_items(d, pre[str(d.sn)], age_months)
        if key in RESERVED
    }


def by_kind(tpl: dict) -> tuple[set[str], list[str]]:
    safety, general = set(), []
    for s in tpl["sections"]:
        ids = [i["id"] for i in s["items"]]
        if s["key"] in RESERVED:
            safety.update(ids)
        else:
            general.extend(ids)
    return safety, general


@pytest.mark.parametrize("codes", list(permutations(["B01", "R50"])), ids="+".join)
def test_two_diagnoses_keep_the_dehydration_sentence(codes):
    """리뷰 사례: B01+R50, 만 3세. 기호 순서를 바꿔도 같다."""
    rx = {**UNKNOWN, "diagnosis_extracted": ",".join(codes)}
    tpl = kdca_home_care_template(rx, 36)
    texts = [i["text"] for s in tpl["sections"] if s["key"] == "see_doctor" for i in s["items"]]
    assert any(DEHYDRATION in t for t in texts)
    assert by_kind(tpl)[0] == reserved_ids(docs_for(list(codes), 3), 36)


@pytest.mark.parametrize("age_months", [12, 36, 96, 156])
def test_reserved_sentences_survive_any_document_order(age_months):
    """진료·관찰 문장은 문서 순서와 상관없이 모두 남고, 일반 생활 안내는 지금처럼 MAX_TOTAL개까지다."""
    codes = ["B01", "J05", "J18", "R50"]  # 수두·크루프·폐렴·발열
    docs = list({d.sn: d for c in codes for d in docs_for([c], age_months // 12)}.values())
    assert len(docs) >= 3
    expected = reserved_ids(docs, age_months)
    for order in permutations(docs):
        safety, general = by_kind(_template_from_docs(list(order), age_months, load_prefetched(), "t"))
        assert safety == expected
        assert len(general) == MAX_TOTAL


# ---- 3. 기본 가이드 문구


def fever_guide(**over) -> dict:
    text = next(
        i["text"] for k, _, i in doc_items(doc_for_sn(FEVER_SN), load_prefetched()[str(FEVER_SN)], 36) if k == "home"
    )
    return {
        "status": "fallback",
        "symptoms": ["열", "변비", "기침"],
        "home_care": {
            "template_id": f"KDCA-{FEVER_SN}",
            "sections": [{"key": "home", "items": [{"template_item_id": f"kdca.{FEVER_SN}.1", "text": text}]}],
        },
        "life_symptoms": [
            {"symptom": "열", "source": f"KDCA-{FEVER_SN}"},
            {"symptom": "변비", "source": f"KDCA-{SYMPTOM_DOCS['변비']}"},
            {"symptom": "기침", "source": None},
        ],
        **over,
    }


def has_guide(guide: dict) -> list[bool]:
    return [s["hasGuide"] for s in build_life_context(guide, "symptom", None)["symptoms"]]


def test_fallback_says_guide_only_for_sentences_on_screen():
    g = fever_guide()
    assert build_life(g)
    # 변비는 자료 이름만 저장되고 문장이 없으므로 False
    assert has_guide(g) == [True, False, False]
    assert has_guide(fever_guide(home_care={"template_id": "none", "sections": []})) == [False, False, False]


def test_old_fallback_without_life_symptoms():
    old = fever_guide(home_care={"template_id": "none", "sections": []})
    del old["life_symptoms"]
    assert has_guide(old) == [False, False, False]


@pytest.mark.parametrize("symptom", ["열", "변비"])
def test_generated_fallback_notice_matches_the_screen(symptom):
    """'원문을 보여 드려요'는 그 문서의 문장이 화면에 있을 때만. 기본 가이드에 원문을 넣든(#242) 넣지 않든(지금) 맞아야 한다."""
    v = to_view(generate_guide(CHILD, {**UNKNOWN, "symptoms": [symptom]}, MEDS, call_llm=fail))
    assert v["status"] == "fallback"
    prefix = f"kdca.{SYMPTOM_DOCS[symptom]}."
    quotes = {
        i["text"]
        for s in v["detail"]["home_care"]["sections"]
        for i in s["items"]
        if i["template_item_id"].startswith(prefix)
    }
    on_screen = bool(quotes & {*v["life"], *v["lifeSafety"]})
    assert v["lifeContext"]["symptoms"] == [{"symptom": symptom, "hasGuide": on_screen, "hasDoc": True}]


# ---- 4. 근거가 불확실한 돌봄과 주의 문장


def test_warning_against_groundless_restriction_is_not_uncertain_care():
    """'근거 없이 …하면 위험하다'는 돌봄의 근거가 없다는 말이 아니라 하지 말라는 주의다."""
    diet = "그러한 음식들은 성장에 꼭 필요한 영양분을 함유하고 있으므로 정확한 근거 없이 제한하면 영양 결핍, 성장 장애가 발생할 수 있습니다."
    assert curate(diet, "kdca.6582.1") == "show"
    assert curate("이 방법은 확실한 근거 없는 치료입니다.", "kdca.1.1") == "hide"


def test_croup_cold_air_stays_hidden_but_danger_and_see_doctor_stay():
    """찬 공기 문장은 권하는 말과 주의가 한 문장이라(원문 변경 금지) 할 일 목록에 싣지 않는다. 진료 조건은 그대로 보인다."""
    view, _ = chat_of(CROUP_RX, answer(lambda c: c))
    shown = view["life"] + view["lifeSafety"]
    assert not [t for t in shown if "찬 공기" in t or "차가운 공기" in t]
    assert any(BREATH in t for t in build_life_safety(view["detail"])) and view["danger"]
