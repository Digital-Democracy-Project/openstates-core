import re
from pathlib import Path
from unittest import mock

from openstates.fulltext import CONVERSION_FUNCTIONS, ocr
from openstates.fulltext.common import extract_line_numbered_pdf, extract_simple_pdf

TEST_DATA_PATH = Path(__file__).parent / "testdata"

# OPEN-37: the enacted Chapter-of-the-Acts page (scrapers/ma/bills.py's
# "Chapter Law Text (Enacted)" version) is plain HTML with no PDF variant. Fixtures below are
# real content fetched 2026-08-14 from the exact bills OPEN-37 names as verification examples
# (H972 -> Chapter 15 of the Acts of 2025) plus a second real chapter (H4889 -> Chapter 139 of
# the Acts of 2024) with its real surrounding page chrome included, to pin that the extractor
# doesn't sweep in the toolbar/sidebar that borders the wanted content on the live page.
MA_METADATA = {
    "url": "https://malegislature.gov/Laws/SessionLaws/Acts/2025/Chapter15",
    "title": "x",
    "jurisdiction_id": "ocd-jurisdiction/country:us/state:ma/government",
}


def test_ma_chapter_law_html_extracts_real_document():
    data = (TEST_DATA_PATH / "ma_chapter15_2025.html").read_bytes()
    metadata = {**MA_METADATA, "media_type": "text/html"}

    text = CONVERSION_FUNCTIONS["ma"]["text/html"](data, metadata)

    assert text
    assert "AN ACT AUTHORIZING THE MASSACHUSETTS WATER RESOURCES AUTHORITY" in text
    assert "SECTION 1." in text
    assert "SECTION 2." in text
    assert "Approved, August 5, 2025." in text


def test_ma_chapter_law_html_excludes_surrounding_page_chrome():
    data = (TEST_DATA_PATH / "ma_chapter139_2024_with_page_chrome.html").read_bytes()
    metadata = {
        **MA_METADATA,
        "url": "https://malegislature.gov/Laws/SessionLaws/Acts/2024/Chapter139",
        "media_type": "text/html",
    }

    text = CONVERSION_FUNCTIONS["ma"]["text/html"](data, metadata)

    assert "AN ACT TO PROVIDE FOR THE FUTURE INFORMATION TECHNOLOGY NEEDS" in text
    assert "Approved, July 29, 2024." in text
    # The preceding toolbar (Print/Prev/Next) and the following sidebar are both real
    # "col-xs-12"-classed siblings on the live page -- must not be swept in.
    assert "Print Page" not in text
    assert "Prev" not in text
    assert "Go Directly to a Session Law" not in text
    assert "This sidebar text must never appear in extracted bill text." not in text


# OPEN-68: Massachusetts' PDF reader kept only lines that start with a line number, so a paper with none (a docket
# paper, a report, a letter, a veto message) came back empty and was stored as a failed extraction (786 of the 194th's
# PDFs). The fixture is the real HD 6593 (an agency report to the Legislature, https://malegislature.gov/Bills/194/
# HD6593.pdf, read 2026-12-16; its bytes match the archived copy's sha256), 5 pages, Microsoft Word, no line numbers.
MA_PDF_METADATA = {**MA_METADATA, "url": "https://malegislature.gov/Bills/194/HD6593.pdf", "media_type": "application/pdf"}


def test_ma_pdf_without_line_numbers_reads_its_text():
    data = (TEST_DATA_PATH / "ma_hd6593_unnumbered_report.pdf").read_bytes()

    text = CONVERSION_FUNCTIONS["ma"]["application/pdf"](data, MA_PDF_METADATA)

    assert "Early Education and Care Data Advisory Commission" in text
    assert "Pursuant to the requirements in Chapter 15D, Section 12" in text
    assert len(text) > 10000


