"""배치가 다른 약봉투(좌우 반전, 2줄 헤더, 표형/다열 카드형, 분리형 용량) 공통 파서.

양식 이름('b', 'c')으로 분기하지 않고 기하·구조 특징만으로 읽는다.
1. detect_panels: 영수증 고유 표지 위치로 좌·우 반전을 자동 판별해 (영수증, 복약안내)로 분리한다.
2. read_receipt_drugs_flexible: 1~2줄 헤더 + 숫자 열 우선 분리(긴 약 이름 침범 허용) + 1:1 행 검증.
3. read_guide_blocks_flexible: 표형(1열) / 카드형(다열 격자) 자동 판별, 필요시·1일 최대 횟수·약국 안내 추출.
4. merge_guide_and_receipt: 복약안내 블록과 영수증 약이 개수 일치·1:1 유일 매칭일 때만 결합한다.
   결합에 실패하면 빈 목록을 돌려줘 기존 영수증 단독 경로(0.59 상한, RETAKE)를 유지한다.
"""

from __future__ import annotations

import re
from statistics import median
from typing import Any

from ocr.bag_missing_drug_check import brand_key, printed_drug_names
from ocr.ocr_confidence_policy import UNSURE_DOSE_CONFIDENCE
from ocr.text_layout_utils import (
    average_confidence,
    build_rows,
    compact,
    pieces_of,
    to_number,
)

NUMBER = re.compile(r"^\d+(?:\.\d+)?$")
# CLOVA가 '0.90'을 '0.'과 '90' 두 상자로 나누거나 '4. 00'처럼 띄어 읽은 숫자 (기존 파서 DOSE_NUMBER 방어와 같은 문제)
BROKEN_DECIMAL_HEAD = re.compile(r"^\d+\.$")
DIGITS = re.compile(r"^\d+$")
SPACED_DECIMAL = re.compile(r"^(\d+)\.\s+(\d+)$")
# 영수증 '총투'(총투약량)가 '투약량 × 횟수 × 일수'(또는 포장 수 '횟수 × 일수')와 이만큼 넘게 다르면 숫자를 다시 보게 한다.
# 반올림(0.9 × 3 × 7 = 18.9 → 19)은 허용한다.
TOTAL_TOLERANCE_RATIO = 0.1
TOTAL_TOLERANCE_ABS = 1.0
AS_NEEDED_WORD = re.compile(r"필요\s*시")
# '필요시' 뒤에 이 말이 오면 복용 지시가 아니라 안내 문구다 ('이상반응 필요시 의사와 상담하세요')
AS_NEEDED_GUIDANCE_AFTER = re.compile(r"^\s*(?:에는?\s*)?(?:의사|약사|상담|병원|중단|내원|진료|문의|연락)")
# '필요시' 뒤 같은 마디에 이 말이 있어도 안내 문구다 ('필요시 복용을 중단하고 상담하세요')
AS_NEEDED_GUIDANCE_IN_CLAUSE = re.compile(r"중단|상담|의사|약사|병원|내원|진료|문의")
# '필요시' 뒤에 이 말이 오면 복용 지시다 ('필요시 복용', '필요시 1포 먹이세요')
AS_NEEDED_DOSE_AFTER = re.compile(r"^[^.。!?]{0,12}?(?:복용|투여|투약|사용|먹)")
# '※ 필요시'처럼 지시 표지로 시작하는 문구
AS_NEEDED_MARK_BEFORE = re.compile(r"[※*]\s*$")
MAX_DAILY_WORD = re.compile(r"(?:1\s*일|하루)\s*최대\s*\(?\s*\d+\s*\)?\s*(?:회|번)")

RECEIPT_ANCHORS = (
    "약제비계산서",
    "영수증번호",
    "약제비총액",
    "본인부담금",
    "보험자부담금",
    "비급여(전액본인)",
    "총수납금액",
    "사업자등록번호",
    "사업장소재지",
)
RECEIPT_LEFT_LABELS = (
    "영수증번호",
    "환자성명",
    "조제일자",
    "약제비총액",
    "본인부담금",
    "보험자부담금",
    "비급여(전액본인)",
    "총수납금액",
    "사업자등록번호",
    "사업장소재지",
    "발행일",
)
GUIDE_ANCHORS = (
    "조제약",
    "복약안내",
    "처방전발행기관",
    "처방전교부번호",
    "처방전",
    "환자정보",
    "병원정보",
    "약품사진",
    "주의사항",
)

# 영수증 약품표 열 헤더 형태 (#190 HEADER_PATTERNS 철학)
DOSE_COL_RE = re.compile(r"(?:1회)?(?:투약|투여|두여|복용)량")
COUNT_COL_RE = re.compile(r"(?:1?일)?(?:투약|투여|두여|복용)?횟수")
DAYS_COL_RE = re.compile(r"(?:총)?(?:투약|투여|두여|복용)?일수")
TOTAL_COL_RE = re.compile(r"총(?:투약?|투여|두여|량)")

# 카드 배지 분류용 키워드
STORAGE_BADGE_RE = re.compile(r"(?:실온|냉장|상온|서늘한\s*곳|차광|밀폐)\s*보관")
CAUTION_BADGE_RE = re.compile(r"주의|흔들어|물\s*충분히|졸음|손떨림|식후|식전|냉장\s*금지|금지|피하")
FOOTNOTE_RE = re.compile(
    r"테스트용|가상\s*[약악]봉투|실제\s*인물|본인의\s*약은|처방조제된\s*약은|이\s*계산서|세부내역을\s*요구"
)
CHECKBOX_MARKS = ("□", "☐", "☑", "✓", "✔", "■", "▢")
# 카드형에서 열의 마지막 카드는 아래 끝이 없다. [분류] 줄 아래로 이 배수(글자 높이)까지만 카드로 본다.
# (샘플 카드 내용은 [분류] 아래 5배 안쪽, 같은 열 카드 간격은 약 10배)
CARD_MAX_BELOW_ANCHOR = 9.0
PATIENT_NIM_RE = re.compile(r"^([가-힣]{2,5})\s*님$")
NAME_HEAD_RE = re.compile(r"[(\[/（［／]")
LOOKS_SUFFIX_RE = re.compile(r"_\s*\((.*)$")


