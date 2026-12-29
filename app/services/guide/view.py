"""가이드 결과(generator v0.3)를 프론트 화면 형식으로 바꾼다.

프론트(frontend/src/components/rx/guide.jsx)가 읽는 키를 맨 위에 둔다.
    schedule  : [{"slot": "아침", "items": [["세파클러", "4.2mL", "5일"], ...]}, ...]  → Schedule
    asNeeded  : "세토펜: 필요할 때 1회 5mL. ..." (없으면 "")                           → Schedule 아래 한 줄
    howTo     : [{"name", "how", "note", ...}]                                         → HowTo
                기존 화면용: name·how·note
                약별 복용법 표: dose·perDay·days·timing·asNeeded (없으면 화면이 일정표에서 찾아서 필요시 약이 비었다)
                카드 윗부분: shortName·purpose·dose·when·keyPoint
                자세히 보기: steps·cautions·sideEffects·storage·pharmacistCheck·sourceNote·form
    life      : [문장, ...]  생활 습관만 (집에서 돌보기 + 관리 포인트). 약 이야기는 없음      → LifeTips
    medTips   : [문장, ...]  이번 약과 함께 챙길 것 (약 계열 팁)                          → 새 칸 (FE에서 추가)
    allergyNotice : "약을 받을 때 약사에게 계란 알레르기가 있다고 알려 주세요." (없으면 "") → 약 카드 위 (FE에서 추가)
    danger    : [문장, ...]                                                              → DangerSignals
    ageNotes  : [문장, ...]  나이별 주의. 위험 신호와 같은 문장(same_as_warning)은 뺀다        → AgeNotes
    careAccess: [문장, ...]  밤·주말·공휴일 진료 경로 (예전 가이드는 [])                      → DangerSignals 아래
그 밖에 title·summary·disclaimer·sources를 두고,
원래 결과 전체는 detail에 넣어 둔다 (챗봇·근거 화면에서 쓸 수 있게).
"""

from __future__ import annotations

import functools
import re
from typing import Any

from app.services.diagnosis_code_names import diagnosis_code_names
from app.services.diagnosis_input import clean_diagnosis
from app.services.dose_slots import SLOT_ORDER
from app.services.guide.generator import (
    CLASS_KO,
    UNCHECKED_ALLERGY_NOTICE,
    for_teen_guide,
    load,
    unchecked_allergies,
)
from app.services.guide.kdca_doc_map import SYMPTOM_DOCS
from app.services.guide.kdca_home_care import PROGNOSIS, SEE_DOCTOR_DO, picked_quote_source, picked_symptom_quotes
from app.services.guide.merge import interval_range_text

# 화면 형식을 바꾸면 올린다. 저장된 가이드가 예전 버전이면 조회할 때 detail로 다시 만든다(prescriptions.guide_response).
# fe-3: life에서 약 팁을 빼고 medTips로 나눔, allergyNotice 추가
# fe-4: ageNotes·careAccess·careLinks 추가, checklist 4개까지
# fe-5: 오늘 체크리스트(checklist)를 뺌
# fe-6: 청소년 가이드 약 카드(howTo)도 본인 말투로 (모양은 같고 글만 바뀜, 저장된 예전 화면을 다시 만들게 올림)
# fe-7: 식약처 허가 원문 요약으로 설명한 약은 '약사 확인' 경고 대신 출처 안내(sourceNote)로 보여 줌
# fe-8: medTipGroups 추가 — 함께 챙길 것을 약 계열·제형별로 묶어 어느 약 이야기인지 보여 줌 (웹 검증 A7, #222)
# fe-9: lifeScope 추가(병명 미확인·자료 부족 구분), 병명 모름이면 title null, 생활 안내에서 위험 신호와 같은 문장을 뺌 (#227)
# fe-10: 위험 신호와 같은 문장을 8칸으로 자르기 전에 뺌, lifeContext(확인된 정보·확인되지 않은 정보·증상별 자료 범위),
#        lifeObserve(병명 모를 때 아이 상태 살펴보기 카드), 생활 안내 8칸 안에 진료·관찰 문장 자리를 먼저 둠 (생활 안내 품질 개선)
# fe-11: 질병관리청 원문의 진료·관찰 문장을 생활 안내에서 빼 lifeSafety로 따로, 근거가 불확실하거나 할 일이 없는 원문 문장은
#        생활 안내에 보이지 않음(curate), 관찰 카드 이유는 열을 고른 때만 (생활 안내 품질 개선 ⑧S)
# fe-12: lifeContext에 확인한 질병분류기호와 보호자가 적은 글(written)을 따로 보여 줌, 기호만 확인한 질환 안내도 lifeContext를 줌,
#        기간 문장이 없으면 회복 경과의 '위 기간은 …'을 뺌
# fe-13: 구토, 발진도 증상 자료가 있고, 그 증상에 맞게 고른 문장이 저장된 때만 안내가 있다고 보임
VIEW_SCHEMA_VERSION = "fe-13"

