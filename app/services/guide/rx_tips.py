"""처방 숫자와 일반 복약 팁 숫자가 같은 화면에서 다르게 보이지 않게 (특정 약·팁 id 하드코딩 없음). generator.assemble 끝에서 부른다.

 1) 숫자가 든 약 계열 팁('하루 N회', 'N시간 간격'): 같은 계열 약의 처방 숫자(같은 차원)와 비교
    - 처방에 그 숫자가 없으면 그대로(새 숫자를 만들지 않음) / 같거나 처방이 상한 안이면 그대로
    - 처방이 더 엄격하면 팁 문장을 숨긴다(처방 숫자는 복용법 칸·체크리스트에 이미 있음)
    - 처방이 일반 안내보다 느슨하면 어느 쪽도 고쳐 쓰지 않고, 팁을 숨기고 그 약 카드에 약사 확인을 켠다
 2) 약 카드 how_to_give·cautions에 처방과 같은 차원의 다른 숫자가 있으면 그 문장을 뺀다(처방 숫자가 우선).
근거: docs/experiments/복약가이드_안전보정_통합검증_2026-12-10.md '기능별 실험 근거' (S7, 전문가 검토 전).
"""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any

COUNT = re.compile(r"하루\s*(?:최대\s*)?(\d+)\s*(?:회|번)|1일\s*(?:최대\s*)?(\d+)\s*회")
INTERVAL = re.compile(r"(\d+)\s*(?:~\s*\d+\s*)?시간\s*(?:이상\s*)?간격")
REASON = "처방된 복용 횟수·간격이 일반 안내 숫자와 달라요. 먹이기 전에 약사에게 확인해 주세요"


def nums(text: str | None) -> list[tuple[str, int]]:
    out = [("count", int(a or b)) for a, b in COUNT.findall(text or "")]
    out += [("interval", int(a)) for a in INTERVAL.findall(text or "")]
    return out


def rx_of(m: dict[str, Any], schedule: dict[str, Any] | None) -> dict[str, int | None]:
    cnt_max = int(m["max_daily_count"]) if m.get("max_daily_count") else None
    fixed = None if m.get("as_needed") else (int(m["daily_count"]) if m.get("daily_count") else None)
    iv = schedule.get("min_interval_hours") if schedule else None
    usage = m.get("usage") or ""
    if not iv:
        x = INTERVAL.search(usage)
        iv = int(x.group(1)) if x else None
    if cnt_max is None:
        x = re.search(r"(?:1일|하루)\s*최대\s*(\d+)\s*(?:회|번)", usage)
        cnt_max = int(x.group(1)) if x else None
    return {"max": cnt_max, "fixed": fixed, "interval": iv}


def compare(dim: str, v: int, rx: dict[str, int | None]) -> str:
    """팁 숫자 v(상한 횟수 / 최소 간격) vs 처방 → none / ok / stricter / looser"""
    if dim == "count":
        if rx["max"] is not None:
            return "ok" if rx["max"] == v else ("stricter" if rx["max"] < v else "looser")
        if rx["fixed"] is not None:
            return "ok" if rx["fixed"] <= v else "looser"
        return "none"
    if rx["interval"]:
        return "ok" if rx["interval"] == v else ("stricter" if rx["interval"] > v else "looser")
    return "none"


def guard(  # noqa: C901
    guide: dict[str, Any],
    medications: list[dict[str, Any]],
    tips: dict[str, Any],
    ingredient_classes: Callable[..., list[str]],
) -> dict[str, Any]:
    cards = {c["medication_id"]: c for c in guide.get("medications") or []}
    tip_class = {i["id"]: cls for cls, its in tips["classes"].items() for i in its}
    cls_of = {
        m["medication_id"]: ingredient_classes(m.get("ingredient"), tips["ingredient_to_class"]) for m in medications
    }
    rx = {m["medication_id"]: rx_of(m, (cards.get(m["medication_id"]) or {}).get("schedule")) for m in medications}
    keep = []
    for it in guide.get("with_this_medicine") or []:
        tc = tip_class.get(it.get("template_item_id"))
        ns = nums(it.get("text"))
        mids = [mid for mid, cl in cls_of.items() if tc and tc in cl] if tc and tc != "common" else []
        verdicts = [(mid, compare(dim, v, rx[mid])) for dim, v in ns for mid in mids]
        bad = [(mid, j) for mid, j in verdicts if j in ("stricter", "looser")]
        if not bad:
            keep.append(it)
            continue
        for mid, j in bad:
            if j == "looser" and mid in cards:
                pc = cards[mid].setdefault("pharmacist_check", {})
                pc["needed"] = True
                pc["reason"] = ("; ".join(r for r in dict.fromkeys([pc.get("reason"), REASON]) if r))[:80]
    guide["with_this_medicine"] = keep
    for mid, c in cards.items():
        r = rx.get(mid)
        if not r:
            continue
        for fld in ("how_to_give", "cautions"):
            out = []
            for t in c.get(fld) or []:
                conflict = False
                for dim, v in nums(t):
                    if dim == "count" and (r["max"] or r["fixed"]) and v not in {r["max"], r["fixed"]}:
                        conflict = True
                    if (
                        dim == "interval"
                        and r["interval"]
                        and v != r["interval"]
                        and not re.search(r"철분|제산제|우유|다른 약", t)
                    ):
                        conflict = True
                if not (conflict and len(c.get(fld) or []) > 1):  # 문장이 하나뿐이면 칸을 비우지 않는다
                    out.append(t)
            c[fld] = out
    return guide