def _matches_any_prefix(text: str, prefixes: tuple[str, ...]) -> bool:
    c = compact(text).rstrip(":")
    return any(c == p or c.startswith(p) for p in prefixes)


def _find_vertical_gutter(boxes: list[Any], search_lo: float, search_hi: float) -> float | None:
    """[search_lo, search_hi] 구간에서 글자 상자가 하나도 걸치지 않는 가장 넓은 수직 빈틈의 중앙 x."""
    if search_hi <= search_lo:
        return None
    intervals = sorted(
        (max(b.x0, search_lo), min(b.x1, search_hi))
        for b in boxes
        if b.x1 > search_lo and b.x0 < search_hi and not FOOTNOTE_RE.search(b.text)
    )
    if not intervals:
        return (search_lo + search_hi) / 2
    merged: list[tuple[float, float]] = [intervals[0]]
    for lo, hi in intervals[1:]:
        if lo <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], hi))
        else:
            merged.append((lo, hi))

    gaps: list[tuple[float, float]] = []
    if merged[0][0] > search_lo:
        gaps.append((search_lo, merged[0][0]))
    for i in range(len(merged) - 1):
        gaps.append((merged[i][1], merged[i + 1][0]))
    if merged[-1][1] < search_hi:
        gaps.append((merged[-1][1], search_hi))
    if not gaps:
        return None
    best_lo, best_hi = max(gaps, key=lambda g: g[1] - g[0])
    return (best_lo + best_hi) / 2 if best_hi - best_lo >= 5.0 else None


def _receipt_table_right(boxes: list[Any], limit_x: float) -> float:
    """limit_x 왼쪽 영수증 약품표 머리글(투약량·횟수·일수·총투) 중 가장 오른쪽 끝 x. 못 찾으면 -inf."""
    found = _find_receipt_headers(build_rows([b for b in boxes if b.x1 < limit_x]))
    if not found:
        return float("-inf")
    return max(cell.x1 for cell in found[1].values())


def detect_panels(boxes: list[Any]) -> tuple[list[Any], list[Any]]:
    """영수증 고유 표지 위치와 수직 빈틈(gutter)으로 좌·우 반전을 자동 판별해 (receipt, guide)로 나눈다."""
    if not boxes:
        return [], []
    min_x = min(b.x0 for b in boxes)
    max_x = max(b.x1 for b in boxes)
    mid_x = (min_x + max_x) / 2
    med_h = median(b.h for b in boxes)

    r_anchors = [b for b in boxes if _matches_any_prefix(b.text, RECEIPT_ANCHORS)]
    if not r_anchors:
        return [], list(boxes)

    receipt_on_left = median(b.x0 for b in r_anchors) < mid_x
    margin = max(12.0, 0.8 * med_h)

    if not receipt_on_left:
        # 영수증이 오른쪽 (예: c 양식 계열): 영수증 왼쪽 라벨 열 바로 왼쪽의 좁은 구간에서만 빈틈을 찾는다.
        # (탐색 구간을 너무 넓히면 2열 약 카드 사이의 공백을 분할선으로 오인할 수 있다.)
        right_labels = [b for b in boxes if b.x0 >= mid_x and _matches_any_prefix(b.text, RECEIPT_LEFT_LABELS)]
        edge_anchors = right_labels or [b for b in r_anchors if b.x0 >= mid_x] or r_anchors
        right_edge = min(b.x0 for b in edge_anchors)
        gutter = _find_vertical_gutter(boxes, right_edge - 4 * med_h, right_edge)
        split_x = gutter if gutter is not None else right_edge - margin
        receipt = [b for b in boxes if b.cx >= split_x]
        guide = [b for b in boxes if b.cx < split_x]
        return receipt, guide

    # 영수증이 왼쪽 (예: a·b 양식 계열)
    r_left_max = max(b.x1 for b in r_anchors if b.x0 < mid_x) if any(b.x0 < mid_x for b in r_anchors) else mid_x
    g_anchors = [
        b
        for b in boxes
        if b.x0 > r_left_max + 2 * med_h
        and b.x0 < min_x + 0.65 * (max_x - min_x)
        and _matches_any_prefix(b.text, GUIDE_ANCHORS)
    ]
    if g_anchors:
        # 복약안내 상단 앵커(처방전·환자정보 등)보다 왼쪽에서 영수증~복약안내 사이의 가장 넓은 수직 빈틈을 찾는다.
        # (상단 메타가 들여쓰기돼 있어도 표 본문 약품명이 영수증 쪽으로 잘리지 않는다.)
        g_left = min(b.x0 for b in g_anchors)
        # 영수증 약품표 숫자 열(일수·총투)의 오른쪽부터 찾는다. 라벨 오른쪽 끝부터 찾으면 표 안쪽 공백을 분할선으로 잡는다.
        search_lo = max(r_left_max, _receipt_table_right(boxes, g_left))
        gutter = _find_vertical_gutter(boxes, search_lo if search_lo < g_left else r_left_max, g_left)
        split_x = gutter if gutter is not None else g_left - max(18.0, 1.0 * med_h)
        receipt = [b for b in boxes if b.cx < split_x]
        guide = [b for b in boxes if b.cx >= split_x]
        return receipt, guide

    return list(boxes), []


# ------------------------------------------------------------------ 2. 일반화 영수증 약품표
class _HeaderCell:
    def __init__(self, text: str, boxes: list[Any]):
        self.text = text
        self.boxes = boxes
        self.x0 = min(b.x0 for b in boxes)
        self.x1 = max(b.x1 for b in boxes)
        self.y0 = min(b.y0 for b in boxes)
        self.y1 = max(b.y1 for b in boxes)
        self.cx = (self.x0 + self.x1) / 2
        self.cy = (self.y0 + self.y1) / 2
        self.h = max(self.y1 - self.y0, 1.0)


