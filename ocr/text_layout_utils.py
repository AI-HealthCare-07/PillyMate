"""CLOVA OCR 글자 상자를 좌표로 다루는 공통 도구.

OCR 글자 순서는 표 칸 순서와 다르게 섞일 수 있어서 텍스트 순서 대신 좌표를 쓴다.
1. 사진의 화소 수가 달라도 글자 높이가 같아지도록 좌표 크기를 맞춘다.
2. 사진이 기울어져 있으면 글자 기울기의 중앙값만큼 좌표를 되돌린다.
3. 높이가 비슷한 글자를 왼쪽부터 이어 붙여 '행'을 만든다.
처방전·약봉투 파서가 이 행을 보고 라벨 오른쪽 칸, 표 머리글 아래 칸 같은 위치로 값을 찾는다.
"""

import math
import re
from statistics import mean, median

from ocr.photo_direction import turn_fields_upright

# 좌표 크기를 맞춘 뒤의 글자 높이 중앙값. 파서의 고정 거리(칸 경계 30, 기울기 20 등)는 이 높이의 글자를 기준으로 한다.
TEXT_HEIGHT = 20


class Box:
    """CLOVA 글자 상자 하나. 기울기를 되돌린 좌표와 인식 신뢰도를 가진다."""

    def __init__(self, field, angle):
        points = [(p.get("x", 0), p.get("y", 0)) for p in field["boundingPoly"]["vertices"]]
        cos, sin = math.cos(-angle), math.sin(-angle)
        points = [(x * cos - y * sin, x * sin + y * cos) for x, y in points]
        xs, ys = [x for x, _ in points], [y for _, y in points]
        self.text = field["inferText"].strip()
        self.confidence = field.get("inferConfidence")
        self.x0, self.x1, self.y0, self.y1 = min(xs), max(xs), min(ys), max(ys)
        self.cx, self.cy = (self.x0 + self.x1) / 2, (self.y0 + self.y1) / 2
        self.h = max(self.y1 - self.y0, 1)


def skew_angle(fields):
    """사진의 기울기 = CLOVA가 같은 줄로 본 이웃 단어들의 중심을 이은 선의 기울기 중앙값.

    CLOVA는 기울어진 사진에서도 단어 상자를 반듯한 직사각형으로 줄 때가 많아서
    상자 윗변보다 단어와 단어 사이의 높이 변화가 기울기를 더 잘 보여준다.
    """

    def center(field):
        v = field["boundingPoly"]["vertices"]
        return (
            sum(p.get("x", 0) for p in v) / len(v),
            sum(p.get("y", 0) for p in v) / len(v),
        )

    angles = []
    for field, following in zip(fields, fields[1:], strict=False):
        if field.get("lineBreak"):
            continue
        (x1, y1), (x2, y2) = center(field), center(following)
        if x2 - x1 > 20 and abs(y2 - y1) < 0.2 * (x2 - x1):
            angles.append(math.atan2(y2 - y1, x2 - x1))
    return median(angles) if angles else 0.0


def match_text_height(fields):
    """글자 높이의 중앙값이 TEXT_HEIGHT가 되도록 모든 좌표에 같은 배율을 곱한다."""

    def height(field):
        # 첫 꼭짓점과 마지막 꼭짓점을 이은 왼쪽 변의 길이. 사진이 기울어도 달라지지 않는다.
        v = field["boundingPoly"]["vertices"]
        return math.dist((v[0].get("x", 0), v[0].get("y", 0)), (v[-1].get("x", 0), v[-1].get("y", 0)))

    heights = [h for h in map(height, fields) if h > 0]
    if not heights:
        return fields
    ratio = TEXT_HEIGHT / median(heights)

    def resize(field):
        poly = field["boundingPoly"]
        vertices = [{**p, "x": p.get("x", 0) * ratio, "y": p.get("y", 0) * ratio} for p in poly["vertices"]]
        return {**field, "boundingPoly": {**poly, "vertices": vertices}}

    return [resize(field) for field in fields]


def to_boxes(fields):
    """CLOVA fields를 크기를 맞추고 기울기를 되돌린 Box 목록으로 바꾼다."""
    fields = match_text_height(turn_fields_upright(fields))
    angle = skew_angle(fields)
    return [Box(field, angle) for field in fields]


