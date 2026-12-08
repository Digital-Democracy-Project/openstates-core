"""OPEN-1043: Colorado's PDF is read without its struck-out law, and without the running page header.

NO REAL COLORADO PDF IS USED. The real ones (HB 26-1116 v1 to v3) are on the prod host only and the legislature's site
is not read from the Mac. Each test draws a small PDF with PyMuPDF using the geometry the prod agent measured (note
1d49194): Times, a thin horizontal rule (0.6 pt tall) crossing the struck words at a ratio of the word box's height,
new law in CAPITALS in the same font. The rule's ratio is set from the span's own box (as the reader measures it), so
the tests hold the band, not one number. Real-PDF measurement on 20 or more documents is NOT done (ticket acceptance 6).
"""

import fitz  # PyMuPDF
import pytest

from openstates.fulltext import CONVERSION_FUNCTIONS, DoNotDownload
from openstates.fulltext.al import without_struck_text
from openstates.fulltext.common import extract_sometimes_numbered_pdf

META = {"jurisdiction_id": "ocd-jurisdiction/country:us/state:co/government"}
CO_PDF = CONVERSION_FUNCTIONS["co"]["application/pdf"]

# (text, struck): the body of a section that "reads as rewritten", deleted law struck, new law in capitals.
BODY = [
    ("A person gives notice ", False),
    ("forty-eight hours ", True),
    ("TWENTY-FOUR HOURS ", False),
    ("before hearing unless ", False),
    ("not ", True),
    ("THE COURT SAYS.", False),
]


def _page(page, lines, ratio=0.42, numbers=False, header=None):
    """Draw `lines` (each a list of (text, struck) pieces) on `page`; a struck piece gets a thin rule at `ratio` of the
    piece's own span box, from its first to its last character."""
    y = 100.0
    if header:
        page.insert_text((72, 50), header, fontname="tiro", fontsize=9)
    for number, pieces in enumerate(lines, start=1):
        if numbers:
            page.insert_text((36, y), str(number), fontname="tiro", fontsize=9)
        x = 72.0
        for text, struck in pieces:
            page.insert_text((x, y), text, fontname="tiro", fontsize=9)
            width = fitz.get_text_length(text, fontname="tiro", fontsize=9)
            if struck:
                top, bottom = _span_box(page, x, y)
                mid = top + ratio * (bottom - top)
                page.draw_rect(fitz.Rect(x, mid - 0.3, x + width - 3, mid + 0.3), color=None, fill=(0, 0, 0))
            x += width
        y += 18


def _span_box(page, x, y):
    # PyMuPDF merges neighbouring pieces in one font into one span, so the box is the line's span box: the same
    # top and bottom the reader measures a rule against.
    for block in page.get_text("dict")["blocks"]:
        for line in block.get("lines", []):
            for span in line["spans"]:
                if x >= span["bbox"][0] - 0.5 and span["bbox"][1] < y < span["bbox"][3] + 1:
                    return span["bbox"][1], span["bbox"][3]
    raise AssertionError("span not found")


def _pdf(pages):
    doc = fitz.open()
    for draw in pages:
        draw(doc.new_page())
    data = doc.tobytes()
    doc.close()
    return data


def _flat(text):
    return " ".join(text.split())


def _one_page(**kw):
    return _pdf([lambda page: _page(page, [BODY, [("Second line stays.", False)]], **kw)])


def test_struck_words_go_new_law_in_capitals_stays():
    data = _one_page()
    old = _flat(extract_sometimes_numbered_pdf(data, META))
    new = _flat(CO_PDF(data, META))
    assert "forty-eight hours" in old and "unless not" in old  # the fixture has the defect
    assert new == "A person gives notice TWENTY-FOUR HOURS before hearing unless THE COURT SAYS. Second line stays."


@pytest.mark.parametrize("ratio", [0.36, 0.42, 0.5, 0.6, 0.69])
def test_the_band_not_one_number(ratio):
    # the measured ratio is 0.42; the reader's band is Alabama's 0.35 to 0.7 of the span box
    assert "forty-eight" not in CO_PDF(_one_page(ratio=ratio), META)