def _match_header_columns(cells: list[_HeaderCell]) -> dict[str, _HeaderCell] | None:
    """단일/결합 헤더 셀 목록에서 왼쪽→오른쪽 순서의 투약량·횟수·일수(+총투) 열을 찾는다."""
    dose = [c for c in cells if DOSE_COL_RE.fullmatch(c.text)]
    count = [c for c in cells if COUNT_COL_RE.fullmatch(c.text)]
    days = [c for c in cells if DAYS_COL_RE.fullmatch(c.text)]
    if not (dose and count and days):
        return None
    for d in sorted(dose, key=lambda c: c.cx):
        for cnt in sorted(count, key=lambda c: c.cx):
            if cnt.cx <= d.cx:
                continue
            for dy in sorted(days, key=lambda c: c.cx):
                if dy.cx <= cnt.cx:
                    continue
                found: dict[str, _HeaderCell] = {"투약량": d, "횟수": cnt, "일수": dy}
                totals = [c for c in cells if c.cx > dy.cx and TOTAL_COL_RE.fullmatch(c.text)]
                if totals:
                    found["총투"] = min(totals, key=lambda c: c.cx)
                return found
    return None


def _combine_two_header_rows(top_row: list[Any], bot_row: list[Any]) -> list[_HeaderCell]:
    """2줄로 나뉜 머리글('1회'/'투약량', '일투여'/'횟수', '총투약'/'일수')을 세로로 합친 셀 목록."""
    cells: list[_HeaderCell] = []
    used_top: set[int] = set()
    for bot in bot_row:
        bot_w = max(bot.x1 - bot.x0, bot.h)
        best_idx, best_dist = None, None
        for idx, top in enumerate(top_row):
            if idx in used_top:
                continue
            dy = bot.cy - top.cy
            if dy <= 0 or dy > 3.2 * max(top.h, bot.h):
                continue
            overlap = min(top.x1, bot.x1) - max(top.x0, bot.x0)
            dist = abs(top.cx - bot.cx)
            if overlap > 0 or dist < max(bot_w, top.x1 - top.x0) * 0.9:
                if best_dist is None or dist < best_dist:
                    best_idx, best_dist = idx, dist
        if best_idx is not None:
            used_top.add(best_idx)
            top = top_row[best_idx]
            cells.append(_HeaderCell(compact(top.text + bot.text), [top, bot]))
        else:
            cells.append(_HeaderCell(compact(bot.text), [bot]))
    for idx, top in enumerate(top_row):
        if idx not in used_top:
            cells.append(_HeaderCell(compact(top.text), [top]))
    return cells


def _find_receipt_headers(rows: list[list[Any]]) -> tuple[int, dict[str, _HeaderCell]] | None:
    """영수증 약품표 헤더(1줄 또는 2줄)를 찾아 (데이터 시작 행 인덱스, 열 헤더 dict)를 돌려준다."""
    for r, row in enumerate(rows):
        single = [_HeaderCell(compact(b.text), [b]) for b in row]
        matched = _match_header_columns(single)
        if matched:
            return r + 1, matched
        if r + 1 < len(rows):
            combined = _combine_two_header_rows(row, rows[r + 1])
            matched = _match_header_columns(combined)
            if matched:
                return r + 2, matched
    return None


def _cluster_by_level(items: list[tuple[float, Any]], tol: float) -> list[list[Any]]:
    """기울기 보정 y값(level)이 tol 이내인 상자들을 같은 행으로 묶는다."""
    if not items:
        return []
    clustered: list[list[tuple[float, Any]]] = []
    for y, item in sorted(items, key=lambda pair: pair[0]):
        if clustered and abs(y - median(p[0] for p in clustered[-1])) <= tol:
            clustered[-1].append((y, item))
        else:
            clustered.append([(y, item)])
    return [[item for _, item in grp] for grp in clustered]


def _receipt_column_geometry(cols: list[tuple[str, _HeaderCell]]) -> tuple[list[float], float, float]:
    """숫자 열 중심 기반 Voronoi x 경계 목록, 첫 열-둘째 열 간격, 기울기."""
    gap_01 = max(cols[1][1].cx - cols[0][1].cx, 1.0)
    gap_last = max(cols[-1][1].cx - cols[-2][1].cx, 1.0)
    left_edge = min(cols[0][1].x0 - 0.25 * gap_01, cols[0][1].cx - 0.55 * gap_01)
    right_edge = cols[-1][1].cx + 0.65 * gap_last
    mids = [(cols[i][1].cx + cols[i + 1][1].cx) / 2 for i in range(len(cols) - 1)]
    raw_tilt = (cols[-1][1].cy - cols[0][1].cy) / max(cols[-1][1].cx - cols[0][1].cx, 1.0)
    tilt = raw_tilt if abs(raw_tilt) < 0.15 else 0.0
    return [left_edge, *mids, right_edge], gap_01, tilt


class _NumberBox:
    """둘로 나뉜 소수('0.' + '90')를 합치거나 깨진 소수('4.')를 고친 숫자 상자. unsure면 칸 신뢰도를 낮춘다."""

    def __init__(self, text: str, parts: list[Any], *, unsure: bool = False):
        self.text = text
        self.parts = parts
        self.unsure = unsure
        self.x0 = min(b.x0 for b in parts)
        self.x1 = max(b.x1 for b in parts)
        self.y0 = min(b.y0 for b in parts)
        self.y1 = max(b.y1 for b in parts)
        self.cx = (self.x0 + self.x1) / 2
        self.cy = (self.y0 + self.y1) / 2
        self.h = max(self.y1 - self.y0, 1.0)
        confs = [b.confidence for b in parts if isinstance(b.confidence, int | float)]
        self.confidence = min(confs) if confs else None


def _column_index(x: float, bounds: list[float]) -> int | None:
    for idx in range(len(bounds) - 1):
        if bounds[idx] <= x <= bounds[idx + 1]:
            return idx
    return None


def _repair_split_numbers(data_boxes: list[Any], bounds: list[float]) -> list[Any]:
    """숫자 열 안의 '0.' + '90'처럼 나뉜 소수를 같은 행·같은 열에서 하나로 합친다.

    합칠 짝이 없는 '4.'은 버리지 않고 '4'로 읽되 그 칸을 확인 필요(unsure)로 남긴다.
    버리면 옆 상자('90')만 남아 1회 용량이 100배로 조용히 바뀐다.
    """
    out: list[Any] = []
    used: set[int] = set()
    for box in sorted(data_boxes, key=lambda b: b.x0):
        if id(box) in used:
            continue
        text = box.text.strip()
        spaced = SPACED_DECIMAL.fullmatch(text)
        if spaced:
            out.append(_NumberBox(f"{spaced.group(1)}.{spaced.group(2)}", [box]))
            continue
        if not BROKEN_DECIMAL_HEAD.fullmatch(text) or _column_index(box.cx, bounds) is None:
            out.append(box)
            continue
        col = _column_index(box.cx, bounds)
        partner = next(
            (
                b
                for b in sorted(data_boxes, key=lambda b: b.x0)
                if id(b) not in used
                and b is not box
                and DIGITS.fullmatch(b.text.strip())
                and abs(b.cy - box.cy) < 0.5 * min(b.h, box.h)
                and -0.3 * box.h <= b.x0 - box.x1 <= 0.8 * box.h
                and _column_index((box.x0 + b.x1) / 2, bounds) == col
            ),
            None,
        )
        if partner is not None:
            used.add(id(partner))
            out.append(_NumberBox(text + partner.text.strip(), [box, partner]))
        else:
            out.append(_NumberBox(text.rstrip("."), [box], unsure=True))
    return out


