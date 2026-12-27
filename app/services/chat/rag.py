"""챗봇 RAG: 가이드에 없는 질문을 받으면, 지금 처방과 관련된 공공 원문에서 맞는 문단을 찾아 LLM에 함께 준다.

찾는 범위 (팀 결정 12/3: 지금 처방 관련만)
- 식약처 약 원문: 지금 처방 약마다 허가 정보(효능·경고·금기·소아·복용 중지 신호·부작용·일반 주의·보관)와 e약은요.
  미리 받은 파일(mfds_sources_prefetched.json.gz)만 본다. 챗봇 응답 시간을 지키려고 API는 부르지 않는다.
  용법·용량 글과 용량 숫자가 든 문단은 쓰지 않는다 (NFR-SAFE-002, 가이드와 같음).
- 질병관리청 국가건강정보포털: 처방 질병분류기호에 연결된 문서 (kcd_kdca_map, 가이드와 같은 연결표).
  문장 거르기도 가이드와 같은 기준(kdca_home_care.unsuitable_for_child: 약·성인·접종·나이 안 맞는 말)에
  용량 숫자를 더한다. 문장을 뺀 자리에서는 문단을 끊어, 한 인용 안에서 원문 중간이 빠진 채 이어지지 않게 한다.

찾는 방법 (CHAT_RAG_MODE, retrieve)
- bm25 (기본): 질문(+최근 보호자 말)과 문단을 글자 두 개씩(바이그램) 나눠 BM25로 비교하고 위에서 몇 개만 고른다.
  새 라이브러리·벡터 DB·외부 API가 필요 없고, 같은 질문이면 늘 같은 문단이 나온다.
- vector: 벡터 DB(vector_store.py)에서 질문과 뜻이 가까운 문단을 고른다. 말이 달라도 뜻이 같으면 찾는다.
- hybrid: 두 순위를 RRF(순위 역수 더하기)로 합친다 (과정 가이드 4장의 하이브리드 검색).
  벡터 DB를 열 수 없거나(설치·모델·키 문제) 검색 중 오류가 나면 BM25로 답한다.
- 어느 쪽이 나은지는 검색 평가 질문(evals/chat/retrieval_cases.json)으로 비교한 뒤 정한다. 그때까지 기본은 bm25다.

쓰는 방법 (bot.py 규칙 15)
- 식약처 글: 쉬운 말로 풀어서 답해도 된다.
- 질병관리청 글: 공공누리 제4유형(변경 금지)이라 LLM이 고쳐 쓰지 않는다. LLM은 문단 id만 고르고(quote_ids),
  서버가 원문을 그대로 붙이고 출처를 단다 (가이드 #78과 같은 방식).
"""

from __future__ import annotations

import logging
import math
import re
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, replace
from functools import cache
from typing import TYPE_CHECKING, Any

from app.core import config
from app.services.guide.kdca_doc_map import docs_from_text
from app.services.guide.kdca_home_care import LEAN_ON_PREV, allergy_hint_from, unsuitable_for_child

if TYPE_CHECKING:
    from app.services.guide.kdca_doc_map import KdcaDoc
    from app.services.guide.unreviewed_drug_reference import UnreviewedSources

logger = logging.getLogger(__name__)

PASSAGE_MAX_CHARS = 350  # 문단 하나 최대 길이 (토큰·읽기 부담)
TOP_K = 3  # LLM에 줄 문단 수
MIN_SCORE = 1.0  # 이보다 덜 비슷하면 주지 않는다. 문단은 그 처방의 병·약 문서 안에서만 고르니 낮게 둔다
MAX_QUOTES = 2  # 답에 붙일 질병관리청 원문 수
# LLM이 quote_ids를 빠뜨렸을 때 서버가 대신 고르는 기준 (auto_quote_ids). 질문에 있던 말·흔한 말은 빼고 센다
AUTO_QUOTE_MIN_SHARED = 6  # 답과 문단이 함께 가진 글자 두 개 묶음이 이만큼 이상
AUTO_QUOTE_MIN_RATIO = 0.2  # 그리고 답의 글자 묶음 중 이 비율 이상이 그 문단에 있음
# LLM이 고른 인용 확인: 답이 자기 말로 길게 설명했는데(글자 묶음 LONG_ANSWER개 이상) 문단과 겹치는 게 MIN_SHARED개 미만이면
# 그 문단은 답의 근거가 아니다. "아래 안내를 참고해 주세요"처럼 짧게 안내만 한 답은 원문이 답이라 그대로 둔다.
LLM_QUOTE_LONG_ANSWER = 40
LLM_QUOTE_MIN_SHARED = 7

# 식약처 허가 정보 중 쓸 단락 (permit_document_sections.PICK의 분류). 용법·용량은 PICK에도 없다
MFDS_SECTION_NAMES = {
    "warning": "경고",
    "contraindication": "먹이면 안 되는 경우",
    "child": "소아 주의",
    "stop_signs": "바로 멈추고 상의할 때",
    "side_effects": "부작용",
    "general": "일반 주의",
    "storage": "보관",
}
EASY_SKIP = ("사용법", "용법", "용량")  # e약은요 칸 중 용량이 들어가는 칸은 쓰지 않는다
_DOSE = re.compile(r"\d+(?:\.\d+)?\s*(mL|ml|㎖|cc|mg|㎎|mcg|μg|µg|㎍|밀리그램|g|정|포|방울|캡슐)")


@dataclass(frozen=True)
class Passage:
    id: str  # "K1101-3" (질병관리청 문서 1101의 3번째 문단), "M196000011-2"
    source: str  # "kdca" | "mfds"
    title: str  # 문서 제목 또는 약 이름
    section: str  # 단락 이름 (치료, 부작용 …)
    text: str
    url: str | None = None


