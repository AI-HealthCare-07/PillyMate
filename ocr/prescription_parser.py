"""CLOVA OCR 결과를 처방전 항목별 dict(한글 키)로 정리한다.

좌표 처리는 text_layout_utils를 쓰고, 이 파일은 처방전 양식의 라벨·표 위치만 안다.
결과의 한글 키는 ocr_result_formatter가 API 명세 형식(snake_case)으로 바꾼다.
환자 성명·주민등록번호도 여기서는 읽어 두지만, 마스킹에만 쓰이고 모듈 밖으로 나가지 않는다.
"""

import math
import re
from dataclasses import dataclass
from statistics import median

from ocr.ocr_confidence_policy import UNSURE_DOSE_CONFIDENCE
from ocr.text_layout_utils import SYMBOL_ONLY, average_confidence, build_rows, compact, pieces_of, to_boxes, to_number

PHONE = re.compile(r"\d{2,4}-\d{3,4}-\d{4}")
RESIDENT_NO = re.compile(r"\d{6}-[\d*]{7}")
EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
# CLOVA가 숫자 뒤에 점을 붙여 읽는 경우가 있다('12월' → '12.월', 5차 rx5_07). 년·월·일 앞의 점 하나는 무시한다.
KOREAN_DATE = re.compile(r"(\d{4})\.?\s*년\s*(\d{1,2})\.?\s*월\s*(\d{1,2})\.?\s*일")
DASH_DATE = re.compile(r"(\d{4})-(\d{1,2})-(\d{1,2})")
ISSUE_NO = re.compile(r"제\s*(\d+)")
DRUG = re.compile(r"^(\d{9})\s*(.*)$")
NUMBER = re.compile(r"^\d+(?:\.\d+)?$")
# 하루 횟수·총 일수는 정수 칸이라 CLOVA가 숫자 뒤에 붙인 점('3' → '3.', 5차 rx5_10)을 떼고 읽는다.
# 1회투약량은 소수가 잘렸을 수 있어('4.2' → '4.') 점 앞 숫자를 쓰되 칸 신뢰도를 낮춰 S-04에서 묻는다(numeric_cell).
# '0.'은 '0.5'가 잘린 것이고 1회 양이 0일 수는 없어 읽지 않는다(S-04 '비어 있음').
WHOLE_NUMBER_WITH_DOT = re.compile(r"^(\d+)\.$")
WHOLE_NUMBER_COLUMNS = ("1일투여횟수", "총투약일수")
DOSE_COLUMN = "1회투약량"
DOSE_UNITS = ("ml", "mℓ", "cc", "g", "t", "tab", "정", "c", "cap", "캡슐", "포", "방울", "개")
CELL_UNITS = {"1회투약량": DOSE_UNITS, "총량": DOSE_UNITS, "1일투여횟수": ("회",), "총투약일수": ("일",)}
NAME = re.compile(r"^[가-힣]{2,5}$")
CHECK_MARKS = {"V", "v", "√", "✓", "✔"}


# OCR이 라벨 글자를 비슷한 글자로 잘못 읽는 경우(칭 → 청)를 함께 찾는다.
LABEL_VARIANTS = {"명칭": ("명칭", "명청")}


def find_label(rows, label):
    """띄어 쓴 라벨(예: '명  칭')도 찾을 수 있도록 행의 글자를 공백 없이 이어 비교한다.
    가장 위쪽에서 찾은 (행 번호, 라벨이 끝나는 상자 번호)를 돌려준다."""
    for r, row in enumerate(rows):
        joined, owner = "", []
        for i, box in enumerate(row):
            piece = compact(box.text)
            joined += piece
            owner += [i] * len(piece)
        for variant in LABEL_VARIANTS.get(label, (label,)):
            at = joined.find(variant)
            if at >= 0:
                return r, owner[at + len(variant) - 1]
    return None


def text_after(rows, label):
    found = find_label(rows, label)
    if not found:
        return None
    r, i = found
    return " ".join(box.text for box in rows[r][i + 1 :]) or None


def cell_after(rows, label):
    """라벨 오른쪽 첫 번째 칸의 글자(가까이 붙은 상자들)를 돌려준다."""
    found = find_label(rows, label)
    if not found:
        return None
    r, i = found
    rest = rows[r][i + 1 :]
    if not rest:
        return None
    cell = [rest[0]]
    for box in rest[1:]:
        if box.x0 - cell[-1].x1 > 1.5 * box.h:
            break
        cell.append(box)
    return " ".join(box.text for box in cell)


def search_after(rows, label, pattern):
    text = text_after(rows, label)
    found = pattern.search(text) if text else None
    return found.group() if found else None