# 식약처 허가 원문 요약(검수 문서 없음)으로 설명한 약에 생성 단계가 붙이는 약사 확인 이유.
# 원문(unreviewed_drug_reference.UNREVIEWED_REASON)·짧은 모양(service.UNREVIEWED_REASON_SHORT)·묶음 글의 근거
# ('확인 필요: 식약처 원문 요약', 짧으면 '원문 요약')를 모두 알아본다. 생성·저장 값(detail)은 그대로 둔다.
SOURCE_NOTE = "식약처 허가 문서를 쉽게 풀어 쓴 내용이에요."
_SOURCE_REASON = re.compile(r"^식약처 허가 문서를 쉽게 풀어 쓴")
_SOURCE_DETAILS = {"식약처 원문 요약", "원문 요약"}
_NEEDS_CHECK_HEAD = "확인 필요: "
MAX_LIFE = 8


def short_name(name: str, n: int = 18) -> str:
    """괄호 속 성분·규격을 빼고, 길면 자른다. 예: '세파클러건조시럽(내복)/60(1)mL/병' → '세파클러건조시럽'."""
    base = re.split(r"[(/]", name, maxsplit=1)[0].strip() or name
    return base if len(base) <= n else base[: n - 1] + "…"


def _dose(dose_text: str) -> str:
    return dose_text.removeprefix("1회 ").strip()


def _days(schedule: dict) -> str | None:
    days = schedule.get("total_days")
    return f"{days}일" if days else None


def build_schedule(medications: list[dict]) -> list[dict]:
    """시간대(아침·점심·저녁·자기 전)마다 그때 먹는 약을 모은다. 필요시 약은 여기 넣지 않는다."""
    by_slot: dict[str, list[list[str]]] = {s: [] for s in SLOT_ORDER}
    for m in medications:
        s = m["schedule"]
        if s["type"] == "as_needed":
            continue
        item = [short_name(m["name"]), _dose(m["dose_text"])]
        days = _days(s)
        if days:
            item.append(days)
        for slot in s.get("slots") or []:
            if slot in by_slot:
                by_slot[slot].append(item)
    return [{"slot": slot, "items": items} for slot, items in by_slot.items() if items]


def build_as_needed(medications: list[dict]) -> str:
    """필요할 때 먹는 약 안내 한 줄. 여러 개면 줄바꿈으로 잇는다."""
    lines = []
    for m in medications:
        s = m["schedule"]
        if s["type"] != "as_needed":
            continue
        text = f"{short_name(m['name'])}: 필요할 때만 {m['dose_text']}."
        interval_range = interval_range_text(s.get("usage_original"))
        if s.get("min_interval_hours") and interval_range:  # 인쇄된 범위를 줄이지 않는다
            text += f" 다음 번까지 {interval_range}시간 띄워 주세요."
        elif s.get("min_interval_hours"):
            text += f" 다음 번까지 {s['min_interval_hours']}시간 넘게 띄워 주세요."
        if s.get("max_daily_count"):
            text += f" 하루 {s['max_daily_count']}번을 넘기지 마세요."
        lines.append(text)
    return "\n".join(lines)


def how_to_facts(m: dict) -> dict[str, Any]:
    """약별 복용법 표의 칸(1회 복용량·하루·기간)과 먹는 때. 값이 없으면 ''(화면에서 '—')."""
    s = m["schedule"]
    as_needed = s["type"] == "as_needed"
    dose = "" if m["dose_text"] == "처방전 확인" else _dose(m["dose_text"])
    if as_needed:
        per_day = f"최대 {s['max_daily_count']}번" if s.get("max_daily_count") else ""
        timing = ""  # '필요할 때' 표시가 따로 붙는다
    else:
        per_day = f"{s['daily_count']}번" if s.get("daily_count") else ""
        timing = " ".join(t for t in ("·".join(s.get("slots") or []), s.get("timing") or "") if t)
    return {"dose": dose, "perDay": per_day, "days": _days(s) or "", "timing": timing, "asNeeded": as_needed}


def _teen_card(m: dict) -> dict:
    """청소년 가이드 약 카드의 보호자 말투('먹이지 않아요')를 본인 말투로. 저장된 가이드(detail)는 그대로 둔다.

    검수 문서·코드 금기 문장은 보호자용이라, 생활 안내만 바꾸던 때는 한 화면에 두 말투가 섞였다
    (111건 평가 청소년 가이드 145개 중 95개). 처방 숫자(dose_text·schedule)는 바꾸지 않는다.
    """
    check = m.get("pharmacist_check") or {}
    return {
        **m,
        "purpose": for_teen_guide(m["purpose"]) if m.get("purpose") else m.get("purpose"),
        "how_to_give": [for_teen_guide(t) for t in m.get("how_to_give") or []],
        "cautions": [for_teen_guide(t) for t in m.get("cautions") or []],
        "common_side_effects": [for_teen_guide(t) for t in m.get("common_side_effects") or []],
        "storage": for_teen_guide(m["storage"]) if m.get("storage") else m.get("storage"),
        "pharmacist_check": {**check, "reason": for_teen_guide(check["reason"])} if check.get("reason") else check,
    }


