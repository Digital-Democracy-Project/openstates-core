"""OPEN-1531: Connecticut's PDFs are read (upstream's table said DoNotDownload, so the archive fetched nothing).

The text samples below are short, synthetic, and have the shape `pdftotext -layout` gave on six real PDFs from
www.cga.ct.gov (a Raised Bill, a Governor's Bill, a House Joint Resolution, a committee's Joint Favorable text, a file
copy and a Public Act): the words are made up, the layout (margin numbers, "T" table rows, running titles, page footers,
the effective-date table and the back matter after it) is what was measured. No page of a real PDF is stored here; OPEN-1767 stores the `pdftotext` text (not the PDF) of one real bill, SB 87.
"""

from pathlib import Path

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
        # OPEN-1767: the effective-date table is kept, the committee's vote list after it is not
        "This act shall take effect as follows and shall amend the following",
        "sections:",
        "Section 1     from passage                1-1(2)",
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
        "Joint Favorable",
    ):
        assert noise not in text, noise


def test_the_back_matter_is_cut_even_if_the_effective_date_sentence_carries_a_margin_number():
    text = NUMBERED_BILL.replace("      This act shall take effect", "42    This act shall take effect")
    cut = clean_connecticut_pdf_text(text)
    assert cut == clean_connecticut_pdf_text(NUMBERED_BILL)
    assert "Joint Favorable" not in cut
    assert "This act shall take effect as follows" in cut and "Section 1     from passage" in cut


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
    # what ends an Act, the Governor's action, is not text of the law (OPEN-1536)
    assert "Governor's Action" not in text and "Approved April 27, 2026" not in text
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
        for line_number, words in (
            (1, "Section 1. Subdivision (2) of section 9-9 is repealed"),
            (2, "and the following is substituted [in lieu] thereof:"),
        ):
            page.insert_text((50, y), str(line_number + number * 2), fontsize=10, fontname="cour")
            page.insert_text((100, y), words, fontsize=10, fontname="cour")
            y += 14
        page.insert_text((50, 780), "LCO" + " " * 40 + f"{number + 1} of 2", fontsize=10, fontname="cour")
    return doc.tobytes()


def test_the_reader_runs_pdftotext_on_a_real_pdf_end_to_end():
    metadata = {
        "url": "https://example.invalid/x.PDF",
        "media_type": "application/pdf",
        "title": "",
        "jurisdiction_id": CT,
    }
    text = get_extract_func(metadata)(_pdf_bytes(), metadata)
    assert text.split("\n") == [
        "Section 1. Subdivision (2) of section 9-9 is repealed",
        "and the following is substituted [in lieu] thereof:",
        "Section 1. Subdivision (2) of section 9-9 is repealed",
        "and the following is substituted [in lieu] thereof:",
    ]


# ── OPEN-1536: leftover junk found in the first full archive (3,099 stored texts); synthetic, same layout ──────────────


def _numbered_page_footer_text(footer):
    return (
        "1        Section 1. Words that are law.\n"
        "2      More words that are law.\n"
        "\n" + footer + "\f"
        "                   Substitute Bill No. 100\n"
        "3      Words on the second page.\n"
    )


@pytest.mark.parametrize(
    "footer",
    [
        "     LCO                                                                  1 of 2",
        "     LCO No. 3288                                                         1 of 22",
        "     LCO 3609                                                             1 of 1",
        "LCO1 of 2",
        "LCO12 of 20",
    ],
)
def test_every_shape_of_the_lco_page_footer_is_dropped_at_the_page_edge(footer):
    text = clean_connecticut_pdf_text(_numbered_page_footer_text(footer))
    assert text.split("\n") == [
        "Section 1. Words that are law.",
        "More words that are law.",
        "Words on the second page.",
    ]


def test_a_body_line_that_looks_like_a_footer_in_the_middle_of_a_page_stays():
    page = "1        Section 1. Words.\n2      LCO1 of 2\n3      More words.\n"
    assert "LCO1 of 2" in clean_connecticut_pdf_text(page)


def test_a_short_bill_whose_cover_outweighs_its_numbered_lines_is_still_read_as_numbered():
    # 2 numbered lines in 22 (9%): the old ten per cent rule read it as an Act: margin numbers and back matter stayed
    cover = "".join(" REP. NAME %d, %dth Dist.\n" % (i, i) for i in range(1, 9))
    text = (
        " General Assembly\n Raised Bill No. 5001\n" + cover + "\n"
        "1        Section 1. Numbers 278 and 286 of the special acts are repealed.\n"
        "2      Section 2. More.\n"
        "\n"
        "      This act shall take effect as follows and shall amend the following\n"
        "      sections:\n"
        "\n"
        "      Section 1           October 1, 2026                         New section\n"
        "\n"
        "      Statement of Purpose:\n"
        "      To repeal two special acts.\n"
        "\n"
        "      [Proposed deletions are enclosed in brackets.]\n"
        "\n" + "".join(" filler line %d\n" % i for i in range(5))
    )
    assert clean_connecticut_pdf_text(text).split("\n") == [
        "Section 1. Numbers 278 and 286 of the special acts are repealed.",
        "Section 2. More.",
        "This act shall take effect as follows and shall amend the following",
        "sections:",
        "Section 1           October 1, 2026                         New section",
    ]


