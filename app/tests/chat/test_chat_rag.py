"""챗봇 RAG (app/services/chat/rag.py): 지금 처방 관련 공공 원문 문단 찾기, 질병관리청 원문 그대로 인용."""

import copy
import re
from typing import Any

from app.services.chat.bot import answer_chat, plain_terms
from app.services.chat.rag import (
    Passage,
    auto_quote_ids,
    collect_passages,
    docs_from_text,
    quotes_text,
    references_block,
    search,
    split_passages,
    unsafe_sentence,
)
from app.services.guide.kdca_home_care import load_prefetched
from app.tests.chat.test_chat_bot import GUIDE, RX

K1 = Passage(
    "K1101-1",
    "kdca",
    "비부비동염",
    "치료",
    "생리식염수 코 세척은 만성 비부비동염 치료에 중요하며 적극적으로 권장됩니다.",
)
K2 = Passage("K1101-2", "kdca", "비부비동염", "요약문", "증상으로는 코막힘, 콧물, 얼굴 통증, 후각 저하 등이 있습니다.")
K3 = Passage(
    "K1101-13",
    "kdca",
    "비부비동염",
    "치료",
    "깨끗한 물에 코 세척 전용 분말을 섞어 생리식염수를 만들고 미지근한 상태로 사용합니다. "
    "머리를 아래로 숙이고 한쪽 콧구멍으로 넣어 반대쪽으로 흘러나오게 합니다.",
)
M1 = Passage("M200403720-1", "mfds", "세파클러건조시럽", "부작용", "설사, 구역, 구토가 나타날 수 있습니다.")


class RecordLLM:
    def __init__(self, answer: str, category: str = "home_care", quote_ids: list[str] | None = None) -> None:
        self.out = {"answer": answer, "category": category, "quote_ids": quote_ids or []}
        self.messages: list[dict[str, Any]] = []

    def __call__(self, system: list[str], messages: list[dict[str, Any]]) -> dict[str, Any]:
        self.messages = messages
        return self.out


# ---------------------------------------------------------------- 원문 다루기
def test_split_keeps_sentences_verbatim_and_drops_unsafe():
    text = "코 세척은 중요합니다. 만성 환자는 1회 200 mL 이상의 코 세척을 권고합니다.\n• 성인은 하루 두 번 합니다. • 미지근한 물을 씁니다."
    chunks = split_passages(text, drop_unsafe=True)
    joined = " ".join(chunks)
    assert "200 mL" not in joined and "성인" not in joined
    assert "코 세척은 중요합니다." in joined and "• 미지근한 물을 씁니다." in joined  # 마침표·글머리표 그대로
    assert unsafe_sentence("1회 5mL 먹입니다.") and not unsafe_sentence("손을 자주 씻습니다.")


def test_every_kdca_sentence_is_verbatim():
    """질병관리청 글은 공공누리 제4유형(변경 금지): 문단을 만들 때 쓰는 모든 문장이 원문에 글자 그대로 있어야 한다."""
    from app.services.chat.rag import _SENTENCE_END

    for raw in load_prefetched().values():
        for sec in raw["sections"]:
            text = sec["text"]
            for line in re.split(r"\n+", text):
                for sentence in _SENTENCE_END.split(line.strip(" \u200b\t")):
                    assert sentence.strip() in text


def test_docs_from_text_maps_parent_words():
    prefetched = load_prefetched()
    assert docs_from_text("축농증", prefetched) == [1101]
    assert docs_from_text("장염", prefetched) == [6756]
    assert docs_from_text("천식", prefetched) == [6784]  # 제목이 그대로 들어 있으면 연결표 없이
    assert docs_from_text("눈병", prefetched) == []  # 뜻이 여러 개라 넣지 않음


def test_collect_passages_for_sinusitis_without_codes():
    meds = [{"name": "챔프시럽(아세트아미노펜)", "route": "내복"}]
    passages = collect_passages([], 4, "부비동염", meds)
    assert passages and all(p.source in ("kdca", "mfds") for p in passages)
    assert not any("200 mL" in p.text or "성인" in p.text for p in passages)


def test_collect_passages_never_raises(monkeypatch):
    import app.services.chat.rag as rag

    monkeypatch.setattr(rag, "kdca_passages", lambda *a, **k: (_ for _ in ()).throw(OSError("파일 없음")))
    assert collect_passages(["J01"], 4, "부비동염", []) == []


def test_search_picks_related_passage():
    found = search("코 세척은 어떻게 해요?", [K2, K1, M1])
    assert found and found[0] is K1
    assert search("", [K1]) == [] and search("코 세척", []) == []


