"""가이드 비교용 참고정보 두 벌 (build_compare_refs): 설명 부분만 바뀌고 머리글·DUR·약봉투는 그대로인지."""

from types import SimpleNamespace
from typing import Any

import pytest

from app.services.chat.rag import Passage
from app.services.guide import reference_compare as rc
from app.services.guide.service import _UNREVIEWED_SOURCE, dur_age_alerts

HEAD = "[식약처 원문 발췌, 품목 테스트시럽]"
RULES_TEXT = f"{HEAD} 효능: 기침. 연령 금기(DUR): 2세 미만 금기. 주의(e약은요): 규칙이 고른 문장."
BAG = "[약봉투] 식후 30분"
MID = 7


class FakeStore:
    def ensure(self, passages: list[Passage]) -> None:
        pass

    def search(self, query: str, passages: list[Passage]) -> list[tuple[float, Passage]]:
        return [(0.9 - i / 10, p) for i, p in enumerate(passages)]


@pytest.fixture
def patched(monkeypatch: pytest.MonkeyPatch) -> None:
    item = SimpleNamespace(item_seq="200000001")
    src = SimpleNamespace(age_taboo="2세 미만 금기.", doc=SimpleNamespace(item_name="테스트시럽"))
    passages = [
        Passage(f"M200000001-{i}", "mfds", "테스트시럽", "주의", text)
        for i, text in enumerate(["6세 미만은 신중히 투여한다.", "졸음이 올 수 있다.", "물과 함께 먹는다.", "네 번째"])
    ]
    other = "[출처: 다른약, 품목기준코드 100]"
    monkeypatch.setattr(rc, "_target_source", lambda med: (item, src))
    monkeypatch.setattr(rc, "summarize_unreviewed", lambda s, same, child: RULES_TEXT)
    monkeypatch.setattr(
        rc,
        "references_and_guessed_ids",
        lambda meds, child: ({MID: f"{BAG} / 추가 참고: {RULES_TEXT}", 8: other}, set()),
    )
    monkeypatch.setattr(rc, "compare_passages", lambda seq, s, title: passages)
    monkeypatch.setattr(rc, "comparison_store", lambda *_: FakeStore())


def _build() -> dict[str, Any]:
    child = {"birth_date": "2020-01-01", "allergies": None}
    prescription = {"prescription_date": "2026-12-01"}
    meds = [{"medication_id": MID, "name": "테스트시럽"}, {"medication_id": 8, "name": "다른약"}]
    return rc.build_compare_refs(child, prescription, meds, MID, "아이가 먹으면 안 되는 경우")


@pytest.mark.usefixtures("patched")
def test_only_explanation_changes() -> None:
    out = _build()
    rules, vector = out["rules_refs"], out["vector_refs"]
    assert rules[MID] == f"{BAG} / 추가 참고: {RULES_TEXT}"
    assert vector[8] == rules[8]  # 다른 약은 그대로
    assert vector[MID].startswith(f"{BAG} / 추가 참고: {HEAD}")  # 약봉투·머리글(출처) 유지
    assert "연령 금기(DUR): 2세 미만 금기." in vector[MID]
    assert "규칙이 고른 문장" not in vector[MID]
    assert "6세 미만은 신중히" in vector[MID] and "네 번째" not in vector[MID]  # 상위 3문단만
    assert _UNREVIEWED_SOURCE.search(vector[MID])  # 가이드 출처가 같은 머리글로 붙는다
    assert len(out["selected"]) == rc.VECTOR_TOP_K


@pytest.mark.usefixtures("patched")
def test_vector_passage_ages_not_read_as_dur() -> None:
    """벡터 문단의 '6세 미만'이 DUR 칸으로 읽혀 가짜 연령 금기 경고를 켜면 안 된다 (아이 5세)."""
    out = _build()
    rules_alert = dur_age_alerts(out["rules_refs"], age_months=60)
    vector_alert = dur_age_alerts(out["vector_refs"], age_months=60)
    assert rules_alert == vector_alert == {}


