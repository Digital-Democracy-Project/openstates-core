"""OPEN-837: Maryland PDFs, read with the line-numbered reader only when the document has line numbers.

The fixtures are real pages, each cut from the published PDF with PyMuPDF (pdftotext reads the cut page exactly as
it reads that page in the whole file):

* Senate Bill 907 (2026RS), Chapter 28, page 1 (`2026RS/Chapters_noln/CH_28_sb0907t.pdf`): the signed law, printed
  without line numbers. The line-numbered reader read the whole file to 0 characters.
* Senate Bill 907 (2026RS), Third Reader, page 1 (`2026RS/bills/sb/sb0907T.pdf`): every line of the act numbered.
"""

from pathlib import Path

from openstates.fulltext import CONVERSION_FUNCTIONS, get_extract_func
from openstates.fulltext.common import (
    extract_line_numbered_pdf,
    extract_sometimes_numbered_pdf,
)
from openstates.fulltext.utils import pdfdata_to_text

TESTDATA = Path(__file__).parent / "testdata"
MD = "ocd-jurisdiction/country:us/state:md/government"


def _read(name: str, url: str) -> str:
    metadata = {
        "url": url,
        "media_type": "application/pdf",
        "title": "",
        "jurisdiction_id": MD,
    }
    return get_extract_func(metadata)((TESTDATA / name).read_bytes(), metadata)


def test_a_chapter_law_is_read_whole():
    data = (TESTDATA / "md_sb907_chapter28_p1.pdf").read_bytes()
    text = _read(
        "md_sb907_chapter28_p1.pdf",
        "http://mgaleg.maryland.gov/2026RS/Chapters_noln/CH_28_sb0907t.pdf",
    )
    # the bug: no numbered line, so nothing was kept
    assert extract_line_numbered_pdf(data, {}) == ""
    assert text == pdfdata_to_text(data)
    # past the cover lines (the governor's signature line, "Ch. 28", "Chapter 28"): the act itself
    assert "Public Health – Female Genital Mutilation" in text
    assert (
        "FOR the purpose of altering the definition of “abuse” to include female genital mutilation"
        in text
    )


def test_a_third_reader_keeps_the_line_numbered_reading():
    data = (TESTDATA / "md_sb907_third_p1.pdf").read_bytes()
    text = _read(
        "md_sb907_third_p1.pdf",
        "http://mgaleg.maryland.gov/2026RS/bills/sb/sb0907T.pdf",
    )
    assert text == extract_line_numbered_pdf(data, {})
    lines = text.split("\n")
    assert "AN ACT concerning" in lines
    # the unnumbered header (committee, dates, "CHAPTER ______") is still left out, as before
    assert "Introduced and read first time" not in text
    assert "CHAPTER ______" not in text


def test_maryland_reads_pdfs_with_its_own_reader():
    # OPEN-1308: Maryland's reader (md.readers) wraps the shared decision; it is no longer the shared function
    assert list(CONVERSION_FUNCTIONS["md"]) == ["application/pdf"]
    assert CONVERSION_FUNCTIONS["md"]["application/pdf"] is not extract_sometimes_numbered_pdf


def test_an_amended_paragraph_keeps_the_words_on_its_unnumbered_line():
    """OPEN-1308: Senate Bill 148 (2026RS), Enrolled, page 3 (`2026RS/bills/sb/sb0148e.pdf`). The label "(C ) (1)"
    takes numbered line 6; the paragraph's first words are on the unnumbered line under it. The shared reader left
    them out ("(C ) (1) SECTION MAY APPLY ..."); the chapter law has "AN INDIVIDUAL QUALIFIED FOR THE CREDIT UNDER THIS
    SECTION MAY APPLY"."""
    data = (TESTDATA / "md_sb148_enrolled_p3.pdf").read_bytes()
    text = _read(
        "md_sb148_enrolled_p3.pdf",
        "http://mgaleg.maryland.gov/2026RS/bills/sb/sb0148e.pdf",
    )
    shared = extract_line_numbered_pdf(data, {})
    assert "AN INDIVIDUAL QUALIFIED FOR THE CREDIT UNDER THIS" not in shared  # the bug
    lines = text.split("\n")
    i = lines.index("AN INDIVIDUAL QUALIFIED FOR THE CREDIT UNDER THIS")
    assert lines[i + 1].startswith("SECTION MAY APPLY TO THE DEPARTMENT")
    assert "DETERMINE WHETHER THE INDIVIDUAL IS QUALIFIED FOR" in lines
    assert "IF THE TOTAL AMOUNT OF TAX CREDIT CERTIFICATES THE" in lines
    # every numbered line is still there, in order, and the running head is not
    assert [line for line in shared.split("\n")] == [line for line in lines if line in set(shared.split("\n"))]
    assert "SENATE BILL 148" not in text