# ---------------------------------------------------------------- 인용
def test_quotes_only_shown_kdca_ids_verbatim():
    text, sources = quotes_text(["K1101-1", "M200403720-1", "K9999-1"], [K1, M1])
    assert text.startswith(f"“{K1.text}”") and "출처: 질병관리청 국가건강정보포털 「비부비동염」" in text
    assert "설사" not in text  # 식약처 문단은 인용하지 않음 (LLM이 풀어서 답함)
    assert sources == [{"title": "비부비동염", "url": ""}]
    assert quotes_text([], [K1]) == ("", [])


def test_references_block_lists_ids():
    block = references_block([K1, M1])
    assert block.startswith("<참고_자료>") and "[K1101-1] (질병관리청 · 비부비동염 · 치료)" in block
    assert "[M200403720-1] (식약처 · 세파클러건조시럽 · 부작용)" in block
    assert references_block([]) == ""


# ---------------------------------------------------------------- answer_chat에 붙이기
def test_answer_chat_puts_references_before_question_and_appends_quote():
    llm = RecordLLM("코 세척 방법은 아래 질병관리청 안내를 참고해 주세요.", quote_ids=["K1101-1"])
    out = answer_chat(GUIDE, RX, "코 세척은 어떻게 해요?", call_llm=llm, passages=[K1, K2, M1])
    last = llm.messages[-1]["content"]
    assert last.startswith("<참고_자료>") and last.endswith("코 세척은 어떻게 해요?")
    assert f"“{K1.text}”" in out["reply"] and out["sources"] == [{"title": "비부비동염", "url": ""}]


def test_answer_chat_without_passages_is_unchanged():
    llm = RecordLLM("실온에 보관해요.", "medication_use")
    out = answer_chat(GUIDE, RX, "시럽은 어떻게 보관해요?", call_llm=llm)
    assert llm.messages[-1]["content"] == "시럽은 어떻게 보관해요?"
    assert out == {"reply": "실온에 보관해요.", "category": "medication_use", "needs_professional": False}


def test_answer_chat_ignores_quote_ids_not_shown():
    llm = RecordLLM("확인해 주세요.", quote_ids=["K1101-99"])
    out = answer_chat(GUIDE, RX, "코 세척은 어떻게 해요?", call_llm=llm, passages=[K1])
    assert "출처" not in out["reply"] and "sources" not in out


def test_certain_emergency_skips_rag():
    llm = RecordLLM("무시됨")
    out = answer_chat(copy.deepcopy(GUIDE), RX, "아이가 숨을 잘 못 쉬어요", call_llm=llm, passages=[K1])
    assert llm.messages == [] and "sources" not in out


# ---------------------------------------------------------------- G1 수정 (12/7): 자동 인용, 내부 이름 바꾸기
def test_auto_quote_picks_passage_the_answer_paraphrases():
    answer = "미지근한 생리식염수를 만들어 고개를 숙이고 한쪽 콧구멍으로 넣어 반대쪽으로 흘러나오게 해 주세요."
    assert auto_quote_ids(answer, "코 세척은 어떻게 해요?", [K1, K3, M1]) == ["K1101-13"]


def test_auto_quote_skips_unrelated_or_no_answer():
    shown = [K1, K3, M1]
    assert auto_quote_ids("코 세척 방법은 약사에게 물어보세요.", "코 세척은 어떻게 해요?", shown) == []
    no_answer = "미지근한 생리식염수 방법은 참고 자료에 나와 있지 않아요. 의사에게 물어보세요."
    assert auto_quote_ids(no_answer, "코 세척은 어떻게 해요?", shown) == []
    # 식약처 문단은 인용하지 않는다 (LLM이 풀어서 답함)
    assert auto_quote_ids("설사, 구역, 구토가 나타날 수 있어요.", "부작용 있어요?", [M1]) == []


def test_answer_chat_auto_quotes_when_llm_forgot_ids():
    llm = RecordLLM("미지근한 생리식염수를 만들어 고개를 숙이고 한쪽 콧구멍으로 넣어 반대쪽으로 흘러나오게 해 주세요.")
    out = answer_chat(GUIDE, RX, "코 세척은 어떻게 해요?", call_llm=llm, passages=[K3, M1])
    assert f"“{K3.text}”" in out["reply"] and out["sources"] == [{"title": "비부비동염", "url": ""}]


def test_plain_terms_replaces_internal_names():
    assert plain_terms("처방_정보에는 없고 <참고_자료>에도 없어요.") == "처방 내용에는 없고 참고 자료에도 없어요."
    llm = RecordLLM("그 내용은 처방_정보에 없어요. 약사에게 물어보세요.")
    out = answer_chat(GUIDE, RX, "수영해도 돼요?", call_llm=llm, passages=[K1])
    assert "처방_정보" not in out["reply"] and "처방 내용" in out["reply"]
