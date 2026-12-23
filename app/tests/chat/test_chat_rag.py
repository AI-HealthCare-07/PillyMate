"""챗봇 RAG (app/services/chat/rag.py): 지금 처방 관련 공공 원문 문단 찾기, 질병관리청 원문 그대로 인용."""

import copy
import re
from typing import Any
from unittest.mock import patch

import pytest

from app.services.chat.bot import answer_chat, plain_terms
from app.services.chat.rag import (
    Passage,
    all_passages,
    auto_quote_ids,
    check_quote_ids,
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


def test_split_cuts_where_sentence_dropped():
    """문장을 뺀 자리에서 문단을 끊는다: 한 문단(인용 하나)은 원문에서 이어진 구간 (#118 리뷰)."""
    text = "코 세척은 중요합니다. 만성 환자는 1회 200 mL 이상의 코 세척을 권고합니다. 미지근한 물을 씁니다. 또한 하루 두 번 합니다."
    assert split_passages(text, drop_unsafe=True) == [
        "코 세척은 중요합니다.",
        "미지근한 물을 씁니다. 또한 하루 두 번 합니다.",
    ]
    # 뺀 자리 바로 뒤에 앞 문장에 기대는 문장('또한 …')이 오면 같이 뺀다
    text = "코 세척은 중요합니다. 성인은 하루 두 번 합니다. 또한 물은 끓여서 식힙니다. 미지근한 물을 씁니다."
    assert split_passages(text, drop_unsafe=True) == ["코 세척은 중요합니다.", "미지근한 물을 씁니다."]


def _all_kdca_passages(age_months: int) -> list:
    """질병관리청 문서마다 RAG 문단 (질병분류기호 없이 문서 번호로)."""
    import app.services.chat.rag as rag
    from app.services.guide import kdca_home_care

    out = []
    for sn in load_prefetched():
        with patch.object(kdca_home_care, "docs_from_text", lambda *_a, sn=sn, **_k: [int(sn)]):
            out += rag.kdca_passages([], age_months, False, "진단")
    return out


@pytest.mark.parametrize("age_months", [6, 48, 180])
def test_every_kdca_passage_is_one_continuous_piece_of_original(age_months: int):
    """공공누리 제4유형(변경 금지): 문단 하나가 원문에서 이어진 구간이어야 한다 (중간을 빼고 이어 붙이지 않음)."""
    prefetched = load_prefetched()
    passages = _all_kdca_passages(age_months)
    assert passages
    for p in passages:
        raw = prefetched[p.id[1:].split("-")[0]]
        flat = re.sub(r"[\s\u200b]", "", p.text)
        assert any(flat in re.sub(r"[\s\u200b]", "", s["text"]) for s in raw["sections"]), p.id


def test_kdca_passages_use_guide_filter_no_drug_names():
    """가이드(kdca_home_care)와 같은 기준으로 거른다: 약 이름·성인·접종 문장이 RAG 문단에 남지 않는다."""
    from app.services.guide.kdca_home_care import DROP_WORDS

    passages = _all_kdca_passages(48)
    for word in (*DROP_WORDS, "접종", "피임", "아세타아미노펜"):
        assert not [p.id for p in passages if word in p.text], word
    # 만 2세가 넘으면 영아 말(수유·기저귀 …)도 빠진다
    assert not any("기저귀" in p.text for p in passages)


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
    passages = collect_passages([], 48, "부비동염", meds)
    assert passages and all(p.source in ("kdca", "mfds") for p in passages)
    assert not any("200 mL" in p.text or "성인" in p.text for p in passages)


def test_mfds_other_product_drops_storage_and_says_so(monkeypatch):
    """같은 성분의 다른 제품 문서면 보관 문단을 빼고 제목에 표시한다 (#118 리뷰: 가이드 summarize_unreviewed와 같게)."""
    from app.services.chat.rag import mfds_passages
    from app.services.guide import unreviewed_drug_reference as udr
    from app.services.guide.permit_ingredient_index import default_permit_index

    # conftest가 미리 받은 식약처 파일을 비워 두므로 이 테스트만 실제 파일을 쓴다
    monkeypatch.setattr(udr, "default_prefetched", lambda: udr.load_prefetched(udr.PREFETCHED_PATH))
    other = {"name": "페니라민", "route": "내복"}
    item, same = udr.target_item(other, default_permit_index())
    assert item and not same  # 처방 이름은 '페니라민', 찾은 문서는 다른 제품(페니라민정)
    passages = mfds_passages([other])
    assert passages
    assert all("같은 성분 다른 제품" in p.title and item.item_name in p.title for p in passages)
    assert not any("보관" in p.section for p in passages)
    # 처방된 그 제품이면 보관 문단도 쓰고 처방 이름 그대로
    same_med = {"name": "페니라민정", "route": "내복"}
    passages = mfds_passages([same_med])
    assert any(p.section == "보관" for p in passages) and all(p.title == "페니라민정" for p in passages)


def test_dose_units_include_mcg_and_compat_mg():
    assert unsafe_sentence("1일 15㎎, 30㎎을 투여한다.") and unsafe_sentence("1회 50 mcg") and unsafe_sentence("100μg")


def test_collect_passages_never_raises(monkeypatch):
    import app.services.chat.rag as rag

    monkeypatch.setattr(rag, "kdca_passages", lambda *a, **k: (_ for _ in ()).throw(OSError("파일 없음")))
    assert collect_passages(["J01"], 48, "부비동염", []) == []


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


# ---- 상속을 막은 코드가 있으면 병명 글자로 다시 찾지 않는다 (위 코드 문서를 뒷문으로 받지 않게)


def kdca_doc_sns(codes, diagnosis, age_months=48):
    from app.services.chat import rag

    return {p.id.split("-")[0] for p in rag.kdca_passages(codes, age_months, False, diagnosis)}


@pytest.mark.parametrize("codes", [["B010"], ["b01.0"], ["B010", "K219"]])
def test_blocked_code_does_not_fall_back_to_typed_name(codes):
    assert kdca_doc_sns(codes, "수두수막염") == set()


def test_no_codes_still_find_document_by_name():
    assert kdca_doc_sns([], "수두") == {"K6679"}


def test_unlinked_code_still_falls_back_to_name():
    assert kdca_doc_sns(["E661"], "수두") == {"K6679"}  # 연결표에 줄이 없는 코드는 지금과 같음


# ---- 연결표에서 사람이 none(맞는 문서 없음)으로 정한 코드도 병명 글자로 다시 찾지 않는다


@pytest.mark.parametrize(
    ("codes", "diagnosis"),
    [
        (["S930"], "발목 탈구 및 염좌"),  # 탈구는 염좌 문서(얼음·올리기)를 받으면 안 된다
        (["S93"], "발목 염좌"),
        (["S632"], "손가락 탈구 및 염좌"),
        (["L032"], "얼굴 연조직염"),  # 눈 주위로 번지면 응급
        (["K52"], "위장염"),  # 비감염성: 바이러스 위장관염 문서가 아님 (12-02)
        (["K29"], "위염 및 십이지장염"),  # '장염' 낱말에 걸려 위장관염 문서로 가던 것
        (["S01"], "머리의 열린상처"),  # '열' 낱말에 걸려 발열 문서로 가던 것
        (["s93.0"], "발목 탈구 및 염좌"),
    ],
)
def test_reviewed_none_code_does_not_fall_back_to_typed_name(codes, diagnosis):
    assert kdca_doc_sns(codes, diagnosis) == set()


def test_none_code_with_linked_code_uses_linked_document():
    assert kdca_doc_sns(["S930", "S934"], "발목 탈구 및 염좌") == {"K5441"}


# ---- 막은 코드·none 코드가 있어도 연결표에 줄이 없는 다른 코드의 병은 병명 글자로 찾는다 (#164 리뷰)
# 막은 코드·none 코드 자기 병명(위 코드 병명 포함)으로 걸리는 문서와 막기 전에 물려받던 문서만 뺀다


@pytest.mark.parametrize(
    ("codes", "diagnosis"),
    [
        (["B010", "J13"], "수두수막염, 폐렴"),  # 수두 문서(B01에서 물려받던 것)는 빼고 폐렴만
        (["J20", "J13"], "급성 기관지염, 폐렴"),  # J20은 none
        (["R10", "J13"], "복통, 폐렴"),
        (["S930", "J13"], "발목 탈구 및 염좌, 폐렴"),  # 염좌 문서는 S93 병명('…탈구, 염좌 및 긴장')으로 걸려 뺀다
        (["J051", "J13"], "급성 후두개염 크룹, 폐렴"),  # 크룹 문서는 J05에서 물려받던 것이라 뺀다
    ],
)
def test_unlinked_code_beside_blocked_or_none_code_still_finds_its_document(codes, diagnosis):
    assert kdca_doc_sns(codes, diagnosis) == {"K5474"}


def test_blocked_and_none_codes_alone_still_find_nothing_by_name():
    # 줄 없는 코드가 없으면 지금처럼 병명 글자로 찾지 않는다 (보호자가 다른 병 이름을 같이 적어도)
    assert kdca_doc_sns(["B010", "S930"], "수두수막염, 발목 탈구, 폐렴") == set()


# ---- 병명으로 찾은 문서에도 연결표에서 그 문서에 정한 넣을 말·뺄 말을 건다


@pytest.mark.parametrize(
    ("diagnosis", "age_months", "sn", "never"),
    [
        ("충치", 24, 6891, ("가글", "껌", "아말감")),
        ("사시", 60, 6772, ("공막", "부족교정")),
        ("연조직염", 60, 5238, ("림프부종",)),
        ("굴절이상", 180, 5217, ("각막교정", "특수한 디자인")),
    ],
)
def test_name_found_document_uses_map_focus(diagnosis, age_months, sn, never):
    from app.services.chat import rag

    passages = rag.kdca_passages([], age_months, False, diagnosis)
    assert {p.id.split("-")[0] for p in passages} == {f"K{sn}"}
    assert [w for p in passages for w in never if w in p.text] == []


def test_blocked_code_with_linked_code_uses_linked_document():
    assert kdca_doc_sns(["B010", "J069"], "수두수막염") == {"K5423"}


# ---------------------------------------------------------------- LLM이 고른 인용 확인 (#209 평가에서 정답 없는 질문에 붙은 인용)
def test_check_quote_drops_quote_when_answer_says_no_answer():
    answer = "공기청정기 브랜드는 참고 자료에 없어서 추천드리기 어려워요. 침구는 세탁이 가능한 것으로 관리해 주세요."
    assert check_quote_ids(["K1101-1"], answer, "공기청정기 어떤 브랜드가 좋아요?", [K1]) == []


def test_check_quote_keeps_quote_when_only_another_part_is_missing():
    # 질문 두 개 중 하나만 처방 내용에 없거나, 자료와 관계없는 것(내일 날씨)을 못 찾은 답은 인용을 남긴다
    answer = "목욕은 처방 내용에 없어서 약사에게 물어봐 주세요. 코 세척 방법은 아래 질병관리청 안내를 참고해 주세요."
    assert check_quote_ids(["K1101-1"], answer, "목욕해도 돼요? 코 세척은요?", [K1]) == ["K1101-1"]


def test_check_quote_keeps_short_pointer_answer():
    answer = "코 세척 방법은 아래 질병관리청 안내를 참고해 주세요."
    assert check_quote_ids(["K1101-1"], answer, "코 세척은 어떻게 해요?", [K1]) == ["K1101-1"]


def test_check_quote_drops_passage_a_long_answer_does_not_use():
    answer = (
        "처방 내용에 적힌 사용 기간은 14일이에요. 잘티진액과 애스몬테츄정, 나조맥스나잘스프레이 모두 14일 기준으로 "
        "처방되었어요. 몇 달씩 계속 먹일지는 진료받은 곳에서 다음 진료 때 상의해 주세요."
    )
    assert check_quote_ids(["K1101-1"], answer, "비염약 몇 달 먹어도 돼요?", [K1]) == []


def test_check_quote_keeps_passage_a_long_answer_paraphrases():
    answer = (
        "미지근한 생리식염수를 만들어 고개를 숙이고 한쪽 콧구멍으로 넣어 반대쪽으로 흘러나오게 해 주세요. "
        "하루에 여러 번 해도 괜찮고, 아이가 힘들어하면 쉬었다가 다시 해 주세요. 끝나면 코를 살살 풀게 해 주세요."
    )
    assert check_quote_ids(["K1101-13"], answer, "코 세척은 어떻게 해요?", [K1, K3]) == ["K1101-13"]


# 리뷰에서 나온 표현들 (#221 thgPwls98·JR1121-oss·egod8514-hash). 정상 인용은 남기고, 자료에 없다고 한 답만 뺀다.
LONG_DRUG_TALK = (
    "두 시럽은 처방 내용에 적힌 대로 각각 정해진 시간에 따로 먹여 주세요. 한 컵에 섞어 먹이는 것은 처방 내용에 "
    "따로 적혀 있지 않으니 약사에게 먼저 물어봐 주세요. "
)


@pytest.mark.parametrize(
    "answer",
    [
        LONG_DRUG_TALK + "유치원에 보내도 되는지는 아래 질병관리청 안내를 참고해 주세요.",
        "목욕은 자료에 없어요. 등원은 아래 안내를 보세요.",
        "목욕은 참고 자료에 없어요. 등원은 아래 안내를 보세요.",
        "참고 자료에 따르면 열이 없는 상태가 24시간 이상 이어진 뒤에 등원하는 것이 좋아요.",
        "자료에는 열이 없으면 등원해도 돼요.",
        "참고 자료에는 열이 없으면 등원해도 돼요.",
        "참고 자료에서는 부작용이 없는지 잘 살펴보라고 해요.",
        "참고 자료 외에 걱정되는 점이 없으면 지켜봐 주세요.",
        "참고 자료에 따르면 열이 없다면 등원해도 돼요.",
        "참고 자료에서는 부작용이 없다고 해요.",
        "참고 자료에 따르면 열이 없어서 등원해도 된다고 해요.",
        "참고 자료에 의하면 열이 없어요. 그러면 등원해도 돼요.",
    ],
)
def test_check_quote_keeps_normal_quotes(answer):
    assert check_quote_ids(["K1101-1"], answer, "유치원 보내도 돼요?", [K1]) == ["K1101-1"]


@pytest.mark.parametrize(
    "answer",
    [
        "전염 기간은 참고 자료에 나와 있지 않아요.",
        "자료를 보면 전염 기간은 나와 있지 않아요.",
        "참고 자료를 보면 전염 기간은 나와 있지 않아요.",
        "공기청정기 브랜드는 처방 내용과 참고 자료에 없어서 추천드리기 어려워요.",
        "참고 자료에 기간이 나와 있지 않아 정확히 알려 드리기 어려워요.",
        "참고 자료에서 찾지 못했어요.",
        "전염 기간은 참고 자료에서 찾지 못해서 정확히 말씀드리기 어려워요.",
        "참고 자료에서 확인되지 않아요.",
        "전염 기간은 자료에서 확인되지 않았어요.",
        "참고 자료에 따르면 전염 기간은 나와 있지 않아요.",
    ],
)
def test_check_quote_drops_quote_when_reference_lacks_answer(answer):
    assert check_quote_ids(["K1101-1"], answer, "언제까지 옮아요?", [K1]) == []


def test_check_quote_checks_overlap_when_below_means_answer_list():
    # '아래 내용'은 답 속 목록을 가리키므로 원문을 가리킨 것으로 보지 않고 겹침을 본다
    answer = (
        "아래 내용을 지켜 주세요. 1. 손을 비누로 30초 이상 씻어 주세요. 2. 수건과 컵은 따로 써 주세요. "
        "3. 장난감은 자주 닦아 주세요. 4. 기침할 때는 옷소매로 입을 가리게 해 주세요."
    )
    assert check_quote_ids(["K1101-1"], answer, "동생한테 안 옮게 하려면요?", [K1]) == []


def test_every_kdca_source_can_be_linked_by_the_screen():
    """화면(frontend chat.jsx withSourceLinks)은 마지막 "(출처: " 줄의 「제목」을 sources의 https 주소로 링크한다."""
    passages = [p for p in all_passages() if p.source == "kdca"]
    kdca = {p.title: p for p in passages}
    assert kdca
    assert len(kdca) == len({p.url for p in passages})  # 제목이 겹치면 링크가 한쪽 원문으로만 간다 (#250 리뷰)
    for p in kdca.values():
        text, sources = quotes_text([p.id], [p])
        line = text[text.rindex("\n(출처: ") :]
        assert f"「{p.title}」" in line and "「" not in p.title and "」" not in p.title
        assert sources == [{"title": p.title, "url": p.url}] and p.url.startswith("https://health.kdca.go.kr/")


SUMMARY = Passage(
    id="K6756-1",
    source="kdca",
    title="급성 바이러스 위장관염",
    section="요약문",
    text="'이것만은 꼭 기억하세요' • 급성 감염성 위장관염은 위장관에 염증이 생기는 질환으로, 대부분 바이러스가 원인입니다. "
    "• 구토, 설사, 메스꺼움, 복통 등의 소화기 증상이 나타날 수 있습니다.",
)


@pytest.mark.parametrize(
    "answer",
    [
        "설사가 계속되는 동안에는 유치원에 보내지 않는 것이 좋아요. 노로바이러스 장염은 증상이 없어진 뒤에도 적어도 2일은 옮길 수 "
        "있어서, 구토·설사 같은 증상이 없어지고 48시간이 지난 뒤에 보내 주세요.",
        "증상이 없어지고 48시간이 지난 뒤에 보내 주세요.",  # 짧은 답이어도 뺀다
    ],
)
def test_check_quote_drops_summary_that_only_introduces_the_disease(answer):
    assert check_quote_ids(["K6756-1"], answer, "설사하는데 유치원 보내도 돼요?", [SUMMARY]) == []


def test_check_quote_keeps_summary_the_answer_paraphrases():
    answer = "위장관에 염증이 생기는 병이고 대부분 바이러스가 원인이에요. 구토, 메스꺼움, 복통 같은 소화기 증상이 나타날 수 있어요."
    assert check_quote_ids(["K6756-1"], answer, "장염이 뭐예요?", [SUMMARY]) == ["K6756-1"]


@pytest.mark.parametrize(
    ("question", "answer", "text"),
    [
        (
            "아기가 열이 나요. 지켜봐도 돼요?",
            "잘 놀고 잘 먹으면 지켜보셔도 돼요.",
            "'이것만은 꼭 기억하세요' • 생후 3개월 미만 아기가 38℃ 이상의 열이 나면 즉시 응급실을 방문합니다.",
        ),
        (
            "이가 빠졌는데 어떻게 해요?",
            "빠진 이는 씻지 말고 우유에 담가 바로 치과로 가져가 주세요.",
            "'이것만은 꼭 기억하세요' • 치아가 빠지면 신속히 치과를 방문합니다.",
        ),
    ],
)
def test_check_quote_keeps_summary_with_urgent_action(question, answer, text):
    # 요약 문단이라도 응급 행동이 있으면 거르지 않는다 (#256 리뷰)
    urgent = Passage(id="K1-1", source="kdca", title="요약", section="요약문", text=text)
    assert check_quote_ids(["K1-1"], answer, question, [urgent]) == ["K1-1"]


def test_check_quote_keeps_summary_when_answer_points_to_it():
    answer = "장염이 어떤 병인지는 아래 질병관리청 안내를 참고해 주세요."
    assert check_quote_ids(["K6756-1"], answer, "장염이 뭐예요?", [SUMMARY]) == ["K6756-1"]
