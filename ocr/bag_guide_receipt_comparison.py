"""약봉투 한 장에 두 번 인쇄된 숫자(오른쪽 복약안내 ↔ 왼쪽 영수증 표)를 비교해 서로 다른 칸을 찾는다.

한쪽 숫자를 잘못 읽었는데 글자 신뢰도가 0.8 이상이면 확인 화면(S-04)에 표시가 없다. 양이 몇 배로 달라져도 모른다.
두 표의 숫자가 다르면 ocr_result_formatter가 그 칸의 신뢰도를 낮춰 보호자에게 묻는다.

- 어느 쪽이 맞는지는 정하지 않고, 값도 고치지 않는다. 영수증 쪽을 잘못 읽는 경우도 있다
  (2차 bag2_16: 둘 다 1.5로 인쇄됐는데 영수증만 15로 읽음).
- 반올림 자릿수만 달라도(0.33 ↔ 0.3333) 다르다고 묻는다. 저장된 85장에는 그런 봉투가 없다.
- 짝을 찾지 못한 약은 비교하지 않는다. 영수증 표는 투약량을 못 읽은 줄을 빼서, 짝이 없는 것이 흔하다.
"""

from ocr.drug_name_spelling_correction import compare_key, digits_of
from ocr.hangul_jamo_distance import jamo_distance

# (결과 칸, 복약안내 칸, 영수증 칸)
COMPARED_FIELDS = (
    ("dose_per_time", "1회용량", "투약량"),
    ("daily_count", "1일횟수", "횟수"),
    ("total_days", "일수", "일수"),
)
# 이름 오타로 볼 자음·모음 차이. 저장된 약봉투 85장의 같은 약끼리는 2까지 나왔다.
MAX_NAME_DISTANCE = 3


def receipt_mismatched_fields(guide_drugs, receipt_drugs):
    """복약안내 약마다 영수증과 숫자가 다른 칸 이름의 집합. guide_drugs와 길이·순서가 같다."""
    mismatched = [set() for _ in guide_drugs]
    for g, r in pair_by_name(guide_drugs, receipt_drugs).items():
        for field, guide_key, receipt_key in COMPARED_FIELDS:
            if are_different_numbers(guide_drugs[g].get(guide_key), receipt_drugs[r].get(receipt_key)):
                mismatched[g].add(field)
    return mismatched


def are_different_numbers(a, b):
    """둘 다 숫자일 때만 비교한다. 연고의 '적당량'과 필요시 약의 빈칸(None)은 다르다고 하지 않는다."""
    return isinstance(a, int | float) and isinstance(b, int | float) and a != b


def pair_by_name(guide_drugs, receipt_drugs):
    """같은 약끼리 짝지은 {복약안내 번호: 영수증 번호}. 어느 약인지 하나로 정해지지 않으면 짝짓지 않는다.

    똑같은 이름끼리 먼저 짝짓고, 남은 약만 이름 오타를 봐준다. 한 번에 하면 '세토펜정'과 '스티렌정'처럼
    이름이 가까운 약이 함께 있을 때 후보가 둘이 되어 둘 다 비교하지 못한다.
    """
    guide_names = names_by_index(guide_drugs)
    receipt_names = names_by_index(receipt_drugs)
    pairs = one_to_one_pairs(guide_names, receipt_names, lambda a, b: a == b)
    rest_guide = {g: name for g, name in guide_names.items() if g not in pairs}
    rest_receipt = {r: name for r, name in receipt_names.items() if r not in pairs.values()}
    return pairs | one_to_one_pairs(rest_guide, rest_receipt, is_same_name_with_typo)


def names_by_index(drugs):
    """{번호: 비교용 이름}. 괄호 속 성분은 떼고, 이름을 못 읽은 약은 뺀다."""
    from ocr.ocr_result_formatter import display_drug_name  # 순환 import 피하기

    names = {i: compare_key(display_drug_name(drug.get("명칭"))) for i, drug in enumerate(drugs)}
    return {i: name for i, name in names.items() if name}


def is_same_name_with_typo(a, b):
    """오타만 다른 이름인지. 숫자(함량)가 다르면 다른 약이다 ('싱귤레어정5mg' ↔ '싱귤레어정10mg').

    digits_of는 소수점을 보지 않아 '2.5mg'과 '25mg'은 구별하지 못한다. 똑같은 이름끼리 먼저 짝지어 드물다.
    """
    return digits_of(a) == digits_of(b) and jamo_distance(a, b, limit=MAX_NAME_DISTANCE) <= MAX_NAME_DISTANCE


def one_to_one_pairs(guide_names, receipt_names, is_same):
    """서로에게 하나뿐인 후보끼리만 짝짓는다."""
    candidates = [(g, r) for g, a in guide_names.items() for r, b in receipt_names.items() if is_same(a, b)]
    guide_counts = [g for g, _ in candidates]
    receipt_counts = [r for _, r in candidates]
    return {g: r for g, r in candidates if guide_counts.count(g) == 1 and receipt_counts.count(r) == 1}
