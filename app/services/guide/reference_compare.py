# 같은 원문으로 규칙 요약과 벡터 검색을 실행하는 함수
import json
import re
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict, replace
from functools import lru_cache
from hashlib import sha256
from time import perf_counter

from app.core import config
from app.services.chat.rag import (
    _HEADING_ONLY,
    _LIST_ITEM,
    EASY_SKIP,
    MFDS_SECTION_NAMES,
    Passage,
    split_passages,
    unsafe_sentence,
)
from app.services.chat.vector_store import E5_SMALL, OPENAI_PREFIX, make_embedder, open_store
from app.services.guide.permit_ingredient_index import default_permit_index
from app.services.guide.service import _child_info, normalize_medication, references_and_guessed_ids
from app.services.guide.unreviewed_drug_reference import (
    UNREVIEWED_MAX_CHARS,
    UnreviewedSources,
    default_prefetched,
    sources_to_dict,
    summarize_unreviewed,
    target_item,
)

VECTOR_TOP_K = 3
# 벡터 문단을 담는 칸 이름. service._DUR_FIELD가 DUR 칸의 끝으로 알아보는 이름이어야
# 벡터 문단 속 'N세 미만'이 DUR 연령 금기로 읽히지 않는다.
VECTOR_FIELD = "사용 주의"
# 요청의 embedding_model 값 → 실제 모델 이름
EMBEDDING_MODELS = {"e5": E5_SMALL, "openai": "text-embedding-3-small"}
# 비교 방식: vector = 설명 부분을 벡터 상위 문단으로 바꾸기, hybrid = 규칙 요약은 그대로 두고 남는 자리만 벡터 문단으로 채우기
COMPARE_MODES = ("vector", "hybrid")


SETUP_HINT = (
    "벡터 검색 준비가 안 됐어요. `uv sync --group rag`, e5 모델을 처음 받을 때는 인터넷 연결, "
    "OpenAI 모델이면 OPENAI_API_KEY를 확인해 주세요."
)
SEARCH_HINT = "OpenAI 임베딩 요청이 실패했어요(키가 틀렸거나 시간 초과 등). OPENAI_API_KEY와 네트워크를 확인해 주세요."
CONSENT_HINT = (
    "OpenAI 임베딩은 질문 글을 OpenAI로 보내요. CHAT_OPENAI_QUESTIONS_CONSENTED가 false라 쓰지 않아요 "
    "(챗봇과 같은 기준). 가상 데이터로만 실험할 때 로컬 .env에서 true로 바꿔 주세요."
)


class SearchUnavailableError(RuntimeError):
    """벡터 검색을 쓸 수 없는 환경 (rag 그룹 미설치, e5 모델 받기 실패, OpenAI 키 없음·틀림·시간 초과, 질문 전송 동의 안 함).
    API는 503으로 알린다."""


@lru_cache(maxsize=2)
def comparison_store(embedding_model: str = "e5"):
    # 챗봇 get_store()처럼 동의 설정이 false면 질문 글을 OpenAI로 보내지 않는다 (#175 리뷰)
    if EMBEDDING_MODELS[embedding_model].startswith(OPENAI_PREFIX) and not config.CHAT_OPENAI_QUESTIONS_CONSENTED:
        raise SearchUnavailableError(CONSENT_HINT)
    try:
        # 실험 자료는 별도 경로에 저장. 모델마다 컬렉션이 따로라 e5와 OpenAI 벡터가 섞이지 않는다
        embedder = make_embedder(EMBEDDING_MODELS[embedding_model])
        return open_store(embedder, path=str(config.CHROMA_DIR) + "-guide-compare")
    # fastembed·chromadb 없음(ImportError), OPENAI_API_KEY 없음(RuntimeError), e5 모델 받기 실패(fastembed의 ValueError.
    # 잡지 않으면 서비스가 '요청이 잘못됨' 422로 받는다, #175 리뷰). 예외는 캐시되지 않는다
    except (ImportError, RuntimeError, ValueError) as exc:
        raise SearchUnavailableError(SETUP_HINT) from exc