def test_ma_pdf_with_line_numbers_reads_as_before():
    # a line-numbered PDF (Maryland's fixture stands in: the reader's first step is the same function) is not
    # replaced by the fallback: only its numbered lines are kept
    from openstates.fulltext.common import extract_line_numbered_pdf

    data = (TEST_DATA_PATH / "md_sb148_enrolled_p3.pdf").read_bytes()
    expected = extract_line_numbered_pdf(data, MA_PDF_METADATA)
    assert expected.strip()

    assert CONVERSION_FUNCTIONS["ma"]["application/pdf"](data, MA_PDF_METADATA) == expected


# OPEN-68: a docket paper, letter or report with a few lines that happen to start with a number (an address, a page
# footer) made the line-numbered reader return a few stray fragments, not nothing, so the plain-text fallback never
# ran: 1,099 of the 194th's text-layer PDFs (SD 3881: 25 pages, 88 characters) were stored as a fragment and then taken
# for scans by `ocr.is_image_only`. The reader now falls back to the plain text under the same 25 non-blank characters
# per page. The PDFs below are built from the real lines of two archived papers (SD 3920, a 4-page letter of
# transmittal from the Department of Public Health, and H 2877, a line-numbered House bill, both
# https://malegislature.gov/Bills/194/<id>.pdf, read 2026-12-19), because a one-page cut of the real files is 360 KB
# to 2.9 MB (shared fonts); the text is the real text, the file is a plain Helvetica page.
SD3920_LETTER_PAGE_1 = [
    "The Commonwealth of Massachusetts",
    "Executive Office of Health and Human Services",
    "Department of Public Health",
    "250 Washington Street, Boston, MA 02108-4619",
    "Sen. Patricia D. Jehlen          Rep. Thomas M. Stanley",
    "Dear Chairs,",
    "Pursuant to Section 2UUUU of Chapter 29 of the Massachusetts General Laws, please find",
    "enclosed a report from the Department of Public Health entitled Long-Term Care Facility",
    "Quality Improvement Fund Annual Report FY25.",
]
SD3920_LETTER_OTHER_PAGE = [
    "Annual Report for the Long-Term Facility Quality Improvement Fund (the Fund)",
    "This annual report provides the revenue received by, and expenditures from, the Fund during",
    "state fiscal year (FY) 2025, which runs from July 1, 2024 through June 30, 2025 (FY25).",
]
H2877_NUMBERED_PAGE = [
    "9          SECTION 2. Said chapter 32 is hereby further amended by striking out subsection (1) of",
    "10   section 7 and inserting in place thereof the following subsection:-",
    "11          Section 7. (1) Conditions of Allowance. Any member in service classified in Group 1,",
    "12   Group 2 or Group 4, or any member in service classified in Group 3 to whom the provisions of",
    "13   this section apply shall be allowed a disability pension.",
]


def _pdf(pages):
    """A small text PDF, one Helvetica line per row, one list of lines per page (what pdftotext reads back)."""
    objects = ["<< /Type /Catalog /Pages 2 0 R >>", None, "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    kids = []
    for lines in pages:
        text = (
            "BT /F1 10 Tf 12 TL 40 740 Td "
            + " ".join(
                "(" + line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)") + ") Tj T*" for line in lines
            )
            + " ET"
        )
        objects.append(f"<< /Length {len(text)} >>\nstream\n{text}\nendstream")
        content = len(objects)
        objects.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents {content} 0 R "
            "/Resources << /Font << /F1 3 0 R >> >> >>"
        )
        kids.append(f"{len(objects)} 0 R")
    objects[1] = f"<< /Type /Pages /Kids [{' '.join(kids)}] /Count {len(pages)} >>"
    out = b"%PDF-1.4\n"
    offsets = []
    for number, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n{body}\nendobj\n".encode("latin-1")
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    out += "".join(f"{offset:010d} 00000 n \n" for offset in offsets).encode()
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return out


def _read(data):
    return CONVERSION_FUNCTIONS["ma"]["application/pdf"](data, MA_PDF_METADATA)


