"""CLOVA 글자 상자로 사진 방향을 판단하고 좌표나 사진을 바로 세운다."""

from collections import Counter
from io import BytesIO
from statistics import median


def long_fields(fields):
    return [
        field
        for field in fields
        if isinstance(field, dict) and isinstance(text := field.get("inferText"), str) and len(text.strip()) >= 3
    ]


def first_edge(vertices):
    """첫 변에서 변화가 큰 축이 글자를 읽는 방향이다."""
    a, b = vertices[:2]
    dx = b.get("x", 0) - a.get("x", 0)
    dy = b.get("y", 0) - a.get("y", 0)
    if abs(dy) > abs(dx):
        return "D" if dy > 0 else "U"
    return "R" if dx >= 0 else "L"


def text_polygons(fields):
    polygons = [(field.get("boundingPoly") or {}).get("vertices") for field in long_fields(fields)]
    return [vertices for vertices in polygons if vertices and len(vertices) >= 2]


def turn_fields_upright(fields):
    """긴 글자 상자의 과반이 같은 방향으로 돌아갔으면 모든 좌표를 되돌린다."""
    polygons = text_polygons(fields)
    counts = Counter(first_edge(vertices) for vertices in polygons)
    direction = next((d for d in "DLU" if counts[d] * 2 > len(polygons)), None)
    if not direction:
        return fields

    points = [point for field in fields for point in field["boundingPoly"]["vertices"]]
    max_x = max(point.get("x", 0) for point in points)
    max_y = max(point.get("y", 0) for point in points)
    min_x = min(0, min(point.get("x", 0) for point in points))
    min_y = min(0, min(point.get("y", 0) for point in points))

    def turn(point):
        x, y = point.get("x", 0), point.get("y", 0)
        if direction == "D":
            x, y = y - min_y, max_x - x
        elif direction == "U":
            x, y = max_y - y, x - min_x
        else:
            x, y = max_x - x, max_y - y
        return {**point, "x": x, "y": y}

    turned = []
    for field in fields:
        poly = field["boundingPoly"]
        vertices = [turn(point) for point in poly["vertices"]]
        turned.append({**field, "boundingPoly": {**poly, "vertices": vertices}})
    return turned


def is_tall(vertices):
    xs = [point.get("x", 0) for point in vertices]
    ys = [point.get("y", 0) for point in vertices]
    return max(ys) - min(ys) > max(xs) - min(xs)


def needs_quarter_turn(fields):
    """첫 변은 오른쪽인데 상자가 세로로 길면 시계 방향으로 돌려 다시 읽는다."""
    polygons = text_polygons(fields)
    if len(polygons) < 5:
        return False
    tall = sum(first_edge(vertices) == "R" and is_tall(vertices) for vertices in polygons)
    return tall * 2 > len(polygons)


def is_mostly_unreadable(fields):
    values = [field.get("inferConfidence") for field in long_fields(fields)]
    scores = [value for value in values if isinstance(value, int | float)]
    return bool(scores) and median(scores) < 0.8


def rotate_image(image_bytes, clockwise_degrees):
    """재인식할 때만 EXIF 방향을 적용하고 회전한 JPEG를 만든다."""
    from PIL import Image, ImageOps

    try:
        with Image.open(BytesIO(image_bytes)) as image:
            upright = ImageOps.exif_transpose(image).convert("RGB")
            rotated = upright.rotate(-clockwise_degrees, expand=True)
            output = BytesIO()
            rotated.save(output, "JPEG", quality=95)
            return output.getvalue()
    except (Image.DecompressionBombError, OSError, ValueError, SyntaxError, OverflowError):
        return None