def _openai_errors() -> tuple[type[Exception], ...]:
    try:
        from openai import OpenAIError
    except ImportError:  # rag 그룹이 없으면 OpenAI 오류도 날 일이 없다
        return ()
    return (OpenAIError,)


@contextmanager
def search_errors_unavailable() -> Iterator[None]:
    """키가 있으면 저장소는 열리고, 틀린 키·시간 초과는 그다음 ensure·search에서 난다. 500 대신 503 안내 (#175 리뷰)."""
    try:
        yield
    except _openai_errors() as exc:
        raise SearchUnavailableError(SEARCH_HINT) from exc


def compare_passages(item_seq: str, src: UnreviewedSources, title: str) -> list[Passage]:
    """비교 실험의 벡터 후보 문단. 모든 칸을 번호 목록 항목마다 나눠, 걸리는 항목(용량 숫자·어른 대상 말)만 뺀다.

    챗봇 문단(rag.mfds_item_passages)과 나누기·거르기 규칙(_LIST_ITEM, unsafe_sentence)은 같다. 다만 챗봇은 #176부터
    '먹이면 안 되는 경우'를 가이드 금기 규칙(taboo_notice)으로 골라 아이 정보로 확인할 수 없는 금기만 남기고,
    이 실험은 아이 정보 없이 원문 항목을 모두 후보로 둔다 (실험 A·B·C 결과가 이 기준이다).
    남는 글자는 원문 그대로이고, 뺀 항목 자리에서 문단을 끊는다 (한 문단은 원문에서 이어진 구간).
    """
    sections: list[tuple[str, str]] = [("효능", src.doc.efficacy)]
    sections += [(MFDS_SECTION_NAMES[k], v) for k, v in src.doc.sections.items() if k in MFDS_SECTION_NAMES]
    sections.append(("보관", src.doc.storage_method))
    if src.easy:
        sections += [(k, v) for k, v in src.easy.sections.items() if not any(w in k for w in EASY_SKIP)]
    out: list[Passage] = []
    for name, text in sections:
        # 보관 칸의 '1~30℃'는 용량이 아니라 거르지 않는다 (챗봇과 같음)
        drop = None if name == "보관" else unsafe_sentence
        for chunk in split_passages(_LIST_ITEM.sub("\n", text or ""), drop=drop):
            out.append(Passage(f"M{item_seq}-{len(out) + 1}", "mfds", title, name, chunk))
    return out


def _target_source(med: dict):
    # 정확한 품목이 확인됐고 원문을 미리 받아 둔 약만 비교한다
    item, same_product = target_item(med, default_permit_index())
    if item is None or not same_product:
        raise ValueError("정확한 품목을 확인한 약으로 비교해 주세요.")
    src = default_prefetched().items.get(item.item_seq)
    if src is None:
        raise ValueError("이 약의 원문을 미리 받은 자료에 준비해 주세요.")
    return item, src


def compare_reference(medication: dict, query: str, embedding_model: str = "e5") -> dict:
    med = normalize_medication(medication)
    item, src = _target_source(med)

    # 두 방식이 같은 시점의 원문을 사용했는지 확인할 값
    source_json = json.dumps(sources_to_dict(src), ensure_ascii=False, sort_keys=True)
    source_version = sha256(source_json.encode()).hexdigest()

    started = perf_counter()
    rules_text = summarize_unreviewed(src, same_product=True)
    rules_ms = (perf_counter() - started) * 1000

    started = perf_counter()
    candidates = compare_passages(item.item_seq, src, src.doc.item_name)
    if not candidates:
        raise ValueError("문장 필터를 거친 뒤 검색할 자료가 없습니다.")
    store = comparison_store(embedding_model)
    with search_errors_unavailable():
        store.ensure(candidates)
    prepare_ms = (perf_counter() - started) * 1000

    started = perf_counter()
    # candidates에 담긴 해당 제품의 문단 ID 안에서만 검색
    with search_errors_unavailable():
        ranked = store.search(query, candidates)[:VECTOR_TOP_K]
    search_ms = (perf_counter() - started) * 1000
    return {
        "item_seq": item.item_seq,
        "source_version": source_version,
        "required_age_taboo": src.age_taboo,
        "embedding_model": EMBEDDING_MODELS[embedding_model],
        "query": query,
        "rules": {"text": rules_text, "elapsed_ms": rules_ms},
        "vector": {
            "prepare_ms": prepare_ms,
            "search_ms": search_ms,
            "candidates": [asdict(p) for p in candidates],
            "selected": [{"similarity": score, **asdict(p)} for score, p in ranked],
        },
    }


