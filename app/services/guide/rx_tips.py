"""처방 숫자와 일반 복약 팁 숫자가 같은 화면에서 다르게 보이지 않게 (특정 약·팁 id 하드코딩 없음). generator.assemble 끝에서 부른다.

 1) 숫자가 든 약 계열 팁('하루 N회', 'N시간 간격'): 같은 계열 약의 처방 숫자(같은 차원)와 비교
    - 처방에 그 숫자가 없으면 그대로(새 숫자를 만들지 않음) / 같거나 처방이 상한 안이면 그대로
    - 처방이 더 엄격하면 팁 문장을 숨긴다(처방 숫자는 복용법 칸·체크리스트에 이미 있음)
    - 처방이 일반 안내보다 느슨하면 어느 쪽도 고쳐 쓰지 않고, 팁을 숨기고 그 약 카드에 약사 확인을 켠다
 2) 약 카드 how_to_give·cautions에 처방과 맞지 않는 숫자가 있으면 그 문장을 뺀다(처방 숫자가 우선, card_conflict).
    상한 문장('하루 최대 5회까지')은 1)과 같은 compare 기준, 횟수를 정하는 문장은 처방 횟수와 같아야 한다.
    필요할 때 먹는 약의 '하루 4번 먹여요'(고정 횟수)는 처방 최대 횟수와 같아도 충돌로 본다(최대 ≠ 고정).
    틀린 횟수가 마지막 절이면 앞 절 안전 안내는 문장 끝을 바꿔 남긴다('…먹이고' → '…먹여요.').
    문장 수와 관계없이 문장마다 본다. '…먹이고, 발진이 생기면 …'처럼 절로 이어진 안전 안내는 남긴다.
    how_to_give에 처방과 맞는 숫자 문장이 남지 않으면 뺀 자리에 확인된 처방 숫자로만 쓴 문장 하나(rx_sentence).
    처방 숫자가 없으면 충돌로 보지 않아 그대로 둔다(숫자를 지어내지 않음). 최대 횟수는 '하루 최대 N번까지'로만 쓴다.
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
    return {"max": cnt_max, "fixed": fixed, "interval": iv, "as_needed": bool(m.get("as_needed"))}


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
                pc["reason"] = "; ".join(r for r in dict.fromkeys([pc.get("reason"), REASON]) if r)  # 80자는 끝에서
    guide["with_this_medicine"] = keep
    meds_by = {m["medication_id"]: m for m in medications}
    for mid, c in cards.items():
        r = rx.get(mid)
        if not r:
            continue
        for fld in ("how_to_give", "cautions"):
            before = c.get(fld) or []
            sents = [s for t in before for s in _sentences(t)]
            if not any(card_conflict(s, r) for s in sents):
                continue
            # 문장 수와 관계없이 처방과 다른 숫자 문장은 뺀다 (PR #152 추가 리뷰: 하나뿐이어도 그대로 두지 않음).
            # 먹이는 방법 칸에 처방과 맞는 숫자 문장이 남지 않으면, 처음 뺀 자리에 확인된 처방 숫자로만 만든 문장 하나.
            has_ok = any(nums(s) and not card_conflict(s, r) for s in sents)
            repl = rx_sentence(r, meds_by.get(mid) or {}) if fld == "how_to_give" and not has_ok else None
            out = []
            for t in before:
                fixed, repl = _drop_conflicts(t, r, repl)
                if fixed:
                    out.append(fixed)
            c[fld] = out  # 충돌은 처방 숫자가 있을 때만 생기므로 how_to_give는 rx_sentence로 비지 않는다
    return guide


# '하루 2번 먹이고(,) 발진이 생기면 멈춰요' → 앞 절과 뒤 절. 쉼표가 없어도 '-고·-며' 뒤에서 나눈다 (PR #152 추가 리뷰 5번:
# 쉼표 없이 이어진 문장은 통째로 빠져 발진 안내까지 사라졌다)
CLAUSE = re.compile(r"(?<=[가-힣][고며]),?\s+")


def _sentences(text: str) -> list[str]:
    return [s for s in re.split(r"(?<=[.!?])\s+", text or "") if s.strip()]


def _clauses(s: str) -> list[tuple[str, str]]:
    """문장 → [(절, 뒤 이음)]. 이음은 원래 글자(', ' 또는 ' ')를 그대로 둔다."""
    out, pos = [], 0
    for m in CLAUSE.finditer(s):
        out.append((s[pos : m.start()], m.group(0)))
        pos = m.end()
    out.append((s[pos:], ""))
    return out


def _drop_conflicts(text: str, r: dict[str, int | None], repl: str | None) -> tuple[str, str | None]:
    """칸 글 하나에서 처방과 맞지 않는 숫자 문장을 뺀다. 같은 문장의 다른 절(안전 안내)은 남긴다.
    repl이 있으면 처음 뺀 자리에 한 번 넣는다. → (남은 글, 아직 넣지 않은 repl)"""
    out = []
    for s in _sentences(text):
        if not card_conflict(s, r):
            out.append(s)
            continue
        segs = _clauses(s)
        keep = [(t, sep) for t, sep in segs if not card_conflict(t, r)]
        tail_bad = card_conflict(segs[-1][0], r)
        kept = None
        if len(segs) > 1 and keep:
            # 숫자가 틀린 절만 뺀다. 남는 절은 원래 이음(쉼표 있음·없음) 그대로 잇는다.
            # 틀린 절이 마지막이면 남는 앞 절 끝('…먹이고')을 문장 끝('…먹여요.')으로 바꾼다
            joined = "".join(t + (sep if i < len(keep) - 1 else "") for i, (t, sep) in enumerate(keep))
            kept = _end_clause(joined) if tail_bad else joined
        if kept and tail_bad:
            out.append(kept)
        if repl:
            out.append(repl)
            repl = None
        if kept and not tail_bad:
            out.append(kept)
    return " ".join(out), repl


def _end_clause(text: str) -> str | None:
    """'식후에 먹이고' → '식후에 먹여요.', '다시 먹이지 말고' → '다시 먹이지 마세요.' (절 끝 '-고·-며'만). 못 바꾸면 None."""
    m = re.fullmatch(r"(.*\S)(?:고|며)", text.rstrip(" ,"))
    end = _polite(m.group(1)) if m else None
    return f"{end}." if end else None


_MEDIAL_CONTRACT = {20: 6, 13: 14, 8: 9, 18: 4, 11: 10}  # ㅣ→ㅕ(먹여), ㅜ→ㅝ(멈춰), ㅗ→ㅘ(봐), ㅡ→ㅓ(써), ㅚ→ㅙ(돼)


def _polite(stem: str) -> str | None:
    """용언 줄기 → '-요' 끝 (규칙 활용만). 한글이 아니면 None."""
    if stem.endswith("지 말"):
        return stem[:-1] + "마세요"
    if stem.endswith("아니"):
        return stem + "에요"
    if stem.endswith("하"):
        return stem[:-1] + "해요"
    if stem.endswith("주"):
        return stem + "세요"
    ch = stem[-1]
    if not "가" <= ch <= "힣":
        return None
    code = ord(ch) - 0xAC00
    ini, med, fin = code // 588, (code % 588) // 28, code % 28
    if fin:
        return stem + ("아요" if med in (0, 8) else "어요")
    if med in _MEDIAL_CONTRACT:
        return stem[:-1] + chr(0xAC00 + ini * 588 + _MEDIAL_CONTRACT[med] * 28) + "요"
    return stem + ("요" if med in (0, 1, 4, 5) else "어요")


# 상한은 횟수에 바로 붙은 말만: '하루 최대 5번', '하루 5번까지(만)', '하루 5번을 넘기지', '하루 3번 이상 먹이지 마세요'.
# '하루 5번, 증상이 나아질 때까지'·'식후 30분 이내에 하루 4번'의 '까지·이내'는 횟수 상한이 아니다 (PR #152 추가 리뷰 4번)
CAP_AFTER = re.compile(
    r"\s*(?:까지|(?:을|를)?\s*넘(?:지|기지|게|으면)|이하|이상\s*(?:은\s*)?(?:먹이지|먹지|쓰지|사용하지|주지))"
)


def _is_cap(text: str, m: re.Match[str]) -> bool:
    return "최대" in m.group(0) or bool(CAP_AFTER.match(text, m.end()))


def card_conflict(text: str, r: dict[str, int | None]) -> bool:
    """카드 문장의 숫자가 처방과 맞지 않는가. 상한 문장('하루 최대 5회까지')은 팁과 같은 compare 기준,
    횟수를 정하는 문장('하루 2번 먹여요')은 처방 횟수와 같아야 한다. 필요할 때 먹는 약에는 횟수를 정하는 문장을
    두지 않는다(상한 문장만, PR #152 추가 리뷰)."""
    for v in (int(a) for a in INTERVAL.findall(text)):
        if r["interval"] and v != r["interval"] and not re.search(r"철분|제산제|우유|다른 약", text):
            return True
    for m in COUNT.finditer(text):
        v = int(m.group(1) or m.group(2))
        if _is_cap(text, m):  # 그 횟수에 붙은 상한 표현만 (문장 안 다른 곳의 '까지·이내'는 보지 않음)
            if compare("count", v, r) in ("stricter", "looser"):
                return True
        elif r["fixed"] is not None:
            if v != r["fixed"]:
                return True
        elif r.get("as_needed"):
            return True  # 필요할 때 먹는 약에 '하루 4번 먹여요' 같은 고정 횟수 문장은 확인된 처방이 아님 (최대 횟수와 구분)
        elif r["max"] is not None and v > r["max"]:
            return True
    return False


def rx_sentence(r: dict[str, int | None], med: dict[str, Any]) -> str | None:
    """확인된 처방 숫자(하루 횟수 또는 하루 최대 횟수)만으로 쓴 먹이는 방법 문장.
    숫자가 없으면 None, 필요할 때 먹는 약이면 숫자 없는 문장(약사 확인)."""
    verb = "먹여요" if (med.get("route") or "내복") in ("내복", "경구", "ORAL") else "써요"
    gap = f"{r['interval']}시간 이상 간격을 두고 " if r["interval"] else ""
    if r["fixed"] is not None:
        return f"하루 {r['fixed']}번, 처방받은 대로 {verb}."
    if r["max"] is not None:
        return f"필요할 때만, {gap}하루 최대 {r['max']}번까지 처방받은 대로 {verb}."
    if gap:
        return f"{gap}처방받은 대로 {verb}."
    if r.get("as_needed") or med.get("as_needed"):  # 숫자 없이: 횟수·간격을 지어내지 않음
        may = "먹여도" if verb == "먹여요" else "써도"
        return f"필요할 때만 처방받은 대로 {verb}. 하루 몇 번까지 {may} 되는지는 약사에게 확인해 주세요."
    return None
