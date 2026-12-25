import io
from datetime import date

import pypdf
import pypdfium2 as pdfium
import pytest
from PIL import Image

from ordnung.documents import DocumentError, find, for_claude, has_date, page_count, page_image, page_texts, to_pdf

QUOTE = "beim Finanzamt Beispieldiabasbach eingehen; er kann schriftlich, elektronisch"


def test_a_pdf_stays_as_it_is(tax_letter):
    assert to_pdf([tax_letter]) == tax_letter
    assert for_claude(tax_letter)[0]["type"] == "document"


def test_a_pdf_locked_against_changes_is_unlocked(tax_letter):
    writer = pypdf.PdfWriter(clone_from=io.BytesIO(tax_letter))
    writer.encrypt("", "an owner's password", algorithm="RC4-128")
    locked = io.BytesIO()
    writer.write(locked)
    assert b"/Encrypt" in locked.getvalue()
    letter = to_pdf([locked.getvalue()])
    assert b"/Encrypt" not in letter
    assert page_texts(letter) == page_texts(tax_letter)


def test_photos_become_one_pdf_with_a_page_each(photo):
    pdf = to_pdf([photo, photo])
    assert page_count(pdf) == 2
    assert page_texts(pdf) == ["", ""]
    assert [block["type"] for block in for_claude(pdf)] == ["image", "image"]
    page = Image.open(io.BytesIO(page_image(pdf, 1)))
    original = Image.open(io.BytesIO(photo))
    assert page.width / page.height == pytest.approx(original.width / original.height, rel=0.01)


def test_a_sideways_photo_is_turned_upright():
    exif = Image.Exif()
    exif[0x0112] = 6  # the camera was turned by 90 degrees
    file = io.BytesIO()
    Image.new("RGB", (400, 300), "white").save(file, "JPEG", exif=exif)
    page = Image.open(io.BytesIO(page_image(to_pdf([file.getvalue()]), 1)))
    assert page.height > page.width


def drawing(format, background, **options):
    file = io.BytesIO()
    Image.new("RGBA" if format == "PNG" else "RGB", (300, 400), background).save(file, format, **options)
    return file.getvalue()


def test_a_transparent_picture_gets_white_paper():
    page = Image.open(io.BytesIO(page_image(to_pdf([drawing("PNG", (0, 0, 0, 0))]), 1)))
    assert page.convert("L").getextrema()[0] > 250


def test_a_photo_from_an_iphone():
    assert page_count(to_pdf([drawing("HEIF", "white")])) == 1


@pytest.mark.parametrize("files", [[], [b""], [b"hello"], [b"%PDF-1.7 broken"], [drawing("TIFF", "white")]])
def test_other_files_are_refused(files):
    with pytest.raises(DocumentError):
        to_pdf(files)


def test_a_quote_is_found_across_a_line_break(tax_letter):
    marks = find(tax_letter, QUOTE)
    assert len(marks) == 2  # the sentence stands on two lines
    assert all(mark.page == 1 and 0 < mark.left < 1 and 0 < mark.top < 1 and mark.height < 0.03 for mark in marks)
    assert marks[0].top < marks[1].top


@pytest.mark.parametrize("turn", [90, 180, 270])
def test_a_quote_is_marked_where_it_is_seen_on_a_turned_page(tax_letter, turn):
    document = pdfium.PdfDocument(tax_letter)
    document[0].set_rotation(turn)
    turned = io.BytesIO()
    document.save(turned)
    page = Image.open(io.BytesIO(page_image(turned.getvalue(), 1))).convert("L")
    marks = find(turned.getvalue(), "beim Finanzamt Beispieldiabasbach eingehen")
    assert marks
    for mark in marks:
        left, top = mark.left * page.width, mark.top * page.height
        box = page.crop((left, top, left + mark.width * page.width, top + mark.height * page.height))
        assert box.getextrema()[0] < 100  # there are letters under the mark


def test_a_quote_that_is_not_in_the_letter_is_not_found(tax_letter):
    assert find(tax_letter, "Bitte zahlen Sie sofort 500 Euro.") == []
    assert find(tax_letter, "") == []


@pytest.mark.parametrize(
    "text",
    ["bis zum 03.09.2026", "am 3.9.", "am 3. September 2026", "by September 3rd", "on 3 Sept 2026", "2026-09-03"],
)
def test_a_date_is_recognised_however_it_is_written(text):
    assert has_date([text], date(2026, 9, 3))


@pytest.mark.parametrize("text", ["am 13.09.2026", "am 3.10.2026", "am 30. September", "Nr. 3/90", "3 Seiten"])
def test_other_dates_are_not(text):
    assert not has_date([text], date(2026, 9, 3))