# ---------------------------------------------------------------- 문단 나누기
# 아이 보호자에게 그대로 보여 주면 안 되는 원문 문장 (문장째 뺀다. 남은 문장은 고치지 않는다 → 변경 금지 조건 지킴)
_ADULT_ONLY = re.compile(r"성인|임신|임부|임산부|수유부|음주|흡연자|운전")
# 질병관리청 글에만 더 거르는 말: 예방접종 일정·횟수 (가이드 DROP_WORDS의 '예방접종'·'백신'이 못 잡는 '접종' 단독)
_KDCA_EXTRA = re.compile(r"접종|피임|가임")
# 문장 끝(마침표는 남긴다) 또는 글머리표(•) 앞에서 나눈다
_SENTENCE_END = re.compile(r"(?<=[다요음함됨]\.)\s+|\s+(?=•)")


def unsafe_sentence(sentence: str) -> bool:
    """용량 숫자("1회 200 mL")나 성인 대상 문장. 식약처 글에도 쓰는 기본 거르기.
    앞말에 붙은 '성인'("과민성인 환자", "만성인")은 성인 대상이 아니라 거르지 않는다 (#175와 같은 기준).
    '소아'·'청소년'·'어린이'가 같이 있으면 아이에게도 해당하는 문장이라 '성인'으로는 거르지 않는다
    ("성인 및 소아 강박장애의 치료", "소아, 청소년 및 성인의 행동장애". #176 리뷰: 효능 목록에서 아이 효능만 빠졌다)."""
    s = _JOINED_ADULT.sub("성 인", sentence)
    if _CHILD.search(s):
        s = s.replace("성인", "성 인")
    return bool(_DOSE.search(sentence) or _ADULT_ONLY.search(s))


# 앞말에 붙은 '성인' ("과민성인", "만성인") — 성인 대상이라는 뜻이 아니다
_JOINED_ADULT = re.compile(r"(?<=[가-힣])성인")
_CHILD = re.compile(r"소아|청소년|어린이")
# 식약처 번호 목록 항목('1) … 2) …', '2. 다음 환자는 …')의 시작. 원문은 항목 사이에 마침표가 없어 목록 전체가 한 문장이 되고,
# 한 항목에만 '수유부'가 있어도 목록 전체가 버려졌다 (#175). 항목 앞에서 줄을 바꿔 걸리는 항목만 버린다
_LIST_ITEM = re.compile(r"\s+(?=\d{1,2}(?:\)|\.\s))")
# 목록 앞에서 나눈 뒤 머리말만 남은 조각 ('1. 경고:') — 내용이 없어 문단으로 두지 않는다 (#175와 같음)
_HEADING_ONLY = re.compile(r"^\s*\d{1,2}\.\s*[^:：]{1,60}[:：]\s*$")


def _kept_sentences(text: str, drop: Callable[[str], bool] | None) -> list[str | None]:
    """원문 → 문장 목록. 뺀 문장 자리는 None 하나로 남긴다 (여기서 문단을 끊는다).

    뺀 자리 바로 뒤의 '또한 …'처럼 앞 문장에 기대는 문장은 혼자 두면 뜻이 달라지므로 같이 뺀다."""
    pieces: list[str | None] = []
    for line in re.split(r"\n+", text or ""):
        for x in (x.strip() for x in _SENTENCE_END.split(line.strip(" \u200b\t"))):
            if not x:
                continue
            after_cut = bool(pieces) and pieces[-1] is None
            if drop and (drop(x) or (after_cut and LEAN_ON_PREV.match(x.lstrip("• ")))):
                if pieces and pieces[-1] is not None:
                    pieces.append(None)
                continue
            pieces.append(x)
    return pieces


def split_passages(
    text: str,
    limit: int = PASSAGE_MAX_CHARS,
    drop_unsafe: bool = False,
    drop: Callable[[str], bool] | None = None,
) -> list[str]:
    """줄·문장 단위로 끊어 limit 안의 문단들로 묶는다. 한 문장이 limit보다 길면 그 문장만 따로 둔다.

    문장 글자는 바꾸지 않는다 (마침표·글머리표 그대로). drop_unsafe면 unsafe_sentence 문장을, drop을 주면
    drop(문장)이 참인 문장을 뺀다. 문장을 뺀 자리에서는 문단을 끊는다: 한 문단(= 인용 하나)은 늘 원문에서
    이어진 구간이다 (공공누리 제4유형: 중간을 빼고 이어 붙이지 않는다)."""
    out: list[str] = []
    buf = ""
    for p in _kept_sentences(text, drop or (unsafe_sentence if drop_unsafe else None)):
        if p is None or (buf and len(buf) + 1 + len(p) > limit):
            if buf:
                out.append(buf)
            buf = ""
        if p is not None:
            buf = f"{buf} {p}" if buf else p
    if buf:
        out.append(buf)
    return out


# ---------------------------------------------------------------- 지금 처방 관련 문단 모으기
def name_docs_owned_by(codes: list[str], prefetched: dict[str, dict]) -> set[int]:
    """막은 코드·none 코드 몫이라 병명 글자로 찾아도 쓰지 않을 문서 번호.

    상속을 막기 전에 물려받던 문서(B010 → 수두, 자기 none 줄이 있는 B000 → 위 코드 B00의 단순포진)와, 그 코드·위 코드의 공식 병명이 걸리는 문서
    (S930의 위 코드 S93 '…탈구, 염좌 및 긴장' → 염좌, K29 '위염 및 십이지장염' → 위장관염)."""
    from app.services.guide.kdca_doc_map import inherited_sns
    from app.services.kcd_master import load_master, normalize_code, parent_codes

    master = load_master()
    out: set[int] = set()
    for code in codes:
        c = normalize_code(code)
        # 자기 none 줄이 있는 코드(B000 헤르페스습진)는 inherited_sns(c)가 빈 집합이라 위 코드 줄(B00 → 5286)도 본다 (#177)
        for key in (c, *parent_codes(c)):
            out |= inherited_sns(key)
            if key in master:
                out.update(docs_from_text(master[key].name_ko, prefetched))
    return out


