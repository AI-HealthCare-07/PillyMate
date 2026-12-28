"""CLOVA OCR 결과를 약봉투 항목별 dict(한글 키)로 정리한다.

약봉투는 왼쪽 '약제비 계산서·영수증'과 오른쪽 '조제약 복약안내'가 나란히 있어서
같은 높이의 글자가 서로 섞이지 않도록 두 영역을 x 좌표로 먼저 나눈 뒤 각각 읽는다.
결과의 한글 키는 ocr_result_formatter가 API 명세 형식(snake_case)으로 바꾼다.
"""

import datetime as dt
import re
from statistics import median

from ocr.bag_missing_drug_check import missing_drug_names, printed_drug_names
from ocr.text_layout_utils import (
    average_confidence,
    build_rows,
    compact,
    pieces_of,
    span_confidence,
    to_boxes,
    to_number,
)

MONEY = re.compile(r"([\d,]+)\s*원")
DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
DATE_SEPARATED = re.compile(r"(?<!\d)(\d{4})\s*[-.]\s*(\d{2})\s*[-.]\s*(\d{2})(?!\d)")
DATE_COMPACT = re.compile(r"(?<![\d-])(\d{4})(\d{2})(\d{2})(?![\d-])")
DATE_YEAR_RANGE = (2000, 2100)
NUMBER = re.compile(r"^\d+(?:\.\d+)?$")
# 1회 양 자리의 글자를 통째로 잡는다. 뒤쪽 숫자만 읽으면 '1/2정'이 2정, '0,25정'이 25정이 되고, CLOVA가
# '0.67포'를 '0.'과 '67포' 두 상자로 나눈 것은 67포가 된다 (2차 bag2_11, bag2_15).
# 'No. 2정'의 o나 '식후. 5mL'의 마침표는 양에 넣지 않는다. '(1.5정', '필요시2.5mL'처럼 앞 글자에 붙어도 읽는다.
# 'IU'처럼 영문 단위의 첫 글자인 I, l, O, x는 양에 넣지 않는다.
NOT_A_WORD = r"(?![A-NP-WYZa-np-wyz])"
AMOUNT_START = rf"(?:[\d¼½¾⅐-⅞/／⁄∕\\]|(?<![A-Za-z])[OoIl|]{NOT_A_WORD}|[.,~～〜∼](?=\d))"
AMOUNT_CHAR = rf"(?:[\d¼½¾⅐-⅞_]|[OoIlxX]{NOT_A_WORD}|[^\w\s()\[\]{{}}（）\u3380-\u33df])"
AMOUNT = rf"({AMOUNT_START}(?:\s*{AMOUNT_CHAR})*)"
UNIT = r"((?!씩)[가-힣A-Za-zµμ\u3380-\u33df][^\d\s씩¼½¾⅐-⅞]*)"
# '6.25mL씩1회7일분', '적당량씩3회7일분'(연고·로션), '5mL씩필요시'
# 외용제는 '적당량' 뒤에도 '씩'이 붙어서, 빠뜨리면 하루 횟수·일수를 못 읽는다.
DOSE_AMOUNT = rf"(?:{AMOUNT}\s*{UNIT}\s*씩|적당량\s*씩?)"
DOSE = re.compile(rf"{DOSE_AMOUNT}\s*(?:(\d+)\s*회\s*(\d+)\s*일분|(필요시))")
# '필요시 2.5mL씩'처럼 필요시가 양 앞에 오는 약봉투 (3차 세트). 일수는 다음 줄의 'N일분'에서 읽는다.
AS_NEEDED_FIRST_DOSE = re.compile(rf"필요시\s*(?:[\dIl|]+\s*[과와]\s*)?{DOSE_AMOUNT}")
# 잡은 글자 앞을 보고 양을 믿지 않는 꼴: '~ 5mL', 앞의 0이 빠진 ', 25정'과 '. 5정'
UNSURE_BEFORE_AMOUNT = re.compile(r"[~～〜∼]\s*$|^\s*[,，]\s*$|(?:^|필요시)\s*\.\s+$")
# 앞에 같은 단위의 양이 있으면 그 뒤에 붙는 말: '1과 1/2정', '1정-2정', '1정 또는 2정', '1정, 2정'
AMOUNT_JOINER = r"(?:[\-‐-―−－+＋~～〜∼,，]|[과와]|또는|내지|혹은|에서|부터)"
DOSE_DAYS = re.compile(r"(\d+)\s*일분")
# 복약안내 칸 둘째 줄 이후 중 복용법이 이어지는 줄 ('1일최대4회 3일분'). 보관 칸에 넣지 않는다.
DOSE_CONTINUATION = re.compile(r"1\s*일\s*최대\s*\d+\s*회|\d+\s*일분")
AGE = re.compile(r"만\s*(\d+)\s*세")


