"""Letters as files. Whatever comes in, a PDF or photos of pages, is kept as one PDF."""

import base64
import ctypes
import io
import re
import threading
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date

import pillow_heif
import pypdfium2 as pdfium
from anthropic.types.beta import BetaContentBlockParam
from PIL import Image, ImageOps

pillow_heif.register_heif_opener()  # iPhone photos

MAX_BYTES = 20_000_000
MAX_PAGES = 30
LONG_EDGE = 2576  # the largest image Claude looks at without scaling it down

_PDFIUM = threading.RLock()  # PDFium can only do one thing at a time


class DocumentError(ValueError):
    """A file that can't be used; the message is for the reader."""


@dataclass(frozen=True)
class Mark:
    """A rectangle on a page, as fractions of the page's size from its top left corner."""

    page: int
    left: float
    top: float
    width: float
    height: float


@contextmanager
def _opened(pdf: bytes) -> Iterator[pdfium.PdfDocument]:
    with _PDFIUM:
        try:
            document = pdfium.PdfDocument(pdf)
            document.init_forms()  # so that a page shows what was typed into its fields
        except pdfium.PdfiumError as error:
            raise DocumentError("This PDF can't be opened. Is it protected by a password?") from error
        try:
            yield document
        finally:
            document.close()


def to_pdf(files: Sequence[bytes]) -> bytes:
    """One PDF from the files of one letter, in their order."""
    if not files or sum(map(len, files)) > MAX_BYTES:
        raise DocumentError(f"Please choose files of at most {MAX_BYTES // 1_000_000} MB together.")
    pdfs = [data if data.lstrip()[:5] == b"%PDF-" else _photo_to_pdf(data) for data in files]
    # A PDF locked against changes opens here, but the Claude API refuses it. Copying its pages unlocks it.
    letter = pdfs[0] if len(pdfs) == 1 and b"/Encrypt" not in pdfs[0] else _merged(pdfs)
    if not 0 < page_count(letter) <= MAX_PAGES:
        raise DocumentError(f"Please choose a letter of at most {MAX_PAGES} pages.")
    return letter


def _merged(pdfs: Sequence[bytes]) -> bytes:
    buffer = io.BytesIO()
    with _PDFIUM:
        whole = pdfium.PdfDocument.new()
        for pdf in pdfs:
            with _opened(pdf) as part:
                if part.formenv:
                    for page in part:
                        page.flatten()  # what was typed into the form becomes part of the page
                        page.close()
                whole.import_pages(part)
        whole.save(buffer)
        whole.close()
    return buffer.getvalue()


def _photo_to_pdf(data: bytes) -> bytes:
    try:
        opened = Image.open(io.BytesIO(data), formats=("JPEG", "PNG", "HEIF", "WEBP"))
        photo = ImageOps.exif_transpose(opened).convert("RGBA")
    except (OSError, ValueError, Image.DecompressionBombError) as error:
        raise DocumentError("Please choose a PDF or a photo (JPEG, PNG or HEIC).") from error
    photo = Image.alpha_composite(Image.new("RGBA", photo.size, "white"), photo).convert("RGB")
    photo.thumbnail((LONG_EDGE, LONG_EDGE))
    buffer = io.BytesIO()
    photo.save(buffer, "PDF", resolution=max(photo.size) / 11.7, quality=88)  # about A4
    return buffer.getvalue()


def page_count(pdf: bytes) -> int:
    with _opened(pdf) as document:
        return len(document)


def page_image(pdf: bytes, number: int, long_edge: int = 1800) -> bytes:
    """Page ``number`` (from 1) as a JPEG."""
    with _opened(pdf) as document:
        if not 1 <= number <= len(document):
            raise DocumentError("There is no such page.")
        page = document[number - 1]
        image = page.render(scale=long_edge / max(page.get_size())).to_pil().convert("RGB")
    buffer = io.BytesIO()
    image.save(buffer, "JPEG", quality=88)
    return buffer.getvalue()


def page_texts(pdf: bytes) -> list[str]:
    """The text inside the PDF, page by page; empty for photos and scans."""
    with _opened(pdf) as document:
        return [page.get_textpage().get_text_range().strip() for page in document]


def for_claude(pdf: bytes) -> list[BetaContentBlockParam]:
    """The letter as Claude reads it: a PDF with text as it is, photos and scans in the best size for reading."""
    if any(page_texts(pdf)):
        return [
            {
                "type": "document",
                "source": {"type": "base64", "media_type": "application/pdf", "data": _base64(pdf)},
            }
        ]
    return [
        {
            "type": "image",
            "source": {
                "type": "base64",
                "media_type": "image/jpeg",
                "data": _base64(page_image(pdf, number, LONG_EDGE)),
            },
        }
        for number in range(1, page_count(pdf) + 1)
    ]


def _base64(data: bytes) -> str:
    return base64.standard_b64encode(data).decode()


def find(pdf: bytes, quote: str) -> list[Mark]:
    """Where ``quote`` stands in the letter: a rectangle for each of its lines, or nothing if it isn't there.

    Line breaks, spaces and hyphens don't count, because a PDF breaks its lines where a quote doesn't.
    """
    wanted = _letters(quote)[0]
    if not wanted:
        return []
    with _opened(pdf) as document:
        for number, page in enumerate(document, start=1):
            textpage = page.get_textpage()
            letters, positions = _letters(textpage.get_text_range())
            start = letters.find(wanted)
            if start >= 0:
                first, last = positions[start], positions[start + len(wanted) - 1]
                rectangles = range(textpage.count_rects(first, last - first + 1))
                return [_mark(page, number, *textpage.get_rect(index)) for index in rectangles]
    return []


def _mark(page: pdfium.PdfPage, number: int, left: float, bottom: float, right: float, top: float) -> Mark:
    """The rectangle as it is seen: a PDF can turn or crop its pages."""
    size, x, y = 10_000, ctypes.c_int(), ctypes.c_int()
    corners = []
    for corner in ((left, bottom), (right, top)):
        pdfium.raw.FPDF_PageToDevice(page, 0, 0, size, size, 0, *corner, x, y)
        corners.append((x.value / size, y.value / size))
    (x1, x2), (y1, y2) = map(sorted, zip(*corners, strict=True))
    return Mark(number, x1, y1, x2 - x1, y2 - y1)


def _letters(text: str) -> tuple[str, list[int]]:
    """``text`` without spaces and punctuation, in lower case, and where each character came from."""
    kept = [(char.lower(), index) for index, char in enumerate(text) if char.isalnum()]
    return "".join(char for char, _ in kept), [index for char, index in kept for _ in char]


def has_date(texts: Sequence[str], wanted: date) -> bool:
    """Whether the letter prints this date, in any usual way of writing it ("3.9.2026", "3. September", "Sept. 3")."""
    day, month, year = wanted.day, wanted.month, wanted.year
    names = _MONTHS[month - 1]
    number = rf"(?<!\d)0?{day}(?!\d)"
    pattern = rf"{number}\s*[.\-/]\s*0?{month}(?!\d)|{number}(?:\.|st|nd|rd|th)?\s*(?:of\s+)?(?:{names})"
    pattern += rf"|(?:{names})[a-zä]*\.?\s*{number}|{year}-0?{month}-0?{day}(?!\d)"
    return any(re.search(pattern, text, re.IGNORECASE) for text in texts)


_MONTHS = ("jan|jän", "feb", "mär|mar", "apr", "mai|may", "jun", "jul", "aug", "sep", "okt|oct", "nov", "dez|dec")