def split_source_note(reason: str | None) -> tuple[str | None, str | None]:
    """약사 확인 이유 → (경고로 보여 줄 나머지 이유, 출처 안내).

    식약처 허가 원문 요약으로 설명했다는 이유는 확인할 문제가 아니라 출처라서 경고 상자에서 빼고 출처 안내로 옮긴다.
    알레르기·연령 금기 같은 다른 이유는 그대로 경고로 남긴다. 다른 이유가 없으면 나머지는 None.
    """
    if not reason:
        return reason, None
    found = False
    groups = []
    for group in reason.split(" / "):
        kept = []
        for part in group.split("; "):
            if _SOURCE_REASON.match(part.strip()):
                found = True
                continue
            if part.startswith(_NEEDS_CHECK_HEAD):
                items = part.removeprefix(_NEEDS_CHECK_HEAD).split(", ")
                rest = [i for i in items if i.strip() not in _SOURCE_DETAILS]
                if len(rest) != len(items):
                    found = True
                    if not rest:
                        continue
                    part = _NEEDS_CHECK_HEAD + ", ".join(rest)
            kept.append(part)
        if kept:
            groups.append("; ".join(kept))
    if not found:
        return reason, None
    return (" / ".join(groups) or None), SOURCE_NOTE


def build_how_to(medications: list[dict], teen: bool = False) -> list[dict]:
    out = []
    for m in medications:
        if teen:
            m = _teen_card(m)
        how = " ".join([m["purpose"].rstrip(".") + "."] + list(m.get("how_to_give") or []))
        notes = list(m.get("cautions") or [])
        check = m.get("pharmacist_check") or {}
        reason, source_note = split_source_note(check.get("reason") if check.get("needed") else None)
        if reason:
            notes.append(f"약사 확인 필요: {reason}")
        out.append(
            {
                # 예전 화면용 (그대로 둠)
                "name": m["name"],
                "how": how.strip(),
                "note": " ".join(notes),
                # 약별 복용법 표: 1회 양·하루·기간·먹는 때·필요시
                **how_to_facts(m),
                # 약 카드 자세히 보기용 — 화면이 이 값이 있으면 이것을 보여 줘요
                "purpose": m.get("purpose"),
                "steps": list(m.get("how_to_give") or []),
                "cautions": list(m.get("cautions") or []),
                "sideEffects": list(m.get("common_side_effects") or []),
                "storage": m.get("storage"),
                "pharmacistCheck": reason,
                # 식약처 허가 원문 요약으로 설명한 약의 출처 안내. 경고가 아닌 일반 문구로 보여 줘요 (없으면 None)
                "sourceNote": source_note,
                "form": m.get("dosage_form"),
                "route": m.get("route"),
            }
        )
    return out


def _unique(texts: list[str]) -> list[str]:
    seen: set[str] = set()
    out = []
    for t in texts:
        if t and t not in seen:
            seen.add(t)
            out.append(t)
    return out


def _is_teen(guide: dict) -> bool:
    return (guide.get("child") or {}).get("age_band") == "청소년"


# 생활 안내와 따로 보여 주는 칸: 진료가 필요한 때·아이 상태 살피기 (질병관리청 원문 갈래, kdca_home_care.RESERVED)
RESERVED_LIFE_KEYS = ("see_doctor", "observe")
OBSERVE_FOCUS_ID = "common.focus.observe"

# 질병관리청 원문 인용 문장 중 생활 안내에 보이지 않는 것 (원문은 고칠 수 없어 문장째 뺀다. 팀이 검토한 템플릿 문장은 그대로)
# - 근거가 확실하지 않다고 원문 스스로 말하거나, 다른 지침과 다를 수 있는 돌봄(크루프 찬 공기·증기, 폐렴 '논란이 있으나 … 두드리는 것')
#   → 생활 안내에 보이지 않는다. 생활 안내는 '하면 좋은 일' 목록이라 원문을 그대로 실으면 권하는 말로 읽힌다.
#   크루프 찬 공기 문장은 권하는 말과 주의('심한 경우 … 기도 수축을 유발할 수 있으므로 주의')가 한 문장이라 주의만 떼어
#   실을 수 없고(공공누리 제4유형 변경금지), 그 주의는 찬 공기를 쐴 때만 필요한 말이다. 진료 조건은 lifeSafety·위험 신호에 남는다 (#243 리뷰)
#   하지 말라·효과가 없다고 알려 주는 문장은 남긴다 (기저귀피부염 '베이비 파우더는 … 흡입할 위험이 있으므로 권하지 않습니다',
#   감기 '식염수로 코를 세척하는 것은 효과가 없거나 근거가 불명확하며 …')
#   '근거 없이 …하면 위험하다'도 돌봄의 근거가 없다는 말이 아니라 함부로 하지 말라는 주의라 남긴다 (아토피 '정확한 근거 없이 제한하면 영양 결핍 …')
UNCERTAIN_CARE = re.compile(
    r"근거(는|가)? ?(없(?!이)|부족|불명확|불충분|확실하지)|증거(는|가)? (없|부족)|도움이 된다고 하나|논란|입증되지|확실하지 않|증기|차가운 공기|찬 공기"
)
ADVISES_AGAINST = re.compile(r"권하지 않|하지 마|하지 않는 것이 좋|효과가 없")
# - 회복 경과·입원 비율 설명(kdca_home_care.PROGNOSIS, 예전 가이드에는 진료 칸으로 저장됨)
# ('할 일이 없는 설명'을 말끝으로 거르는 규칙은 넣지 않았다: 질병관리청 문서 39개에서 생활 안내 후보 370개 중 220개를 걸러
#  다래끼의 더운 찜질 안내까지 모두 빠졌다. 2026-12-22 실험 ⑧S 검증)


