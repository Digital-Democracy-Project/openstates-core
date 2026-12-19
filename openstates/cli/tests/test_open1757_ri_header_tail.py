"""OPEN-1757: the page header's tail ("-- H 8588") is not stored as the first line of a Rhode Island PDF text.

Rhode Island's PDFs are numbered, so the numbered reader took the year of the header "2026 -- H 8588" for a margin number
and stored what follows it. The page fixtures are real first pages from the local archive (HB 7255, HB 7429, SB 2073
Substitute A as amended, 2026); the shapes are the ones on the Mac replica (3,383 documents, 2026-12-19).
"""
import os

import pytest

from openstates.cli import text_extract
from openstates.ddp_states._stored_text import clean_stored_text
from openstates.fulltext import CONVERSION_FUNCTIONS

PDF = "application/pdf"
DATA = os.path.join(
    os.path.dirname(__file__), "..", "..", "fulltext", "tests", "testdata"
)
META = {
    "url": "http://example.test/H.pdf",
    "media_type": PDF,
    "title": "",
    "jurisdiction_id": "ocd-jurisdiction/country:us/state:ri/government",
}


def _read(name):
    with open(os.path.join(DATA, name), "rb") as f:
        data = f.read()
    reader = CONVERSION_FUNCTIONS["ri"][PDF]
    old, _ = text_extract._read_text(reader, data, META)
    new, _ = text_extract._extract_text(reader, data, META)
    return old, new


@pytest.mark.parametrize(
    "name,tail",
    [
        ("ri_h7255_p1.pdf", "-- H 7255"),
        ("ri_h7429_p1.pdf", "-- H 7429"),
        ("ri_sb2073_sub_a_as_amended_p1.pdf", "-- S 2073 SUBSTITUTE A AS AMENDED"),
    ],
)
def test_a_real_first_page_stores_no_header_tail_line(name, tail):
    old, new = _read(name)
    assert old.split("\n")[0] == tail  # what was stored before
    assert (
        new == old[len(tail) + 1 :]
    )  # exactly that one line is gone, every other line is as read
    assert "-- " not in new.split("\n")[0]


@pytest.mark.parametrize(
    "line",
    [
        "-- H 8588",
        "-- S 2001",
        "-- H 7007 AS AMENDED",
        "-- H 7008 SUBSTITUTE A",
        "-- S 2073 SUBSTITUTE A AS AMENDED",
        "-- S 2999 SUBSTITUTE B AS AMENDED",
        "  -- H 8588  ",
    ],
)
def test_every_header_tail_shape_is_removed(line):
    assert (
        clean_stored_text("%s\nSECTION 1. Text.\n" % line, "ri", PDF)
        == "SECTION 1. Text.\n"
    )


@pytest.mark.parametrize(
    "line",
    [
        "-- the sponsor of this bill said",
        "-- H",
        "-- H 8588 is amended",
        "--",
        "-- X 8588",  # not a chamber letter
        "-- H 8588 SUBSTITUTE",
        "-- h 8588",
        "-- H 8588 AS AMENDED AND MORE",
        "-- H 123456",
        "2026 -- H 8588",  # the page's own header (with its year) is not the tail the reader leaves
        "AN ACT RELATING TO PUBLIC UTILITIES -- WATER SUPPLY",
    ],
)
def test_a_line_that_only_looks_like_a_header_tail_is_kept(line):
    text = "%s\nSECTION 1. Text.\n" % line
    assert clean_stored_text(text, "ri", PDF) == text


def test_a_text_with_a_real_first_line_starting_with_dashes_is_kept_whole():
    text = "-- the sponsor asked that\nSECTION 1. Text.\n"
    assert clean_stored_text(text, "ri", PDF) == text


def test_other_media_types_and_states_are_untouched():
    text = "-- H 8588\nSECTION 1. Text.\n"
    assert clean_stored_text(text, "ri", "text/html") == text
    assert clean_stored_text(text, "va", PDF) == text


def test_the_second_pass_changes_nothing():
    once = clean_stored_text("-- S 2001 SUBSTITUTE A\nbody\n", "ri", PDF)
    assert clean_stored_text(once, "ri", PDF) == once
