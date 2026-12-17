"""OPEN-1742: Virginia's numbered PDFs keep the unnumbered header lines (year, stage word, tracking code, patron list).

Real bytes: the repo's own 2026 HB 1 and HJ 1 PDFs (numbered "Introduced" template) and the two unnumbered "Chaptered"
PDFs. Mac replica (2026-12-17): 7,688 of 11,943 stored Virginia PDF documents begin with a bare "SESSION" line, 0 hold a
stage-word, tracking-code or split-stamp line."""

import re
from pathlib import Path

import pytest  # type: ignore

from openstates.ddp_states import va
from openstates.fulltext import CONVERSION_FUNCTIONS
from openstates.fulltext.common import extract_sometimes_numbered_pdf
from openstates.fulltext.utils import text_after_line_numbers

DATA = Path(__file__).parent / "testdata"
META = {"url": "x", "title": "x", "jurisdiction_id": "ocd-jurisdiction/country:us/state:va/government", "media_type": "application/pdf"}


def _read(name):
    return va.read_virginia_pdf((DATA / name).read_bytes(), META)


def _old(name):
    return extract_sometimes_numbered_pdf((DATA / name).read_bytes(), META)


def test_virginia_pdf_reader_is_the_one_registered():
    assert va.readers()["application/pdf"] is va.read_virginia_pdf
    assert CONVERSION_FUNCTIONS["va"]["application/pdf"] is va.read_virginia_pdf


def test_hb1_keeps_year_stage_tracking_code_and_patron_list():
    lines = _read("va_hb1_2026.pdf").splitlines()
    assert lines[:4] == ["2026 SESSION", "INTRODUCED", "26101997D", "HOUSE BILL NO. 1"]
    assert "SESSION" not in lines  # the old reader stored the year-less word alone
    patron = [line for line in lines if line.startswith("Patrons—Ward, ")]
    assert len(patron) == 1
    assert patron[0].endswith("Tran, Watts and Willett")  # the wrapped list is one line, as the HTML prints it
    assert "Callsen, Carnegie" in patron[0]


def test_hj1_resolution_keeps_its_header_lines():
    text = _read("va_hj1_2026.pdf")
    assert text.splitlines()[0] == "2026 SESSION"
    assert "SESSION" not in text.splitlines()
    assert "HOUSE JOINT RESOLUTION NO. 1" in text.splitlines()


def test_numbered_lines_are_still_stripped():
    text = _read("va_hb1_2026.pdf")
    assert "HOUSE BILL NO. 1" in text.splitlines()
    assert not re.search(r"(?m)^\s*\d{1,3}\s{2,}\S", text)  # no margin number left in front of a line


def test_every_old_line_is_still_there_in_order_and_only_unnumbered_lines_are_added():
    for name in ("va_hb1_2026.pdf", "va_hj1_2026.pdf"):
        old = [line for line in _old(name).splitlines()]
        new = _read(name).splitlines()
        it = iter(new)
        # "SESSION" is read as "2026 SESSION" now; every other old line is kept in order
        assert all(line == "SESSION" or line in it for line in old)


def test_furniture_is_not_kept():
    text = _read("va_hb1_2026.pdf")
    lines = text.splitlines()
    assert "+" not in lines
    assert "INTRODU CED" not in lines  # the margin stamp the PDF breaks in two
    assert not re.search(r"(?m)^\d{1,2}/\d{1,2}/\d{2} \d{1,2}:\d{2}$", text)  # generation timestamp
    assert not [line for line in lines if line.isdigit()]  # page number
    assert not [line for line in lines if not line.strip()]


def test_a_body_line_whose_margin_number_did_not_print_is_kept():
    # HB 1 line 28 wraps onto a second line that has no margin number; the old reader dropped it
    assert "rate not less than the greater of (i) the adjusted state hourly minimum wage" in _read("va_hb1_2026.pdf")
    assert "rate not less than the greater of (i) the adjusted state hourly minimum wage" not in _old("va_hb1_2026.pdf")


@pytest.mark.parametrize("name", ["va_hb19_chaptered_2026.pdf", "va_hb1_chaptered_2026.pdf"])
def test_unnumbered_chaptered_template_reads_exactly_as_before(name):
    assert _read(name) == _old(name)


def test_reading_is_repeatable_and_a_document_with_no_unnumbered_lines_is_the_old_result():
    assert _read("va_hb1_2026.pdf") == _read("va_hb1_2026.pdf")
    only_numbered = "\n".join(f"{n:>5}   line {n} of the bill" for n in range(1, 30))
    assert va._text_after_line_numbers_keeping_unnumbered(only_numbered) == text_after_line_numbers(only_numbered)


def test_margin_number_rules_on_synthetic_lines():
    text = "\n".join(
        [
            "                2026 SESSION",  # a year is not a margin number: kept whole
            "  5   A BILL to amend",  # margin number: stripped
            "100   three-digit margin number: stripped",
            "1000   a four-digit margin number that is not a year: stripped",
            "                2025 budget line that starts with a year but has no margin number",
            "       +",
            "                29",
            "1/30/26 15:09",
            "  7   2027, until the date",  # margin number then a year: only the margin goes
        ]
    )
    assert va._text_after_line_numbers_keeping_unnumbered(text).splitlines() == [
        "2026 SESSION",
        "A BILL to amend",
        "three-digit margin number: stripped",
        "a four-digit margin number that is not a year: stripped",
        "2025 budget line that starts with a year but has no margin number",
        "2027, until the date",
    ]


def test_patron_block_joins_only_the_lines_after_a_patron_line():
    text = "\n".join(
        [
            "                Patrons—A, B, C,",
            "                    D, E",
            "  6   —————",
            "                Be it enacted, an unnumbered line at the Patron line's own indent",
            "                    stray unnumbered body line",
        ]
    )
    assert va._text_after_line_numbers_keeping_unnumbered(text).splitlines() == [
        "Patrons—A, B, C, D, E",
        "—————",
        "Be it enacted, an unnumbered line at the Patron line's own indent",
        "stray unnumbered body line",
    ]


def test_an_unnumbered_line_at_the_patron_lines_own_indent_is_not_joined_to_it():
    text = "\n".join(["                Patron—A", "                Be it enacted by the General Assembly"])
    assert va._text_after_line_numbers_keeping_unnumbered(text).splitlines() == [
        "Patron—A",
        "Be it enacted by the General Assembly",
    ]


def test_other_states_read_exactly_as_before():
    # the shared reader gets no hook unless a state passes one: same text as upstream's numbered path
    data = (DATA / "va_hb1_2026.pdf").read_bytes()
    from openstates.fulltext.utils import pdfdata_to_text

    assert extract_sometimes_numbered_pdf(data, META) == text_after_line_numbers(pdfdata_to_text(data))
    assert extract_sometimes_numbered_pdf(data, META).splitlines()[0] == "SESSION"


def test_the_stored_text_cleaner_has_nothing_left_to_remove_from_the_new_text():
    from openstates.ddp_states._stored_text import clean_stored_text

    for name in ("va_hb1_2026.pdf", "va_hj1_2026.pdf"):
        text = _read(name)
        assert clean_stored_text(text, "va", "application/pdf") == text