def _column_of_number(box: Any, cols: list[tuple[str, _HeaderCell]], bounds: list[float]) -> str | None:
    if not NUMBER.match(box.text):
        return None
    idx = _column_index(box.cx, bounds)
    return cols[idx][0] if idx is not None else None


def _extract_receipt_name_rows(
    data_boxes: list[Any],
    num_box_ids: set[int],
    num_rows: list[tuple[float, dict[str, list[Any]]]],
    *,
    name_start_limit: float,
    med_h: float,
    row_tol: float,
    level: Any,
) -> list[tuple[float, list[Any]]]:
    max_num_y = max(y for y, _ in num_rows)
    min_num_y = min(y for y, _ in num_rows)
    name_entries = [
        (ly, b)
        for b in data_boxes
        if id(b) not in num_box_ids
        and b.x0 < name_start_limit
        and not FOOTNOTE_RE.search(b.text)
        and min_num_y - 3.0 * med_h <= (ly := level(b)) <= max_num_y + 3.0 * med_h
    ]
    out: list[tuple[float, list[Any]]] = []
    for grp in _cluster_by_level(name_entries, row_tol):
        ordered = sorted(grp, key=lambda b: b.x0)
        text = " ".join(b.text for b in ordered).strip()
        if text and not FOOTNOTE_RE.search(text) and re.search(r"[가-힣A-Za-z]", text):
            out.append((median(level(b) for b in ordered), ordered))
    return out


def _build_receipt_item(
    parts: list[Any], by_col: dict[str, list[Any]], cols: list[tuple[str, _HeaderCell]]
) -> dict[str, Any] | None:
    values: dict[str, Any] = {}
    cell_conf: dict[str, Any] = {}
    for key, _ in cols:
        boxes_in_cell = by_col[key]
        # 한 칸에 숫자가 둘 이상이면 겹침/오독으로 보고 그 칸을 비운다
        if len(boxes_in_cell) == 1:
            cell = boxes_in_cell[0]
            values[key] = to_number(cell.text)
            cell_conf[key] = cell.confidence
            # 깨진 소수점을 고친 칸이나 0 이하 숫자는 다시 보게 한다
            if getattr(cell, "unsure", False) or values[key] <= 0:
                cell_conf[key] = _capped(cell_conf[key], UNSURE_DOSE_CONFIDENCE)
        else:
            values[key] = None
            cell_conf[key] = None
    if values["투약량"] is None:
        return None
    return {
        "명칭": " ".join(b.text for b in parts),
        **values,
        "신뢰도": average_confidence(parts),
        "칸신뢰도": cell_conf,
        "글자상자": {"명칭": pieces_of(parts)},
    }


def _capped(confidence: Any, cap: float) -> float:
    return cap if not isinstance(confidence, int | float) else min(confidence, cap)


def _total_mismatch(item: dict[str, Any]) -> bool:
    """영수증 '총투'가 '투약량 × 횟수 × 일수'와도, 포장 수 '횟수 × 일수'와도 크게 다른지. 빈칸·0 이하는 보지 않는다."""
    values = [item.get(k) for k in ("투약량", "횟수", "일수", "총투")]
    if not all(isinstance(v, int | float) and not isinstance(v, bool) and v > 0 for v in values):
        return False
    dose, count, days, total = values
    candidates = (dose * count * days, count * days)
    return all(abs(total - c) > max(TOTAL_TOLERANCE_ABS, TOTAL_TOLERANCE_RATIO * c) for c in candidates)


def _pair_receipt_rows(
    name_rows: list[tuple[float, list[Any]]],
    num_rows: list[tuple[float, dict[str, list[Any]]]],
    cols: list[tuple[str, _HeaderCell]],
) -> list[dict[str, Any]]:
    if not name_rows or len(name_rows) != len(num_rows):
        return []
    name_h = median(b.h for _, grp in name_rows for b in grp)
    row_gap = (
        min(name_rows[i + 1][0] - name_rows[i][0] for i in range(len(name_rows) - 1))
        if len(name_rows) > 1
        else 2.2 * name_h
    )
    max_dy = min(0.45 * row_gap, 1.1 * name_h)
    items: list[dict[str, Any]] = []
    for (ny, parts), (my, by_col) in zip(name_rows, num_rows, strict=True):
        if abs(my - ny) > max_dy:
            return []
        item = _build_receipt_item(parts, by_col, cols)
        if item is None:
            return []
        items.append(item)
    return items


def read_receipt_drugs_flexible(receipt_boxes: list[Any]) -> list[dict[str, Any]]:
    """영수증 약품내역 표를 1~2줄 헤더 + 숫자 열 우선 분리 + 1:1 행 검증으로 읽는다.

    이름 수와 숫자 행 수가 다르거나 행 높이가 어긋나면 다른 약의 숫자가 붙지 않도록 []를 돌려준다.
    """
    found = _find_receipt_headers(build_rows(receipt_boxes)) if receipt_boxes else None
    if not found:
        return []
    start_row, headers = found
    data_boxes = [b for row in build_rows(receipt_boxes)[start_row:] for b in row]
    if not data_boxes:
        return []

    cols = [("투약량", headers["투약량"]), ("횟수", headers["횟수"]), ("일수", headers["일수"])]
    if "총투" in headers:
        cols.append(("총투", headers["총투"]))
    bounds, gap_01, tilt = _receipt_column_geometry(cols)
    origin_x = cols[0][1].cx
    level = lambda box: box.cy - tilt * (box.cx - origin_x)  # noqa: E731
    data_boxes = _repair_split_numbers(data_boxes, bounds)

    med_h = median(b.h for b in data_boxes)
    row_tol = max(0.55 * med_h, 6.0)
    num_entries = [(level(b), (col, b)) for b in data_boxes if (col := _column_of_number(b, cols, bounds)) is not None]
    if not num_entries:
        return []

    num_rows = [
        (median(level(b) for _, b in grp), {k: [b for col, b in grp if col == k] for k, _ in cols})
        for grp in _cluster_by_level(num_entries, row_tol)
    ]
    name_rows = _extract_receipt_name_rows(
        data_boxes,
        {id(b) for _, (_, b) in num_entries},
        num_rows,
        name_start_limit=cols[0][1].cx - 0.2 * gap_01,
        med_h=med_h,
        row_tol=row_tol,
        level=level,
    )
    return _pair_receipt_rows(name_rows, num_rows, cols)