def build_compare_refs(
    child: dict,
    prescription: dict,
    medications: list[dict],
    medication_id: int,
    query: str,
    embedding_model: str = "e5",
    mode: str = "vector",
) -> dict:
    """generate_guide()에 넘길 참고정보 두 벌 {medication_id: 참고정보}.

    rules_refs: references 없이 generate_guide가 자동으로 찾는 값과 같다 (references_and_guessed_ids).
    vector_refs: rules_refs에서 대상 약의 식약처 원문 요약만 바꾼다. 약봉투 안내·다른 약의 참고정보는 그대로 둔다.
      mode="vector": 머리글(출처)·연령 금기(DUR)는 두고, 설명 부분을 벡터 상위 문단으로 바꾼다.
      mode="hybrid": 규칙 요약을 그대로 두고, 800자까지 남는 자리만 벡터 문단으로 채운다 (hybrid_text).
    """
    if mode not in COMPARE_MODES:
        raise ValueError("mode는 vector 또는 hybrid로 보내 주세요.")
    meds = [normalize_medication(m) for m in medications]
    med = next((m for m in meds if m["medication_id"] == medication_id), None)
    if med is None:
        raise ValueError("처방에 해당 약이 없습니다.")
    item, src = _target_source(med)
    child_info = _child_info(child, prescription)

    rules_refs, _ = references_and_guessed_ids(meds, child_info)
    # 운영과 같게 아이 나이·알레르기를 넘겨 요약한다 (compare_reference는 나이 없이 요약)
    rules_text = summarize_unreviewed(src, True, child_info)
    if rules_text not in rules_refs.get(medication_id, ""):
        raise ValueError("검수 문서가 있는 약이에요. 식약처 원문 요약을 쓰는 약으로 비교해 주세요.")

    candidates = compare_passages(item.item_seq, src, src.doc.item_name)
    if not candidates:
        raise ValueError("문장 필터를 거친 뒤 검색할 자료가 없습니다.")
    store = comparison_store(embedding_model)
    with search_errors_unavailable():
        store.ensure(candidates)
    started = perf_counter()
    # candidates에 담긴 해당 제품의 문단 ID 안에서만 검색
    with search_errors_unavailable():
        ranked = store.search(query, candidates)
    search_ms = (perf_counter() - started) * 1000

    if mode == "hybrid":
        vector_text, ranked = hybrid_text(rules_text, ranked)
    else:
        ranked = ranked[:VECTOR_TOP_K]
        head = rules_text[
            : rules_text.index("]") + 1
        ]  # '[식약처 원문 발췌…, 품목 ○○]' (가이드 출처가 이 머리글로 붙는다)
        dur = f" 연령 금기(DUR): {src.age_taboo}" if src.age_taboo else ""
        # 문단마다 칸 이름을 붙인다. 없으면 금기 항목('3) 소아')이 '먹이면 안 되는 경우' 없이 들어간다 (#175 리뷰)
        body = " ".join(_with_section(p.section, p.text) for _, p in ranked)
        vector_text = f"{head}{dur} {VECTOR_FIELD}: {body}"[:UNREVIEWED_MAX_CHARS]

    vector_refs = dict(rules_refs)
    # 약봉투 안내는 앞에 붙어 있으므로 원문 요약 부분만 바꿔 끼운다
    vector_refs[medication_id] = rules_refs[medication_id].replace(rules_text, vector_text)
    return {
        "rules_refs": rules_refs,
        "vector_refs": vector_refs,
        "item_seq": item.item_seq,
        "query": query,
        "embedding_model": EMBEDDING_MODELS[embedding_model],
        "mode": mode,
        "search_ms": search_ms,
        # vector: 상위 문단, hybrid: 규칙 요약 뒤에 실제로 더한 문단
        "selected": [{"similarity": score, **asdict(p)} for score, p in ranked],
    }


