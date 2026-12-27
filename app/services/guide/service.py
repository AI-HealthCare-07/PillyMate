"""BE-2가 부르는 가이드 생성 입구: generate_guide(child, prescription, medications, references).

BE-2는 확정 API(PUT /prescriptions/{id}/confirm)로 저장한 값을 DB 모양 그대로 넘기면 된다.
이 파일이 그 값을 가이드 모듈(generator.generate)이 쓰는 모양으로 바꾼다.

- route·dosage_form: DB 코드값(ORAL, SYRUP …) → 가이드 스키마의 한글 값(내복, 시럽 …)
- ingredient(성분 key): 같은 제품으로 찾은 허가 품목의 성분이 2개 이상이면 복합 key (permit_combination_ingredient).
  아니면 약 이름에서 찾는다 (merge.ingredient_of, 모르면 None). 처방전 원래 이름(name_on_prescription)도 함께 본다.
- disease_group(질환군): decide_group 한 곳에서 정한다. 보호자 답(guide_answers) → 병명 낱말(match_user_input,
  exclude_user_input) → 처방 기호(match_codes) → 기호의 쉬운 병명(diagnosis_code_names, 검수한 쉬운 병명 표) 순서.
  겹치면 overrides로 하나만 남기고, 아직 답이 없는 질문(ask)을 함께 돌려준다.
  질문 조건에는 처방 기호(when_codes)와, 병원 이름(hospital_name)으로 가르는 기호(when_place_codes),
  정해진 질환군(when_groups: 기호 없이 병명 낱말로 정해져도 같은 질문을 받게)이 있다.
- record(생성 근거): 처방의 문서 종류·날짜·기관·질병분류기호로 만든다 (record_of). LLM에는 보내지 않는다.
"""

from __future__ import annotations

import logging
import re
import time
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from functools import partial
from typing import Any

from app.services.diagnosis_code_names import diagnosis_code_names
from app.services.guide import sentence_guard as sg
from app.services.guide import taboo_notice as tn
from app.services.guide import unreviewed_drug_reference as udr
from app.services.guide.allergy_class_label import CLASS_UNCHECKED_WHY, apply_label_followups
from app.services.guide.allergy_permit_facts import attach_allergy_facts
from app.services.guide.combination_notice import REASON as COMBINATION_REASON
from app.services.guide.combination_notice import REASON_CHECK as COMBINATION_CHECK_REASON
from app.services.guide.combination_notice import REASON_DUR as COMBINATION_DUR_REASON
from app.services.guide.combination_notice import REASON_DUR_CONDITION as COMBINATION_DUR_CONDITION_REASON
from app.services.guide.combination_notice import apply_prescribed_combinations, emergency_exceptions
from app.services.guide.disease_lookalike_words import drop_other_disease_words
from app.services.guide.drug_name_normalize import bracket_text
from app.services.guide.drug_reference import build_references_with_report, route_of_form, site_of
from app.services.guide.final_guards import apply_final_guards
from app.services.guide.generator import (
    TEMPLATE_DIR,
    CallLLM,
    allergy_cautions,
    allergy_entry_hits_ingredient,
    allergy_flags,
    allergy_hit_words,
    allergy_list,
    allergy_rule_medication_ids,
    context_field_names,
    generate,
    load,
    prepare_child,
)
from app.services.guide.important_info_selection import ChildInfo
from app.services.guide.injection_card import fix_injection_cards
from app.services.guide.kdca_home_care import affirmed_fragments, diagnosis_pieces, is_epiglottitis
from app.services.guide.llm_answer_fixes import (
    fallback_safety_cautions,
    fix_llm_answer,
    keep_dropped_reasons,
    keep_reference_sentences,
    only_this_age_limit,
)
from app.services.guide.merge import INGREDIENT_RULES, NAME_PREFIX_ONLY_WORDS, ingredient_of
from app.services.guide.permit_ingredient_index import (
    default_permit_index,
    form_word,
    ingredient_key,
    is_code_name_mismatch,
    is_same_product_lookup,
)
from app.services.guide.permit_storage import apply_permit_storage, bag_storage_conflict_reason
from app.services.guide.pharmacy_bag import (
    PHARMACY_PREFIX,
    SEPARATOR,
    usage_form_conflict_reason,
    with_pharmacy_references,
)
from app.services.guide.pregnancy_program_notice import add_pregnancy_program_notice
from app.services.guide.storage_wording import guide_sentence_storage_words, storage_printed_in_usage
from app.services.guide.unreviewed_drug_reference import UNREVIEWED_HEADER, UNREVIEWED_REASON, unreviewed_references

logger = logging.getLogger(__name__)


class GuideFixError(ValueError):
    """LLM 답의 안전 보정(fix_llm_answer) 실패. generate가 ValueError로 받아 보정 안 된 답 대신 fallback 가이드를 만든다."""


# 확정 API·ERD의 코드값 → 가이드 스키마(guide_content.schema.json)의 값
ROUTE_KO = {"ORAL": "내복", "EXTERNAL": "외용"}
DOSAGE_FORM_KO = {
    "SYRUP": "시럽",
    "DRY_SYRUP": "건조시럽",
    "POWDER": "산제",
    "TABLET": "정제",
    "CAPSULE": "캡슐",
    "OINTMENT": "연고",
    "CREAM": "크림",
    "EYE_DROP": "점안액",
    "SUPPOSITORY": "좌제",
    "ETC": "기타",
}
# DB 제형이 ETC(기타)일 때 약 이름의 제형 낱말 → 가이드 스키마의 제형. 귀약을 '기타'로 두면 LLM이 안약·먹는 약으로 착각한다.
FORM_FROM_NAME = {
    "이용액": "점이액",
    "점이액": "점이액",
    "점안액": "점안액",
    "점안현탁액": "점안액",
    "점이현탁액": "점이액",
    "나잘스프레이": "비강분무제",
    "에보할러": "흡입제",
    "흡입액": "흡입제",
    "네뷸": "흡입제",
    "레스퓰": "흡입제",  # 맞는 철자 (OCR 이름 교정 후)
    "레스풀": "흡입제",
    "터부헬러": "흡입제",
    "좌약": "좌제",
    "좌제": "좌제",
    "크림": "크림",
    "연고": "연고",
    "로션": "로션",
}
GROUP_ORDER = [
    "cold_bronchitis",
    "otitis_sinusitis",
    "enteritis",
    "dermatitis",
    "conjunctivitis",
    "asthma_rhinitis",
    "hfmd",
    "tooth_extraction",
    "dental_trauma",
    "dental_care",
]
# 병원 이름에 이 낱말이 있으면 치과로 본다 (place_kind). '구강악안면외과'처럼 '외과'가 들어 있어도 치과다
DENTAL_WORDS = ("치과", "구강")
# 병원 이름에 이 낱말이 있으면 치과가 아닌 과로 본다. DENTAL_WORDS가 있으면 이 목록보다 먼저 치과로 본다
NON_DENTAL_WORDS = (
    "이비인후과",
    "성형외과",
    "정형외과",
    "신경외과",
    "외과",
    "소아청소년과",
    "소아과",
    "내과",
    "가정의학과",
    "피부과",
    "안과",
    "응급의학과",
    "한의원",
    "한방",
)
# 주 템플릿 위에 덧붙이는 템플릿 (DATA-REF-006_{이름}.json, attach_to에 있는 주 질환군일 때만)
ADDON_ORDER = ["dental_sedation"]
SOURCE_KO = {"PRESCRIPTION": "처방전", "PILL_BAG": "약봉투"}


def normalize_medication(m: dict[str, Any]) -> dict[str, Any]:
    """DB 모양의 약 1개 → 가이드 모듈 모양. 원래 dict는 바꾸지 않는다."""
    out = dict(m)
    route = m.get("route")
    form = m.get("dosage_form")
    out["route"] = ROUTE_KO.get(route, route) if route else None
    out["dosage_form"] = DOSAGE_FORM_KO.get(form, form) if form else None
    if out["dosage_form"] in (None, "기타"):  # '에펙신이용액' → 점이액
        out["dosage_form"] = FORM_FROM_NAME.get(form_word(m.get("name")) or "", out["dosage_form"])
    if not out.get("ingredient"):
        out["ingredient"] = medication_ingredient(m)
    # 카드 보관 우선순위: 약봉투 약국 보관(storage) → 용법에 인쇄된 보관 → LLM(문서) 값. generator.assemble이 storage를 먼저 쓴다.
    printed = storage_printed_in_usage(m.get("usage"))
    out["storage_from_usage"] = bool(printed and not out.get("storage"))
    if out["storage_from_usage"]:
        out["storage"] = printed
    return out


KNOWN_INGREDIENTS = frozenset(key for _, key in INGREDIENT_RULES)
# 성분 표 key를 성분 집합으로: {'amoxicillin', 'clavulanate'} → 'amoxicillin/clavulanate' (복합 key를 기존 key 문자열로 맞출 때)
KNOWN_INGREDIENT_BY_PARTS = {frozenset(key.split("/")): key for key in KNOWN_INGREDIENTS}
# 허가 성분 이름이 성분 표 낱말과 달라 영어 key로 바뀌지 않는 것 (허가 데이터에서 품목을 보고 확인, 2026-12-03)
# 성분 하나는 성분 하나로만 바꾼다: '클라불란산'의 성분 표 key는 'amoxicillin/clavulanate'라 그대로 쓰면
# 테오클주(티카실린·클라불란산)에 아목시실린이 끼어든다. 아목시실린과 함께면 KNOWN_INGREDIENT_BY_PARTS가 기존 key로 맞춘다.
PERMIT_INGREDIENT_EXTRA_KEYS = {
    "클라불란산": "clavulanate",
    "희석클라불란산": "clavulanate",  # 크라목스듀오시럽·크라목스정 ('묽은클라불란산'과 같은 원료)
    "사카로마이세스보울라르디균": "saccharomyces boulardii",  # 성분 표 낱말은 앞부분 '사카로'뿐
    "낙산히드로코르티손": "hydrocortisone butyrate",  # 성분 표 낱말은 '히드로코르티손부티레이트'
}
# 허가 성분 이름(permit_ingredient_index.ingredient_key) → 성분 표 영어 key. 성분 표 낱말과 이름이 똑같을 때만.
# 약 이름 앞부분용 낱말('사카로')은 성분 이름이 아니라 뺀다.
ENGLISH_KEY_BY_PERMIT_INGREDIENT = {
    **{
        permit_name: key
        for word, key in reversed(INGREDIENT_RULES)  # 위에 있는 줄이 이기게 거꾸로 넣는다
        if word not in NAME_PREFIX_ONLY_WORDS and (permit_name := ingredient_key(word))
    },
    **PERMIT_INGREDIENT_EXTRA_KEYS,
}


def combination_ingredient_key(permit_ingredients: Iterable[str]) -> str:
    """허가 성분 이름들 → 복합 성분 key. 성분 표에 있는 성분은 영어 key로, 없는 성분은 허가 데이터의 정리된 이름 그대로.

    '/'로 나눈 성분을 한 번씩만 넣고 글자 순서로 늘어놓는다 (같은 약이면 늘 같은 문자열).
    성분 집합이 성분 표 key와 같으면 그 key 문자열을 쓴다 ('amoxicillin/clavulanate' — 페니실린 규칙이 이 key를 본다).
    예: 챔프콜드시럽 → 'acetaminophen/dl-메틸에페드린/구아이페네신/리보플라빈포스페이트/클로르페니라민/티페피딘시트르산염'
    """
    parts = frozenset(
        part for name in permit_ingredients for part in ENGLISH_KEY_BY_PERMIT_INGREDIENT.get(name, name).split("/")
    )
    return KNOWN_INGREDIENT_BY_PARTS.get(parts) or "/".join(sorted(parts))


def permit_combination_ingredient(m: dict[str, Any]) -> str | None:
    """같은 제품으로 찾은 허가 품목의 성분이 2개 이상이면 복합 성분 key, 아니면 None (이름 낱말로 찾는다).

    같은 제품 판단은 permit_ingredient_index.is_same_product_lookup (검수 전 정보·첨가제 허가정보와 같은 기준):
    고른 제품·보험코드·이름 정확히 일치로 찾았을 때만. 상표·회사명으로 찾은 품목은 다른 제품이 섞일 수 있어 쓰지 않는다.
    보호자가 제품을 골랐는데(item_seq) 그 제품으로 찾지 못하면(허가 색인에 없는 품목) 쓰지 않는다.
    보험코드·이름으로 찾은 품목이 고른 제품과 다를 수 있다 (drug_reference도 고른 제품의 보험코드만 쓴다).
    성분이 1개인 약은 바꾸지 않는다 (허가 데이터의 성분 이름이 '덱시부프로펜디.씨.'처럼 덜 정리된 품목이 있다).
    """
    ingredients, _, how = default_permit_index().lookup(m)
    if not is_same_product_lookup(m, how) or not ingredients or len(ingredients) < 2:
        return None
    return combination_ingredient_key(ingredients)


def _single_permit_ingredient(m: dict[str, Any]) -> str | None:
    """같은 제품(또는 이름 괄호 속 성분)으로 찾은 허가 성분이 하나면 그 이름, 아니면 None."""
    ingredients, _, how = default_permit_index().lookup(m)
    if not ingredients or len(ingredients) != 1 or not (is_same_product_lookup(m, how) or how == "bracket"):
        return None
    return next(iter(ingredients))


def medication_ingredient(m: dict[str, Any]) -> str | None:
    """처방 약 1개의 성분 key. 상표 낱말은 성분을 확인할 다른 길이 없을 때만 쓴다.

    1) 복합제는 허가 성분 (이름 낱말로 고르면 '챔프코프액'이 아세트아미노펜이 된다)
    2) 보호자가 고른 제품의 성분(picked_ingredient)
    3) 이름 괄호 속 성분: '챔프알러논액(세티리진염산염)' → 세티리진. '챔프'만 보면 아세트아미노펜이 된다.
       이름이 복합제인데 괄호에 그중 하나만 적혔으면('오구멘틴(아목시실린)') 복합제 key를 둔다
    4) 같은 제품의 허가 성분: 괄호가 없는 '비오플록점안액' → 오플록사신. 성분 표에 없는 성분이면 None으로 두어
       약 정보 문서로 채운다. 상표 낱말 '비오플'로 다른 성분(정장제)을 붙이지 않는다
    5) 이름에 든 낱말 (성분 이름·상표)
    """
    if key := permit_combination_ingredient(m) or ingredient_of(m.get("picked_ingredient")):
        return key
    names = (m.get("name_on_prescription"), m.get("name"))
    by_name = ingredient_of(*names)
    if in_bracket := ingredient_of(*(bracket_text(n or "") for n in names)):
        part_only = by_name and set(in_bracket.split("/")) < set(by_name.split("/"))
        return by_name if part_only else in_bracket
    if permit := _single_permit_ingredient(m):
        return ENGLISH_KEY_BY_PERMIT_INGREDIENT.get(permit) or ingredient_of(permit)
    return by_name


# drug_reference.summarize가 쓰는 '성분: {ingredient}' 다음 칸 머리말 (또는 글 끝)
_REFERENCE_INGREDIENT = re.compile(r"성분: (.+?)(?= (?:효능|주의|연령 금기(?:\(DUR\))?|흔한 부작용|이상반응|보관):|$)")


# 약 정보 파일 성분 이름 끝의 염·수화물 낱말. 떼어도 같은 성분이다 (levocetirizine hydrochloride = levocetirizine).
# butyrate·furoate처럼 에스터가 되어 다른 성분이 되는 낱말은 넣지 않는다 (hydrocortisone butyrate ≠ hydrocortisone).
SALT_WORDS = frozenset({"hydrochloride", "hydrate", "monohydrate", "trihydrate", "sodium", "potassium", "maleate",
                        "phosphate", "sulfate"})  # fmt: skip


def _ingredient_key(value: str) -> str | None:
    """약 정보의 성분 값 → 성분 표 key. 그대로 있거나, 복합제 성분마다 염·수화물 낱말을 떼면 있을 때만."""
    value = value.strip()
    if value in KNOWN_INGREDIENTS:
        return value
    parts = []
    for part in value.split("/"):
        words = part.split()
        while len(words) > 1 and words[-1] in SALT_WORDS:
            words.pop()
        parts.append(" ".join(words))
    key = "/".join(parts)
    return key if key in KNOWN_INGREDIENTS else None


def ingredient_from_reference(ref: str | None) -> str | None:
    """찾은 약 정보 요약의 '성분:' 값을 성분 표(INGREDIENT_RULES) key로. 표에 없는 값이면 None.

    식약처 원문 요약('[식약처 원문'·검수 전)처럼 모르는 값은 쓰지 않는다. 염·수화물 이름은 맞춘다 (_ingredient_key).
    """
    for found in _REFERENCE_INGREDIENT.finditer(ref or ""):
        if key := _ingredient_key(found.group(1)):
            return key
    return None


def fill_missing_ingredients(
    medications: list[dict[str, Any]], references: dict[int, str], guessed_ids: set[int] | frozenset[int] = frozenset()
) -> list[dict[str, Any]]:
    """성분이 빈 약(성분 표에 없는 상품명, 예: 아모크라듀오)만 찾은 약 정보의 성분으로 채운다. 있는 값은 바꾸지 않는다.

    알레르기 같은 성분 규칙(generator.ALLERGY_RULES·SAME_INGREDIENT_RULE)과 약 계열 팁이 이 성분을 본다 (2026-12-03 점검).
    guessed_ids: 이름이 비슷해서 붙었을 뿐 같은 제품인지 모르는 문서의 약 (references_and_guessed_ids). 다른 약 문서일 수
    있어서 그 성분으로 코드 규칙을 켜지 않는다 (LLM 참고자료로는 그대로 쓴다).
    """
    out = []
    for m in medications:
        mid = m["medication_id"]
        found = None if m.get("ingredient") or mid in guessed_ids else ingredient_from_reference(references.get(mid))
        out.append({**m, "ingredient": found} if found else m)
    return out