# ------------------------------------------------------------------ 3. 일반화 복약안내 블록 (표형 / 카드형)
def _is_as_needed_instruction(text: str | None) -> bool:
    """'필요시'가 복용 지시인지. 주의·효능 문장 속 안내('필요시 의사와 상담')나 빈 체크 칸('□필요시')은 아니다.

    '필요시 복용/투여/사용/먹…', '1일 최대 N회'와 함께 나온 '필요시', '※ 필요시'만 인정한다.
    """
    text = text or ""
    has_max = bool(MAX_DAILY_WORD.search(text))
    for found in AS_NEEDED_WORD.finditer(text):
        after, before = text[found.end() :], text[: found.start()]
        clause = re.split(r"[.。!?·(]", after, maxsplit=1)[0][:15]
        if AS_NEEDED_GUIDANCE_AFTER.match(after) or AS_NEEDED_GUIDANCE_IN_CLAUSE.search(clause):
            continue
        if AS_NEEDED_DOSE_AFTER.match(after) or has_max or AS_NEEDED_MARK_BEFORE.search(before):
            return True
    return False


def _is_dose_text(text: str) -> bool:
    """복용법 칸으로 모을 문구: 필요시 복용 지시이거나 '1일 최대 N회'."""
    return _is_as_needed_instruction(text) or bool(MAX_DAILY_WORD.search(text))


def _is_handwriting_box_row(row: list[Any]) -> bool:
    """하단 '1일 ( )회 ...' 손글씨 복용표시 칸이나 '□식후 □필요시' 체크 칸 시작인지.

    '1일 최대 3회'는 인쇄된 복용 지시라 멈추지 않는다.
    """
    if not row:
        return False
    joined = compact("".join(b.text for b in row))
    if joined.startswith(CHECKBOX_MARKS) or sum(joined.count(mark) for mark in CHECKBOX_MARKS) >= 2:
        return True
    if not joined.startswith("1일") or MAX_DAILY_WORD.search(joined):
        return False
    return any(tok in joined for tok in ("회", "일분", "포/정", "시간마다"))


def _split_title_and_looks(boxes: list[Any]) -> tuple[str, list[Any], str | None]:
    """'광동푸로스판시럽_(맑은 갈색 현탁시럽)' → ('광동푸로스판시럽', 명칭 상자, '맑은 갈색 현탁시럽')."""
    ordered = sorted(boxes, key=lambda b: b.x0)
    full = " ".join(b.text for b in ordered).strip()
    match = LOOKS_SUFFIX_RE.search(full)
    if not match:
        return full, ordered, None
    name = full[: match.start()].strip()
    looks = match.group(1).strip().rstrip(")….") or None
    name_boxes = []
    for b in ordered:
        if "_(" in b.text or b.text.startswith("_"):
            head = b.text.split("_", maxsplit=1)[0].strip()
            if head:
                # 앞부분 텍스트만 조각으로 남길 수 있도록 얕은 래퍼 사용
                name_boxes.append(_TextSlice(head, b.confidence))
            break
        name_boxes.append(b)
    return name, name_boxes, looks


class _TextSlice:
    def __init__(self, text: str, confidence: Any):
        self.text = text
        self.confidence = confidence


BRACKET_CATEGORY = re.compile(r"\[([^\[\]]+)\]")


def _extract_category_from_text(text: str) -> str | None:
    """'[항생제] ...' 또는 '해열진통소염제 (NSAIDs ...)' → 분류명."""
    bracket = BRACKET_CATEGORY.search(text)
    if bracket:
        return bracket.group(1).strip() or None
    paren = re.match(r"^([가-힣·/\s]{2,20})\s*\([A-Za-z]", text.strip())
    if paren:
        return paren.group(1).strip() or None
    return None


def _find_tabular_header(rows: list[list[Any]]) -> tuple[int, Any, Any, Any] | None:
    for r, row in enumerate(rows):
        by_text = {compact(b.text): b for b in row}
        if "약품명" in by_text and any(k in by_text for k in ("복약안내", "주의사항", "효능")):
            guide_h = by_text.get("복약안내") or by_text.get("효능") or by_text.get("주의사항")
            photo_h = by_text.get("약품사진") or (
                by_text.get("주의사항") if "복약안내" in by_text and "주의사항" in by_text else None
            )
            return r, by_text["약품명"], guide_h, photo_h
    return None


def _build_tabular_block(
    body_rows: list[list[Any]], start: int, end: int, col_split: float, right_limit: float
) -> dict[str, Any] | None:
    name_boxes, looks_parts, effect_lines, dose_boxes, storage_parts, all_boxes = [], [], [], [], [], []
    guide_lines = []
    category: str | None = None
    for r in range(start, end):
        left_part = [b for b in body_rows[r] if b.x0 < col_split]
        mid_part = [b for b in body_rows[r] if col_split <= b.x0 < right_limit]
        all_boxes.extend(left_part + mid_part)
        if r == start:
            name_boxes.extend(left_part)
        elif left_part:
            looks_parts.append(" ".join(b.text for b in left_part).strip("() "))
        if not mid_part:
            continue
        mid_text = " ".join(b.text for b in mid_part).strip()
        line = BRACKET_CATEGORY.sub("", mid_text, count=1).strip() if r == start else mid_text
        if line:
            guide_lines.append(line)
        if r == start and category is None and (found_cat := _extract_category_from_text(mid_text)):
            category = found_cat
        elif _is_dose_text(mid_text):
            dose_boxes.extend(mid_part)
        elif STORAGE_BADGE_RE.search(mid_text) and len(mid_text) <= 20:
            storage_parts.append(mid_text)
        else:
            effect_lines.append(mid_text)
    if not name_boxes:
        return None
    dose_text = " ".join(b.text for b in dose_boxes).strip()
    return {
        "명칭": " ".join(b.text for b in name_boxes).strip(),
        "성상": " ".join(looks_parts).strip() or None,
        "분류": category,
        "효능": " ".join(effect_lines).strip() or None,
        "안내줄": guide_lines,
        "복용법": dose_text or None,
        "필요시": _is_as_needed_instruction(dose_text),
        "보관": " ".join(storage_parts).strip() or None,
        "주의사항": None,
        "신뢰도": average_confidence(all_boxes),
        "글자상자": {"명칭": pieces_of(name_boxes), "복용법": pieces_of(dose_boxes), "주의사항": []},
    }