def _nonblank(text):
    return len(re.sub(r"\s", "", text))


def _numbered_pages(chars_per_page, pages=1):
    """`pages` pages of one numbered line each whose text, after its line number, is `chars_per_page` letters."""
    return _pdf([["1   " + "a" * chars_per_page] for _ in range(pages)])


def test_ma_letter_with_a_stray_numbered_line_reads_its_plain_text():
    data = _pdf([SD3920_LETTER_PAGE_1] + [SD3920_LETTER_OTHER_PAGE] * 3)
    fragment = extract_line_numbered_pdf(data, MA_PDF_METADATA)
    # the situation of the ticket: a stray fragment, not nothing, under 25 characters per page
    assert fragment.strip() and "Washington Street" in fragment and _nonblank(fragment) < 25 * 4

    text = _read(data)

    assert text == extract_simple_pdf(data, MA_PDF_METADATA)
    assert "Pursuant to Section 2UUUU of Chapter 29" in text
    assert "Annual Report for the Long-Term Facility Quality Improvement Fund" in text
    assert _nonblank(text) > 25 * 4 * 10  # far above the fragment
    # and so it is not taken for a scan and sent to OCR
    assert ocr.is_image_only(fragment, data) is True
    assert ocr.is_image_only(text, data) is False


def test_ma_numbered_bill_page_still_reads_as_numbered_text():
    data = _pdf([H2877_NUMBERED_PAGE])
    numbered = extract_line_numbered_pdf(data, MA_PDF_METADATA)
    assert _nonblank(numbered) >= 25  # a real numbered page reads far above the threshold

    text = _read(data)

    assert text == numbered
    assert text != extract_simple_pdf(data, MA_PDF_METADATA)  # the plain text still carries the line numbers
    assert "Conditions of Allowance" in text


def test_ma_threshold_is_25_non_blank_characters_per_page():
    for chars, expect_numbered in ((24, False), (25, True), (26, True)):
        data = _numbered_pages(chars)
        text = _read(data)
        numbered = extract_line_numbered_pdf(data, MA_PDF_METADATA)
        assert _nonblank(numbered) == chars
        assert (text == numbered) is expect_numbered, chars
        if not expect_numbered:
            assert text == extract_simple_pdf(data, MA_PDF_METADATA)


def test_ma_threshold_is_per_page_not_per_document():
    # two pages: 49 numbered characters is 24.5 a page (plain text), 50 is 25 a page (numbered); a per-document
    # reading of "25" would keep both as numbered, and reading it as a total over all pages would switch 50 too
    under, at = _numbered_pages(24, pages=2), _numbered_pages(25, pages=2)
    assert _nonblank(extract_line_numbered_pdf(under, MA_PDF_METADATA)) == 48
    assert _read(under) == extract_simple_pdf(under, MA_PDF_METADATA)
    assert _read(at) == extract_line_numbered_pdf(at, MA_PDF_METADATA)
    # many pages with the same total: 100 characters over 5 pages is 20 a page
    five = _numbered_pages(20, pages=5)
    assert _read(five) == extract_simple_pdf(five, MA_PDF_METADATA)


def test_ma_pdf_with_no_page_count_keeps_the_numbered_text():
    # `ocr.pdf_page_count` answers 0 for a file pdfinfo cannot read: no per-page figure, so the numbered text stands
    data = _numbered_pages(3)
    with mock.patch.object(ocr, "pdf_page_count", return_value=0):
        assert _read(data) == extract_line_numbered_pdf(data, MA_PDF_METADATA)


def test_ma_pdf_with_nothing_numbered_still_falls_back_to_the_plain_text():
    data = _pdf([SD3920_LETTER_OTHER_PAGE])
    assert not extract_line_numbered_pdf(data, MA_PDF_METADATA).strip()
    assert _read(data) == extract_simple_pdf(data, MA_PDF_METADATA)