def record_of(prescription: dict[str, Any]) -> dict[str, Any]:
    """가이드 하단 '이번 가이드 생성 근거'의 진료 문서 정보 (generator.assemble의 record).

    처방 1건에 처방전 또는 약봉투 1장, 또는 처방전에 같은 처방의 약봉투를 더한 2장이 있다.
    약봉투를 더했으면(prescription['pill_bag'], services/pill_bag_attach) 두 문서와 교차 확인 결과를 적는다.
    질병분류기호는 OCR이 읽은 참고 값 그대로 보여 주기만 하고, LLM에는 보내지 않는다.
    """
    kind = SOURCE_KO.get(str(prescription.get("source_type") or ""), "처방전")
    # 보호자가 확인하지 않은 기호(diagnosis_extracted_unchecked)도 근거에는 OCR이 읽은 값 그대로 보여 준다
    raw = prescription.get("diagnosis_extracted") or prescription.get("diagnosis_extracted_unchecked") or ""
    codes = [c.strip() for c in raw.split(",") if c.strip()]
    documents = [
        {"type": kind, "date": prescription.get("prescription_date"), "place": prescription.get("hospital_name")}
    ]
    bag = prescription.get("pill_bag")
    if not isinstance(bag, dict):
        return {
            "documents": documents,
            "diagnosis_codes": codes,
            "cross_check": {
                "done": False,
                "mismatch_count": 0,
                "summary": f"{kind}만 사용했어요 (처방전·약봉투 교차 확인은 하지 않음)",
            },
        }
    mismatches = int(bag.get("mismatch_count") or 0)
    documents.append({"type": "약봉투", "date": bag.get("date"), "place": None})
    summary = (
        f"처방전과 약봉투에서 확인이 필요한 약 {mismatches}개 → 해당 약에 약사 확인을 켰어요"
        if mismatches
        else f"처방전과 약봉투의 약 {bag.get('checked') or 0}개가 용량·횟수·일수에서 서로 맞아요"
    )
    return {
        "documents": documents,
        "diagnosis_codes": codes,
        "cross_check": {"done": True, "mismatch_count": mismatches, "summary": summary},
    }


def _group_templates() -> list[tuple[str, dict[str, Any]]]:
    return [
        (g, load(f"DATA-REF-006_{g}.json")) for g in GROUP_ORDER if (TEMPLATE_DIR / f"DATA-REF-006_{g}.json").exists()
    ]


def _squash(text: str | None) -> str:
    return (text or "").replace(" ", "")


def disease_groups_of(diagnosis_user_input: str | None) -> list[str]:
    """보호자 입력 병명 → 질환군 목록 (입력에 먼저 나온 순서). 약 이름으로 병명을 추측하지 않는다 (NFR-SAFE-002).

    부정 조각('중이염 아님')은 보지 않는다(kdca_home_care.affirmed_fragments). 템플릿의 exclude_user_input은 그 말이 든
    병 조각(쉼표로 나눈 괄호 포함 원문)에만 적용한다: '이 뽑아야 한대요'는 아직 뽑지 않았고, '충치(없음.)'는 충치가 아니며,
    '지루 피부염, 습진'의 습진은 피부염 질환군을 켠다."""
    pieces = [
        (_squash(p), [drop_other_disease_words(f) for f in affirmed_fragments(p)])
        for p in diagnosis_pieces(diagnosis_user_input)
    ]
    found: list[tuple[int, str]] = []
    for group, tpl in _group_templates():
        excluded = [_squash(w) for w in tpl.get("exclude_user_input", [])]
        words = [_squash(w) for w in tpl.get("match_user_input", [])]
        offset = 0  # 조각을 '|'로 이은 글에서의 자리 (입력 순서)
        hit_at: int | None = None
        for whole, frags in pieces:
            skip = any(w and w in whole for w in excluded)
            if (
                group == "dermatitis"
                and "기저귀" in whole
                and "지루" not in whole
                and any("아토피" in f for f in frags)
            ):
                skip = False
            for frag in frags:
                hits = [frag.find(w) for w in words if w and w in frag]
                if hits and not skip and hit_at is None:
                    hit_at = offset + min(hits)
                offset += len(frag) + 1
        if hit_at is not None:
            found.append((hit_at, group))
    return [g for _, g in sorted(found)]


@dataclass(frozen=True)
class GroupDecision:
    """질환군 결정. groups[0]을 쓴다. reason은 왜 그렇게 정했는지(로그·테스트), questions는 아직 답이 없는 질문."""

    groups: list[str]
    reason: str
    questions: list[dict[str, str]]
    addons: tuple[str, ...] = ()

    @property
    def group(self) -> str:
        return self.groups[0] if self.groups else "other"


def _groups_by_codes(
    extracted: str | None, templates: list[tuple[str, dict]], said_no: set[str], use_easy: bool
) -> list[tuple[str, str]]:
    """③·④ 처방에 적힌 기호 순서대로: 템플릿 match_codes(앞자리), use_easy면 그 기호의 쉬운 병명."""
    out: list[tuple[str, str]] = []
    for n in diagnosis_code_names(extracted):
        out += [
            (g, f"처방 기호 {n.code}")
            for g, t in templates
            if g not in said_no and any(n.code.startswith(p) for p in t.get("match_codes", []))
        ]
        if use_easy and n.easy_name:
            out += [(g, "처방 기호의 쉬운 병명") for g in disease_groups_of(n.easy_name) if g not in said_no]
    return out


def place_kind(hospital_name: str | None) -> str:
    """처방 병원 이름(OCR 값) → 'dental'(치과) · 'other'(다른 과) · 'unknown'(비었거나 과 이름이 없음, 예: OO병원).

    머리·얼굴 외상 기호(S005 입술·입 안 등)는 치과·이비인후과·성형외과가 함께 써서, 치과 문장을 다른 과 처방에
    내보내지 않으려고 병원 이름을 본다. 종합병원 이름에는 과가 없어 'unknown'이 된다."""
    name = _squash(hospital_name)
    if not name:
        return "unknown"
    if any(w in name for w in DENTAL_WORDS):
        return "dental"
    return "other" if any(w in name for w in NON_DENTAL_WORDS) else "unknown"


def _ask_applies(ask: dict[str, Any], codes: list[str], place: str, groups: Iterable[str] = ()) -> bool:
    """⑥ 질문 조건: when_codes(앞자리)에 맞거나, 정해진 질환군(groups)이 when_groups에 있거나,
    병원이 when_place_codes.places일 때 그 기호(prefixes 앞자리, exact 같은 기호).

    when_groups: 기호 없이 병명에 '충치'만 적어도 K02와 같게 발치·수면 질문을 받게 한다."""
    if any(c.startswith(p) for c in codes for p in ask.get("when_codes", [])):
        return True
    if any(g in groups for g in ask.get("when_groups", [])):
        return True
    by_place = ask.get("when_place_codes")
    if not by_place or place not in by_place.get("places", []):
        return False
    # 3자리만 적힌 기호(S00)는 exact로만 본다. 앞자리로 비교하면 S000(두피)·S003(코)까지 걸린다
    return any(
        c in by_place.get("exact", []) or any(c.startswith(p) for p in by_place.get("prefixes", [])) for c in codes
    )


def decide_group(prescription: dict[str, Any]) -> GroupDecision:
    """질환군을 정하는 한 곳. 모든 템플릿이 같은 순서를 따른다.

    ① 보호자 답(guide_answers: {질문 id: True/False}): 예면 그 질환군, 아니요면 그 질환군은 빼고 정한다
    ② 병명 낱말: match_user_input에 맞고 exclude_user_input에 걸리지 않는 템플릿
    ③ 처방 기호: 템플릿의 match_codes (앞자리로 비교, 'K021' → 'K02')
    ④ ①·②에 아무것도 없을 때: 처방 기호의 쉬운 병명으로 ② (검수한 표에 없는 기호는 짐작하지 않는다).
       ③과 ④는 같은 단계라 처방에 적힌 기호 순서로 고른다. 'J00, K021'은 감기·기관지염, 'K021, J00'은 치과 치료 후.
       예전에는 ③에 맞으면 ④를 보지 않아, match_codes가 있는 치과 치료 후가 기호 순서와 상관없이 이겼다 (#165 리뷰)
    ⑤ 겹치면 overrides가 진 쪽을 뺀다 (발치 후가 치과 치료 후를 이긴다)
    ⑥ ask 조건(when_codes, when_groups)에 맞고 아직 답도 결정도 없는 질문은 questions로 돌려준다 (화면이 예/아니요로 묻는다).
       when_groups는 ①-④에서 고른 질환군(overrides 전)을 본다. 예: 병명 '충치'만 → 치과 치료 후 → K02와 같게
       '오늘 이를 뽑았나요?'·'수면(진정) 치료를 받았나요?'를 묻는다
       when_place_codes는 병원 이름(place_kind)이 places에 있을 때만 본다. 예: 입술 상처 S0150은 치과·병원 이름 모름이면
       '이(치아)를 다쳤나요?'를 묻고, 이비인후과·성형외과면 묻지 않는다 (치아 외상 뒤 템플릿)
    ⑦ 덧붙임(ADDON_ORDER): 주 질환군이 attach_to에 있으면 보호자 답이나 병명·특이사항(symptom_notes) 낱말로 붙인다.
       예: 치과 치료 후·발치 후 + '수면치료 받고 왔어요' → 수면(진정) 치료 뒤 24시간 안내
    """
    templates = _group_templates()
    answers = prescription.get("guide_answers") or {}
    codes = [n.code for n in diagnosis_code_names(prescription.get("diagnosis_extracted"))]

    place = place_kind(prescription.get("hospital_name"))
    said_yes = [g for g, t in templates if (q := t.get("ask")) and answers.get(q["id"]) is True]
    said_no = {g for g, t in templates if (q := t.get("ask")) and answers.get(q["id"]) is False}
    diagnosis = prescription.get("diagnosis_user_input")
    if is_epiglottitis(diagnosis, codes):
        said_no.add("cold_bronchitis")
    # 처방 기호가 기저귀 피부염(L22)뿐이면 병명에 '피부염'만 적어도 피부염 템플릿(아토피 수칙)을 쓰지 않는다
    if (
        any(c.startswith("L22") for c in codes)
        and not any(c.startswith(("L20", "L23", "L24", "L25", "L30", "L50")) for c in codes)
        and not any(w in f for f in affirmed_fragments(diagnosis) for w in ("아토피", "접촉", "두드러기"))
    ):
        said_no.add("dermatitis")
    said_yes = [g for g in said_yes if g not in said_no]
    by_words = [g for g in disease_groups_of(diagnosis) if g not in said_no]
    picked: list[tuple[str, str]] = [(g, "보호자 답") for g in said_yes]
    picked += [(g, "병명 낱말") for g in by_words]
    # 쉬운 병명은 보호자 답·병명 낱말이 없을 때만 본다
    picked += _groups_by_codes(prescription.get("diagnosis_extracted"), templates, said_no, use_easy=not picked)
    seen: dict[str, str] = {}
    for g, why in picked:
        seen.setdefault(g, why)
    beaten = {o for g, t in templates if g in seen for o in t.get("overrides", [])}
    groups = [g for g in seen if g not in beaten]
    questions = [
        {"id": q["id"], "question": q["question"], "group": g}
        for g, t in templates
        if (q := t.get("ask")) and q["id"] not in answers and g not in seen and _ask_applies(q, codes, place, seen)
    ]
    reason = seen[groups[0]] if groups else "맞는 질환군 없음"
    main = groups[0] if groups else "other"
    addons: list[str] = []
    # ⑦ 덧붙임: 주 질환군이 attach_to에 있을 때만. 보호자 답 → 병명·특이사항 낱말 (아니요면 붙이지 않는다)
    notes = _squash(f"{prescription.get('diagnosis_user_input') or ''} {prescription.get('symptom_notes') or ''}")
    for name in ADDON_ORDER:
        path = TEMPLATE_DIR / f"DATA-REF-006_{name}.json"
        if not path.exists():
            continue
        tpl = load(path.name)
        if main not in tpl.get("attach_to", []):
            continue
        q = tpl.get("ask")
        answer = answers.get(q["id"]) if q else None
        if answer is False:
            continue
        if answer is True or any(w and _squash(w) in notes for w in tpl.get("match_user_input", [])):
            addons.append(name)
        elif q and q["id"] not in answers and _ask_applies(q, codes, place, seen):
            questions.append({"id": q["id"], "question": q["question"], "group": name})
    return GroupDecision(groups, reason, questions, tuple(addons))


def disease_groups_for(prescription: dict[str, Any]) -> list[str]:
    """질환군 목록 (decide_group의 groups). #159 리뷰: 처방전에 B084만 있고 병명 칸이 비면 '기타'가 됐다."""
    return decide_group(prescription).groups


def _service_llm(call_haiku: CallLLM) -> CallLLM:
    """서비스 가이드의 LLM 부르기: GUIDE_FEW_SHOT_ENABLED면 시스템 프롬프트 뒤에 좋은 답 예시를 붙인다.

    call_llm을 넘기는 곳(평가 run.py, few-shot 비교 API, 테스트)은 예시를 붙일지 스스로 정하므로 여기를 지나지 않는다.
    """
    from app.core import config
    from app.services.guide.few_shot import with_examples

    if not config.GUIDE_FEW_SHOT_ENABLED:
        return call_haiku

    def call(system: str, user: str) -> dict[str, Any]:
        return call_haiku(with_examples(system), user)

    return call