def kdca_passages(
    codes: list[str], age_months: int | None, allergy_hint: bool, diagnosis: str | None = None
) -> list[Passage]:
    from app.services.diagnosis_code_names import inherit_blocked
    from app.services.guide.kdca_doc_map import docs_for, reviewed_none, unlinked
    from app.services.guide.kdca_home_care import (
        docs_by_name,
        excluded_doc_sns,
        load_prefetched,
        without_limb_care,
    )

    prefetched = load_prefetched()
    age_years = age_months // 12 if age_months is not None else None
    docs: list[tuple[int, KdcaDoc | None]] = (
        [(doc.sn, doc) for doc in docs_for(codes, age_years, allergy_hint, age_months=age_months)] if codes else []
    )
    # 쉬운 병명 상속을 막은 코드(J051 급성 후두개염 등)나 연결표에서 none으로 정한 코드(S930 발목 탈구 등)가 있으면
    # 그 병 이름으로 문서를 다시 찾지 않는다. 같은 처방에 연결표에 줄이 없는 코드(J13 등)가 있으면 그 병은 병명 글자로
    # 찾되, 막은·none 코드 몫의 문서는 뺀다 (#164 리뷰: J20 + J13 '급성 기관지염, 폐렴'에서 폐렴 문서까지 빠졌다).
    # 병명으로 찾는 길은 약봉투 가이드(docs_by_name)를 그대로 쓴다: 쉬운 병명은 그 코드로(none이면 문서 없음), 나머지 글은
    # 쉼표·괄호 조각마다 부정·접종 조각을 빼고 다른 병 낱말을 지운 뒤 찾고, 연결표의 넣을 말·뺄 말과 나이·알레르기 조건을 건다.
    # 같은 병명에 가이드와 챗봇이 다른 문서를 보지 않게 (#179 남은 일, #181 리뷰)
    quiet = [c for c in codes if inherit_blocked(c) or reviewed_none(c)]
    if not docs and (not quiet or any(unlinked(c) for c in codes)):
        skip = name_docs_owned_by(quiet, prefetched)
        docs = [
            (doc.sn, doc)
            for doc in docs_by_name(diagnosis, age_years, allergy_hint, prefetched, age_months=age_months)
            if doc.sn not in skip
        ]
    out: list[Passage] = []
    excluded = excluded_doc_sns(diagnosis, codes)
    for doc_sn, doc in docs:
        if doc_sn in excluded:
            continue
        raw = prefetched.get(str(doc_sn))
        if raw:
            safe = without_limb_care(doc, diagnosis, codes) if doc else None
            out += kdca_doc_passages(doc_sn, raw, safe, age_months)
    return out


def kdca_doc_passages(doc_sn: int, raw: dict, doc: KdcaDoc | None, age_months: int | None) -> list[Passage]:
    """질병관리청 문서 하나 → 문단들. doc: 넣을 말·뺄 말을 담은 연결표 줄 (진단명 글자로 찾은 문서도 그 문서를 거는 줄). 거는 줄이 없으면 None."""
    from app.services.guide.kdca_home_care import KDCA_VIEW_URL, SITE_SECTION

    def drop(sentence: str) -> bool:
        # 가이드와 같은 기준 + 용량 숫자. 원문은 서버가 그대로 붙이니(자동 인용 포함) 여기서 걸러야 한다
        return (
            unsafe_sentence(sentence)
            or bool(_KDCA_EXTRA.search(sentence))
            or unsuitable_for_child(sentence, age_months, doc)
        )

    out: list[Passage] = []
    n = 0
    for sec in raw.get("sections") or []:
        # 부위별 설명 절은 다른 부위 글이 섞여 있어, 그 절을 쓰기로 한 줄(목 염좌)만 읽는다
        if sec.get("name") == SITE_SECTION and not (doc and SITE_SECTION in doc.extra_sections):
            continue
        for chunk in split_passages(sec.get("text") or "", drop=drop):
            if "." not in chunk:
                continue  # 문장이 하나도 없는 조각 (문장을 뺀 뒤 남은 "3) 금기사항" 같은 소제목)
            n += 1
            out.append(
                Passage(
                    id=f"K{doc_sn}-{n}",
                    source="kdca",
                    title=raw.get("title") or str(doc_sn),
                    section=sec.get("name") or "",
                    text=chunk,
                    url=KDCA_VIEW_URL.format(sn=doc_sn),
                )
            )
    return out


def mfds_passages(
    medications: list[dict[str, Any]], age_months: int | None = None, allergies: list[str] | None = None
) -> list[Passage]:
    """처방 약마다 식약처 허가 정보·e약은요 문단. age_months·allergies는 '먹이면 안 되는 경우'를 가이드처럼 고를 때 쓴다.

    처방된 그 제품이 아니라 같은 성분의 다른 제품 문서면(target_item의 same=False) 가이드(summarize_unreviewed)처럼
    제품마다 다른 보관법은 빼고, 제목에 '같은 성분 다른 제품'과 그 제품 이름을 적는다."""
    from app.services.guide.permit_ingredient_index import default_permit_index
    from app.services.guide.unreviewed_drug_reference import default_prefetched, target_item

    permit, prefetched = default_permit_index(), default_prefetched()
    out: list[Passage] = []
    seen: set[str] = set()
    for med in medications:
        item, same = target_item(med, permit)
        if not item or item.item_seq in seen:
            continue
        seen.add(item.item_seq)
        _, src = prefetched.lookup(item.item_seq)
        if not src:
            continue
        name = med.get("name") or src.doc.item_name
        title = name if same else f"{name} — 같은 성분 다른 제품({src.doc.item_name}) 정보"
        out += mfds_item_passages(item.item_seq, src, title, same, med=med, age_months=age_months, allergies=allergies)
    return out


TABOO_UNPARSED_MIN = 15


