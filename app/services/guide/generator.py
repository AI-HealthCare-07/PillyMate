"""PillyMate AI-2 가이드 모듈: 가이드 조립과 생성 (v0.3)

역할 분리 원칙
- LLM이 쓰는 것: 요약, 약별 설명(목적·먹이는 법·주의·부작용·보관), 생활 템플릿 문장 고르기 + 한 줄 보충
- 코드가 채우는 것: 용량·횟수·일수, 위험 신호, 나이별 주의, 약 계열 팁, 면책 문구, 출처
→ 숫자와 안전 문구는 LLM이 바꿀 수 없다 (NFR-SAFE-001·002).

v0.1 → v0.2 (1순위 안전 수정, 2026-11-19)
① merge_documents(): 처방전 OCR + 약봉투 OCR을 약 하나씩 짝지어 합치고, 서로 다른 값을 확인 단계에서 찾아낸다.
   - 문서 단위 오류(교부번호·환자·생년월일 불일치)는 "error" → 가이드를 만들지 말고 S-04에서 보호자 확인
   - 약 단위 불일치(필요시 여부·용량·횟수·일수)는 "warn" → rule_flags로 넘겨 약사 확인을 켠다
② schedule_of(): 횟수만 보지 않고 용법 문구에서 시간대(아침·점심·저녁·자기 전)와 복용 시점(식전·식후 등)을 읽는다.
   필요시 약은 하루 최대 횟수와 약봉투의 복용 간격(예: 간격 4시간)을 함께 담는다.
③ prepare_child(): 나이는 자녀 프로필의 생년월일과 처방일(prescription_date)로 계산한다. OCR의 나이 값은 쓰지 않는다.
v0.2 → v0.3 (팀 피드백 6가지 반영, 2026-11-20)
- 생성 근거(basis): 진료 문서, 진단코드, 교차 확인 결과, 나이·체중·알레르기·증상이 가이드에 어떻게 쓰였는지
- 오늘의 관리 포인트(focus_points): 생활 관리 3개를 항목 → 이유 → 행동으로, 이 아이에게 고른 이유와 함께
- 복약/생활 경계: 약 이야기는 약 카드·'이번 약과 함께 챙길 것'에만, 생활 안내에는 넣지 않음
- 오늘 체크리스트를 코드가 행동 목표로 만듦 (복약·생활·관찰)
- 검증 정보(verification)와 실제로 쓴 출처만 표시, 약봉투 약국 안내를 LLM 참조로 사용
+ 스키마 v0.2에 맞춤: schedule.timing·min_interval_hours 추가, 제형 이름을 스키마 목록으로 통일
  (정→정제, 가루→산제, 흡입기·흡입액→흡입제), 템플릿이 없는 질환군은 "other"로 처리.
v0.3 보완 (2026-11-27)
- 약사 확인 이유: 코드 규칙 이유와 LLM 이유(알레르기 등)를 함께 남긴다 (전에는 코드 이유가 있으면 LLM 이유가 사라짐)
- 해열제 간격 팁(숫자 고정 문장)은 처방 용법에 간격이 있으면 붙이지 않는다 (처방 숫자와 달라 헷갈리지 않게)
- 알레르기 약사 확인: 검수한 성분-알레르기 짝(ALLERGY_RULES)에 맞을 때 코드가 켠다
- 공통 위험 신호에도 나이 필터(usable)를 건다 (10세 아이에게 '생후 3개월 미만'·'기저귀' 문장이 나오던 문제)
v0.3 보완 (2026-12-03)
- 알레르기 같은 성분: 알레르기 입력을 성분으로 바꿔 처방 약 성분과 같으면 코드가 켠다 (SAME_INGREDIENT_RULE).
  성분 비교는 allergy_entry_hits_ingredient 하나로 한다. 계열 짝(이부프로펜↔덱시부프로펜 등)은 검수 후 따로 넣는다
- 음식·첨가제 알레르기와 불내성: 식약처 허가정보의 첨가제 칸·주의사항 문장으로 코드가 켠다 (allergy_label_rules).
  계란 → 리소짐 규칙도 여기로 옮겼다 (약 이름뿐 아니라 허가 주성분·'난백 알레르기 환자' 문장도 본다).
  확인하지 못한 약(같은 제품 허가정보 없음)·입력(우유 등)은 조용히 넘기지 않고 약사에게 알리도록 안내한다
- 복합제 성분 key('acetaminophen/클로르페니라민/…', service.permit_combination_ingredient):
  ALLERGY_RULES와 약 계열 팁(ingredient_classes)도 '/'로 나눈 성분 하나씩 본다
"""

from __future__ import annotations

import datetime as dt
import functools
import json
import logging
import re
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any, NamedTuple

from pydantic import ValidationError

from app.dtos.guide import LLMGuideOutput, LLMHomeCarePick
from app.services.guide.allergy_entry_split import says_no_allergy, split_joined, unknown_names
from app.services.guide.allergy_label_rules import (
    LabelHit,
    PermitFacts,
    categories_of,
    check_medication,
    facts_fully_known,
)
from app.services.guide.allergy_permit_facts import ALLERGY_FACTS_KEY
from app.services.guide.disease_lookalike_words import drop_other_disease_words
from app.services.guide.disease_warnings import disease_warning_signs
from app.services.guide.disease_warnings import load_table as disease_warning_table
from app.services.guide.kdca_doc_map import SYMPTOM_DOCS
from app.services.guide.kdca_home_care import (
    fallback_template,
    kdca_home_care_template,
    kdca_symptom_template,
    picked_quote_source,
    picked_symptom_quotes,
)
from app.services.guide.merge import allergy_ingredients, interval_hours
from app.services.guide.permit_ingredient_index import form_word
from app.services.guide.prompts import SYSTEM_PROMPT

# 이 파일 위치(app/services/guide/) 기준으로 찾는다. 실행 위치가 달라도 깨지지 않는다.
RESOURCE_DIR = Path(__file__).resolve().parents[2] / "resources" / "guide"
TEMPLATE_DIR = RESOURCE_DIR / "templates"
logger = logging.getLogger(__name__)
DISCLAIMER = (
    "이 안내는 의료진의 진단과 처방을 대신하지 않습니다. 약의 용량이나 복용법은 처방전과 약사 안내를 따르고, "
    "아이 상태가 걱정되면 바로 진료를 받으세요."
)


# ------------------------------------------------------------------ ③ 나이: 프로필 생년월일 기준
def age_months_on(birth: dt.date, on: dt.date) -> int:
    m = (on.year - birth.year) * 12 + (on.month - birth.month)
    return m - (1 if on.day < birth.day else 0)


def allergy_list(value: Any) -> list[str]:
    """알레르기를 목록으로. DB(CHILD.allergies)는 "계란, 우유" 같은 글자 하나라서 쉼표와 이음말('우유랑 계란')로 나눈다.

    글자를 그대로 목록처럼 다루면 "계란"이 "계", "란"으로 쪼개진다. '없어요'처럼 없다는 말만 적은 글은 뺀다.
    """
    if not value:
        return []
    if isinstance(value, str):
        parts = [q for p in re.split(r"[,，、/·;\n]+", value) for q in split_joined(p.strip())]
    else:
        parts = [str(v) for v in value]
    return [p.strip() for p in parts if p and p.strip() and not says_no_allergy(p)]


def prepare_child(child: dict, on: str | dt.date | None = None) -> dict:
    """자녀 프로필(S-02) → 가이드용 child. birth_date가 있으면 age_months를 항상 다시 계산한다.
    OCR이 읽은 나이(약봉투의 '만 N세')는 개월을 놓치므로 쓰지 않는다."""
    out = dict(child)
    out["allergies"] = allergy_list(child.get("allergies"))
    if child.get("birth_date"):
        on_date = dt.date.fromisoformat(on) if isinstance(on, str) else (on or dt.date.today())
        out["age_months"] = age_months_on(dt.date.fromisoformat(child["birth_date"]), on_date)
    if out.get("age_months") is None:
        raise ValueError("아이 나이를 알 수 없어요: 자녀 프로필에 birth_date가 필요해요")
    return out


# ================================================================== 2. Context 템플릿 (BE-2가 넘겨줄 순서·형식)
def usable(item: dict, age_m: int) -> bool:
    """템플릿 문장을 쓸 수 있는지: 꺼 둔 문장, 출처 없는 문장, 나이가 안 맞는 문장은 뺀다."""
    return (
        not item.get("disabled")
        and item.get("source") != "TODO_SOURCE"
        and item.get("min_months", 0) <= age_m <= item.get("max_months", 227)
    )


# 중이염·부비동염, 천식·알레르기비염은 각각 템플릿 하나를 같이 쓴다. 문장에 only_for가 있으면 그 병일 때만 쓴다
# (앱 테스트 12-02: 만성 부비동염 아이에게 '귀 안에 물이 남을 수 있어요'가 나오던 문제).
# only_for는 병 하나('asthma') 또는 여럿(['asthma', 'rhinitis']: 둘 중 하나라도 있으면)이다.
# 보호자 입력 병명과 처방전 질병분류기호(OCR 참고 값)를 함께 본다. 어느 병인지 모르면 모든 문장을 쓴다.
CONDITION_WORDS = {
    "otitis": ("중이염", "귀"),
    "sinusitis": ("부비동", "축농"),
    "asthma": ("천식",),
    "rhinitis": ("알레르기비염", "알레르기성비염"),  # 알레르기비염만. '비염'만 있으면 OTHER_RHINITIS
    "caries": ("충치",),
    "root_canal": ("신경치료", "근관치료"),
    "atopic": ("아토피",),
}
# '귀'는 한 글자라 '귀'가 든 다른 말도 잡는다. 낱말을 맞추기 전에 아래 말을 지운다 (1묶음 검수표 '남은 일').
# 상병마스터 공식 병명에서 '귀'가 든 말을 모두 보고 정했다: 귀(ear)가 아닌 말(사마귀·기저귀·귀두·재귀열·회귀성·잎사귀)과
# 귀 병이지만 중이염이 아닌 말(귀지·귀밑샘·귀먹음·귀인두관·귀경화증·귀독성·귀뚫기·귀구더기증).
# 띄어쓰기를 지우기 전 글에서 지운다: 지운 뒤면 '현재 귀 통증'·'귀 두쪽'이 '재귀'·'귀두'가 된다 (최종 diff 검토)
EAR_LOOKALIKE_WORDS = (
    "사마귀",
    "기저귀",
    "귀지",
    "귀두",
    "재귀열",
    "회귀성",
    "잎사귀",
    "입사귀",  # 상병마스터 표기 ('입사귀와 줄기')
    "귀밑샘",
    "귀먹음",
    "귀인두관",
    "귀경화",
    "귀독성",
    "귀뚫기",
    "귀구더기",
    "방귀",  # 병명 칸에 보호자가 적는 말 ('과민대장증후군, 방귀'). 상병마스터 병명이 아니다 (#231 리뷰)
    "귀찮",
    "귀국",
    "귀엽",
    "귀여",
    "귀신",
    # '귀가 아파요'는 남겨야 하므로 집에 돌아간다는 뜻이 분명할 때만 지운다. '귀가 후'는 아래 EAR_HOME_AFTER
    "귀가해",
    "귀가했",
    "귀가한",
    "귀가하",
)
# '귀가 후 열이 나요'의 '귀가 후'만 지운다. 뒤에 한글이 이어지는 '귀가 후끈거려요'·'귀가 후벼 파듯'은 귀 증상이다 (#240 리뷰)
EAR_HOME_AFTER = re.compile(r"귀가 ?후(?:에|부터)?(?![가-힣])")


def drop_ear_lookalikes(text: str) -> str:
    """'사마귀'·'귀찮아요'·'귀가 후' 같은 말을 '|'로 지운 글 (띄어쓰기를 지우기 전에 쓴다)."""
    for w in EAR_LOOKALIKE_WORDS:
        text = text.replace(w, "|")
    return EAR_HOME_AFTER.sub("|", text)