def generate_guide(
    child: dict[str, Any],
    prescription: dict[str, Any],
    medications: list[dict[str, Any]],
    references: dict[int, str] | None = None,
    call_llm: CallLLM | None = None,
    record: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """확정된 처방 1건으로 가이드를 만든다. API 명세 G1(POST /prescriptions/{id}/guide)에서 BE-2가 부른다.

    child        : CHILD 행 (birth_date, weight_kg, allergies 문자열 그대로 OK)
    prescription : PRESCRIPTION 행 (prescription_id, prescription_date, diagnosis_user_input, symptom_notes,
                   source_type·hospital_name·diagnosis_extracted는 생성 근거용, 없어도 됨)
    medications  : 그 처방의 MEDICATION 행 목록 (route·dosage_form 코드값 그대로 OK)
    references   : {medication_id: 참조 정보 요약}. 비우면 references_for()로 찾는다 (못 찾은 약은 약사 확인이 켜짐)
    call_llm     : 테스트용. 비우면 Claude Haiku를 부른다.
    record       : 생성 근거. 비우면 record_of(prescription)로 만든다.
    """
    decision = decide_group(prescription)
    logger.info(
        "질환군 %s (%s), 덧붙임 %s, 남은 질문 %d개",
        decision.group,
        decision.reason,
        ",".join(decision.addons) or "없음",
        len(decision.questions),
    )
    llm_label = "LLM"
    if call_llm is None:
        from app.services.guide.llm_client import LLM_LABEL, call_haiku  # 키가 필요할 때만 불러온다

        call_llm, llm_label = _service_llm(call_haiku), LLM_LABEL
    # 코드가 켜는 약사 확인 (prescriptions.guide_inputs가 채운 칸):
    # 처방전에 더한 약봉투와 확정 값이 다름(pill_bag_mismatch), 약봉투 보관 칸과 주의 칸이 냉장을 반대로 말함(pharmacy_storage_conflict)
    # 약봉투 보관 칸이 처방 제품의 허가 보관 조건과 반대일 때도 같은 이유로 켠다 (permit_storage, 약봉투 주의 칸과 충돌이 없을 때만)
    rule_flags = {
        m["medication_id"]: reason
        for m in medications
        if (
            reason := "; ".join(
                r
                for r in (
                    m.get("pill_bag_mismatch"),
                    m.get("pharmacy_storage_conflict")
                    or (bag_storage_conflict_reason(normalize_medication(dict(m))) if m.get("storage") else None),
                    AS_NEEDED_LIMIT_REASON if m.get("as_needed") and m.get("max_count_unsure") else None,
                    usage_form_conflict_reason(m),  # 처방 용법이 약 모양과 다른 경로를 말함
                )
                if r
            )
        )
    }
    meds = [normalize_medication(m) for m in medications]
    guessed_ids: set[int] = set()  # 넘겨받은 references는 어떻게 찾았는지 모르므로 부른 쪽을 믿는다
    if references is None:  # 넘겨받은 게 없으면 약 정보 파일에서 찾는다 (RAG, GUIDE-004)
        references, guessed_ids = references_and_guessed_ids(meds, _child_info(child, prescription))
    meds = fill_missing_ingredients(meds, references, guessed_ids)
    allergies = allergy_list(child.get("allergies"))
    # 계란·페닐케톤뇨증·과당불내성처럼 식약처 허가정보(첨가제·허가 문장)로 확인하는 알레르기가 있으면 약마다 허가정보를 붙인다
    meds = attach_allergy_facts(meds, allergies)
    answer_llm, confirmed = call_llm, medications
    fix_failed: list[Exception] = []
    predecessors: dict[Any, dict[str, str]] = {}  # LLM 답에서 앞 문장을 가리키는 문장과 그 앞 문장

    def call_llm_with_fixes(system: str, user: str) -> Any:
        # LLM 답의 약 카드 칸을 운영 후처리 전에 코드로 고친다 (핵심 문장·먹이는 방법·약사 확인 조건·금기·부작용 빈도)
        # 보정이 실패하면 보정 안 된 답을 쓰지 않는다: generate가 fallback 가이드를 만든다.
        # 보정 실패는 LLM 실패가 아니고 같은 입력이면 또 실패하므로 LLM을 다시 부르지 않는다 (PR #152 리뷰).
        if fix_failed:
            raise GuideFixError("안전 보정이 이미 실패해 LLM을 다시 부르지 않아요") from fix_failed[0]
        answer = answer_llm(system, user)
        predecessors.clear()
        predecessors.update(sg.llm_predecessors(answer))
        try:
            return fix_llm_answer(answer, child, prescription, confirmed, references, guessed_ids)
        except Exception as e:
            fix_failed.append(e)
            logger.exception("LLM 답의 안전 보정이 실패해 그 답을 쓰지 않아요 (LLM 생성 실패 아님)")
            raise GuideFixError(f"안전 보정 실패: {type(e).__name__}") from e

    guide = generate(
        call_llm=call_llm_with_fixes,
        child=child,
        prescription=prescription,
        medications=meds,
        references=references,
        disease_group=decision.group,  # 대표 질환군 (스키마 disease_group, 첫 번째)
        addons=decision.addons,
        # 생활 안내·관리 포인트를 합칠 질환군. decide_group이 보호자 답('아니요')과 overrides를 반영한 목록을 그대로 쓴다.
        # 병명으로 다시 구하면 '아니요'로 뺀 질환군이 돌아오고, 기호로만 잡힌 질환군은 빠진다 (#171 리뷰)
        disease_groups=list(decision.groups),
        rule_flags=rule_flags,
        record=record if record is not None else record_of(prescription),
        llm_label=llm_label,
    )
    # fallback 가이드에도 코드가 확정하는 금기·중단 문장을 붙인다 (LLM 답이 없으면 fix_llm_answer를 거치지 않았다)
    guide = fallback_safety_cautions(guide, child, prescription, confirmed, references, guessed_ids)
    guide = drop_unsupported_storage(drop_unsupported_form_tips(guide, meds, references), meds, references)
    # 처방 제품이 정해졌고 보관 근거가 허가 원문이면 보관 칸을 원문 조건 문장으로 (LLM이 바꿔 쓴 보관 뜻을 쓰지 않음)
    guide = apply_permit_storage(guide, meds, references)
    # 처방전 용법에 인쇄된 보관(냉장보관 등)과 다른 보관 온도 문장은 뺀다 (보관 칸 자체는 normalize_medication이 채운다)
    guide = drop_storage_sentences_unlike_usage(guide, meds)
    guide = drop_storage_from_cautions(guide, meds)
    guide = fix_drowsiness_and_driving(guide)
    guide = drop_unsupported_allergy_reasons(
        guide,
        allergies,
        references,
        allergy_rule_medication_ids(allergies, meds),
        code_reasons=allergy_flags(allergies, meds),
    )
    guide = drop_prescribed_conditions(guide)
    age_months = prepare_child(child, prescription.get("prescription_date"))["age_months"]
    guide = drop_inapplicable_age_conditions(guide, age_months)
    # 프롬프트로는 일정하게 지켜지지 않아(M3 10번 중 3번, 평가 v1 edge03 3번 중 1번) 코드로 켜는 안전 규칙 두 가지
    guide = require_check_for_as_needed_without_limits(guide)
    dur_alerts = dur_age_alerts(references, age_months)
    label_taboos = {mid: t for mid, t in reference_age_taboos(references, age_months).items() if mid not in dur_alerts}
    guide = apply_reference_age_taboos(guide, label_taboos)
    # 약봉투 안내가 앞에 붙어도 뒤에 검수 전 정보가 섞여 있으면 약사 확인을 켠다 (startswith가 아니라 포함 여부)
    guide = require_pharmacist_check(guide, {mid for mid, ref in references.items() if UNREVIEWED_HEADER in ref})
    # 이름과 보험코드가 서로 다른 제품을 가리키는 약: 어느 제품인지 정할 수 없으니 켠다 (drug_reference 예외 단계)
    mismatch_ids = {m["medication_id"] for m in meds if is_code_name_mismatch(m)}
    guide = require_pharmacist_check(guide, mismatch_ids, CODE_NAME_MISMATCH_REASON)
    # 공식 정보(검수 문서·검수 전 요약)가 없는 약: 연령 금기 같은 공식 정보를 확인할 수 없으니 LLM에 기대지 않고 켠다
    no_official = {m["medication_id"] for m in meds if not has_official_reference(references.get(m["medication_id"]))}
    guide = require_check_without_official_reference(guide, no_official)
    guide = apply_dur_age_alerts(guide, dur_alerts)
    guide = add_reference_sources(guide, references)
    code_cautions = allergy_cautions(allergies, meds)
    before_allergy = {c.get("medication_id"): list(c.get("cautions") or []) for c in guide.get("medications") or []}
    guide = apply_allergy_cautions(guide, code_cautions, allergy_hit_words(allergies, meds))
    # 위에서 '알레르기' 낱말로 빠진 문장 중 참고자료(검수 문서·허가 요약)에 그대로 있는 문장은 되살린다 (LLM 문장은 아님)
    guide = keep_reference_sentences(guide, before_allergy, references)
    # 계열 알레르기 규칙이 안 건 약: 판단할 수 없는 알레르기 LLM 문장 정리, 처방 메모 기저질환의 허가 문장 연결
    guide = apply_label_followups(guide, set(code_cautions), allergies, meds, prescription)
    # 함께 처방된 약이 허가 원문의 병용 금기에 적혀 있으면 어떤 조합인지 두 카드에 알린다 (combination_notice)
    # 식약처 DUR 병용금기 표가 있으면 보완한다 (조건의 나이는 아이 나이로 판단)
    combined = apply_prescribed_combinations(
        guide, meds, set(code_cautions) | set(dur_alerts) | set(label_taboos), age_months
    )
    # 허가 원문 금기 / DUR 금기 / DUR 조건 확인 / 같이 먹여도 되는지 확인
    for reason in (
        COMBINATION_REASON,
        COMBINATION_DUR_REASON,
        COMBINATION_DUR_CONDITION_REASON,
        COMBINATION_CHECK_REASON,
    ):
        guide = require_pharmacist_check(guide, {m for m, r in combined.items() if r == reason}, reason)
    # DUR '위급상황 제외' 조합: 보호자 화면(약사 확인 칸·챗봇)에는 내지 않고 서버 로그에만 남긴다 (#173 리뷰)
    if emergency := emergency_exceptions(meds, age_months):
        logger.info("DUR 위급상황 예외 조합 (보호자 화면에는 안 냄): medication_ids=%s", sorted(emergency))
    # 코드가 붙인 약사 확인·DUR 문구('복용하기 전에')까지 외용약 동사로 바꾼다
    guide = fix_internal_field_names(guide)
    joined = {c["medication_id"]: (c.get("pharmacist_check") or {}).get("reason") for c in guide["medications"]}
    guide = finalize_pharmacist_reasons(guide)
    guide = keep_dropped_reasons(guide, joined, references)
    guide = fix_external_wording(guide)
    # 맨 마지막: 건너뛰기 표현·자살 경고 자리·중대 반응 중단 문장·포함 중복 (final_guards)
    guide = apply_final_guards(guide, meds, references, predecessors, age_months)
    # 주사약 카드: 확인 화면이 ORAL로 보내 LLM·코드 문장이 "먹여요"로 나간 것을 바로잡는다
    guide = fix_injection_cards(guide, medications)
    # 임신예방프로그램 약: 여자아이·만 13세(초경 평균 연령) 이상만. 성별은 여기서만 쓰고 LLM에는 보내지 않는다
    return add_pregnancy_program_notice(guide, meds, child.get("gender"), age_months)


# how_to_give에서 근거를 확인할 제형 요령: (문장에 이 말이 있으면, 근거 글에 이 말 중 하나가 있어야 남긴다)
# 프롬프트로 막아도 LLM이 건조시럽에 '물에 녹여', 시럽에 '계량컵으로 재서'를 자주 지어내서 코드로 거른다.
# 물약 계량 안내는 med_tips(form.liquid.measure)가 따로 붙인다.
# (문장에 이 말이 있으면, 근거 글에 이 말 중 하나가 있어야 남긴다, 근거 없이도 되는 제형 — 프롬프트의 기본 요령 예시)
# '꺼내 두세요'류는 시간('10분')·'상온'·'꺼내 두면 덜 차가워요'처럼 꼴이 많아 낱말 대신 정규식으로 찾는다 (#290 리뷰)
# '빛을 피해 실온에 두세요'는 보관법이고, '실온에 2시간 두면 상해요'·'꺼내 두면 안 돼요'는 지켜야 할 주의라서 들지 않는다
_WAIT = r"(?:잠깐|잠시|\d+\s*(?:[~∼-]\s*\d+\s*)?(?:분|시간)(?:\s*(?:정도|쯤|동안|간))?)"
_NOT_WARNING = r"(?![^.]*(?:지\s*마|지\s*말|안\s*(?:돼|되|됩)|버려|버리|상하|상할|상해|변질|떨어))"
# '꺼내 두었다가 먹이면 안 돼요'·'실온에 두었다가 다시 냉장고에 넣지 마세요'도 주의다. 다만 '꺼내 두었다가 먹이고, 남은 약은 버리세요'처럼
# 다른 절에 붙은 금지까지 보면 근거 없는 요령이 남으므로 같은 절 안에서만 본다 (#290 리뷰)
_NOT_WARNING_HERE = (
    r"(?!(?:(?!,|(?<!냉장)(?<!두)고\s|[며되]\s)[^.])*"
    r"(?:지\s*마|(?:먹이|먹|넣|두|놓)지\s*말|안\s*(?:돼|되|됩)|상하|상할|상해|변질))"
)
_TAKE_OUT_TIP = re.compile(
    r"꺼내\s*(?:두세요|놓으세요)"
    rf"|꺼내\s*(?:둬|두고\s*먹|(?:두었|놓았)다가\s*먹){_NOT_WARNING_HERE}"
    rf"|실온에\s*(?:두었다가|(?:잠깐|잠시)\s*두){_NOT_WARNING_HERE}"
    rf"|꺼내\s*(?:두면|놓으면|놔|뒀다가\s*먹){_NOT_WARNING}"
    rf"|(?:실온|상온)에(?:서)?\s*(?:{_WAIT}\s*(?:두|둬|뒀|놓|놔)|(?:두었|뒀|놓았)다가){_NOT_WARNING}"
)
FORM_TIP_EVIDENCE: list[tuple[tuple[str, ...] | re.Pattern[str], tuple[str, ...], frozenset[str]]] = [
    (("녹여", "녹인", "녹이", "섞어", "섞은", "타서"), ("녹여", "녹인", "녹이", "용해", "물에 타", "섞"), frozenset()),
    # 이미 물에 탄 건조시럽(mL로 먹는 현탁 시럽)에 '가루를 물에 개어'가 붙던 문제. 가루약(산제)은 기본 요령이라 둔다
    (("개어", "개서"), ("개어", "개서"), frozenset({"산제"})),
    (("계량",), ("계량",), frozenset()),  # 계량컵·계량스푼·계량 도구
    (("흔들어", "흔든", "흔들지"), ("흔들", "흔든"), frozenset()),
    (("닿지 않",), ("닿지",), frozenset({"점안액"})),  # 안약의 '용기 끝이 눈에 닿지 않게'만 기본 요령
    (
        ("눌러", "누르"),
        ("눌러", "누르", "누른", "압박", "누점"),
        frozenset(),
    ),  # 귀약을 넣고 귀 입구 누르기, 눈구석(누낭) 누르기 등
    (("당겨", "당기"), ("당겨", "당기"), frozenset()),  # 귓바퀴 당기기
    # '냉장 보관한 약은 먹이기 전에 꺼내 두었다가 먹여요': 실온에 두는 시간이 정해진 약이 있어 근거 없이 말하지 않는다
    (
        _TAKE_OUT_TIP,
        ("꺼내", "꺼낸", "실온에", "상온에", "실온이 되"),
        frozenset(),
    ),
    (("기울", "옆으로 눕", "눕혀", "누워", "위로 향하게"), ("기울", "눕", "누워", "향하게"), frozenset()),
    # '먹인 뒤 바로 눕히지 말고 앉혀 두세요' (안약을 넣을 때 눕히는 자세는 아님)
    (("눕히지", "눕히기보다", "눕지", "앉아 있", "앉혀"), ("눕", "누워", "앉"), frozenset()),
]


def _says_tip(words: tuple[str, ...] | re.Pattern[str], text: str) -> bool:
    return bool(words.search(text)) if isinstance(words, re.Pattern) else any(w in text for w in words)


# 허가 원문 문장이 말하는 투여 경로. 요령 낱말이 같아도 다른 경로의 문장('점안시 용기 입구가 닿지 않도록')은 먹는 약의 근거가 아니다.
# 주사는 집에서 하는 투여가 아니라 어느 카드의 근거도 되지 않는다.
# '피하'는 주사 말이 이어질 때만 주사다 ('직사광선을 피하여'·'눈 접촉을 피하고'의 동사 '피하다'는 아님, #203 리뷰)
_TIP_ROUTES = (
    ("주사", re.compile(r"주사|정맥|근육\s?내|피하\s?(?:주사|투여|주입|조직)|피하에|점적\s?주입|수액")),
    ("눈", re.compile(r"점안|안연고|결막|눈에\s?(?:넣|바르)")),
    ("귀", re.compile(r"점이|귀에\s?넣|외이도")),
    ("코", re.compile(r"비강|코에\s?(?:넣|뿌)|분무")),
    # '올바르게'·'바르게'(곧게)의 '바르'는 바르는 경로가 아니다
    ("피부", re.compile(r"(?<!올)바르(?!게)|도포|피부에|붙이")),
    ("먹는", re.compile(r"복용|경구|먹|마시|삼키|내복")),
)
_TIP_NEG = re.compile(
    r"지\s?(?:않|말|마)|서는\s?안|면\s?안|금지|금한다"
    # '…하면 해로운 결과'도 하지 말라는 뜻이다 ('씹거나 녹이거나 부수면 … 치명적일 수 있다', '홍차와 섞으면 침전이 생길 수 있다')
    r"|면\s[^,.]*?(?:치명|위험|사망|중독|침전|손상|파괴|변질|남용|효과가\s?(?:없|떨어|감소|줄))"
)
# 부정이 미치는 범위의 끝: 쉼표, 이어 주는 말('…하고 ', '…하며 ', '…하되 '). '흔들거나 냉동하지 않는다'의 '거나'는 뒤의 부정을
# 함께 받으므로 끝으로 보지 않는다
_TIP_SCOPE_END = re.compile(r"[,;]|(?:고|며|되|면서)\s")


# 근거 낱말은 낱말 첫머리로 쓰인 곳만 센다. 허가 원문 전체를 찾으면 다른 낱말 속 글자('사용해야'·'괴사용해'의 '용해',
# '상당기간'의 '당기', '흉부압박감'의 '압박')가 '물에 녹여'·'귓바퀴를 당겨'의 근거로 잡힌다 (#203 리뷰 확인 중 발견).
# '주의를 기울여야 한다'처럼 마음을 쓰는 관용 표현의 '기울'은 고개·몸을 기울이는 요령이 아니다
_NOT_TIP_USE = re.compile(r"(?:주의|관심|노력|신경)[을를]?\s?기울")


# 한자어 동작 낱말은 동사로 쓰일 때만 요령이다 ('용해하여·용해시켜', '압박시킨'). 병 이름·증상('독성 표피 괴사 용해(TEN)',
# '전신의 압박감')은 아니다
_ACTION_NOUNS = ("용해", "압박")
_AS_VERB = r"(?=하|시|해|한|할|된|되|돼)"


def _proof_in(text: str, words: tuple[str, ...]) -> bool:
    text = _NOT_TIP_USE.sub(" ", text)
    return any(re.search(rf"(?<![가-힣]){re.escape(w)}{_AS_VERB if w in _ACTION_NOUNS else ''}", text) for w in words)


def _tip_marks(text: str, words: tuple[str, ...]) -> set[tuple[bool, frozenset[str]]]:
    """요령 낱말마다 (그 낱말이 든 마디가 부정인가, 그 낱말이 든 절의 때). '사용 전 잘 흔들어 복용하되, 냉동하지 않는다'의
    흔들기는 긍정이다. 낱말의 첫머리로 쓰인 곳만 본다('사용해야'의 '용해'는 아님). 그런 곳이 없으면 전처럼 문장 전체로 본다."""
    out = set()
    for w in words:
        for m in re.finditer(rf"(?<![가-힣]){re.escape(w)}", text):
            rest = text[m.start() :]
            end = _TIP_SCOPE_END.search(rest, len(w))
            starts = [e.end() for e in _TIP_SCOPE_END.finditer(text[: m.start()])]
            clause = text[starts[-1] if starts else 0 : m.start() + (end.end() if end else len(rest))]
            out.add((bool(_TIP_NEG.search(rest[: end.end() if end else len(rest)])), frozenset(_tip_times(clause))))
    return out or {(bool(_TIP_NEG.search(text)), frozenset(_tip_times(text)))}


def _tip_negations(text: str, words: tuple[str, ...]) -> set[bool]:
    return {neg for neg, _times in _tip_marks(text, words)}


# 언제 하는 일인가: '사용 전 흔들어'와 '사용 후 흔들어'는 같은 근거가 아니다
_TIP_TIME = re.compile(
    r"(?:사용|복용|투여|먹이기|넣기|바르기|점안|투약)\s?(전|후)|(?:먹인|넣은|바른|사용한|복용한|점안한)\s?(?:뒤|후)"
)


_TIP_STORE = re.compile(r"보관|보존")
# 물약을 처음 만들 때(조제) 하는 일: '표선까지 물을 부어 잘 섞은 다음', '일단 용해시에는 5일 안에', '물 24 mL에 용해시킨 후'.
# 먹일 때마다 하는 요령('물에 녹여 먹여 주세요')의 근거가 아니다
_TIP_PREP = re.compile(r"조제|표선|현탁한|일단\s?(?:용해|현탁|조제)|용해시(?:에는|킨\s?후)")
# 언제 하는지 말하는 말: 이 말이 든 절만 빠지면 남은 절은 때를 잃는다 ('먹은 뒤 바로 눕히지 말고 잠시 앉아 있게' → '잠시 앉아 있게')
_TIP_ANCHOR = re.compile(
    r"(?:먹인|먹은|넣은|바른|붙인|사용한|복용한|점안한)\s?(?:뒤|후)|(?:사용|복용|투여|먹이기|넣기|바르기|점안|투약)\s?(?:전|후)"
)
# 무엇에 닿거나 무엇을 누르는가: '손이 닿지 않는 곳'과 '눈 및 점막에 닿지 않게'는 같은 요령이 아니다
_TIP_TARGETS = (
    ("눈", re.compile(r"눈(?!물주머니)|안구|결막|속눈썹|안각|누낭|누점|눈물주머니")),
    ("손", re.compile(r"손(?!가락으로)|손이")),
    ("얼굴", re.compile(r"얼굴|안면")),
    ("입·점막", re.compile(r"점막|입\s|입안|구강|혀")),
    # 무엇에 타는가: '물에 녹여'와 '혀 밑에 용해시켜'(설하정)·'물 없이 혀 위에서 녹여'는 같은 요령이 아니다
    ("물·음료", re.compile(r"(?<![가-힣])물(?:에|과|을|로|이나|\s?또는)|음료|우유|주스|용액")),
    ("상처·피부", re.compile(r"상처|피부|환부")),
    ("귀·코", re.compile(r"귀|외이도|코|비강")),
)


# 무엇을 누르는가: 허가 원문은 눈 안쪽 구석(누낭·눈물주머니)을 누르라 하고, 눈(눈알)을 누르라 하지 않는다
_PRESS_VERB = re.compile(r"눌러|누르|누른|압박")
_OBJECT = re.compile(r"([가-힣]+?)(?:부를|을|를)(?![가-힣])")
_CORNER = re.compile(r"구석|모서리|머리|안각|누낭|누점|눈물주머니|콧등|코\s?쪽")


def _press_objects(text: str) -> set[str]:
    """누르는 말마다 바로 앞의 목적어 하나 ('눈을 감고 눈물주머니를 압박' → 눈물주머니)."""
    out = set()
    for v in _PRESS_VERB.finditer(text):
        objs = _OBJECT.findall(text[: v.start()])
        if objs:
            out.add("눈구석" if _CORNER.search(objs[-1]) else objs[-1])
    return out


def _tip_targets(text: str) -> set[str]:
    return {name for name, rx in _TIP_TARGETS if rx.search(text)}


# 두는 곳 안내: 보관·보존, '…곳에 두세요', '닿지 않게 두세요'. '앉혀 두세요'·'1분간 눌러 두세요'·'시간을 정해 두세요'처럼
# 앞 동작을 이어 가는 '두다'는 보관이 아니다 (#203 리뷰)
_TIP_KEEP = re.compile(r"보관|보존|(?:에|않게)\s?(?:두|둬|놓)")

# LLM이 한글 낱말 자리에 섞어 쓴 한자('눈头')는 원문에 없는 글자다. 읽는 소리로 바꿔도 뜻이 되지 않아('눈두') 기계로 고칠 수 없으므로
# 아래 새 근거 확인으로 살리지 않고 전과 같은 낱말 대조로만 판단한다. 허가 원문이 함께 적은 한자('어린선(魚鱗癬)')는 원문 글자라 해당 없다
_HAN = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]")