def taboo_passages(
    text: str, med: dict[str, Any] | None, age_months: int | None, allergies: list[str] | None
) -> list[str]:
    """'먹이면 안 되는 경우'(허가 투여 금기) → 가이드와 같은 기준으로 고른 금기 항목(원문 그대로)의 문단.

    가이드의 taboo_notice(split_items·classify)를 그대로 쓴다. 그래서 가이드와 챗봇이 같은 항목을 본다:
    아이 정보로 확인할 수 없는 금기(unknown)만 남기고, 나이가 안 맞는 것·임부·수유부·병용 단락·제형이 다른 것·
    모양을 못 바꾼 짧은 조각은 뺀다. 문장은 원문 그대로 두고 "해당하는지 모르면 약사 확인"은 규칙 15가 맡는다
    (가이드처럼 "…이 약을 먹이지 마세요"로 바꾸면 '먹이' 낱말이 문단마다 들어가 "먹으면 …?" 질문의 검색 위를 차지했다).
    나이·알레르기에 해당하는 금기(applies·registered)는 가이드가 약사 확인 이유로 이미 처방 정보에 넣는다.
    챗봇은 금기를 직접 판단하지 않는다 (규칙 8·16). 식약처 문단은 보호자에게 원문 인용으로 보여 주지 않는다."""
    from app.services.guide import taboo_notice as tn
    from app.services.guide.service import DOSAGE_FORM_KO

    med = med or {}
    # DB 코드값(SYRUP)은 가이드처럼 한글 제형으로 바꿔 '(주사제에 한함)' 같은 제형 한정을 본다
    form = DOSAGE_FORM_KO.get(str(med.get("dosage_form") or ""), med.get("dosage_form") or "")
    # unparsed(가이드가 문장으로 못 바꾼 항목)도 15자 이상이면 남긴다. 챗봇은 원문 그대로 넣어 지어낼 일이 없다
    # ('출혈성 대장염 환자', '어린이 및 유ㆍ소아'). 15자 미만은 '일반적주의 항 참조)' 같은 조각이 대부분이다 (#176 리뷰)
    keep = [
        it["text"]
        for it in tn.split_items(text or "")
        if (c := tn.classify(it, age_months, allergies or [], form)["class"]) == "unknown"
        or (c == "unparsed" and len(it["text"].strip()) >= TABOO_UNPARSED_MIN)
    ]
    # 항목마다 문단을 따로 두면 짧은 문단 여러 개가 칸 이름('먹이면 안 되는 경우')만으로 "먹으면 …?" 질문의 위를 차지한다.
    # 원래 원문처럼 한 목록으로 묶고(항목은 '; '로), 길면 PASSAGE_MAX_CHARS에서 나눈다
    return split_passages("\n".join(f"{t};" for t in keep))


def mfds_item_passages(
    item_seq: str,
    src: UnreviewedSources,
    title: str,
    same: bool = True,
    med: dict[str, Any] | None = None,
    age_months: int | None = None,
    allergies: list[str] | None = None,
) -> list[Passage]:
    """식약처 품목 하나의 원문 → 문단들. same=False(같은 성분 다른 제품)면 제품마다 다른 보관 칸은 뺀다.
    '먹이면 안 되는 경우'는 가이드 금기 규칙으로 고른 문장(taboo_passages), 나머지 칸은 번호 목록 항목 단위로 거른다."""
    sections: list[tuple[str, str]] = [("효능", src.doc.efficacy)]
    sections += [(MFDS_SECTION_NAMES[k], v) for k, v in src.doc.sections.items() if k in MFDS_SECTION_NAMES]
    sections.append(("보관", src.doc.storage_method))
    if src.easy:
        sections += [(k, v) for k, v in src.easy.sections.items() if not any(w in k for w in EASY_SKIP)]
    if not same:
        sections = [(k, v) for k, v in sections if "보관" not in k]
    out: list[Passage] = []
    n = 0
    for sec_name, text in sections:
        if sec_name == MFDS_SECTION_NAMES["contraindication"]:
            chunks = taboo_passages(text, med, age_months, allergies)
        else:
            # 용량 숫자·성인 문장은 뺀다 (처방에 없는 양을 말할 위험). 보관 칸의 "1~30℃"는 용량이 아니라 그대로 둔다.
            # 번호 목록은 항목 앞에서 줄을 바꿔, 걸리는 항목만 버린다
            chunks = [
                c
                for c in split_passages(_LIST_ITEM.sub("\n", text or ""), drop_unsafe=sec_name != "보관")
                if not _HEADING_ONLY.match(c)
            ]
        for chunk in chunks:
            n += 1
            out.append(Passage(f"M{item_seq}-{n}", "mfds", title, sec_name, chunk))
    return out


def collect_passages(
    codes: list[str],
    age_months: int | None,
    diagnosis: str | None,
    medications: list[dict[str, Any]],
    allergies: list[str] | None = None,
) -> list[Passage]:
    """지금 처방(질병분류기호·진단명·약)과 관련된 원문 문단 전부. age_months: 처방일 기준 아이 나이(개월).
    allergies: 지금 아이 알레르기 (식약처 금기 항목을 가이드처럼 고를 때. 가이드를 만든 뒤 바뀌었으면 바뀐 값).

    파일이 없거나 깨져도 빈 목록 (챗봇은 RAG 없이 답한다).
    식약처 원문은 미리 받은 파일에 있는 약(가이드에 검수 문서가 없는 약)만 나온다."""
    allergy_hint = allergy_hint_from(diagnosis)
    try:
        return kdca_passages(codes, age_months, allergy_hint, diagnosis) + mfds_passages(
            medications, age_months, allergies
        )
    except Exception:  # noqa: BLE001 — RAG 실패로 챗봇을 막지 않는다
        logger.exception("챗봇 참고 자료를 모으지 못했어요 (RAG 없이 답해요)")
        return []


# ---------------------------------------------------------------- 찾기 (BM25: 바이그램 또는 Kiwi로 자르고 BM25로 점수)
# 질문에 흔해서 점수를 흐리는 말 (바이그램으로 쪼개면 많은 문단에 걸린다)
_STOP = re.compile(
    r"어떻게|해야|하나요|해요|돼요|되나요|인가요|있나요|먹여도|먹이면|먹였는데|알려|주세요|궁금|그런데|근데|혹시|우리|아이|애가|애기|괜찮"
)