def row_text(row):
    return " ".join(box.text for box in row)


def after_label(rows, label):
    """행이 label로 시작하면 label 뒤의 글자를 돌려준다(띄어 쓴 라벨도 찾는다)."""
    for row in rows:
        joined = ""
        for i, box in enumerate(row):
            joined += compact(box.text)
            if not label.startswith(joined):
                break
            if joined == label:
                return row_text(row[i + 1 :]).strip() or None
            if len(joined) > len(label):
                break
    return None


def after_colon(rows, label):
    """'· 환자정보 : 김하윤' 처럼 '라벨 :' 뒤의 값(같은 행의 다음 라벨 전까지)."""
    for row in rows:
        for i, box in enumerate(row):
            if compact(box.text).lstrip("·•").rstrip(":") != label:
                continue
            values, previous = [], box
            for following in row[i + 1 :]:
                if values and following.x0 - previous.x1 > 3 * following.h:
                    break
                previous = following
                text = following.text.strip()
                if text in (":", "·", "."):
                    if values:
                        break
                    continue
                if text.endswith(":"):
                    break
                values.append(text)
            return " ".join(values) or None
    return None


def money(text):
    found = MONEY.search(text or "")
    return int(found.group(1).replace(",", "")) if found else None


def pattern(text, regex):
    found = regex.search(text or "")
    return found.group() if found else None


def parse_bag_date(text):
    """'2026-11-12', '2026.12.13', '2026. 12. 13', '20261112' → 'YYYY-MM-DD'. 실존 날짜가 아니면 None."""
    if not text:
        return None
    for regex in (DATE_SEPARATED, DATE_COMPACT):
        for match in regex.finditer(text):
            year, month, day = (int(g) for g in match.groups())
            if not (DATE_YEAR_RANGE[0] <= year <= DATE_YEAR_RANGE[1]):
                continue
            try:
                return dt.date(year, month, day).isoformat()
            except ValueError:
                continue
    return None


def _match_date_label(row, start, ordered):
    joined = ""
    for j in range(start, len(row)):
        joined += compact(row[j].text).lstrip("·•")
        for lbl in ordered:
            if joined == lbl or (joined.startswith(lbl) and joined[len(lbl) : len(lbl) + 1] in ":0123456789"):
                return j, joined[len(lbl) :].lstrip(":")
        if not any(lbl.startswith(joined) for lbl in ordered):
            break
    return None


def _collect_date_tokens(row, end_idx, tail):
    parts = [tail] if tail else []
    previous = row[end_idx]
    for following in row[end_idx + 1 :]:
        if parts and following.x0 - previous.x1 > 3 * following.h:
            break
        text = following.text.strip()
        if parts and (text.endswith(":") or re.search(r"[가-힣]", text)):
            break
        previous = following
        if text not in (":", "·"):
            parts.append(text)
    return " ".join(parts)


def _date_below_label(rows, r, start, end_idx):
    """라벨(rows[r][start..end_idx]) 바로 아래 행에서 라벨 열 근처에 적힌 날짜. 다른 한글 라벨이 나오면 멈춘다."""
    if r + 1 >= len(rows):
        return None
    row, below = rows[r], rows[r + 1]
    label_h = max(b.h for b in row[start : end_idx + 1])
    if median(b.cy for b in below) - row[start].cy > 2.5 * label_h:
        return None
    left, right = row[start].x0 - label_h, row[end_idx].x1 + 6 * label_h
    parts = []
    for box in sorted(below, key=lambda b: b.x0):
        if box.x1 < left or box.x0 > right:
            continue
        if re.search(r"[가-힣]", box.text):
            if parts:
                break
            continue
        parts.append(box.text.strip())
    return parse_bag_date(" ".join(parts))


