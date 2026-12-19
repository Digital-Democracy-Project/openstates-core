"""OPEN-1729: West Virginia's HTML reader drops the page's `<style>`/`<script>` elements, so the stored text no longer
opens with the generated style rules (".cs709C557D{text-align:center;...}", one per line).

The fixtures in fixtures/open1729_wv are four real wvlegislature.gov pages fetched 2026-12-15 (HB 5398 introduced and
committee substitute, SB 296 introduced, HCR 31 introduced). On the Mac replica 4,012 of the 4,543 stored 2026 texts carry
the rules; the other 531 are error rows with empty text and never reach the reader's output.
"""

import pathlib
import re

import pytest
from lxml import html

from openstates import fulltext
from openstates.ddp_states import wv
from openstates.fulltext.common import extractor_for_element_by_xpath
from openstates.fulltext.utils import clean

FIXTURES = pathlib.Path(__file__).parent / "fixtures" / "open1729_wv"
PAGES = ["hb5398_intr.htm", "hb5398_sub1.htm", "sb296_intr.htm", "hcr31_intr.htm"]
META = {"url": "", "media_type": "text/html", "title": "", "jurisdiction_id": ""}
KW = dict(is_bill=True, prior_media_type="text/html", cur_media_type="text/html")

_OLD_READER = extractor_for_element_by_xpath('.//*[@class="textcontainer"]')  # the reader before OPEN-1729
_CSS_RULE = re.compile(r"\.cs[0-9A-Fa-f]+\{[^{}]*\}")


def _squash(text):
    """The text without any whitespace (OPEN-1765: only whitespace may differ from the old reader text)."""
    return re.sub(r"\s", "", text)


def _page(name):
    return (FIXTURES / name).read_bytes()


def _read(data):
    return wv.readers()["text/html"](data, META)


@pytest.mark.parametrize("name", PAGES)
def test_new_text_is_the_old_text_without_the_style_elements_text(name):
    old = _OLD_READER(_page(name), META)
    new = _read(_page(name))
    # the style element's own text, taken straight from the page (not from the reader under test)
    styles = html.fromstring(_page(name)).xpath('.//*[@class="textcontainer"]//style')
    assert len(styles) == 1
    wrapper = clean(styles[0].text_content())
    assert _CSS_RULE.search(old) and old.count(wrapper) == 1
    # only the style block differs, and (OPEN-1765) a newline where block tags met with no space: the text without its
    # whitespace is the old text without the style block's
    assert _squash(new) == _squash(old.replace(wrapper, "", 1))
    assert not _CSS_RULE.search(new) and "font-family" not in new and "text-indent" not in new
    # the text after the block is the bill: its first non-blank line is a heading, not a rule
    assert not new.lstrip().startswith(".")


def test_old_text_opened_with_the_rules_and_new_text_does_not():
    old = _OLD_READER(_page("hb5398_intr.htm"), META)
    assert old.lstrip().startswith(".cs709C557D{text-align:center")
    assert _read(_page("hb5398_intr.htm")).lstrip().startswith("WEST virginia legislature")


def test_style_and_script_anywhere_in_the_container_are_dropped_and_the_text_around_them_kept():
    page = (
        b'<html><head><style>.cs1{a:b}</style></head><body><div class="textcontainer">\n'
        b"<style type='text/css'>\n\t.cs2{x:y}\n</style>\n"
        b'<p>Be it enacted<script>var q = {a: 1};</script> by the\nLegislature</p><style>.cs3{c:d}</style>tail\n'
        b"</div></body></html>"
    )
    # OPEN-1765: "tail" follows the closing </p> with no space, so it now starts its own line
    assert _read(page) == "\n\nBe it enacted by the\nLegislature\ntail\n"
    assert _OLD_READER(page, META) != _read(page) and ".cs2{" in _OLD_READER(page, META)


def test_a_page_with_no_style_gives_the_same_text_as_before():
    page = b'<html><head><meta charset="utf-8"></head><body><div class="menu">chrome</div><div class="textcontainer"><p>Be\xc2\xa0it enacted</p>\n<p>Sec. 1</p></div></body></html>'
    assert _read(page) == _OLD_READER(page, META) == "Be it enacted\nSec. 1"


@pytest.mark.parametrize("page", [b"<html><body><p>x</p></body></html>", b'<div class="textcontainer">a</div><div class="textcontainer">b</div>'])
def test_not_exactly_one_text_container_still_fails_loudly(page):
    with pytest.raises(AssertionError):
        _read(page)


@pytest.mark.parametrize("name", PAGES)
def test_comparison_cleaner_is_idempotent_on_the_new_text_and_changes_only_whitespace(name):
    old = _OLD_READER(_page(name), META)
    new = _read(_page(name))
    once = wv.clean_text(new, new, **KW)[1]
    assert wv.clean_text(once, once, **KW)[1] == once
    # nothing for the cleaner to drop in the new text: its output is the text itself
    assert once == new
    # on the old text the cleaner dropped the rules and kept the style block's own blank lines: the new text's cleaned
    # form is that with those whitespace-only lines gone and nothing else
    cleaned_old = wv.clean_text(old, old, **KW)[1]
    assert _squash(cleaned_old) == _squash(new)


def test_cleaner_is_unchanged_on_old_text_and_still_drops_the_rules():
    old = _OLD_READER(_page("sb296_intr.htm"), META)
    cleaned = wv.clean_text(old, old, **KW)[1]
    assert not _CSS_RULE.search(cleaned) and "West Virginia Legislature" in cleaned


def test_pdf_and_word_copies_still_not_downloaded_and_html_reader_is_west_virginias_own():
    assert wv.readers()["application/pdf"] is fulltext.DoNotDownload
    assert fulltext.CONVERSION_FUNCTIONS["wv"]["text/html"] is wv._read_text_container