def _parse_tabular_guide_blocks(guide_boxes: list[Any]) -> list[dict[str, Any]]:
    """표형(단일 세로 열 약 목록, 예: b 양식 계열) 복약안내 블록 읽기."""
    rows = build_rows(guide_boxes)
    header = _find_tabular_header(rows)
    if header is None:
        return []
    header_idx, name_header, guide_header, photo_header = header

    body_rows = []
    for row in rows[header_idx + 1 :]:
        if _is_handwriting_box_row(row):
            break
        if not FOOTNOTE_RE.search(" ".join(b.text for b in row)):
            body_rows.append(row)
    body_boxes = [b for row in body_rows for b in row]
    if not body_boxes:
        return []

    med_h = median(b.h for b in body_boxes)
    left_margin_limit = max(min(b.x0 for b in body_boxes) + 3.5 * med_h, name_header.x0 + 1.5 * med_h)
    right_limit = (photo_header.x0 - 20) if photo_header is not None else float("inf")

    starts, name_col_x1s = [], []
    for r, row in enumerate(body_rows):
        left_boxes = [b for b in row if b.x0 <= left_margin_limit]
        if left_boxes and not left_boxes[0].text.strip().startswith("(") and re.search(r"[가-힣]", left_boxes[0].text):
            starts.append(r)
            name_col_x1s.append(left_boxes[0].x1)
    if not starts:
        return []

    right_starts = [
        b.x0
        for r in starts
        for b in body_rows[r]
        if max(name_col_x1s, default=name_header.x1) - 10 < b.x0 < right_limit
    ]
    col_split = min(right_starts) - 10 if right_starts else (name_header.cx + guide_header.cx) / 2

    blocks = [
        block
        for s, e in zip(starts, [*starts[1:], len(body_rows)], strict=True)
        if (block := _build_tabular_block(body_rows, s, e, col_split, right_limit)) is not None
    ]
    return blocks


def _find_category_anchors(boxes: list[Any]) -> list[tuple[Any, list[Any]]]:
    anchors: list[tuple[Any, list[Any]]] = []
    for row in build_rows(boxes):
        i = 0
        while i < len(row):
            if row[i].text.startswith("["):
                for j in range(i, min(i + 4, len(row))):
                    if row[j].text.endswith("]"):
                        parts = row[i : j + 1]
                        joined = " ".join(p.text for p in parts)
                        if re.search(r"[가-힣]", joined) and joined not in ("[이름]", "[주민번호]"):
                            anchors.append((parts[0], parts))
                        i = j
                        break
            i += 1
    return anchors


def _card_column_bounds(cat_anchors: list[tuple[Any, list[Any]]], med_h: float) -> list[tuple[float, float]]:
    clusters: list[list[float]] = []
    for anchor, _ in sorted(cat_anchors, key=lambda pair: pair[0].x0):
        if clusters and abs(anchor.x0 - median(clusters[-1])) <= 6 * med_h:
            clusters[-1].append(anchor.x0)
        else:
            clusters.append([anchor.x0])
    starts = [median(c) - 3 * med_h for c in clusters]
    return [
        (float("-inf") if k == 0 else starts[k], float("inf") if k == len(starts) - 1 else starts[k + 1])
        for k in range(len(starts))
    ]


def _split_badge_chunks(row: list[Any]) -> list[list[Any]]:
    chunks: list[list[Any]] = []
    for b in row:
        if chunks and (
            b.x0 - chunks[-1][-1].x1 > 0.7 * b.h
            or STORAGE_BADGE_RE.fullmatch(b.text.strip())
            or STORAGE_BADGE_RE.fullmatch(chunks[-1][-1].text.strip())
        ):
            chunks.append([b])
        elif chunks:
            chunks[-1].append(b)
        else:
            chunks.append([b])
    return chunks


def _build_card_block(card_boxes: list[Any], cat_parts: list[Any]) -> dict[str, Any] | None:
    card_rows = build_rows(card_boxes)
    cat_ids = {id(p) for p in cat_parts}
    cat_row_idx = next((r for r, row in enumerate(card_rows) if any(id(b) in cat_ids for b in row)), None)
    if cat_row_idx is None or cat_row_idx == 0:
        return None

    name, name_boxes, looks = _split_title_and_looks(card_rows[cat_row_idx - 1])
    category = " ".join(p.text for p in cat_parts).strip("[] ") or None
    remainder = " ".join(b.text for b in card_rows[cat_row_idx] if id(b) not in cat_ids).strip()
    guide_lines = [remainder] if remainder else []
    dose_boxes, warning_boxes, storage_parts, effect_lines = [], [], [], []

    for row in card_rows[cat_row_idx + 1 :]:
        # 표형과 같이 카드 아래 손글씨 복용표시 칸('1일 ( )회', '□식후 □필요시')에서 멈춘다
        if _is_handwriting_box_row(row):
            break
        non_badge_texts: list[str] = []
        for chunk in _split_badge_chunks(row):
            text = " ".join(b.text for b in chunk).strip()
            guide_lines.append(text)
            if _is_dose_text(text):
                dose_boxes.extend(chunk)
            elif STORAGE_BADGE_RE.search(text) and not CAUTION_BADGE_RE.search(text) and len(text) <= 15:
                storage_parts.append(text)
            elif CAUTION_BADGE_RE.search(text) and len(text) <= 20 and not text.endswith(("다.", "요.")):
                warning_boxes.extend(chunk)
            else:
                non_badge_texts.append(text)
        if non_badge_texts:
            effect_lines.append(" ".join(non_badge_texts))

    dose_text = " ".join(b.text for b in dose_boxes).strip()
    return {
        "명칭": name,
        "성상": looks,
        "분류": category,
        "효능": " ".join(effect_lines).strip() or None,
        "안내줄": guide_lines,
        "복용법": dose_text or None,
        "필요시": _is_as_needed_instruction(dose_text),
        "보관": " ".join(storage_parts).strip() or None,
        "주의사항": " ".join(b.text for b in warning_boxes).strip() or None,
        "신뢰도": average_confidence(card_boxes),
        "글자상자": {
            "명칭": pieces_of(name_boxes),
            "복용법": pieces_of(dose_boxes),
            "주의사항": pieces_of(warning_boxes),
        },
    }