def date_after_labels(rows, labels):
    """행 안의 labels('조제일자'·'조제일' 등) 뒤에 나오는 날짜를 찾는다(점으로 쪼개진 상자·한 상자 합침 모두 대응).

    같은 행에서 못 찾으면 라벨 바로 아래 행(라벨 열 근처)에 적힌 날짜를 본다.
    """
    ordered = sorted(labels, key=len, reverse=True)
    below_candidates = []
    for r, row in enumerate(rows):
        for i in range(len(row)):
            matched = _match_date_label(row, i, ordered)
            if matched is None:
                continue
            found = parse_bag_date(_collect_date_tokens(row, *matched))
            if found:
                return found
            below_candidates.append((r, i, matched[0]))
    for r, start, end_idx in below_candidates:
        found = _date_below_label(rows, r, start, end_idx)
        if found:
            return found
    return None


def split_panels(boxes):
    """복약안내 영역의 왼쪽 끝(약품사진 머리글이나 환자정보 라벨) 기준으로 나눈다."""
    anchors = [b for b in boxes if compact(b.text).rstrip(":") in ("약품사진", "환자정보", "교부번호", "병원정보")]
    right_anchors = [
        b for b in anchors if compact(b.text) != "교부번호" or ":" in b.text or b.x0 > min(a.x0 for a in anchors)
    ]
    if not right_anchors:
        return boxes, []
    split = min(b.x0 for b in right_anchors) - 30
    return [b for b in boxes if b.cx < split], [b for b in boxes if b.cx >= split]


def receipt_drugs(rows):
    """영수증 아래 '약품명 투약량 횟수 일수 총투' 표."""
    for r, row in enumerate(rows):
        headers = {compact(b.text): b for b in row}
        if {"약품명", "투약량", "횟수", "일수"} <= headers.keys():
            return read_receipt_table(rows[r + 1 :], headers)
    return []


def receipt_name_lines(lines, name_until):
    """약 이름 줄: 이름 칸에 글자가 있는 행. 빈 줄이 나오면 표가 끝난 것이다."""
    names = []
    for line in lines:
        parts = [b for b in line if b.x1 < name_until]
        if not parts:
            if names and not any(NUMBER.match(b.text) for b in line):
                break  # 숫자만 있는 줄은 위 약 이름의 값이므로 계속 본다.
            continue
        names.append(parts)
    if not names:
        return []
    gap = names[1][0].cy - names[0][0].cy if len(names) > 1 else 2 * names[0][0].h
    return [parts for parts in names if parts[0].cy - names[0][0].cy < gap * (len(names) + 0.5)]


def read_receipt_table(lines, headers):
    columns = [("투약량", headers["투약량"]), ("횟수", headers["횟수"]), ("일수", headers["일수"])]
    if "총투" in headers:
        columns.append(("총투", headers["총투"]))
    width = 0.6 * (headers["횟수"].cx - headers["투약량"].cx)
    names = receipt_name_lines(lines, headers["투약량"].x0)
    if not names:
        return []
    # receipt_name_lines가 거르기 전의 줄 간격과 같도록, 남은 첫 두 줄로 다시 잰다.
    gap = names[1][0].cy - names[0][0].cy if len(names) > 1 else 2 * names[0][0].h

    # 사진 일부만 기울어 있을 수 있어서, 머리글 줄의 기울기로 표 안의 높이를 보정한다.
    origin = headers["약품명"]
    tilt = (columns[-1][1].cy - origin.cy) / max(columns[-1][1].cx - origin.cx, 1)

    def level(box):
        return box.cy - tilt * (box.cx - origin.cx)

    # 숫자는 행으로 묶지 않고 높이가 가장 가까운 약 이름에 붙인다.
    # (이름 글자가 숫자보다 커서 사진에서는 같은 줄로 묶이지 않을 때가 있다.)
    items = [
        {
            "명칭": " ".join(b.text for b in parts),
            **{key: None for key, _ in columns},
            "신뢰도": average_confidence(parts),
            # 칸별 신뢰도: 숫자는 그 칸에 붙인 상자 하나의 값 (아래에서 채운다)
            "칸신뢰도": {key: None for key, _ in columns},
            "글자상자": {"명칭": pieces_of(parts)},
        }
        for parts in names
    ]
    for box in (b for line in lines for b in line):
        if not NUMBER.match(box.text):
            continue
        column = next((key for key, header in columns if abs(box.cx - header.cx) < width), None)
        if not column:
            continue
        distances = [abs(level(box) - level(parts[0])) for parts in names]
        nearest = min(range(len(names)), key=distances.__getitem__)
        if distances[nearest] < 0.6 * gap and items[nearest][column] is None:
            items[nearest][column] = to_number(box.text)
            items[nearest]["칸신뢰도"][column] = box.confidence
    return [item for item in items if item["투약량"] is not None]


