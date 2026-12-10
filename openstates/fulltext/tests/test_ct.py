"""OPEN-1531: Connecticut's PDFs are read (upstream's table said DoNotDownload, so the archive fetched nothing).

The text samples below are short, synthetic, and have the shape `pdftotext -layout` gave on six real PDFs from
www.cga.ct.gov (a Raised Bill, a Governor's Bill, a House Joint Resolution, a committee's Joint Favorable text, a file
copy and a Public Act): the words are made up, the layout (margin numbers, "T" table rows, running titles, page footers,
the effective-date table and the back matter after it) is what was measured. No page of a real PDF is stored here.
"""

import pytest

from openstates.ddp_states.ct import clean_connecticut_pdf_text
from openstates.fulltext import CONVERSION_FUNCTIONS, DoNotDownload, get_extract_func

CT = "ocd-jurisdiction/country:us/state:ct/government"

# a committee text: cover block (unnumbered), numbered body over two pages with a running title and footer, then the
# effective-date table and the committee's vote list
NUMBERED_BILL = (
    "     General Assembly              Substitute Bill No. 100\n"
    "       February Session, 2026\n"
    "\n"
    " AN ACT CONCERNING A MADE-UP SUBJECT.\n"
    "\n"
    " Be it enacted by the Senate and House of Representatives in General\n"
    " Assembly convened:\n"
    "\n"
    "1        Section 1. Subdivision (2) of section 1-1 of the general statutes is\n"
    "2      repealed and the following is substituted in lieu thereof (Effective\n"
    "3      from passage):\n"
    "\n"
    " 4        (2) The department may [(A)] (i) act, and [(B)] (ii) report.\n"
    "\n"
    "     LCO                                                                  1 of 2\f"
    "                               Substitute Bill No. 100\n"
    "\n"
    "5    Sec. 2. This section is new.\n"
    "1038   (a) a four digit margin number.\n"
    "\n"
    "      This act shall take effect as follows and shall amend the following\n"
    "      sections:\n"
    "\n"
    "      Section 1     from passage                1-1(2)\n"
    "\n"
    "     LCO                                                                  2 of 2\f"
    "                               Substitute Bill No. 100\n"
    "\n"
    "AGE   Joint Favorable Subst.\n"
    "\n"
    "LCO                                               3 of 3\f"
)

# a Governor's Bill: tables whose rows are numbered "T1", "T2", ...; a row's second line and an empty row
GOVERNORS_BILL = (
    "      Be it enacted by the Senate and House of Representatives in General\n"
    "      Assembly convened:\n"
    "\n"
    "     1        Section 1. The following sums are appropriated:\n"
    "\n"
    "T1        GENERAL FUND                                                   2025-2026\n"
    "T2\n"
    "T3        DEPARTMENT OF EMERGENCY SERVICES AND\n"
    "          PUBLIC PROTECTION\n"
    "T4        Personal Services                                               5,775,000\n"
    "\n"
    "      LCO No. 400                                                             1 of 1\f"
)

# a Public Act: no margin numbers, the running title on pages after the first, "Public Act No." footers
PUBLIC_ACT = (
    "                    Substitute House Bill No. 100\n"
    "\n"
    "                         Public Act No. 26-3\n"
    "\n"
    "AN ACT CONCERNING A MADE-UP SUBJECT.\n"
    "\n"
    "Be it enacted by the Senate and House of Representatives in General\n"
    "Assembly convened:\n"
    "\n"
    "   Section 1. Subsection (a) of section 1-1 of the general statutes is\n"
    "repealed and the following is substituted in lieu thereof (Effective from\n"
    "passage):\n"
    "   (a) The commissioner shall [determine] establish the standard. In 2026\n"
    "2026 supplement to the general statutes, a line that starts with a number.\n"
    "\f"
    "                      Substitute House Bill No. 100\n"
    "attorney admitted to the bar of this state.\n"
    "\n"
    " Governor's Action:\n"
    " Approved April 27, 2026\n"
    "\n"
    "Public Act No. 26-3                                              2 of 2\f"
)

RESOLUTION = (
    "       General Assembly                    House Joint\n"
    "                                           Resolution No. 3\n"
    "\n"
    " RESOLUTION CONFIRMING A MADE-UP AWARD.\n"
    "\n"
    " Resolved by this Assembly:\n"
    "\n"
    "1         That the decision of the commissioner, that compensation in the\n"
    "2      amount of $1.00 be awarded, is confirmed.\n"
    "\n"
    "    LCO No. 1724                                                       1 of 1\f"
)


def test_connecticut_pdf_is_downloaded_and_the_html_entry_is_kept():
    # the bug: upstream's DoNotDownload, which the archiver skips without a count
    assert CONVERSION_FUNCTIONS["ct"]["application/pdf"] is not DoNotDownload
    assert callable(CONVERSION_FUNCTIONS["ct"]["application/pdf"])
    assert "text/html" in CONVERSION_FUNCTIONS["ct"]


def test_a_numbered_bill_keeps_its_body_without_margin_numbers():
    text = clean_connecticut_pdf_text(NUMBERED_BILL)
    assert text.split("\n") == [
        "Section 1. Subdivision (2) of section 1-1 of the general statutes is",
        "repealed and the following is substituted in lieu thereof (Effective",
        "from passage):",
        "(2) The department may [(A)] (i) act, and [(B)] (ii) report.",
        "Sec. 2. This section is new.",
        "(a) a four digit margin number.",
    ]