def all_boxes(rows):
    return [box for row in rows for box in row]


# 라벨 앞뒤에 붙은 문장부호. CLOVA가 머리글을 "'투약일수", "구분기호,"처럼 읽을 때가 있다 (3차 rx3_19).
LABEL_EDGE_PUNCTUATION = re.compile(r"^[^\w가-힣]+|[^\w가-힣]+$")


def first_box(rows, text):
    """글자가 text와 같은 첫 상자. 공백과 앞뒤 문장부호는 무시하고 비교한다."""
    return next((b for b in all_boxes(rows) if LABEL_EDGE_PUNCTUATION.sub("", compact(b.text)) == text), None)


def insurance(rows):
    """번호 대신 V 표시가 들어간 칸 오른쪽 글자가 선택된 보험 종류다."""
    for row in rows:
        for box, following in zip(row, row[1:], strict=False):
            if box.text in CHECK_MARKS:
                return re.sub(r"[\s(]+$", "", following.text)
    return None


def issue_date(rows):
    text = "\n".join(" ".join(b.text for b in row) for row in rows)
    found = KOREAN_DATE.search(text) or DASH_DATE.search(text_after(rows, "교부일자") or "")
    if not found:
        return None
    year, month, day = found.groups()
    return f"{year}-{int(month):02d}-{int(day):02d}"


def disease_code_area(rows):
    """질병분류기호 칸의 (x_min, x_max, y_min, y_max).

    '질병'/'기호' 라벨은 OCR이 다른 글자로 읽기도 해서(질병 → 볼륨) 위아래 줄을 먼저 쓴다.
    위: '주민등록번호' 줄 아래 / 아래: '*환자의 요구가 …' 안내문 위 / 오른쪽: '의료인의' 또는 '처방의' 칸 왼쪽.
    """
    boxes = all_boxes(rows)
    resident = first_box(rows, "주민등록번호")
    notice = next((b for b in boxes if "환자의" in b.text), None)
    doctor = first_box(rows, "의료인의")
    labels = [b for b in boxes if compact(b.text) in ("질병", "분류", "기호")]

    if resident and notice and resident.y1 < notice.y0:
        y_min, y_max = resident.y1, notice.y0
    elif labels:
        y_min = min(b.y0 for b in labels) - max(b.h for b in labels)
        y_max = max(b.y1 for b in labels) + max(b.h for b in labels)
    else:
        return None
    if not doctor:
        # 약 표 아래의 '처방의 변경·수정…'은 질병분류기호 칸의 경계가 아니다.
        doctor = next((b for b in boxes if b.text == "처방의" and y_min < b.cy < y_max), None)
    # 왼쪽 라벨 칸 글자는 한글이라 글자 종류 검사에서 걸러지지만, 찾았으면 그 오른쪽만 본다.
    x_min = max((b.x1 for b in labels), default=-math.inf)
    x_max = doctor.x0 if doctor else math.inf
    return x_min, x_max, y_min, y_max


def disease_codes(rows):
    """질병분류기호 칸 안의 한 글자 칸들을 행별로 잇는다."""
    area = disease_code_area(rows)
    if not area:
        return []
    x_min, x_max, y_min, y_max = area

    # 작은 칸 글자는 대문자를 소문자로 읽는 경우가 많다(S → s). 대소문자 모두 받는다.
    chars = sorted(
        (
            b
            for b in all_boxes(rows)
            if x_min < b.cx < x_max and y_min < b.cy < y_max and re.fullmatch(r"[A-Za-z0-9.]+", b.text)
        ),
        key=lambda b: b.cy,
    )
    if not chars:
        return []
    # 소문자 상자는 숫자보다 낮고 작아서 build_rows의 기준으로는 다른 행으로 갈라질 수 있다.
    # 글자 높이를 기준으로 세로 위치가 가까운 칸끼리 한 행으로 묶는다.
    tolerance = 0.5 * median(b.h for b in chars)
    lines = []
    for box in chars:
        if lines and box.cy - lines[-1][-1].cy < tolerance:
            lines[-1].append(box)
        else:
            lines.append([box])

    codes = []
    for line in lines:
        code = "".join(b.text for b in sorted(line, key=lambda b: b.x0)).replace(".", "")
        code = normalize_disease_code(code)
        if code:
            codes.append(code)
    return codes


# 코드 뒷부분은 숫자만 오므로 숫자와 비슷하게 생긴 글자를 숫자로 고친다.
DIGIT_LOOKALIKES = str.maketrans(
    {"O": "0", "o": "0", "D": "0", "I": "1", "l": "1", "i": "1", "Z": "2", "z": "2", "B": "8"}
)


