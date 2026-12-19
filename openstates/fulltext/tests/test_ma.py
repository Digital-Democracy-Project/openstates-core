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


# OPEN-68 (second change): the numbered reader can keep more than 25 characters a page and still be a fragment of the
# PDF: about 700 of the 194th's PDFs (590 docket papers, 103 short numbered papers and budget texts, 36,236 pages; H 4001's
# Senate substituted text keeps 8% of 403 pages) hold a few numbered lines among pages of unnumbered text. `read_pdf`
# reads the whole text layer when the numbered text is under 10% of it (non-blank characters, whole document). A numbered
# bill whose committee cover page is left out by design keeps 30 to 90% and stays numbered (3,569 of the 194th's).
# The lines are the real text of the papers named, in a plain Helvetica PDF as above.
DOCKET_LETTER_PAGE_1 = SD3920_LETTER_PAGE_1 + SD3920_LETTER_OTHER_PAGE * 4  # the real letter body, unnumbered
STRAY_NUMBERED_LINE = "250   Washington Street, Boston, MA 02108-4619, attention of the Commissioner"
H2877_BILL_PAGES = [
    [
        "1   SECTION 1. Chapter 32 of the General Laws is hereby amended by striking out section 6, as appearing in the 2022",
        "2   Official Edition, and inserting in place thereof the following section:-",
        "3          Section 6. Any member in service classified in Group 1 to whom the provisions of this section apply",
        "4   shall be allowed an ordinary disability retirement allowance if the member is unable to perform the duties.",
    ]
]
COMMITTEE_COVER_PAGE = [
    "The committee on Public Service to which was referred the petition of the member for legislation relating to",
    "retirement benefits for members of the contributory retirement system, reports recommending that the accompanying",
    "bill ought to pass. For the committee. Notice of the hearing and the committee's rules are printed with the report.",
    "Chairs of the committee on Public Service: the House Chair and the Senate Chair, State House, Boston, MA 02133.",
]


def _share(data):
    """(numbered non-blank characters, plain non-blank characters, share) as the rule counts them."""
    from openstates.fulltext.utils import text_after_line_numbers

    plain = extract_simple_pdf(data, MA_PDF_METADATA)
    numbered = text_after_line_numbers(plain)
    return _nonblank(numbered), _nonblank(plain), _nonblank(numbered) / max(_nonblank(plain), 1)


def _sized_pdf(numbered_chars, plain_chars):
    """One page whose numbered text is `numbered_chars` non-blank characters and whose whole layer (the line number
    counted) is `plain_chars`; the rest is unnumbered lines of 80 letters."""
    filler = plain_chars - numbered_chars - 1  # the "1" of the line number
    lines = ["1   " + "a" * numbered_chars]
    while filler > 0:
        lines.append("b" * min(80, filler))
        filler -= 80
    return _pdf([lines])


def test_ma_docket_with_a_numbered_address_on_each_page_reads_the_whole_layer():
    pages = [[STRAY_NUMBERED_LINE] + DOCKET_LETTER_PAGE_1 for _ in range(4)]
    data = _pdf(pages)
    numbered, plain, share = _share(data)
    # the situation: above the 25-a-page rule of the first change, yet a few percent of the layer
    assert numbered >= 25 * 4 and share < 0.10, (numbered, plain, share)
    assert not ocr.is_image_only(extract_line_numbered_pdf(data, MA_PDF_METADATA), data)

    text = _read(data)

    assert text == extract_simple_pdf(data, MA_PDF_METADATA)
    assert "Pursuant to Section 2UUUU of Chapter 29" in text
    assert "enclosed a report from the Department of Public Health" in text


def test_ma_short_numbered_paper_with_an_unnumbered_body_reads_the_whole_layer():
    # a 2-page paper (the shape of H 1508, S 2137, S 2784): a numbered line or two, a letter's worth of other text
    pages = [[STRAY_NUMBERED_LINE] + SD3920_LETTER_PAGE_1 * 2, SD3920_LETTER_OTHER_PAGE * 6]
    data = _pdf(pages)
    assert _share(data)[2] < 0.10
    assert _read(data) == extract_simple_pdf(data, MA_PDF_METADATA)


def test_ma_numbered_bill_with_its_cover_page_left_out_stays_numbered():
    # the 3,569 numbered bills: an unnumbered committee cover page is left out by design, the bill text is numbered
    data = _pdf([COMMITTEE_COVER_PAGE] * 2 + H2877_BILL_PAGES * 2)
    numbered, plain, share = _share(data)
    assert 0.10 < share < 0.60, (numbered, plain, share)

    text = _read(data)

    assert text == extract_line_numbered_pdf(data, MA_PDF_METADATA)
    assert "ordinary disability retirement allowance" in text
    assert "The committee on Public Service" not in text


def test_ma_senate_substituted_text_with_8_percent_numbered_reads_the_whole_layer():
    # H 4001 v2 (403 pages, 8% numbered, 173 characters a page): a few numbered lines on pages of tables
    table_row = "Line item appropriation 1599-0026 Reserve for the Operational Services Division 12,500,000 4,200,000"
    page = ["1   " + "Provided, that the amounts shall be expended for the purposes of this item and for no other"] + [
        table_row
    ] * 10
    data = _pdf([page] * 6)
    numbered, plain, share = _share(data)
    assert 0.06 < share < 0.10 and numbered >= 25 * 6, (numbered, plain, share)

    assert _read(data) == extract_simple_pdf(data, MA_PDF_METADATA)


def test_ma_threshold_is_10_percent_of_the_text_layer():
    # 100 numbered characters of a 1,011 / 1,001 / 1,000 / 990 character layer: 9.9%, 9.99%, exactly 10%, 10.1%
    for numbered, plain, expect_numbered in (
        (100, 1011, False),
        (100, 1001, False),
        (100, 1000, True),
        (100, 990, True),
    ):
        data = _sized_pdf(numbered, plain)
        got_numbered, got_plain, _ = _share(data)
        assert (got_numbered, got_plain) == (numbered, plain)
        assert (_read(data) == extract_line_numbered_pdf(data, MA_PDF_METADATA)) is expect_numbered, (numbered, plain)
        if not expect_numbered:
            assert _read(data) == extract_simple_pdf(data, MA_PDF_METADATA)


def test_ma_share_is_one_figure_for_the_whole_document_not_per_page():
    # a page with no numbered line at all (a cover) does not send the document to plain: 0% on that page, about 54% overall
    cover_first = _pdf([COMMITTEE_COVER_PAGE] + H2877_BILL_PAGES * 3)
    assert _share(cover_first)[2] > 0.30
    assert _read(cover_first) == extract_line_numbered_pdf(cover_first, MA_PDF_METADATA)
    # and one dense numbered page among many unnumbered ones does not keep the document numbered: 100% on that page
    one_dense = _pdf(H2877_BILL_PAGES + [SD3920_LETTER_OTHER_PAGE * 6] * 8)
    assert _share(one_dense)[2] < 0.10
    assert _read(one_dense) == extract_simple_pdf(one_dense, MA_PDF_METADATA)


def test_ma_pdf_with_no_text_layer_at_all_reads_empty_and_does_not_divide():
    data = _pdf([[]])
    assert _share(data)[1] == 0
    assert _read(data) == extract_simple_pdf(data, MA_PDF_METADATA)
    assert not _read(data).strip()