CONDITION_CODES = {
    "otitis": ("H65", "H66"),
    "sinusitis": ("J01", "J32"),
    "sinusitis_chronic": ("J32",),
    "asthma": ("J45", "J46"),
    "rhinitis": ("J30",),
    # 치과 치료 후: 신경치료 문장(only_for root_canal)은 K04나 '신경치료'를 적었을 때만. K02만 있으면 caries라 빠진다 (#165 리뷰)
    "caries": ("K02",),
    "root_canal": ("K04",),
    "atopic": ("L20",),
}
# 알레르기인지 모르는 비염('비염'·'만성 비염'만 입력, '급성 비염'). 알레르기 전용 문장(only_for rhinitis·asthma)은 쓰지 않고
# 공통 문장만 쓴다. 급성 비염은 감기인 경우가 많다 (PR #72 리뷰). '부비동염'에는 '비염'이 들어 있지 않다.
OTHER_RHINITIS = "rhinitis_other"
# 아토피인지 모르는 피부염(기저귀·접촉성·지루 피부염·습진·두드러기). 아토피 전용 문장(only_for atopic)은 쓰지 않는다
OTHER_DERMATITIS = "dermatitis_other"
DERMATITIS_WORDS = ("피부염", "습진", "두드러기")
DERMATITIS_OTHER_CODES = ("L21", "L22", "L23", "L24", "L25", "L30", "L50")  # L21 지루 피부염은 템플릿 대신 6880
CONDITION_FAMILIES = (
    {"otitis", "sinusitis", "sinusitis_chronic"},
    {"asthma", "rhinitis", OTHER_RHINITIS},
    {"caries", "root_canal"},
    {"atopic", OTHER_DERMATITIS},
)


def conditions_of(prescription: dict) -> set[str]:
    """처방의 병명·질병분류기호로 알 수 있는 세부 병 (otitis·sinusitis·asthma·rhinitis·rhinitis_other·caries·root_canal·
    atopic·dermatitis_other). 모르면 빈 집합."""
    from app.services.guide.kdca_home_care import affirmed_fragments

    raw = prescription.get("diagnosis_user_input") or ""
    codes = [c.strip().upper() for c in str(prescription.get("diagnosis_extracted") or "").split(",")]
    raw = drop_ear_lookalikes(raw)  # '사마귀'·'기저귀'·'귀지'의 '귀'가 중이염을 켜지 않게 (위 EAR_LOOKALIKE_WORDS)
    text = "|".join(drop_other_disease_words(frag) for frag in affirmed_fragments(raw))
    by_word = {k for k, words in CONDITION_WORDS.items() if any(w in text for w in words)}
    by_code = {k for k, prefixes in CONDITION_CODES.items() if any(c.startswith(prefixes) for c in codes if c)}
    out = by_word | by_code
    if any("만성" in f and any(w in f for w in CONDITION_WORDS["sinusitis"]) for f in text.split("|")):
        out.add("sinusitis_chronic")
    if "급성비염" in text and "rhinitis" not in by_word:
        out.discard("rhinitis")  # 보호자가 '급성 비염'이라고 적었으면 OCR 기호(J30)보다 그 말을 따른다
    if "비염" in text and "rhinitis" not in out:
        out.add(OTHER_RHINITIS)
    if "atopic" not in out and (
        any(w in text for w in DERMATITIS_WORDS) or any(c.startswith(DERMATITIS_OTHER_CODES) for c in codes)
    ):
        out.add(OTHER_DERMATITIS)
    return out


def for_conditions(item: dict, conditions: set[str]) -> bool:
    only = item.get("only_for")
    if not only or not conditions:
        return True
    allowed = {only} if isinstance(only, str) else set(only)
    # 다른 갈래 조건 하나로 전용 문장이 빠지지 않도록 같은 갈래의 병을 모르면 문장을 남긴다.
    if not any(family & allowed and family & conditions for family in CONDITION_FAMILIES):
        return True
    return bool(conditions & allowed)


def narrow_template(tpl: dict, conditions: set[str]) -> dict:
    """생활 안내 템플릿에서 이번 병에 맞지 않는 only_for 문장(생활 안내·추가 위험 신호)을 뺀 사본."""
    sections = [
        {**s, "items": [i for i in s["items"] if for_conditions(i, conditions)]} for s in tpl.get("sections", [])
    ]
    warnings = {
        k: [w for w in ws if for_conditions(w, conditions)] for k, ws in tpl.get("extra_warning_signs", {}).items()
    }
    return {**tpl, "sections": sections, "extra_warning_signs": warnings}


def _merge_sections(tpls: list[dict]) -> list[dict]:
    sections: dict[str, dict] = {}
    seen_ids: set[str] = set()
    seen_texts: set[str] = set()
    for tpl in tpls:
        for sec in tpl.get("sections", []):
            target = sections.setdefault(
                sec["key"],
                {k: v for k, v in sec.items() if k != "items"} | {"items": []},
            )
            if sec.get("course_note"):
                target["course_note"] = True
            for it in sec.get("items", []):
                norm = re.sub(r"\s+", "", it["text"])
                if it["id"] not in seen_ids and norm not in seen_texts:
                    seen_ids.add(it["id"])
                    seen_texts.add(norm)
                    target["items"].append(it)
    return list(sections.values())


def _merge_extra_warnings(tpls: list[dict]) -> dict[str, list[dict]]:
    extra_warnings: dict[str, list[dict]] = {"go_to_er": [], "see_doctor": []}
    for k in extra_warnings:
        w_seen: set[str] = set()
        for tpl in tpls:
            for w in tpl.get("extra_warning_signs", {}).get(k, []):
                if w["id"] not in w_seen:
                    w_seen.add(w["id"])
                    extra_warnings[k].append(w)
    return extra_warnings


def merge_home_care_templates(groups: list[str], prescription: dict) -> dict:
    """여러 질환군(예: 감기 + 중이염)의 생활 안내 템플릿을 병합하고 중복 문장을 뺀다."""
    conds = conditions_of(prescription)
    tpls = [
        narrow_template(load(f"DATA-REF-006_{g}.json"), conds)
        for g in groups
        if g in DISEASE_GROUPS and (TEMPLATE_DIR / f"DATA-REF-006_{g}.json").exists()
    ]
    if not tpls:
        return {"template_id": "none", "sections": []}
    if len(tpls) == 1:
        return tpls[0]

    sources: dict[str, dict] = {}
    for tpl in tpls:
        sources.update(tpl.get("sources", {}))

    return {
        "template_id": "+".join(t["template_id"] for t in tpls),
        "review_status": tpls[0].get("review_status"),
        "sections": _merge_sections(tpls),
        "extra_warning_signs": _merge_extra_warnings(tpls),
        "sources": sources,
    }


def age_text(m: int) -> str:
    return f"생후 {m}개월" if m < 24 else (f"{m // 12}세" + (f" {m % 12}개월" if m % 12 else ""))


def _fmt(v: Any) -> Any:
    return int(v) if v is not None and float(v).is_integer() else v


def context_dose(m: dict) -> str | None:
    """LLM 입력의 1회 양. 1회 양이 비어 있으면 피부에 바르는 외용약(크림·연고·로션)만 '환부에 적당량'.

    전에는 1회 양이 비면 모두 '환부에 적당량'이라, 1회 양을 비워 확정한 시럽·안약·좌약도 프롬프트 규칙대로
    '바르는 약'으로 읽혔다. 그 밖의 약은 None(1회 양 모름)으로 보낸다 (화면의 dose_text와 같은 기준).
    """
    if m.get("dose_per_time") is not None:
        return f"{_fmt(m['dose_per_time'])}{m.get('unit') or ''}"
    if m.get("route") == "외용" and m.get("dosage_form") in SKIN_FORMS:
        return "환부에 적당량"
    return None


def build_context(
    child: dict, prescription: dict, medications: list[dict], references: dict[int, str], home_care_template: dict
) -> str:
    """LLM에 넣는 user 메시지. 아이 이름·생년월일·병원명·주민번호·OCR 원문은 넣지 않는다."""
    meds = []
    for m in medications:
        meds.append(
            {
                "medication_id": m["medication_id"],
                "name": m["name"],
                "dosage_form": m.get("dosage_form"),
                "route": m.get("route"),
                "dose": context_dose(m),
                "daily_count": _fmt(m.get("daily_count")),
                "as_needed": m.get("as_needed"),
                "max_daily_count": _fmt(m.get("max_daily_count")),
                "min_interval_hours": (m.get("min_interval_h") or interval_hours(m.get("usage")))
                if m.get("as_needed")
                else None,
                "total_days": _fmt(m.get("total_days")),
                "usage": m.get("usage"),
                "reference": references.get(m["medication_id"], "참조 정보 없음 → 약사 확인 안내"),
            }
        )
    items = [
        # section_title: 화면의 분류 이름. key만 보내면 LLM이 영어 key로 분류를 짐작해야 한다
        {
            "template_item_id": i["id"],
            "section": s["key"],
            "section_title": section_title(s, child["age_months"]),
            "text": i["text"],
        }
        | ({"quote": True} if i.get("quote") else {})
        for s in home_care_template.get("sections", [])
        for i in s["items"]
        if usable(i, child["age_months"])
        # 질병관리청 문서의 진료·관찰 문장은 assemble이 LLM 선택과 상관없이 넣는다. LLM은 일반 생활 안내만 고른다
        and not (str(home_care_template.get("template_id") or "").startswith("KDCA-") and s["key"] in KDCA_MUST_SHOW)
    ]
    ctx = {
        "child": {
            "age": age_text(child["age_months"]),
            "age_band": age_band(child["age_months"]),
            "weight_kg": child.get("weight_kg"),
            "allergies": child.get("allergies") or [],
        },
        "diagnosis_label_from_guardian": prescription["diagnosis_user_input"],
        "symptom_notes": prescription.get("symptom_notes"),
        # 보호자가 고른 증상 버튼 값. 병명이 없어도 증상으로 병을 짐작하지 않는다(프롬프트 규칙 그대로)
        "symptoms_picked_by_guardian": prescription.get("symptoms") or [],
        "medications": meds,
        "home_care_candidates": items,
    }
    text = json.dumps(ctx, ensure_ascii=False, indent=2)
    if re.search(r"\d{6}-[\d*]{7}", text):  # 개인정보가 섞여 들어가지 않았는지 마지막 확인
        raise ValueError("Context에 주민번호 형식이 들어 있어요")
    return text


def _json_keys(value: Any) -> set[str]:
    if isinstance(value, dict):
        return set(value) | {k for v in value.values() for k in _json_keys(v)}
    if isinstance(value, list):
        return {k for v in value for k in _json_keys(v)}
    return set()


@functools.cache
def context_field_names() -> frozenset[str]:
    """build_context가 LLM에 보내는 JSON의 키 전부. 카드 문장에 새어 나온 칸 이름을 찾는 데 쓴다
    (service.fix_internal_field_names). 목록을 따로 적지 않고 실제 입력에서 뽑아, 입력 칸이 늘면 같이 늘어난다.
    값이 있을 때만 붙는 키('quote')도 나오게 예시 값을 채운다."""
    sample = build_context(
        {"age_months": 24},
        {"diagnosis_user_input": ""},
        [{"medication_id": 1, "name": ""}],
        {},
        {"sections": [{"key": "", "title": "", "items": [{"id": "", "text": "", "quote": True}]}]},
    )
    return frozenset(_json_keys(json.loads(sample)))


# ================================================================== 3. 코드 규칙으로 채우는 부분
SLOTS = {1: ["아침"], 2: ["아침", "저녁"], 3: ["아침", "점심", "저녁"], 4: ["아침", "점심", "저녁", "자기 전"]}
SLOT_ORDER = ["아침", "점심", "저녁", "자기 전"]
SLOT_WORDS = {
    "아침": "아침",
    "점심": "점심",
    "저녁": "저녁",
    "취침": "자기 전",
    "자기전": "자기 전",
    "잠들기전": "자기 전",
}
# 복용 시점: 위에 있을수록 우선 (식후 즉시가 식후 30분보다 먼저 걸려야 한다)
TIMING_WORDS = ["식후즉시", "식후2시간", "식전30분", "식전", "수유후30분", "수유후", "식후30분", "식후"]
TIMING_LABEL = {
    "식후즉시": "식후 즉시",
    "식후2시간": "식후 2시간",
    "식전30분": "식전 30분",
    "식전": "식전",
    "수유후30분": "수유 후 30분",
    "수유후": "수유 후",
    "식후30분": "식후 30분",
    "식후": "식후",
}


def load(name: str) -> dict:
    return json.loads((TEMPLATE_DIR / name).read_text(encoding="utf-8"))


