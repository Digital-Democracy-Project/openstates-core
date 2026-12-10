"""OPEN-1495: Florida's `text/html` reader (openstates/ddp_states/fl.py, `readers()`).

Fixtures are whole pages from flsenate.gov (read 2026-12-10, GET, saved read-only):

* `fl_lcb44_pre_layout.html`: a 2027 claim bill (LCB 44) in the old layout, the text in one `<pre>` block.
* `fl_sb46_span_layout.html`, `fl_sb80_span_layout.html`: SB 46 and SB 80 (2027, Filed) in the layout the site serves from
  SB 46 on: no `<pre>`, every printed line drawn as absolutely placed `awspan` spans (Aspose.Words), one `awpage` per page.
"""

import re
from pathlib import Path

import pytest

from openstates.fulltext import get_extract_func
from openstates.fulltext.common import extract_pre_tag_html

TESTDATA = Path(__file__).parent / "testdata"
META = {
    "jurisdiction_id": "ocd-jurisdiction/country:us/state:fl/government",
    "media_type": "text/html",
    "url": "",
    "title": "",
}


def _read(name: str) -> bytes:
    return (TESTDATA / name).read_bytes()


def _extract(data: bytes) -> str:
    return get_extract_func(META)(data, META)


def _words(text: str) -> list:
    return text.split()


def test_old_layout_reads_exactly_as_upstream_did():
    data = _read("fl_lcb44_pre_layout.html")
    assert _extract(data) == extract_pre_tag_html(data, META)
    assert "Orange County Sheriff" in _extract(data)


@pytest.mark.parametrize("name,first_line", [
    ("fl_sb46_span_layout.html", "A bill to be entitled"),
    ("fl_sb80_span_layout.html", "A bill to be entitled"),
])
def test_span_layout_reads_the_bill_text(name, first_line):
    text = _extract(_read(name))
    lines = text.split("\n")
    assert lines[0] == first_line
    assert lines[1].startswith("An act relating to")
    assert "Be It Enacted by the Legislature of the State of Florida:" in text
    assert "effective date" in text


def test_span_layout_leaves_headers_footers_and_line_numbers_out():
    text = _extract(_read("fl_sb46_span_layout.html"))
    for furniture in ("Florida Senate", "Page 1 of", "CODING", "35-00025-27", "202746"):
        assert furniture not in text
    # no line still starts with its margin number
    assert not [line for line in text.split("\n") if re.match(r"\s*\d+\s", line)]
    assert not [line for line in text.split("\n") if line != line.rstrip()]


def test_span_layout_gives_one_line_per_numbered_margin_line():
    for name in ("fl_sb46_span_layout.html", "fl_sb80_span_layout.html"):
        data = _read(name).decode("utf-8-sig")
        margin = re.findall(r'<span class="awspan awtext\d+" style="[^"]*left:-[\d.]+pt[^"]*">(\d+)</span>', data)
        assert margin
        assert len(_extract(data.encode()).split("\n")) == len(margin)


def test_span_layout_keeps_the_text_in_reading_order():
    # SB 80: the lines of Section 7 come last; the title block comes first; amendatory text sits between
    text = _extract(_read("fl_sb80_span_layout.html"))
    assert text.index("An act relating to recovery of damages") < text.index("Section 1.") < text.index("Section 7.")
    assert text.rstrip().endswith("This act shall take effect July 1, 2027.")


def test_a_page_with_neither_layout_raises():
    page = b"<html><body><div><p>Bill text is not available.</p></div></body></html>"
    with pytest.raises(AssertionError, match="0 matches"):
        _extract(page)


def test_a_span_page_with_no_numbered_lines_raises():
    page = (
        b'<html><body><div class="awdiv awpage"><span class="awspan awtext002" style="left:0pt; top:0pt;">'
        b"Florida Senate</span></div></body></html>"
    )
    with pytest.raises(ValueError, match="no numbered lines"):
        _extract(page)


def test_two_pages_do_not_merge_lines_at_the_same_height():
    def page(number, words):
        return (
            '<div class="awdiv awpage"><div class="awdiv" style="left:72pt; top:100pt;">'
            f'<span class="awspan awtext002" style="left:-25.2pt; top:5pt;">{number}</span>'
            f'<span class="awspan awtext002" style="left:0pt; top:5pt;">{words}</span></div></div>'
        )

    text = _extract(("<html><body>" + page(1, "first page ") + page(1, "second page ") + "</body></html>").encode())
    assert text == "first page\nsecond page"


def test_pdf_reader_is_unchanged():
    from openstates.fulltext.common import extract_line_numbered_pdf

    assert get_extract_func({**META, "media_type": "application/pdf"}) is extract_line_numbered_pdf


def test_spans_are_read_left_to_right_whatever_their_order_in_the_page():
    page = (
        '<html><body><div class="awdiv awpage"><div class="awdiv" style="left:72pt; top:100pt;">'
        '<span class="awspan awtext002" style="left:100pt; top:5pt;">world</span>'
        '<span class="awspan awtext002" style="left:0pt; top:5pt;">hello </span>'
        '<span class="awspan awtext002" style="left:-25.2pt; top:5pt;">1</span>'
        "</div></div></body></html>"
    )
    assert _extract(page.encode()) == "hello world"


def test_a_pre_block_wins_when_a_page_has_both():
    page = (
        b"<html><body><pre>  1  from the pre block</pre>"
        b'<div class="awdiv awpage"><span class="awspan awtext002" style="left:0pt; top:0pt;">2 from spans</span></div>'
        b"</body></html>"
    )
    assert _extract(page) == "from the pre block"
