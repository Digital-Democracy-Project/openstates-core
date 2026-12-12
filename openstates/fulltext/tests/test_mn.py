"""OPEN-1646: Minnesota's text reader reads a Senate resolution page as well as a bill page.

The fixtures are real, whole pages from the production archive (saved 2025):

* S.R. No. 31 (2025-2026), Introduction: a Senate resolution. No `<div id="document">`; the text is in `<div
  class="xtend">` with its line numbers in `<var>` tags. Before the fix it was stored with no text.
* S.C. No. 3 (2025-2026), Introduction: a Senate concurrent resolution, the same layout.
* H.C. No. 1 (2025-2026), Introduction: a House concurrent resolution in the `<div id="document">` layout every
  Minnesota page that already read uses; its text length (375) is the stored row's.
"""

import hashlib
from pathlib import Path

import pytest

from openstates.fulltext import CONVERSION_FUNCTIONS
from openstates.fulltext.mn import handle_minnesota_html

TESTDATA = Path(__file__).parent / "testdata"
META = {"jurisdiction_id": "ocd-jurisdiction/country:us/state:mn/government"}


def _read(name: str) -> str:
    return handle_minnesota_html((TESTDATA / name).read_bytes(), META)


def test_senate_resolution_text_is_read_without_line_numbers():
    text = _read("mn_sr31_introduction_2025.html")
    assert "A Senate resolution" in text
    assert "congratulating Hunter Wenderski for earning the rank of Eagle Scout." in text
    assert "WHEREAS, the Eagle Scout rank is the highest rank earned" in text
    assert "1.1A Senate" not in text and "1.1" not in text.split("\n")[1]
    assert len(text.strip()) > 1500


def test_senate_concurrent_resolution_is_read():
    text = _read("mn_sc3_senate_concurrent_2025.html")
    assert "A Senate concurrent resolution" in text
    assert "6:00 p.m. on March 18, 2025" in text


def test_document_div_page_reads_as_before():
    text = _read("mn_hc1_introduction_2025.html")
    assert len(text) == 375  # the stored row's text: nothing in a document-div page changed
    assert hashlib.md5(text.encode()).hexdigest() == "caacd22f1d7d972fbfdbd9094bff9c14"  # the stored row's text
    assert text.strip().startswith("A House concurrent resolution relating to the regent nomination")


def test_page_with_neither_layout_is_still_an_error():
    with pytest.raises(ValueError):
        handle_minnesota_html(b"<html><body><div>nothing</div></body></html>", META)


def test_minnesota_uses_this_reader():
    assert CONVERSION_FUNCTIONS["mn"]["text/html"] is handle_minnesota_html