def slots_from_usage(usage: str | None, daily_count: int | None) -> list[str] | None:
    """용법 문구에 시간대 단어가 있고 그 개수가 하루 횟수와 맞으면 그 시간대를 쓴다. 아니면 None."""
    text = re.sub(r"\s", "", usage or "")
    found = {slot for word, slot in SLOT_WORDS.items() if word in text}
    slots = [s for s in SLOT_ORDER if s in found]
    return slots if slots and daily_count and len(slots) == daily_count else None


def timing_from_usage(usage: str | None) -> str | None:
    text = re.sub(r"\s", "", usage or "")
    return next((TIMING_LABEL[w] for w in TIMING_WORDS if w in text), None)


def schedule_of(m: dict) -> dict:
    n = int(m["daily_count"]) if m.get("daily_count") is not None else None
    if m.get("as_needed"):
        t, slots = "as_needed", ["필요할 때"]
    elif m.get("dosage_form") == "점안액":
        t, slots = "eye", slots_from_usage(m.get("usage"), n) or []
    elif m.get("route") == "외용":
        t, slots = "topical", slots_from_usage(m.get("usage"), n) or SLOTS.get(n or 0, [])  # noqa: C901
    else:
        t, slots = "fixed", slots_from_usage(m.get("usage"), n) or SLOTS.get(n or 0, [])
    return {
        "type": t,
        "daily_count": None if m.get("as_needed") else n,
        "max_daily_count": int(m["max_daily_count"]) if m.get("max_daily_count") else None,
        "min_interval_hours": (m.get("min_interval_h") or interval_hours(m.get("usage")))
        if m.get("as_needed")
        else None,
        "timing": None if m.get("as_needed") else timing_from_usage(m.get("usage")),
        "total_days": _fmt(m.get("total_days")),
        "slots": slots,
        "usage_original": m.get("usage"),
    }


# 피부에 바르는 제형. 처방전의 '/1개' 포장 표기로 단위를 못 정한 1회량('1')은 보이지 않는다.
# 흡입제·비강분무제는 바르는 약이 아니므로 넣지 않는다 (단위 없는 비강분무제는 dose_text가 "N번 뿌리기"로 쓴다).
SKIN_FORMS = ("크림", "연고", "로션")


def dose_text(m: dict) -> str:
    external, form, unit = m.get("route") == "외용", m.get("dosage_form"), m.get("unit")
    if m.get("dose_per_time") is None:
        # 1회량을 모르면 바르는 약만 '환부에 얇게'. 흡입제·안약·귀약·코약·좌약에 붙이지 않는다
        return "환부에 얇게" if external and form in SKIN_FORMS else "처방전 확인"
    if external and form in SKIN_FORMS and not unit:
        return "환부에 얇게"  # 약봉투의 '적당량' 크림과 같게
    if external and form in (None, "기타") and not unit:
        # 제형을 모르는 외용약(겔·외용액은 가이드 제형 목록에 없어 '기타')의 단위 없는 숫자는 보이지 않는다.
        # 바르는 약인지 짐작하지 않고 1회량을 모를 때와 같게 쓴다
        return "처방전 확인"
    if form == "비강분무제" and not unit:
        # 처방전 1회량 '2'에 단위가 없으면 '1회 2'만 보이던 문제 (앱 테스트 12-02). 코 스프레이 숫자는 뿌리는 횟수다
        # 용법이 '양쪽 콧구멍에 각 1회'면 콧구멍마다 횟수다. '1번 뿌리기'만 쓰면 한쪽만 뿌릴 수 있다 (처방 40)
        # 용법이 콧구멍마다 횟수를 적었으면 그 숫자를 쓴다. 용법이 처방 숫자보다 자세하다
        # ('1일 1회 각 콧구멍에 2회 분무' → 콧구멍마다 2번, PR #72 리뷰)
        each = each_nostril_count(m.get("usage"))
        if each:
            return f"1회 콧구멍마다 {each}번 뿌리기"
        return f"1회 {_fmt(m['dose_per_time'])}번 뿌리기"
    if form == "흡입제" and not unit and any(w in (m.get("name") or "") for w in INHALER_DEVICE_WORDS):
        # 흡입기(에보할러·터부헬러 등)의 1회량은 들이마시는 횟수다 (처방 40 벤토린에보할러 '1회 2'만 보이던 문제).
        # 네뷸라이저용 흡입액·레스퓰은 숫자가 앰플·mL일 수 있어 그대로 둔다
        return f"1회 {_fmt(m['dose_per_time'])}번 흡입"
    return f"1회 {_fmt(m['dose_per_time'])}{unit or ''}"


# 용법의 콧구멍마다 횟수. '콧구멍'(또는 '코')과 '각'이 붙어 있을 때만 본다 (PR #72 리뷰).
#   '양쪽 콧구멍에 각 1회 분무' · '1일 1회 각 콧구멍에 2회 분무' → 콧구멍마다
#   '아침·저녁 각 1회 분무' → 아님 (하루 두 번이라는 뜻)
# 프론트 frontend/src/api/doseCount.js의 EACH_NOSTRIL과 같은 규칙이다.
_EACH_NOSTRIL = re.compile(r"(?:콧구멍|코)에?\s*각\s*(\d+)\s*(?:회|번)|각\s*(?:콧구멍|코)에?\s*(\d+)\s*(?:회|번)")


def each_nostril_count(usage: str | None) -> str | None:
    """용법의 콧구멍마다 뿌리는 횟수. 없으면 None. '양쪽 콧구멍에 각 1회 분무' → '1'"""
    found = _EACH_NOSTRIL.search(usage or "")
    return (found.group(1) or found.group(2)) if found else None


# 횟수로 들이마시는 흡입기 이름 낱말 (정량흡입기·건조분말흡입기). 네뷸라이저용 '흡입액'·'레스퓰'은 넣지 않는다
INHALER_DEVICE_WORDS = ("할러", "헬러", "디스커스", "엘립타", "흡입기")


FORM_IS_LIQUID = {"시럽", "건조시럽", "현탁액", "액제"}


class AllergyRule(NamedTuple):
    """알레르기 → 약 확인 규칙 1개. caution은 그 약 카드 주의 맨 앞에 코드가 넣는 문장 ({allergy}에 입력한 알레르기)."""

    words: tuple[str, ...]  # 알레르기 입력에 든 단어
    ingredients: frozenset[str]  # 성분 key. 약 성분 key를 '/'로 나눈 성분 하나와 같아도 맞는다 (has_allergy_ingredient)
    name_words: tuple[str, ...]  # 약 이름에 든 단어
    why: str  # 약사 확인 이유 (화면 80자)
    caution: str  # 비면 주의 문장을 넣지 않는다 (확인 못 함 안내)
    heading: str = "{allergy} 알레르기"  # 이유 앞머리. 페닐케톤뇨증·불내성은 알레르기가 아니라 "{allergy}"
    notice_only: bool = False  # True: 걸린 것이 아니라 '확인 못 함' 안내 (LLM 알레르기 주의를 지우지 않는다)


# 약 성분 알레르기 → 약 확인 규칙. LLM이 판단하지 않고, 여기 적힌 짝에 맞을 때만 코드가 약사 확인을 켜고 주의 문장을 넣는다.
# 음식·첨가제 알레르기와 불내성(계란·페닐케톤뇨증·과당불내성 등)은 식약처 허가정보로 확인한다 (allergy_label_rules).
# 식약처 허가정보 기준 초안. 짝을 늘릴 때는 출처를 함께 적는다.
ALLERGY_RULES: list[AllergyRule] = [
    # 식약처 허가(아목시실린·클라불란산 제제): 베타락탐계(페니실린계, 세펨계)에 과민반응 병력이 있으면 투여하지 말 것
    AllergyRule(
        ("페니실린", "아목시실린"),
        frozenset({"amoxicillin", "amoxicillin/clavulanate"}),
        ("아목시실린", "오구멘틴"),
        "페니실린 계열 항생제예요",
        "페니실린 계열 항생제예요. {allergy} 알레르기가 있으면 먹으면 안 되는 약이라, "
        "먹이기 전에 처방한 의사나 약사에게 꼭 확인해 주세요.",
    ),
]

# 알레르기 입력을 성분으로 바꿔(merge.allergy_ingredients) 처방 약 성분과 같을 때. 계열 짝은 넣지 않는다(출처·검수 필요).
# ALLERGY_RULES 뒤에 보므로, 페니실린 규칙처럼 이미 맞은 약은 그 규칙 문장이 그대로 남는다.
SAME_INGREDIENT_RULE = AllergyRule(
    (),
    frozenset(),
    (),
    "같은 성분이 들어 있는 약이에요",
    "{allergy} 알레르기가 있다고 입력한 성분이 들어 있는 약이에요. 먹이기 전에 처방한 의사나 약사에게 꼭 확인해 주세요.",
)

# 허가정보로 확인해야 하는 알레르기인데 이 약의 허가정보(같은 제품)를 못 찾았거나 첨가제 칸이 없을 때 (약국 조제 가루약 등)
UNCHECKED_RULE = AllergyRule(
    (),
    frozenset(),
    (),
    "앱이 이 약의 첨가제를 확인하지 못했어요. 약사에게 꼭 알려 주세요.",
    "",
    heading="{allergy}",
    notice_only=True,
)
# 화면 안내(view.allergyNotice)와 생성 근거에 쓰는 문장: 앱 규칙 어디에도 맞지 않는 알레르기 입력
UNCHECKED_ALLERGY_NOTICE = "앱이 확인하지 못한 알레르기예요({allergy}). 약사에게 꼭 알려 주세요."
# 약사 확인 이유는 30자 안팎으로 짧게 쓴다: 다른 코드 이유(DUR·공식 정보 없음)와 80자 안에서 이어 붙여도 남도록.
# '먹이기 전에 약사에게 확인' 행동 문장과 허가 문장 인용은 주의 칸(아래 *_CAUTION)에 있다 (PR #88 리뷰)
LABEL_WHY = "식약처 허가정보에 금기·주의로 적혀 있어요"
SUBSTANCE_WHY = "{where}에 {substance}{i_ga} 있어요"
NAME_WHY = "{substance}{i_ga} 들어 있는 약이에요"
LABEL_CAUTION = "식약처 허가정보: “{quote}”"
SUBSTANCE_CAUTION = "이 약의 식약처 허가정보 {where}에 {substance}{i_ga} 들어 있어요. 먹이기 전에 처방한 의사나 약사에게 꼭 확인해 주세요."
NAME_CAUTION = "약 이름에 {substance}{i_ga} 들어 있어요. 먹이기 전에 처방한 의사나 약사에게 꼭 확인해 주세요."


def has_allergy_ingredient(drug_ingredient: str | None, allergy_ingredient: str | None) -> bool:
    """약 성분 key에 알레르기 성분 key가 들어 있나.

    약 key: 성분 표 key(merge.ingredient_of) 또는 허가 데이터 복합 key(service.permit_combination_ingredient,
    'acetaminophen/클로르페니라민/…'). 알레르기 key: 성분 표 key (merge.allergy_ingredients).
    두 key를 '/'로 나눈 성분 집합으로 보고, 알레르기 key의 성분이 모두 약 key에 있으면 걸린다.
    - '아목시실린'(amoxicillin) 알레르기 → 아모크라듀오(amoxicillin/clavulanate): 걸림
    - '오구멘틴'(amoxicillin/clavulanate) 알레르기 → 아모크라주(amoxicillin/clavulanate/아목시실린-클라불란산): 걸림
    - '클라불란산'(amoxicillin/clavulanate) 알레르기 → 아목시실린 단독(amoxicillin): 안 걸림
    글자 포함으로 보지 않는다. 'ibuprofen'은 'dexibuprofen' 안에 글자로 있지만 다른 성분이다 (계열 짝은 검수 후 따로).
    """
    if not drug_ingredient or not allergy_ingredient:
        return False
    return set(allergy_ingredient.split("/")) <= set(drug_ingredient.split("/"))


def allergy_entry_hits_ingredient(allergy: str, drug_ingredient: str | None) -> bool:
    """알레르기 입력 하나('타이레놀 부루펜'처럼 여러 성분도)의 성분 중 하나라도 약 성분에 들어 있나.

    알레르기 규칙(_allergy_hits)과 LLM 이유 후처리(service.drop_unsupported_allergy_reasons)가 함께 쓴다.
    """
    return any(has_allergy_ingredient(drug_ingredient, key) for key in allergy_ingredients(allergy))


def _brace_safe(text: str) -> str:
    return text.replace("{", "{{").replace("}", "}}")