def test_deleted_text_in_brackets_is_kept():
    assert "[(A)] (i) act, and [(B)] (ii) report" in clean_connecticut_pdf_text(NUMBERED_BILL)


def test_cover_running_titles_footers_and_back_matter_are_not_text():
    text = clean_connecticut_pdf_text(NUMBERED_BILL)
    for noise in (
        "General Assembly",
        "Bill No.",
        "LCO",
        "of 2",
        "AN ACT CONCERNING",
        "This act shall take effect",
        "from passage                1-1(2)",
        "Joint Favorable",
    ):
        assert noise not in text, noise


def test_the_back_matter_is_cut_even_if_the_effective_date_sentence_carries_a_margin_number():
    text = NUMBERED_BILL.replace("      This act shall take effect", "42    This act shall take effect")
    cut = clean_connecticut_pdf_text(text)
    assert cut == clean_connecticut_pdf_text(NUMBERED_BILL)
    assert "This act shall" not in cut and "Joint Favorable" not in cut


def test_a_governors_bill_table_keeps_its_rows_and_continuation_lines_without_t_numbers():
    text = clean_connecticut_pdf_text(GOVERNORS_BILL)
    assert text.split("\n") == [
        "Section 1. The following sums are appropriated:",
        "GENERAL FUND                                                   2025-2026",
        "DEPARTMENT OF EMERGENCY SERVICES AND",
        "PUBLIC PROTECTION",
        "Personal Services                                               5,775,000",
    ]


def test_a_public_act_starts_at_section_1_and_keeps_the_rest_minus_running_titles_and_footers():
    text = clean_connecticut_pdf_text(PUBLIC_ACT)
    lines = text.split("\n")
    # the cover (title lines, the act's number, "AN ACT ...", "Be it enacted ... Assembly convened:") is left out, so
    # the Act starts where the bill's numbered body does
    assert lines[0] == "   Section 1. Subsection (a) of section 1-1 of the general statutes is"
    assert "Public Act No. 26-3" not in text and "AN ACT CONCERNING" not in text
    assert not any("Substitute House Bill No. 100" in line for line in lines)
    assert not any("2 of 2" in line for line in lines)
    assert "attorney admitted to the bar of this state." in text
    assert "Approved April 27, 2026" in text
    # a line that starts with a number but has no margin gap is a body line and stays as printed
    assert "2026 supplement to the general statutes, a line that starts with a number." in lines


def test_an_unnumbered_document_without_the_cover_end_line_is_kept_whole():
    text = clean_connecticut_pdf_text("Special Act No. 26-1\n\nSection 1. Words.\n\n")
    assert text == "Special Act No. 26-1\n\nSection 1. Words."


def test_a_special_act_footer_is_dropped_like_a_public_acts():
    page2 = "                        Senate Bill No. 83\nmore words.\n\nSpecial Act No. 26-1      2 of 2\f"
    text = clean_connecticut_pdf_text("Cover\nAssembly convened:\nSection 1. Words.\f" + page2)
    assert text == "Section 1. Words.\nmore words."


def test_a_resolution_without_a_back_matter_is_read_to_its_last_line():
    assert clean_connecticut_pdf_text(RESOLUTION).split("\n") == [
        "That the decision of the commissioner, that compensation in the",
        "amount of $1.00 be awarded, is confirmed.",
    ]


@pytest.mark.parametrize("text", ["", "\f", "\n\n"])
def test_an_empty_document_reads_to_nothing(text):
    assert clean_connecticut_pdf_text(text) == ""


def test_a_body_line_shaped_like_a_running_title_in_the_middle_of_a_page_stays():
    page = "Public Act No. 26-3   \n  Sentence one.\n   Raised Bill No. 5 \n  Sentence two.\n"
    text = clean_connecticut_pdf_text("Title line\f" + page)
    assert "Raised Bill No. 5" in text and "Sentence two." in text


def _pdf_bytes():
    fitz = pytest.importorskip("fitz")
    doc = fitz.open()
    for number in range(2):
        page = doc.new_page()
        if number:
            page.insert_text((200, 40), "Substitute Bill No. 289", fontsize=10, fontname="cour")
        y = 80
        for line_number, words in ((1, "Section 1. Subdivision (2) of section 9-9 is repealed"), (2, "and the following is substituted [in lieu] thereof:")):
            page.insert_text((50, y), str(line_number + number * 2), fontsize=10, fontname="cour")
            page.insert_text((100, y), words, fontsize=10, fontname="cour")
            y += 14
        page.insert_text((50, 780), "LCO" + " " * 40 + f"{number + 1} of 2", fontsize=10, fontname="cour")
    return doc.tobytes()


def test_the_reader_runs_pdftotext_on_a_real_pdf_end_to_end():
    metadata = {"url": "https://example.invalid/x.PDF", "media_type": "application/pdf", "title": "", "jurisdiction_id": CT}
    text = get_extract_func(metadata)(_pdf_bytes(), metadata)
    assert text.split("\n") == [
        "Section 1. Subdivision (2) of section 9-9 is repealed",
        "and the following is substituted [in lieu] thereof:",
        "Section 1. Subdivision (2) of section 9-9 is repealed",
        "and the following is substituted [in lieu] thereof:",
    ]