def receipt(rows):
    return {
        "영수증번호": after_label(rows, "영수증번호") and after_label(rows, "영수증번호").split()[0],
        "투약일수": int(found)
        if (found := pattern(after_label(rows, "영수증번호"), re.compile(r"(?<=투약일수 )\d+")))
        else None,
        "환자성명": after_label(rows, "환자성명"),
        "조제일자": date_after_labels(rows, ("조제일자", "조제일")),
        "약제비총액": money(after_label(rows, "약제비총액")),
        "본인부담금": money(after_label(rows, "본인부담금")),
        "보험자부담금": money(after_label(rows, "보험자부담금")),
        "비급여": money(after_label(rows, "비급여(전액본인)")),
        "총수납금액": money(after_label(rows, "합계")),
        "사업자등록번호": pattern(after_label(rows, "사업자등록번호"), re.compile(r"\d{3}-\d{2}-\d{5}")),
        "사업장소재지": after_label(rows, "사업장소재지"),
        "상호": first_cell(rows, "상호"),
        "약사성명": first_cell(rows, "성명"),
        "발행일": date_after_labels(rows, ("발행일",)),
        "약품내역": receipt_drugs(rows),
    }


def first_cell(rows, label):
    """label로 시작하는 행에서 바로 다음 칸 하나(도장 글자는 제외)."""
    for row in rows:
        joined = ""
        for i, box in enumerate(row):
            joined += compact(box.text)
            if joined == label and i + 1 < len(row):
                return row[i + 1].text
            if not label.startswith(joined):
                break
    return None


def amount_number(text: str) -> float | None:
    """AMOUNT로 잡은 글자 → 숫자 ('O. 25' → 0.25). 확실한 꼴이 아니면 None ('0 25', '025', '1~2', '1,000')."""
    if re.fullmatch(r"(?:[0-9Oo]+\s*\.\s*|\.)?[0-9Oo]*[0-9]\.?", text):
        number = compact(text).replace("O", "0").replace("o", "0").removesuffix(".")
        # '025'는 소수점이 빠진 0.25일 수 있다.
        if re.fullmatch(r"0[0-9]+", number):
            return None
        return to_number(number) or None
    comma = re.fullmatch(r"[0Oo]\s*,\s*([0-9]+)", text)
    if comma:
        return float("0." + comma.group(1)) or None
    fraction = re.fullmatch(r"([1-3])\s*/\s*([24])", text)
    if fraction:
        numerator, denominator = map(int, fraction.groups())
        return numerator / denominator if numerator < denominator else None
    return {"½": 0.5, "¼": 0.25, "¾": 0.75}.get(text)


def dose_amount(found):
    amount, unit = found.group(1, 2)
    if not amount:
        return "적당량"
    before = found.string[: found.start(1)]
    # '1정반'은 반이, '1정(500mg)'은 함량의 닫는 괄호가 단위 쪽에 남는다.
    if UNSURE_BEFORE_AMOUNT.search(before) or "반" in unit or (")" in unit and "(" not in unit):
        return None
    # '6세부터 5mL'처럼 단위가 다른 말은 앞의 양으로 보지 않는다.
    first_amount = rf"(?:[\dIl|¼½¾⅐-⅞]\s*(?:{re.escape(unit)})?|반\s*{re.escape(unit)})"
    if re.search(rf"{first_amount}\s*{AMOUNT_JOINER}\s*$", before, re.IGNORECASE):
        return None
    # '1OmL'(10mL)는 0을 O로 읽은 글자가 단위에 남는다. 'IU'는 단위다.
    if unit[0] in "OoIl" and unit != "IU":
        return None
    # '식후.5mL', 'No.2정'의 점은 소수점인지 마침표인지 모른다.
    if amount.startswith((".", ",")) and re.search(r"[A-Za-z가-힣]$", before):
        return None
    return amount_number(amount)