def curate(text: str, item_id: str, safety: bool = False) -> str:
    """질병관리청 원문 문장을 보일지: 'show' | 'hide'(가이드 자료에는 남고 화면에는 보이지 않음).
    safety: 진료·관찰 칸 문장. 진료 조건은 뺄 수 없으므로 회복 경과·입원 비율 설명만 뺀다."""
    if not item_id.startswith("kdca."):
        return "show"
    if PROGNOSIS.search(text) and not SEE_DOCTOR_DO.search(text):
        return "hide"
    if not safety and UNCERTAIN_CARE.search(text) and not ADVISES_AGAINST.search(text):
        return "hide"
    return "show"


def build_life_safety(guide: dict) -> list[str]:
    """질병관리청 원문의 진료·관찰 칸 문장 (lifeSafety). 생활 안내 8칸과 따로라 생활 안내 자리를 차지하지 않는다.
    위험 신호와 같은 말은 위험 신호 쪽에만 둔다. 개수는 자르지 않는다 (문서당 kdca_home_care.RESERVED_MAX개로 이미 정해진다)."""
    out: list[str] = []
    for sec in (guide.get("home_care") or {}).get("sections") or []:
        if sec.get("key") not in RESERVED_LIFE_KEYS:
            continue
        for i in sec.get("items") or []:
            t = i["text"]
            if curate(t, str(i.get("template_item_id") or ""), safety=True) != "show":
                continue
            if not _in_danger(t, guide) and not any(_similar(t, o) for o in out):
                out.append(t)
    return out


# 회복 경과 칸에 붙는 공통 문장(DATA-REF-006_common course_note)의 첫 문장과, 그 문장이 가리키는 '기간'. 나이('6개월 미만')는 기간이 아니다
COURSE_NOTE_ID = "common.course.varies"
_PERIOD_LEAD = re.compile(r"^위 기간은[^.!?]*[.!?]\s*")
_PERIOD = re.compile(
    r"\d+\s*(?:~\s*\d+\s*)?(?:시간|일|주|개월|달|년)(?!\s*(?:미만|이하|이상\s*(?:아이|아기|어린이)))|며칠|일주일|하루\s*정도|[한두세]\s*(?:달|주)"
)


def _life_text(item: dict[str, Any], teen: bool) -> str:
    kdca = str(item.get("template_item_id") or "").startswith("kdca.")
    return item["text"] if (not teen or kdca) else for_teen_guide(item["text"])


def _drop_orphan_period(shown: list[str], guide: dict[str, Any], teen: bool) -> list[str]:
    """같은 칸에 기간 문장이 화면에 없으면 '위 기간은 보통의 경우라 …'만 뺀다. 뒤의 '나아지지 않거나 … 다시 진료를 받으세요'는 남긴다."""
    for sec in (guide.get("home_care") or {}).get("sections") or []:
        items = sec.get("items") or []
        note = next((_life_text(i, teen) for i in items if i.get("template_item_id") == COURSE_NOTE_ID), None)
        if note not in shown:
            continue
        others = [_life_text(i, teen) for i in items if i.get("template_item_id") != COURSE_NOTE_ID]
        if not any(_PERIOD.search(t) and any(s.startswith(t) for s in shown) for t in others):
            shown = [t for s in shown if (t := _PERIOD_LEAD.sub("", s) if s == note else s)]
    return shown