def _grams(text: str) -> list[str]:
    """바이그램: 기호·띄어쓰기를 지우고 글자를 두 개씩 밀면서 자른다 ("코 세척" → 코세, 세척)."""
    s = re.sub(r"[^0-9a-zA-Z가-힣]", "", text.lower())
    return [s[i : i + 2] for i in range(len(s) - 1)]


# Kiwi로 자를 때 남기는 품사: 명사·동사·형용사 어간·어근·부사·외국어·숫자·한자.
# 조사(J)·어미(E)·접사·문장부호는 뺀다 (여러 문단에 흔해서 점수만 흐린다).
_KIWI_KEEP = ("NNG", "NNP", "NNB", "NR", "NP", "VV", "VA", "XR", "MAG", "SL", "SN", "SH")


@cache
def _kiwi() -> Any:
    """Kiwi 한국어 분석기 (rag 의존성 그룹, kiwipiepy). 처음 한 번만 불러온다."""
    from kiwipiepy import Kiwi

    return Kiwi()


def _kiwi_tokens(text: str) -> list[str]:
    """Kiwi: 뜻이 있는 단위(형태소)로 자른다 ("집먼지진드기를" → 먼지, 진드기). 노션 가이드 4장 방식."""
    return [t.form.lower() for t in _kiwi().tokenize(text) if t.tag.startswith(_KIWI_KEEP)]


@cache
def kiwi_available() -> bool:
    """Kiwi(kiwipiepy)를 불러올 수 있는지. 서버 이미지(app/Dockerfile)는 app 그룹만 설치해서 rag 그룹의 Kiwi가 없을 수 있다.
    없으면 한 번만 로그를 남긴다 (질문마다 다시 불러 보지 않는다)."""
    try:
        _kiwi()
    except ImportError:
        logger.warning("Kiwi(kiwipiepy)가 설치되지 않아 BM25를 바이그램으로 자릅니다 (CHAT_BM25_TOKENIZER=kiwi)")
        return False
    return True


def tokenize(text: str, tokenizer: str | None = None) -> list[str]:
    """BM25에 넣을 조각. tokenizer(기본 CHAT_BM25_TOKENIZER): bigram(글자 두 개씩) / kiwi(형태소).
    kiwi인데 Kiwi가 설치되지 않았으면 바이그램으로 자른다. 질문과 문단을 같은 함수로 자르니 둘 다 바이그램이 되어 점수가 맞는다.
    (#167 리뷰: 이 처리가 없으면 서버에서 질문마다 ModuleNotFoundError로 챗봇이 끝난다)"""
    if (tokenizer or config.CHAT_BM25_TOKENIZER) == "kiwi" and kiwi_available():
        return _kiwi_tokens(text)
    return _grams(text)


# 보호자는 '옮아요?'라고 묻고 원문은 '전염·감염·손씻기'라고 적는다. 글자가 겹치지 않아 병을 소개하는 요약문만 나왔다
_ASKS_CONTAGION = re.compile(r"옮(?:아|나|는|을|긴|기|길|겨|았)(?!\s*(?:적|담))")
# 약을 다른 병에 옮기거나 병원을 옮기는 말은 전염 이야기가 아니다
_MOVES_THING = re.compile(r"(?:병원|약국|약|통|그릇|젖병|병에)(?:을|를|에|으로|로)?\s*옮")
CONTAGION_WORDS = "전염 감염 손씻기"


def with_source_words(query: str) -> str:
    """글자로 찾을 때만, 질문의 말에 원문이 쓰는 말을 더한다."""
    asks = _ASKS_CONTAGION.search(query) and not _MOVES_THING.search(query)
    return f"{query} {CONTAGION_WORDS}" if asks else query


# 원문 소제목 '3) 노로바이러스에 감염된 경우'. 다음 번호 소제목('4) …') 앞까지가 노로바이러스일 때만 맞는 말이다
_NORO_HEAD = re.compile(r"(?:\d+\)\s*)?노로바이러스에 감염된 경우")
_NEXT_HEAD = re.compile(r"(?:^|\s)(?=\d+\)\s)")


def without_unconfirmed_cause(
    passages: list[Passage], *said: str | None, codes: list[str] | None = None
) -> list[Passage]:
    """노로바이러스일 때만 맞는 구간은 병명·질문에 노로바이러스가 있거나 처방 코드가 A08.1일 때만 쓴다.

    원인을 모르는 장염인데 LLM이 조건을 빼고 '증상이 없어진 뒤에도 2일까지 전염력이 남아요'라고 답했다.
    아이 나이에 따라 빠지는 문장이 달라 문단이 나뉘는 자리도 다르다. 소제목만 앞 문단 끝에 붙고 내용은 다음 문단으로
    떨어지기도 해서(24개월 미만, #303 리뷰), 문단을 통째로 빼지 않고 소제목부터 다음 소제목 앞까지만 뺀다.
    앞부분(손 씻기)은 원문에서 이어진 구간 그대로 남는다."""
    if any("노로" in (x or "") for x in said) or any(c.replace(".", "").startswith("A081") for c in codes or []):
        return passages
    out: list[Passage] = []
    open_doc = None  # 소제목으로 끝나 내용이 다음 문단으로 이어지는 문서 (제목, 절)
    for p in passages:
        text, doc = p.text, (p.title, p.section)
        if open_doc == doc:
            after = _NEXT_HEAD.search(text)
            if not after:
                continue
            text = text[after.end() :]
        open_doc = None
        head = _NORO_HEAD.search(text)
        if head:
            before = text[: head.start()].rstrip()
            after = _NEXT_HEAD.search(text, head.end())
            if "." in before:
                out.append(replace(p, text=before))
            if not after:
                open_doc = doc
                continue
            text = text[after.end() :]
            p = replace(p, id=f"{p.id}b") if "." in before else p
        out.append(p if text == p.text else replace(p, text=text))
    return out