def _foreign_han(text: str, official: str) -> bool:
    return any(ch not in official for ch in _HAN.findall(text))


_ORAL_ROUTES = ("내복", "경구", "ORAL")
_EXTERNAL_ROUTES = ("외용", "EXTERNAL")
_ORAL_FORM = re.compile(r"정|캡슐|시럽|산|과립|현탁|환|츄어블|내용액")
_EYE_WORDS = re.compile(r"점안|안연고")


def _card_route(form: Any, route: Any, name: Any = "") -> str:
    """약 카드의 투여 경로(먹는·눈·귀·코·피부). 모르면 ''이고, 그때는 허가 문장을 경로로 거르지 않는다.

    처방 투여 경로(내복·외용)를 먼저 따른다. 눈·귀·코는 제형 칸과 품목명에서 경로를 분명히 말하는 낱말만 본다:
    귀·코는 `drug_reference.site_of`(점이·이용액, 점비·비강·제형 말 '나잘'), 눈은 '점안'·'안연고'만(site_of의 '안겔'은 티눈약
    '계안겔'도 잡는다). 품목명의 글자 일부('코대원'·'뮤코'의 코, '겔포스'의 겔, '당귀'의 귀, '티눈'의 눈)로 경로를 정하지 않는다
    (#203 리뷰). 연고 제형의 안연고·점안겔은 품목명으로 눈이 된다.
    내복인데 제형·품목명이 바르거나 넣는 약을 말하면 처방 정보가 서로 맞지 않으므로 ''로 둔다."""
    form_text = str(form or "")
    text = f"{form_text} {re.sub(r'[(（].*', '', str(name or ''))}"
    site = site_of(text)
    if site == "눈" and not _EYE_WORDS.search(text):
        site = None
    external_form = route_of_form(form_text) == "외용"
    r = str(route or "").strip()
    if r.upper() in _ORAL_ROUTES or r in _ORAL_ROUTES:
        return "" if site or external_form else "먹는"
    if site == "폐":  # 흡입제는 먹는·바르는 경로 어디에도 맞지 않는다
        return ""
    if site:
        return site
    if r.upper() in _EXTERNAL_ROUTES or r in _EXTERNAL_ROUTES or external_form:
        return "피부"
    # 처방 경로가 비었을 때: 먹는 제형이면 먹는 약, 제형도 모르면('기타') 경로로 거르지 않는다
    return "먹는" if _ORAL_FORM.search(form_text) else ""


def _tip_times(text: str) -> set[str]:
    return {"전" if m.group(1) == "전" else "후" for m in _TIP_TIME.finditer(text)}


# 냉장고에서 꺼내 두었다가 먹이라는 안내(_TAKE_OUT_TIP)의 근거. '냉장 보관한 약은 … 꺼내 두었다가'처럼 보관 낱말이 함께 있어도 보관법이 아니라
# 먹이기 전에 하는 일이다. 근거는 꺼낸 뒤 두라는 말까지 있어야 한다 ('포장에서 꺼내 복용한다'는 아님)
_TAKE_OUT_PROOF = re.compile(
    r"꺼(?:내|낸)[^.]{0,30}(?:실온|상온|방치|미리|\d+\s*(?:분|시간)|(?<![가-힣])(?:두(?=[었어고는])|둔|둬|놓))"
    r"|(?:실온|상온)에\s*(?:\d+\s*(?:분|시간)[^.]{0,6})?(?:두었다가|둔\s*(?:후|뒤|다음)|방치)|실온이\s*되"
)


def _other_kind(s: str, clause: str) -> bool:
    """허가 문장과 안내가 다른 때·다른 종류의 일인가. 조제 때 문장('표선까지 물을 부어 섞은 다음')은 먹일 때 요령의 근거가
    아니다. 보관 문장('손이 닿지 않는 곳에 보관')은 두는 곳 안내의 근거이고, 두는 곳 안내('닿지 않게 두고')는 붙이는 곳·먹이는 곳
    문장('손이 닿지 않는 부위에 붙인다')을 근거로 삼지 않는다 ('…곳에 보관한다'는 '…곳에서 먹여요'의 근거가 아니다)."""
    if _TIP_PREP.search(s) and not _TIP_PREP.search(clause):
        return True
    if _TAKE_OUT_TIP.search(clause):
        return not _TAKE_OUT_PROOF.search(s)
    return bool(_TIP_STORE.search(s)) != bool(_TIP_KEEP.search(clause))


def _permit_tip_support(clause: str, proof: tuple[str, ...], permit: str, card_route: str) -> bool | None:
    """허가 원문 한 문장이 이 요령을 같은 뜻으로 말하는가: 같은 요령 낱말, 같은 긍정·부정(흔들어 ↔ 흔들지 말 것),
    같은 때(사용 전 ↔ 사용 후), 이 약의 경로와 맞는 문장. 참고자료(800자)에 문장이 빠지거나 '투여한다'를 '먹여요'로
    바꿔 써서 낱말 대조(sentence_guard.grounded)가 맞지 않아도 원문 근거가 있으면 남기기 위함이다.
    True: 같은 뜻 문장이 있다 · False: 같은 요령 낱말은 있지만 뜻이 다르다(반대·다른 경로·다른 때·보관) · None: 낱말이 없다."""
    marks = _tip_marks(clause, proof)
    want = any(neg for neg, _t in marks)  # 안내에 부정 마디가 있으면 부정, 없으면 긍정
    want_times = set().union(*(t for neg, t in marks if neg == want))
    times = _tip_times(clause)
    seen = False
    for s in re.split(r"(?<=[다요])\.\s*|\.\s+|\n|\s(?=\d{1,2}\)\s)", permit):  # '…주세요.'·'보관: 실온.'도 문장 끝
        if not _proof_in(s, proof):
            continue
        seen = True
        # 안내에 부정 마디('흔들지 말고', '눕지 않도록')가 있으면 원문에도 부정 마디가, 긍정만 있으면 원문에도 긍정 마디가 있어야 한다
        if want not in (pols := _tip_negations(s, proof)):
            continue
        # 한 문장이 같은 행동을 하라고도 하지 말라고도 하면('사용 전에는 흔들고, 보관 중에는 흔들지 않는다') 때가 맞는
        # 같은 쪽 마디만 근거다: 조건 없는 '흔들지 마세요'·'사용 후 흔들어'는 이 문장의 근거를 얻지 못한다
        if len(pols) == 2 and not any(neg == want and t and want_times & t for neg, t in _tip_marks(s, proof)):
            continue
        if _other_kind(s, clause):
            continue
        routes = {name for name, rx in _TIP_ROUTES if rx.search(s)}
        if "주사" in routes or (routes and card_route and card_route not in routes):
            continue
        if times and _tip_times(s) and not times & _tip_times(s):
            continue
        if _tip_targets(clause) and _tip_targets(s) and not _tip_targets(clause) & _tip_targets(s):
            continue
        if _press_objects(clause) and _press_objects(s) and not _press_objects(clause) & _press_objects(s):
            continue
        return True
    return False if seen else None


def _tip_allowed(forms: frozenset[str], form: Any, route: str) -> bool:
    """근거 없이도 되는 요령인가 (FORM_TIP_EVIDENCE의 제형). 점안액에 허용하던 요령('용기 끝이 닿지 않게')은 같은 경로인
    안연고·점안겔에도 허용한다."""
    return form in forms or (route == "눈" and "점안액" in forms)


def drop_unsupported_form_tips(
    guide: dict[str, Any], medications: list[dict[str, Any]], references: dict[int, str]
) -> dict[str, Any]:
    """how_to_give에서 reference·usage에 근거가 없는 제형 요령을 절 단위로 뺀다. 문장이 하나도 안 남으면 그대로 둔다."""
    from app.services.guide.taboo_notice import permit_sections

    by_id = {m["medication_id"]: m for m in medications}
    usage = {mid: " ".join(str(m.get(k) or "") for k in ("usage", "pharmacy_caution")) for mid, m in by_id.items()}
    for card in guide.get("medications", []):
        mid = card.get("medication_id")
        evidence = f"{references.get(mid, '')} {usage.get(mid, '')}"
        # 참고자료는 허가 원문을 줄인 글이라, 줄이면서 빠진 안내는 원문에서 한 번 더 찾는다
        sections = permit_sections(by_id.get(mid, {}))
        permit = " ".join(v for k, v in sections.items() if k != "_seq" and v)
        # 같은 뜻 요령 문장은 이상반응 칸에서 찾지 않는다: 이상반응 목록은 먹이는 방법을 말하지 않고, 병 이름 속 낱말
        # ('독성 표피 괴사 용해'의 '용해', '시야의 흔들림')이 '물에 녹여'·'흔들어'의 근거로 잡힌다. 이 칸에 잘못 들어간
        # 보관 문장('보관 및 취급상의 주의사항 1) 소아의 손이 닿지 않는 곳에 보관한다')은 쓴다. 낱말 대조(grounded)는 전처럼 원문 전체
        side = re.split(r"(?<=[다요])\.\s*|\.\s+|\n", str(sections.get("side_effects") or ""))
        tip_permit = " ".join(
            [v for k, v in sections.items() if k not in ("_seq", "side_effects") and v]
            + [s.strip() + "." for s in side if _TIP_STORE.search(s)]
        )
        official = f"{evidence} {permit}"
        form = card.get("dosage_form")
        route = _card_route(form, by_id.get(mid, {}).get("route"), by_id.get(mid, {}).get("name"))

        def unsupported(
            s: str,
            evidence: str = evidence,
            permit: str = permit,
            tip_permit: str = tip_permit,
            official: str = official,
            form: Any = form,
            route: str = route,
        ) -> bool:
            if _foreign_han(s, official):  # 원문에 없는 한자가 든 문장: 새 근거 확인 전 규칙 그대로
                return any(
                    _says_tip(words, s) and not any(e in evidence for e in proof) and form not in forms
                    for words, proof, forms in FORM_TIP_EVIDENCE
                ) and not sg.grounded(s, permit)
            # 참고자료·약국 안내·허가 원문 어디든 같은 뜻 문장이 있으면 근거가 있다. 같은 요령 낱말이 반대 뜻
            # ('흔들지 않는다')이나 다른 경로·때·보관 문장에만 있으면 낱말 대조(grounded)로 살리지 않는다
            verdicts = [
                (_permit_tip_support(s, proof, evidence, route), _permit_tip_support(s, proof, tip_permit, route))
                for words, proof, forms in FORM_TIP_EVIDENCE
                if _says_tip(words, s) and not _tip_allowed(forms, form, route)
            ]
            if all(True in v for v in verdicts):
                return False
            return any(False in v and True not in v for v in verdicts) or not sg.grounded(s, permit)

        # 근거 없는 요령이 든 절만 뺀다. 같은 문장에 이어 쓴 공식 안내('물을 충분히 마시고')는 남긴다 (sentence_guard)
        # unsupported와 같은 기준: 참고자료·약국 안내(evidence)나 허가 원문에 같은 뜻 문장이 있거나, 근거 없이도 되는 요령이다 (#203 리뷰)
        def backed(
            p: str,
            evidence: str = evidence,
            tip_permit: str = tip_permit,
            official: str = official,
            form: Any = form,
            route: str = route,
        ) -> bool:
            hits = [(proof, forms) for words, proof, forms in FORM_TIP_EVIDENCE if _says_tip(words, p)]
            return (
                bool(hits)
                and not _foreign_han(p, official)
                and all(
                    _tip_allowed(forms, form, route)
                    or _permit_tip_support(p, proof, evidence, route) is True
                    or _permit_tip_support(p, proof, tip_permit, route) is True
                    for proof, forms in hits
                )
            )

        def keep(s: str, unsupported: Any = unsupported, official: str = official, backed: Any = backed) -> str:
            x = sg.keep_clauses(s, unsupported, official, backed)
            if not x or x == s or _TIP_ANCHOR.search(x):
                return x
            # 빠진 절의 '먹은 뒤'가 남은 절보다 앞에 있으면 남은 절도 그때의 일이었다: 때를 잃은 절은 남기지 않는다
            head = x.split(",")[0][:6]
            at = s.find(head) if head else -1
            return "" if any(m.start() < at for m in _TIP_ANCHOR.finditer(s)) else x

        kept = [x for s in card.get("how_to_give") or [] if (x := keep(s))]
        if kept:
            card["how_to_give"] = kept
    return guide


# 참고자료(약봉투 약국 안내·검수 문서·검수 전 요약)가 보관법을 적는 표기. 다른 제품 문서는 이 칸을 빼고 만든다 (A1)
REFERENCE_STORAGE_LABEL = "보관:"
# 이 약의 보관법을 알 수 없을 때 카드에 넣는 안내. 어떤 보관법도 짐작하지 않는다 (참고자료 글자를 옮겨 쓰지 않는다).
NO_STORAGE_INFO_TEXT = "약 포장이나 설명서에 적힌 방법대로 보관해 주세요."


def drop_unsupported_storage(
    guide: dict[str, Any], medications: list[dict[str, Any]], references: dict[int, str]
) -> dict[str, Any]:
    """카드 보관법을 근거가 있는 것만 남기고, 없거나 비면 NO_STORAGE_INFO_TEXT로 채운다.

    - 인쇄된 보관(약봉투 약국 보관, 없으면 용법에 인쇄된 보관)이 있으면 카드는 그 값이다 (generator가 넣는다).
    - 인쇄된 보관도, 참고자료의 '보관:'도 없으면 LLM이 쓴 보관법을 버린다 (다른 제품 보관법이 나가지 않게).
      프롬프트도 '없으면 null'이라고 하지만 LLM이 지어낼 수 있어 코드로 한 번 더 막는다.
    - 그 결과 비어 있으면(근거 없음, LLM이 비웠거나 실패) 안내 문구를 넣는다. 화면은 storage가 없으면 '보관' 줄을 숨긴다.
    """
    bag_storage = {m["medication_id"]: m.get("storage") for m in medications}
    for card in guide.get("medications", []):
        mid = card.get("medication_id")
        if not bag_storage.get(mid) and REFERENCE_STORAGE_LABEL not in references.get(mid, ""):
            card["storage"] = None
        if not card.get("storage"):
            card["storage"] = NO_STORAGE_INFO_TEXT
    return guide


# 보관 온도를 말하는 글자 ('1~25℃에 보관해요'처럼 낱말 없이 온도만 쓴 문장도 잡는다)
_STORAGE_TEMPERATURE = re.compile(r"냉\s*장|실\s*온|상\s*온|냉\s*동|서\s*늘|℃")


def _storage_sentence_unlike(sentence: str, printed_words: set[str]) -> bool:
    """보관 온도를 말하는 보관 문장인데 인쇄된 보관과 같은 낱말이 하나도 없거나, 인쇄된 '냉장'을 반대로 말하면 True."""
    said = guide_sentence_storage_words(sentence)
    if "냉장 금지" in said and "냉장" in printed_words:
        return True
    return "보관" in sentence and bool(_STORAGE_TEMPERATURE.search(sentence)) and not (said & printed_words)


def _drop_sentences(cells: list[str], bad: Callable[[str], bool]) -> list[str]:
    """칸마다 bad인 문장만 빼고, 같은 칸에 이어 쓴 다른 안내는 글자 그대로 남긴다. 다 빠진 칸은 없앤다."""
    out = []
    for cell in cells:
        sents = tn.sentences(cell)
        kept = [s for s in sents if not bad(s)]
        if kept:
            out.append(cell if len(kept) == len(sents) else " ".join(kept))
    return out


def drop_storage_sentences_unlike_usage(guide: dict[str, Any], medications: list[dict[str, Any]]) -> dict[str, Any]:
    """카드 보관이 용법에 인쇄된 보관에서 온 약(normalize_medication의 storage_from_usage)만:
    먹이는 법·주의에서 인쇄된 보관과 같은 낱말이 없는 보관 온도 문장(LLM이 문서의 '1~25℃에 보관해요'를 옮긴 것 등)을 뺀다.

    카드 보관은 '냉장보관'인데 주의는 '1~25℃'처럼 한 카드 안에서 말이 달라지지 않게 한다. 어느 쪽이 맞는지는 판단하지 않는다.
    먹이는 법이 하나도 안 남으면 그대로 둔다. 약봉투 약국 보관을 쓴 카드는 건드리지 않는다.
    """
    printed = {
        m["medication_id"]: guide_sentence_storage_words(m["storage"])
        for m in medications
        if m.get("storage_from_usage")
    }
    for card in guide.get("medications", []):
        words = printed.get(card.get("medication_id"))
        if words is None:
            continue
        unlike = partial(_storage_sentence_unlike, printed_words=words)
        keep = _drop_sentences(card.get("how_to_give") or [], unlike)
        if keep:
            card["how_to_give"] = keep
        card["cautions"] = _drop_sentences(card.get("cautions") or [], unlike)
    return guide


