"""OPEN-1246: Oklahoma PDFs are read without their struck-out words, by Alabama's strike-line reader
(`fulltext/al.py`) around Oklahoma's own extractor (`ddp_states/ok.py`).

Oklahoma prints removed law in the ordinary text, with a thin drawn rule through it (measured on SB 439
introduced: rules 1 to 2 points high, through the middle of the characters), and new law underlined and in
capitals/lower case as amended. pdftotext keeps the struck words beside the new ones ("the official agency of the
State of Oklahoma this state"). Fixtures are the real files already in `testdata` (see test_ok.py):

* `ok_sb439_introduced.pdf`: pages 4 to 6 carry struck words ("State of Oklahoma" before "this state").
* `ok_hb3588_engrossed_p1_p3.pdf`: no struck words; it must read exactly as before.
"""

import inspect
from pathlib import Path

import pytest

from openstates.ddp_states import ok
from openstates.fulltext import CONVERSION_FUNCTIONS
from openstates.fulltext.al import without_struck_text

TESTDATA = Path(__file__).parent / "testdata"
META = {"jurisdiction_id": "ocd-jurisdiction/country:us/state:ok/government"}
READ = CONVERSION_FUNCTIONS["ok"]["application/pdf"]


def _read(name: str) -> bytes:
    return (TESTDATA / name).read_bytes()


def _lines(text: str) -> list:
    return [" ".join(line.split()) for line in text.split("\n")]


def test_the_struck_state_of_oklahoma_is_gone_and_the_new_words_stay():
    data = _read("ok_sb439_introduced.pdf")
    old = _lines(ok.extract_ok_pdf(data, META))
    new = _lines(READ(data, META))
    assert "the official agency of the State of Oklahoma this state for all" in old  # the defect
    assert "the official agency of this state for all" in new
    assert "available to this state under federal laws;" in new
    assert "Section 1-1503. A. Except as provided by subsection C of" in new  # "The" struck, "Except" kept
    assert "using x-rays or other sources of radiation or fluoroscopes" in new
    assert not any("State of Oklahoma this state" in line for line in new)


def test_only_characters_are_removed():
    data = _read("ok_sb439_introduced.pdf")
    old = "".join(ok.extract_ok_pdf(data, META).split())
    new = "".join(READ(data, META).split())
    assert len(new) < len(old)
    rest = iter(old)
    assert all(ch in rest for ch in new)  # the new text is the old with characters taken out


def test_a_paper_with_nothing_struck_is_read_exactly_as_before():
    data = _read("ok_hb3588_engrossed_p1_p3.pdf")
    assert without_struck_text(data) is data
    assert READ(data, META) == ok.extract_ok_pdf(data, META)


def test_oklahomas_own_extractor_is_still_underneath():
    assert inspect.unwrap(READ) is ok.extract_ok_pdf


def test_a_file_pymupdf_cannot_open_is_an_extraction_error():
    # As for Alabama: no quiet fallback that would bring the struck words back.
    with pytest.raises(Exception):
        READ(b"%PDF-1.7\n" + b"\x00" * 64, META)
