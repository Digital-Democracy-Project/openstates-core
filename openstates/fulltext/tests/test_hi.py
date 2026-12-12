"""OPEN-1647: Hawaii's text reader reads the Word section that holds the text, not only Section2.

The fixtures are real, whole pages from the production archive (saved 2026):

* SB 2454 (2026), Senate floor amendment SFA2: a Word export with only `WordSection1`. Stored with no text before.
* SB 3 (2026), Senate Draft 1: `WordSection1` to `WordSection4` where `WordSection2` is empty and the bill is in
  sections 3 and 4. Stored with no text before.
* SB 2500 (2026), Introduced: a Governor's Package page that says only the PDF version is available. No text exists,
  so it stays empty.
* SB 2830 (2026), Senate Draft 2: a page with the usual `WordSection2`; its text is the stored row's (md5 below).
"""

import hashlib
from pathlib import Path

import pytest

from openstates.fulltext import CONVERSION_FUNCTIONS, DoNotDownload
from openstates.fulltext.hi import handle_hawaii_html

TESTDATA = Path(__file__).parent / "testdata"
META = {"jurisdiction_id": "ocd-jurisdiction/country:us/state:hi/government"}


def _read(name: str) -> str:
    return handle_hawaii_html((TESTDATA / name).read_bytes(), META)


def test_floor_amendment_with_only_wordsection1_is_read():
    text = _read("hi_sb2454_floor_amendment_2026.html")
    assert "Senate Bill No. 2454" in text
    assert 'SECTION' in text and "This Act shall take effect on March 22, 2075." in text


def test_text_in_later_sections_is_read_when_wordsection2_is_blank():
    text = _read("hi_sb3_sd1_2026.html")
    assert "A BILL FOR AN ACT" in text and "RELATING TO WATER." in text
    assert "SECTION 1.  The" in text
    assert len(text) > 20000


def test_usual_page_reads_exactly_as_before():
    text = _read("hi_sb2830_sd2_2026.html")
    assert len(text) == 2101
    assert hashlib.md5(text.encode()).hexdigest() == "1382f4e653ce229062cd87a7ff6632a6"  # the stored row's text


def test_pdf_only_placeholder_stays_empty():
    assert _read("hi_sb2500_pdf_only_2026.html").strip() == ""


def test_two_usual_sections_is_still_an_error():
    page = b'<html><body><div class="WordSection2">a</div><div class="Section2">b</div></body></html>'
    with pytest.raises(AssertionError):
        handle_hawaii_html(page, META)


def test_hawaii_uses_this_reader_and_still_skips_the_pdf():
    assert CONVERSION_FUNCTIONS["hi"]["text/html"] is handle_hawaii_html
    assert CONVERSION_FUNCTIONS["hi"]["application/pdf"] is DoNotDownload