def build_rows(boxes):
    """왼쪽부터 보면서 높이가 이어지는 상자끼리 같은 행으로 묶는다."""
    rows = []
    for box in sorted(boxes, key=lambda b: b.x0):
        best, best_gap = None, None
        for row in rows:
            last = row[-1]
            gap = abs(last.cy - box.cy)
            if gap < 0.6 * min(last.h, box.h) and (best_gap is None or gap < best_gap):
                best, best_gap = row, gap
        if best is None:
            rows.append([box])
        else:
            best.append(box)
    # OCR 상자가 겹칠 때(예: '28' 상자 안에 '월')는 왼쪽 끝보다 가운데 위치가 순서를 더 잘 나타낸다.
    rows = [sorted(row, key=lambda b: b.cx) for row in rows]
    return sorted(rows, key=lambda row: median(b.cy for b in row))


def compact(text):
    """공백을 모두 없앤 글자. 띄어 쓴 라벨('명  칭')을 비교할 때 쓴다."""
    return re.sub(r"\s+", "", text)


def to_number(text):
    return float(text) if "." in text else int(text)


def average_confidence(boxes):
    """상자들의 CLOVA 인식 신뢰도 평균(0~1). 신뢰도가 없으면 None."""
    values = [b.confidence for b in boxes if isinstance(b.confidence, int | float)]
    return round(mean(values), 2) if values else None


# ------------------------------------------------------------------ 칸별 신뢰도 (field_confidence, 2026-12-03)
# 칸 하나를 만든 상자들의 가장 낮은 신뢰도를 그 칸의 신뢰도로 본다. 평균이면 낮은 숫자 상자가 긴 글자에 묻힌다.
# 파서는 글자 칸의 상자를 (글자, 신뢰도) 조각 목록으로 남기고, 칸에서 정규식으로 뽑은 값은 그 글자 위치에 겹치는
# 조각만 본다 ('6.25mL씩1회7일분'의 '7'). 최솟값은 반올림하지 않는다 (0.795가 0.8로 올라가 경고가 빠지지 않게).

# 글자·숫자가 하나도 없는 상자 ('->', '·', ':'). 용법 칸에서는 이런 상자의 신뢰도를 보지 않는다.
SYMBOL_ONLY = re.compile(r"[^\w]*")


def pieces_of(boxes):
    """상자 목록 → (글자, 신뢰도) 조각 목록. 파서 결과에 남겨 formatter가 칸별 신뢰도를 계산한다."""
    return [(b.text, b.confidence) for b in boxes]


def is_symbol_only(text):
    return SYMBOL_ONLY.fullmatch(text or "") is not None


def min_confidence(pieces, *, skip_symbols=False):
    """조각들의 가장 낮은 신뢰도. 조각이 없거나 신뢰도를 모르면 None."""
    values = [
        confidence
        for text, confidence in pieces
        if isinstance(confidence, int | float)
        and not isinstance(confidence, bool)
        and not (skip_symbols and is_symbol_only(text))
    ]
    return min(values) if values else None


def pieces_in_span(pieces, start, end, sep=" ", to_text=None):
    """조각을 sep로 이은 글자에서 [start, end) 위치에 걸친 조각들. to_text: 이을 때 조각 글자를 바꾸는 함수."""
    found, position = [], 0
    for index, piece in enumerate(pieces):
        if index:
            position += len(sep)
        length = len(to_text(piece[0]) if to_text else piece[0])
        if length and position < end and start < position + length:
            found.append(piece)
        position += length
    return found


def span_confidence(pieces, start, end, sep=" ", *, to_text=None, skip_symbols=False):
    """이은 글자의 [start, end) 위치를 만든 조각들의 최솟값. 위치가 없으면 None."""
    if start is None or start < 0 or end <= start:
        return None
    return min_confidence(pieces_in_span(pieces, start, end, sep, to_text), skip_symbols=skip_symbols)


def text_confidence(pieces, text, *, sep=" ", to_text=None, skip_symbols=True):
    """조각들을 이은 글자에서 text가 처음 나오는 곳을 만든 조각들의 최솟값. text가 없으면 None."""
    if not text:
        return None
    joined = sep.join(to_text(t) if to_text else t for t, _ in pieces)
    at = joined.find(text)
    if at < 0:
        return None
    found = pieces_in_span(pieces, at, at + len(text), sep, to_text)
    return min_confidence(found, skip_symbols=skip_symbols)