def _label_rule(hit: LabelHit) -> AllergyRule:
    """허가정보 확인 결과 1개 → 그 약에 붙일 규칙 (이유·주의 문장). 허가 문장이 있으면 문장을, 없으면 물질을 보여 준다."""
    cat = hit.category
    heading = "{allergy} 알레르기" if cat.is_allergy else "{allergy}"
    sub = hit.substance or ""
    if hit.quote:
        why, caution = LABEL_WHY, LABEL_CAUTION.format(quote=_brace_safe(hit.quote))
    elif hit.where == "약 이름":
        why = NAME_WHY.format(substance=sub, i_ga=_i_ga(sub))
        caution = NAME_CAUTION.format(substance=_brace_safe(sub), i_ga=_i_ga(sub))
    else:
        why = SUBSTANCE_WHY.format(where=hit.where, substance=sub, i_ga=_i_ga(sub))
        caution = SUBSTANCE_CAUTION.format(where=hit.where, substance=_brace_safe(sub), i_ga=_i_ga(sub))
    return AllergyRule((), frozenset(), (), _brace_safe(why), caution, heading=heading)


def _med_names(m: dict) -> list[str]:
    return [n for n in (m.get("name"), m.get("name_on_prescription"), m.get("picked_ingredient")) if n]


def _label_hits(allergies: list[str], m: dict) -> tuple[list[tuple[list[str], AllergyRule]], list[str]]:
    """허가정보로 확인하는 알레르기 × 약 1개 → (걸린 (입력들, 규칙) 모두, 확인하지 못한 입력). 문장이 같은 입력은 한 묶음이다.

    확인하지 못한 입력: 약에 허가정보 조회를 했는데(allergy_facts 칸이 있음) 같은 제품 허가정보가 없거나 첨가제 칸이 없을 때.
    조회를 하지 않은 약(칸 없음, 단위 테스트 등)은 약 이름만 본다.
    """
    looked_up = ALLERGY_FACTS_KEY in m
    facts: PermitFacts | None = m.get(ALLERGY_FACTS_KEY)
    oral = m.get("route") in (None, "내복")
    drug_form = form_word(facts.item_name if facts else m.get("name"))
    names = _med_names(m)
    hits: list[tuple[list[str], AllergyRule]] = []
    unchecked: list[str] = []
    for a in allergies:
        for cat in categories_of(a):
            hit = check_medication(cat, facts, names, oral, drug_form)
            if hit:
                rule = _label_rule(hit)
                same = next((h for h, r in hits if r == rule), None)
                if same is None:
                    hits.append(([a], rule))
                elif a not in same:
                    same.append(a)
                break
            if looked_up and not facts_fully_known(facts) and (oral or not cat.oral_only) and a not in unchecked:
                unchecked.append(a)
    return hits, unchecked


def _ingredient_rule_hits(allergies: list[str], m: dict) -> list[tuple[list[str], AllergyRule]]:
    """ALLERGY_RULES(약 성분 짝, 페니실린 등) 중 이 약에 맞는 규칙."""
    out = []
    names = f"{m.get('name') or ''} {m.get('name_on_prescription') or ''}"
    for rule in ALLERGY_RULES:
        hit = [a for a in allergies if any(w in a for w in rule.words)]
        # 복합 key('amoxicillin/설박탐피복실')도 성분 하나씩 본다 (service.permit_combination_ingredient)
        in_rule = any(has_allergy_ingredient(m.get("ingredient"), key) for key in rule.ingredients)
        if hit and (in_rule or any(w in names for w in rule.name_words)):
            out.append((hit, rule))
    return out


# 여러 알레르기의 주의 문장을 이을 때 문장마다 되풀이되는 끝말. 맨 끝에 한 번만 둔다
_ASK_BEFORE = "먹이기 전에 처방한 의사나 약사에게 꼭 확인해 주세요."


def _join_cautions(cautions: list[str]) -> str:
    """주의 문장 여러 개 → 한 칸 글. 되풀이되는 '먹이기 전에 … 확인해 주세요.'는 맨 끝에 한 번만."""
    cautions = list(dict.fromkeys(c for c in cautions if c))
    if len(cautions) < 2:
        return "".join(cautions)
    parts = []
    for c in cautions:
        c = c.removesuffix(_ASK_BEFORE).strip()
        parts.append(c if c.endswith((".", "!", "?")) or not c else f"{c}.")
    return " ".join([*(p for p in parts if p), _ASK_BEFORE])


def _merge_rules(parts: list[tuple[list[str], AllergyRule]]) -> tuple[list[str], AllergyRule]:
    """한 약에 걸린 (입력들, 규칙) 여럿 → 이유와 주의를 모두 담은 하나. 하나뿐이면 그대로.

    걸린 규칙이 하나라도 있으면 '확인 못 함' 안내는 이유에만 남고, 걸린 입력(hit)에는 넣지 않는다.
    """
    if len(parts) == 1:
        return parts[0]
    main = [p for p in parts if not p[1].notice_only]
    rest = [p for p in parts if p[1].notice_only]
    first, *others = [f"{r.heading.format(allergy=', '.join(h))}: {r.why.format()}" for h, r in [*main, *rest]]
    heading, why = first.split(": ", 1)
    hits = list(dict.fromkeys(a for h, _ in (main or rest) for a in h))
    caution = _join_cautions([r.caution.format(allergy=", ".join(h)) for h, r in main])
    return hits, AllergyRule(
        (),
        frozenset(),
        (),
        _brace_safe("; ".join([why, *others])),
        _brace_safe(caution),
        heading=_brace_safe(heading),
        notice_only=not main,
    )


def _allergy_hits(allergies: list[str], medications: list[dict]) -> dict[int, tuple[list[str], AllergyRule]]:
    """알레르기 규칙에 맞는 약 → {medication_id: (걸린 알레르기 입력들, 규칙)}. 여러 규칙에 걸리면 이유와 주의를 모두 담는다.

    순서: ALLERGY_RULES(약 성분 짝) → 같은 성분(SAME_INGREDIENT_RULE) → 식약처 허가정보(첨가제·허가 문장, allergy_label_rules)
          → 약 계열·허가 품목 같은 성분(allergy_class_label) → 확인하지 못한 입력('약사에게 알려 주세요')
    알레르기 입력 하나는 먼저 맞은 규칙에만 넣는다 (같은 입력을 두 번 말하지 않는다).
    예전에는 먼저 맞은 규칙 하나만 남겨, ['이부프로펜', '과당불내성'] + 어린이부루펜시럽에서 첨가제 이유가 빠졌다.
    """
    from app.services.guide.allergy_class_label import class_rule_hits, class_unchecked

    out: dict[int, tuple[list[str], AllergyRule]] = {}
    for m in medications:
        left = list(allergies)
        found: list[tuple[list[str], AllergyRule]] = []

        def take(parts: list[tuple[list[str], AllergyRule]], left=left, found=found) -> None:
            for hit, rule in parts:
                if new := [a for a in hit if a in left]:
                    found.append((new, rule))
                    left[:] = [a for a in left if a not in new]

        take(_ingredient_rule_hits(left, m))
        if same := [a for a in left if allergy_entry_hits_ingredient(a, m.get("ingredient"))]:
            take([(same, SAME_INGREDIENT_RULE)])
        label, unchecked = _label_hits(left, m)
        take(label)
        take(class_rule_hits(left, m))
        # 첨가제와 약 계열은 서로 다른 확인이라 한 입력에 둘 다 남을 수 있다. 약 계열 안내를 뒤에 둔다
        if unchecked := [a for a in unchecked if a in left]:
            found.append((unchecked, UNCHECKED_RULE))
        if unknown_class := class_unchecked(left, m):
            found.append(unknown_class)
        if found:
            out[m["medication_id"]] = _merge_rules(found)
    return out


def allergy_flags(allergies: list[str], medications: list[dict]) -> dict[int, str]:
    """알레르기 규칙에 맞는 약 → {medication_id: 약사 확인 이유}. 규칙에 없는 조합은 추측하지 않는다."""
    return {
        mid: f"{rule.heading.format(allergy=', '.join(hit))}: {rule.why.format()}"
        for mid, (hit, rule) in _allergy_hits(allergies, medications).items()
    }


def allergy_rule_medication_ids(allergies: list[str], medications: list[dict]) -> set[int]:
    """알레르기 규칙에 걸린 약. '확인 못 함' 안내(notice_only)만 붙은 약은 걸린 것이 아니라 뺀다.

    service.drop_unsupported_allergy_reasons가 이 약들의 LLM 알레르기 이유는 근거 확인 없이 남긴다.
    '확인 못 함' 약까지 넣으면 근거 없는 LLM 이유('계란 알레르기 아이는 이 약을 피하세요')가 남는다 (PR #88 리뷰).
    """
    return {mid for mid, (_, rule) in _allergy_hits(allergies, medications).items() if not rule.notice_only}


def _fit_reason(reason: str | None) -> str:
    """약사 확인 이유를 80자(schema maxLength)에 맞춘다. 이유를 하나씩 넣고, 넘치면 '머리말: 첫 문장' → '머리말'로 줄인다
    (service._join_reasons). 예전 [:80]은 문장 중간을 잘라 '…약사에게 알려 주세'로 끝났다 (PR #152 추가 리뷰 1번)."""
    from app.services.guide import service

    # 80자는 generate_guide 끝(service.finalize_pharmacist_reasons)에서 맞춘다. 여기서는 이유를 잇기만 한다
    return service._merge_reasons(service._reason_parts(reason))


_CODE_ALLERGY = re.compile(r"([^\s:;]+) 알레르기:")
_LLM_REASON_OTHER = re.compile(r"중복|같은 성분|간격|최대|용량|나이|개월|세 미만|보관|이름|보험|기간|횟수")


def _drop_repeated_allergy_reason(code_reason: str | None, llm_reason: str | None) -> str | None:
    """코드 이유가 이미 'X 알레르기: …'로 적은 알레르기를 LLM 이유가 다시 말하기만 하면 LLM 이유를 뺀다.

    LLM 문장은 실행마다 말이 달라 같은 처방의 이유가 매번 바뀌었다(세프로질 5회 5가지). 다른 내용이 섞인 LLM 이유는 남긴다."""
    if not code_reason or not llm_reason:
        return llm_reason
    allergens = _CODE_ALLERGY.findall(code_reason)
    if any(a in llm_reason for a in allergens) and not _LLM_REASON_OTHER.search(llm_reason):
        return None
    return llm_reason


def allergy_cautions(allergies: list[str], medications: list[dict]) -> dict[int, str]:
    """알레르기 규칙에 맞는 약 → {medication_id: 주의 맨 앞에 넣을 고정 문장}. '확인 못 함' 안내는 주의 문장이 없다."""
    return {
        mid: rule.caution.format(allergy=", ".join(hit))
        for mid, (hit, rule) in _allergy_hits(allergies, medications).items()
        if rule.caution
    }


def allergy_hit_words(allergies: list[str], medications: list[dict]) -> list[str]:
    """이번 처방 약과 규칙에 걸린 알레르기 입력만. ['페니실린', '우유']에 페니실린 약만 있으면 ['페니실린']."""
    hits = [a for hit, rule in _allergy_hits(allergies, medications).values() if not rule.notice_only for a in hit]
    return list(dict.fromkeys(hits))


def is_checked_allergy(allergy: str) -> bool:
    """앱 규칙 중 하나로 확인하는 알레르기 입력인가: 약 성분 짝(페니실린), 약 성분 이름, 허가정보 분류(계란·페닐케톤뇨증 등).

    약 계열 낱말('세팔로스포린')만으로는 확인했다고 보지 않는다: 계열은 약마다 허가 원문 문장이 있을 때만 확인하므로,
    약별로 class_rule_hits가 경고 또는 '확인 못 함' 안내를 붙인다 (PR #152 리뷰).
    """
    return bool(
        any(w in allergy for rule in ALLERGY_RULES for w in rule.words)
        or allergy_ingredients(allergy)
        or categories_of(allergy)
    )


ALLERGY_APPLIED = "약 성분 규칙과 식약처 허가정보(첨가제·금기 문장)에 맞는 약에 약사 확인을 켜고, 약을 받을 때 알레르기를 알리도록 안내해요."


def allergy_applied_text(allergies: list[str]) -> str:
    """생성 근거의 알레르기 칸 설명. 앱이 확인하지 못한 입력이 있으면 그 사실을 함께 적는다."""
    unchecked = unchecked_allergies(allergies)
    if not unchecked:
        return ALLERGY_APPLIED
    return f"{ALLERGY_APPLIED} {UNCHECKED_ALLERGY_NOTICE.format(allergy=', '.join(unchecked))}"