def _parse_card_grid_guide_blocks(guide_boxes: list[Any]) -> list[dict[str, Any]]:
    """다열 격자 카드형(예: c 양식 계열) 복약안내 블록 읽기."""
    clean_boxes = [
        b for row in build_rows(guide_boxes) if not FOOTNOTE_RE.search(" ".join(x.text for x in row)) for b in row
    ]
    if not clean_boxes:
        return []
    med_h = median(b.h for b in clean_boxes)
    cat_anchors = _find_category_anchors(clean_boxes)
    if not cat_anchors:
        return []

    raw_cards: list[tuple[float, int, dict[str, Any]]] = []
    for col_idx, (x_lo, x_hi) in enumerate(_card_column_bounds(cat_anchors, med_h)):
        col_boxes = [b for b in clean_boxes if x_lo <= b.x0 < x_hi]
        col_cats = sorted([(a, parts) for a, parts in cat_anchors if x_lo <= a.x0 < x_hi], key=lambda p: p[0].cy)
        card_tops = [
            max((b.cy for b in col_boxes if a.cy - 2.8 * a.h <= b.cy < a.cy - 0.35 * a.h), default=a.cy) - 0.6 * med_h
            for a, _ in col_cats
        ]
        for idx, (anchor, cat_parts) in enumerate(col_cats):
            y_lo = card_tops[idx]
            y_hi = card_tops[idx + 1] if idx + 1 < len(card_tops) else float("inf")
            y_hi = min(y_hi, anchor.cy + CARD_MAX_BELOW_ANCHOR * med_h)
            block = _build_card_block([b for b in col_boxes if y_lo <= b.cy < y_hi], cat_parts)
            if block is not None:
                raw_cards.append((y_lo, col_idx, block))

    raw_cards.sort(key=lambda item: (round(item[0] / max(4 * med_h, 1.0)), item[1]))
    return [block for _, _, block in raw_cards]


def read_guide_blocks_flexible(guide_boxes: list[Any]) -> list[dict[str, Any]]:
    """복약안내 영역에서 표형 → 카드형 순으로 약 안내 블록을 읽는다."""
    if not guide_boxes:
        return []
    tabular = _parse_tabular_guide_blocks(guide_boxes)
    if tabular:
        return tabular
    return _parse_card_grid_guide_blocks(guide_boxes)


# ------------------------------------------------------------------ 4. 복약안내 ↔ 영수증 1:1 안전 결합
def _norm_drug_name(name: str | None) -> str:
    head = NAME_HEAD_RE.split(name or "", maxsplit=1)[0].strip().rstrip("_….")
    return compact(head).lower()


def _name_match_score(guide_name: str | None, receipt_name: str | None) -> int:
    a, b = _norm_drug_name(guide_name), _norm_drug_name(receipt_name)
    if not a or not b:
        return 0
    if a == b:
        return 100
    ka, kb = brand_key(guide_name), brand_key(receipt_name)
    if ka and kb and len(ka) >= 3 and ka == kb:
        return 80
    shorter, longer = (a, b) if len(a) <= len(b) else (b, a)
    if len(shorter) >= 4 and longer.startswith(shorter):
        return 70
    return 0


def _merged_drug(g: dict[str, Any], r: dict[str, Any]) -> dict[str, Any]:
    """1:1로 짝지은 복약안내 블록(g)과 영수증 약(r)을 약 한 줄로 합친다."""
    g_name, r_name = g.get("명칭") or "", r.get("명칭") or ""
    # 본명이 더 온전한('…'가 없거나 긴) 쪽 이름과 상자를 선택
    g_clean, r_clean = _norm_drug_name(g_name), _norm_drug_name(r_name)
    use_guide_name = (len(g_clean) > len(r_clean)) or (len(g_clean) == len(r_clean) and "…" not in g_name)
    chosen_name = g_name if use_guide_name else r_name
    chosen_name_pieces = (
        (g.get("글자상자") or {}).get("명칭") if use_guide_name else (r.get("글자상자") or {}).get("명칭")
    )

    as_needed = bool(g.get("필요시"))
    r_cells = dict(r.get("칸신뢰도") or {})
    mismatched = []
    if not as_needed and _total_mismatch(r):
        # 총투가 맞지 않으면 숫자 중 하나를 잘못 읽은 것이다. 어느 칸인지 몰라 세 칸 모두 확인 필요로 둔다.
        for key, field in (("투약량", "dose_per_time"), ("횟수", "daily_count"), ("일수", "total_days")):
            r_cells[key] = _capped(r_cells.get(key), UNSURE_DOSE_CONFIDENCE)
            mismatched.append(field)
    confs = [c for c in (g.get("신뢰도"), r.get("신뢰도")) if isinstance(c, int | float)]
    avg_conf = round(sum(confs) / len(confs), 2) if confs else None

    return {
        "명칭": chosen_name,
        "성상": g.get("성상"),
        "분류": g.get("분류"),
        "효능": g.get("효능"),
        "안내줄": g.get("안내줄") or [],
        "복용법": g.get("복용법"),
        "1회용량": r.get("투약량"),
        "단위": None,
        "단위미인쇄": True,
        "총투불일치칸": mismatched,
        "1일횟수": None if as_needed else r.get("횟수"),
        "일수": r.get("일수"),
        "필요시": as_needed,
        "보관": g.get("보관"),
        "주의사항": g.get("주의사항"),
        "신뢰도": avg_conf,
        "칸신뢰도": {
            "1회용량": r_cells.get("투약량"),
            "단위": None,
            "1일횟수": None if as_needed else r_cells.get("횟수"),
            "일수": r_cells.get("일수"),
        },
        "글자상자": {
            "명칭": chosen_name_pieces or [],
            "복용법": (g.get("글자상자") or {}).get("복용법") or [],
            "주의사항": (g.get("글자상자") or {}).get("주의사항") or [],
        },
    }


