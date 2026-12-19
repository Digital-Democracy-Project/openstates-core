"""OPEN-1765: West Virginia's and Minnesota's HTML readers no longer glue words together where block-level tags meet.

lxml's `text_content()` joins text nodes with no separator, so "legislature" / "2026 regular session" in neighbouring
paragraphs read "legislature2026 regular session" (WV HB 4604) and "performed." / "(b)" read "performed.(b)" (MN SF 2298).
The helper adds one newline only where a block boundary has no whitespace on either side; everything else is unchanged."""

import re

import pytest
from lxml import html

from openstates.fulltext.mn import handle_minnesota_html
from openstates.fulltext.utils import text_content_with_block_breaks
from openstates.ddp_states import wv

META = {"url": "", "media_type": "text/html", "title": "", "jurisdiction_id": ""}


def _text(fragment):
    return text_content_with_block_breaks(html.fromstring(fragment))


def test_adjacent_paragraphs_are_not_glued():
    text = _text("<div><p><span>WEST virginia legislature</span></p><p><span>2026 regular session</span></p></div>")
    assert "legislature\n2026 regular session" in text


def test_a_boundary_that_already_has_whitespace_is_left_exactly_as_it_is():
    fragment = "<div><p>one</p>\r\n\t<p>two</p> <p>three</p></div>"
    assert _text(fragment) == html.fromstring(fragment).text_content()


def test_inline_markup_inside_a_sentence_is_not_split():
    fragment = "<div><p>81-<b>4</b>-502, as <i>enacted</i> by</p></div>"
    assert _text(fragment) == html.fromstring(fragment).text_content()


def test_br_and_list_items_and_table_cells_break_glued_text():
    assert _text("<div>one<br>two</div>") == "one\ntwo"
    assert _text("<ul><li>a</li><li>b</li></ul>") == "a\nb"
    assert _text("<table><tr><td>x</td><td>y</td></tr></table>") == "x\ny"


@pytest.mark.parametrize(
    "fragment",
    [
        "<div><p><span>a</span></p><p><span>b c</span></p><p>d.</p><p>(e)</p></div>",
        "<div>x<p>y</p>z<br>w<h2>v</h2>u</div>",
        "<div><p>one</p>\r\n<p>two</p><p>3</p></div>",
    ],
)
def test_nothing_is_lost_or_added_but_whitespace(fragment):
    new = _text(fragment)
    old = html.fromstring(fragment).text_content()
    assert re.sub(r"\s", "", new) == re.sub(r"\s", "", old)


def test_west_virginia_reader_separates_the_run_together_header():
    page = (
        b"<html><body><div class='textcontainer'><p><span>WEST virginia legislature</span></p>"
        b"<p><span>2026 regular session</span></p><p><span>Committee Substitute</span></p>"
        b"<p><span>for</span></p><p><span>House Bill 4604</span></p><p><span>By Delegates Burkhammer</span></p>"
        b"</div></body></html>"
    )
    text = wv.readers()["text/html"](page, META)
    assert "legislature2026" not in text and "4604By" not in text
    assert text.split() == "WEST virginia legislature 2026 regular session Committee Substitute for House Bill 4604 By Delegates Burkhammer".split()


def test_minnesota_document_div_and_resolution_layout_are_separated():
    bill = b"<html><body><div id='document'><p>performed.</p><p>(b) The commissioner</p></div></body></html>"
    assert "performed.(b)" not in handle_minnesota_html(bill, META)
    resolution = (
        b"<html><body><div class='xtend'><p><var>1.1</var>A Senate resolution</p><p><var>1.2</var>relating to x.</p>"
        b"</div></body></html>"
    )
    text = handle_minnesota_html(resolution, META)
    assert text.split() == ["A", "Senate", "resolution", "relating", "to", "x."]
    assert "1.1" not in text and "resolutionrelating" not in text


def test_real_west_virginia_page_opens_with_exact_lines():
    # exact expected text (newlines included) for the first lines of a real page: HB 5398 introduced
    import pathlib

    fixture = pathlib.Path(__file__).parents[2] / "cli" / "tests" / "fixtures" / "open1729_wv" / "hb5398_intr.htm"
    text = wv.readers()["text/html"](fixture.read_bytes(), META)
    assert text.lstrip().startswith(
        "WEST virginia legislature\n  FISCAL NOTE\n 2026 regular session\nIntroduced\nHouse Bill 5398\n"
        "By Delegates Anderson, Zatezalo, Fehrenbacher, Jeffries, Eldridge, and Riley\n"
        "[Introduced February 10, 2026; referred to the Committee on Energy and Public Works then Finance]\n"
        "A BILL to amend and reenact §11-13A-3a of the Code of West Virginia"
    )


def test_minnesota_zero_or_several_matching_containers_still_fail_loudly():
    two = b"<html><body><div id='document'>a</div><div id='document'>b</div></body></html>"
    with pytest.raises(AssertionError):
        handle_minnesota_html(two, META)
    with pytest.raises(ValueError):
        handle_minnesota_html(b"<html><body><p>nothing</p></body></html>", META)
    two_xtend = b"<html><body><div class='xtend'>a</div><div class='xtend'>b</div></body></html>"
    with pytest.raises(ValueError):
        handle_minnesota_html(two_xtend, META)


def test_minnesota_screen_reader_markers_are_not_glued_to_neighbouring_words():
    # real shape from SF 2298: `<span class="sr-only">new text begin </span>` right against a word
    bill = (
        b"<html><body><div id='document'><p>the area<span class='sr-only'>deleted text begin </span><del>x</del>"
        b"<span class='sr-only'>deleted text end </span>a<span class='sr-only'>new text begin </span>"
        b"<ins>new</ins><span class='sr-only'>new text end </span>city</p></div></body></html>"
    )
    text = handle_minnesota_html(bill, META)
    assert "areadeleted" not in text and "anew" not in text
    assert text.split() == "the area deleted text begin x deleted text end a new text begin new new text end city".split()
    # and the same markers already separated by the page's own whitespace are left exactly as before
    spaced = b"<html><body><div id='document'><p>a <span class='sr-only'>new text begin </span>b</p></div></body></html>"
    assert handle_minnesota_html(spaced, META) == "a new text begin b"
