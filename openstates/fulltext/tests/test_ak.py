"""OPEN-979: Alaska's HTML bill text, read without margin line numbers and bracketed (struck-out) words.

The fixtures are the bill-text block (`<div id="draftOverlay">`, cut verbatim from the page) of real 34th
Legislature versions from www.akleg.gov/basis/Bill/Text/34?Hsid=<id>, fetched 2026-11-29:

* HB 50 as introduced (HB0050A) and enrolled (HB0050Z): a definition narrowed, two bracketed runs, one of them
  wrapping onto a second line.
* CS for SB 50 (SB0050C): one bracketed "[AND]" beside bold-underlined inserted words.
* HB 1 enrolled (HB0001Z): the heading line printed with a bare "00" (no margin span) and bracketed words
  beside inserted ones.
* HJR 1 (HJR001A): one deletion that wraps over twenty printed lines.
* HB 200 (HB0200A): a bracketed run with a margin number printed inside it.
* HB 10 amended (HB0010B): a bracketed run with a statute cite in lower case inside it.
"""

import re
from pathlib import Path

import pytest

from openstates.fulltext import CONVERSION_FUNCTIONS, DoNotDownload
from openstates.fulltext.ak import handle_alaska_html
from openstates.fulltext.common import extractor_for_element_by_id

TESTDATA = Path(__file__).parent / "testdata"
META = {"jurisdiction_id": "ocd-jurisdiction/country:us/state:ak/government"}
# The reader before OPEN-979 (upstream's).
OLD = extractor_for_element_by_id("draftOverlay")
FIXTURES = (
    "ak_hb50_introduced.html",
    "ak_hb50_enrolled.html",
    "ak_cs_sb50_lc.html",
    "ak_hb1_enrolled.html",
    "ak_hjr1_introduced.html",
    "ak_hb200_introduced.html",
    "ak_hb10_amended.html",
)


def _read(name: str) -> bytes:
    return (TESTDATA / name).read_bytes()


def _page(pre: str) -> bytes:
    return f'<html><body><div id="draftOverlay"><pre>{pre}</pre></div></body></html>'.encode()


def _flat(text: str) -> str:
    return " ".join(text.split())


def test_readers_cover_every_media_type_the_scraper_emits():
    # probe gate C: versions carry text/html and application/pdf, documents the bare "pdf"
    readers = CONVERSION_FUNCTIONS["ak"]
    assert readers["text/html"] is handle_alaska_html
    assert readers["application/pdf"] is DoNotDownload
    assert readers["pdf"] is DoNotDownload


def test_committee_substitute_reads_exactly_the_current_text():
    assert handle_alaska_html(_read("ak_cs_sb50_lc.html"), META) == "\n".join(
        [
            "CS FOR SENATE BILL NO. 50(L&C)",
            '"An Act relating to the comprehensive plans of first and second class boroughs."',
            "BE IT ENACTED BY THE LEGISLATURE OF THE STATE OF ALASKA:",
            "* Section 1. AS 29.40.030(a) is amended to read:",
            "(a)  The comprehensive plan is a compilation of policy statements, goals,",
            "standards, and maps for guiding the physical, social, and economic development, both",
            "private and public, of the first or second class borough, and may include, but is not",
            "limited to, the following:",
            "(1)  statements of policies, goals, and standards;",
            "(2)  a land use plan;",
            "(3)  a community facilities plan;",
            "(4)  a transportation plan;",
            "(5)  a housing development plan; and",
            "(6)  recommendations for implementation of the comprehensive plan.",
        ]
    )


def test_struck_words_are_gone_and_the_spacing_closes_up():
    text = handle_alaska_html(_read("ak_hb50_introduced.html"), META)
    assert "ON MOUNT ALYESKA" not in text and "SNOW CLASSIC" not in text and "FOUR VALLEYS" not in text
    assert "[" not in text and "]" not in text
    # the old reader printed the struck words beside the new ones
    assert "specific location [ON MOUNT ALYESKA] on a specific date and time [AND IS" in _flat(
        OLD(_read("ak_hb50_introduced.html"), META)
    )
    assert text.endswith("specific location on a specific date and time;")


def test_a_deletion_wrapping_over_many_lines_goes_whole():
    text = handle_alaska_html(_read("ak_hjr1_introduced.html"), META)
    assert "CUMULATIVE" not in text and "COMPETITIVE MARKET RATES" not in text and "[" not in text
    assert "Section 16. Appropriation Limit." in text  # the sentence that carries the inserted words stays


def test_a_margin_number_inside_a_bracketed_run_does_not_leave_the_run_behind():
    old = _flat(OLD(_read("ak_hb200_introduced.html"), META))
    # the old reader's text: the run wraps over a page line, so its own margin numbers sit inside it
    assert "A 31 STAFFING REPORT UNDER (b) OF THIS SECTION IF THE DEPARTMENT IS 01 UNABLE" in old
    text = handle_alaska_html(_read("ak_hb200_introduced.html"), META)
    assert "STAFFING REPORT" not in text and "UNABLE" not in text and "PERMANENT GUARDIANS" not in text
    assert "[" not in text and "]" not in text


def test_a_bracketed_run_with_a_lower_case_cite_is_still_a_deletion():
    text = _flat(handle_alaska_html(_read("ak_hb10_amended.html"), META))
    assert "FACULTY MEMBER REGENT AS SPECIFIED" not in text
    assert "as specified in AS 14.40.150(b), the term of office of a regent is eight years." in text


def test_no_margin_number_is_left_including_the_bare_ones():
    for name in FIXTURES:
        text = handle_alaska_html(_read(name), META)
        assert not re.search(r"(?m)^\d\d(?: |$)", text), name
        assert not text.startswith("00") and not text.startswith("0"), name
    assert handle_alaska_html(_read("ak_hb1_enrolled.html"), META).startswith("Enrolled HB 1\n")
    assert handle_alaska_html(_read("ak_hb50_introduced.html"), META).startswith("HOUSE BILL NO. 50\n")


def _letter_words(text: str) -> set:
    return set(re.findall(r"[A-Za-z]+", text))


def test_the_reader_only_takes_out_numbers_and_bracketed_words():
    # every word it reads was on the page (letters only: taking a margin number off "01"An" or joining a word to the
    # punctuation after a closed-up deletion makes a new token), and the inserted words are all kept
    for name in FIXTURES:
        assert _letter_words(handle_alaska_html(_read(name), META)) <= _letter_words(OLD(_read(name), META)), name
    text = _flat(handle_alaska_html(_read("ak_hb1_enrolled.html"), META))
    assert "(j), (k), (l), and (m) of this section" in text  # "[AND] (l)<U>, and (m)</U>": only [AND] goes


def test_a_printed_line_that_starts_with_digits_keeps_them():
    text = handle_alaska_html(
        _page("<p><span class=unselectable>04 </span>12 months [AND]\r\n05 30 days after</p>"), META
    )
    assert text == "12 months\n30 days after"


def test_a_line_whose_margin_number_is_bare_text_is_read():
    text = handle_alaska_html(_page('<span class=unselectable>00 </span>A BILL\r\n01"An Act"\r\n02 Sec. 1.'), META)
    assert text == 'A BILL\n"An Act"\nSec. 1.'


def test_an_unclosed_bracket_is_left_as_printed():
    assert handle_alaska_html(_page("<span class=unselectable>01 </span>a [b c"), META) == "a [b c"


def test_a_page_without_the_text_block_fails_loudly():
    with pytest.raises(AssertionError):
        handle_alaska_html(b"<html><body><div>no bill</div></body></html>", META)