@pytest.mark.usefixtures("patched")
def test_vector_passages_keep_section_names(monkeypatch: pytest.MonkeyPatch) -> None:
    """칸 이름 없이 이어 붙이면 '3) 소아'가 금기인지 알 수 없다. 문단마다 칸 이름을 붙인다 (#175 리뷰)."""
    passages = [
        Passage("M200000001-1", "mfds", "테스트시럽", "먹이면 안 되는 경우", "3) 소아"),
        Passage("M200000001-2", "mfds", "테스트시럽", "보관", "습기를 피해 실온에서 보관하십시오."),
    ]
    monkeypatch.setattr(rc, "compare_passages", lambda seq, s, title: passages)
    vector = _build()["vector_refs"][MID]
    assert vector.endswith(f"{rc.VECTOR_FIELD}: 먹이면 안 되는 경우: 3) 소아 보관: 습기를 피해 실온에서 보관하십시오.")


@pytest.mark.usefixtures("patched")
def test_reviewed_reference_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        rc, "references_and_guessed_ids", lambda meds, child: ({MID: "[출처: 검수 문서, 품목기준코드 1]"}, set())
    )
    with pytest.raises(ValueError, match="검수 문서"):
        _build()


def test_embedding_model_choice(monkeypatch: pytest.MonkeyPatch) -> None:
    """요청의 embedding_model 값마다 맞는 임베딩 모델로 벡터 DB를 연다 (OpenAI는 질문 전송 동의가 켜져 있을 때)."""
    monkeypatch.setattr(rc.config, "CHAT_OPENAI_QUESTIONS_CONSENTED", True)
    monkeypatch.setattr(rc, "make_embedder", lambda name: name)
    monkeypatch.setattr(rc, "open_store", lambda embedder, path: embedder)
    rc.comparison_store.cache_clear()
    assert rc.comparison_store("e5") == "intfloat/multilingual-e5-small"
    assert rc.comparison_store("openai") == "text-embedding-3-small"
    rc.comparison_store.cache_clear()


@pytest.mark.usefixtures("patched")
def test_build_refs_reports_model() -> None:
    child = {"birth_date": "2020-01-01", "allergies": None}
    meds = [{"medication_id": MID, "name": "테스트시럽"}]
    out = rc.build_compare_refs(child, {"prescription_date": "2026-12-01"}, meds, MID, "질문", "openai")
    assert out["embedding_model"] == "text-embedding-3-small"


def _src(contraindication: str) -> SimpleNamespace:
    doc = SimpleNamespace(
        efficacy="기침", sections={"contraindication": contraindication}, storage_method="실온(1∼30℃)보관"
    )
    return SimpleNamespace(doc=doc, easy=None)


def _taboo_texts(contraindication: str) -> list[str]:
    passages = rc.compare_passages("200000001", _src(contraindication), "테스트정")
    return [p.text for p in passages if p.section == "먹이면 안 되는 경우"]


def test_adult_item_drops_only_that_item() -> None:
    """금기 목록은 마침표 없이 한 문장이다. 어른 대상 항목 하나 때문에 '12세 미만' 항목까지 버리면 안 된다."""
    texts = _taboo_texts(
        "2. 다음 환자에는 투여하지 말 것.: 1) 과민반응 환자 2) 12세 미만의 소아 3) 수유부 4) 녹내장 환자"
    )
    assert texts == ["2. 다음 환자에는 투여하지 말 것.: 1) 과민반응 환자 2) 12세 미만의 소아", "4) 녹내장 환자"]


def test_joined_seongin_is_not_adult() -> None:
    """'과민성인 환자'의 '성인'은 어른이 아니다. 앞말 없이 쓴 '성인'은 그대로 거른다."""
    assert _taboo_texts("1) 이 약의 성분에 과민성인 환자 2) 성인 1회 복용") == ["1) 이 약의 성분에 과민성인 환자"]


