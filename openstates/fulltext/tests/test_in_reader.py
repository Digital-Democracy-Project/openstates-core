"""OPEN-1674: Indiana's PDF reader (`ddp_states/in.py readers()`): one reading mode for every print, and no struck-out
words.

Upstream's `extract_sometimes_numbered_pdf` decided per file: more than 10% of the lines starting with a number -> keep
only the numbered lines (the Digest, the headers and the footers dropped), otherwise keep everything. Indiana prints
margin line numbers on its committee-report, engrossed and most Introduced prints and none on the Enrolled prints, so
two prints of one bill were read two ways and a comparison of them showed most of the bill as changed (Research
Questions, OPEN-1085 comment 32986: 112 of 333 pairs, median 74.6% of lines changed against 14.5%).

Fixtures are one real page each of HB 1348 (2026), the Indiana General Assembly's PDFs (govbot copy, 2026-12-13):

* `in_hb1348_committee_report_p1.pdf`: page 1 of the House committee report print (02.COMH): the Digest page.
* `in_hb1348_committee_report_p4.pdf`: page 4 of it: margin line numbers on every line, Sec. 3 to Sec. 6.
* `in_hb1348_committee_report_p8.pdf`: page 8 of it: margin line numbers, "(2) (3) IC 13-20-17.5;" where "(2)" is
  struck through (a deleted label) and "(3)" is the new one.
* `in_hb1348_enrolled_p2.pdf`: page 2 of the Enrolled print (07.ENRS): no margin numbers; Sec. 4 to Sec. 9.
"""

import importlib
import inspect
import re
from pathlib import Path

from openstates.fulltext import CONVERSION_FUNCTIONS
from openstates.fulltext.common import extract_sometimes_numbered_pdf
from openstates.fulltext.utils import pdfdata_to_text

TESTDATA = Path(__file__).parent / "testdata"
META = {"jurisdiction_id": "ocd-jurisdiction/country:us/state:in/government"}
IN = importlib.import_module("openstates.ddp_states.in")
READ = CONVERSION_FUNCTIONS["in"]["application/pdf"]
NO_STRIKE_READ = inspect.unwrap(
    READ
)  # Indiana's own extractor, without the strike reader
MARGIN_NUMBER = re.compile(r"^\f?[ \t]{0,4}\d{1,2}[ \t]{2,}\S")


def _read(name: str) -> bytes:
    return (TESTDATA / name).read_bytes()


def _lines(text: str) -> list:
    return [" ".join(line.split()) for line in text.split("\n")]


def test_a_numbered_page_is_read_whole_not_only_its_numbered_lines():
    data = _read("in_hb1348_committee_report_p4.pdf")
    old, new = _lines(extract_sometimes_numbered_pdf(data, META)), _lines(
        READ(data, META)
    )
    assert (
        "HB 1348—LS 7011/DI 150" not in old
    )  # the defect: numbered mode kept only the numbered lines
    assert "HB 1348—LS 7011/DI 150" in new
    # every line the old reader kept is still there, with no margin number in front of it
    assert [line for line in old if line] == [line for line in new if line in old]
    assert 'Sec. 4. As used in this chapter, "grease hauler" means a person' in new


def test_no_margin_number_is_left_in_front_of_a_line():
    for name in (
        "in_hb1348_committee_report_p4.pdf",
        "in_hb1348_committee_report_p8.pdf",
    ):
        raw = pdfdata_to_text(_read(name))
        assert any(
            MARGIN_NUMBER.match(line) for line in raw.split("\n")
        )  # the page does print them
        assert not any(
            MARGIN_NUMBER.match(line) for line in READ(_read(name), META).split("\n")
        )


def test_the_margin_number_of_an_empty_line_goes_too():
    # lines of a real Indiana resolution print (pdftotext -layout): a numbered line, then line 9 with nothing on it, and
    # a page number (centred, far from the margin) that is the cleaner's to drop, not the reader's
    raw = (
        ' 8   begins tomorrow": Therefore,\n 9\n10   Be it resolved: that the House of Representatives\n'
        + " " * 38
        + "2\n"
    )
    out = IN._in_without_margin_numbers(raw).split("\n")
    assert out == [
        'begins tomorrow": Therefore,',
        "",
        "Be it resolved: that the House of Representatives",
        " " * 38 + "2",
        "",
    ]
    # text that starts with a number is not a margin number
    for line in (
        "40 CFR 146.91 to the department",
        "1974 (42 U.S.C. 5401 et seq.).",
        "      7 of this chapter.",
    ):
        assert IN._in_without_margin_numbers(line) == line


def test_an_unnumbered_page_reads_as_it_always_did():
    data = _read("in_hb1348_enrolled_p2.pdf")
    assert (
        READ(data, META)
        == extract_sometimes_numbered_pdf(data, META)
        == pdfdata_to_text(data)
    )


def test_the_digest_stays_in_the_stored_text():
    # Ramon, 2026-12-13: the Digest is kept in the stored text and left out of the comparison only
    text = READ(_read("in_hb1348_committee_report_p1.pdf"), META)
    assert "DIGEST OF HB 1348 (Updated January 21, 2026 3:34 pm - DI 150)" in _lines(
        text
    )
    assert "Synopsis: Regulation of grease control equipment. Establishes a" in _lines(
        text
    )
    assert "January 22, 2026, amended, reported — Do Pass." in _lines(text)


def test_a_struck_out_label_is_gone_and_the_new_one_stays():
    data = _read("in_hb1348_committee_report_p8.pdf")
    old, new = _lines(NO_STRIKE_READ(data, META)), _lines(READ(data, META))
    assert (
        "(2) (3) IC 13-20-17.5;" in old
    )  # the defect: the struck "(2)" printed beside the new "(3)"
    assert "(3) (4) IC 13-20-20;" in old
    assert "(3) IC 13-20-17.5;" in new
    assert "(4) IC 13-20-20;" in new
    assert "(2) IC 13-18-12-7.5;" in new  # an unstruck label of the same list stays
    assert "(5) (6) IC 13-23;" not in new and "(6) IC 13-23;" in new


def test_a_page_with_nothing_struck_gives_the_same_words():
    data = _read("in_hb1348_committee_report_p4.pdf")
    assert _lines(READ(data, META)) == _lines(NO_STRIKE_READ(data, META))