def bm25_ranked(
    query: str, passages: list[Passage], min_score: float = MIN_SCORE, tokenizer: str | None = None
) -> list[tuple[float, Passage]]:
    """query와 비슷한 순서로 (BM25 점수, 문단) 전부. 점수 min_score 미만은 뺀다.

    자르기(tokenizer)와 점수 매기기(BM25)는 따로다: 바이그램이든 Kiwi든 조각을 만든 뒤 같은 BM25 공식으로 점수를 준다."""
    q = Counter(tokenize(_STOP.sub(" ", with_source_words(query)), tokenizer))
    if not q or not passages:
        return []
    docs = [Counter(tokenize(f"{p.title} {p.section} {p.text}", tokenizer)) for p in passages]
    n = len(docs)
    avg = sum(sum(d.values()) for d in docs) / n
    df = Counter(g for d in docs for g in d)
    k1, b = 1.2, 0.75
    scored = []
    for p, d in zip(passages, docs, strict=True):
        length = sum(d.values())
        score = 0.0
        for g in q:
            if g in d:
                idf = math.log(1 + (n - df[g] + 0.5) / (df[g] + 0.5))
                score += idf * d[g] * (k1 + 1) / (d[g] + k1 * (1 - b + b * length / avg))
        if score >= min_score:
            scored.append((score, p))
    scored.sort(key=lambda x: -x[0])
    return scored


def search(
    query: str, passages: list[Passage], k: int = TOP_K, min_score: float = MIN_SCORE, tokenizer: str | None = None
) -> list[Passage]:
    """BM25로 query와 가장 비슷한 문단 k개 (점수 min_score 이상). 문단이 없으면 빈 목록."""
    return [p for _, p in bm25_ranked(query, passages, min_score, tokenizer)[:k]]


# ---------------------------------------------------------------- 찾기 (벡터·하이브리드)
RRF_K = 60  # RRF 상수. 순위 1등과 2등의 점수 차를 줄여 한쪽 검색에만 크게 끌려가지 않게 한다 (흔히 쓰는 값)


def rrf(rankings: list[list[Passage]]) -> list[Passage]:
    """여러 순위를 RRF로 합친다: 문단마다 1 / (RRF_K + 순위)를 더해 큰 순서로. 같으면 앞 순위표에서 먼저 나온 것."""
    score: dict[str, float] = {}
    first: dict[str, Passage] = {}
    for ranking in rankings:
        for rank, p in enumerate(ranking, start=1):
            score[p.id] = score.get(p.id, 0.0) + 1.0 / (RRF_K + rank)
            first.setdefault(p.id, p)
    order = list(first)  # 처음 나온 순서 (정렬이 안정적이라 점수가 같으면 이 순서)
    return [first[i] for i in sorted(order, key=lambda i: -score[i])]


def retrieve(query: str, passages: list[Passage], k: int = TOP_K, mode: str | None = None) -> list[Passage]:
    """챗봇이 쓰는 찾기. mode(기본 CHAT_RAG_MODE): bm25 / vector / hybrid.

    벡터 DB를 열 수 없거나 검색 중 오류가 나면 BM25로 답한다 (챗봇을 막지 않는다).
    벡터 쪽은 유사도 CHAT_VECTOR_MIN_SIMILARITY 미만을 뺀다. BM25 쪽은 MIN_SCORE 미만을 뺀다."""
    mode = mode or config.CHAT_RAG_MODE
    # .env의 CHAT_RAG_MODE는 config(Literal)가 서버를 켤 때 검사한다 (오타면 서버가 켜지지 않아 바로 알 수 있다).
    # 여기서는 코드가 mode를 직접 넘긴 경우를 위해, 모르는 값이면 지금 방식(bm25)으로 둔다.
    if mode not in ("vector", "hybrid") or not passages or not query.strip():
        return search(query, passages, k)
    from app.services.chat import vector_store  # rag 의존성이 없어도 bm25는 돌게 여기서 부른다

    store = vector_store.get_store()
    if store is None:
        return search(query, passages, k)
    try:
        by_meaning = [p for _, p in store.search(query, passages, config.CHAT_VECTOR_MIN_SIMILARITY)]
    except Exception:  # noqa: BLE001 — 임베딩 API 시간 초과 등. 벡터 검색 실패로 챗봇을 막지 않는다
        logger.exception("챗봇 벡터 검색에 실패했어요 (이번 질문은 BM25로 답해요)")
        return search(query, passages, k)
    if mode == "vector":
        return by_meaning[:k]
    return rrf([search(query, passages, k=len(passages)), by_meaning])[:k]


# ---------------------------------------------------------------- 벡터 DB 미리 채우기 (scripts/rag/build_chat_vector_index.py)
# 질병관리청 문장 거르기에서 나이가 갈리는 곳: 24개월(영아 말), 156개월(청소년 말), 모름(None)
INDEX_AGES: tuple[int | None, ...] = (None, 0, 24, 156)


def all_passages() -> list[Passage]:
    """챗봇이 쓸 수 있는 모든 문단 (미리 받은 질병관리청·식약처 원문 전부). 같은 문단이 여러 번 나올 수 있다.

    처방마다 collect_passages가 만드는 문단은 모두 이 안에 있다 (나이·연결표의 넣을 말·뺄 말 경우를 다 돈다).
    식약처 제목은 품목 이름으로 둔다 (문단 열쇠에 제목이 들어가지 않아 처방전 약 이름과 달라도 같은 열쇠)."""
    from app.services.guide.kdca_doc_map import KdcaDoc, focus_of, load_map
    from app.services.guide.kdca_home_care import load_prefetched, without_limb_care
    from app.services.guide.unreviewed_drug_reference import default_prefetched

    kdca = load_prefetched()
    variants: list[tuple[int, KdcaDoc | None]] = [(int(sn), None) for sn in kdca]  # 진단명 글자로 찾은 문서
    for entry in load_map().values():
        if entry["match"] == "none":
            continue
        for d in entry["docs"]:
            focus = focus_of(entry, d["sn"])
            variants.append(
                (
                    d["sn"],
                    KdcaDoc(
                        code=entry["code"],
                        sn=d["sn"],
                        match=entry["match"],
                        include=tuple(focus.get("include", ())),
                        exclude=tuple(focus.get("exclude", ())),
                        extra_sections=tuple(focus.get("sections", ())),
                    ),
                )
            )
    # 목, 어깨 등의 염좌면 염좌 문서를 좁혀 읽는다(without_limb_care). 그 문단도 미리 넣는다
    variants += [
        (sn, without_limb_care(doc, None, [code]))
        for sn, doc in variants
        if sn == 5441 and doc
        for code in ("S134", "S434")
    ]
    out: list[Passage] = []
    for sn, doc in variants:
        raw = kdca.get(str(sn))
        if raw:
            for age in INDEX_AGES:
                out += kdca_doc_passages(sn, raw, doc, age)
    for seq, src in default_prefetched().items.items():
        out += mfds_item_passages(seq, src, src.doc.item_name)
    return out


