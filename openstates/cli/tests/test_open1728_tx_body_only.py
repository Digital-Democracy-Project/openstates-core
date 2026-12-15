"""OPEN-1728: Texas's HTML reader reads the page's <body> only, so the page's own title and CSS are not in the stored text.

OPEN-1128 had chosen `//html`, which put the <head> (the "90(R) SB 93 - Introduced version - Bill Text" title and the
page's CSS) in front of all 3,090 stored Texas texts (Mac replica, 2026-12-15). The fixtures in fixtures/open1728_tx
are three real capitol.texas.gov pages fetched 2026-12-15 (SB 93 90R Introduced: the usual page; SB 4 892 Senate
committee report: Word-style CSS under the title "SB4-CPTEXT"; HB 4 892 Senate committee report: the title with the
Word CSS right after it) and one small hand-built page for the shape whose CSS sits in the body (HB 1478 90R's stored
text opens with a Word-HTML comment CSS; the live page has since been replaced, so its HTML could not be refetched).
"""

import pathlib
import re

import pytest

from openstates import fulltext
from openstates.ddp_states import tx
from openstates.fulltext.common import extractor_for_element_by_xpath

FIXTURES = pathlib.Path(__file__).parent / "fixtures" / "open1728_tx"
REAL_PAGES = ["SB00093I.HTM", "SB00004S.HTM", "HB00004S.HTM"]
META = {"url": "", "media_type": "text/html", "title": "", "jurisdiction_id": ""}

_OLD_READER = extractor_for_element_by_xpath("//html")  # OPEN-1128's reader, kept here only to compare with
_TITLE = re.compile(r"\d+\(\w+\) \S+ \d+ - [^\n{}*]*? version(?: - Bill Text)?|SB4-CPTEXT")
_CSS = re.compile(r"[\w.#*:, >-]{0,40}\{[^{}]*\}")


def _page(name):
    return (FIXTURES / name).read_bytes()


def _read(name):
    return tx.readers()["text/html"](_page(name), META)


def _wrapper_only(prefix):
    """True when `prefix` is nothing but whitespace, the title and CSS rules."""
    return re.sub(r"\s+", "", _CSS.sub("", _TITLE.sub("", prefix))) == ""


@pytest.mark.parametrize("name", REAL_PAGES)
def test_new_text_is_the_old_text_without_its_leading_wrapper(name):
    old = _OLD_READER(_page(name), META)
    new = _read(name)
    # the old text also kept the whitespace after </body> (and before it, the whitespace between </head> and <body>)
    assert old.rstrip().endswith(new.rstrip()) and len(old) > len(new)
    assert _wrapper_only(old[: len(old.rstrip()) - len(new.rstrip())]), old
    assert old[len(old.rstrip()) :].strip() == "" and new[len(new.rstrip()) :].strip() == ""
    for junk in ("Bill Text", "font-family", "margin:0", "CPTEXT", "{", "}"):
        assert junk not in new


def test_body_is_kept_byte_for_byte_line_breaks_included():
    new = _read("SB00093I.HTM")
    # the first lines of the body as the page prints them: the filing code and the author block, indentation and blank
    # lines untouched (OPEN-1355's cleaner, not this reader, is what normalises them for comparisons)
    assert re.search(r"\n +90R2483 KRM-F\n +\n", new)
    assert "By: Zaffirini" in new
    # every line of the body the old reader produced is still there, in order: nothing in it was cut or joined
    old = _OLD_READER(_page("SB00093I.HTM"), META)
    assert old.rstrip().endswith(new.rstrip())


def test_style_and_script_inside_the_body_are_dropped_and_the_text_around_them_kept():
    new = _read("word_style_in_body.html")
    assert "Font Definitions" not in new and "font-family" not in new and "var x" not in new
    # the old reader kept the CSS and script text here; everything else is identical, down to the line breaks
    old = _OLD_READER(_page("word_style_in_body.html"), META)
    assert "Font Definitions" in old
    assert new == "\n\n\nThis version is not currently available, but is coming\nsoon.  In the meantime, please see the PDF\nfor the content of this bill.\n"


def test_title_in_the_body_is_dropped_too():
    new = tx.readers()["text/html"](b"<html><body><title>T</title>\n<p>H.B. No. 1</p></body></html>", META)
    assert new == "\nH.B. No. 1"


KW = dict(is_bill=True, prior_media_type="text/html", cur_media_type="text/html")


@pytest.mark.parametrize("name", ["SB00004S.HTM", "HB00004S.HTM"])
def test_comparison_cleaning_gives_the_same_text_on_old_and_new_reads(name):
    old = _OLD_READER(_page(name), META)
    new = _read(name)
    # OPEN-1355's cleaner already drops the wrapper of these: its output is the same whichever reader produced the text
    assert tx.clean_text(old, old, **KW)[1] == tx.clean_text(new, new, **KW)[1]


def test_comparison_cleaning_on_the_90r_page_leaves_the_wrapper_the_cleaner_never_could_drop_in_the_old_text():
    # OPEN-1355's title pattern needs a numeric session ("89(2)"), so the cleaner stops at a 90(R) title
    # and its style line, the filing code and "By:" line behind them stay too. Not changed here (the cleaner is out of
    # scope); the new read has none of the four, so on this page the cleaned new text is the cleaned old text minus
    # exactly those four lines.
    old = _OLD_READER(_page("SB00093I.HTM"), META)
    new = _read("SB00093I.HTM")
    cleaned_old = tx.clean_text(old, old, **KW)[1].split("\n")
    assert cleaned_old[0] == "90(R) SB 93 - Introduced version - Bill Text" and cleaned_old[1].startswith("td {")
    assert cleaned_old[2] == "90R2483 KRM-F" and cleaned_old[3] == "By: Zaffirini"
    assert "\n".join(cleaned_old[4:]) == tx.clean_text(new, new, **KW)[1]


@pytest.mark.parametrize("name", REAL_PAGES)
def test_cleaner_is_idempotent_on_clean_text(name):
    new = _read(name)
    once = tx.clean_text(new, new, is_bill=True, prior_media_type=None, cur_media_type="text/html")[1]
    twice = tx.clean_text(once, once, is_bill=True, prior_media_type=None, cur_media_type="text/html")[1]
    assert once == twice


def test_a_page_without_one_body_still_fails_loudly():
    with pytest.raises(AssertionError):
        tx.readers()["text/html"](b"<html></html>", META)


def test_pdf_copy_still_not_downloaded_and_html_reader_is_texas_own():
    assert tx.readers()["application/pdf"] is fulltext.DoNotDownload
    assert fulltext.CONVERSION_FUNCTIONS["tx"]["text/html"] is tx._read_body
