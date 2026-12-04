"""질병분류기호(KCD) → 질병관리청 국가건강정보포털 문서 번호(cntntsSn).

연결표: app/data/kcd_kdca_map.json (코드가 읽는 값만)
왜 그렇게 정했는지: docs/references/질병관리청 문서 연결표 검수_12-02.md

match 값
- exact: 같은 병을 다루는 문서
- broader: 그 병을 포함하는 더 넓은 문서 (그 병에 해당하는 부분만 골라 써야 한다)
- conditional: 문서마다 붙은 when 조건에 맞을 때만 쓴다
- none: 맞는 문서 없음

when 조건
- max_age_years: 아이 나이(만)가 이 값 이하일 때만
- allergy_hint: True면 알레르기 단서(세부 코드·보호자 입력 병명)가 있을 때만, False면 없을 때만

focus (broader 문서에서 그 병 문장만 고를 때, 없어도 됨)
- include: 이 말 중 하나가 든 문장만 / exclude: 이 말이 든 문장은 빼기 (예: 수두와 대상포진 문서에서 수두만)
- sections: 생활 안내 절 말고도 쓸 절 (예: 본문이 '개요' 한 절뿐인 「대변 이상」). 분류는 '집에서 돌보기'

status가 done인 줄만 쓴다. 이 모듈은 문서 번호만 고른다. 원문을 불러오고 문장을 고르는 일은 하지 않는다.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import cache
from pathlib import Path

MAP_PATH = Path(__file__).resolve().parents[2] / "data" / "kcd_kdca_map.json"


@dataclass(frozen=True)
class KdcaDoc:
    code: str  # 연결표에서 걸린 코드 (예: 처방 'H101' → 'H10')
    sn: int
    match: str
    include: tuple[str, ...] = ()
    exclude: tuple[str, ...] = ()
    extra_sections: tuple[str, ...] = ()


@cache
def load_map(path: Path = MAP_PATH) -> dict[str, dict]:
    entries = json.loads(path.read_text(encoding="utf-8"))["entries"]
    return {e["code"]: e for e in entries if e.get("status") == "done"}


def _entry_for(code: str, table: dict[str, dict]) -> dict | None:
    """가장 긴 앞자리로 찾는다: 'K5900' → 'K590', 'H101' → 'H10'."""
    c = "".join(ch for ch in code.upper() if ch.isalnum())
    for n in range(len(c), 2, -1):
        if c[:n] in table:
            return table[c[:n]]
    return None


def _when_ok(when: dict | None, age_years: int | None, allergy_hint: bool) -> bool:
    if not when:
        return True
    if "max_age_years" in when and (age_years is None or age_years > when["max_age_years"]):
        return False
    return not ("allergy_hint" in when and bool(when["allergy_hint"]) != allergy_hint)


def docs_for(
    codes: list[str], age_years: int | None, allergy_hint: bool = False, table: dict[str, dict] | None = None
) -> list[KdcaDoc]:
    """처방 질병분류기호들 → 쓸 문서 (코드 순서대로, 같은 문서는 한 번만). 나이를 모르면 나이 조건 문서는 쓰지 않는다."""
    table = load_map() if table is None else table
    out: list[KdcaDoc] = []
    for code in codes:
        entry = _entry_for(code, table)
        if not entry or entry["match"] == "none":
            continue
        focus = entry.get("focus") or {}
        for doc in entry["docs"]:
            if _when_ok(doc.get("when"), age_years, allergy_hint) and all(d.sn != doc["sn"] for d in out):
                out.append(
                    KdcaDoc(
                        code=entry["code"],
                        sn=doc["sn"],
                        match=entry["match"],
                        include=tuple(focus.get("include", ())),
                        exclude=tuple(focus.get("exclude", ())),
                        extra_sections=tuple(focus.get("sections", ())),
                    )
                )
    return out
