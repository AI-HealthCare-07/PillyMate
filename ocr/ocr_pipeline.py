"""run_ocr(): 사진 → CLOVA OCR → 처방전·약봉투 파서 → API 명세 형식.

OCR 원문(CLOVA가 읽은 글자 전체)은 파서에만 쓰고 결과에 넣지 않는다. 함수가 끝나면 메모리에서 사라진다.
환자 성명·주민등록번호 같은 식별정보는 정리된 결과에 들어갈 자리가 없다.

API 명세 7절의 AI-1 내부 모듈. BE-2가 `POST /prescriptions`(def, 동기) 안에서 함수로 호출한다.
"""

import time

from ocr import medicine_bag_parser, prescription_parser
from ocr.clova_ocr_client import DEFAULT_TIMEOUT_SECONDS, ClovaCredentials, request_clova_ocr
from ocr.ocr_confidence_policy import RETAKE, judge_ocr_confidence
from ocr.ocr_exceptions import OcrError, OcrInputError, OcrParseError, OcrRecognitionError, OcrRequestError
from ocr.ocr_result_formatter import format_medicine_bag_result, format_prescription_result
from ocr.photo_direction import is_mostly_unreadable, needs_quarter_turn, rotate_image

PRESCRIPTION = "PRESCRIPTION"
PILL_BAG = "PILL_BAG"
SOURCE_TYPES = (PRESCRIPTION, PILL_BAG)
MIN_RETRY_SECONDS = 5

# 파서가 예상하지 못한 배치를 만났을 때 날 수 있는 오류들.
PARSER_ERRORS = (KeyError, TypeError, ValueError, IndexError, ZeroDivisionError, StopIteration, AttributeError)


def detect_image_format(image_bytes):
    """파일 앞부분(매직 넘버)으로 CLOVA에 알려 줄 형식을 정한다. jpg·png만 받는다."""
    if not image_bytes:
        raise OcrInputError("이미지 파일이 비어 있어요.")
    if image_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if image_bytes.startswith(b"\xff\xd8\xff"):
        return "jpg"
    raise OcrInputError("JPG 또는 PNG 이미지만 인식할 수 있어요.")


def validate_source_type(source_type):
    if source_type not in SOURCE_TYPES:
        raise OcrInputError(f"source_type은 {' 또는 '.join(SOURCE_TYPES)}만 쓸 수 있어요.")


def parse_document(fields, source_type):
    """문서 종류에 맞는 파서로 정리한다."""
    if source_type == PRESCRIPTION:
        return prescription_parser.parse(fields)
    return medicine_bag_parser.parse(fields)


def build_result_from_fields(fields, source_type):
    """CLOVA fields → 명세 형식. 네트워크 없이 저장해 둔 CLOVA 응답으로 테스트할 때도 쓴다."""
    validate_source_type(source_type)
    if not fields:
        raise OcrRecognitionError("이미지에서 글자를 찾지 못했어요.")

    try:
        parsed = parse_document(fields, source_type)
        if source_type == PRESCRIPTION:
            return format_prescription_result(parsed)
        return format_medicine_bag_result(parsed)
    except PARSER_ERRORS as error:
        # 원래 예외 메시지에는 읽은 글자가 들어 있을 수 있어서 종류만 남긴다.
        raise OcrParseError(f"인식 결과를 항목으로 정리하지 못했어요 ({type(error).__name__}).") from None


def try_half_turn(fields, reread):
    """뒤집힌 사진이 의심돼도 다시 읽은 결과를 쓸 수 있을 때만 바꾼다."""
    if not is_mostly_unreadable(fields):
        return None
    try:
        second = reread(180)
    except OcrError:
        return None
    return second if judge_ocr_confidence(second)["level"] != RETAKE else None


def run_ocr(image_bytes, source_type, *, credentials=None, timeout_seconds=DEFAULT_TIMEOUT_SECONDS):
    """처방전·약봉투 사진을 읽어 API 명세 7절 형식의 dict를 돌려준다. 동기 함수다.

    image_bytes: jpg 또는 png 파일 내용
    source_type: "PRESCRIPTION"(처방전) 또는 "PILL_BAG"(약봉투)
    credentials: ClovaCredentials. 생략하면 환경변수 CLOVA_OCR_URL, CLOVA_OCR_SECRET을 읽는다.
    timeout_seconds: CLOVA 응답을 기다릴 최대 시간(초)

    실패하면 OcrError의 하위 예외를 던진다 (ocr_exceptions 참고).
    """
    validate_source_type(source_type)
    image_format = detect_image_format(image_bytes)
    credentials = credentials or ClovaCredentials.from_environment()
    deadline = time.monotonic() + timeout_seconds
    fields = request_clova_ocr(image_bytes, image_format, credentials, timeout_seconds)

    def remaining_seconds():
        remaining = deadline - time.monotonic()
        if remaining < MIN_RETRY_SECONDS:
            raise OcrRequestError("사진을 다시 읽을 시간이 부족해요.")
        return remaining

    def reread(degrees):
        remaining_seconds()
        rotated = rotate_image(image_bytes, degrees)
        if rotated is None:
            raise OcrRecognitionError("사진을 돌릴 수 없어요.")
        second = request_clova_ocr(rotated, "jpg", credentials, remaining_seconds())
        return build_result_from_fields(second, source_type)

    if needs_quarter_turn(fields):
        return reread(90)

    try:
        first = build_result_from_fields(fields, source_type)
    except OcrParseError:
        if second := try_half_turn(fields, reread):
            return second
        raise
    if judge_ocr_confidence(first)["level"] == RETAKE:
        return try_half_turn(fields, reread) or first
    return first