def test_an_act_with_a_year_table_is_still_unnumbered():
    filler = "".join("Words of section %d of the act.\n" % n for n in range(40))
    text = (
        "Cover\nAssembly convened:\n"
        + filler
        + "  1996                         $112,500\n  1997                         112,000\n"
    )
    assert clean_connecticut_pdf_text(text).split("\n")[-2:] == [
        "  1996                         $112,500",
        "  1997                         112,000",
    ]


def test_a_numbered_documents_unnumbered_table_row_keeps_every_figure():
    # the old unanchored substitution took "000   " out of "300,000   " in the middle of a row
    text = "1        Section 1. Sums:\nT1        Supplemental Payments        300,000      632,035\n   8,645,124      20,086,113      31,704,331\n"
    assert clean_connecticut_pdf_text(text).split("\n") == [
        "Section 1. Sums:",
        "Supplemental Payments        300,000      632,035",
        "8,645,124      20,086,113      31,704,331",
    ]


def test_a_long_act_cover_is_left_out():
    title = "".join("AN ACT TITLE LINE NUMBER %d\n" % i for i in range(1, 15))
    text = (
        "Substitute House Bill No. 5464\n\nPublic Act No. 26-63\n\n"
        + title
        + "\nBe it enacted by the Senate and House of Representatives in General\nAssembly convened:\n\n   Section 1. Words.\n"
    )
    assert clean_connecticut_pdf_text(text) == "   Section 1. Words."


def test_the_governors_action_that_ends_an_act_is_not_text():
    base = "Cover\nAssembly convened:\nSection 1. Words.\nmore words.\n"
    assert (
        clean_connecticut_pdf_text(base + "\n Governor's Action:\n Approved April 27, 2026\n")
        == "Section 1. Words.\nmore words."
    )
    vetoed = (
        base
        + "\n Governor's Action:\n Approved March 3, 2026\n Line Item Vetoed by the Governor: Sections 5(a), 6, 7\n"
    )
    assert clean_connecticut_pdf_text(vetoed) == "Section 1. Words.\nmore words."


def test_an_unknown_line_after_the_governors_action_keeps_the_block():
    base = "Cover\nAssembly convened:\nSection 1. Words.\n\n Governor's Action:\n Approved April 27, 2026\n Something else\n"
    assert "Governor's Action:" in clean_connecticut_pdf_text(base)


def test_a_proposed_bill_ends_before_its_statement_of_purpose():
    text = (
        "Cover\nAssembly convened:\nThat the sum of ____ dollars be appropriated.\n\n"
        "Statement of Purpose:\nTo expand skills.\n\n[Proposed deletions are enclosed in brackets.]\n"
    )
    assert clean_connecticut_pdf_text(text) == "That the sum of ____ dollars be appropriated."
    # only the exact heading line ends it
    law = "Cover\nAssembly convened:\nsets out a statement of purpose for which the code is proposed,\nStatement of Purpose for the code.\n"
    assert "Statement of Purpose for the code." in clean_connecticut_pdf_text(law)


FILE_COPY_RESOLUTION = (
    "                                       Senate\n"
    "    General Assembly                                          File No. 56\n"
    "      February Session, 2026                         Senate Resolution No. 4\n"
    "    Senate, March 18, 2026\n"
    "    The Senate Committee on Appropriations reported through\n"
    " RESOLUTION PROPOSING APPROVAL OF A MADE-UP AGREEMENT.\n"
    " Resolved by the Senate:\n"
    "1        That the agreement is approved.\n"
    "2     Words.\n"
    "      APP         Senate Favorable\n"
    "    The following Fiscal Impact Statement and Bill Analysis are prepared for the benefit of the members of\n"
    "    the General Assembly, solely for purposes of information.\n"
    "      Agency Affected            Fund-Effect               FY 27 $\n"
    "      UConn                    OF - Cost                  3,262,561\n"
)


def test_a_resolutions_file_copy_keeps_its_body_without_cover_vote_line_and_fiscal_note():
    assert clean_connecticut_pdf_text(FILE_COPY_RESOLUTION).split("\n") == ["That the agreement is approved.", "Words."]