def normalize_disease_code(text):
    """'s800' → 'S800'. 첫 글자는 영문 대문자, 나머지는 숫자로 맞춘다."""
    if len(text) < 3 or not text[0].isalpha():
        return None
    code = text[0].upper() + text[1:].translate(DIGIT_LOOKALIKES)
    return code if re.fullmatch(r"[A-Z]\d{2,4}", code) else None


def doctor_name(rows):
    """'처방 의료인의 성명' 라벨 바로 오른쪽에 있는 이름(도장 글자보다 왼쪽)."""
    label = first_box(rows, "의료인의")
    if not label:
        return None
    candidates = [
        b for b in all_boxes(rows) if b.x0 > label.x1 and abs(b.cy - label.cy) < 2 * label.h and NAME.match(b.text)
    ]
    return min(candidates, key=lambda b: b.x0).text if candidates else None


def dose_with_cut_decimal(text, column):
    """1회투약량이 '4.'처럼 점에서 끝나면 점 앞 숫자. 아니거나 0이면 None."""
    found = WHOLE_NUMBER_WITH_DOT.match(text) if column == DOSE_COLUMN else None
    return found.group(1) if found and int(found.group(1)) else None


def number_text(text, column):
    """약 표 숫자 칸의 글자 → 숫자로 읽을 글자. 숫자가 아니면 None."""
    if NUMBER.match(text):
        return text
    if column in WHOLE_NUMBER_COLUMNS and (found := WHOLE_NUMBER_WITH_DOT.match(text)):
        return found.group(1)
    return dose_with_cut_decimal(text, column)


def split_unit(text: str, column: str) -> tuple[str, str | None]:
    """'500mg'의 끝 글자 'g'만 떼지 않도록 단위 앞이 온전한 숫자인지 확인한다."""
    lowered = text.lower()
    for unit in CELL_UNITS.get(column, ()):
        if lowered.endswith(unit) and number_text(text[: -len(unit)], column):
            return text[: -len(unit)], text[-len(unit) :]
    return text, None


def numeric_cell(boxes, column, left, right):
    """숫자 칸에서 한 상자에 함께 적힌 값·단위와 그 신뢰도를 읽는다."""
    for box in boxes:
        if not left < box.cx < right:
            continue
        text, unit = split_unit(box.text, column)
        if number := number_text(text, column):
            confidence = box.confidence
            if dose_with_cut_decimal(text, column):
                confidence = UNSURE_DOSE_CONFIDENCE if confidence is None else min(confidence, UNSURE_DOSE_CONFIDENCE)
            return to_number(number), unit, confidence
    return None, None, None


# OCR은 '투'를 '두'로 자주 읽는다('두여량', '두여횟수'). 머리글을 못 찾으면 약 표 전체를 놓치므로 둘 다 받는다.
DOSE_WORD = r"(?:[투두](?:약|여)|복용)"
HEADER_PATTERNS = {
    "1회투약량": re.compile(rf"(?:1회)?{DOSE_WORD}량"),
    "1일투여횟수": re.compile(rf"(?:1일)?{DOSE_WORD}?횟수"),
    "총투약일수": re.compile(rf"(?:총)?{DOSE_WORD}?일수"),
    "구분": re.compile(r"(?:본인부담률?)?구분(?:기호|코드)"),
    "총량": re.compile(r"총(?:[투두](?:약|여))?량"),
}


@dataclass(frozen=True)
class Header:
    x0: float
    x1: float
    cy: float

    @property
    def cx(self):
        return (self.x0 + self.x1) / 2


def header_labels(rows, y_min, y_max):
    """같은 행에서 한 상자 또는 이웃한 두 상자의 글자와 위치를 묶는다."""
    for row in rows:
        for i, left in enumerate(row):
            text = ""
            for right in row[i : i + 2]:
                if not y_min < right.cy < y_max:
                    break
                text += compact(right.text)
                yield LABEL_EDGE_PUNCTUATION.sub("", text), Header(left.x0, right.x1, (left.cy + right.cy) / 2)


def header_candidates(rows, y_min, y_max):
    candidates = {key: [] for key in HEADER_PATTERNS}
    for label, header in header_labels(rows, y_min, y_max):
        for key, pattern in HEADER_PATTERNS.items():
            if pattern.fullmatch(label):
                candidates[key].append(header)
        # '총'과 '투약량'(투여량)이 위아래로 나뉘면 열 위치로 1회량과 구별한다.
        if HEADER_PATTERNS["1회투약량"].fullmatch(label):
            candidates["총량"].append(header)
    for headers in candidates.values():
        headers.sort(key=lambda h: h.cy, reverse=True)
    return candidates