def merge_guide_and_receipt(
    guide_blocks: list[dict[str, Any]], receipt_items: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """복약안내 블록과 영수증 약이 개수 일치·1:1 유일 매칭일 때만 결합한다. 모호하면 []."""
    if not guide_blocks or len(guide_blocks) != len(receipt_items):
        return []

    n = len(receipt_items)
    scores = [[_name_match_score(g.get("명칭"), r.get("명칭")) for g in guide_blocks] for r in receipt_items]

    # 각 영수증 약에 대해 최고점인 복약안내 블록이 유일하고, 서로 다른 영수증 약이 같은 블록을 가리키지 않아야 함
    mapping: dict[int, int] = {}
    used_g: set[int] = set()
    # 그리디 전에 각 행의 양수 후보가 정확히 1개이거나 최고점이 유일한지 검사
    ranked: list[tuple[int, int, int]] = []
    for r_idx in range(n):
        row_scores = scores[r_idx]
        best = max(row_scores)
        if best <= 0:
            return []
        best_gs = [g_idx for g_idx, sc in enumerate(row_scores) if sc == best]
        if len(best_gs) != 1:
            return []
        ranked.append((best, r_idx, best_gs[0]))

    for _score, r_idx, g_idx in sorted(ranked, reverse=True):
        if g_idx in used_g:
            return []
        mapping[r_idx] = g_idx
        used_g.add(g_idx)

    if len(mapping) != n:
        return []

    return [_merged_drug(guide_blocks[mapping[r_idx]], r) for r_idx, r in enumerate(receipt_items)]


# ------------------------------------------------------------------ 5. 메타정보 추출 & 전체 진입점
def _match_value_label(row: list[Any], start: int, ordered: list[str]) -> tuple[int, str] | None:
    joined = ""
    for j in range(start, len(row)):
        joined += compact(row[j].text).lstrip("·•")
        for lbl in ordered:
            if joined == lbl or (joined.startswith(lbl) and joined[len(lbl) : len(lbl) + 1] == ":"):
                return j, joined[len(lbl) :].lstrip(":")
        if not any(lbl.startswith(joined) for lbl in ordered):
            break
    return None


def _collect_label_value(row: list[Any], end_idx: int, tail: str) -> str | None:
    values = [tail] if tail else []
    prev = row[end_idx]
    for following in row[end_idx + 1 :]:
        if values and following.x0 - prev.x1 > 3 * following.h:
            break
        prev = following
        text = following.text.strip()
        if text in (":", "·", "."):
            if values:
                break
            continue
        if text.endswith(":"):
            break
        values.append(text)
    return " ".join(values) or None


def _value_after_labels(rows: list[list[Any]], labels: tuple[str, ...]) -> str | None:
    """'처방전 발행기관 : ...', '처방기관 ...', '환자 정보 : ...' 처럼 콜론 유무·띄어쓰기 무관하게 값 추출."""
    ordered = sorted(labels, key=len, reverse=True)
    for row in rows:
        for i in range(len(row)):
            matched = _match_value_label(row, i, ordered)
            if matched is not None and (found := _collect_label_value(row, *matched)):
                return found
    return None


def _patient_name_from_guide(rows: list[list[Any]]) -> str | None:
    """'환자 정보 : 김나은' 또는 '이준서 님 23년생 / 남'에서 환자 성명을 찾는다."""
    labeled = _value_after_labels(rows, ("환자정보", "환자성명"))
    if labeled:
        return re.sub(r"\(.*", "", labeled).strip() or None
    for row in rows[:6]:
        for i, box in enumerate(row):
            m = PATIENT_NIM_RE.fullmatch(box.text.strip())
            if m:
                return m.group(1)
            if i + 1 < len(row) and row[i + 1].text.strip() == "님":
                cand = box.text.strip()
                if re.fullmatch(r"[가-힣]{2,5}", cand):
                    return cand
    return None


def parse_other_layout(boxes: list[Any]) -> dict[str, Any]:
    """배치가 다른 약봉투를 영역 자동 분리 + 분리형 1:1 결합으로 파싱한다."""
    from ocr.medicine_bag_parser import AGE, date_after_labels, pattern, receipt, taking_box

    receipt_boxes, guide_boxes = detect_panels(boxes)
    receipt_rows = build_rows(receipt_boxes)
    guide_rows = build_rows(guide_boxes)

    receipt_info = receipt(receipt_rows)
    # 다른 양식 영수증(c 양식의 긴 약 이름 침범, b 양식의 2줄 헤더)은 항상 유연 파서 + 1:1 검증을 우선 쓴다.
    receipt_info["약품내역"] = read_receipt_drugs_flexible(receipt_boxes)

    guide_blocks = read_guide_blocks_flexible(guide_boxes)
    merged_drugs = merge_guide_and_receipt(guide_blocks, receipt_info["약품내역"])

    patient_raw = _value_after_labels(guide_rows, ("환자정보", "환자성명")) or ""
    age = AGE.search(patient_raw)
    guide_info = {
        "환자": {
            "성명": _patient_name_from_guide(guide_rows),
            "나이": int(age.group(1)) if age else None,
        },
        "교부번호": pattern(_value_after_labels(guide_rows, ("처방전교부번호", "교부번호")), re.compile(r"\d+")),
        "병원": _value_after_labels(guide_rows, ("처방전발행기관", "처방기관", "병원정보")),
        "조제약사": _value_after_labels(guide_rows, ("조제약사",)),
        "조제일자": date_after_labels(guide_rows, ("조제일자", "조제일")),
        "다음내방일": date_after_labels(guide_rows, ("(다음내방일", "다음내방일")),
    }
    return {
        "복약안내": guide_info,
        "약품": merged_drugs,
        "복용표시": taking_box(guide_rows),
        "영수증": receipt_info,
        "인쇄된약이름": sorted(printed_drug_names(boxes)),
    }