def parse_dose(text):
    found = DOSE.search(text or "")
    if not found:
        return parse_as_needed_first_dose(text)
    _, unit, times, days, as_needed = found.groups()
    return {
        "1회용량": dose_amount(found),
        "단위": unit,
        "1일횟수": int(times) if times else None,
        "일수": int(days) if days else None,
        "필요시": bool(as_needed),
    }


def parse_as_needed_first_dose(text):
    """'필요시 2.5mL씩 1일최대4회 3일분' → 1회 2.5mL, 일수 3, 필요시. 이 모양도 아니면 모두 None."""
    found = AS_NEEDED_FIRST_DOSE.search(text or "")
    if not found:
        return {"1회용량": None, "단위": None, "1일횟수": None, "일수": None, "필요시": False}
    days = DOSE_DAYS.search(text[found.end() :])
    return {
        "1회용량": dose_amount(found),
        "단위": found.group(2),
        "1일횟수": None,
        "일수": int(days.group(1)) if days else None,
        "필요시": True,
    }


def needs_dose_check(text) -> bool:
    """1회 양을 확정하지 못했거나 잘못 읽기 쉬운 표기인지."""
    found = DOSE.search(text or "") or AS_NEEDED_FIRST_DOSE.search(text or "")
    if not found or not found.group(1):
        return False
    amount = found.group(1)
    if dose_amount(found) is None or re.search(r"[/,½¼¾]", amount) or amount.startswith(".") or amount.endswith("."):
        return True
    # '식후. 5mL'는 '식후 0.5mL'의 0이 빠진 것일 수 있다. 값은 두고 묻는다. 'No.'의 점은 번호 표기다.
    before = text[: found.start(1)].rstrip().lower()
    if "." not in amount and before.endswith(".") and not before.endswith("no."):
        return True
    # '1. 2정'은 번호인지 나뉜 1.2인지 모른다. '0. 25정'과 'O. 67포'는 번호로 보지 않는다.
    whole, _, fraction = amount.partition(".")
    spaced = whole[-1:].isspace() or fraction[:1].isspace()
    return spaced and any(c in "123456789" for c in whole)


def dose_confidences(pieces):
    """parse_dose와 같은 정규식으로 복용법 글자의 양·단위·횟수·일수 위치를 찾아, 그 글자를 만든 상자들의 최솟값.

    pieces: 복용법 칸 상자 조각 (parse_dose에 넘긴 글자 = 조각 글자를 ' '로 이은 것).
    """
    text = " ".join(t for t, _ in pieces)
    keys = ("1회용량", "단위", "1일횟수", "일수")
    found = DOSE.search(text)
    if found:
        return {key: span_confidence(pieces, *found.span(group)) for group, key in enumerate(keys, start=1)}
    found = AS_NEEDED_FIRST_DOSE.search(text)
    if not found:
        return dict.fromkeys(keys)
    days = DOSE_DAYS.search(text, found.end())
    return {
        "1회용량": span_confidence(pieces, *found.span(1)),
        "단위": span_confidence(pieces, *found.span(2)),
        "1일횟수": None,
        "일수": span_confidence(pieces, *days.span(1)) if days else None,
    }


def category_boxes(row):
    """'[항생제]' 또는 '[항생' '점안제]'처럼 나뉜 분류 글자 상자들."""
    for i, box in enumerate(row):
        if box.text.startswith("["):
            for j in range(i, len(row)):
                if row[j].text.endswith("]"):
                    return row[i : j + 1]
            return []
    return []


def guide_header_index(rows):
    """복약안내 표 머리글('주의사항' 칸이 있는 행)의 번호. 없으면 None."""
    return next((r for r, row in enumerate(rows) if any(compact(b.text) == "주의사항" for b in row)), None)