def build_life(guide: dict, skip_focus: frozenset[str] = frozenset()) -> list[str]:
    """생활 습관: 집에서 돌보기 → 관리 포인트 행동 순서로, 겹치지 않게 MAX_LIFE개까지.

    진료·관찰 칸(RESERVED_LIFE_KEYS)은 lifeSafety로 따로 보여 주므로 넣지 않는다. 원문 문장 중 curate가 뺀 것도 넣지 않는다
    (LLM이 고른 문장 밖에서 새로 채우지 않는다). skip_focus: 따로 카드로 보여 주는 관리 포인트 id (lifeObserve).

    기본 가이드(LLM 실패)에 질병관리청 원문이 있으면 관리 포인트의 관찰 문장이 먼저다. 원문은 LLM이 고른 것이 아니라
    앞에서부터 넣은 문장이라, '축 늘어지는지' 같은 관찰 문장이 뒤로 밀리지 않게 한다."""
    teen = _is_teen(guide)
    texts: list[str] = []
    for sec in (guide.get("home_care") or {}).get("sections") or []:
        if sec.get("key") in RESERVED_LIFE_KEYS:
            continue
        for i in sec.get("items") or []:
            note = (i.get("personal_note") or "").strip()
            item_id = str(i.get("template_item_id") or "")
            if curate(i["text"], item_id) != "show":
                continue
            base = _life_text(i, teen)
            texts.append(f"{base} ({note})" if note else base)
    focus = [
        for_teen_guide(a) if teen else a
        for f in guide.get("focus_points") or []
        if f.get("id") not in skip_focus
        for a in f.get("actions") or []
    ]
    template_id = str((guide.get("home_care") or {}).get("template_id") or "")
    focus_first = guide.get("status") == "fallback" and template_id.startswith("KDCA-")
    texts = [*focus, *texts] if focus_first else [*texts, *focus]
    kept: list[str] = []
    for t in texts:
        # 위험 신호와 같은 말은 자르기 전에 뺀다 (잘린 뒤에 빼면 8칸이 비어 남는다)
        if t and not _in_danger(t, guide) and not any(_similar(t, k) for k in kept):
            kept.append(t)
    return _drop_orphan_period(kept[:MAX_LIFE], guide, teen)


def _has_symptom_quote(guide: dict[str, Any], symptom: str, shown: set[str] | None) -> bool:
    """저장된 원문 중 그 증상에 맞는 문장이 있는지. 기본 가이드는 화면에 보이는 문장만 센다."""
    sn = SYMPTOM_DOCS.get(symptom)
    for sec in (guide.get("home_care") or {}).get("sections") or []:
        for i in sec.get("items") or []:
            if shown is not None and i["text"] not in shown:
                continue
            item_id = str(i.get("template_item_id") or "")
            if sn and item_id.startswith(f"kdca.{sn}."):
                return True
            if picked_quote_source(symptom, item_id, i["text"]):
                return True
    return False


def _confirmed_codes(guide: dict[str, Any]) -> str:
    """'S0253 치아의 파절'. 가까운 위 분류의 이름이면 그 기호를 함께 쓴다. basis의 기호는 확인하지 않은 것도 있어, 병명 없이
    질환·자료 없음 범위로 정해진 가이드(기호를 확인해야만 그렇게 된다)에서만 부른다."""
    out = []
    for n in diagnosis_code_names(",".join((guide.get("basis") or {}).get("diagnosis_codes") or [])):
        via = f"{n.official_name_code} " if n.official_name_code not in (None, n.code) else ""
        out.append(f"{n.code} ({via}{n.official_name})" if n.official_name else n.code)
    return ", ".join(out)


def build_life_context(guide: dict[str, Any], scope: str, title: str | None) -> dict[str, Any] | None:
    """병명이 확인되지 않았거나 자료가 없을 때 생활 안내 위에 보여 줄 '지금 확인된 정보' (모두 저장된 사실만, 새 안내 문장 없음).

    known: [{label, value}] — 나이·처방 약 수·병명(no_data)·확인한 질병분류기호·고른 증상. unknown: 확인되지 않은 것 이름.
    written: 보호자가 기저질환·과거 병력·추가 증상 메모에 적은 글 그대로(없으면 None). 이 글로 병명·증상을 판단하지 않으므로 known에 넣지 않는다.
    적은 글만으로 현재 증상이 확인됐다고 보지 않는다. 질환 안내(disease)는 병명 없이 기호만 확인했을 때만 준다.
    symptoms: [{symptom, hasGuide, hasDoc}] — hasGuide: 이 가이드에 그 증상의 질병관리청 증상 문서 안내가 들어갔는지
    (generator.symptom_coverage). hasDoc: 그 증상의 검토된 문서나 따로 고른 원문이 있는지.
    기본 가이드(fallback)는 원문이 빠질 수 있어, 그 증상의 문장이 실제로 화면에 나갈 때만 hasGuide다. hasGuide가 없어도
    '자료가 없다'가 아니다 (화면이 hasDoc으로 나눠 말한다). 질환 안내(disease)는 증상 문서가 아니라 확인한 기호로 자료를 골라
    증상별 자료 범위를 말할 것이 없으므로 빈 배열이다. 고른 증상은 known에 그대로 남는다 (#243 리뷰)."""
    codes = _confirmed_codes(guide) if not title and scope in ("disease", "no_data") else ""
    if scope == "disease" and not codes:
        return None
    written = (guide.get("symptom_notes") or "").strip() or None
    child = guide.get("child") or {}
    meds = guide.get("medications") or []
    picked = guide.get("symptoms") or []
    known = [{"label": "나이", "value": child.get("age_text")}] if child.get("age_text") else []
    if meds:
        known.append({"label": "처방 약", "value": f"{len(meds)}가지"})
    if title:
        known.append({"label": "병명", "value": title})
    if codes:
        known.append({"label": "질병분류기호", "value": codes})
    if picked:
        known.append({"label": "고른 증상", "value": ", ".join(picked)})
    unknown = [] if title else ["병명"]
    if not picked and not title and scope != "disease":
        unknown.append("선택한 증상" if written else "증상")
    return {
        "known": known,
        "unknown": unknown,
        "written": written,
        "symptoms": [] if scope == "disease" else _symptom_guides(guide, scope),
    }