@pytest.mark.parametrize("ratio", [0.1, 0.25, 0.8, 0.9, 1.0])
def test_a_rule_outside_the_band_is_an_underline_not_a_strike(ratio):
    # an underline-like rule at a word's foot (the 2 such objects the prod agent saw in v3, unexamined) strikes nothing
    data = _one_page(ratio=ratio)
    assert without_struck_text(data) is data
    assert "forty-eight hours" in CO_PDF(data, META)


def test_characters_are_only_ever_removed():
    data = _one_page()
    old = extract_sometimes_numbered_pdf(data, META).split()
    new = CO_PDF(data, META).split()
    it = iter(old)
    assert all(word in it for word in new)  # new is a subsequence of old: nothing added or reordered
    assert len(old) - len(new) == 3  # "forty-eight", "hours", "not": the struck words removed on this page


def test_margin_line_numbers_are_dropped_as_in_version_3():
    data = _one_page(numbers=True)
    out = CO_PDF(data, META)
    assert [line for line in out.split("\n") if line.strip()][0].startswith("A person gives")
    assert "1 A person" not in out and "2 Second" not in out
    assert "forty-eight" not in out


def test_the_page_header_is_dropped_whole_lines_only():
    header = "PAGE 2-HOUSE BILL 26-1116"
    data = _pdf([lambda page: _page(page, [BODY], header=header)])
    assert header in extract_sometimes_numbered_pdf(data, META)
    out = CO_PDF(data, META)
    assert "PAGE 2" not in out and "26-1116" not in out
    assert "TWENTY-FOUR HOURS" in out
    # a body sentence naming a page or a bill is kept
    data = _pdf([lambda page: _page(page, [[("See PAGE 2-HOUSE BILL 26-1116 for the rest.", False)]])])
    assert "See PAGE 2-HOUSE BILL 26-1116 for the rest." in CO_PDF(data, META)


def test_a_senate_header_too():
    data = _pdf([lambda page: _page(page, [BODY], header="PAGE 14-SENATE BILL 26-007")])
    assert "PAGE 14" not in CO_PDF(data, META)


def test_a_scan_with_no_drawn_lines_reads_as_before_and_does_not_crash():
    # v1 is a scanned copy: OCR text, no drawn rule at all. Struck law stays; it is not guessed from the text.
    ocr = _pdf([lambda page: _page(page, [[(t, False) for t, _ in BODY]])])
    assert without_struck_text(ocr) is ocr
    assert CO_PDF(ocr, META) == extract_sometimes_numbered_pdf(ocr, META)
    assert "forty-eight hours" in CO_PDF(ocr, META)
    # an image-only page (no text layer at all) reads empty, no crash
    blank = _pdf([lambda page: page.insert_image(fitz.Rect(72, 72, 172, 172), pixmap=fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 8, 8), False))])
    assert CO_PDF(blank, META).strip() == ""


def test_a_cover_page_is_kept():
    cover = [[("This Version Includes All Amendments Adopted in the Second House", False)], [("HOUSE SPONSORSHIP", False)]]
    data = _pdf([lambda page: _page(page, cover), lambda page: _page(page, [BODY])])
    out = CO_PDF(data, META)
    assert "This Version Includes All Amendments" in out and "HOUSE SPONSORSHIP" in out
    assert "forty-eight" not in out


def test_a_file_pymupdf_cannot_open_is_an_extraction_error():
    with pytest.raises(Exception):
        CO_PDF(b"%PDF-1.7\n" + b"\x00" * 64, META)


def test_registration():
    assert set(CONVERSION_FUNCTIONS["co"]) == {"application/pdf", "text/html"}
    assert CONVERSION_FUNCTIONS["co"]["text/html"] is DoNotDownload  # OPEN-1020, unchanged
    assert CONVERSION_FUNCTIONS["co"]["application/pdf"].__wrapped__ is extract_sometimes_numbered_pdf