def test_storage_and_dose_filters_kept() -> None:
    """보관 칸의 온도는 남기고, 용량 숫자 항목은 거른다 (챗봇과 같은 거르기)."""
    passages = rc.compare_passages("200000001", _src("1) 과민반응 환자 2) 1회 10 mL 이상"), "테스트정")
    assert [p.text for p in passages] == ["기침", "1) 과민반응 환자", "실온(1∼30℃)보관"]
    assert [p.id for p in passages] == ["M200000001-1", "M200000001-2", "M200000001-3"]


def _p(i: int, section: str, text: str) -> tuple[float, Passage]:
    return (0.9 - i / 100, Passage(f"M200000001-{i}", "mfds", "테스트시럽", section, text))


def test_hybrid_keeps_rules_text_and_fills_room() -> None:
    """규칙 요약은 그대로 앞에 두고, 보관·제목만·이미 있는 문단은 빼고, 남는 자리에 들어가는 문단만 순위대로 더한다."""
    ranked = [
        _p(1, "보관", "습기를 피해 실온에서 보관하십시오."),
        _p(2, "일반 주의", "5. 일반적 주의:"),
        _p(3, "주의", "규칙이 고른 문장."),
        _p(4, "부작용", "x" * 800),  # 자리보다 길면 자르지 않고 건너뛴다
        _p(5, "부작용", "졸음이 올 수 있다."),
        _p(6, "일반 주의", "과량투여 하지 않는다."),
    ]
    text, added = rc.hybrid_text(RULES_TEXT, ranked)
    assert text == f"{RULES_TEXT} {rc.VECTOR_FIELD}: 부작용: 졸음이 올 수 있다. 일반 주의: 과량투여 하지 않는다."
    assert [p.id for _, p in added] == ["M200000001-5", "M200000001-6"]
    assert len(text) <= rc.UNREVIEWED_MAX_CHARS


def test_hybrid_adds_only_new_items() -> None:
    """규칙 요약에 이미 있는 목록 항목과 효능 문단은 다시 넣지 않는다. 새 항목이 있으면 제목과 함께 그 항목만 넣는다."""
    rules = f"{HEAD} 효능: 기침. 투여 금기: 1) 과민반응 환자 2) 2세 미만 영아"
    ranked = [
        _p(1, "먹이면 안 되는 경우", "1. 다음 사람은 복용하지 말 것.: 1) 과민반응 환자 2) 2세 미만 영아"),
        _p(2, "효능", "다음 질환의 기침: 급성 기관지염"),
        _p(4, "먹이면 안 되는 경우", "1. 다음 사람은 복용하지 말 것.: 과민반응 환자"),  # 제목에 붙은 항목도 비교
        _p(3, "먹이면 안 되는 경우", "2. 다음 환자에는 투여하지 말 것.: 1) 과민반응 환자 5) 녹내장 환자"),
    ]
    text, added = rc.hybrid_text(rules, ranked)
    assert text == f"{rules} {rc.VECTOR_FIELD}: 먹이면 안 되는 경우: 2. 다음 환자에는 투여하지 말 것.: 5) 녹내장 환자"
    assert [(p.id, p.text) for _, p in added] == [("M200000001-3", "2. 다음 환자에는 투여하지 말 것.: 5) 녹내장 환자")]


def test_hybrid_without_room_is_rules_text() -> None:
    full = RULES_TEXT + "가" * (rc.UNREVIEWED_MAX_CHARS - len(RULES_TEXT))
    text, added = rc.hybrid_text(full, [_p(1, "부작용", "졸음이 올 수 있다.")])
    assert text == full and added == []


def test_hybrid_counts_section_name_in_room() -> None:
    """칸 이름도 800자 안에 들어가야 한다. 글만 들어가고 칸 이름까지는 안 들어가면 건너뛴다."""
    text = "졸음이 올 수 있다."
    room = rc.UNREVIEWED_MAX_CHARS - len(f"{RULES_TEXT} {rc.VECTOR_FIELD}:") - 1 - len(text)
    full = RULES_TEXT + "가" * room  # 글만이면 꼭 맞고, '부작용: '을 붙이면 넘친다
    out, added = rc.hybrid_text(full, [_p(1, "부작용", text)])
    assert out == full and added == []


