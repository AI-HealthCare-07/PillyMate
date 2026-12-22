import io
from unittest.mock import patch

import pypdfium2 as pdfium  # type: ignore[import-untyped]
import pytest
from PIL import Image

from app.services.pdf_first_page_to_jpeg import PdfOpenError, first_page_jpeg, is_pdf


def make_pdf(*sizes: tuple[float, float]) -> bytes:
    with pdfium.PdfDocument.new() as pdf:
        for width, height in sizes:
            pdf.new_page(width, height).close()
        buffer = io.BytesIO()
        pdf.save(buffer)
        return buffer.getvalue()


def test_a4_first_page_becomes_jpeg() -> None:
    jpeg = first_page_jpeg(make_pdf((595, 842)))
    assert jpeg.startswith(b"\xff\xd8\xff")
    with Image.open(io.BytesIO(jpeg)) as image:
        assert max(image.size) == pytest.approx(2000, abs=1)


def test_only_first_page_is_rendered() -> None:
    jpeg = first_page_jpeg(make_pdf((842, 595), (595, 842)))
    with Image.open(io.BytesIO(jpeg)) as image:
        assert image.width > image.height


def test_long_side_is_capped() -> None:
    jpeg = first_page_jpeg(make_pdf((3000, 1000)))
    with Image.open(io.BytesIO(jpeg)) as image:
        assert max(image.size) == pytest.approx(2000, abs=1)


def test_small_page_uses_at_most_300dpi() -> None:
    jpeg = first_page_jpeg(make_pdf((100, 50)))
    with Image.open(io.BytesIO(jpeg)) as image:
        assert image.size == pytest.approx((417, 208), abs=1)


def test_empty_pdf_is_rejected() -> None:
    with pytest.raises(PdfOpenError):
        first_page_jpeg(make_pdf())


def test_broken_pdf_is_rejected() -> None:
    with pytest.raises(PdfOpenError):
        first_page_jpeg(b"%PDF-1.7 garbage")


def test_encrypted_pdf_is_rejected() -> None:
    with (
        patch("app.services.pdf_first_page_to_jpeg.pdfium.PdfDocument", side_effect=pdfium.PdfiumError("암호")),
        pytest.raises(PdfOpenError),
    ):
        first_page_jpeg(b"%PDF-1.7")


def test_is_pdf() -> None:
    assert is_pdf(b"%PDF-1.4") is True
    assert is_pdf(b"\x89PNG\r\n\x1a\n") is False


def test_pdf_with_leading_bytes_is_read() -> None:
    pdf = b"\x00" * 512 + make_pdf((595, 842))
    assert is_pdf(pdf) is True
    assert first_page_jpeg(pdf).startswith(b"\xff\xd8\xff")


def test_header_after_first_1024_bytes_is_not_pdf() -> None:
    assert is_pdf(b"\x00" * 1024 + b"%PDF-1.7") is False
