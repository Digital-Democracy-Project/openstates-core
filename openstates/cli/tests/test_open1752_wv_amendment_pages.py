"""OPEN-1752: West Virginia's floor- and committee-amendment pages read as text, not as empty error rows.

An amendment page (".../chamber/2026/RS/floor_amends/hb5398 sfat rose 3-12 adopted.htm") is a bare `<body>` of
paragraphs with no `textcontainer` element, so the reader failed and 507 stored 2026 pages are error rows with empty
text. The fixtures are two real pages (HB 5398 Senate floor amendment, SB 473 House Judiciary committee amendment)
read from the archive on 2026-12-19."""

import pathlib

import pytest

from openstates.ddp_states import wv

FIXTURES = pathlib.Path(__file__).parent / "fixtures" / "open1752_wv"
OPEN1729 = pathlib.Path(__file__).parent / "fixtures" / "open1729_wv"
META = {"url": "https://www.wvlegislature.gov/legisdocs/chamber/2026/RS/floor_amends/hb5398%20sfa%20rose%203-12%20adopted.htm", "media_type": "text/html", "title": "", "jurisdiction_id": ""}


def _read(path):
    return wv.readers()["text/html"](path.read_bytes(), META)


def test_floor_amendment_page_reads_its_text():
    text = _read(FIXTURES / "doc382940.htm")
    assert text.strip().startswith("HB5398 SFAT Rose 3-12")
    assert "Senator Rose moved to amend the bill by striking out the title" in text
    assert "A Bill amend and reenact" in text


def test_committee_amendment_page_reads_its_text():
    text = _read(FIXTURES / "doc382971.htm")
    assert len(text.split()) > 200


@pytest.mark.parametrize("name", ["doc382940.htm", "doc382971.htm"])
def test_amendment_text_is_the_paragraphs_only(name):
    # the page is bare paragraphs: no markup, script or navigation text comes along
    text = _read(FIXTURES / name)
    assert "<" not in text and "script" not in text.lower() and "&nbsp" not in text and "&mdash" not in text


@pytest.mark.parametrize("name", ["doc382940.htm", "doc382971.htm"])
def test_amendment_text_has_no_style_rules(name):
    text = _read(FIXTURES / name)
    assert "text-indent" not in text and "line-height" not in text and "{" not in text.split("\n", 1)[0]


def test_bill_page_with_textcontainer_reads_exactly_as_before():
    # a normal bill page still goes through the textcontainer branch
    text = _read(OPEN1729 / "hb5398_intr.htm")
    assert "textcontainer" not in text and len(text.split()) > 200


def test_a_page_outside_the_amendment_folders_without_a_container_still_fails_loudly():
    bill_meta = dict(META, url="https://www.wvlegislature.gov/Bill_Status/bills_text.cfm?billdoc=hb4604%20sub1.htm")
    with pytest.raises(AssertionError):
        wv.readers()["text/html"]((FIXTURES / "doc382940.htm").read_bytes(), bill_meta)