def unchecked_allergies(allergies: list[str]) -> list[str]:
    """앱 규칙 어디에도 맞지 않는 알레르기 입력 ('우유', '새우', '집먼지진드기'). 조용히 넘기지 않고 약사에게 알리도록 안내한다.

    '망고 계란'처럼 띄어 쓴 입력에서 '계란'만 알고 '망고'를 모르면 모르는 낱말만 넣는다. 예전에는 하나만 알아도
    입력 전체를 확인한 것으로 봐서 '망고'의 안내가 빠졌다.
    """
    out: list[str] = []
    for a in allergies:
        if not a:
            continue
        out += unknown_names(a, is_checked_allergy) if is_checked_allergy(a) else [a]
    return list(dict.fromkeys(out))


def ingredient_classes(ingredient: str | None, ingredient_to_class: Mapping[str, str]) -> list[str]:
    """성분 key → 약 계열 목록 (DATA-REF-007 ingredient_to_class). 중복 없이 성분 순서대로.

    key 전체가 표에 있으면 그것만 ('amoxicillin/clavulanate' → 항생제). 없으면 '/'로 나눈 성분마다 찾는다:
    챔프콜드시럽('acetaminophen/…') → 해열제 계열 (성분 중복 주의 팁이 그대로 붙게).
    """
    if not ingredient:
        return []
    if ingredient in ingredient_to_class:
        return [ingredient_to_class[ingredient]]
    return list(dict.fromkeys(c for part in ingredient.split("/") if (c := ingredient_to_class.get(part))))


# 숫자가 고정된 일반 간격 문장 → 해당 약 계열. 처방 용법에 간격이 있으면 이 문장은 붙이지 않는다.
INTERVAL_TIP_CLASS = {"apap.interval": "antipyretic_apap", "ibu.interval": "antipyretic_ibu"}
DISEASE_GROUPS = {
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
}
GROUP_KO = {
    "cold_bronchitis": "감기·기관지염",
    "otitis_sinusitis": "중이염·부비동염",
    "enteritis": "장염",
    "dermatitis": "아토피·피부염",
    "conjunctivitis": "결막염",
    "asthma_rhinitis": "천식·알레르기비염",
    "hfmd": "수족구병",
    "tooth_extraction": "발치 후",
    "dental_trauma": "치아 외상 뒤",
    "dental_care": "치과 치료 후",
    "other": "기타",
}


def section_title(section: dict, age_m: int) -> str:
    """생활 안내 칸 이름. 나이대별 이름(title_by_band)이 있으면 그것 ('등원·외출' → 학령기·청소년은 '등교·외출')."""
    return (section.get("title_by_band") or {}).get(age_band(age_m)) or section.get("title") or ""


def has_ingredient(medications: list[dict], wanted: list[str]) -> bool:
    """처방 약 중 하나라도 wanted 성분을 담고 있는지 (복합제 'acetaminophen/…'는 '/'로 나눠 본다)."""
    keys = {k for m in medications for k in str(m.get("ingredient") or "").split("/") if k}
    return bool(keys & set(wanted))


def age_band(m: int) -> str:
    """연령대: 생활 안내의 방향을 나누는 기준 (영아 0세, 유아 1~6세, 학령기 7~12세, 청소년 13세 이상)."""
    return "영아" if m < 12 else "유아" if m < 84 else "학령기" if m < 156 else "청소년"


CLASS_KO = {
    "antipyretic_apap": "해열제",
    "antipyretic_ibu": "해열제",
    "antipyretic_dexibu": "해열제",
    "antibiotic": "항생제",
    "probiotic": "정장제",
    "antidiarrheal": "지사제",
    "antihistamine": "항히스타민제",
    "cough_expectorant": "기침·가래약",
    "topical_steroid": "스테로이드 연고",
    "eye_drop": "안약",
    # 아직 DATA-REF-007에 없는 계열이어도 미리 둔다(#223 철분제). 없으면 '챙길 것' 묶음이 '그 밖에 챙길 것'으로 맨 아래에 간다
    "iron": "철분제",
}


def _short(name: str, n: int = 18) -> str:
    """화면용 짧은 약 이름: 괄호 속 성분을 빼고 길면 자른다."""
    short = name
    while re.search(r"\([^()]*\)", short):  # '정625밀리그램(아목시실린·클라불란산(4:1))'처럼 괄호 안 괄호도 뺀다
        short = re.sub(r"\([^()]*\)", "", short)
    name = short.strip() or name
    return name if len(name) <= n else name[: n - 1] + "…"


# '토했'과 '토해'를 함께 적어도 이유에는 '구토'만 한 번 보이도록 이름과 찾을 말을 나눈다.
# 붙여 쓴 말과 조사가 붙은 말을 적는다. 따로 쓴 '열'·'토'·'입'·'피'는 SYMPTOM_ALONE이 맞춘다.
SYMPTOM_WORD_FORMS: dict[str, tuple[str, ...]] = {
    "구토": ("구토", "토했", "토해", "토하", "토함", "토할", "토를", "토도", "토한", "토가", "토나", "토사물", "토합", "토많", "분수토"),
    "입안": (
        "입안", "입속", "입술", "입맛", "입이", "입에", "입을", "입만", "입도", "입아파", "입천장", "입가", "입주변", "입주위", "입병",
    ),
    "출혈": ("출혈", "피가", "피나", "피났", "코피", "피맛", "피도", "피를", "피만", "피까지", "피흘", "피섞", "피납", "피남", "피많"),
    "부기": ("부기", "붓기", "붓", "부었", "부어", "부은", "부음", "부종", "부풀", "부웠", "부워", "부으", "부을"),
    "이 색 변화": (
        "변색", "색이 변", "색이 달라", "색이 바뀌", "색이 까매", "색이 까맣", "색이 검", "색이 누렇", "색이 누래", "색이 어두", "색이 어둡", "색이 이상",
        "색깔이 변", "색깔이 이상", "색 변화", "색변화",
    ),
    "이 빠짐": ("빠졌", "빠졋", "빠지", "빠진", "빠져", "빠질", "빠집", "빠짐"),
    "열": (
        "열이", "열나", "열났", "열남", "열도", "열은", "열을", "열만", "열까지", "열인", "열같", "열있", "열올", "열안",
        "열로", "열과", "열때", "열납", "열많", "발열", "고열", "미열", "해열", "열감", "열꽃", "열기운",
    ),
    "처짐": (
        "처짐", "처져", "처졌", "처지고", "처지는", "처지네", "처지면", "처진",
        "늘어져", "늘어졌", "늘어지고", "늘어지는", "늘어지네", "늘어지면", "늘어짐", "늘어진", "무기력",
    ),
}  # fmt: skip

# 따로 쓴 한 글자('밤에 열'·'피 조금 나요'·'토 많이 해요')는 낱말 모양으로 맞춘다. 긴 말만 적으면 뒤에 오는 말마다 빠진다
# (#240 리뷰). '집에서 피부'·'피곤'처럼 다른 낱말의 첫 글자는 맞지 않는다. '열 살'·'열 번'은 수를 세는 말이다('열 살짝'·'열 시럽'은 아니다).
SYMPTOM_ALONE: dict[str, re.Pattern[str]] = {
    "열": re.compile(
        r"(?:(?<![가-힣])|(?<=\d도))열(?![가-힣])(?! ?(?:살(?![짝살])|번(?!갈)|개|시(?![작럽트])|달(?![라아])|분(?!명)|방울))"
    ),
    "구토": re.compile(r"(?<![가-힣])토(?![가-힣])"),
    "입안": re.compile(r"(?<![가-힣])입(?![가-힣])"),
    "출혈": re.compile(r"(?<![가-힣])피(?![가-힣])(?! ?검사)"),
    # '코 막 비벼요', '코 막고 먹여요', '코가 안 막혀요', '코가 막히지는 않아요'는 맞지 않는다
    "코막힘": re.compile(
        r"(?<![가-힣])코(?:가|도|는|만)? ?(?:(?:너무|많이|좀|꽉|자주|자꾸|계속|조금|살짝|심하게|완전히) ?)*"
        r"막(?:히(?!지|진|질)|[혀혔혓힘힌힐힙])"
    ),
    # '소변이 묽어요', '항문 주변이 물처럼', '변이 묽지 않아요'는 맞지 않는다
    "설사": re.compile(
        r"(?:묽은|물 ?같은) ?(?:대?변(?![화명경])|똥|응가)|물(?:똥|응가)"
        r"|(?:(?<![소주])변|똥|응가)(?:이|가|도|은|는|을|를)? ?(?:(?:너무|많이|좀|자꾸|계속|조금) ?)?"
        r"(?:묽(?!지|진|질)|물처럼|물 ?같)"
    ),
    # '쳐져'를 낱말 목록에 넣으면 '펼쳐져', '겹쳐져'도 처짐이 되고, '힘 없'은 '코막힘 없어요'에 걸린다
    "처짐": re.compile(
        r"(?<![가-힣])(?:축?쳐(?:[져졌졋짐진]|지[고는네면])|(?:힘|기력)(?:이|도|은)? ?(?:(?:너무|하나도|많이|전혀|좀) ?)?없)"
        r"|기운(?:이|도|은)? ?(?:(?:너무|하나도|많이|전혀|좀) ?)?(?:없|빠[져졌진])"
    ),
}

# 증상 낱말이 다른 말 안에서 잡히지 않게, 맞추기 전에 그 말을 지운다.
# 수족구병 '침'이 특이사항 '기침'에 걸려 '증상(침)과 관련 있어요'가 나왔다 (실제 가이드 눈 확인).
# '아토피가'·'두피가'의 '피가', '흡입이'의 '입이', '고막 파열이'의 '열이'도 같은 문제다.
SYMPTOM_LOOKALIKE_WORDS = {
    "침": ("기침", "아침", "침대"),  # '어제 아침부터'·'침대에서' (#231 리뷰)
    "출혈": ("아토피", "두피", "표피", "커피"),
    "입안": ("흡입", "주입", "투입", "삽입", "옷을 입", "옷 입"),
    "구토": ("토마토", "토요일", "토끼", "(토)"),
    # '노란색 콧물' 등을 빼기 위해 색 이름을 지우므로 '이가 노란색으로 변했어요'도 같이 빠진다.
    "이 색 변화": ("노란색", "누런색", "초록색", "녹색", "연두색", "빨간색", "흰색", "갈색", "안색", "혈색", "피부색"),
    "열": ("파열", "치열", "구개열", "균열", "계열"),
    # '뒤처지는'은 뒤처짐, '근처진료'는 '근처'다. '감기 기운', '중이염 기운'은 병 기미, '약 기운'은 약효를 말한다
    "처짐": (
        "뒤처",
        "근처",
        "열 기운",
        "열기운",
        "감기 기운",
        "감기기운",
        "몸살 기운",
        "몸살기운",
        "오한 기운",
        "오한기운",
        "독감 기운",
        "독감기운",
        "폐렴 기운",
        "폐렴기운",
        "염 기운",
        "염기운",
        "약 기운",
        "약기운",
        "해열제 기운",
        "해열제기운",
    ),
    "귀": EAR_LOOKALIKE_WORDS,
}


def _symptom_hit(word: str, symptoms: str) -> bool:
    for w in SYMPTOM_LOOKALIKE_WORDS.get(word, ()):
        symptoms = symptoms.replace(w, "|")
    if word == "귀":
        symptoms = EAR_HOME_AFTER.sub("|", symptoms)
    if word in SYMPTOM_ALONE and SYMPTOM_ALONE[word].search(symptoms):
        return True
    return any(form in symptoms for form in SYMPTOM_WORD_FORMS.get(word, (word,)))


def _i_ga(word: str) -> str:
    """받침이 있으면 '이', 없으면 '가'."""
    c = word[-1]
    return "이" if "가" <= c <= "힣" and (ord(c) - 0xAC00) % 28 else "가"