# 외용 약(바르는·넣는 약) 문장에 LLM이 쓴 '먹이다' → '쓰다'. 긴 것부터 바꾼다.
EXTERNAL_VERB_FIXES = [
    ("먹이기를 멈추", "쓰기를 멈추"),
    ("먹이기를 중단", "쓰기를 중단"),
    ("먹이거나 바르지", "쓰지"),
    ("먹이거나 넣지", "쓰지"),
    ("먹이기 전에", "쓰기 전에"),
    ("복용하기 전에", "사용하기 전에"),  # 코드가 붙이는 약사 확인·DUR 문구 (UNREVIEWED_REASON, DUR_AGE_*)
    ("먹이지 말고", "쓰지 말고"),
    ("먹이지 않아요", "쓰지 않아요"),
    ("먹이지 않는 약", "쓰지 않는 약"),  # 허가 나이 금기 이유(LABEL_AGE_REASON)를 줄였다 되살린 긴 문장 (#189 리뷰)
    ("먹이지 마세요", "쓰지 마세요"),
    ("먹여 주세요", "써 주세요"),
    ("먹여요", "써요"),
]
# 귀약(점이액)을 안약 낱말로 부른 것
EAR_WORD_FIXES = [("귀 점안약", "귀약"), ("귀점안약", "귀약"), ("점안약", "귀약"), ("점안액", "귀약"), ("안약", "귀약")]
_CARD_TEXT_FIELDS = ("purpose", "how_to_give", "cautions", "common_side_effects", "storage")


def _replace_all(text: str, fixes: list[tuple[str, str]]) -> str:
    for old, new in fixes:
        text = text.replace(old, new)
    return text


# LLM 입력 칸 이름(generator.context_field_names: build_context가 보내는 JSON 키) → 우리말. 찾는 칸 이름은 실제 입력에서 뽑고,
# 이 표는 우리말 이름만 정한다. 표에 없는 칸 이름이 나오면 말을 지어내지 않는다('_'가 든 이름이면 약사 확인을 켠다).
# 5차 세트 bag5_11 먹이는 법에 'usage에 적힌 복용 시간표대로'가 그대로 나왔다.
INTERNAL_FIELD_WORDS: dict[str, str] = {
    "usage": "용법",
    "reference": "참고 자료",
    "as_needed": "필요시",
    "daily_count": "하루 횟수",
    "max_daily_count": "하루 최대 횟수",
    "min_interval_hours": "복용 간격",
    "total_days": "복용 일수",
    "dosage_form": "제형",
    "route": "사용 경로",
}
# LLM 답의 카드 칸 이름 ('보관은 storage 칸을 확인해요'). 주의 칸에서는 drop_storage_from_cautions가 문장을 먼저 뺀다
CARD_FIELD_WORDS: dict[str, str] = {
    "purpose": "약의 목적",
    "how_to_give": "먹이는 방법",
    "cautions": "주의",
    "common_side_effects": "흔한 부작용",
    "storage": "보관",
}
INTERNAL_FIELD_NAMES = context_field_names()
UNKNOWN_FIELD_NAME_REASON = "안내 문장에 내부 칸 이름이 섞여 나왔어요. 약사에게 한 번 더 확인해 주세요."  # 80자 이내
# 바꾼 말의 받침에 맞춰 바로 뒤 조사를 고친다 ('usage를' → '용법을'). (받침 있을 때, 없을 때)
_PARTICLE_PAIRS = (("으로", "로"), ("을", "를"), ("이", "가"), ("은", "는"), ("과", "와"))
_PARTICLE_FOR = {p: pair for pair in _PARTICLE_PAIRS for p in pair}


def field_name_pattern(names: Iterable[str], tail: str = "") -> re.Pattern[str]:
    """칸 이름을 찾는 정규식. 앞뒤가 영문자·'_'가 아닌 곳만 (routes·콘서타OROS는 그대로), 대소문자는 가리지 않는다.
    긴 이름부터 (max_daily_count가 daily_count로 먼저 잡히지 않게). tail은 이름 뒤에 이어 볼 패턴."""
    alternatives = "|".join(sorted(map(re.escape, names), key=len, reverse=True))
    return re.compile(rf"(?<![A-Za-z_])({alternatives})(?![A-Za-z_]){tail}", re.IGNORECASE)


# 조사는 뒤에 한글이 더 붙지 않을 때만 조사로 본다 ('usage이에요'의 '이'는 건드리지 않는다).
_INTERNAL_FIELD = field_name_pattern(
    INTERNAL_FIELD_NAMES | set(CARD_FIELD_WORDS),
    r"(?:(" + "|".join(p for pair in _PARTICLE_PAIRS for p in pair) + r")(?![가-힣]))?",
)


def _has_final_consonant(word: str) -> bool:
    last = word[-1]
    return "가" <= last <= "힣" and (ord(last) - ord("가")) % 28 != 0


def _korean_field_name(found: re.Match[str], unknown: set[str]) -> str:
    """찾은 칸 이름 → 우리말(+ 받침에 맞춘 조사). 표에 없는 이름은 그대로 두고 unknown에 넣는다."""
    name = found.group(1).lower()
    word = INTERNAL_FIELD_WORDS.get(name) or CARD_FIELD_WORDS.get(name)
    if word is None:
        unknown.add(found.group(1))
        return found.group(0)
    particle = found.group(2)
    if particle:
        with_final, without_final = _PARTICLE_FOR[particle]
        particle = with_final if _has_final_consonant(word) else without_final
    return word + (particle or "")


def _replace_field_names(text: Any, unknown: set[str]) -> Any:
    """글 하나의 칸 이름을 우리말로 바꾼다. 우리말 표에 없는 칸 이름은 그대로 두고 unknown에 모은다."""
    if not isinstance(text, str):
        return text
    return _INTERNAL_FIELD.sub(lambda found: _korean_field_name(found, unknown), text)


def _fix_card_field_names(card: dict[str, Any]) -> set[str]:
    """카드 문장·약사 확인 이유의 칸 이름을 바꾸고, 우리말 표에 없어 그대로 둔 칸 이름을 돌려준다."""
    unknown: set[str] = set()
    for key in _CARD_TEXT_FIELDS:
        value = card.get(key)
        if isinstance(value, list):
            card[key] = [_replace_field_names(v, unknown) for v in value]
        elif isinstance(value, str):
            card[key] = _replace_field_names(value, unknown)
    check = card.get("pharmacist_check")
    if isinstance(check, dict) and isinstance(check.get("reason"), str):
        check["reason"] = _replace_field_names(check["reason"], unknown)
    return unknown


def fix_internal_field_names(guide: dict[str, Any]) -> dict[str, Any]:
    """카드 문장·약사 확인 이유·요약에 나온 LLM 입력 칸 이름을 우리말로 바꾼다. 문장은 빼지 않는다
    (빼면 먹이는 법이 빌 수 있다). 프롬프트에서 막는 것은 프롬프트 담당 몫이고, 여기서는 나온 것만 고친다.

    INTERNAL_FIELD_WORDS에 없는 칸 이름은 그대로 두고 기록을 남긴다. 그중 '_'가 든 이름(weight_kg 등)은 칸 이름이
    분명하니 그 카드의 약사 확인도 켠다. 낱말 하나짜리(dose·text·child 등)는 보통 영어와 가릴 수 없어 기록만 남긴다.
    요약에 나오면 카드가 없어 기록만 남긴다.
    """
    for card in guide.get("medications", []):
        unknown = _fix_card_field_names(card)
        if not unknown:
            continue
        logger.warning(
            "가이드 카드에 표에 없는 입력 칸 이름: %s (medication_id=%s)", sorted(unknown), card.get("medication_id")
        )
        if not any("_" in name for name in unknown):
            continue  # text·child·age 같은 낱말 하나짜리 키는 보통 영어와 가릴 수 없어 기록만 ('Child-Pugh')
        check = card.get("pharmacist_check") or {}
        others = _reason_parts(check.get("reason")) if check.get("needed") else []
        card["pharmacist_check"] = {"needed": True, "reason": _merge_reasons([*others, UNKNOWN_FIELD_NAME_REASON])}
    summary_unknown: set[str] = set()
    if "summary" in guide:
        guide["summary"] = _replace_field_names(guide["summary"], summary_unknown)
    if summary_unknown:
        logger.warning("가이드 요약에 표에 없는 입력 칸 이름: %s", sorted(summary_unknown))
    return guide


def fix_external_wording(guide: dict[str, Any]) -> dict[str, Any]:
    """외용 약 카드(약사 확인 이유 포함)의 '먹이다'를 '쓰다'로, 귀약 카드의 '점안약'을 '귀약'으로 바꾼다. 귀약이 있으면 요약도."""
    has_ear = False
    for card in guide.get("medications", []):
        fixes: list[tuple[str, str]] = []
        if card.get("route") == "외용":
            fixes += EXTERNAL_VERB_FIXES
        if card.get("dosage_form") == "점이액":
            fixes += EAR_WORD_FIXES
            has_ear = True
        if not fixes:
            continue
        for key in _CARD_TEXT_FIELDS:
            value = card.get(key)
            if isinstance(value, str):
                card[key] = _replace_all(value, fixes)
            elif isinstance(value, list):
                card[key] = [_replace_all(v, fixes) if isinstance(v, str) else v for v in value]
        check = card.get("pharmacist_check")
        if isinstance(check, dict) and isinstance(check.get("reason"), str):
            check["reason"] = _replace_all(check["reason"], fixes)
    if has_ear and isinstance(guide.get("summary"), str):
        guide["summary"] = _replace_all(guide["summary"], EAR_WORD_FIXES[:3])
    return guide


# '만 2세 미만', '생후 3개월 미만', '1세 미만' 같은 나이 조건. 아이가 이미 그 나이를 넘었으면 그 문장은 이 아이와 상관없다.
_AGE_UNDER = re.compile(r"(?:생후\s*|만\s*)?(\d+)\s*(개월|세|살)\s*미만")
_AGE_OVER = re.compile(r"(?:생후\s*|만\s*)?(\d+)\s*(개월|세|살)\s*이상")
_AGE_AT_MOST = re.compile(r"(?:생후\s*|만\s*)?(\d+)\s*(개월|세|살)\s*이하")  # '1세 이하 영아' = 만 1세까지
_AGE_COMPARE = re.compile(r"이 아이는[^.]*(?:이상|미만|넘)")  # '이 아이는 만 2세 이상이에요' 같은 비교 문장
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+")


def _age_limit_months(num: str, unit: str) -> int:
    return int(num) * (1 if unit == "개월" else 12)


def _applies(sentence: str, age_months: int) -> bool:
    """문장의 나이 조건('N세 미만', 'N세 이상')이 모두 이 아이에게 맞으면 True. 조건이 없으면 True.

    '1세 이상 6세 미만'처럼 범위로 쓴 문장은 두 조건을 다 봐야 해서 '모두'로 본다.
    """
    if _AGE_COMPARE.search(sentence):
        return False
    under = [age_months < _age_limit_months(n, u) for n, u in _AGE_UNDER.findall(sentence)]
    over = [age_months >= _age_limit_months(n, u) for n, u in _AGE_OVER.findall(sentence)]
    at_most = [
        age_months < _age_limit_months(n, u) + (1 if u == "개월" else 12) for n, u in _AGE_AT_MOST.findall(sentence)
    ]
    return all(under + over + at_most)


def _all_applicable(text: str, age_months: int) -> bool:
    return all(_applies(s, age_months) for s in _SENTENCE_END.split(text.strip()) if s)


REASON_MAX = 80  # guide_content.schema.json의 pharmacist_check.reason maxLength
REASON_SEP = "; "  # generator.assemble()이 코드 규칙 이유(알레르기 등)와 LLM 이유를 이을 때 쓰는 구분자


def _reason_parts(reason: str | None) -> list[str]:
    """약사 확인 이유 → 이유 하나씩. assemble()이 '알레르기 이유; LLM 이유'처럼 이어 붙인 것을 나눈다."""
    return [p.strip() for p in (reason or "").split(REASON_SEP) if p.strip()]


# 코드 규칙 이유의 머리말: '이부프로펜 알레르기: …' (generator.allergy_flags가 '{머리말}: {이유}'로 만든다)
_REASON_HEAD = re.compile(r"([^:;]{1,30}):\s+(.+)")


def _shorter_forms(reason: str) -> list[str]:
    """이유 하나 → 자리가 모자랄 때 차례로 넣어 볼 모양. 머리말이 있는 이유('○○ 알레르기: 문장. 문장.')는
    머리말 + 첫 문장 → 머리말만으로 줄인다. 머리말이 없는 이유는 줄이지 않는다.

    DUR·공식 정보 없음 짧은 문구(약 22자) 뒤에 긴 알레르기 이유가 통째로 빠지던 문제 (PR #88과 합쳐 본 2026-12-03 점검):
    '식약처 DUR 12세 미만 연령 금기예요; 과당불내성: 식약처 허가정보 첨가제에 D-소르비톨액이 있어요.'처럼 줄여서 남긴다.
    """
    if reason == AS_NEEDED_LIMIT_REASON:
        return [reason, AS_NEEDED_LIMIT_REASON_SHORT]
    # 머리말 없는 고정 코드 이유도 짧은 모양을 둔다: 참고자료 없음 + 계열 알레르기 둘 + 필요할 때 먹는 약이 겹치면
    # '세팔로스포린, 베타락탐 알레르기'처럼 상태(금기)가 빠졌다 (S11 후속 남은 문제)
    if reason == CODE_NAME_MISMATCH_REASON:  # 다른 이유와 겹쳐도 불일치 안내가 먼저 빠지지 않게
        return [reason, CODE_NAME_MISMATCH_REASON_SHORT]
    if reason in (NO_OFFICIAL_REFERENCE_REASON, NO_OFFICIAL_REFERENCE_REASON_SHORT):
        return list(dict.fromkeys([reason, NO_OFFICIAL_REFERENCE_REASON_SHORT, NO_OFFICIAL_REFERENCE_REASON_TINY]))
    m = _REASON_HEAD.fullmatch(reason)
    if not m:
        return [reason]
    head, body = m.group(1).strip(), m.group(2).strip()
    first = _SENTENCE_END.split(body, maxsplit=1)[0]
    # 머리말만('계란') 남기기 전에 뜻이 남는 짧은 모양을 넣어 본다 ('계란: 첨가제 확인 필요'). 보호자가 이름만 보고는
    # 무엇을 확인해야 하는지 알 수 없었다 (#152 남은 문제 3: 참고자료 없음 + 알레르기 둘 이상)
    short = next((f"{head}: {s}" for b, s in _REASON_SHORT_BODY if body.startswith(b)), None)
    return list(dict.fromkeys([reason, f"{head}: {first}", *([short] if short else []), head]))


# 코드 이유 본문 → 80자가 모자랄 때 쓰는 짧은 본문 (뜻은 같고 문구만 줄임: 금기는 금기로, 확인 못 함은 확인 필요로)
_REASON_SHORT_BODY = (
    ("앱이 이 약의 첨가제를 확인하지 못했어요", "첨가제 확인 필요"),
    ("허가 문장을 확인하지 못했어요", "허가 문장 확인 필요"),
    ("성분 정보에 금기로 적혀 있어요", "금기"),
    ("식약처 허가정보에 금기·주의로 적혀 있어요", "허가정보상 금기·주의"),
    ("식약처 허가정보에 주의로 적혀 있어요", "허가정보상 주의"),
    ("같은 성분이 들어 있는 약이에요", "같은 성분"),
    ("성분 정보에 주의 문장이 있어요", "주의 문장 확인"),
)


def _merge_reasons(parts: list[str]) -> str:
    """단계마다 이유를 잇기만 한다(같은 이유는 한 번). 80자는 generate_guide 끝(finalize_pharmacist_reasons)에서
    한 번만 맞춘다: 앞 단계에서 줄인 모양('계란')은 금기가 확인된 것인지 확인이 필요한 것인지 알 수 없었다 (S11 후속 3차)."""
    return REASON_SEP.join(dict.fromkeys(p for p in parts if p))


def finalize_pharmacist_reasons(guide: dict[str, Any]) -> dict[str, Any]:
    """약사 확인 이유를 화면 한 줄(80자)로: 이유가 둘 이상이면 상태별 묶음('관련 금기·주의 정보: … / 확인 필요: …'), 하나면 예전 문장."""
    from app.services.guide import pharmacist_reasons

    return pharmacist_reasons.finalize_guide(guide, _reason_parts, _join_reasons, _long_reason)


def _long_reason(part: str) -> str:
    """다른 이유와 이을 때 쓰는 짧은 코드 문구 → 혼자 남을 때 보여 줄 원래 문장."""
    longs = {
        NO_OFFICIAL_REFERENCE_REASON_SHORT: NO_OFFICIAL_REFERENCE_REASON,
        NO_OFFICIAL_REFERENCE_REASON_TINY: NO_OFFICIAL_REFERENCE_REASON,
        AS_NEEDED_LIMIT_REASON_SHORT: AS_NEEDED_LIMIT_REASON,
    }
    if part in longs:
        return longs[part]
    if m := re.fullmatch(r"식약처 DUR (\S+) 미만 연령 금기예요", part):
        return DUR_AGE_REASON.format(limit=m.group(1))
    if m := re.fullmatch(r"허가사항상 (\S+) (미만|이하) 금기예요", part):
        return LABEL_AGE_REASON.format(limit=m.group(1), op=m.group(2))
    if part == UNREVIEWED_REASON_SHORT:  # LLM 이유 없이 혼자 남으면 원래 문장
        from app.services.guide.unreviewed_drug_reference import UNREVIEWED_REASON

        return UNREVIEWED_REASON
    return part


