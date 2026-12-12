"""OPEN-1645: Michigan's `text/html` reader reads a PDF saved under that label and a Senate resolution page, and
never reads a site page as bill text.

The fixtures are real, whole files from the production archive (saved 2025 and 2026):

* SB 508 (2025-2026), Substitute (S-3): the bytes are a PDF, stored under the label `text/html` (source link
  `.../GetObject?objectName=....pdf`). Stored with no text before.
* Senate Resolution No. 13, Enrolled: a PDF-to-HTML export (`s1`/`s2` styles), no `WordSection1`. No text before.
* Senate Resolution No. 34, Enrolled: an InDesign export (`Normal`/`Offeredby` styles, a drop cap in its own `<span>`).
  No text before.
* The Committee Bill Records page (committeeID=1980): the site's own page the scraper saved as the text of 68
  "Substitute" rows. It has a `<nav>`; it must not be read as a bill's text.
* SB 906 (2025-2026), Senate Introduced Bill: a Word export (`WordSection1`), the layout every row that already
  read has. Its text is the stored row's (md5 below).
"""

import hashlib
from pathlib import Path

import pytest

from openstates.fulltext import CONVERSION_FUNCTIONS
from openstates.fulltext.mi import handle_michigan_html

TESTDATA = Path(__file__).parent / "testdata"
META = {"jurisdiction_id": "ocd-jurisdiction/country:us/state:mi/government"}


def _read(name: str) -> str:
    return handle_michigan_html((TESTDATA / name).read_bytes(), META)


def test_pdf_saved_under_the_html_label_is_read_as_a_pdf():
    raw = (TESTDATA / "mi_substitute_pdf_under_html_label_2026.html").read_bytes()
    assert raw.startswith(b"%PDF-")
    text = handle_michigan_html(raw, META)
    assert text.startswith("Sec. 1. As used in this act:")
    assert '"Federal immigration officer" means an officer, employee,' in text


def test_pdf_to_html_resolution_page_is_read_one_line_per_paragraph():
    lines = _read("mi_sr13_enrolled_pdf_export_2025.html").split("\n")
    assert lines[:3] == ["MICHIGAN SENATE", "Senate Resolution No. 13", "Offered by Senators Bayer, Geiss and McMorrow"]
    assert any(line.startswith("WHEREAS, Michigan") for line in lines)
    assert all("font-family" not in line for line in lines)  # the page's style block is not text


def test_indesign_resolution_page_keeps_its_drop_cap_word_whole():
    text = _read("mi_sr34_enrolled_indesign_2025.html")
    assert "WHEREAS, For millennia" in text
    assert "\nW\n" not in text


def test_paragraph_whitespace_is_collapsed_and_blank_paragraphs_dropped():
    page = b"<html><body><p>A  RESOLUTION\n   TO   RECOGNIZE</p><p> </p><p><span>W</span><span>HEREAS,</span> x</p></body></html>"
    assert handle_michigan_html(page, META) == "A RESOLUTION TO RECOGNIZE\nWHEREAS, x"


def test_site_page_is_not_read_as_bill_text():
    with pytest.raises(ValueError):
        _read("mi_committee_bill_records_page_2026.html")


def test_word_export_reads_exactly_as_before():
    text = _read("mi_sb906_introduced_word_export_2025.html")
    assert len(text) == 329
    assert hashlib.md5(text.encode()).hexdigest() == "9f8355331fe885320371c1c9523cdf3d"  # the stored row's text


def test_page_with_no_paragraphs_raises_the_error_it_always_did():
    with pytest.raises(AssertionError, match=r'0 matches for \.//\*\[@class="WordSection1"\]'):
        handle_michigan_html(b"<html><body><div>nothing</div></body></html>", META)


def test_page_with_only_blank_paragraphs_is_still_an_error():
    with pytest.raises(AssertionError):
        handle_michigan_html(b"<html><body><p> </p><p>\n</p></body></html>", META)


def test_michigan_uses_this_reader_for_html_and_keeps_the_pdf_reader():
    from openstates.fulltext.common import extract_sometimes_numbered_pdf

    assert CONVERSION_FUNCTIONS["mi"]["text/html"] is handle_michigan_html
    assert CONVERSION_FUNCTIONS["mi"]["application/pdf"] is extract_sometimes_numbered_pdf