def pick_focus_points(
    group: str | list[str],
    age_m: int,
    med_classes: dict[str, list[str]],
    symptoms: str,
    focus_tpl: dict,
    common_only_if_relevant: bool = False,
    conditions: set[str] | None = None,
) -> list[dict]:
    """오늘의 관리 포인트 최대 3개 (생활 관리만). 점수 = 기본 순서 + 처방 약 계열(+2) + 보호자 입력 증상(+3).
    각 포인트에 '왜 이 아이에게 이것을 골랐는지'(reason_for_child)를 코드가 적는다.

    common_only_if_relevant: 공통 항목은 처방 약 계열·입력 증상이 맞을 때만 쓴다.
    질병관리청 원문 생활 안내가 있는 병(다래끼 등)에 열 자료의 관찰 문장('축 늘어지는지')이 끼던 문제 (앱 테스트 12-02).
    conditions: conditions_of(처방). 생활 안내처럼 only_for가 맞지 않는 포인트는 뺀다 (충치만인데 신경치료 포인트, #165 리뷰).
    """
    groups_map = focus_tpl.get("groups", {})
    target_groups = [group] if isinstance(group, str) else group
    own: list[tuple[dict, bool]] = []
    seen_own: set[str] = set()
    for g in target_groups:
        for it in groups_map.get(g, []):
            if it["id"] not in seen_own:
                seen_own.add(it["id"])
                own.append((it, False))
    common = [(it, True) for it in groups_map.get("common", [])]
    scored = []
    for idx, (it, is_common) in enumerate(own + common):
        if not usable(it, age_m) or not for_conditions(it, conditions or set()):
            continue
        score, reasons = -idx * 0.01, []
        hit_sym = [k for k in it.get("symptom_keywords", []) if _symptom_hit(k, symptoms)]
        if hit_sym:
            score += 3
            reasons.append(f"보호자가 입력한 증상({', '.join(hit_sym)})과 관련 있어요")
        hit_med = list(dict.fromkeys(CLASS_KO.get(c, c) for c in it.get("boost_classes", []) if med_classes.get(c)))
        if hit_med:
            score += 2
            joined = "·".join(hit_med)
            reasons.append(f"오늘 처방에 {joined}{_i_ga(joined)} 있어 함께 챙기면 좋아요")
        if not reasons:
            if is_common and common_only_if_relevant:
                continue
            primary_group = target_groups[0] if target_groups else "other"
            reasons.append(
                "모든 아이에게 공통으로 안내하는 항목이에요"
                if is_common
                else f"{GROUP_KO.get(primary_group, primary_group)} 관리 수칙에 있는 항목이에요"
            )
        scored.append((score, it, " · ".join(reasons)))
    scored.sort(key=lambda x: -x[0])
    return [
        {
            "id": it["id"],
            "title": it["title"],
            "why": it["why"],
            "actions": it["actions"][:3],
            "reason_for_child": why_child,
            "source": it["source"],
            "_needs_review": it.get("needs_review", False),
        }
        for _, it, why_child in scored[:3]
    ]


# 생활 안내·관리 포인트·약 팁도 청소년 본인 말투로 바꾼다 (view.build_life·build_med_tips). 위에서부터 차례로 바꾼다.
# '먹다'로 맞춘다 ('먹이세요' → '먹으세요'). 질병관리청 원문 인용(kdca.*)은
# 공공누리 제4유형(변경금지)이라 view에서 바꾸지 않는다.
# 아이 행동을 시키는 말('만지지 않게 하세요')은 본인에게 하는 말('만지지 마세요')로 바꾼다 (#171 리뷰).
# 사실을 말하는 문장('어린이 부비동염의 위험 요인')과 주어가 사람이 아닌 문장('온도가 바뀌지 않게 하세요')은 그대로 둔다.
TEEN_GUIDE_WORDS = [
    # 먹다
    ("먹이는 걸", "먹는 걸"),
    ("물을 많이 먹이고 가벼운 식사를 주세요", "물을 많이 마시고 가벼운 식사를 하세요"),
    ("먹이지 마세요", "먹지 마세요"),
    ("먹이지 않아요", "먹지 않아요"),
    ("먹여 주세요", "먹으세요"),
    ("먹이세요", "먹으세요"),
    ("먹여서", "먹어서"),
    ("먹여야", "먹어야"),
    ("먹이기 ", "먹기 "),
    ("먹일 ", "먹을 "),
    ("굶긴다고", "굶는다고"),
    ("물을 평소보다 자주 조금씩 주세요", "물을 평소보다 자주 조금씩 마시세요"),
    ("물을 주세요", "물을 마시세요"),
    ("물이나 음료를 주세요", "물이나 음료를 마시세요"),
    ("차가운 음식을 주세요", "차가운 음식을 드세요"),
    ("쉬는 시간을 충분히 주세요", "충분히 쉬세요"),
    # 본인 행동
    ("조심하게 해 주세요", "조심하세요"),
    ("아이 혼자 쓰게 해 주세요", "혼자 쓰세요"),
    ("따로 쓰게 해 주세요", "따로 쓰세요"),
    ("씻게 해 주세요", "씻으세요"),
    ("쉬게 해 주세요", "쉬세요"),
    ("안정을 취하게 해 주세요", "안정을 취하세요"),
    ("아이를 혼자 두지 마세요", "혼자 있지 마세요"),
    ("아이가 많이 힘들어하면", "많이 힘들면"),
    ("아픈 아이와 입을 맞추는", "다른 사람과 입을 맞추는"),
    ("아이가 쓴 장난감과 물건은", "쓰던 물건은"),
    ("챙겨 주세요", "챙기세요"),
    ("입혀 주세요", "입으세요"),
    ("발라 주세요", "바르세요"),
    ("씻겨 주세요", "씻으세요"),
    ("씻어 주세요", "씻으세요"),
    ("채워 주세요", "채우세요"),
    ("지켜 주세요", "지키세요"),
    ("닦아 주세요", "닦으세요"),
    ("깎아 주세요", "깎으세요"),
    ("줄여 주세요", "줄이세요"),
    ("받아 주세요", "받으세요"),
    ("눌러 주세요", "누르세요"),
    ("흔들어 주세요", "흔들어서 쓰세요"),
    ("물어봐 주세요", "물어보세요"),
    ("빨아 주세요", "빨아야 해요"),
    ("써 주세요", "쓰세요"),
    ("해 주세요", "하세요"),
    # 아이 행동을 시키는 말 → 본인에게 하는 말 ('해 주세요 → 하세요' 뒤에 본다)
    ("만지지 않게 하세요", "만지지 마세요"),
    ("비비지 않게 하세요", "비비지 마세요"),
    ("씹지 않게 하세요", "씹지 마세요"),
    ("보지 않게 하세요", "보지 마세요"),
    ("타지 않게 하세요", "타지 마세요"),
    ("쓰지 않게 하세요", "쓰지 마세요"),
    ("하지 않게 하세요", "하지 마세요"),
    ("풀지 않게 하세요", "풀지 마세요"),
    ("따로 쓰게 하세요", "따로 쓰세요"),
    ("취하게 하세요", "취하세요"),
]


# 목록에 없는 '먹이다' 꼴: 검수 문서(drug_refs.json)·코드 금기 문장은 보호자 말투라 약 카드에 '먹이지 않아요'가 남았다.
# 모음으로 시작하는 어미 앞은 '먹으-'('먹이면' → '먹으면'), 나머지는 '먹-'으로 바꾼다. 위 목록을 먼저 본 뒤에 쓴다.
TEEN_FEED = [
    (re.compile(r"먹여"), "먹어"),  # 먹여요·먹여도·먹여야·먹여서
    (re.compile(r"먹였"), "먹었"),
    (re.compile(r"먹이(?=[면세시라니])"), "먹으"),  # 먹이면·먹이세요·먹이라는
    (re.compile(r"먹인(?=[\s.,·)]|$)"), "먹은"),
    (re.compile(r"먹일(?=[\s.,·)]|$)"), "먹을"),
    (re.compile(r"먹이(?=[지는기거고다])"), "먹"),  # 먹이지·먹이는·먹이기·먹이거나·먹이고·먹이다
]


def for_teen_guide(text: str) -> str:
    """보호자 말투 → 청소년 본인 말투 (생활 안내·관리 포인트·약 팁·약 카드)."""
    for a, b in TEEN_GUIDE_WORDS:
        text = text.replace(a, b)
    for pattern, repl in TEEN_FEED:
        text = pattern.sub(repl, text)
    return text


KDCA_MUST_SHOW = (
    "see_doctor",
    "observe",
)  # kdca_home_care.RESERVED와 같은 칸 (문서당 RESERVED_MAX개까지는 후보 단계에서 정함)


