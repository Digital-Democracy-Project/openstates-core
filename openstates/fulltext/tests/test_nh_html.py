"""OPEN-1790: New Hampshire's `text/html` reader (openstates/ddp_states/nh.py, `readers()`).

Fixtures are pages gc.nh.gov served to the archive (saved by the archive on 2026-12-23, read from the stored copies, no
new fetch):

* `nh_amend_notice_and_body.html`: amendment 2025-0366s to SB 84, whole page: the "A PDF is not on file" notice, then the
  amendment in `<main id="text"><pre>`.
* `nh_amend_notice_only.html`: the same page with the body of `<main>` removed (no real page of this shape was seen;
  it is the guard's case).
* `nh_ht_page.html`: SB 289 "As Introduced" (an ordinary text page, `<p>` elements, no notice), cut after its first
  paragraphs.
"""

from pathlib import Path

from openstates.fulltext import CONVERSION_FUNCTIONS
from openstates.fulltext.common import extract_from_p_tags_html, extract_sometimes_numbered_pdf

TESTDATA = Path(__file__).parent / "testdata"
META = {
    "jurisdiction_id": "ocd-jurisdiction/country:us/state:nh/government",
    "media_type": "text/html",
    "url": "",
    "title": "",
}
NOTICE = "A PDF is not on file for this bill"


def _extract(name: str) -> str:
    return CONVERSION_FUNCTIONS["nh"]["text/html"]((TESTDATA / name).read_bytes(), META)


def test_amendment_page_reads_the_amendment_not_the_notice():
    text = _extract("nh_amend_notice_and_body.html")
    assert text.startswith("Senate Commerce\nFebruary 11, 2025\n2025-0366s")
    assert "Amendment to SB 84-FN" in text
    assert "This act shall take effect July 1, 2026." in text
    assert NOTICE not in text and "New Bill Status Search" not in text
    assert "\r" not in text


def test_notice_only_page_is_no_text_not_the_notice():
    assert _extract("nh_amend_notice_only.html") == ""


def test_the_upstream_reader_did_store_only_the_notice():
    # why the ticket exists: the old reader on the same page gave the 149-character notice
    old = extract_from_p_tags_html((TESTDATA / "nh_amend_notice_and_body.html").read_bytes(), META)
    assert len(old) == 149 and NOTICE in old


def test_ordinary_text_page_reads_exactly_as_before():
    data = (TESTDATA / "nh_ht_page.html").read_bytes()
    assert _extract("nh_ht_page.html") == extract_from_p_tags_html(data, META)
    assert "SB 289-FN - AS INTRODUCED" in _extract("nh_ht_page.html")


def test_pdf_reader_is_unchanged():
    assert CONVERSION_FUNCTIONS["nh"]["application/pdf"] is extract_sometimes_numbered_pdf