def ordered_headers(candidates):
    """횟수 왼쪽에 1회량, 오른쪽에 일수가 있는 머리글 중 약 코드와 가장 가까운 것을 쓴다."""
    for count in candidates["1일투여횟수"]:
        dose = next((h for h in candidates["1회투약량"] if h.cx < count.cx), None)
        days = next((h for h in candidates["총투약일수"] if h.cx > count.cx), None)
        if not dose or not days:
            continue
        headers = {"1회투약량": dose, "1일투여횟수": count, "총투약일수": days}
        if candidates["구분"]:
            headers["구분"] = candidates["구분"][0]
        total = next((h for h in candidates["총량"] if h.cx > days.cx), None)
        if total:
            headers["총량"] = total
        return headers
    return {}


def drug_table_headers(rows) -> dict[str, Header]:
    """긴 교부번호도 약 코드와 닮아서 위에 숫자 칸 머리글이 모두 있는 첫 코드로 표를 찾는다."""
    boxes = all_boxes(rows)
    notice = next((b for b in boxes if "환자의" in b.text), None)
    codes = sorted((b for b in boxes if DRUG.match(b.text)), key=lambda b: b.cy)
    for code in codes:
        y_min = notice.cy if notice and notice.cy < code.cy else code.cy - 8 * code.h
        headers = ordered_headers(header_candidates(rows, y_min, code.cy))
        if headers:
            return headers
    return {}


def numeric_ranges(columns):
    half_width = 0.5 * (columns["1일투여횟수"].cx - columns["1회투약량"].cx)
    ranges = {key: (h.cx - half_width, h.cx + half_width) for key, h in columns.items() if key in CELL_UNITS}
    if "총량" in columns:
        # 일수와 총량이 가까우면 한 숫자를 두 번 읽지 않도록 겹치는 구간을 중간에서 나눈다.
        middle = (columns["총투약일수"].cx + columns["총량"].cx) / 2
        left, right = ranges["총투약일수"]
        ranges["총투약일수"] = (left, min(right, middle))
        left, right = ranges["총량"]
        ranges["총량"] = (max(left, middle), right)
    return ranges


# 용법 칸이 두 줄 이상이면 글자가 약 코드 줄의 위아래에 놓인다. 용법 칸 바로 왼쪽 글자에서
# 이 거리(글자 높이의 배수) 안에 있고 머리글보다 약 줄에 가까운 줄을 같은 칸으로 본다.
USAGE_LINE_REACH = 1.5
# 인쇄된 '…씩복용(사용)하세요'는 칸 폭에 따라 낱말 중간에서 줄이 바뀐다. 줄을 빈칸으로 이은 뒤 이 문구만 다시 붙인다.
SPLIT_PHRASE = re.compile(r"씩\s*복\s*용\s*\(\s*사\s*용\s*\)\s*하\s*세\s*요")


def usage_cells(rows, items, header_y, usage_from):
    """약 행마다 용법 칸의 상자를 읽는 순서로 모은다.

    items는 (약 행 번호, 코드 상자) 목록이다. 약 행의 글자는 그 약의 것이고, 다른 줄의 글자는 가장 가까운 약에 붙인다.
    사진이 비스듬해도 덜 어긋나게, 거리는 용법 칸에 가장 가까운 왼쪽 글자의 높이 위치로 잰다.
    """
    anchors = []
    for r, code in items:
        left = [b for b in rows[r] if code.x0 <= b.x0 < usage_from and not SYMBOL_ONLY.fullmatch(b.text)]
        # 기호 상자처럼 작은 글자 하나에 거리 기준이 흔들리지 않게, 글자 높이는 약 행 전체의 가운데 값을 쓴다.
        anchors.append((max(left, key=lambda b: b.x0, default=code).cy, median(b.h for b in rows[r])))
    drug_rows = {r: i for i, (r, _) in enumerate(items)}
    cells = [[] for _ in items]
    for r, row in enumerate(rows):
        index = drug_rows.get(r)
        for box in row:
            if box.x0 < usage_from:
                continue
            if index is not None:
                cells[index].append(box)
                continue
            if box.cy <= header_y:
                continue
            distance, nearest = min((abs(box.cy - cy), i) for i, (cy, _) in enumerate(anchors))
            # 표 아래 안내문은 멀고, 용법 머리글 아래의 작은 안내는 머리글에 더 가깝다.
            if distance <= USAGE_LINE_REACH * anchors[nearest][1] and distance < box.cy - header_y:
                cells[nearest].append(box)
    # 줄 순서는 약 행의 다른 글자에 흔들리지 않게 용법 상자끼리 다시 묶어 정한다.
    return [[b for line in build_rows(cell) for b in line] for cell in cells]


