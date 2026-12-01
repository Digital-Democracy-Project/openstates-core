"""OPEN-1171: New Jersey lists an HTML and a PDF copy of every version; only the HTML is read.

Probe gate C failed because application/pdf had no CONVERSION_FUNCTIONS['nj'] entry.
"""
from openstates import ddp_states, fulltext
from openstates.ddp_states import nj


def test_nj_pdf_copy_is_not_downloaded():
    assert (
        fulltext.CONVERSION_FUNCTIONS["nj"]["application/pdf"] is fulltext.DoNotDownload
    )


def test_nj_html_is_still_read():
    reader = fulltext.CONVERSION_FUNCTIONS["nj"]["text/html"]
    assert reader is not fulltext.DoNotDownload
    assert callable(reader)
    assert set(fulltext.CONVERSION_FUNCTIONS["nj"]) == {"text/html", "application/pdf"}


def test_nj_html_reader_still_reads_the_word_section_as_upstream_did():
    html = b'<html><body><p>header</p><div class="WordSection3"><p>BE IT ENACTED</p></div></body></html>'
    text = fulltext.CONVERSION_FUNCTIONS["nj"]["text/html"](html, {})
    assert "BE IT ENACTED" in text
    assert "header" not in text


def test_the_choice_comes_from_new_jerseys_state_file():
    assert ddp_states.state_values("readers")["nj"] is nj.readers
    assert set(nj.readers()) == {"text/html", "application/pdf"}