def _symptom_guides(guide: dict[str, Any], scope: str) -> list[dict]:
    picked = guide.get("symptoms") or []
    picked_quotes = picked_symptom_quotes()
    covered = {c["symptom"] for c in guide.get("life_symptoms") or [] if c.get("source")}
    shown = None
    if picked and guide.get("status") == "fallback":
        shown = {*build_life(guide, _observe_skip(guide)), *build_life_safety(guide)}
    if "life_symptoms" not in guide and (scope == "symptom" or shown is not None):
        # 예전(#227) 가이드에는 열, 설사, 변비 문서만 있었다
        covered = set(SYMPTOM_DOCS)

    out = []
    for s in picked:
        has_guide = s in covered
        if has_guide and (shown is not None or s in picked_quotes):
            has_guide = _has_symptom_quote(guide, s, shown)
        out.append({"symptom": s, "hasGuide": has_guide, "hasDoc": s in SYMPTOM_DOCS or s in picked_quotes})
    return out


def build_life_observe(guide: dict[str, Any], scope: str) -> dict[str, Any] | None:
    """병명을 모르거나 자료가 없거나 생활 안내 칸이 비었을 때: 공통 관리 포인트 '아이 상태 살펴보기'(DATA-REF-006_focus common, 출처 KDCA_FEVER)를
    제목·이유와 함께 한 카드로 보여 준다. 예전에는 이유 없이 행동 한 줄만 '관리 포인트'로 남았다(나머지는 위험 신호와 같아 빠짐).
    위험 신호와 같은 행동은 빼고, 위험 신호 카드로 이어 준다(화면). 새 문장은 만들지 않는다."""
    # 병명 모름·자료 없음, 또는 생활 안내 칸이 비었을 때(기본 가이드라 원문 인용을 뺀 경우)만
    sections = (guide.get("home_care") or {}).get("sections") or []
    if scope not in ("unknown", "no_data") and any(x.get("key") not in RESERVED_LIFE_KEYS for x in sections):
        return None
    f = next((f for f in guide.get("focus_points") or [] if f.get("id") == OBSERVE_FOCUS_ID), None)
    if not f:
        return None
    # 이유 문장은 '열 숫자보다 …'로 시작해 열 이야기다. 보호자가 열을 고른 때만 보여 준다
    # (해열제는 통증에도 처방되어 처방만으로는 열이 났는지 알 수 없다. 열과 상관없는 이유 문장은 템플릿에 없어 만들지 않는다)
    fever = "열" in (guide.get("symptoms") or [])
    return {
        "title": f.get("title"),
        "why": f.get("why") if fever else None,
        "actions": [a for a in f.get("actions") or [] if not _in_danger(a, guide)],
    }


SIMILAR_PAIR_RATIO = 0.8


def _similar(a: str, b: str) -> bool:
    """같은 안내인지: 짧은 문장의 두 글자 묶음 80% 이상이 긴 문장에 있으면 같은 말로 본다.

    생활 안내 문장('…다시 오라고 한 날짜에는 꼭 진료를 받으세요.')과 관리 포인트 행동('다시 오라고 한 날짜에 꼭 진료를
    받으세요.')이 글자만 조금 달라 둘 다 보이던 문제 (앱 테스트 12-02).
    두 문장 모두 숫자가 있는데 숫자가 다르면 다른 안내로 본다 ('3일 뒤 진료받아요' ≠ '5일 뒤 진료받아요', PR #69 리뷰).
    """
    a, b = (re.sub(r"[^0-9A-Za-z가-힣]", "", t) for t in (a, b))
    short, long_ = sorted((a, b), key=len)
    if not short or short in long_:
        return True
    numbers_a, numbers_b = re.findall(r"\d+", a), re.findall(r"\d+", b)
    if numbers_a and numbers_b and numbers_a != numbers_b:
        return False
    pairs = {short[i : i + 2] for i in range(len(short) - 1)}
    other = {long_[i : i + 2] for i in range(len(long_) - 1)}
    return bool(pairs) and len(pairs & other) / len(pairs) >= SIMILAR_PAIR_RATIO