def drugs(rows):
    columns = drug_table_headers(rows)
    if not columns:
        return []
    header_y = max(h.cy for h in columns.values())
    usage_from = max(columns[key].x1 for key in ("구분", "총량", "총투약일수") if key in columns)
    numeric = numeric_ranges(columns)
    name_until = columns["1회투약량"].x0

    found = []
    for r, row in enumerate(rows):
        for i, box in enumerate(row):
            if DRUG.match(box.text) and box.cy > header_y:
                found.append((r, i))
                break
    cells = usage_cells(rows, [(r, rows[r][i]) for r, i in found], header_y, usage_from)

    items = []
    for (r, i), usage_boxes in zip(found, cells, strict=True):
        row, box = rows[r], rows[r][i]
        match = DRUG.match(box.text)
        rest = row[i + 1 :]
        name_boxes = [b for b in rest if b.x1 <= name_until]
        name = " ".join([match.group(2)] + [b.text for b in name_boxes])
        name = re.sub(r"^[^\w가-힣]+", "", name.strip())  # 앞에 붙은 ':' 같은 잡글자 제거
        item = {"코드": match.group(1), "명칭": name, "총량": None}
        # 칸별 신뢰도 (formatter의 field_confidence). 코드와 이름이 한 상자에 붙어 읽혔으면 두 칸이 그 상자 값을 같이 쓴다.
        field_confidence = {"코드": box.confidence}
        for key, (left, right) in numeric.items():
            item[key], unit, field_confidence[key] = numeric_cell(rest, key, left, right)
            if key == "1회투약량":
                item["단위"] = unit
        item["용법"] = SPLIT_PHRASE.sub("씩복용(사용)하세요", " ".join(b.text for b in usage_boxes)) or None
        # 다른 줄에서 읽은 흐린 글자는 평균을 낮추지만, 또렷한 줄이 더해졌다고 평균이 올라가지는 않는다.
        row_boxes = [box, *rest]
        wrapped = [b for b in usage_boxes if b not in rest]
        averages = [average_confidence(row_boxes), average_confidence(row_boxes + wrapped)]
        item["신뢰도"] = min((a for a in averages if a is not None), default=None)
        item["칸신뢰도"] = field_confidence
        # 글자 칸의 상자들. 이름은 화면에 보이는 부분(괄호·'/' 앞)만, 용법은 기호 상자를 빼고 formatter가 계산한다.
        code_box_name = [(match.group(2), box.confidence)] if match.group(2).strip() else []
        item["글자상자"] = {"명칭": code_box_name + pieces_of(name_boxes), "용법": pieces_of(usage_boxes)}
        items.append(item)
    return items


def parse(fields):
    if not fields:
        return None
    rows = build_rows(to_boxes(fields))
    text = "\n".join(" ".join(b.text for b in row) for row in rows)
    issue_no = ISSUE_NO.search(text_after(rows, "교부번호") or "")
    # OCR이 '제'를 놓치는 경우가 있어 숫자만으로도 찾는다.
    license_no = re.search(r"(?:제\s*)?(\d{3,})", text_after(rows, "면허번호") or "")
    period = re.search(r"교부일부터\s*\(\s*(\d+)\s*\)", text)
    agency = re.search(r"요양기관기호\s*:?\s*(\d+)", text)
    email = EMAIL.search(text)

    return {
        "보험종류": insurance(rows),
        "요양기관기호": agency.group(1) if agency else None,
        "교부일": issue_date(rows),
        "교부번호": issue_no.group(1) if issue_no else None,
        "환자": {
            "성명": cell_after(rows, "성명"),
            "주민등록번호": search_after(rows, "주민등록번호", RESIDENT_NO),
        },
        "의료기관": {
            "명칭": cell_after(rows, "명칭"),
            "전화번호": search_after(rows, "전화번호", PHONE),
            "팩스번호": search_after(rows, "팩스번호", PHONE),
            "이메일": email.group() if email else None,
        },
        "질병분류기호": disease_codes(rows),
        "처방의료인": {
            "성명": doctor_name(rows),
            "면허종별": cell_after(rows, "면허종별"),
            "면허번호": license_no.group(1) if license_no else None,
        },
        "처방의약품": drugs(rows),
        "사용기간_일": int(period.group(1)) if period else None,
    }