def _with_section(section: str, text: str) -> str:
    """'먹이면 안 되는 경우: 3) 소아'. 칸 이름이 없으면 '3) 소아'가 무엇의 항목인지 알 수 없다."""
    return f"{section}: {text}"


def _squash(text: str) -> str:
    return re.sub(r"\s+", "", text)


# 항목 앞 번호 ('1) ', '3. ', '(2) ')
_ITEM_NO = re.compile(r"^\s*(?:\(?\d{1,2}\)|\d{1,2}\.)\s*")


def new_items(text: str, shown: str) -> str:
    """문단에서 규칙 요약(shown, 공백 없앤 글)에 아직 없는 목록 항목만 남긴다. 새 항목이 없으면 ''.

    제목 항목('1. 다음과 같은 사람은 … 말 것.:')은 뒤에 새 항목이 있을 때만 함께 남긴다.
    """
    items = [u for u in _LIST_ITEM.split(text) if u.strip()]
    kept: list[str] = []
    found = False
    for u in items:
        # '1. 다음 사람은 … 말 것.: 과민반응 환자'처럼 제목에 붙은 항목은 ':' 뒤만 비교한다
        body = _squash(_ITEM_NO.sub("", re.split(r"[:：]\s", u)[-1]))
        heading = u.rstrip().endswith((":", "："))
        if heading:
            kept.append(u.strip())
        elif body and body not in shown:
            kept.append(u.strip())
            found = True
    if not found:
        return ""
    while kept and kept[-1].endswith((":", "：")):  # 뒤에 항목이 없는 제목은 뺀다
        kept.pop()
    return " ".join(kept)


def hybrid_text(rules_text: str, ranked: list[tuple[float, Passage]]) -> tuple[str, list[tuple[float, Passage]]]:
    """규칙 요약 뒤 남는 자리(800자까지)에 벡터 문단을 순위대로 더한다. (참고정보, 더한 문단: 글은 실제로 더한 부분)

    규칙 요약은 한 글자도 바꾸지 않으므로 규칙이 넣은 효능·DUR·금기·중단 조건은 빠지지 않는다.
    더하지 않는 것: 보관(코드가 약봉투·허가정보로 따로 넣는다), 효능(규칙 요약에 늘 있는 칸), 제목만 있는 문단,
    규칙 요약에 이미 있는 목록 항목. 남는 자리보다 긴 글은 자르지 않고 건너뛰고, 다음 순위 문단을 본다.
    """
    shown = _squash(rules_text)
    out = f"{rules_text} {VECTOR_FIELD}:"
    added: list[tuple[float, Passage]] = []
    for score, p in ranked:
        if p.section == "보관" or (p.section == "효능" and "효능:" in rules_text) or _HEADING_ONLY.match(p.text):
            continue
        text = new_items(p.text, shown)
        # 칸 이름도 자리를 차지하니 붙인 글로 길이를 잰다 (vector 쪽과 같음)
        if not text or len(out) + 1 + len(_with_section(p.section, text)) > UNREVIEWED_MAX_CHARS:
            continue
        out += f" {_with_section(p.section, text)}"
        shown += _squash(text)
        added.append((score, replace(p, text=text)))
    return (out if added else rules_text), added