# 답에 흔히 나오지만 문단 내용과는 관계없는 말 (자동 인용 비교에서 뺀다)
_COMMON_GRAMS = frozenset(
    _grams("있어요 해요 돼요 주세요 세요 물어보 의사 약사 선생님 처방 정보 참고 자료 있을 수 때는 경우")
)
# "자료에 없어요"처럼 답을 못 찾았다고 말한 답에는 인용을 붙이지 않는다
_NO_ANSWER = re.compile(r"나와 있지 않|나와있지 않|없어서|찾을 수 없|확인할 수 없")
# LLM이 고른 인용은 답이 '(참고) 자료에 없다'고 문장을 맺을 때만 뺀다 (#221 리뷰).
# - '없'이 아니라 문장 끝(없어요·없습니다·없어서·나와 있지 않아요·찾지 못했어요·확인되지 않아요 …)을 본다.
#   '없다'·'않다'는 뒤에 띄어쓰기·문장부호가 올 때만 본다. 그래서 '자료에는 열이 없으면 등원해도 돼요',
#   '부작용이 없는지 살펴보라고 해요', '부작용이 없다고 해요', '열이 없다면'처럼 자료에서 찾은 말은 걸리지 않고,
#   '자료를 보면 전염 기간은 나와 있지 않아요'는 걸린다.
# - '참고 자료에 따르면·의하면 열이 없어서 …'는 자료에서 찾은 말이라 '없' 끝은 보지 않는다.
#   '나와 있지 않·찾지 못했·확인되지 않'은 자료에 없다는 뜻이 분명해 '따르면' 뒤에 와도 뺀다.
# - 질문이 두 가지인 답('목욕은 처방 내용에 없어서 …')이나 '내일 미세먼지는 제가 확인할 수 없으니'처럼
#   자료와 관계없는 것을 못 찾은 답은 '자료' 말이 없어 걸리지 않는다.
_END = r"(?=[\s.,!?]|$)"
_LACK_WEAK = r"없(?:어요|습니다|어서|으니|네요|다" + _END + r"|어" + _END + r")"
_NOT_END = r"(?:아요|습니다|아서|으니|네요|았어요|았습니다|았어서|다" + _END + r"|아" + _END + r"|았다" + _END + r")"
_LACK_STRONG = (
    r"(?:(?:나와 ?있지|확인되지|확인이 ?되지) ?않"
    + _NOT_END
    + r"|찾지 ?못(?:했(?:어요|습니다|어서|으니|네요|다"
    + _END
    + r"|어"
    + _END
    + r")|해요|합니다|해서|하니))"
)
_REFERENCE = r"(?:참고 ?)?자료([^.?!\n]{0,20}?)"
_REFERENCE_LACKS_STRONG = re.compile(_REFERENCE + _LACK_STRONG)
_REFERENCE_LACKS_WEAK = re.compile(_REFERENCE + _LACK_WEAK)
_FOUND_IN_REFERENCE = re.compile(r"따르면|의하면")


def _reference_lacks(answer: str) -> bool:
    if _REFERENCE_LACKS_STRONG.search(answer):
        return True
    return any(not _FOUND_IN_REFERENCE.search(m.group(1)) for m in _REFERENCE_LACKS_WEAK.finditer(answer))


# '아래 안내를 참고해 주세요'처럼 답이 원문을 가리키면 원문을 남긴다. 다른 질문에 '자료에 없어요'라고 해도,
# 답의 다른 부분이 길어 겹침이 적어도 남긴다. '아래 내용·설명'은 답 속 목록을 가리킬 때가 많아 넣지 않는다 (#221 리뷰)
_POINTS_TO_QUOTE = re.compile(r"아래(?:의)?\s*(?:질병관리청\s*)?(?:안내|원문|참고 ?자료|자료)")


def _answer_words(answer: str, question: str) -> set[str]:
    return set(_grams(answer)) - set(_grams(question)) - _COMMON_GRAMS


# 답이 첫 문장부터 '처방 내용에 없어요'·'제가 판단해 드릴 수 없어요'라고 하면, 뒤에 덧붙인 도움말의 원문은 질문의 답이 아니다.
# 문단이 물어본 것을 담고 있을 때만 인용을 남긴다 ('코 세척은 처방 내용에 없어요' + 코 세척 문단은 남는다)
_CANNOT_ANSWER = re.compile(
    r"처방 ?내용(?:에|만으로)[^.!?\n]{0,30}(?:없|않)|(?:판단|답|말씀|확인|결정)[가-힣 ]{0,6}(?:드릴 수 없|드리기 어려)"
)


def _about_question(question: str, passage: Passage) -> bool:
    """문단 글에 질문에서 물어본 말이 있는지. 병 이름(문서 제목)과 흔한 말은 빼고 본다."""
    asked = (
        set(_grams(_STOP.sub(" ", with_source_words(question))))
        - _COMMON_GRAMS
        - set(_grams(passage.title))
        - _QUESTION_GRAMS
    )
    return bool(asked & set(_grams(passage.text)))


# 질문에 흔히 붙는 꼴. 문단과 우연히 겹쳐도 물어본 내용이 아니다
_QUESTION_GRAMS = frozenset(_grams("인데") + _grams("이면") + _grams("다음") + _grams("내일") + _grams("언제부터"))


