"""약사 확인 이유: 내부 구조(유형·대상·상태·근거) → 화면 한 줄(80자).

예전에는 단계마다 이유 문장을 '; '로 이어 붙이면서 80자에 맞춰 줄였다. 앞 단계에서 줄인 모양('계란')은 뒤에서
'금기가 확인된 것'인지 '정보가 없어 확인이 필요한 것'인지 알 수 없었고, 이유가 많으면 상태가 빠졌다(S11 후속).
지금은 단계마다 문장을 줄이지 않고 이어만 두고(service._merge_reasons), generate_guide 끝에서 한 번만
이유 하나씩을 ReasonItem으로 읽어 상태별로 묶어 쓴다:

    관련 금기·주의 정보: 세팔로스포린·베타락탐 알레르기(금기) / 확인 필요: 계란·땅콩(첨가제), 먹이는 간격·하루 최대 횟수

- 관련 금기·주의 정보: 허가·성분 정보, DUR, 앱 성분 규칙에서 금기·주의·알레르기 성분을 찾은 것.
  예전 머리말 '확인됨'은 '약사가 확인해서 괜찮다'로 읽힐 수 있어 바꿨다(#162 리뷰). 내부 상태 이름(CONFIRMED)은 그대로
- 확인 필요: 정보가 없거나 서로 달라 약사가 확인해야 하는 것
- LLM이 쓴 이유 문장은 자리가 남을 때 뒤에 그대로 둔다(80자가 모자라면 먼저 뺀다)
이유가 하나뿐이면 예전 문장 그대로 둔다. API(pharmacist_check.reason 문자열)와 DB는 바꾸지 않는다.
묶음 글이 80자를 넘으면 예전 방식(service._join_reasons)으로 잇는다.
화면 글자에는 검수 상태('검수 전'·'검토 전')를 쓰지 않는다. 검수 여부는 코드·문서에서만 관리한다(SCREEN_BANNED로 테스트).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

REASON_MAX = 80
CONFIRMED = "관련 금기·주의 정보"  # 화면 머리말. 앱이 금기·주의·성분을 찾았다는 뜻 (약사 확인 완료가 아님)
NEEDS_CHECK = "확인 필요"
ASK = "질문"  # LLM 이유 문장


@dataclass(frozen=True)
class ReasonItem:
    kind: str  # allergy · condition · age · combination · dosing · reference · product · storage · llm
    subject: str  # 대상 (알레르기·질환 이름). 없으면 ""
    status: str  # CONFIRMED · NEEDS_CHECK · ASK
    detail: str  # 상태 뒤 괄호 속 근거 ('금기', '첨가제'). 없으면 ""
    basis: str  # 근거 출처 (허가정보·성분 정보·DUR·앱 규칙·처방·LLM)
    text: str  # 원래 이유 문장


_A = r"(?P<s>[^:;]{1,40}?)(?: 알레르기)?:\s+"  # '세팔로스포린 알레르기: ', '계란: ', '천식: '
# (패턴, 유형, 상태, 괄호 속 근거, 출처). 위에서부터 처음 맞는 것. 짧은 모양(_REASON_SHORT_BODY)도 함께 읽는다.
_RULES: tuple[tuple[re.Pattern[str], str, str, str, str], ...] = (
    (re.compile(_A + r"(?:성분 정보에 금기로 적혀 있어요|금기$)"), "allergy", CONFIRMED, "금기", "성분 정보"),
    (re.compile(_A + r"같은 성분"), "allergy", CONFIRMED, "같은 성분", "앱 성분 규칙"),
    (re.compile(_A + r"(?P<d>\S+ 계열 \S+?)(?:예요|이에요)"), "allergy", CONFIRMED, "{d}", "앱 성분 규칙"),
    (
        re.compile(_A + r"(?:허가 문장을 확인하지 못했어요|허가 문장 확인 필요)"),
        "allergy",
        NEEDS_CHECK,
        "허가 문장 못 찾음",
        "허가정보",
    ),
    (
        re.compile(_A + r"(?:앱이 이 약의 첨가제를 확인하지 못했어요|첨가제 확인 필요)"),
        "allergy",
        NEEDS_CHECK,
        "첨가제",
        "허가정보",
    ),
    # 질환 이유('천식: 성분 정보에 주의 문장이 있어요')는 아래 '…에 X이 있어요'(첨가제·성분)보다 먼저 본다
    (
        re.compile(_A + r"(?:식약처 허가정보에 금기·주의로 적혀 있어요|허가정보상 금기·주의)"),
        "condition",
        CONFIRMED,
        "허가정보 금기·주의",
        "허가정보",
    ),
    (
        re.compile(_A + r"(?:식약처 허가정보에 주의로 적혀 있어요|허가정보상 주의)"),
        "condition",
        CONFIRMED,
        "허가정보 주의",
        "허가정보",
    ),
    (
        re.compile(_A + r"(?:성분 정보에 주의 문장이 있어요|주의 문장 확인)"),
        "condition",
        CONFIRMED,
        "성분 정보 주의",
        "성분 정보",
    ),
    (re.compile(_A + r"[^:;]*?에 (?P<d>[^:;]+?)[이가] 있어요"), "allergy", CONFIRMED, "{d} 들어 있음", "허가정보"),
    (re.compile(_A + r"(?P<d>[^:;]+?)[이가] 들어 있는 약이에요"), "allergy", CONFIRMED, "{d} 들어 있음", "약 이름"),
    # 같은 처방의 다른 약이 허가 원문·검수 문서의 병용 금기에 적힌 것 (combination_notice.REASON). 코드가 찾은 금기라
    # LLM 이유로 두면 80자를 맞출 때 먼저 빠졌다 (#166 리뷰)
    (
        re.compile(r"^(?:함께 처방된 약과 관련된 금기가|함께 처방된 약 금기$)"),
        "combination",
        CONFIRMED,
        "함께 처방된 약 금기",
        "허가정보",
    ),
    # 식약처 DUR 병용금기에 조건 없이 등록된 조합 (combination_notice.REASON_DUR). 코드가 찾은 공식 금기
    (
        re.compile(r"^(?:함께 처방된 약과 함께 쓰면 안 되는 조합이 식약처 DUR|함께 처방된 약 금기\(DUR\)$)"),
        "combination",
        CONFIRMED,
        "함께 처방된 약 금기(DUR)",
        "DUR",
    ),
    # DUR에 시간·용량·질환 조건이 붙은 조합 (combination_notice.REASON_DUR_CONDITION): 조건은 처방으로 판단할 수 없어 확인 필요
    (
        re.compile(r"^(?:함께 처방된 약과 조건이 있는 금기 조합이 식약처 DUR|함께 처방된 약 조건 확인\(DUR\)$)"),
        "combination",
        NEEDS_CHECK,
        "함께 처방된 약 조건 확인(DUR)",
        "DUR",
    ),
    # 검수 문서의 쉬운 말 문장만 근거라 금기인지 모를 때 (combination_notice.REASON_CHECK): 확인 필요로 묶는다
    (
        re.compile(r"^(?:함께 처방된 약을 같이 먹여도 되는지|함께 처방된 약 확인$)"),
        "combination",
        NEEDS_CHECK,
        "함께 처방된 약 같이 먹여도 되는지",
        "검수 문서",
    ),
    # 다른 약과 성분이 겹치는데 LLM이 이유를 쓰지 않았을 때 코드가 넣는 이유 (llm_answer_fixes.DUPLICATE_REASON, #206 리뷰)
    (
        re.compile(r"^(?:함께 처방된 약과 같은 성분이 들어 있어요|같은 성분 약 함께 처방$)"),
        "combination",
        NEEDS_CHECK,
        "같은 성분 약 함께 처방",
        "처방",
    ),
    (re.compile(r"식약처 DUR에? ?(?P<l>\S+) 미만 연령 금기"), "age", CONFIRMED, "{l} 미만 연령 금기(DUR)", "DUR"),
    (re.compile(r"허가사항상 (?P<l>\S+) (?P<op>미만|이하)"), "age", CONFIRMED, "{l} {op} 연령 금기(허가)", "허가정보"),
    (
        re.compile(r"^(?:필요할 때 먹이는 간격과 하루 최대 횟수를|먹이는 간격·하루 최대 횟수 확인$)"),
        "dosing",
        NEEDS_CHECK,
        "먹이는 간격·하루 최대 횟수",
        "처방",
    ),
    (
        re.compile(r"^(?:이 약의 )?공식 정보\(연령 금기 등\)를 (?:찾지 못했|못 찾았)|^공식 정보 확인 필요$"),
        "reference",
        NEEDS_CHECK,
        "공식 정보 없음",
        "참고자료",
    ),
    (re.compile(r"^식약처 허가 문서를 쉽게 풀어 쓴"), "reference", NEEDS_CHECK, "식약처 원문 요약", "참고자료"),
    (re.compile(r"약 이름과 보험코드가 서로 다른"), "product", NEEDS_CHECK, "약 이름·보험코드 불일치", "처방"),
    (
        re.compile(r"보관 (?:안내|조건)[^.]*달라|냉장 보관 안내가 서로 달라"),
        "storage",
        NEEDS_CHECK,
        "보관 방법",
        "허가정보",
    ),
    (re.compile(r"처방된 복용 횟수·간격이 일반 안내 숫자와 달라"), "dosing", NEEDS_CHECK, "복용 횟수·간격", "처방"),
    # 처방전·약봉투 교차 확인(merge.py)이 붙이는 차이: 짧은 원문을 그대로 근거로 쓴다
    (re.compile(r"^(?P<d>[^;]*(?:처방전|약봉투)[^;]*달라요)$"), "product", NEEDS_CHECK, "{d}", "처방전·약봉투"),
    # 무엇을 확인할지 보이게: 자동 설명 일부가 잘못 나와 약 설명을 약사에게 다시 확인 (예전 '안내 문장'은 뜻이 모호했다)
    (re.compile(r"내부 칸 이름이 섞여"), "reference", NEEDS_CHECK, "복약 설명 재확인", "앱"),
    # LLM이 1회 용량이 체중·나이에 맞는지 걱정한 이유를 코드가 중립 문장으로 바꾼 것 (llm_answer_fixes.DOSE_CHECK_REASON)
    (re.compile(r"^아이 체중·나이에 맞는 1회 용량인지"), "dosing", NEEDS_CHECK, "체중·나이별 1회 용량", "처방"),
)
# 머리말 대상이 없는 유형 (괄호 근거만 쓴다)
_NO_SUBJECT = {"age", "dosing", "reference", "product", "storage", "combination"}
# 80자가 모자랄 때 차례로 쓸 짧은 근거·제목
_SHORT_DETAIL = {
    "먹이는 간격·하루 최대 횟수": "간격·최대 횟수",
    "약 이름·보험코드 불일치": "이름·보험코드",
    "허가 문장 못 찾음": "허가 문장",
    "허가정보 금기·주의": "금기·주의",
    "허가정보 주의": "주의",
    "성분 정보 주의": "주의",
    "복약 설명 재확인": "복약 설명",
    "식약처 원문 요약": "원문 요약",
    "체중·나이별 1회 용량": "1회 용량",
    "함께 처방된 약 금기": "병용 금기",
    "함께 처방된 약 금기(DUR)": "병용 금기(DUR)",
    "함께 처방된 약 조건 확인(DUR)": "병용 조건(DUR)",
    "함께 처방된 약 같이 먹여도 되는지": "함께 먹는 약",
    "같은 성분 약 함께 처방": "같은 성분 약",
}
SEP_GROUP = " / "
GUIDE_LLM_FAILED_REASON = "자동 설명을 만들지 못했어요"  # chat.bot.GUIDE_LLM_FAILED_REASON과 같은 글자
# 보호자 화면에 내보내지 않는 말: 내부 검수 상태. 규칙의 근거·짧은 근거·머리말에 들어가면 안 된다 (테스트가 본다)
SCREEN_BANNED = re.compile(r"검수\s*전|검토\s*전|미검수|검증되지\s*않|확인됨")


def classify(part: str) -> ReasonItem:
    """이유 문장 하나 → ReasonItem. 코드 규칙 문장이 아니면 LLM 이유(질문)로 본다."""
    for rx, kind, status, detail, basis in _RULES:
        m = rx.search(part)
        if not m:
            continue
        groups = m.groupdict()
        subject = "" if kind in _NO_SUBJECT else (groups.get("s") or "").strip()
        if kind == "condition" and re.match(r"[^:;]+ 알레르기:", part):
            kind = "allergy"  # '세팔로스포린 알레르기: 식약처 허가정보에 금기·주의로 …'은 알레르기 이유
        if kind == "allergy" and subject in _condition_names():
            kind = "condition"  # 등록 질환 이름('천식')에는 '알레르기'를 붙이지 않는다
        d = detail.format(**{k: (v or "").strip() for k, v in groups.items()})
        return ReasonItem(kind, subject, status, d, basis, part)
    return ReasonItem("llm", "", ASK, "", "LLM", part)


def _condition_names() -> set[str]:
    from app.services.guide.allergy_class_label import DZ

    return set(DZ)


def _group_text(items: list[ReasonItem], short: bool) -> str:
    """같은 상태 안에서 같은 근거끼리 대상을 묶는다: '세팔로스포린·베타락탐 알레르기(금기)'."""
    order: dict[tuple[str, str], list[str]] = {}
    for it in items:
        detail = _SHORT_DETAIL.get(it.detail, it.detail) if short else it.detail
        key = (it.kind if it.kind == "allergy" else "x", detail)
        subjects = order.setdefault(key, [])
        for sub in re.split(
            r"\s*[,·]\s*", it.subject
        ):  # '세팔로스포린, 베타락탐' → 따로 (목록 쉼표와 헷갈리지 않게 '·'로 잇는다)
            if sub and sub not in subjects:
                subjects.append(sub)
    out = []
    for (kind, detail), subjects in order.items():
        name = "·".join(subjects)
        # 알레르기 계열 이름은 '… 알레르기'. 첨가제·불내성처럼 알레르기가 아닌 대상('과당불내성')은 그대로
        if name and kind == "allergy" and not name.endswith(("알레르기", "불내성", "뇨증", "흡수장애")):
            name += " 알레르기"
        out.append(f"{name}({detail})" if name else detail)
    return ", ".join(out)


def render(items: list[ReasonItem], limit: int = REASON_MAX, long_form=None) -> str | None:
    """상태별 묶음 글. 80자 안에 못 넣으면 None (호출한 쪽이 예전 방식으로 잇는다).
    관련 금기·주의 정보와 확인 필요 묶음은 빼지 않는다. 자리가 모자라면 ① LLM 문장을 빼고 ② 근거를 짧은 말로 바꾼다."""
    confirmed = [i for i in items if i.status == CONFIRMED]
    needs = [i for i in items if i.status == NEEDS_CHECK]
    asks = [i.text for i in items if i.status == ASK]
    # 코드 이유가 하나뿐이고 LLM 문장이 들어가지 않으면 묶음 글 대신 그 이유의 원래 문장(긴 모양)을 쓴다
    code = confirmed + needs
    if len(code) == 1 and long_form is not None:
        full = long_form(code[0].text)
        # LLM 문장을 지우지 않는 것이 먼저: 긴 문장 + LLM → 짧은 코드 문구 + LLM → 머리말 묶음(짧은 근거) + LLM → 긴 문장 혼자.
        # 머리말 묶음('관련 금기·주의 정보: 병용 금기 / 질문')이 없으면 44자 넘는 LLM 질문과 병용 금기 이유가 함께 80자에
        # 들어가지 못해, finalize가 LLM 질문만 남긴 예전 이음을 골라 코드가 찾은 금기가 사라졌다
        short = f"{code[0].status}: {_group_text(code, True)}"
        for head, extra in (
            (full, asks),
            (code[0].text, asks),
            (short, asks),
            (full, asks[:1]),
            (code[0].text, asks[:1]),
            (short, asks[:1]),
            (full, []),
        ):
            text = SEP_GROUP.join([head, *extra])
            if len(text) <= limit:
                return text
    for short in (False, True):
        groups = []
        if confirmed:
            groups.append(f"{CONFIRMED}: {_group_text(confirmed, short)}")
        if needs:
            groups.append(f"{NEEDS_CHECK}: {_group_text(needs, short)}")
        for extra in (asks, asks[:1], []):
            text = SEP_GROUP.join([*groups, *extra])
            if len(text) <= limit:
                return text
    return None


def finalize(reason: str | None, parts: list[str], join_fallback, long_form=None) -> str | None:
    """단계마다 이어 둔 이유 → 화면 한 줄. 이유가 하나면 예전 문장(80자 넘으면 join_fallback이 줄임).
    코드 규칙 이유가 둘 이상 섞였을 때만 상태별 묶음 글로 쓴다."""
    if not reason:
        return reason
    # 가이드 LLM 실패 안내('자동 설명을 만들지 못했어요')가 있으면 예전 '; ' 이음을 둔다: 챗봇(chat.bot._pharmacist_reason)이
    # ';'로 나눠 이 문구만 뺀다
    if len(parts) < 2 or GUIDE_LLM_FAILED_REASON in parts:
        return join_fallback(parts)
    items = [classify(p) for p in parts]
    if sum(i.status != ASK for i in items) == 0:
        return join_fallback(parts)
    grouped = render(items, long_form=long_form)
    fallback = join_fallback(parts)
    asks = [i.text for i in items if i.status == ASK]

    # 코드 이유가 하나뿐일 때: 묶음 글이 LLM 문장을 뺐는데 예전 이음(코드 문구를 짧게)은 그 문장까지 담으면 예전 이음을 쓴다
    # (정보를 덜 버리는 쪽). 코드 이유가 둘 이상이면 상태 구분(관련 금기·주의 정보 / 확인 필요)을 먼저 지킨다.
    # 단 예전 이음이 코드 이유를 잘라 냈으면 쓰지 않는다: LLM 질문 하나를 더 남기려고 코드가 찾은 금기를 버리지 않는다
    def code_kept(text: str) -> bool:
        return all(i.text in text or (":" in i.text and i.text.split(":")[0] in text) for i in items if i.status != ASK)

    if (
        sum(i.status != ASK for i in items) == 1
        and grouped
        and fallback
        and len(fallback) <= REASON_MAX
        and code_kept(fallback)
    ):
        kept = lambda text: sum(a.rstrip(".") in text for a in asks)  # noqa: E731
        if kept(fallback) > kept(grouped):
            slashed = fallback.replace("; ", SEP_GROUP)
            return slashed if len(slashed) <= REASON_MAX else fallback
    return grouped or fallback


def finalize_guide(guide: dict[str, Any], reason_parts, join_fallback, long_form=None) -> dict[str, Any]:
    for card in guide.get("medications", []):
        check = card.get("pharmacist_check")
        if isinstance(check, dict) and check.get("needed") and isinstance(check.get("reason"), str):
            check["reason"] = finalize(check["reason"], reason_parts(check["reason"]), join_fallback, long_form)
    return guide