def _join_reasons(parts: list[str]) -> str:
    """이유들을 앞에서부터 80자 안에 들어가는 만큼 잇는다. 같은 이유는 한 번만. 첫 이유는 길어도 둔다.

    뒤 이유가 그대로 들어가지 않으면 _shorter_forms로 줄여서 넣어 본다 (알레르기 같은 코드 규칙 이유가 빠지지 않게).
    """
    out: list[str] = []
    for p in dict.fromkeys(parts):
        if not out:
            out.append(p)
            continue
        fit = next((f for f in _shorter_forms(p) if len(REASON_SEP.join([*out, f])) <= REASON_MAX), None)
        if fit and fit not in out:
            out.append(fit)
    greedy = REASON_SEP.join(out)
    # 앞 이유를 통째로 두느라 뒤 코드 이유(알레르기 '확인 못 함'·간격·최대 횟수)가 빠지거나 머리말만('세팔로스포린') 남으면,
    # 줄일 수 있는 이유를 긴 것부터 한 단계씩 줄여 모두 넣어 본다 (PR #152 추가 리뷰 1번 뒤 점검: 알레르기 둘 + 필요할 때 먹는 약)
    uniq = list(dict.fromkeys(parts))
    if len(out) < len(uniq) or _bare_heads(out, uniq):
        every = _fit_every(uniq)
        if every is not None and _score(_reason_parts(every), uniq) > _score(out, uniq):
            return every
    return greedy


def _bare_heads(out: list[str], parts: list[str]) -> int:
    """'머리말: …' 이유가 머리말만 남은 개수."""
    heads = {m.group(1).strip() for p in parts if (m := _REASON_HEAD.fullmatch(p))}
    return sum(o in heads for o in out)


def _score(out: list[str], parts: list[str]) -> tuple[int, int, int]:
    """(빠진 코드 이유가 적을수록, 머리말만 남은 이유가 적을수록, 남은 이유가 많을수록) 좋다."""
    code_missing = sum(1 for p in parts if _is_code_reason(p) and not any(o in _shorter_forms(p) for o in out))
    return (-code_missing, -_bare_heads(out, parts), len(out))


def _fit_every(parts: list[str]) -> str | None:
    """코드 이유(줄일 수 있는 이유: '머리말: …', 간격·최대 횟수)를 빼지 않고 80자 안에 넣는다. 안 되면 None.

    ① 줄일 수 있는 이유를 긴 것부터 '머리말: 첫 문장'까지 줄인다. ② 그래도 넘치면 줄일 수 없는 이유(LLM 이유 등)를
    뒤에서부터 뺀다(첫 이유는 둔다). ③ 그래도 넘치면 머리말만('계란')까지 줄인다.
    """
    parts = list(parts)
    for bare_ok in (False, True):  # False: '머리말: 첫 문장'까지, True: 머리말만까지
        cur = parts
        while True:
            out = _shrink(cur, bare_ok)
            if out is not None:
                return out
            drop = next((k for k in range(len(cur) - 1, 0, -1) if not _is_code_reason(cur[k])), None)
            if drop is None:
                break
            cur = cur[:drop] + cur[drop + 1 :]
    return None


# 코드가 붙이는 이유의 시작 (간격·최대 횟수, 공식 정보 없음, 허가·DUR 연령 금기)
_CODE_REASON_START = re.compile(
    r"(?:필요할 때 먹이는 간격|먹이는 간격·하루 최대 횟수|(?:이 약의 )?공식 정보\(연령 금기 등\)|허가사항상 \S+ (?:미만|이하)|식약처 DUR"
    r"|(?:처방전의 )?약 이름과 보험코드가 서로 다른)"
)


def _is_code_reason(part: str) -> bool:
    """코드 이유인지 (아니면 LLM 이유로 보고, 80자가 넘칠 때 먼저 뺀다).
    '머리말: …'(알레르기·질환 규칙), 위 고정 문구, 머리말만 남은 모양('계란', '세팔로스포린, 베타락탐': 문장 끝 없음)."""
    if _REASON_HEAD.fullmatch(part) or _CODE_REASON_START.match(part):
        return True
    return len(part) <= 30 and not re.search(r"[요다]\.?$", part)


def _shrink(parts: list[str], bare_ok: bool) -> str | None:
    """가장 긴 이유부터 _shorter_forms의 다음 모양으로 줄여 80자 안에 넣는다 (bare_ok=False면 머리말만 남기지 않음)."""
    forms = [[f for f in _shorter_forms(p) if bare_ok or f == p or ":" in f or ":" not in p] for p in parts]
    idx = [0] * len(parts)
    while True:
        cur = [f[i] for f, i in zip(forms, idx, strict=True)]
        if len(REASON_SEP.join(cur)) <= REASON_MAX:
            return REASON_SEP.join(dict.fromkeys(cur))
        can = [k for k in range(len(parts)) if idx[k] + 1 < len(forms[k])]
        if not can:
            return None
        idx[max(can, key=lambda k: len(cur[k]))] += 1


def drop_inapplicable_age_conditions(guide: dict[str, Any], age_months: int) -> dict[str, Any]:
    """주의·약사 확인 이유에서 이 아이 나이에 맞지 않는 나이 조건('1세 미만 영아는…', '10세 이상은…' — 2살 아이)을 뺀다.

    프롬프트로 막아도 LLM이 reference의 나이 조건을 그대로 옮겨서 코드로 거른다. 해당하는 조건은 그대로 둔다.
    주의는 그 문장과 거기에 기대는 문장('아이 나이가 이 기준에 해당하는지…')을 함께 빼고, 같은 항목에 함께 쓴
    혼자서도 뜻이 통하는 안전 문장('눈 충혈이 계속되면 멈추고 상의')은 남긴다 (sentence_guard.keep_safety).
    약사 확인 이유도 같은 이유로, 이유(REASON_SEP로 나눈 하나) 안에 맞지 않는 문장이 있으면 그 이유를 통째로 뺀다.
    다른 이유(알레르기 규칙 등)는 남기고, 남는 이유가 없으면 약사 확인을 끈다
    (전에는 '복용 방법을 약사에게 한 번 확인해 주세요'를 대신 넣어 이유 없는 확인이 남았다).
    """
    for card in guide.get("medications", []):
        card["cautions"] = sg.keep_safety_all(card.get("cautions") or [], lambda s: not _all_applicable(s, age_months))
        _filter_reasons(card, lambda p: _all_applicable(p, age_months))
    return guide


def _filter_reasons(card: dict[str, Any], keep: Callable[[str], bool]) -> None:
    """약사 확인 이유 중 keep에 맞는 것만 남긴다. 하나라도 빠졌고 남는 게 없으면 약사 확인을 끈다."""
    check = card.get("pharmacist_check") or {}
    if not (check.get("needed") and check.get("reason")):
        return
    parts = _reason_parts(check["reason"])
    kept = [p for p in parts if keep(p)]
    if len(kept) == len(parts):
        return
    card["pharmacist_check"] = (
        {"needed": True, "reason": _merge_reasons(kept)} if kept else {"needed": False, "reason": None}
    )


# 일반의약품 허가 문구의 '의사 지시 없이는 먹이지 않는다', '의사·약사와 상의'. 처방받은 약은 이미 의사 지시가 있어 충족된다.
# '의사 지시가 있어야 하는 약'도 같은 조건이다 (평가 v2 rx090 약사 확인 이유에 남음)
# '의사의 지시와 감독을 받지 않고'·'의사의 감독 없이'도 같은 조건이다 (2026-12-16, 6차 train 18번 카네스텐크림 원문)
_PRESCRIBED_OK = re.compile(
    r"의사(?:의)?\s*(?:지시|감독)(?:\s*(?:와|과|및|·|,)\s*(?:지시|감독))?\s*(?:을|를)?\s*(?:받지\s*않고|없이|가\s*있어야|가\s*필요)"
    r"|의사\s*[·,]?\s*약사(?:와|에게)?\s*상의|의사와\s*상의"
)
# 한 문장 안의 절 나누기: 쉼표, 그리고 '먹이지 않고'·'쓰지 않고'처럼 금지로 끝나는 절 뒤 ('받지 않고'는 조건이라 나누지 않는다)
_TABOO_CLAUSE_END = re.compile(r"((?:먹이|먹|쓰|바르|투여하|복용하|사용하)지\s*않고),?\s+|,\s*")
_TABOO_VERB = re.compile(r"(?:먹이|먹|쓰|바르|투여하|복용하|사용하)지\s*(?:않|말|마)|금기")


def _age_clauses(sentence: str) -> list[str]:
    """문장 → 절. '1세 미만은 먹이지 않고, 2세 미만은 의사 지시 없이 …' → 두 절."""
    marked = _TABOO_CLAUSE_END.sub(lambda m: (m.group(1) or "") + "\x00", sentence)
    return [c.strip() for c in marked.split("\x00") if c.strip()]


def _is_absolute_age_taboo(clause: str) -> bool:
    """조건 없이 나이로 막는 절 ('1세 미만은 먹이지 않고'). 일반약 조건이 붙은 절이나 나이만 늘어놓은 절은 아니다."""
    has_age = _AGE_UNDER.search(clause) or _AGE_AT_MOST.search(clause)
    return bool(has_age and _TABOO_VERB.search(clause) and not _PRESCRIBED_OK.search(clause))


def _otc_age_condition(text: str) -> bool:
    """나이 조건과 '의사 지시 없이/의사·약사와 상의'가 한 문장에 함께 있으면 True (일반 판매용 조건).

    같은 문장에 조건 없는 나이 금기 절도 있으면 False: 문장째 빼면 그 금기까지 사라진다 (2026-12-16).
    """
    return any(
        _PRESCRIBED_OK.search(s)
        and (_AGE_UNDER.search(s) or _AGE_OVER.search(s) or _AGE_AT_MOST.search(s))
        and not any(_is_absolute_age_taboo(c) for c in _age_clauses(s))
        for s in _SENTENCE_END.split(text.strip())
        if s
    )


def drop_prescribed_conditions(guide: dict[str, Any]) -> dict[str, Any]:
    """처방 약 카드에서 '만 2세 미만은 의사 지시 없이는 먹이지 않아요' 같은 일반 판매용 나이 조건을 뺀다.

    이 앱의 약은 모두 처방받은 약이라 그 조건은 이미 충족됐다. 경고·약사 확인으로 두면 처방을 의심하게 만든다.
    나이 조건이 없는 '다른 약을 먹고 있으면 의사·약사와 상의' 같은 문장은 남긴다. DUR 연령 금기는 이 뒤에 따로 붙는다.
    """
    for card in guide.get("medications", []):
        card["cautions"] = sg.keep_safety_all(card.get("cautions") or [], _otc_age_condition)
        _filter_reasons(card, lambda p: not _otc_age_condition(p))
    return guide


# 주의 칸의 보관 온도 문장과, 프롬프트 칸 이름이 새어 나온 문장 ('보관 이야기는 storage에 있어요')
# '어린이 손이 닿지 않는 곳에 보관해요' 같은 온도와 상관없는 안전 문장은 남긴다
_CAUTION_STORAGE_TEMPERATURE = re.compile(r"℃|냉\s*장|냉\s*동|실\s*온|상\s*온|서\s*늘")
# 카드 칸 이름(LLM 답의 칸)만 본다. 입력 칸 이름(reference 등)은 fix_internal_field_names가 우리말로 바꾸므로 여기서 빼지 않는다.
_LEAKED_FIELD_NAME = field_name_pattern(set(_CARD_TEXT_FIELDS) - INTERNAL_FIELD_NAMES)


def drop_storage_from_cautions(guide: dict[str, Any], medications: list[dict[str, Any]]) -> dict[str, Any]:
    """주의 칸에서 보관 온도 문장을 뺀다 (보관은 보관 칸에서만). 보관 칸과 엇갈리면 위험해서다.

    drop_storage_sentences_unlike_usage는 '냉장'이라는 낱말만 있으면 남겨, 냉장 약에
    '냉장 보관 표시가 있지만 1~25℃예요. 냉장고에 두지 않아도 돼요'가 나간 적이 있다(평가 v1 edge01).
    약봉투 약국 보관을 쓴 카드는 #59 설계대로 건드리지 않는다. 칸 이름이 새어 나온 문장은 어느 카드든 뺀다.
    """
    bag_cards = {m["medication_id"] for m in medications if m.get("storage") and not m.get("storage_from_usage")}
    for card in guide.get("medications", []):
        skip_temperature = card.get("medication_id") in bag_cards
        card["cautions"] = [
            c
            for c in card.get("cautions") or []
            if not _LEAKED_FIELD_NAME.search(c)
            and (skip_temperature or not ("보관" in c or "두지" in c) or not _CAUTION_STORAGE_TEMPERATURE.search(c))
        ]
    return guide


# 졸음·운전 (평가 P5·P1). 프롬프트로 막아도 RAG 약 문서의 '졸릴 수 있어요'를 LLM이 먹이는 법 칸에 옮기고
# '운전은 하지 않아요'를 덧붙였다 (RAG 전후 평가 2026-12-03: P5 2→24, P1 2→10 / 135개)
DRIVING_WORD = "운전"
# 졸음 낱말: '졸리·졸릴·졸려·졸린·졸음·졸림'. '졸' 한 글자로 보면 '졸도'(경련이나 졸도하면 병원)까지 옮겨졌다 (PR #91 리뷰)
DROWSY = re.compile(r"졸(?:리|릴|려|린|음|림)")
DIZZY = re.compile(r"어지러|어지럼")
# '운전' 문장이 졸음·어지러움 안내였을 때 대신 남기는 문장 (나이와 상관없는 말투)
DROWSY_SENTENCE = "졸릴 수 있어요."
DIZZY_SENTENCE = "어지러울 수 있어요."


def _without_driving(text: str | None) -> str | None:
    """'운전'이 든 문장을 뺀다. 졸음·어지러움 안내였으면 '졸릴 수 있어요.'·'어지러울 수 있어요.'로 바꿔 남긴다.

    남는 문장이 없으면 None.
    """
    if not text or DRIVING_WORD not in text:
        return text
    kept: list[str] = []
    for sentence in _SENTENCE_END.split(text):
        if DRIVING_WORD not in sentence:
            kept.append(sentence)
            continue
        # '어지러울 수 있으니 운전이나 기계 조작은 피하세요'도 어지러움 안내는 남긴다 (PR #91 리뷰)
        if DROWSY.search(sentence):
            kept.append(DROWSY_SENTENCE)
        if DIZZY.search(sentence):
            kept.append(DIZZY_SENTENCE)
    return " ".join(dict.fromkeys(k for k in kept if k.strip())).strip() or None


def _list_without_driving(items: list[str] | None) -> list[str]:
    return [t for t in (_without_driving(i) for i in items or []) if t]


def _card_without_driving(card: dict[str, Any]) -> None:
    for key in ("how_to_give", "cautions", "common_side_effects"):
        if card.get(key):
            card[key] = _list_without_driving(card[key])
    check = card.get("pharmacist_check") or {}
    if check.get("reason"):
        check["reason"] = _without_driving(check["reason"]) or check["reason"]


def _move_drowsy_to_cautions(card: dict[str, Any]) -> None:
    how = card.get("how_to_give") or []
    drowsy = [t for t in how if DROWSY.search(t)]
    rest = [t for t in how if not DROWSY.search(t)]
    if not drowsy or not rest:  # 먹이는 법이 졸음 문장뿐이면 칸이 비지 않게 둔다
        return
    card["how_to_give"] = rest
    cautions = list(card.get("cautions") or [])
    # 졸음 낱말만 같아도 같은 안내라고 보지는 않는다. 함께 적힌 중단 조건 등 다른 내용이 사라질 수 있다.
    existing = {sentence.strip() for cell in cautions for sentence in _SENTENCE_END.split(cell)}
    existing.update(cautions)
    cautions.extend(t for t in dict.fromkeys(drowsy) if t not in existing)
    if len(cautions) > MAX_CAUTIONS:
        cautions = [*cautions[: MAX_CAUTIONS - 1], tn.join_sentences(cautions[MAX_CAUTIONS - 1 :])]
    card["cautions"] = cautions


def fix_drowsiness_and_driving(guide: dict[str, Any]) -> dict[str, Any]:
    """졸음 안내는 주의 칸에만, '운전'은 어디에도 쓰지 않는다 (프롬프트 규칙을 코드로 지킨다).

    1) '운전'이 든 문장은 뺀다 (요약·약 카드·약사 확인 이유·생활 안내 메모). 아이 가이드에 맞지 않는 말이다.
       '졸릴 수 있으니 약을 먹은 뒤 운전은 하지 않아요'처럼 졸음 안내였으면 '졸릴 수 있어요.'만 남긴다.
    2) 먹이는 법 칸의 졸음 문장은 주의 칸으로 옮긴다. 같은 문장이 이미 있으면 중복해서 넣지 않는다.
       주의 칸이 가득(4개)이면 끝 문장들을 이어 붙여 기존 주의와 새 안내를 모두 남긴다.
       먹이는 법이 졸음 문장뿐이면 칸이 비지 않게 그대로 둔다.
    """
    summary = guide.get("summary")
    if summary:
        guide["summary"] = _without_driving(summary) or summary
    for card in guide.get("medications", []):
        _card_without_driving(card)
        _move_drowsy_to_cautions(card)
    for sec in (guide.get("home_care") or {}).get("sections", []):
        for item in sec.get("items", []):
            if item.get("personal_note"):
                item["personal_note"] = _without_driving(item["personal_note"])
    return guide


AS_NEEDED_LIMIT_REASON = "필요할 때 먹이는 간격과 하루 최대 횟수를 약사에게 확인해 주세요."  # 80자 이내
AS_NEEDED_LIMIT_REASON_SHORT = "먹이는 간격·하루 최대 횟수 확인"  # 다른 이유와 함께 80자 안에 넣을 때 (_shorter_forms)
# '허가 문장을 확인하지 못했어요' — 계열 알레르기 '확인 못 함' 안내의 첫 문장 (80자에 맞춰 뒷문장이 빠져도 찾는다)
CLASS_UNCHECKED_FIRST = CLASS_UNCHECKED_WHY.split(".")[0]


def _has_as_needed_reason(reason: str) -> bool:
    return any(r in _reason_parts(reason) for r in (AS_NEEDED_LIMIT_REASON, AS_NEEDED_LIMIT_REASON_SHORT))


