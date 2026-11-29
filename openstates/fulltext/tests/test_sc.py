"""OPEN-977: South Carolina's bill text (HTML), read without its struck-out words or page chrome,
and the Word (.docx) copy not read.

The fixtures are real, whole pages from scstatehouse.gov (fetched 2026-11-29):

* S 100 (2023-2024), the current ("Filed") page: a page the site made with the older `sc_strike`
  class, and the page's chrome (status block, table of actions, version dates, "last updated").
* H 3500 (2023-2024), the 04/04/2023 "Amended" version: the newer `scstrike` / `scinsert` classes.
* H.CR 3003 (2025-2026), the current page: a bill under `<div class="document">`, nothing struck.
* H 5000 (2025-2026), the March 4, 2026 committee report: the cover sheet and the body in two
  separate divs, `WordSection1` and `WordSection2`, nothing struck.
"""

import re
from pathlib import Path

import pytest

from openstates.fulltext import CONVERSION_FUNCTIONS, DOCX_MIMETYPE, DoNotDownload
from openstates.fulltext.common import extract_from_p_tags_html
from openstates.fulltext.sc import handle_south_carolina_html

TESTDATA = Path(__file__).parent / "testdata"
META = {"jurisdiction_id": "ocd-jurisdiction/country:us/state:sc/government"}
FIXTURES = (
    "sc_s100_current_2023.html",
    "sc_h3500_amended_2023.html",
    "sc_hcr3003_current_2025.html",
    "sc_h5000_committee_report_2026.html",
)
CHROME = (
    "STATUS INFORMATION",
    "HISTORY OF LEGISLATIVE ACTIONS",
    "VERSIONS OF THIS BILL",
    "This web page was last updated",
    "Download This Bill",
)


def _read(name: str) -> bytes:
    return (TESTDATA / name).read_bytes()


def _page(body: str) -> bytes:
    return f'<html><body><p>chrome</p><div class="document">{body}</div></body></html>'.encode()


def _flat(text: str) -> str:
    return " ".join(text.split())


def test_html_has_the_new_reader_and_the_word_copy_is_not_downloaded():
    assert CONVERSION_FUNCTIONS["sc"]["text/html"] is handle_south_carolina_html
    assert CONVERSION_FUNCTIONS["sc"][DOCX_MIMETYPE] is DoNotDownload
    # no other media type was added: gate C (every media type present has an entry) needs these two
    assert set(CONVERSION_FUNCTIONS["sc"]) == {"text/html", DOCX_MIMETYPE}


def test_struck_words_are_gone_and_the_inserted_words_stay():
    text = _flat(handle_south_carolina_html(_read("sc_h3500_amended_2023.html"), META))
    assert "register of deeds may not record any deed" in text
    assert "subsection (A)(1); provided, however," in text
    assert "(B) A clerk of court" in text
    # the old reader printed the struck words beside the inserted ones
    old = _flat(extract_from_p_tags_html(_read("sc_h3500_amended_2023.html"), META))
    assert "register of deeds shall may not record" in old
    assert "violation hereof of this section" in old
    assert "violation of this section" in text


def test_the_older_strike_class_is_removed_too():
    data = _read("sc_s100_current_2023.html")
    assert "claim does not exceed one hundred dollars" in _flat(
        extract_from_p_tags_html(data, META)
    )
    text = _flat(handle_south_carolina_html(data, META))
    assert "one hundred dollars" not in text
    assert "claim does not exceed" in text


@pytest.mark.parametrize("name", FIXTURES)
def test_the_pages_chrome_is_not_read(name):
    data = _read(name)
    old = extract_from_p_tags_html(data, META)
    new = handle_south_carolina_html(data, META)
    assert any(c in old for c in CHROME)  # the old reader did read it
    assert not any(c in new for c in CHROME)


@pytest.mark.parametrize("name", FIXTURES)
def test_the_bill_text_is_kept(name):
    new = _flat(handle_south_carolina_html(_read(name), META))
    assert "General Assembly" in new or "Be it " in new
    assert re.search(r"(A|a) (bill|concurrent RESOLUTION|CONCURRENT RESOLUTION)", new, re.I)
    assert len(new) > 500


def test_a_bill_split_over_two_word_sections_is_read_whole():
    new = _flat(handle_south_carolina_html(_read("sc_h5000_committee_report_2026.html"), META))
    assert "Committee Report" in new  # WordSection1: the cover sheet
    assert "A concurrent RESOLUTION" in new  # WordSection2: the body


def test_a_page_with_nothing_struck_reads_as_the_old_reader_minus_chrome():
    data = _read("sc_hcr3003_current_2025.html")
    old = _flat(extract_from_p_tags_html(data, META))
    new = _flat(handle_south_carolina_html(data, META))
    assert new in old
    assert "Whereas, Officer Matthew Logan Hare was born on February 3, 2001; and" in new


def test_a_direct_word_strike_is_removed():
    data = _page("<p>Finance <s>and</s> Judiciary</p>")
    assert handle_south_carolina_html(data, META) == "Finance  Judiciary"


def test_the_text_around_a_struck_run_is_kept_in_place():
    data = _page('<p>one <span class="scstrike">two </span><span class="scinsert">three </span>four.</p>')
    assert handle_south_carolina_html(data, META) == "one three four."


def test_a_strike_inside_a_strike_is_removed_once():
    data = _page('<p>a <span class="scstrike">b <s>c</s> d</span> e</p>')
    assert handle_south_carolina_html(data, META) == "a  e"


def test_inserted_text_is_not_removed():
    data = _page('<p>old <span class="sc_strike">x</span><span class="sc_insert">new</span></p>')
    assert handle_south_carolina_html(data, META) == "old new"


def test_the_status_block_div_of_the_current_page_is_not_read():
    data = (
        b'<html><body><div class="statusCoverSheet WordSection1"><p>STATUS INFORMATION</p></div>'
        b'<div class="WordSection1"><p>the bill</p></div></body></html>'
    )
    assert handle_south_carolina_html(data, META) == "the bill"


def test_a_page_without_a_bill_div_is_an_error():
    with pytest.raises(AssertionError):
        handle_south_carolina_html(b"<html><body><p>no bill</p></body></html>", META)