def build_med_tips(guide: dict) -> list[str]:
    """이번 약과 함께 챙길 것: 약 계열·제형 팁. 처방 약에 따라 정해진다."""
    teen = _is_teen(guide)
    return _unique([for_teen_guide(t["text"]) if teen else t["text"] for t in guide.get("with_this_medicine") or []])


# 묶음 이름. 문장 내용은 바꾸지 않고 '어느 약 이야기인지'만 붙인다 (웹 검증 A7).
TIP_GROUP_LABEL = {**CLASS_KO, "liquid": "시럽·물약", "common": "모든 약"}
# 템플릿에서 뺀 팁 id. 저장된 가이드에는 남아 있어, 다시 그릴 때도 원래 묶음에 두려고 적는다.
RETIRED_TIP_GROUP = {
    "apap.switch": "antipyretic_apap",
    "ibu.switch": "antipyretic_ibu",
    "dexibu.switch": "antipyretic_dexibu",
}


@functools.cache
def _tip_group_of() -> dict[str, str]:
    """DATA-REF-007 팁 id → 묶음 키(약 계열 키, 'liquid', 'common')."""
    tips = load("DATA-REF-007_med_tips.json")
    out = dict(RETIRED_TIP_GROUP)
    out.update({it["id"]: cls for cls, items in tips["classes"].items() for it in items})
    out.update({it["id"]: form for form, items in tips["dosage_form_tips"].items() for it in items})
    return out


def build_med_tip_groups(guide: dict) -> list[dict[str, Any]]:
    """medTips를 약 계열·제형별로 묶는다: [{label, medicines, items}].

    - label: '항생제', '해열제', '시럽·물약', '모든 약'. 템플릿에 없는 id(질환 템플릿의 약 문장 등)는 label None.
    - medicines: 그 팁이 해당하는 이번 처방 약 이름. 예전 가이드(이름을 저장하기 전)는 빈 목록.
    - items: build_med_tips와 같은 문장(청소년 말투 포함), 같은 순서. 계열 묶음 → 시럽·물약 → 모든 약 → 그 밖 순서.

    묶음은 (이름, 해당 약) 쌍으로 나눈다. 묶음 머리의 약 이름은 그 아래 모든 문장에 해당하는 약만 된다:
    세토펜(아세트아미노펜)과 부루펜(이부프로펜)이 함께 처방되면 '해열제 · 세토펜현탁액'과 '해열제 · 부루펜시럽'으로
    나뉘어, 이부프로펜 문장이 세토펜 이름 아래 보이지 않는다. 약 이름이 없는 예전 가이드는 이름(label)만으로 묶는다.
    """
    teen = _is_teen(guide)
    group_of = _tip_group_of()
    groups: dict[tuple[str | None, tuple[str, ...]], dict[str, Any]] = {}
    seen: set[str] = set()
    for t in guide.get("with_this_medicine") or []:
        text = for_teen_guide(t["text"]) if teen else t["text"]
        if not text or text in seen:
            continue
        seen.add(text)
        key = group_of.get(str(t.get("template_item_id") or ""))
        label = TIP_GROUP_LABEL.get(key) if key else None
        names = tuple(dict.fromkeys(short_name(n) for n in t.get("medicines") or []))  # 약 카드(howTo)와 같은 짧은 이름
        g = groups.setdefault((label, names), {"key": key, "label": label, "medicines": list(names), "items": []})
        g["items"].append(text)

    def order(g: dict[str, Any]) -> int:
        if g["label"] is None:
            return 3
        return {"liquid": 1, "common": 2}.get(g["key"], 0)

    return [{k: g[k] for k in ("label", "medicines", "items")} for g in sorted(groups.values(), key=order)]


def build_allergy_notice(guide: dict) -> str:
    """알레르기가 입력된 아이면 약 카드 위에 한 번만 보이는 안내. 규칙에 없는 조합은 보호자가 약사에게 직접 확인한다.

    앱이 확인하지 못한 입력(우유·새우 등 규칙에 없는 것)이 있으면 '앱이 확인하지 못한 알레르기예요' 문장을 덧붙인다.
    """
    allergies = (guide.get("child") or {}).get("allergies") or []
    if not allergies:
        return ""
    notice = f"약을 받을 때 약사에게 {', '.join(allergies)} 알레르기가 있다고 알려 주세요."
    unchecked = unchecked_allergies(allergies)  # 앱 규칙 어디에도 맞지 않는 입력은 '확인하지 못했다'고 따로 말한다
    return f"{notice} {UNCHECKED_ALLERGY_NOTICE.format(allergy=', '.join(unchecked))}" if unchecked else notice


def build_danger(guide: dict) -> list[str]:
    w = guide.get("warning_signs") or {}
    return [f"바로 응급실: {t}" for t in w.get("go_to_er") or []] + [
        f"진료 필요: {t}" for t in w.get("see_doctor") or []
    ]