def test_a_vote_line_not_followed_by_the_fiscal_note_stays():
    text = FILE_COPY_RESOLUTION.replace("The following Fiscal Impact Statement", "Another note")
    assert "APP         Senate Favorable" in clean_connecticut_pdf_text(text)


def test_a_numbered_document_ends_before_its_statement_of_purpose_even_without_an_effective_date_sentence():
    text = "1        Section 1. Words.\n2      More words.\n\n      Statement of Purpose:\n      To do things.\n"
    assert clean_connecticut_pdf_text(text).split("\n") == ["Section 1. Words.", "More words."]


def test_an_act_whose_first_number_like_line_is_a_year_row_stays_unnumbered_even_with_a_later_one_row():
    filler = "".join("Words of section %d of the act.\n" % n for n in range(40))
    text = "Cover\nAssembly convened:\n" + filler + "  1996                         $112,500\n  1     first item\n"
    assert clean_connecticut_pdf_text(text).split("\n")[-2:] == ["  1996                         $112,500", "  1     first item"]


# ── OPEN-1767: the effective-date table is kept; what the legislature prints after it is not ────────────────────────────

_SB87 = Path(__file__).parent / "testdata" / "ct_sb87_substitute_bill_pdftotext_layout.txt"
_SB87_TABLE = [
    "This act shall take effect as follows and shall amend the following",
    "sections:",
    "Section 1     from passage                 New section",
    "Sec. 2        January 1, 2027              New section",
    "Sec. 3        January 1, 2027              New section",
    "Sec. 4        January 1, 2027              38a-479b(c)",
]


def test_sb_87_real_pdftotext_keeps_its_table_and_nothing_after_it():
    # `pdftotext -layout` of the real Substitute Bill No. 87 as www.cga.ct.gov serves it (7 pages, 1,747 words; the same
    # file as stored document 440496). Before OPEN-1767 the text ended at "(E)..." and Section 4's date was lost.
    text = clean_connecticut_pdf_text(_SB87.read_text())
    lines = text.split("\n")
    assert lines[-6:] == _SB87_TABLE
    assert len(text.split()) == 1387 + 39  # the 1,387 words stored today, plus the table's 39
    # everything the old reader dropped after the table is still dropped
    for dropped in ("Statement of Legislative Commissioners", "The title was changed", "for consistency", "Joint Favorable"):
        assert dropped not in text, dropped
    assert not any(line.startswith("LCO") or "Substitute Bill No." in line for line in lines)
    # the line the old text ended on is still right before the table
    assert lines[-7] == "timely filing requirements."


def test_a_table_that_ends_at_a_statement_of_purpose_then_vote_line_and_fiscal_note():
    # a file copy: table, the statement of purpose, the committee's vote line, the fiscal note (all after the table)
    text = (
        "1        Section 1. Words.\n2      More words.\n"
        "\n      This act shall take effect as follows and shall amend the following sections:\n\n"
        "      Section 1     October 1, 2026     New section\n"
        "      Sec. 2        July 1, 2027        4-1\n"
        "\n      Statement of Purpose:\n      To do things.\n"
        "\n      JUD         Joint Favorable Subst.\n"
        "      The following Fiscal Impact Statement and Bill Analysis are prepared for the benefit of the members of\n"
        "      Agency Affected            Fund-Effect               FY 27 $\n"
        "      UConn                    OF - Cost                  3,262,561\n"
    )
    assert clean_connecticut_pdf_text(text).split("\n") == [
        "Section 1. Words.",
        "More words.",
        "This act shall take effect as follows and shall amend the following sections:",
        "Section 1     October 1, 2026     New section",
        "Sec. 2        July 1, 2027        4-1",
    ]


def test_a_governors_bills_table_is_kept_and_its_numbered_fiscal_tables_after_it_are_not():
    text = (
        "1        Section 1. The following sums are appropriated:\n"
        "T1        GENERAL FUND                                                   2025-2026\n"
        "T2        Personal Services                                               5,775,000\n"
        "\n      This act shall take effect as follows and shall amend the following sections:\n\n"
        "      Section 1     from passage                 New section\n"
        "T3        OFFICE OF POLICY AND MANAGEMENT                                 300,000\n"
        "T4        Other Expenses                                                  8,645,124   20,086,113\n"
    )
    out = clean_connecticut_pdf_text(text).split("\n")
    assert out[-2:] == [
        "This act shall take effect as follows and shall amend the following sections:",
        "Section 1     from passage                 New section",
    ]
    assert "300,000" not in "\n".join(out) and "8,645,124" not in "\n".join(out)