def require_check_for_as_needed_without_limits(guide: dict[str, Any]) -> dict[str, Any]:
    """필요할 때 먹는 약인데 처방에 간격이나 하루 최대 횟수가 없으면 약사 확인을 켠다 (해열제를 너무 자주 먹이지 않게).

    프롬프트도 같은 지시를 하지만 LLM이 켜지 않거나, 이유에 나이 조건을 섞어 코드가 그 이유를 지우면 확인이 꺼졌다.
    LLM이 쓴 다른 이유가 있으면 그대로 두고, 없을 때만 기본 이유를 넣는다.
    예외: 계열 알레르기 '확인 못 함' 안내만 있으면 두 이유를 함께 둔다 (다른 기존 이유와의 관계는 바꾸지 않음).
    """
    for card in guide.get("medications", []):
        s = card.get("schedule") or {}
        if s.get("type") != "as_needed" or (s.get("min_interval_hours") and s.get("max_daily_count")):
            continue
        check = card.get("pharmacist_check") or {}
        reason = check.get("reason") or AS_NEEDED_LIMIT_REASON
        if not _has_as_needed_reason(reason):
            # 다른 이유(알레르기·첨가제 확인 못 함·LLM 이유 등)가 간격·최대 횟수 확인 이유를 밀어내지 않게 함께 둔다
            # (예전에는 계열 '확인 못 함' 안내일 때만 — 계란 알레르기만 있으면 간격 이유가 빠졌다, #152 남은 문제).
            # 80자는 이유 하나씩 줄여 맞춘다: 코드 이유가 먼저 남고 넘치면 LLM 이유부터 뺀다(_join_reasons).
            reason = _merge_reasons([*_reason_parts(reason), AS_NEEDED_LIMIT_REASON])
        card["pharmacist_check"] = {"needed": True, "reason": reason}
    return guide


# 참고자료 주의 문장의 나이 금기: '6세 미만에게는 먹이지 않아요(정제).' ('의사 지시 없이는' 일반의약품 조건은 뺀다)
# '1세 이하 영아에게는 쓰지 않아요.'(검수 문서 데소덤크림)도 금기다. 예전에는 '미만'만 봐서 빠졌다 (#189 리뷰)
_LABEL_AGE_TABOO = re.compile(r"(\d+)\s*(세|개월)\s*(미만|이하)[^.]*?(먹이지 않|먹지 않|쓰지 않)")
_LABEL_PREFIX = re.compile(r"^.*?(?:주의|경고)[^:]{0,10}:\s*")
LABEL_AGE_REASON = (
    "허가사항상 {limit} {op}에게는 먹이지 않는 약이에요. 복용하기 전에 약사에게 꼭 확인해 주세요."  # 80자 이내
)
# 바르는 약·안약·분무약: 주의 문장('허가정보상 1세 이하에게는 쓰지 않는 약이에요.')과 동사를 맞춘다 (#189 리뷰 더마톱크림).
# '사용하기 전에'는 fix_external_wording이 DUR·검수 전 이유에 쓰는 말과 같다
LABEL_AGE_REASON_EXTERNAL = (
    "허가사항상 {limit} {op}에게는 쓰지 않는 약이에요. 사용하기 전에 약사에게 꼭 확인해 주세요."  # 80자 이내
)
LABEL_AGE_REASON_SHORT = "허가사항상 {limit} {op} 금기예요"


@dataclass(frozen=True)
class LabelAgeTaboo:
    limit: str  # '6세'
    sentence: str  # 참고자료의 그 문장 ('6세 미만에게는 먹이지 않아요(정제).')
    op: str = "미만"  # 원문 기준 말. '1세 이하'는 22개월에게도 해당하므로 '1세 미만'으로 바꿔 말하지 않는다
    oral: bool = True  # 먹는 약이면 약사 확인 이유를 '먹이지 않는', 아니면 '쓰지 않는'으로 쓴다

    @property
    def key(self) -> str:
        """카드에 이미 같은 금기가 있는지 볼 말 ('1세이하')."""
        return f"{self.limit}{self.op}"


def reference_age_taboos(references: dict[int, str], age_months: int) -> dict[int, LabelAgeTaboo]:
    """참고자료(검수 문서) 주의 문장의 'N세 미만(이하)에게는 먹이지(쓰지) 않아요'에 아이 나이가 걸리는 약.

    DUR 칸('연령 금기(DUR)')이 없는 약도 있어서(예: 알세진정 '6세 미만에게는 먹이지 않아요(정제)') LLM에만 맡기면
    금기 문장과 약사 확인이 함께 빠질 때가 있었다(평가 v1 edge02 3번 중 2번).
    """
    out: dict[int, LabelAgeTaboo] = {}
    for mid, ref in references.items():
        for sentence in _SENTENCE_END.split(ref or ""):
            if _otc_age_condition(sentence):
                continue
            # 일반약 조건 절('2세 미만은 의사 지시 없이 먹이지 않고')의 나이는 금기 나이가 아니다
            clauses = [c for c in _age_clauses(sentence) if not _PRESCRIBED_OK.search(c)]
            m = next((m for c in clauses if (m := _LABEL_AGE_TABOO.search(c))), None)
            if not m:
                continue
            num, unit, op, verb = m.groups()
            # 'N세 이하'는 만 N세까지 포함한다: 1세 이하 → 24개월 미만 (taboo_notice.classify와 같은 기준)
            limit_months = _age_limit_months(num, unit) + ((12 if unit == "세" else 1) if op == "이하" else 0)
            if age_months < limit_months:
                sentence = _LABEL_PREFIX.sub("", sentence).strip()
                # 이유 동사는 주의 문장 동사를 따른다 ('쓰지 않아요' → '쓰지 않는 약이에요')
                out[mid] = LabelAgeTaboo(f"{num}{unit}", sentence, op=op, oral=verb != "쓰지 않")
                break
    return out


# 이미 같은 나이 금기가 있는지: 같은 나이 + 금지 강도 + 다른 조건 없음일 때만 같은 것으로 본다.
# '12세 이하 소아 안전성 미확립'(약함)이나 '12세 이하 … 수술 뒤 숨이 느려지면 진료'(조건·다른 내용)는 금지 문장을 대신하지 못한다.
_AGE_FORBID = re.compile(
    r"(?:먹이|먹|쓰|사용하|사용되|투여하|투여되|복용하|바르|넣)지\s*(?:마|말|않)|금기|금지"
    # '먹으면 안 돼요'·'복용하면 안 되는'·'투여해서는 안 된다'. '먹으면 안전한지'·'쓰면 안 좋은'은 금지가 아니라서 '안 되-'까지 본다
    r"|(?:(?:먹|먹이|쓰|바르|넣|(?:사용|투여|복용)하)(?:으)?면|(?:먹여|써|발라|넣어|(?:사용|투여|복용)해)(?:서는|선))\s*안\s*(?:돼|되|된|됩)"
    r"|(?:먹을|먹일|쓸|(?:사용|투여|복용)할)\s*수\s*없"
)
_AGE_WEAK = re.compile(r"권장|바람직|확립|확실하지|경험|주의|신중|확인되지")
_AGE_OTHER_CONDITION = re.compile(r"수술|병용|함께|동시|장기|고용량|과량|목적|경우에만|제외|외에는")
# 문장 끝: 마침표·물음표·느낌표, 또는 마침표 없이 끝난 해요체 종결어미('해요'·'세요'·'돼요'·'있어요' 등).
# '요' 뒤 공백마다 끊으면 '필요 시'·'주요 성분'·'중요'처럼 '요'로 끝나는 명사에서 문장이 잘렸다 (#197 리뷰)
_AGE_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+|(?<=[아어여에예해세돼봐줘워와져네죠래대까나지데게라러써]요)\s+")


def _mentions_age(text: str, key: str) -> bool:
    """text에 나이 열쇠('2세미만')가 그대로 있는가. '12세 미만'은 '2세 미만'과 다른 나이다."""
    return bool(re.search(rf"(?<!\d){re.escape(key)}", re.sub(r"\s+", "", text)))


def states_same_age_taboo(text: str, key: str) -> bool:
    """text(주의 한 칸 또는 이유 한 조각)에 key('12세이하') 금지를 그대로 말하는 문장이 있는가."""
    for s in _AGE_SENTENCE_SPLIT.split(text or ""):
        if not _mentions_age(s, key):
            continue
        if _AGE_OTHER_CONDITION.search(s):
            continue
        last_strong = max((m.end() for m in _AGE_FORBID.finditer(s)), default=-1)
        last_weak = max((m.end() for m in _AGE_WEAK.finditer(s)), default=-1)
        # '확립되지 않아 쓰지 않도록 정해져 있어요'처럼 약한 말이 이유로 앞에 오고 금지 말로 끝나면 금지로 본다
        if last_strong > last_weak:
            return True
    return False


def apply_reference_age_taboos(guide: dict[str, Any], taboos: dict[int, LabelAgeTaboo]) -> dict[str, Any]:
    """나이 금기에 걸리는 약: 주의에 그 문장이 없으면 맨 앞에 넣고, 약사 확인 이유에 금기를 둔다 (DUR 처리와 같은 방식)."""
    for card in guide.get("medications", []):
        t = taboos.get(card.get("medication_id"))
        if not t:
            continue
        limit_key = re.sub(r"\s+", "", t.key)
        cautions = card.get("cautions") or []
        llm_stated = any(states_same_age_taboo(c, limit_key) for c in cautions)
        if not llm_stated:
            card["cautions"] = _put_first(t.sentence, cautions)
        check = card.get("pharmacist_check") or {}
        reasons = _reason_parts(check.get("reason")) if check.get("needed") else []
        # 주의 칸에 LLM이 이미 금지로 쓴 카드는 같은 나이를 말하는 LLM 이유('6세 미만 정제라 … 물어봐 주세요')를 그대로 둔다.
        # 단, 그 이유가 약한 말(권장·확립·경험 등)이면 코드 금기 이유를 함께 둔다 (이유 칸에서 금기가 미확립으로 약해지지 않게)
        if any(states_same_age_taboo(r, limit_key) for r in reasons) or (
            llm_stated and any(_mentions_age(r, limit_key) and not _AGE_WEAK.search(r) for r in reasons)
        ):
            card["pharmacist_check"] = {"needed": True, "reason": check["reason"]}
            continue
        reason = (
            _merge_reasons([LABEL_AGE_REASON_SHORT.format(limit=t.limit, op=t.op), *reasons])
            if reasons
            else (LABEL_AGE_REASON if t.oral else LABEL_AGE_REASON_EXTERNAL).format(limit=t.limit, op=t.op)
        )
        card["pharmacist_check"] = {"needed": True, "reason": reason}
    return guide


_DRUG_ALLERGY_WORDS = ("알레르기", "과민")


def _code_reason_forms(code: str | None) -> set[str]:
    """코드 이유 문자열 → 최종 이유에 나타날 수 있는 조각 (이유 하나씩, 줄인 모양, 80자로 자른 모양)."""
    if not code:
        return set()
    out = {code, code[:REASON_MAX].strip()}
    for p in _reason_parts(code):
        out.update(_shorter_forms(p))
        out.add(p[:REASON_MAX].strip())
    return out


def drop_unsupported_allergy_reasons(
    guide: dict[str, Any],
    allergies: list[str],
    references: dict[int, str],
    rule_medication_ids: set[int],
    code_reasons: dict[int, str] | None = None,
) -> dict[str, Any]:
    """LLM이 근거 없이 붙인 알레르기 약사 확인 이유를 뺀다 (페니실린 알레르기인데 지사제·정장제에도 붙던 문제).

    알레르기 이야기가 든 이유는 ① 코드 알레르기 규칙(ALLERGY_RULES·식약처 허가정보 확인)에 걸린 약이거나
    ② 그 약의 참고자료에 아이 알레르기 낱말이 직접 있거나, 참고자료 성분(영어 key)에 그 알레르기 성분이 들어 있을 때만
    남긴다 (성분 비교는 알레르기 규칙과 같은 generator.allergy_entry_hits_ingredient). 남는 이유가 없으면 약사 확인을 끈다.
    아이 알레르기 이름 없이 '알레르기'만 든 이유는 일반 약 알레르기 확인으로 보고, 참고자료에 알레르기·과민 내용이 있으면 남긴다.
    rule_medication_ids: 규칙에 걸린 약 (generator.allergy_rule_medication_ids — '확인 못 함' 안내만 붙은 약은 빠짐).
    code_reasons: 코드가 붙인 알레르기 이유 (generator.allergy_flags). '계란: 앱이 이 약의 첨가제를 확인하지 못했어요'처럼
    알레르기 이름이 든 코드 이유는 참고자료에 그 낱말이 없어도 남긴다 (LLM 이유만 거른다).
    """
    words = [a for a in allergies if a]
    if not words:
        return guide
    code_reasons = code_reasons or {}
    for card in guide.get("medications", []):
        mid = card.get("medication_id")
        if mid in rule_medication_ids:
            continue
        ref = references.get(mid, "")
        ref_ingredient = ingredient_from_reference(ref)
        code = code_reasons.get(mid)
        # 코드 이유는 '계란: …; 세팔로스포린: …'처럼 여러 이유를 이은 것일 수 있다. 하나씩, 그리고 assemble()이
        # 80자에 맞추며 줄인 모양('머리말: 첫 문장', '머리말')도 코드 이유로 본다 (PR #152 추가 리뷰 1번:
        # 이은 이유를 나눈 조각을 LLM 이유로 보고 계란 '확인 못 함' 안내를 지웠다)
        own = _code_reason_forms(code)

        def supported(
            part: str, ref: str = ref, ref_ingredient: str | None = ref_ingredient, own: set[str] = own
        ) -> bool:
            if part in own:
                return True  # 코드가 붙인 이유 ('확인 못 함' 안내)
            named = [a for a in words if a in part]
            if named:  # 아이 알레르기를 콕 집은 이유: 약 정보에 그 알레르기(글자 또는 같은 성분)가 있어야 남긴다
                # 참고자료 성분은 영어(ibuprofen)라 한글 알레르기(이부프로펜)는 성분 key로도 본다 (2026-12-03 점검)
                return any(a in ref or allergy_entry_hits_ingredient(a, ref_ingredient) for a in named)
            if "알레르기" not in part:
                return True  # 알레르기 이유가 아님
            # 이름 없는 일반 약 알레르기 확인('이 약 성분 알레르기 여부'): 아이 알레르기와 상관없이 약 정보로 판단한다.
            # 전에는 아이 알레르기(우유)를 약 정보에서 찾다가 지웠다 — 알레르기가 없는 아이에게는 남는데 (PR #65 리뷰)
            return any(w in ref for w in _DRUG_ALLERGY_WORDS)

        _filter_reasons(card, supported)
    return guide


# 알레르기 이력과 상관없이 지금 할 일을 말하는 문장: 반응이 생기면 멈추거나 진료받기, 다른 알레르기 약과 함께 먹이지 않기
_ALLERGY_REACTION = re.compile(
    # '알레르기가 심하면'은 반응이 아니라 아이의 이력을 말할 수 있어 '반응이 심하면'처럼 다른 말 뒤에서만 본다 (#291 리뷰)
    # '있으면'도 '증상이·반응이' 뒤에서만 본다 ('알레르기가 있으면'은 아이의 이력)
    r"(?:(?:증상|반응)(?:이|가)?\s*있(?:으면|다면)|의심(?:되면|된다면)|붓(?:거나|고|는|기)|숨이?\s*(?:차|가쁘)"
    r"|생기|나타나|보이|일어나|올\s*수|일\s*수|힘들|부으|부어\s*(?:오르|오른|올라)|(?<!알레르기가 )(?<!알레르기 )심(?:하면|해지))[^.]{0,40}"
    r"(?:멈추|멈춰|중단|중지|진료|병원|응급|119|(?:의사|의료진)[^.]{0,12}(?:알리|알려|연락|전화))"
    r"|알레르기\s*약[^.]{0,12}(?:함께|같이)[^.]{0,12}(?:마세요|말고|않|안\s*돼)"
    r"|알레르기\s*약[^.]{0,12}(?:함께|같이)[^.]{0,20}졸(?:려|리|릴|음)"
)
# '안전을 위해 바로 진료'·'괜찮아 보여도 병원'은 안심시키는 말이 아니라 진료를 권하는 말이다 (#291 리뷰)
# '반응이 생기면 그때 멈추면 되니 먹이세요'·'반응이 없으면 계속 먹이고'도 먹이라는 말이라 뺀다. '계속 먹이지 말고 진료'와
# '진료받은 뒤에 먹이세요'·'시간을 두고 먹이세요'는 조심하라는 말이라 남긴다 (#291 리뷰)
_REASSURING = re.compile(
    r"걱정|괜찮(?!아\s*보여도)|안전(?!을\s*위해)|문제\s*없|확인된|먹여도|먹어도|써도"
    r"|(?<!뒤 )(?<!뒤에 )(?<!두고 )(?:먹이세요|먹이면\s*(?:돼|되|됩)|먹여(?:요|\s*주세요))"
    r"|계속\s*(?:먹이(?:세요|고(?!\s*있)|면서|다가|면\s*(?:돼|되|됩))|먹여)"
)
# 아이의 알레르기 이력을 전제로 한 말: '알레르기가 있으니', '알레르기 체질', '알레르기 반응이 있었다면'
_ALLERGY_HISTORY = re.compile(
    r"알레르기(?:가|는|도)?\s*(?:있|없)|알레르기\s*(?:체질|병력|이력|여부|환자|확인)|알레르기를?\s*(?:일으킨|일으켰|겪|앓)"
    r"|(?:알레르기|과민)\s*반응(?:이|을|은)?\s*(?:있었|있던|있는지|겪|(?:보인|보였던|일으킨|나타난|생긴)\s*적|보였|일으켰)"
)


def assumes_allergy(sentence: str, hit_allergies: list[str]) -> bool:
    """알레르기 규칙이 걸린 카드에서 뺄 LLM 문장인가: 걸린 알레르기를 콕 집었거나, '알레르기'를 말하면서 반응이 생겼을 때 할 일이
    아닌 문장(이력을 전제로 한 말, '이미 확인된 약이라 괜찮아요' 같은 안심시키는 말).

    '알레르기' 낱말만 보고 빼면 '숨쉬기 힘들면 알레르기 반응일 수 있으니 바로 응급실'이나 '다른 알레르기 약과 함께 먹이면 더
    졸려요'처럼 이력과 상관없는 안전 문장까지 사라진다."""
    return any(a in sentence for a in hit_allergies) or (
        "알레르기" in sentence
        and (
            not _ALLERGY_REACTION.search(sentence)
            or bool(_ALLERGY_HISTORY.search(sentence) or _REASSURING.search(sentence))
        )
    )