@pytest.mark.usefixtures("patched")
def test_hybrid_mode_refs() -> None:
    """hybrid: 약봉투·규칙 요약은 그대로이고 뒤에 벡터 문단만 붙는다. 벡터 문단의 '6세 미만'은 DUR로 읽히지 않는다."""
    child = {"birth_date": "2020-01-01", "allergies": None}
    meds = [{"medication_id": MID, "name": "테스트시럽"}, {"medication_id": 8, "name": "다른약"}]
    out = rc.build_compare_refs(child, {"prescription_date": "2026-12-01"}, meds, MID, "질문", mode="hybrid")
    rules, hybrid = out["rules_refs"], out["vector_refs"]
    assert out["mode"] == "hybrid"
    assert hybrid[8] == rules[8]
    assert hybrid[MID].startswith(rules[MID])  # 규칙 참고정보를 한 글자도 바꾸지 않음
    assert hybrid[MID].endswith(
        "주의: 6세 미만은 신중히 투여한다. 주의: 졸음이 올 수 있다. 주의: 물과 함께 먹는다. 주의: 네 번째"
    )
    assert len(out["selected"]) == 4
    assert dur_age_alerts(out["rules_refs"], age_months=60) == dur_age_alerts(out["vector_refs"], age_months=60) == {}


@pytest.mark.usefixtures("patched")
def test_unknown_mode_rejected() -> None:
    meds = [{"medication_id": MID, "name": "테스트시럽"}]
    with pytest.raises(ValueError, match="mode"):
        rc.build_compare_refs({}, {}, meds, MID, "질문", mode="mix")


class FailingStore(FakeStore):
    """키가 틀렸거나 시간 초과: 저장소는 열리고 ensure·search에서 OpenAI 오류가 난다 (#175 리뷰)."""

    def __init__(self, fail_at: str, error: type[Exception]) -> None:
        self.fail_at = fail_at
        self.error = error

    def ensure(self, passages: list[Passage]) -> None:
        if self.fail_at == "ensure":
            raise self.error("Incorrect API key provided")

    def search(self, query: str, passages: list[Passage]) -> list[tuple[float, Passage]]:
        if self.fail_at == "search":
            raise self.error("Request timed out.")
        return super().search(query, passages)


@pytest.mark.usefixtures("patched")
@pytest.mark.parametrize("fail_at", ["ensure", "search"])
@pytest.mark.parametrize("mode", ["vector", "hybrid", "compare"])
def test_openai_request_errors_become_search_unavailable(
    monkeypatch: pytest.MonkeyPatch, fail_at: str, mode: str
) -> None:
    """두 API(비교·가이드 생성)와 두 방식 모두 500 대신 SearchUnavailableError(→ 503)."""
    openai = pytest.importorskip("openai")  # rag 그룹이 없으면 이 테스트만 건너뛴다 (다른 테스트 수집은 막지 않음)
    monkeypatch.setattr(rc, "comparison_store", lambda *_: FailingStore(fail_at, openai.OpenAIError))
    monkeypatch.setattr(rc, "sources_to_dict", lambda src: {})
    monkeypatch.setattr(rc, "summarize_unreviewed", lambda *a, **k: RULES_TEXT)
    meds = [{"medication_id": MID, "name": "테스트시럽"}, {"medication_id": 8, "name": "다른약"}]
    child = {"birth_date": "2020-01-01", "allergies": None}
    with pytest.raises(rc.SearchUnavailableError, match="OPENAI_API_KEY"):
        if mode == "compare":
            rc.compare_reference(meds[0], "질문", "openai")
        else:
            rc.build_compare_refs(child, {"prescription_date": "2026-12-01"}, meds, MID, "질문", "openai", mode=mode)