def build_care_links(guide: dict) -> list[dict]:
    """진료 안내 아래 바깥 링크 [{label, url}]. 같은 주소는 한 번만. 예전 가이드는 []."""
    seen, out = set(), []
    for link in guide.get("care_links") or []:
        if isinstance(link, dict) and link.get("url") and link["url"] not in seen:
            seen.add(link["url"])
            out.append({"label": link.get("label") or link["url"], "url": link["url"]})
    return out


def build_age_notes(guide: dict) -> list[str]:
    """나이별 주의. 위험 신호 카드에 같은 내용이 있는 문장(공통 템플릿의 same_as_warning)은 다시 보이지 않는다.

    생후 3개월 미만 38℃·3~6개월 39℃ 문장은 위험 신호(바로 응급실·진료 필요)와 나이 조건까지 같다.
    가이드에는 문장 글자만 저장돼 있어서 공통 템플릿에서 글자로 찾는다.
    """
    repeated = _repeated_age_notes()
    teen = _is_teen(guide)  # 해열제 몸무게 문장은 227개월까지 나간다 ('먹여 주세요' → '먹으세요', #201 리뷰)
    return _unique([for_teen_guide(t) if teen else t for t in guide.get("age_notes") or [] if t not in repeated])


@functools.cache
def _repeated_age_notes() -> frozenset[str]:
    """위험 신호와 같은 나이별 주의 문장. 가이드를 볼 때마다 템플릿 파일을 읽지 않게 처음 한 번만 읽는다."""
    return frozenset(a["text"] for a in load("DATA-REF-006_common.json")["age_notes"] if a.get("same_as_warning"))


def life_scope_of(guide: dict[str, Any]) -> str:
    """생활 안내 범위: disease / no_data / symptom / unknown (generator가 정한 값, 없으면 예전 가이드라 짐작한다).

    예전 가이드에는 값이 없다. 그때는 병명(diagnosis_label)이 없거나 '모름'이면 unknown, 생활 안내 칸이 있으면 disease,
    병명은 있는데 칸이 없으면 no_data로 본다 (예전에는 병명이 필수였다). 단 예전 기본 가이드(fallback)는 질병관리청 원문을
    빼고 저장해서 칸이 비어도 자료가 없는 것인지 알 수 없다. 이때는 '자료 없음'이라 하지 않고 disease로 둔다
    (다시 만들면 채워진다)."""
    scope = guide.get("life_scope")
    if scope in ("disease", "no_data", "symptom", "unknown"):
        return scope
    if not clean_diagnosis(guide.get("diagnosis_label")):
        return "unknown"
    if (guide.get("home_care") or {}).get("sections") or guide.get("status") == "fallback":
        return "disease"
    return "no_data"


def _in_danger(text: str, guide: dict[str, Any]) -> bool:
    """생활 안내 문장이 위험 신호(응급실·진료 필요)와 같은 말인지. 같은 안내를 두 곳에 보이지 않게 위험 신호 쪽에만 둔다
    ('잘 깨지 않거나 축 늘어지는지 살펴보세요' ↔ '잘 깨지 않거나 축 늘어질 때')."""
    warning = guide.get("warning_signs") or {}
    signs = [
        w if isinstance(w, str) else (w or {}).get("text") or ""
        for key in ("go_to_er", "see_doctor")
        for w in warning.get(key) or []
    ]
    return any(_similar(text, s) for s in signs if s)


def _observe_skip(guide: dict[str, Any]) -> frozenset[str]:
    return frozenset({OBSERVE_FOCUS_ID}) if build_life_observe(guide, life_scope_of(guide)) else frozenset()


def to_view(guide: dict[str, Any]) -> dict[str, Any]:
    meds = guide.get("medications") or []
    return {
        "schema_version": VIEW_SCHEMA_VERSION,
        "status": guide.get("status"),
        # 병명을 모르면 null ('모름'·'없음'으로 저장된 예전 가이드도). 화면이 '병명 확인 전'으로 보여 준다
        "title": clean_diagnosis(guide.get("diagnosis_label")),
        "summary": guide.get("summary"),
        "schedule": build_schedule(meds),
        "asNeeded": build_as_needed(meds),
        "howTo": build_how_to(meds, teen=_is_teen(guide)),
        "life": build_life(guide, _observe_skip(guide)),
        "lifeScope": life_scope_of(guide),
        "lifeContext": build_life_context(guide, life_scope_of(guide), clean_diagnosis(guide.get("diagnosis_label"))),
        "lifeObserve": build_life_observe(guide, life_scope_of(guide)),
        "lifeSafety": build_life_safety(guide),
        "medTips": build_med_tips(guide),
        "medTipGroups": build_med_tip_groups(guide),
        "allergyNotice": build_allergy_notice(guide),
        "danger": build_danger(guide),
        "ageNotes": build_age_notes(guide),
        "careAccess": _unique(guide.get("care_access") or []),
        "careLinks": build_care_links(guide),
        "disclaimer": guide.get("disclaimer"),
        "sources": guide.get("sources") or [],
        "detail": guide,
    }