def assemble(  # noqa: C901
    child: dict,
    prescription: dict,
    medications: list[dict],
    llm: LLMGuideOutput | None,  # noqa: C901
    disease_group: str,
    home_care_template: dict,
    rule_flags: dict[int, str] | None = None,
    record: dict | None = None,
    llm_label: str = "LLM",
    disease_groups: list[str] | None = None,
) -> dict:
    """LLM 결과와 DB·템플릿을 합쳐 guide_content(JSON Schema v0.3)를 만든다. llm=None이면 fallback."""
    common, tips = load("DATA-REF-006_common.json"), load("DATA-REF-007_med_tips.json")
    focus_tpl = load("DATA-REF-006_focus.json") if (TEMPLATE_DIR / "DATA-REF-006_focus.json").exists() else {}
    conds = conditions_of(prescription)
    focus_tpl = {
        **focus_tpl,
        "groups": {
            g: [it for it in its if for_conditions(it, conds)] for g, its in focus_tpl.get("groups", {}).items()
        },
    }
    rule_flags = dict(rule_flags or {})
    # 알레르기 규칙 이유를 앞에 둔다 (화면에 80자까지만 보이므로 가장 중요한 것을 먼저)
    for mid, why in allergy_flags(child.get("allergies") or [], medications).items():
        rule_flags[mid] = "; ".join(r for r in (why, rule_flags.get(mid)) if r)
    age_m = child["age_months"]
    # 증상 버튼 값 + 특이사항 글. 관리 포인트 순서·생성 근거에만 쓰고 병을 짐작하지 않는다
    symptom_picks = list(prescription.get("symptoms") or [])
    symptoms = ", ".join([*symptom_picks, *filter(None, [(prescription.get("symptom_notes") or "").strip()])])
    used: dict[str, set] = {}  # 출처 id → 어디에 쓰였는지
    review_count = 0

    def use(src: str, purpose: str, needs_review: bool = False) -> None:
        nonlocal review_count
        used.setdefault(src, set()).add(purpose)
        review_count += 1 if needs_review else 0

    # ---------- 약 카드 (복약 안내)
    by_id = {x.medication_id: x for x in (llm.medications if llm else [])}
    meds_out: list[dict] = []
    med_classes: dict[str, list[str]] = {}
    class_med_names: dict[str, list[str]] = {}
    class_as_needed_names: dict[str, list[str]] = {}  # 계열별 필요할 때 먹는 약 이름 (하루 최대 횟수 팁 묶음용)
    rx_interval: dict[str, bool] = {}  # 약 계열 → 그 계열 약 모두 처방 용법에 간격이 있는지
    rx_as_needed: dict[str, bool] = {}  # 약 계열 → 그 계열 약 중 필요할 때 먹는 처방이 있는지
    for m in medications:
        x = by_id.get(m["medication_id"])
        need = (x.pharmacist_check_needed if x else True) or m["medication_id"] in rule_flags
        # 코드 규칙 이유(처방전·약봉투 불일치 등)를 앞에, LLM 이유(알레르기·성분 중복 등)를 뒤에 둔다. 같은 말은 한 번만.
        llm_reason: str | None
        if x is None:
            llm_reason = "자동 설명을 만들지 못했어요"
        else:
            llm_reason = x.pharmacist_check_reason if x.pharmacist_check_needed else None
        llm_reason = _drop_repeated_allergy_reason(rule_flags.get(m["medication_id"]), llm_reason)
        reason_parts = [
            part.strip()
            for chunk in (rule_flags.get(m["medication_id"]), llm_reason)
            if chunk
            for part in chunk.split(";")
            if part.strip()
        ]
        reason = "; ".join(dict.fromkeys(reason_parts))
        cautions = x.cautions if x else ([m["pharmacy_caution"]] if m.get("pharmacy_caution") else [])
        meds_out.append(
            {
                "medication_id": m["medication_id"],
                "name": m["name"],
                "dosage_form": m.get("dosage_form") or "기타",
                "route": m.get("route") or "내복",
                "dose_text": dose_text(m),
                "schedule": schedule_of(m),
                "purpose": x.purpose if x else "처방받은 약이에요",
                "how_to_give": x.how_to_give if x else ["처방전과 약봉투에 적힌 대로 먹이거나 사용하세요."],
                "cautions": cautions,
                "common_side_effects": x.common_side_effects if x else [],
                "storage": m.get("storage") or (x.storage if x else None),  # 약봉투 보관법이 있으면 그것이 우선
                "pharmacist_check": {"needed": bool(need), "reason": (_fit_reason(reason) or None) if need else None},
            }
        )
        has_gap = bool(m.get("min_interval_h") or interval_hours(m.get("usage")))
        for cls in ingredient_classes(m.get("ingredient"), tips["ingredient_to_class"]):
            med_classes.setdefault(cls, []).append(_short(m["name"], 12))
            class_med_names.setdefault(cls, []).append(m["name"])  # 함께 챙길 것 묶음용 원래 이름(화면이 줄인다)
            if m.get("as_needed"):
                class_as_needed_names.setdefault(cls, []).append(m["name"])
            rx_interval[cls] = rx_interval.get(cls, True) and has_gap
            rx_as_needed[cls] = rx_as_needed.get(cls, False) or bool(m.get("as_needed"))
        if m.get("has_pharmacy_info"):
            use("PHARMACY_BAG", "약 설명")

    # ---------- 이번 약과 함께 챙길 것 (약 이야기는 모두 여기로: 복약/생활 경계)
    with_med, seen = [], set()

    def add_tip(item: dict, src_purpose: str = "약 계열 팁", medicines: list[str] | None = None) -> None:
        """medicines: 이 팁이 해당하는 이번 처방 약 이름(계열·제형 팁). 화면이 '어느 약 이야기인지' 묶어 보인다 (웹 검증 A7)."""
        if rx_interval.get(INTERVAL_TIP_CLASS.get(item["id"], "")):
            return  # 처방 용법에 간격이 있으면 숫자 고정 간격 문장은 빼고, 처방 숫자(필요시 안내·복용법 표)만 보여 준다

        # 계열이 달라도 같은 문장(예: 이부프로펜·덱시부프로펜의 '같은 종류' 팁)은 한 번만.
        # 이미 넣은 문장이면 해당 약 이름만 더한다.
        if item["id"] in seen or item["text"] in seen:
            for t in with_med:
                if medicines and t["text"] == item["text"] and "medicines" in t:
                    t["medicines"] = list(dict.fromkeys([*t["medicines"], *medicines]))
            return
        if usable(item, age_m):
            seen.update((item["id"], item["text"]))
            tip = {"template_item_id": item["id"], "text": item["text"]}
            if medicines:
                tip["medicines"] = list(dict.fromkeys(medicines))
            with_med.append(tip)
            use(item["source"], src_purpose, item.get("needs_review", False))

    for cls in med_classes:
        for item in tips["classes"].get(cls, []):
            # 하루 최대 횟수가 든 해열제 문장(apap·ibu.interval, dexibu.max)은 필요할 때 먹는 처방에만.
            # 정해진 횟수(하루 3번)로 먹는 처방에 붙으면 상한까지 먹여도 된다고 읽힐 수 있다 (#159 리뷰).
            # 정해진 처방은 복용법 칸의 처방 숫자를 따른다.
            if item.get("only_as_needed") and not rx_as_needed.get(cls):
                continue
            # 같은 계열에 정해진 횟수로 먹는 약이 함께 있어도, 하루 최대 횟수 문장에는 필요할 때 먹는 약 이름만 붙인다
            # (타이레놀 하루 3번 + 세토펜 열날 때 → '하루 5회'가 타이레놀에도 해당하는 것처럼 보이지 않게, #222 리뷰).
            names = class_as_needed_names[cls] if item.get("only_as_needed") else class_med_names[cls]
            add_tip(item, medicines=names)
    liquid_meds = [m["name"] for m in medications if m.get("dosage_form") in FORM_IS_LIQUID]
    if liquid_meds:
        for item in tips["dosage_form_tips"]["liquid"]:
            add_tip(item, medicines=liquid_meds)
    for item in tips["classes"]["common"]:
        add_tip(item)

    # ---------- 생활 안내 (집에서 돌보기): 템플릿에 있는 id만, 약 관련 문장(kind=medication)은 복약 쪽으로 보낸다
    all_items = [(s_, i) for s_ in home_care_template.get("sections", []) for i in s_["items"]]
    item_index = {i["id"]: (s_, i) for s_, i in all_items if usable(i, age_m)}
    excluded_by_age = sum(
        1 for _, i in all_items if not i.get("disabled") and i.get("source") != "TODO_SOURCE" and not usable(i, age_m)
    )
    picks = llm.home_care_picks if llm else [LLMHomeCarePick(template_item_id=k) for k in item_index]
    sections: dict[str, dict] = {}
    for p in picks:
        if p.template_item_id not in item_index:
            continue  # 템플릿 밖 문장은 버린다
        s_, i = item_index[p.template_item_id]
        if i.get("kind") == "medication":
            add_tip(i, "약 관련 안내")
            continue
        sec = sections.setdefault(s_["key"], {"key": s_["key"], "title": section_title(s_, age_m), "items": []})
        # 질병관리청 원문 인용(quote) 문장은 고치지 않고 덧붙이지도 않는다 (공공누리 제4유형 변경금지)
        note = None if i.get("quote") else p.personal_note
        sec["items"].append({"template_item_id": i["id"], "text": i["text"], "personal_note": note})
        use(i["source"], "생활 안내", i.get("needs_review", False))
    # 질병관리청 원문의 '병원에 가야 할 때'·'아이 상태 살펴보기' 칸 문장은 LLM이 고르지 않아도 넣는다 (2026-12-21 실험 D).
    # 위험 신호처럼 코드가 보장한다: LLM은 10개만 고르는데 발열 문서의 탈수 진료 문장이 14번째 후보라 빠졌다. 문장은 원문 그대로
    if str(home_care_template.get("template_id") or "").startswith("KDCA-"):
        picked_ids = {x["template_item_id"] for sec in sections.values() for x in sec["items"]}
        must = [
            (s_, i)
            for s_ in home_care_template.get("sections", [])
            if s_["key"] in KDCA_MUST_SHOW
            for i in s_["items"]
            if i["id"] in item_index and i["id"] not in picked_ids
        ]
        # 이 칸은 LLM 후보에서 뺐으므로 모두 넣는다 (예전에는 LLM이 고른 진료 문장까지 3개를 채웠다: 크루프 경과 문장이 자리를 차지)
        for s_, i in must:
            sec = sections.setdefault(s_["key"], {"key": s_["key"], "title": section_title(s_, age_m), "items": []})
            sec["items"].append({"template_item_id": i["id"], "text": i["text"], "personal_note": None})
            use(i["source"], "생활 안내", i.get("needs_review", False))
    # 회복 경과 칸(course_note 표시)에는 '보통'의 기간이 아이마다 다를 수 있다는 것과 다시 진료받을 때를 코드가 붙인다
    course_note = common.get("course_note")
    for s_ in home_care_template.get("sections", []):
        if course_note and s_.get("course_note") and s_["key"] in sections:
            sections[s_["key"]]["items"].append(
                {"template_item_id": course_note["id"], "text": course_note["text"], "personal_note": None}
            )
            use(course_note["source"], "생활 안내", course_note.get("needs_review", False))

    # ---------- 오늘의 관리 포인트 (생활 관리 3개, 코드가 고름)
    # 기본 가이드(LLM 실패)는 원문이 4문장뿐이라 공통 관찰 문장('축 늘어지는지')을 그대로 둔다
    kdca_quotes = llm is not None and str(home_care_template.get("template_id") or "").startswith("KDCA-")
    focus = pick_focus_points(  # 여러 질환군이면 모두에서 고른다 (#171 리뷰: 대표 하나만 넘겨 감기 것만 나왔다)
        disease_groups or disease_group,
        age_m,
        med_classes,
        symptoms,
        focus_tpl,
        kdca_quotes,
        conditions_of(prescription),
    )
    for f in focus:
        use(f["source"], "관리 포인트", f.pop("_needs_review"))

    # ---------- 위험 신호·나이별 주의 (템플릿 복사)
    # 공통 → 생활 안내 템플릿의 추가 문장 → 병별 위험 신호(DATA-REF-008, 질환군과 따로 병명·기호로 찾음) 순서
    by_disease = disease_warning_signs(prescription, age_m)
    warning = {}
    for k in ("go_to_er", "see_doctor"):
        # 공통 위험 신호도 나이 조건(min_months·max_months)에 맞는 것만 (예: 3개월 미만 발열 문장은 영아에게만)
        candidates = [
            *common["warning_signs"][k],
            *home_care_template.get("extra_warning_signs", {}).get(k, []),
            *by_disease[k],
        ]
        ws = list({w["id"]: w for w in candidates if usable(w, age_m)}.values())
        warning[k] = [w["text"] for w in ws]
        for w in ws:
            use(w["source"], "위험 신호", w.get("needs_review", False))
    # 약에 대한 나이별 주의(해열제 양은 몸무게 기준 등)는 그 성분 약이 이번 처방에 있을 때만 붙인다
    age_items = [
        a
        for a in common["age_notes"]
        if a["min_months"] <= age_m <= a["max_months"]
        and a["source"] != "TODO_SOURCE"
        and (not a.get("only_with_ingredients") or has_ingredient(medications, a["only_with_ingredients"]))
    ]
    for a in age_items:
        use(a["source"], "나이별 주의", a.get("needs_review", False))
    # 밤·주말 진료 안내: 위험 신호 카드 아래에 붙는다 (질병관리청 「소아 발열 대처법」의 진료 경로)
    care_access = [c for c in common.get("care_access", []) if usable(c, age_m)]
    for c in care_access:
        use(c["source"], "진료 안내", c.get("needs_review", False))

    # ---------- 생성 근거: 아이 정보가 가이드에 어떻게 쓰였는지 (모두 코드가 사실대로 적음)
    weight = child.get("weight_kg")
    allergies = child.get("allergies") or []
    prn = sum(1 for m in medications if m.get("as_needed"))
    personalization = [
        {
            "factor": "나이",
            "value": f"{age_text(age_m)} ({age_band(age_m)})",
            "applied": f"나이에 맞는 생활 안내만 골랐어요 (나이 조건으로 {excluded_by_age}개 제외). 나이별 주의 {len(age_items)}개를 붙였어요.",
        },
        {
            "factor": "체중",
            "value": f"{weight}kg" if weight else "입력 안 됨",
            "applied": "약 용량은 처방 그대로이며 체중으로 다시 계산하지 않아요. 해열제 양은 몸무게에 맞춰 정해요.",
        },
        {
            "factor": "알레르기",
            "value": ", ".join(allergies) if allergies else "없음",
            "applied": allergy_applied_text(allergies),
        },
        {
            "factor": "보호자 입력 증상",
            "value": symptoms or "입력 안 됨",
            "applied": "증상과 관련된 관리 포인트를 먼저 보여 줘요."
            if symptoms
            else "증상을 입력하면 관련된 관리 포인트를 먼저 보여 줘요.",
        },
        {
            "factor": "처방 약",
            "value": f"{len(medications)}종" + (f" (필요할 때 쓰는 약 {prn}종)" if prn else ""),
            "applied": "약 계열에 맞는 팁을 붙이고, 관리 포인트 순서에 반영했어요.",
        },
    ]
    rec = record or {}
    basis = {
        "documents": rec.get("documents", []),
        "diagnosis_codes": rec.get("diagnosis_codes", []),
        "cross_check": rec.get(
            "cross_check", {"done": False, "mismatch_count": 0, "summary": "처방전·약봉투 교차 확인을 거치지 않았어요"}
        ),
        "personalization": personalization,
    }

    # ---------- 검증 정보와 출처
    verification = {
        "generated_by": llm_label if llm else "기본 가이드 (AI 설명 없이 템플릿과 처방 정보만 사용)",
        "template_review": home_care_template.get("review_status") or common.get("review_status", "확인 안 됨"),
        "needs_review_count": review_count,
        "checks": [
            "약 이름·용량·횟수·일수는 처방 그대로 넣었어요 (AI가 바꿀 수 없음)",
            "생활 안내는 질병관리청 국가건강정보포털 원문 문장을 고치지 않고 골랐어요 (원문 밖 문장은 버림)"
            if str(home_care_template.get("template_id", "")).startswith("KDCA-")
            else "생활 안내는 출처가 있는 템플릿 문장에서만 골랐어요 (템플릿 밖 문장은 버림)",
            "위험 신호와 나이별 주의는 AI를 거치지 않고 템플릿에서 그대로 넣었어요",
            basis["cross_check"]["summary"],
        ],
    }
    all_src = {
        **disease_warning_table()["sources"],
        **home_care_template.get("sources", {}),
        **common["sources"],
        **tips["sources"],
        **focus_tpl.get("sources", {}),
        "PHARMACY_BAG": {"title": "약봉투의 약국 복약 안내 (조제 약국 작성, OCR로 읽음)", "url": None},
    }
    sources = [
        {"id": k, "title": all_src[k]["title"], "url": all_src[k].get("url"), "used_for": ", ".join(sorted(v))}
        for k, v in used.items()
        if k in all_src and k != "TODO_SOURCE"
    ]

    guide = {
        "schema_version": "0.3",
        "prescription_id": prescription["prescription_id"],
        "generated_at": dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).isoformat(timespec="seconds"),
        "status": "ok" if llm else "fallback",
        "child": {
            "age_text": age_text(age_m),
            "age_months": age_m,
            "age_band": age_band(age_m),
            "weight_kg": weight,
            "allergies": allergies,
        },
        "diagnosis_label": prescription["diagnosis_user_input"],
        "disease_group": disease_group,
        "symptom_notes": (prescription.get("symptom_notes") or "").strip() or None,
        "symptoms": symptom_picks,
        "summary": llm.summary
        if llm
        else f"{age_text(age_m)} 아이의 오늘 처방 약 {len(medications)}가지와 집에서 챙길 것을 정리했어요.",
        "focus_points": focus,
        "medications": meds_out,
        "with_this_medicine": with_med,
        "home_care": {
            "template_id": home_care_template.get("template_id", "none"),
            "sections": list(sections.values()),
        },
        "warning_signs": warning,
        "age_notes": [a["text"] for a in age_items],
        "care_access": [c["text"] for c in care_access],
        # 진료 안내에 붙은 바깥 링크 (질병관리청 원문이 안내하는 응급의료포털 E-Gen). 앱은 위치를 받지 않는다
        "care_links": [c["link"] for c in care_access if c.get("link")],
        "basis": basis,
        "verification": verification,
        "disclaimer": DISCLAIMER,
        "sources": sources,
    }
    # 처방 횟수·간격과 다른 숫자의 일반 팁·카드 문장을 숨긴다 (처방 숫자가 우선)
    from app.services.guide.rx_tips import guard as guard_rx_tips

    return guard_rx_tips(guide, medications, load("DATA-REF-007_med_tips.json"), ingredient_classes)


