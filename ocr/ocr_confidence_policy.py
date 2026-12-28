"""run_ocr() 결과의 신뢰도로 다음 단계를 정한다 (11/24 멘토링 3절 기준).

| 가장 낮은 약 신뢰도 | 판정     | 다음 단계                                   |
| ------------------- | -------- | ------------------------------------------- |
| 0.80 이상           | `OK`     | 인식 결과 확인 (S-04)                       |
| 0.60 이상 ~ 0.80 미만 | `REVIEW` | S-04에서 신뢰도 낮은 약을 강조해 직접 수정  |
| 0.60 미만           | `RETAKE` | 저장하지 않고 다시 찍기                     |

- 판정 단위는 약 한 줄이다. 약이 여러 개면 가장 낮은 신뢰도로 사진 전체를 판정한다.
  흐릿한 부분이 한 곳이라도 있으면 그 부분은 직접 고치거나 다시 찍어야 하기 때문이다.
- 약을 하나도 읽지 못했으면 고칠 거리가 없으니 `RETAKE`다.
- 신뢰도가 없는 약(None)은 판정에서 뺀다. 모든 약이 None이면 `REVIEW`로 보내 보호자가 확인하게 한다.
- 기준값은 "실제 테스트 후 확정"(멘토링 회의록)이라 바꾸기 쉽게 상수로 둔다.
"""

OK = "OK"
REVIEW = "REVIEW"
RETAKE = "RETAKE"

RETAKE_BELOW = 0.6
REVIEW_BELOW = 0.8
# 약 이름 오타를 사전으로 고친 약의 신뢰도 상한. REVIEW로 보내 S-04에서 보호자가 고친 이름을 확인하게 하되,
# 다시 찍기(RETAKE)까지는 보내지 않는다. 원래 신뢰도가 더 낮으면 그 값을 그대로 쓴다.
CORRECTED_NAME_CONFIDENCE = 0.79
# 약봉투에서 잘린 이름을 확정하지 못하면 이름 칸만 확인한다.
TRUNCATED_NAME_CONFIDENCE = 0.79
# 처방전 용법에 '1일 최대 N회'가 있는데 아는 필요시 낱말(필요시·발열시·통증시 …)이 없는 약의 하루 횟수·용법 칸 신뢰도 상한.
# 필요시 약인지 짐작하지 않고(낱말 목록은 세트마다 새 표현이 나와 끝나지 않는다) S-04에서 보호자에게 묻는다.
# 0.8 미만이라 BE field_checks가 '확인 필요'로 표시한다. 약 한 줄 신뢰도·판정은 그대로다 (2026-12-08, 소아 5차 알마겔·부스코판).
UNSURE_AS_NEEDED_CONFIDENCE = 0.79
# 처방전 총량과 곱이 다르면 어느 칸을 잘못 읽었는지 몰라 1회량·횟수·일수를 모두 확인한다.
TOTAL_AMOUNT_MISMATCH_CONFIDENCE = 0.79
# 약봉투 복약안내와 영수증의 숫자가 다른 칸(1회 양·하루 횟수·일수)의 신뢰도 상한.
# 한쪽을 잘못 읽어도 글자 신뢰도가 높으면 표시가 없다. 어느 쪽이 맞는지 모르므로 값은 그대로 두고 S-04에서 보호자에게 묻는다.
# 약 한 줄 신뢰도·판정은 그대로다.
RECEIPT_MISMATCH_CONFIDENCE = 0.79
# 약봉투 1회 양을 일부만 읽었거나 번호와 구분하기 어려울 때 그 칸의 신뢰도 상한. 값은 그대로 두고 보호자에게 묻는다.
UNSURE_DOSE_CONFIDENCE = 0.79
# 약봉투 복약안내 표를 못 읽고 왼쪽 영수증 표로 대신 읽은 약의 신뢰도 상한 (O4 C안, 2026-12-01 팀 결정).
# 영수증 표에는 필요시·용법·약국 안내가 없어 글자를 잘 읽어도 정보가 빠진다. 저장하지 않고 다시 찍기(RETAKE)로 막는다.
# 판정은 'min_confidence < RETAKE_BELOW'(엄격한 미만)라서 RETAKE_BELOW 바로 아래 값을 쓴다. 원래 신뢰도가 더 낮으면 그 값 그대로.
RECEIPT_TABLE_CONFIDENCE = 0.59
# 약봉투에 인쇄된 약 이름이 결과 목록에서 빠졌다고 감지되면, 빠진 약을 모른 채 저장하지 않게 RETAKE로 막는다.
MISSING_DRUG_CONFIDENCE = 0.59


def is_low_confidence(confidence):
    """S-04에서 강조할 약인지. 신뢰도를 모르면 강조하지 않는다."""
    return confidence is not None and confidence < REVIEW_BELOW


def judge_ocr_confidence(result):
    """run_ocr() 결과 → {"level", "min_confidence", "low_confidence_count"}."""
    medications = result.get("medications") or []
    confidences = [m["confidence"] for m in medications if m.get("confidence") is not None]
    min_confidence = min(confidences) if confidences else None
    low_count = sum(1 for value in confidences if is_low_confidence(value))

    if not medications or (min_confidence is not None and min_confidence < RETAKE_BELOW):
        level = RETAKE
    elif min_confidence is None or low_count:
        level = REVIEW
    else:
        level = OK
    return {"level": level, "min_confidence": min_confidence, "low_confidence_count": low_count}