def category_left(rows):
    """표 머리글 아래에서 처음 나오는 [분류] 글자의 왼쪽 끝 x. 분류가 하나도 없으면 None.

    표 위나 아래 왼쪽에 '[안내]' 같은 글자가 있어도 기준이 밀리지 않게, 머리글 아래의 첫 번째만 본다.
    """
    table_rows = rows[guide_header_index(rows) or 0 :]
    return next((parts[0].x0 for row in table_rows if (parts := category_boxes(row))), None)


def is_taking_row(row, category_x):
    """맨 아래 '1일 ( )회 ( )일분' 손글씨 칸의 행인지.

    복용법·주의사항 칸의 '1일 최대 4회'도 한 줄로 따로 읽히면 '1일'로 시작한다. 문구는 약국마다 달라서 위치로 가른다:
    맨 아래 칸의 '1일'은 [분류] 칸보다 왼쪽, 복용법·주의사항의 '1일'은 오른쪽에 있다.
    """
    if not row or compact(row[0].text) != "1일":
        return False
    return category_x is None or row[0].x0 < category_x


def guide_drugs(rows):
    """복약안내 표: 약품마다 [분류] 글자가 있는 행에서 시작하는 카드로 읽는다. 맨 아래 손글씨 칸(is_taking_row) 앞에서 끝난다."""
    header_index = guide_header_index(rows)
    if header_index is None:
        return []
    warning_x = next(b for b in rows[header_index] if compact(b.text) == "주의사항").x0 - 30
    category_x = category_left(rows)
    bottom = next((r for r, row in enumerate(rows) if is_taking_row(row, category_x)), len(rows))

    starts = [r for r, row in enumerate(rows[:bottom]) if category_boxes(row)]
    if not starts:
        return []
    ends = [*starts[1:], bottom]
    return [read_guide_card(rows, start, end, warning_x) for start, end in zip(starts, ends, strict=True)]


def split_lower_dose_rows(lower_rows):
    """복약안내 칸 둘째 줄부터의 줄들 → (복용법이 이어지는 줄의 상자들, 보관 글자 줄들)."""
    continued, storage = [], []
    for boxes in lower_rows:
        line = " ".join(b.text for b in boxes)
        if DOSE_CONTINUATION.search(line):
            continued += boxes
        else:
            storage.append(line)
    return continued, storage


def read_guide_card(rows, start, end, warning_x):
    """복약안내 표에서 약 하나의 카드(start 행부터 end 행 전까지)를 읽는다."""
    first = rows[start]
    category_parts = category_boxes(first)
    category = category_parts[0]
    category_end = category_parts[-1].x1
    dose_boxes = [b for b in first if b.x0 > category_end and b.cx < warning_x]
    dose_x = dose_boxes[0].x0 - 10 if dose_boxes else warning_x

    name, looks, effect, warning = [], [], [], []
    lower_dose_rows = {}  # 복약안내 칸 둘째 줄부터: 행 번호 → 상자들 (복용법이 이어지는 줄 또는 보관)
    for r in range(start, end):
        effect_row = []
        for b in rows[r]:
            if b.cx >= warning_x:
                if len(b.text) > 1:  # 아이콘이 'p' 같은 글자로 읽힌 것은 버린다.
                    warning.append(b)
            elif b.x0 >= dose_x:
                if r > start:
                    lower_dose_rows.setdefault(r, []).append(b)
            elif b.x0 >= category.x0 - 10:
                if b not in category_parts:
                    effect_row.append(b.text)
            else:
                (name if r == start else looks).append(b)
        if effect_row:
            effect.append(" ".join(effect_row))

    continued_boxes, storage = split_lower_dose_rows(lower_dose_rows.values())
    # 복용법 = 첫 줄 복약안내 상자 + 복용법이 이어지는 아래 줄 상자. 글자는 상자 글자를 ' '로 이은 것이다.
    dose_pieces = pieces_of(dose_boxes + continued_boxes)
    dose_text = " ".join(t for t, _ in dose_pieces)

    return {
        "명칭": " ".join(b.text for b in name) or None,
        "성상": " ".join(b.text for b in looks) or None,
        "분류": " ".join(b.text for b in category_parts).strip("[]"),
        "효능": " ".join(effect) or None,
        "안내줄": [row_text(boxes) for boxes in (dose_boxes, *lower_dose_rows.values()) if boxes] + effect,
        "복용법": dose_text or None,
        **parse_dose(dose_text),
        "보관": " ".join(storage) or None,
        "주의사항": " ".join(b.text for b in warning) or None,
        "신뢰도": average_confidence([b for r in range(start, end) for b in rows[r]]),
        # 칸별 신뢰도 (formatter의 field_confidence). 양·단위·횟수·일수는 복용법 글자에서 그 값이 나온 상자만 본다.
        "칸신뢰도": dose_confidences(dose_pieces),
        "글자상자": {"명칭": pieces_of(name), "복용법": dose_pieces, "주의사항": pieces_of(warning)},
    }