# 질병관리청 문서의 맨 앞 요약 문단에 있는 제목. 병이 무엇인지 소개하는 내용이라 질문에 답하는 일이 드물다
_SUMMARY_HEAD = "이것만은 꼭 기억하세요"
# 요약 문단이라도 응급 행동이 있으면 거르지 않는다 ("생후 3개월 미만 … 즉시 응급실", "신속히 치과를 방문", #256 리뷰)
_URGENT = re.compile(r"응급|신속히")


def _is_plain_summary(passage: Passage) -> bool:
    return _SUMMARY_HEAD in passage.text and not _URGENT.search(passage.text)


def _paraphrases(words: set[str], passage: Passage) -> bool:
    """답이 그 문단을 풀어 쓴 것으로 볼 만큼 겹치는지 (서버가 직접 고를 때와 같은 기준)."""
    shared = len(words & set(_grams(passage.text)))
    return bool(words) and shared >= AUTO_QUOTE_MIN_SHARED and shared / len(words) >= AUTO_QUOTE_MIN_RATIO


def check_quote_ids(quote_ids: list[str], answer: str, question: str, shown: list[Passage]) -> list[str]:
    """LLM이 고른 인용 중 답의 근거가 아닌 문단을 뺀다.

    #209 평가에서 정답 없는 질문에 붙은 원문 인용은 모두 LLM이 고른 것이었다. 같은 병의 다른 문단(요약문·예방)을
    골라, 답은 '참고 자료에 없어서 추천드리기 어려워요'라고 하면서 원문이 붙거나, 답과 거의 겹치지 않는 문단이
    붙었다(비염약 기간 질문에 '면역요법은 3~5년 유지'). 그래서 '참고 자료에 없다'는 말과, 긴 답의 겹침을 본다.
    문서 맨 앞 요약 문단은 답이 그 문단을 풀어 썼을 때만 남긴다(설사 중 등원 질문에 위장관염 소개가 붙음).
    첫 문장부터 답할 수 없다고 한 답은 문단이 물어본 것을 담고 있을 때만 남긴다(예방접종 질문에 손 씻기 원문이 붙음).
    답이 '아래 안내를 참고해 주세요'처럼 원문을 가리키면 모두 보지 않고 남긴다."""
    if not quote_ids:
        return []
    if _POINTS_TO_QUOTE.search(answer):
        return list(quote_ids)
    if _reference_lacks(answer):
        return []
    words = _answer_words(answer, question)
    by_id = {p.id: p for p in shown}
    if _CANNOT_ANSWER.search(re.split(r"(?<=[.!?])\s", answer, maxsplit=1)[0]):
        quote_ids = [i for i in quote_ids if i not in by_id or _about_question(question, by_id[i])]
    quote_ids = [
        i for i in quote_ids if i not in by_id or not _is_plain_summary(by_id[i]) or _paraphrases(words, by_id[i])
    ]
    if len(words) < LLM_QUOTE_LONG_ANSWER:
        return quote_ids
    return [i for i in quote_ids if i in by_id and len(words & set(_grams(by_id[i].text))) >= LLM_QUOTE_MIN_SHARED]


def auto_quote_ids(answer: str, question: str, shown: list[Passage]) -> list[str]:
    """LLM이 질병관리청 문단을 쓰고도 quote_ids를 비워 둔 경우, 답과 가장 많이 겹치는 문단 하나를 고른다.

    답이 그 문단 내용을 풀어 쓴 것이면 원문을 함께 보여 줘야 한다 (공공누리 제4유형: 원문은 그대로, 출처 표시).
    질문에 있던 말(병 이름 등)과 흔한 말은 빼고 세서, 주제만 같고 내용은 다른 문단은 고르지 않는다."""
    if _NO_ANSWER.search(answer):
        return []
    words = _answer_words(answer, question)
    if not words:
        return []
    best: tuple[int, Passage] | None = None
    for p in shown:
        if p.source != "kdca":
            continue
        shared = len(words & set(_grams(p.text)))
        if shared >= AUTO_QUOTE_MIN_SHARED and shared / len(words) >= AUTO_QUOTE_MIN_RATIO:
            if best is None or shared > best[0]:
                best = (shared, p)
    return [best[1].id] if best else []


def pick_quote_ids(llm_ids: list[str], answer: str, question: str, shown: list[Passage]) -> list[str]:
    """답 뒤에 붙일 질병관리청 문단: LLM이 고른 것은 확인해서 남기고, 안 골랐으면 서버가 고른다."""
    if llm_ids:
        return check_quote_ids(llm_ids, answer, question, shown)
    return auto_quote_ids(answer, question, shown)


# ---------------------------------------------------------------- LLM에 줄 모양, 답에 붙일 인용
def references_block(passages: list[Passage]) -> str:
    """지금 질문 메시지 앞에 붙는 참고 자료. 질문마다 달라서 시스템(캐시)이 아니라 질문 쪽에 둔다."""
    if not passages:
        return ""
    lines = [
        f"[{p.id}] ({'질병관리청' if p.source == 'kdca' else '식약처'} · {p.title} · {p.section}) {p.text}"
        for p in passages
    ]
    return "<참고_자료>\n" + "\n".join(lines) + "\n</참고_자료>\n\n"


def quotes_text(quote_ids: list[str], shown: list[Passage]) -> tuple[str, list[dict[str, str]]]:
    """LLM이 고른 질병관리청 문단 → 답 뒤에 붙일 원문 인용과 출처. 보여 주지 않은 id·식약처 id는 무시한다."""
    by_id = {p.id: p for p in shown if p.source == "kdca"}
    picked = [by_id[i] for i in dict.fromkeys(quote_ids) if i in by_id][:MAX_QUOTES]
    if not picked:
        return "", []
    body = "\n".join(f"“{p.text}”" for p in picked)
    titles = list(dict.fromkeys(p.title for p in picked))
    source = f"(출처: 질병관리청 국가건강정보포털 「{'」·「'.join(titles)}」, 공공누리 제4유형 원문 인용)"
    sources = [{"title": p.title, "url": p.url or ""} for p in {p.title: p for p in picked}.values()]
    return f"{body}\n{source}", sources
