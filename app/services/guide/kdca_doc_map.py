"""질병분류기호(KCD) → 질병관리청 국가건강정보포털 문서 번호(cntntsSn).

연결표: app/data/kcd_kdca_map.json (코드가 읽는 값만)
왜 그렇게 정했는지: docs/drug-data/references/2026-12-02_질병관리청_문서연결표_검수_JR1121-oss.md

match 값
- exact: 같은 병을 다루는 문서
- broader: 그 병을 포함하는 더 넓은 문서 (그 병에 해당하는 부분만 골라 써야 한다)
- conditional: 문서마다 붙은 when 조건에 맞을 때만 쓴다
- none: 맞는 문서 없음

when 조건
- max_age_years: 아이 나이(만)가 이 값 이하일 때만
- min_age_years: 아이 나이(만)가 이 값 이상일 때만 (청소년에게만 맞는 문서, 만 13세부터)
- allergy_hint: True면 알레르기 단서(세부 코드·보호자 입력 병명)가 있을 때만, False면 없을 때만

focus (broader 문서에서 그 병 문장만 고를 때, 없어도 됨)
- include: 이 말 중 하나가 든 문장만 / exclude: 이 말이 든 문장은 빼기 (예: 수두와 대상포진 문서에서 수두만)
- 문서마다 다르게 고르려면 docs[] 안에 focus를 둔다. 그 문서에는 줄의 focus 대신 이것만 쓴다 (두통 문서 + 카페인 문서)
- sections: 생활 안내 절 말고도 쓸 절 (예: 본문이 '개요' 한 절뿐인 「대변 이상」). 분류는 '집에서 돌보기'

상속: 처방 코드에 자기 줄이 없으면 가장 가까운 위 코드 줄을 쓴다 (H109 → H10, K5900 → K590).
쉬운 병명 상속을 막은 코드(app/data/kcd_easy_names.json의 no_inherit)와 그 아래 코드는 위 코드 문서를 받지 않는다
(J051 급성 후두개염이 J05 크룹 문서를 받지 않게). 그런 코드도 문서가 맞으면 연결표에 그 코드 줄을 따로 둔다.

none으로 정한 코드는 챗봇도 병명 글자로 문서를 다시 찾지 않는다(reviewed_none). 병명으로 찾은 문서에도
연결표에서 그 문서에 정한 focus를 건다(doc_for_sn).

status가 done인 줄만 쓴다. 이 모듈은 문서 번호만 고른다. 원문을 불러오고 문장을 고르는 일은 하지 않는다.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from app.services.diagnosis_code_names import inherited_key, load_easy_names, load_no_inherit_codes
from app.services.kcd_master import normalize_code, parent_codes

MAP_PATH = Path(__file__).resolve().parents[2] / "data" / "kcd_kdca_map.json"


@dataclass(frozen=True)
class KdcaDoc:
    code: str  # 연결표에서 걸린 코드 (예: 처방 'H109' → 'H10')
    sn: int
    match: str
    include: tuple[str, ...] = ()
    exclude: tuple[str, ...] = ()
    extra_sections: tuple[str, ...] = ()


@cache
def load_map(path: Path = MAP_PATH) -> dict[str, dict]:
    entries = json.loads(path.read_text(encoding="utf-8"))["entries"]
    return {e["code"]: e for e in entries if e.get("status") == "done"}


def _entry_for(code: str, table: dict[str, dict], blocked: frozenset[str]) -> dict | None:
    """자기 줄, 없으면 가장 가까운 위 코드 줄: 'K5900' → 'K590', 'H109' → 'H10'. 막은 코드에서 멈춘다."""
    key = inherited_key(normalize_code(code), table, blocked)
    return table[key] if key else None


def _when_ok(when: dict | None, age_years: int | None, allergy_hint: bool, age_months: int | None = None) -> bool:
    if not when:
        return True
    if "max_age_years" in when and (age_years is None or age_years > when["max_age_years"]):
        return False
    if "min_age_years" in when and (age_years is None or age_years < when["min_age_years"]):
        return False
    if "min_age_months" in when:
        months = age_months if age_months is not None else (age_years * 12 if age_years is not None else None)
        if months is None or months < when["min_age_months"]:
            return False
    return not ("allergy_hint" in when and bool(when["allergy_hint"]) != allergy_hint)


def docs_for(
    codes: list[str],
    age_years: int | None,
    allergy_hint: bool = False,
    table: dict[str, dict] | None = None,
    blocked: frozenset[str] | None = None,
    age_months: int | None = None,
) -> list[KdcaDoc]:
    """처방 질병분류기호들 → 쓸 문서 (코드 순서대로, 같은 문서는 한 번만). 나이를 모르면 나이 조건 문서는 쓰지 않는다.

    blocked: 위 코드 문서를 받지 않을 코드. 기본은 no_inherit 목록이고, 목록을 못 읽으면 지금처럼 물려받는다
    (안 물려받으면 거의 모든 처방의 문서가 빠지고 챗봇이 나이·focus 조건 없는 병명 찾기로 떨어진다).
    """
    table = load_map() if table is None else table
    blocked = (load_no_inherit_codes() or frozenset()) if blocked is None else blocked
    out: list[KdcaDoc] = []
    for code in codes:
        entry = _entry_for(code, table, blocked)
        if not entry or entry["match"] == "none":
            continue
        for doc in entry["docs"]:
            if _when_ok(doc.get("when"), age_years, allergy_hint, age_months) and all(d.sn != doc["sn"] for d in out):
                out.append(_kdca_doc(entry, doc["sn"]))
    return out


def focus_of(entry: dict, sn: int) -> dict:
    """이 줄에서 그 문서에 거는 focus. 문서 칸(docs[].focus)에 있으면 그것, 없으면 줄의 focus."""
    doc = next((d for d in entry["docs"] if d["sn"] == sn), {})
    return doc.get("focus") or entry.get("focus") or {}


def _kdca_doc(entry: dict, sn: int) -> KdcaDoc:
    focus = focus_of(entry, sn)
    return KdcaDoc(
        code=entry["code"],
        sn=sn,
        match=entry["match"],
        include=tuple(focus.get("include", ())),
        exclude=tuple(focus.get("exclude", ())),
        extra_sections=tuple(focus.get("sections", ())),
    )


def reviewed_none(code: str, table: dict[str, dict] | None = None, blocked: frozenset[str] | None = None) -> bool:
    """사람이 연결표에서 '맞는 문서 없음(none)'으로 정한 코드인가 (자기 줄, 없으면 물려받는 위 코드 줄).

    챗봇은 이런 코드가 있으면 보호자가 쓴 병명 글자로 문서를 다시 찾지 않는다 (S930 발목 탈구 + '발목 탈구 및 염좌'가
    염좌 문서를 받지 않게). 연결표에 줄이 없는 코드(E669 비만)는 none으로 정한 게 아니라 False.
    """
    table = load_map() if table is None else table
    blocked = (load_no_inherit_codes() or frozenset()) if blocked is None else blocked
    entry = _entry_for(code, table, blocked)
    return bool(entry) and entry["match"] == "none"


def unlinked(code: str, table: dict[str, dict] | None = None, blocked: frozenset[str] | None = None) -> bool:
    """연결표에 자기 줄도 물려받을 위 코드 줄도 없고, 상속을 막은 코드도 아닌 코드 (E669 비만, J13 폐렴연쇄알균 폐렴).

    챗봇은 이런 코드의 병을 보호자가 쓴 병명 글자로 찾는다. 같은 처방에 막은 코드·none 코드가 있어도 그렇다 (#164 리뷰)."""
    table = load_map() if table is None else table
    blocked = (load_no_inherit_codes() or frozenset()) if blocked is None else blocked
    c = normalize_code(code)
    if not c or c in blocked or any(p in blocked for p in parent_codes(c)):
        return False
    return _entry_for(c, table, blocked) is None


def inherited_sns(code: str, table: dict[str, dict] | None = None) -> set[int]:
    """상속을 막지 않았다면 물려받았을 줄의 문서 번호 (B010 수두수막염 → B01 줄의 수두 문서). 줄이 없으면 빈 집합."""
    table = load_map() if table is None else table
    entry = _entry_for(code, table, frozenset())
    return {d["sn"] for d in entry["docs"]} if entry else set()


# '요추'는 질병분류기호 S335의 공식 병명 '요추의 염좌 및 긴장'에서 가져왔다.
NARROW_ROW_WORDS: dict[str, tuple[str, ...]] = {"S335": ("허리", "요추")}


# 부위 낱말 뒤에 붙는 조사 ('허리와 무릎의 염좌')
_PARTICLES = ("", "의", "와", "과", "이", "가", "은", "는", "을", "를", "에", "도", "랑")


def _names_body_part(easy_name: str, text: str) -> bool:
    """쉬운 병명('발 염좌')의 첫 낱말(부위)을 글이 낱말로 적었는가. '발열'의 '발'은 아니다 (PR 전 diff 검토)."""
    part, _, rest = easy_name.partition(" ")
    rest = rest.replace(" ", "")
    for token in re.findall(r"[가-힣]+", text):
        if token.startswith(part):
            tail = token[len(part) :]
            if tail in _PARTICLES or (rest and tail.startswith(rest)):
                return True
    return False


def doc_for_sn(sn: int, table: dict[str, dict] | None = None, text: str = "") -> KdcaDoc | None:
    """병명 글자로 찾은 문서 번호 → 그 문서를 거는 연결표 줄의 넣을 말·뺄 말을 담은 KdcaDoc. 거는 줄이 없으면 None.

    병명 글(부정 조각을 뺀 것)에 좁은 줄의 낱말이 있고 같은 문서의 다른 줄에 해당하는 쉬운 병명의 부위 낱말이 없으면
    좁은 줄을 쓴다. 병명 글이 없거나 이 조건에 맞지 않으면 표의 첫 줄을 쓴다. 나이·알레르기 조건(when)은 보지 않는다.
    """
    table = load_map() if table is None else table
    rows = []
    for entry in table.values():
        if any(d["sn"] == sn for d in entry["docs"]):
            if not text:
                return _kdca_doc(entry, sn)
            rows.append(entry)

    names = load_easy_names()
    for entry in rows:
        # 부위 낱말과 병명('염좌')이 한 조각에 있어야 한다: '허리 염좌 아님, 염좌'는 부정을 빼면 '허리'만 남는다
        disease = (names.get(entry["code"]) or "").partition(" ")[2].replace(" ", "")
        narrow = NARROW_ROW_WORDS.get(entry["code"], ())
        if not any(w in f and disease in f.replace(" ", "") for f in text.split("|") for w in narrow):
            continue
        other_names = [names.get(row["code"]) for row in rows if row["code"] != entry["code"]]
        if not any(_names_body_part(name, text) for name in other_names if name):
            return _kdca_doc(entry, sn)
    return _kdca_doc(rows[0], sn) if rows else None


# 처방전에 질병분류기호가 없을 때(약봉투·직접 입력) 보호자가 쓴 진단명 → 질병관리청 문서 번호. 가이드와 챗봇이 같이 쓴다.
# 문서 제목이 진단명에 그대로 들어 있으면(천식, 중이염, 수족구병 …) 따로 적지 않아도 찾는다. 여기는 말이 다른 것만.
# 뜻이 여러 개라 틀릴 수 있는 말(눈병, 결막염, 기관지염, 피부염)은 넣지 않는다.
DIAGNOSIS_WORDS: dict[str, int] = {
    "축농증": 1101,
    "부비동염": 1101,
    "장염": 6756,
    "위장염": 6756,
    "장관염": 6756,
    "코감기": 5423,
    "기침감기": 5423,
    "목감기": 5423,
    "편도염": 5726,
    "인두염": 5726,
    "후두염": 5727,
    "크루프": 5727,
    "크룹": 5727,
    "독감": 5232,
    "아토피": 6582,
    "접촉성 피부염": 5689,
    "접촉피부염": 5689,
    "지루성 피부염": 6880,  # 문서 제목은 '지루 피부염'. 피부염 템플릿이 '지루'를 고르지 않아 이 말이 빠지면 안내가 없다
    "기저귀 발진": 6480,
    "수족구": 6768,
    "수두": 6679,
    "다래끼": 5265,
    "변비": 5722,
    "열": 6951,
}


# 병명 없이 증상 버튼만 고른 처방에 붙이는 질병관리청 증상 문서 (2026-12-21). 증상 자체를 다룬 문서만 둔다:
# 발열(6951)·변비(5722)는 DIAGNOSIS_WORDS와 같은 문서다. 설사(6967)는 어른 이야기가 섞인 문서라 팀이 고른 원문 문장만 쓰고
# (app/data/kdca_symptom_quotes.json), 병명 글자로는 찾지 않는다. 기침·콧물·구토·발진·귀 아픔은 아이에게 쓸 증상 문서가 없거나
# 정해지지 않았다. 병명 없이 병별 문서를 붙이면 증상으로 병을 짐작하는 셈이라 쓰지 않는다. 문서 문장은 고치지 않고 인용한다.
SYMPTOM_DOCS: dict[str, int] = {"열": DIAGNOSIS_WORDS["열"], "설사": 6967, "변비": DIAGNOSIS_WORDS["변비"]}


# 열이 나는 병이 아닌 문서: 이 문서만 찾았으면 '열'을 그 병의 증상으로 보지 않고 발열 문서도 쓴다
# (5722 대변 이상, 6537 사마귀·5693 발 백선(무좀): 소아 다빈도 2묶음 검수표, 5441 염좌: '발목 염좌, 열'에 발열 문서가 빠졌다, 6880 지루 피부염)
FEVERLESS_DOCS = frozenset({5722, 6537, 5693, 5441, 6880, 5698, 3796})  # 5698 생리통, 3796 요통


def docs_from_text(diagnosis: str | None, prefetched: dict[str, dict], other_disease: bool = False) -> list[int]:
    """진단명 글자 → 문서 번호 (질병분류기호가 없을 때). 긴 말부터 보고, 같은 문서는 한 번만.

    '열'은 다른 병이 없을 때만 발열 문서로 본다('수두, 열'의 열은 수두 증상). 열이 나는 병이 아닌 문서(FEVERLESS_DOCS, 변비)만
    찾았으면 '열'도 쓴다('미열과 변비' → 대변 이상 + 발열, #181 리뷰). other_disease: 이 글 밖에서 이미 열이 날 수 있는 병을
    찾았다 (가이드가 쉬운 병명을 코드로 바꿔 찾은 경우, kdca_home_care.docs_by_name)."""
    text = (diagnosis or "").replace(" ", "")
    if not text:
        return []
    found: list[int] = []
    titles: dict[int, str] = {}
    for sn, raw in prefetched.items():
        title = re.sub(r"\(.*?\)", "", raw.get("title") or "").replace(" ", "")
        if len(title) >= 2 and title in text:
            titles[int(sn)] = title
    # 더 긴 병명 안에만 든 제목은 다른 병이다 ('편두통' 글이 「편두통」과 「두통」 둘 다 찾지 않게)
    for sn, title in titles.items():
        rest = text
        for longer in titles.values():
            if title != longer and title in longer:
                rest = rest.replace(longer, "|")
        if title in rest:
            found.append(sn)
    for word, sn in sorted(DIAGNOSIS_WORDS.items(), key=lambda kv: -len(kv[0])):
        fever_disease = any(s not in FEVERLESS_DOCS for s in found)
        if word.replace(" ", "") in text and sn not in found and (word != "열" or not (fever_disease or other_disease)):
            found.append(sn)
    return found


def docs_for_sns(
    sns: list[int],
    age_years: int | None,
    allergy_hint: bool = False,
    table: dict[str, dict] | None = None,
    text: str = "",
    age_months: int | None = None,
) -> list[KdcaDoc]:
    """병명 글자로 찾은 문서 번호 → 쓸 문서 (주어진 순서, 같은 문서는 한 번만).

    문서를 거는 연결표 줄의 넣을 말·뺄 말을 건다(doc_for_sn). 문서 번호만으로는 어느 병인지 모르니, 그 문서를 거는 줄이
    모두 나이·알레르기 조건(when)을 통과할 때만 쓴다 (5727 크루프 문서는 J04 줄이 만 6세 이하라 7세부터는 병명으로 붙이지 않음).
    연결표가 걸지 않은 문서는 쓰지 않는다.
    """
    table = load_map() if table is None else table
    out: list[KdcaDoc] = []
    for sn in sns:
        rows = [d for e in table.values() for d in e["docs"] if d["sn"] == sn]
        if not rows or any(not _when_ok(d.get("when"), age_years, allergy_hint, age_months) for d in rows):
            continue
        doc = doc_for_sn(sn, table, text=text)
        if doc and all(d.sn != sn for d in out):
            out.append(doc)
    return out