def test_a_row_that_wraps_keeps_its_second_line_but_a_paragraph_after_a_blank_line_does_not():
    text = (
        "1        Section 1. Words.\n"
        "\n      This act shall take effect as follows and shall amend the following sections:\n\n"
        "      Section 1     from passage                 New section\n"
        "      Sec. 2        October 1, 2026              1-1, 1-2, 1-3, 1-4,\n"
        "                                                 1-5 and 1-6\n"
        "      Sec. 3        October 1, 2026              New section\n"
        "\n      Statement of Legislative Commissioners:\n      The title was changed.\n"
    )
    out = clean_connecticut_pdf_text(text).split("\n")
    assert out[-3:] == [
        "Sec. 2        October 1, 2026              1-1, 1-2, 1-3, 1-4,",
        "1-5 and 1-6",
        "Sec. 3        October 1, 2026              New section",
    ]
    assert "The title was changed." not in out and "Statement of Legislative Commissioners:" not in out


def test_a_table_split_by_a_page_break_keeps_both_halves_without_the_running_title_and_footer():
    text = (
        "1        Section 1. Words.\n"
        "\n      This act shall take effect as follows and shall amend the following sections:\n\n"
        "      Section 1     from passage                 New section\n"
        "\n     LCO                                                                  1 of 2\f"
        "                               Substitute Bill No. 100\n"
        "\n      Sec. 2        January 1, 2027              New section\n"
        "\n      Statement of Legislative Commissioners:\n      The title was changed.\n"
        "\n     LCO                                                                  2 of 2\f"
    )
    out = clean_connecticut_pdf_text(text).split("\n")
    assert out[-2:] == [
        "Section 1     from passage                 New section",
        "Sec. 2        January 1, 2027              New section",
    ]
    assert not any("LCO" in line or "Bill No." in line or "Statement" in line for line in out)


def test_a_sentence_without_a_colon_gives_no_table_and_the_document_ends_where_it_did():
    text = (
        "1        Section 1. Words.\n"
        "\n      This act shall take effect as follows and shall amend the following\n"
        "      sections\n"
        "\n      Section 1     from passage                 New section\n"
        "      Sec. 2        January 1, 2027              New section\n"
        "\n      Statement of Purpose:\n      To do things.\n"
    )
    assert clean_connecticut_pdf_text(text) == "Section 1. Words."


def test_a_table_row_line_with_a_margin_number_keeps_the_row_without_it():
    text = (
        "1        Section 1. Words.\n"
        "5      This act shall take effect as follows and shall amend the following sections:\n"
        "6      Section 1     from passage                 New section\n"
        "7      Sec. 2        January 1, 2027              New section\n"
    )
    assert clean_connecticut_pdf_text(text).split("\n")[-2:] == [
        "Section 1     from passage                 New section",
        "Sec. 2        January 1, 2027              New section",
    ]


@pytest.mark.parametrize(
    "heading",
    [
        "Statement of Purpose:",
        "Statement of Legislative Commissioners:",
        "JUD         Joint Favorable Subst.",
        "The following Fiscal Impact Statement and Bill Analysis are prepared for the benefit of the members of",
        # a heading or running title this reader has never seen: unknown text under the last row is not kept
        "Some Heading Nobody Has Seen:",
        "Raised Bill No. 5001",
        "Fiscal Note",
    ],
)
def test_the_furniture_right_under_the_last_row_without_a_blank_line_is_not_a_wrapped_row(heading):
    text = (
        "1        Section 1. Words.\n"
        "      This act shall take effect as follows and shall amend the following sections:\n"
        "      Section 1     from passage                 New section\n"
        "      " + heading + "\n      More furniture.\n"
    )
    assert clean_connecticut_pdf_text(text).split("\n")[-1] == "Section 1     from passage                 New section"


def test_a_sentence_that_meets_back_matter_before_its_colon_gives_no_table():
    text = (
        "1        Section 1. Words.\n"
        "      This act shall take effect as follows and shall amend the following\n"
        "      Statement of Purpose:\n"
        "      To do things.\n"
    )
    assert clean_connecticut_pdf_text(text) == "Section 1. Words."


def test_a_row_keeps_one_wrapped_line_and_a_second_deeply_indented_line_is_not_kept():
    text = (
        "1        Section 1. Words.\n"
        "\n      This act shall take effect as follows and shall amend the following sections:\n\n"
        "      Sec. 2        October 1, 2026              1-1, 1-2, 1-3, 1-4,\n"
        "                                                 1-5 and 1-6\n"
        "                                                 unknown deeply indented text\n"
    )
    assert clean_connecticut_pdf_text(text).split("\n")[-2:] == [
        "Sec. 2        October 1, 2026              1-1, 1-2, 1-3, 1-4,",
        "1-5 and 1-6",
    ]