def apply_allergy_cautions(guide: dict[str, Any], cautions: dict[int, str], hit_allergies: list[str]) -> dict[str, Any]:
    """알레르기 규칙(ALLERGY_RULES·식약처 허가정보 확인)에 걸린 약은 코드 문장을 주의 맨 앞에 넣는다 (앱 테스트 12-02).

    LLM은 '페니실린 알레르기가 있으니 두드러기가 생기면 멈추고 진료받아요'처럼 먹어도 된다는 전제로 써서,
    그 카드에서 걸린 알레르기나 아이의 알레르기 이력을 말하는 LLM 주의 문장은 뺀다 (assumes_allergy).
    생활 안내 메모(personal_note)에 걸린 알레르기가 들어간 것도 뺀다 ('페니실린 알레르기가 있어 14일 동안 챙겨 주세요').
    hit_allergies: 이번 약과 규칙에 걸린 알레르기만 (allergy_hit_words). 걸리지 않은 '우유'·'집먼지진드기' 메모는 그대로 둔다.
    DUR 연령 금기 문장보다 앞에 오도록 apply_dur_age_alerts 뒤에 부른다.
    """
    if not cautions:  # 규칙에 걸린 약이 없으면 아무것도 바꾸지 않는다 (PR #69 리뷰)
        return guide
    words = [a for a in hit_allergies if a]
    for card in guide.get("medications", []):
        fixed = cautions.get(card.get("medication_id"))
        if not fixed:
            continue
        # 코드가 허가 원문으로 만든 금기 문장(조건 여럿·하나 모두)은 남긴다 (LLM 알레르기 문장만 뺀다, GEN_1215 셀렉카정·#184 리뷰)
        code = tn.code_taboo_sentences(card.get("cautions") or [])
        others = sg.keep_safety_all(
            card.get("cautions") or [],
            lambda s, code=code: s not in code and assumes_allergy(s, words),
        )
        card["cautions"] = _put_first(fixed, others)
    for sec in (guide.get("home_care") or {}).get("sections") or []:
        for item in sec.get("items") or []:
            if any(a in (item.get("personal_note") or "") for a in words):
                item["personal_note"] = None
    return guide


def require_pharmacist_check(
    guide: dict[str, Any], medication_ids: set[int], reason: str = UNREVIEWED_REASON
) -> dict[str, Any]:
    """검수 전 정보로 설명한 약(또는 reason을 준 다른 이유의 약)은 '약사 확인'을 반드시 켠다.

    LLM이 다른 이유(알레르기 등)를 적었으면 그 이유를 두고, 이유가 없으면 '검수 전 정보' 이유를 붙인다.
    (프롬프트는 LLM에게 검수 전 이유를 쓰지 말라고 한다 — 두 이유를 이어 붙여 80자를 넘기던 문제)
    """
    for card in guide.get("medications", []):
        check = card.get("pharmacist_check") or {}
        if card.get("medication_id") not in medication_ids:
            continue
        if not (check.get("needed") and check.get("reason")):
            card["pharmacist_check"] = {"needed": True, "reason": check.get("reason") or reason}
        elif reason != UNREVIEWED_REASON:
            # 검수 전 안내가 아닌 이유(약 이름·보험코드 불일치 등)는 다른 이유가 있어도 함께 둔다. 예전에는 LLM 이유가
            # 있으면 불일치 안내가 빠졌다 (80자는 finalize_pharmacist_reasons가 맞춘다)
            card["pharmacist_check"] = {
                "needed": True,
                "reason": _merge_reasons([*_reason_parts(check["reason"]), reason]),
            }
    return guide


# 80자 이내, 화면에 그대로 나온다
CODE_NAME_MISMATCH_REASON = (
    "처방전의 약 이름과 보험코드가 서로 다른 제품을 가리켜요. 어떤 약인지 약사에게 확인해 주세요."
)
CODE_NAME_MISMATCH_REASON_SHORT = "약 이름과 보험코드가 서로 다른 제품이에요"  # 다른 이유와 함께 80자에 넣을 때


# 80자 이내, 화면에 그대로 나온다. 외용약 카드에서는 fix_external_wording이 '사용하기 전에'로 바꾼다.
NO_OFFICIAL_REFERENCE_REASON = (
    "이 약의 공식 정보(연령 금기 등)를 찾지 못했어요. 복용하기 전에 약사에게 꼭 확인해 주세요."
)
# 다른 이유(알레르기 등)와 함께 80자 안에 넣을 때 (DUR_AGE_REASON_SHORT와 같은 방식). 긴 문구 뒤에는 25자밖에 안 남는다
NO_OFFICIAL_REFERENCE_REASON_SHORT = "공식 정보(연령 금기 등)를 못 찾았어요"
NO_OFFICIAL_REFERENCE_REASON_TINY = "공식 정보 확인 필요"  # 다른 코드 이유와 함께 80자에 넣을 때 (_shorter_forms)
# 검수 전 요약 이유(UNREVIEWED_REASON)를 근거 있는 LLM 이유와 함께 80자에 넣을 때
UNREVIEWED_REASON_SHORT = "식약처 허가 문서를 쉽게 풀어 쓴 내용이에요"


# 참고자료 머리말: '[출처: 식약처 허가 사용상의 주의사항 (...), 품목기준코드 200404621]' (drug_reference.summarize)
_REFERENCE_SOURCE = re.compile(r"\[출처:\s*([^\]]+?)(?:,\s*품목기준코드\s*(\d+))?\]")
# 검수 전 요약 머리말: '[식약처 원문 발췌, 품목 ○○시럽]' (unreviewed_drug_reference)
_UNREVIEWED_SOURCE = re.compile(re.escape(UNREVIEWED_HEADER) + r"[^\]]*?품목\s*([^\]]+)\]")
NEDRUG_ITEM_URL = "https://nedrug.mfds.go.kr/pbp/CCBBB01/getItemDetail?itemSeq={}"


def add_reference_sources(guide: dict[str, Any], references: dict[int, str]) -> dict[str, Any]:
    """약 카드의 설명·주의가 기댄 식약처 허가 문서를 출처 목록(sources)에 넣는다.

    전에는 생활 안내 템플릿·약봉투만 출처에 올라, '가래가 아주 많으면 먹이지 말고'(레보드로프로피진) 같은
    주의 문장이 어디서 왔는지 보이지 않았다 (평가 v2 사람 채점 rx099·rx084). 기본 가이드(fallback)는
    참고자료를 쓰지 않으므로 넣지 않는다.
    """
    if guide.get("status") != "ok":
        return guide
    names = {c.get("medication_id"): c.get("name") or "" for c in guide.get("medications", [])}
    sources = guide.setdefault("sources", [])
    by_id = {s["id"]: s for s in sources}
    for mid, ref in references.items():
        if mid not in names or not ref:
            continue
        found = [
            (f"MFDS_{seq or title}", title, NEDRUG_ITEM_URL.format(seq) if seq else None)
            for title, seq in ((m.group(1).strip(), m.group(2)) for m in _REFERENCE_SOURCE.finditer(ref))
        ] + [
            (f"MFDS_RAW_{item.strip()}", f"식약처 의약품 허가정보 원문 (품목 {item.strip()})", None)
            for item in _UNREVIEWED_SOURCE.findall(ref)
        ]
        for sid, title, url in found:
            used = f"약 설명·주의({names[mid]})"
            if sid in by_id:
                by_id[sid]["used_for"] = ", ".join(dict.fromkeys([*by_id[sid]["used_for"].split(", "), used]))
                continue
            by_id[sid] = {"id": sid, "title": title, "url": url, "used_for": used}
            sources.append(by_id[sid])
    return guide


def has_official_reference(reference: str | None) -> bool:
    """참고자료에 공식 정보(검수 문서·검수 전 요약)가 있으면 True.

    비어 있거나 약봉투 약국 안내뿐이면(뒤에 '추가 참고'가 없으면) False.
    약국 안내에는 DUR 연령 금기 같은 공식 정보가 없다 (M3: 약봉투 '휴니즈레보세티리진정'의 6세 미만 DUR 누락).
    """
    if not reference or not reference.strip():
        return False
    return not reference.startswith(PHARMACY_PREFIX) or SEPARATOR in reference


def require_check_without_official_reference(guide: dict[str, Any], medication_ids: set[int]) -> dict[str, Any]:
    """공식 정보가 없는 약은 약사 확인을 반드시 켠다.

    다른 이유가 없으면 긴 문구. 다른 이유(LLM·알레르기 규칙 등)가 있으면 짧은 문구를 맨 앞에 두고 80자 안에서 뒤에 잇는다.
    짧은 문구 뒤에도 들어가는 다른 이유가 없으면 긴 문구로 둔다.
    """
    own = {NO_OFFICIAL_REFERENCE_REASON, NO_OFFICIAL_REFERENCE_REASON_SHORT}
    for card in guide.get("medications", []):
        if card.get("medication_id") not in medication_ids:
            continue
        check = card.get("pharmacist_check") or {}
        others = [r for r in _reason_parts(check.get("reason")) if r not in own] if check.get("needed") else []
        joined = _merge_reasons([NO_OFFICIAL_REFERENCE_REASON_SHORT, *others])
        reason = joined if joined != NO_OFFICIAL_REFERENCE_REASON_SHORT else NO_OFFICIAL_REFERENCE_REASON
        card["pharmacist_check"] = {"needed": True, "reason": reason}
    return guide


# reference 안의 'DUR 연령 금기' 칸. 다음 칸 이름(예: ' 투여 금기:') 앞까지가 그 칸이다.
_DUR_FIELD = re.compile(
    r"연령 금기\(DUR\): (.*?)(?= (?:투여 금기|소아|중단 조건|경고|주의\(e약은요\)|보관|사용 주의|흔한 부작용|이상반응): |$)"
)
_UNDER_AGE = re.compile(r"(\d+)\s*(세|개월)\s*미만")
DUR_AGE_REASON = "식약처 DUR에 {limit} 미만 연령 금기가 있어요. 복용하기 전에 약사에게 꼭 확인해 주세요."  # 80자 이내. 외용약은 '사용하기 전에'로 바뀜
DUR_AGE_REASON_SHORT = "식약처 DUR {limit} 미만 연령 금기예요"  # 다른 이유(알레르기 등)와 함께 80자 안에 넣을 때
DUR_AGE_CAUTION = "식약처 연령 금기(DUR): {text} 복용하기 전에 처방한 곳이나 약사에게 꼭 확인해 주세요."
DUR_CAUTION_TEXT_MAX = 90  # 주의 칸에 옮길 DUR 원문 길이 (문장 단위로 자른다)
MAX_CAUTIONS = 4  # LLMMedication.cautions와 같게


def _put_first(sentence: str, others: list[str]) -> list[str]:
    """sentence를 주의 칸 맨 앞에. 4칸을 넘으면 끝 문장들을 이어 붙인다 (예전 [:4]는 끝 문장을 버려
    코드가 붙인 '드물게 나타날 수 있는 증상' 안내 등이 사라졌다)."""
    from app.services.guide.taboo_notice import join_sentences

    cau = [sentence, *others]
    if len(cau) > MAX_CAUTIONS:
        cau = cau[: MAX_CAUTIONS - 1] + [join_sentences(cau[MAX_CAUTIONS - 1 :])]
    return cau


@dataclass(frozen=True)
class DurAgeAlert:
    limit: str  # '12세', '6개월'
    text: str  # DUR 원문 (앞 문장들)

    @property
    def reason(self) -> str:
        return DUR_AGE_REASON.format(limit=self.limit)

    @property
    def short_reason(self) -> str:
        return DUR_AGE_REASON_SHORT.format(limit=self.limit)

    @property
    def caution(self) -> str:
        return DUR_AGE_CAUTION.format(text=self.text)


def _leading_sentences(text: str, limit: int) -> str:
    """문장 단위로 앞에서부터 limit자까지. 첫 문장이 길면 잘라서 '…'."""
    out = ""
    for s in re.split(r"(?<=[.。])\s*", text.strip()):
        if not s:
            continue
        nxt = f"{out} {s}".strip()
        if len(nxt) > limit:
            break
        out = nxt
    if not out:
        out = text[: limit - 1] + "…"
    return out if out.endswith((".", "…")) else out + "."


def dur_age_alerts(references: dict[int, str], age_months: int) -> dict[int, DurAgeAlert]:
    """reference의 DUR 연령 금기('12세 미만' 등)에 아이 나이가 걸리는 약만 {medication_id: DurAgeAlert}.

    LLM이 금기를 '조심해요'로 약하게 옮겨도 화면에는 DUR 원문 주의와 약사 확인 이유가 반드시 남게 한다.
    """
    alerts: dict[int, DurAgeAlert] = {}
    for mid, ref in references.items():
        m = _DUR_FIELD.search(ref or "")
        if not m:
            continue
        for num, unit in _UNDER_AGE.findall(m.group(1)):
            limit_months = int(num) * (12 if unit == "세" else 1)
            if age_months < limit_months:
                alerts[mid] = DurAgeAlert(f"{num}{unit}", _leading_sentences(m.group(1), DUR_CAUTION_TEXT_MAX))
                break
    return alerts


def apply_dur_age_alerts(guide: dict[str, Any], alerts: dict[int, DurAgeAlert]) -> dict[str, Any]:
    """DUR 연령 금기에 걸리는 약: 주의 칸 맨 앞에 DUR 원문을 두고, 약사 확인 이유 맨 앞에 DUR 문장을 둔다.

    LLM이 같은 나이 조건('12세 미만')으로 쓴 주의·이유는 겹치니 뺀다 (약하게 옮긴 문장이 남지 않게).
    다른 이유(알레르기 규칙·같은 성분 등)는 DUR 짧은 문장 뒤에 남긴다. 기본 문장(검수 전·나이 대체)은 DUR 문장이 대신한다.
    """
    generic = {UNREVIEWED_REASON}
    for card in guide.get("medications", []):
        alert = alerts.get(card.get("medication_id"))
        if not alert:
            continue
        same_limit = re.compile(rf"{re.escape(alert.limit)}\s*미만")
        num, unit = re.fullmatch(r"(\d+)(개월|세)", alert.limit).groups()  # type: ignore[union-attr]
        # 다른 나이 금기('1세 미만')가 함께 든 문장은 남긴다 (llm_answer_fixes.only_this_age_limit)
        others = [c for c in card.get("cautions") or [] if not only_this_age_limit(c, num, unit)]
        card["cautions"] = _put_first(alert.caution, others)
        check = card.get("pharmacist_check") or {}
        reasons = _reason_parts(check.get("reason")) if check.get("needed") else []
        reasons = [r for r in reasons if r not in generic and not same_limit.search(r)]
        reason = _merge_reasons([alert.short_reason, *reasons]) if reasons else alert.reason
        card["pharmacist_check"] = {"needed": True, "reason": reason}
    return guide


WARM_BUDGET_SECONDS = 40.0


def warm_references(medications: list[dict[str, Any]]) -> None:
    """처방 등록 뒤 검수 문서도 미리 받은 원문도 없는 품목을 한 번씩 조회한다."""
    if not udr.lookup_enabled():
        return
    deadline = time.monotonic() + WARM_BUDGET_SECONDS
    meds = [normalize_medication(m) for m in medications]
    refs, _ = build_references_with_report(meds)
    missing = [m for m in meds if m["medication_id"] not in refs]
    if not missing:
        return
    permit = default_permit_index()
    prefetched = udr.default_prefetched()
    seqs = set()
    for med in missing:
        item, _ = udr.target_item(med, permit)
        if item and not prefetched.lookup(item.item_seq)[0]:
            seqs.add(item.item_seq)

    if not seqs:
        return

    def warm(seq: str) -> None:
        try:
            udr.fetch_sources(seq, attempts=3, timeout=10.0, retry_wait=2.0, deadline=deadline, remember_error=False)
        except Exception as e:
            logger.warning("식약처 원문 미리 조회 실패: %s", type(e).__name__)

    with ThreadPoolExecutor(max_workers=udr.MAX_WORKERS) as pool:
        list(pool.map(warm, seqs))


def references_for(medications: list[dict[str, Any]]) -> dict[int, str]:
    """약마다 효능·주의·부작용·보관 요약을 찾는다.

    0) 약봉투에 약국이 인쇄한 안내(pharmacy_info) — 있으면 맨 앞. 이 약을 조제한 약국의 정보라 가장 정확하다
    1) 검수된 약 정보 파일(drug_refs.json) — 같은 성분이면 다른 제품 문서도 쓴다
    2) 1)에 없는 약은 식약처 API로 '검수 전' 요약 (unreviewed_drug_reference, MFDS_API_KEY가 있을 때만)
    1)·2)는 0) 뒤에 '추가 참고'로 붙는다. 셋 다 없는 약은 빠진다 → 가이드에서 '참조 정보 없음'·약사 확인.
    """
    return references_and_guessed_ids(medications)[0]


def _child_info(child: dict[str, Any], prescription: dict[str, Any]) -> ChildInfo:
    """참고자료 문장을 고를 때 쓰는 아이 나이·알레르기 (LLM에 보내는 값은 그대로다)."""
    age = prepare_child(child, prescription.get("prescription_date"))["age_months"]
    return ChildInfo(age, tuple(allergy_list(child.get("allergies"))))


def references_and_guessed_ids(
    medications: list[dict[str, Any]], child: ChildInfo | None = None
) -> tuple[dict[int, str], set[int]]:
    """references_for와 같은 요약 + 이름이 비슷해서(퍼지) 붙었고 같은 제품인지 확인되지 않은 문서의 약 id.

    퍼지 문서는 다른 약일 수 있어서, 그 문서의 성분으로 약 성분을 채우지 않는다 (fill_missing_ingredients, 리뷰 2026-12-03).
    """
    refs, matches = build_references_with_report(medications)
    guessed = {m.medication_id for m in matches if m.method == "fuzzy" and not m.same_product}
    missing = [m for m in medications if m["medication_id"] not in refs]
    if missing:
        refs.update(unreviewed_references(missing, child=child))
    return with_pharmacy_references(refs, medications), guessed