def taking_box(rows):
    """맨 아래 '1일 ( )회 ( )일분  □식전 30분 □식후 30분' 손글씨 칸.

    손글씨 숫자는 '3' '0일분'처럼 쪼개져 읽히기도 해서 공백을 없앤 글자로 찾는다.
    체크 표시는 OCR이 '☑식후'처럼 읽어낸 경우에만 알 수 있다.
    """
    category_x = category_left(rows)
    for row in rows:
        if not is_taking_row(row, category_x):
            continue
        text = compact(row_text(row))
        times = re.search(r"1일(\d+)회", text)
        days = re.search(r"회(\d+)일분", text)
        checked = re.search(r"[☑✓✔](식전|식후)(\d+)분", text)
        return {
            "1일횟수": int(times.group(1)) if times else None,
            "일분": int(days.group(1)) if days else None,
            "복용시점": f"{checked.group(1)} {checked.group(2)}분" if checked else None,
        }
    return {"1일횟수": None, "일분": None, "복용시점": None}


def guide(rows):
    patient = after_colon(rows, "환자정보") or ""
    age = AGE.search(patient)
    return {
        "환자": {
            "성명": re.sub(r"\(.*", "", patient).strip() or None,
            "나이": int(age.group(1)) if age else None,
        },
        "교부번호": pattern(after_colon(rows, "교부번호"), re.compile(r"\d+")),
        "병원": after_colon(rows, "병원정보"),
        "조제약사": after_colon(rows, "조제약사"),
        "조제일자": date_after_labels(rows, ("조제일자", "조제일")),
        "다음내방일": date_after_labels(rows, ("(다음내방일", "다음내방일")),
    }


def parse(fields):
    if not fields:
        return None
    boxes = to_boxes(fields)
    left, right = split_panels(boxes)
    left_rows, right_rows = build_rows(left), build_rows(right)
    printed = sorted(printed_drug_names(boxes))
    primary = {
        "복약안내": guide(right_rows),
        "약품": guide_drugs(right_rows),
        "복용표시": taking_box(right_rows),
        "영수증": receipt(left_rows),
        "인쇄된약이름": printed,
    }
    if primary["약품"] and not missing_drug_names(printed, primary["약품"]):
        return primary

    from ocr.medicine_bag_other_layout_parser import parse_other_layout

    other = parse_other_layout(boxes)
    # 새 파서가 복약안내 약을 더 많이 찾았거나, 같은 수에서 누락 상표가 줄었을 때 채택한다.
    primary_missing = len(missing_drug_names(printed, primary["약품"]))
    other_missing = len(missing_drug_names(printed, other["약품"]))
    if len(other["약품"]) > len(primary["약품"]) or (
        other["약품"] and len(other["약품"]) == len(primary["약품"]) and other_missing < primary_missing
    ):
        return other
    # 둘 다 복약안내 약을 못 찾았어도 영수증 약·조제일·환자명을 더 잘 읽었으면 채택한다(영수증 단독 0.59 RETAKE 유지).
    if not primary["약품"] and not other["약품"]:
        better_receipt = len(other["영수증"]["약품내역"]) > len(primary["영수증"]["약품내역"])
        better_meta = (not primary["복약안내"]["조제일자"] and bool(other["복약안내"]["조제일자"])) or (
            not primary["영수증"]["조제일자"] and bool(other["영수증"]["조제일자"])
        )
        if better_receipt or better_meta:
            return other
    return primary