def test_only_unnumbered_body_lines_are_added():
    """The cover, the signature block, the barcode and the legend are unnumbered too and stay out; a text page that
    is not line-numbered is still read by the shared reader (a chapter law)."""
    from unittest import mock

    from openstates.ddp_states import md

    page = "\n".join(
        [
            "     C8, Q3, Q1                                          (6lr0323)",
            "                                    ENROLLED BILL",
            "                    IN-COLUMN COVER LINE BEFORE THE FIRST NUMBERED LINE",
            "     Introduced by The President and Senators Augustine",
            "                                    SENATE BILL 388",
            " 1   FIRST NUMBERED LINE",
            "                       (2)",
            "                    UNNUMBERED BODY WORDS TO",
            " 2   KEEP THE PARAGRAPH WHOLE.",
            "                                    SENATE BILL 388          2",
            "                    ____________________________________________________",
            "                    EXPLANATION: CAPITALS INDICATE MATTER ADDED TO EXISTING LAW.",
            "     LEFT MARGIN TEXT KEPT: NO INDENT BOUND (OPEN-1315)",
            "                                                   FAR RIGHT TEXT KEPT",
            "28",
            "                                SENATE JOINT RESOLUTION 2                   3",
            "                                                                *sb0388*",
            " 3   LAST NUMBERED LINE",
            "                    UNNUMBERED LINE AFTER THE LAST NUMBERED ONE",
            "                                                      President.",
        ]
    )
    with mock.patch("openstates.fulltext.utils.pdfdata_to_text", return_value=page):
        text = md.readers()["application/pdf"](b"", {})
    assert text.split("\n") == [
        "FIRST NUMBERED LINE",
        "(2)",
        "UNNUMBERED BODY WORDS TO",
        "KEEP THE PARAGRAPH WHOLE.",
        "LEFT MARGIN TEXT KEPT: NO INDENT BOUND (OPEN-1315)",
        "FAR RIGHT TEXT KEPT",
        "LAST NUMBERED LINE",
    ]


def test_a_text_at_or_below_ten_percent_numbered_lines_goes_to_the_shared_reader():
    """The routing is the shared reader's own rule (more than 10% numbered lines -> line-numbered): exactly 10% is
    read whole by the shared reader (a chapter law), one more numbered line is read by Maryland's."""
    from unittest import mock

    from openstates.fulltext import common

    from openstates.ddp_states import md

    def read(numbered):
        lines = [f" {i + 1}   NUMBERED {i}" for i in range(numbered)]
        lines += ["                    INDENTED BODY"] * (100 - numbered)
        page = "\n".join(lines)  # exactly 100 lines
        with mock.patch("openstates.fulltext.utils.pdfdata_to_text", return_value=page), mock.patch.object(
            common, "pdfdata_to_text", return_value=page
        ):
            return page, md.readers()["application/pdf"](b"", {})

    page, text = read(10)  # 10.0%: the shared reader keeps the whole page, line numbers and all
    assert text == page
    page, text = read(11)  # 11.0%: Maryland's reader, numbers stripped
    assert text.split("\n")[:2] == ["NUMBERED 0", "NUMBERED 1"]
    assert text != page


def test_text_lines_outside_columns_12_to_45_are_kept():
    """OPEN-1315. House Bill 1532 (2026RS), Enrolled, page 43 (`2026RS/bills/hb/hb1532e.pdf`): the definition
    "“GRID–ENHANCING" has its second line "TECHNOLOGY” MEANS" unnumbered at column 51 (OPEN-1308's bound of 45 dropped
    it, and the Enrolled-to-Chapter comparison showed an invented change). Senate Joint Resolution 2, First Reader,
    page 2 (`2026RS/bills/sj/sj0002f.pdf`): a salary table whose row labels are unnumbered at column 9 and whose
    lines carry bare line numbers on lines of their own."""
    hb = (TESTDATA / "md_hb1532_enrolled_p43.pdf").read_bytes()
    text = _read("md_hb1532_enrolled_p43.pdf", "http://mgaleg.maryland.gov/2026RS/bills/hb/hb1532e.pdf")
    assert extract_line_numbered_pdf(hb, {}).count("TECHNOLOGY” MEANS") == 0  # the shared reader, as the bug
    lines = text.split("\n")
    i = lines.index("[(5)] (6)       (I )   “GRID–ENHANCING")
    assert lines[i + 1] == "TECHNOLOGY” MEANS"

    sj = (TESTDATA / "md_sj2_first_p2.pdf").read_bytes()
    text = _read("md_sj2_first_p2.pdf", "http://mgaleg.maryland.gov/2026RS/bills/sj/sj0002f.pdf")
    lines = text.split("\n")
    for label in ("Appellate Court of Maryland", "Circuit Courts", "District Court"):
        assert label in lines
    assert not any(line.strip().isdigit() for line in lines if line.strip() in {"28", "29", "30", "31", "32", "33"})
    assert not any(line.startswith("SENATE JOINT RESOLUTION") for line in lines)
    assert sj  # the fixture is a real page
