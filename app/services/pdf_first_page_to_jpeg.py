"""처방전·약봉투 PDF 첫 장을 저장과 OCR에 쓸 JPG로 바꾼다."""

import io
import math
import threading
from contextlib import closing

import pypdfium2 as pdfium  # type: ignore[import-untyped]

# PDFium은 서로 다른 문서를 열 때도 여러 스레드에서 동시에 호출하면 안 된다.
_PDFIUM_LOCK = threading.Lock()
_MAX_LONG_SIDE = 2000
_MAX_SCALE = 300 / 72


class PdfOpenError(ValueError):
    """PDF를 열거나 첫 페이지를 그릴 수 없다."""


# PDF 규격은 머리글 `%PDF-`이 맨 앞 1024바이트 안에만 있으면 된다. 앞에 다른 데이터가 붙은 PDF도 PDFium이 연다 (#226 리뷰).
_HEADER_SEARCH_BYTES = 1024


def is_pdf(data: bytes) -> bool:
    return b"%PDF-" in data[:_HEADER_SEARCH_BYTES]


def first_page_jpeg(pdf_bytes: bytes) -> bytes:
    """입력 폼을 포함한 첫 장을 최대 300dpi, 긴 변 2000px로 그린다."""
    try:
        with _PDFIUM_LOCK, pdfium.PdfDocument(pdf_bytes) as pdf:
            if not len(pdf):
                raise PdfOpenError
            pdf.init_forms()
            page = pdf[0]
            width, height = page.get_size()
            if not all(math.isfinite(side) and side > 0 for side in (width, height)):
                raise PdfOpenError

            # render는 픽셀 수를 올림하므로 부동소수점 오차로 2001px이 되지 않게 한다.
            scale = min(math.nextafter(_MAX_LONG_SIDE / max(width, height), 0), _MAX_SCALE)
            with closing(page.render(scale=scale)) as bitmap:
                image = bitmap.to_pil().convert("RGB")
                buffer = io.BytesIO()
                image.save(buffer, format="JPEG", quality=90)
                return buffer.getvalue()
    except pdfium.PdfiumError as error:
        raise PdfOpenError from error
