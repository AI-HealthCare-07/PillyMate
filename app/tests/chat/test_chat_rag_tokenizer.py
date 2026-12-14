"""BM25 자르기 방법 (바이그램 / Kiwi). 자르기만 바뀌고 점수 매기기(BM25)는 같다."""

import builtins

import pytest

from app.core import config
from app.services.chat import rag
from app.services.chat.rag import Passage, search, tokenize

BEDDING = Passage(
    "K6784-14", "kdca", "천식", "예방", "집먼지진드기를 줄이려면 이불과 베개를 자주 빨아 햇볕에 말립니다."
)
COLD = Passage("K5423-1", "kdca", "감기", "가정 관리", "이것만은 꼭 기억하세요. 손을 자주 씻어요.")


def test_default_tokenizer_is_bigram():
    assert config.CHAT_BM25_TOKENIZER == "bigram"  # 비교 실험 전까지 지금과 같게
    assert tokenize("코 세척은") == ["코세", "세척", "척은"]


def test_kiwi_cuts_into_meaningful_words_and_drops_particles():
    pytest.importorskip("kiwipiepy")
    tokens = tokenize("집먼지진드기를 줄이려면 이불과 베개를 자주 빨아 햇볕에 말립니다.", "kiwi")
    for word in ("먼지", "진드기", "이불", "베개", "햇볕"):
        assert word in tokens
    for particle in ("를", "과", "에", "려면"):
        assert particle not in tokens  # 조사·어미는 뺀다


def test_kiwi_does_not_match_greeting_ending_to_unrelated_passage():
    """바이그램은 '안녕하세요'의 '하세요'가 '기억하세요'와 겹쳐 문단을 붙인다. Kiwi는 어미를 빼서 붙이지 않는다."""
    pytest.importorskip("kiwipiepy")
    assert search("안녕하세요", [COLD, BEDDING], tokenizer="bigram") == [COLD]
    assert search("안녕하세요", [COLD, BEDDING], tokenizer="kiwi") == []


def test_kiwi_finds_bedding_question_with_same_bm25():
    pytest.importorskip("kiwipiepy")
    assert search("이불이랑 베개는 어떻게 빨아요?", [COLD, BEDDING], tokenizer="kiwi")[0] == BEDDING


@pytest.fixture
def no_kiwi(monkeypatch):
    """서버 이미지처럼 kiwipiepy가 없는 상태."""
    real_import = builtins.__import__

    def fake_import(name, *args, **kwargs):
        if name == "kiwipiepy":
            raise ModuleNotFoundError("No module named 'kiwipiepy'")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", fake_import)
    rag._kiwi.cache_clear()
    rag.kiwi_available.cache_clear()
    yield
    rag._kiwi.cache_clear()
    rag.kiwi_available.cache_clear()


def test_kiwi_setting_without_kiwipiepy_falls_back_to_bigram(no_kiwi, monkeypatch):
    """#167 리뷰: 서버(app 그룹만 설치)에서 CHAT_BM25_TOKENIZER=kiwi면 질문마다 ModuleNotFoundError로 챗봇이 끝났다."""
    monkeypatch.setattr(config, "CHAT_BM25_TOKENIZER", "kiwi")
    warnings: list[str] = []
    monkeypatch.setattr(rag.logger, "warning", lambda msg, *a: warnings.append(msg))
    assert tokenize("코 세척은") == ["코세", "세척", "척은"]  # 바이그램과 같다
    # 오류 없이 바이그램과 같은 결과 (리뷰에 적힌 재현 질문 "손 씻기")
    assert search("손 씻기", [COLD, BEDDING]) == search("손 씻기", [COLD, BEDDING], tokenizer="bigram")
    assert search("손을 자주 씻어요", [COLD, BEDDING]) == search(
        "손을 자주 씻어요", [COLD, BEDDING], tokenizer="bigram"
    )
    tokenize("한 번 더")
    assert len(warnings) == 1 and "설치되지 않아" in warnings[0]  # 로그는 한 번만
