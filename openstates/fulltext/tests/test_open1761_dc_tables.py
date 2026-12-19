"""OPEN-1761: D.C.'s line-numbered prints (Introductions and Engrossments) keep the tables a budget bill prints between its
numbered lines.

Upstream's `text_after_line_numbers` keeps only the lines that start with a margin number. B 26-0663's Engrossment prints the
fund and capital-project tables it adjusts with no margin number, so 3,594 of the 5,501 words on the legislature's own PDF
were missing from the stored text (Engrossment 1,907 words; Introduction 2,735 of 4,748). `ddp_states/dc.py readers()` keeps
an unnumbered block of lines that has a column gap (three spaces between two words) and leaves the rest out as before: the
Mayor's transmittal letter and the memos bound into an Introduction (accepted as left out, Ramon 2026-12-19).

Fixture: `dc_b26_0663_intro_p1_engrossment_p1_p10.pdf`, three real pages of the D.C. Council's LIMS downloads
(`lims.dccouncil.gov`, the bytes the archive holds), joined with `pdfunite`: page 1 of B 26-0663's Introduction (the Mayor's
letter, no margin numbers), then pages 1 (the title and the first numbered lines) and 10 (a fund table between numbered
lines) of its Engrossment. Together 20% of the lines start with a number, so upstream reads it as a numbered print.
"""

from pathlib import Path

from openstates.ddp_states import dc
from openstates.fulltext import CONVERSION_FUNCTIONS
from openstates.fulltext.common import extract_sometimes_numbered_pdf

TESTDATA = Path(__file__).parent / "testdata"
FIXTURE = TESTDATA / "dc_b26_0663_intro_p1_engrossment_p1_p10.pdf"
META = {"jurisdiction_id": "ocd-jurisdiction/country:us/district:dc/government"}
READ = CONVERSION_FUNCTIONS["dc"]["application/pdf"]
KEEP = dc._text_after_line_numbers_keeping_tables


def _old(data: bytes) -> str:
    return extract_sometimes_numbered_pdf(data, META)


def test_the_registered_reader_is_dcs_own():
    assert READ is dc.read_dc_pdf
    assert set(CONVERSION_FUNCTIONS["dc"]) == {"application/pdf"}


def test_the_fund_table_between_numbered_lines_is_kept():
    data = FIXTURE.read_bytes()
    old, new = _old(data), READ(data, META)
    # the defect: upstream threw the table away
    assert "Audit Engagement Fund" not in old
    for kept in (
        "Fund Name",
        "Audit Engagement Fund",
        "(2,000,000)",
        "Books from Birth",
        "Early Childhood Educator Pay Equity Fund",
    ):
        assert kept in new
    # a table row keeps its code and its amount on the same line
    assert any(
        line.split()[:2] == ["AC0", "1010191"] and line.rstrip().endswith("(2,000,000)")
        for line in new.splitlines()
    )


def test_the_numbered_text_reads_as_before_without_its_margin_numbers():
    data = FIXTURE.read_bytes()
    old, new = _old(data), READ(data, META)
    # every numbered line upstream kept is still there, in order, with no margin number in front of it; the one other line
    # upstream kept is the letter's address "1350 Pennsylvania Avenue, NW" (its street number read as a margin number)
    old_lines = [
        line for line in old.splitlines() if line and line != "Pennsylvania Avenue, NW"
    ]
    assert old_lines == [line for line in new.splitlines() if line in old_lines]
    assert "Pennsylvania Avenue, NW" not in new
    assert (
        "To adjust, on a temporary basis, certain allocations in the Fiscal Year 2026 Local Budget"
        in new
    )
    assert "balances and other revenue in the identified accounts" in new
    assert "187   of Columbia" not in new and "\n186 " not in new


def test_the_transmittal_letter_and_the_page_stamp_stay_out():
    new = READ(FIXTURE.read_bytes(), META)
    assert "Dear Chairman Mendelson" not in new
    assert "MURIEL BOWSER" not in new
    assert "ENGROSSED ORIGINAL" not in new


def test_a_block_is_a_table_when_any_line_has_a_column_gap():
    text = "\n".join(
        [
            " 1   Sec. 2. The table below is adopted.",
            "",
            "      100475-HY0.DHA21C.DEVELOPMENT AND",
            "      INITIATIVE                      3030301    (179,503)",
            "",
            " 2   Sec. 3. This act takes effect.",
        ]
    )
    assert KEEP(text).splitlines() == [
        "Sec. 2. The table below is adopted.",
        "100475-HY0.DHA21C.DEVELOPMENT AND",
        "INITIATIVE                      3030301    (179,503)",
        "Sec. 3. This act takes effect.",
    ]


def test_an_unnumbered_prose_block_without_a_column_gap_is_left_out():
    text = "\n".join(
        [
            " 1   Sec. 2. Text.",
            "",
            "The Honorable Phil Mendelson, Chairman",
            "Council of the District of Columbia",
            "",
            " 2   Sec. 3. More text.",
        ]
    )
    assert KEEP(text).splitlines() == ["Sec. 2. Text.", "Sec. 3. More text."]


def test_a_row_that_starts_with_a_long_code_is_a_row_not_a_numbered_line():
    text = "\n".join(
        [
            " 1   Sec. 2. Table.",
            "",
            "       1010191    Audit Engagement Fund      (2,000,000)",
            "       1060193    Utility Payments           (65,000)",
        ]
    )
    assert KEEP(text).splitlines() == [
        "Sec. 2. Table.",
        "1010191    Audit Engagement Fund      (2,000,000)",
        "1060193    Utility Payments           (65,000)",
    ]


def test_a_stamp_or_a_lone_page_number_between_a_table_and_prose_is_dropped():
    text = "\n".join(
        [
            "  ENGROSSED ORIGINAL",
            "      AC0   1010191 Audit Engagement Fund    (2,000,000)",
            "  ENGROSSED ORIGINAL",
            "          4",
            " 187   of Columbia:",
        ]
    )
    assert KEEP(text).splitlines() == [
        "AC0   1010191 Audit Engagement Fund    (2,000,000)",
        "of Columbia:",
    ]


def test_a_year_at_the_start_of_an_unnumbered_line_is_not_taken_for_a_margin_number():
    # up to three digits are a margin number; "2026" is not
    assert KEEP("2026   Budget   Table\n").splitlines() == ["2026   Budget   Table"]


def test_prose_before_a_page_number_or_a_numbered_line_is_not_pulled_into_the_table_after_it():
    # a block ends at a blank line, a stamp or page number, and a numbered line: the prose above stays out
    after_a_page_number = "\n".join(
        [
            "Council of the District of Columbia",
            "          4",
            "      AC0   1010191 Audit Engagement Fund    (2,000,000)",
        ]
    )
    assert KEEP(after_a_page_number).splitlines() == [
        "AC0   1010191 Audit Engagement Fund    (2,000,000)"
    ]
    after_a_numbered_line = "\n".join(
        [
            "Council of the District of Columbia",
            " 5   Sec. 4. Text.",
            "      AC0   1010191 Audit Engagement Fund    (2,000,000)",
        ]
    )
    assert KEEP(after_a_numbered_line).splitlines() == [
        "Sec. 4. Text.",
        "AC0   1010191 Audit Engagement Fund    (2,000,000)",
    ]