# ================================================================== 4. 호출 + 재시도 + fallback
# call_llm(system, user): JSON 문자열 또는 dict를 돌려주는 함수. 실패하면 ValueError(LLMCallError 포함)를 낸다.
CallLLM = Callable[[str, str], str | dict[str, Any]]


def _shorten(text: str, limit: int) -> str:
    """limit자 안으로. 문장 끝('요.' 등)에서 자를 수 있으면 거기서, 아니면 잘라서 '…'."""
    if len(text) <= limit:
        return text
    cut = text[:limit]
    end = max(cut.rfind(". "), cut.rfind("요."), cut.rfind("다."))
    return cut[: end + 2].strip() if end >= limit // 2 else text[: limit - 1] + "…"


PARSE_FIX_ROUNDS = 3  # 목록 자르기 → 글자 수 줄이기. 한 번 더는 여유


def parse_llm_output(raw: str | dict) -> LLMGuideOutput:
    """LLM 답 → LLMGuideOutput. 글자 수를 넘긴 칸은 줄이고, 목록 개수를 넘긴 칸은 앞에서부터 최대 개수만 받는다.

    다른 형식 오류(빠진 칸·잘못된 타입)는 그대로 ValidationError — generate()가 다시 시도한다.
    한 문장이 몇 글자 길거나 부작용을 4개 이상 적었다고 가이드 전체를 fallback으로 버리지 않기 위해서다.
    (목록은 프롬프트가 중요한 것부터 쓰게 하므로 앞에서부터 남긴다. 2026-12-01 부작용 7개로 fallback 나던 문제)
    """
    data = json.loads(raw) if isinstance(raw, str) else raw
    # 목록 개수를 넘기면 Pydantic이 목록 안 항목을 검사하지 않고 멈춘다. 그래서 목록을 자른 뒤 다시 검사하면
    # 남은 항목의 글자 수 초과가 그제야 나온다 → 검사·고치기를 몇 번 되풀이한다 (PR #65 리뷰)
    for attempt in range(PARSE_FIX_ROUNDS + 1):
        try:
            return LLMGuideOutput.model_validate(data)
        except ValidationError as e:
            errors = e.errors()
            fixable = errors and all(err["type"] in ("string_too_long", "too_long") for err in errors)
            if not fixable or attempt == PARSE_FIX_ROUNDS:
                raise
            if attempt == 0:
                data = json.loads(json.dumps(data))  # 원본은 바꾸지 않는다
            for err in errors:
                _fix_length(data, err)
    raise AssertionError("unreachable")  # pragma: no cover


def _fix_length(data: dict, err: Mapping[str, Any]) -> None:
    """오류 하나를 고친다. 앞에서 잘려 나간 위치면 건너뛴다 (IndexError 방지)."""
    *path, last = err["loc"]
    node: Any = data
    for key in path:
        if not _has(node, key):
            return
        node = node[key]
    if not _has(node, last):
        return
    limit = err["ctx"]["max_length"]
    where = ".".join(map(str, err["loc"]))
    if err["type"] == "too_long":  # 목록 개수 초과
        node[last] = node[last][:limit]
        logger.warning("LLM 답의 %s가 %d개를 넘어 앞의 %d개만 썼어요", where, limit, limit)
    else:
        node[last] = _shorten(node[last], limit)
        logger.warning("LLM 답의 %s가 %d자를 넘어 줄였어요", where, limit)


def _has(node: Any, key: Any) -> bool:
    if isinstance(node, list):
        return isinstance(key, int) and 0 <= key < len(node)
    return isinstance(node, dict) and key in node


def with_addon(tpl: dict, addon: dict) -> dict:
    """주 템플릿에 덧붙임 템플릿의 칸·위험 신호·출처를 더한다. template_id는 주 템플릿 것을 그대로 쓴다."""
    warnings = {k: list(v) for k, v in tpl.get("extra_warning_signs", {}).items()}
    for k, ws in addon.get("extra_warning_signs", {}).items():
        warnings.setdefault(k, []).extend(ws)
    return {
        **tpl,
        "sections": [*tpl.get("sections", []), *addon.get("sections", [])],
        "extra_warning_signs": warnings,
        "sources": {**tpl.get("sources", {}), **addon.get("sources", {})},
        "addon_template_ids": [*tpl.get("addon_template_ids", []), addon["template_id"]],
    }


def generate(
    call_llm: CallLLM,
    child: dict,
    prescription: dict,
    medications: list[dict],
    references: dict[int, str],
    disease_group: str,
    rule_flags: dict[int, str] | None = None,
    retries: int = 1,
    record: dict | None = None,
    llm_label: str = "LLM",
    addons: tuple[str, ...] = (),
    disease_groups: list[str] | None = None,
) -> dict:
    """가이드 1건 생성. 동기 함수이므로 FastAPI에서는 anyio.to_thread.run_sync로 부른다.

    call_llm(system, user) -> str(JSON) 또는 dict. 실서비스는 llm_client.call_haiku를 넣는다.
    LLM 호출이 실패하거나 답이 형식에 맞지 않으면 retries번 다시 시도하고, 그래도 안 되면 fallback 가이드를 돌려준다.

    child: 자녀 프로필(birth_date 포함). 나이는 prescription["prescription_date"](처방일, 없으면 오늘) 기준으로 다시 계산한다.
    medications·rule_flags·references·record: merge_documents() 결과 (S-04에서 보호자가 확정한 것).
    llm_label: 가이드의 '검증 정보'에 적을 생성 방식 (예: "Claude Haiku (claude-haiku-5-5)").
    addons: 주 템플릿 위에 덧붙일 템플릿 이름 (service.decide_group, 예: dental_sedation). 주 질환군이 other면 쓰지 않는다.
    """
    child = prepare_child(child, prescription.get("prescription_date"))
    active_groups = [
        g
        for g in (disease_groups or [disease_group])
        if g in DISEASE_GROUPS and (TEMPLATE_DIR / f"DATA-REF-006_{g}.json").exists()
    ]
    # 생활 안내 범위 (화면 lifeScope): 병명·확인한 기호가 있는지, 그에 맞는 자료가 있는지 (2026-12-21)
    has_diagnosis = bool(
        (prescription.get("diagnosis_user_input") or "").strip() or prescription.get("diagnosis_extracted")
    )
    if not active_groups:
        disease_group = "other"  # 다래끼·변비·수두 등 템플릿이 없는 질환
        tpl = kdca_home_care_template(prescription, child["age_months"])
        if tpl is None and not has_diagnosis:
            # 병명을 모를 때는 고른 증상에 맞는 질병관리청 원문만 쓴다. 증상으로 병을 짐작하지 않는다
            tpl = kdca_symptom_template(prescription.get("symptoms"), child["age_months"])
        if has_diagnosis:
            life_scope = "disease" if tpl else "no_data"
        else:
            life_scope = "symptom" if tpl else "unknown"
        tpl = tpl or {"template_id": "none", "sections": []}
    else:
        life_scope = "disease"
        disease_group = active_groups[0]
        tpl = merge_home_care_templates(active_groups, prescription)
        for name in addons:
            tpl = with_addon(tpl, narrow_template(load(f"DATA-REF-006_{name}.json"), conditions_of(prescription)))
    user = build_context(child, prescription, medications, references, tpl)
    ids = {m["medication_id"] for m in medications}
    out: LLMGuideOutput | None = None
    for attempt in range(retries + 1):
        try:
            raw = call_llm(SYSTEM_PROMPT, user)
            parsed = parse_llm_output(raw)
            got = [x.medication_id for x in parsed.medications]
            if set(got) != ids or len(got) != len(ids):
                raise ValueError(f"약 목록이 처방과 다름: 받은 {sorted(got)}, 처방 {sorted(ids)}")
            out = parsed
            break
        except (ValidationError, ValueError, json.JSONDecodeError) as e:
            logger.warning("가이드 LLM 시도 %d/%d 실패: %s", attempt + 1, retries + 1, e)
    if out is None:
        logger.warning("LLM 답을 쓰지 못해 기본 가이드(fallback)로 만들어요")
        if str(tpl.get("template_id") or "").startswith("KDCA-"):
            tpl = fallback_template(tpl) or {"template_id": "none", "sections": []}
    guide = assemble(
        child,
        prescription,
        medications,
        out,
        disease_group,
        tpl,
        rule_flags,
        record,
        llm_label,
        disease_groups=active_groups or None,
    )
    # disease: 질환 템플릿·질병관리청 병 문서 / no_data: 병명은 있으나 맞는 자료 없음 / symptom: 병명 없이 증상 문서만 /
    # unknown: 병명·확인한 기호 모두 없음. 기본 가이드(LLM 실패)라 원문 인용이 적거나 없어도 범위는 그대로 둔다(다시 만들면 채워짐)
    guide["life_scope"] = life_scope
    guide["life_symptoms"] = symptom_coverage(prescription.get("symptoms"), tpl) if not has_diagnosis else []
    return guide


def symptom_coverage(symptoms: list[str] | None, tpl: dict) -> list[dict]:
    """병명 없이 고른 증상마다 공식 생활 안내 자료가 있는지 (2026-12-21 실험 C). 화면이 증상별 안내 범위를 보여 준다.

    열, 설사, 변비는 증상 문서가, 구토, 발진은 그 증상에 맞게 고른 문장이 후보에 들어갔을 때만 출처를 적는다."""
    used = tpl.get("sources") or {}
    out = []
    for s in symptoms or []:
        key = f"KDCA-{SYMPTOM_DOCS[s]}" if s in SYMPTOM_DOCS else None
        if s in picked_symptom_quotes():
            key = next(
                (
                    source
                    for section in tpl.get("sections", [])
                    for i in section["items"]
                    if (source := picked_quote_source(s, i["id"], i["text"]))
                ),
                None,
            )
        out.append({"symptom": s, "source": key if key in used else None})
    return out
