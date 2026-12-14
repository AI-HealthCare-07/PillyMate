# 같은 원문으로 규칙 요약과 벡터 검색을 실행하는 함수
import json
import re
from dataclasses import asdict
from functools import lru_cache
from hashlib import sha256
from time import perf_counter

from app.core import config
from app.services.chat.rag import EASY_SKIP, MFDS_SECTION_NAMES, Passage, split_passages, unsafe_sentence
from app.services.chat.vector_store import E5_SMALL, make_embedder, open_store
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


@lru_cache(maxsize=2)
def comparison_store(embedding_model: str = "e5"):
    # 실험 자료는 별도 경로에 저장. 모델마다 컬렉션이 따로라 e5와 OpenAI 벡터가 섞이지 않는다
    return open_store(make_embedder(EMBEDDING_MODELS[embedding_model]), path=str(config.CHROMA_DIR) + "-guide-compare")


# 식약처 목록 항목('1) … 2) …', '2. 다음 환자는 …')의 시작. 원문은 항목 사이에 마침표가 없어 목록 전체가 한 문장이 된다
_LIST_ITEM = re.compile(r"\s+(?=\d{1,2}(?:\)|\.\s))")
# 앞말에 붙은 '성인'은 어른이 아니다 ('과민성인 환자', '만성인두염')
_JOINED_ADULT = re.compile(r"(?<=[가-힣])성인")


def _unsafe_item(sentence: str) -> bool:
    """챗봇과 같은 거르기(용량 숫자·어른 대상 말). 다만 앞말에 붙은 '성인'으로는 거르지 않는다."""
    return unsafe_sentence(_JOINED_ADULT.sub("성 인", sentence))


def compare_passages(item_seq: str, src: UnreviewedSources, title: str) -> list[Passage]:
    """비교 실험의 벡터 후보 문단. 챗봇 문단(rag.mfds_item_passages)과 칸·거르기는 같고, 두 가지만 다르다.

    - 목록 항목마다 나눠서 거른다. 챗봇은 금기 목록 전체를 한 문장으로 보고, 어른 대상 항목('4) 수유부') 하나 때문에
      '12세 미만의 소아' 같은 항목까지 목록째 버린다.
    - '과민성인'처럼 앞말에 붙은 '성인'으로는 거르지 않는다.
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
        drop = None if name == "보관" else _unsafe_item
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
    store.ensure(candidates)
    prepare_ms = (perf_counter() - started) * 1000

    started = perf_counter()
    # candidates에 담긴 해당 제품의 문단 ID 안에서만 검색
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
) -> dict:
    """generate_guide()에 넘길 참고정보 두 벌 {medication_id: 참고정보}.

    rules_refs: references 없이 generate_guide가 자동으로 찾는 값과 같다 (references_and_guessed_ids).
    vector_refs: rules_refs에서 대상 약의 식약처 원문 요약만 바꾼다.
      머리글(출처)·연령 금기(DUR)·약봉투 안내·다른 약의 참고정보는 그대로 두고, 설명 부분만 벡터 상위 문단으로 바꾼다.
    """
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
    store.ensure(candidates)
    started = perf_counter()
    # candidates에 담긴 해당 제품의 문단 ID 안에서만 검색
    ranked = store.search(query, candidates)[:VECTOR_TOP_K]
    search_ms = (perf_counter() - started) * 1000

    head = rules_text[: rules_text.index("]") + 1]  # '[식약처 원문 발췌…, 품목 ○○]' (가이드 출처가 이 머리글로 붙는다)
    dur = f" 연령 금기(DUR): {src.age_taboo}" if src.age_taboo else ""
    body = " ".join(p.text for _, p in ranked)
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
        "search_ms": search_ms,
        "selected": [{"similarity": score, **asdict(p)} for score, p in ranked],
    }
