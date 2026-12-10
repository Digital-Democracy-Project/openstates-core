"""OPEN-1532: Iowa PDFs are read without their struck-out words, by Alabama's strike-line reader
(`fulltext/al.py`) around Iowa's own extractor (`ddp_states/ia.py`).

Iowa prints removed law in the ordinary text with a thin drawn rule through the characters (all 85,896 rules that
removed text on the 6,639 archived PDFs sit at 0.50 of the line height), and pdftotext keeps the struck words beside
the new ones. Fixtures are real published papers:

* `ia_sf2467_introduced_p2.pdf`: page 2 of SF 2467 as introduced: "four hundred fifty" is struck, "nine hundred
  thousand dollars" is the new amount.
* `ia_hf992_enrolled_with_governors_action.pdf`: an enrolled paper where "fifty cents" is struck. Its print (pdftotext's
  whole text) re-orders the margin line numbers once the struck words are gone, which the compare script reports as a
  "gain" although no character is added (checked below); the stored text is read after the margin numbers and gains
  nothing.
* `ia_sf162_enrolled_with_governors_action.pdf`, `ia_hf2329_signed_enrolled.pdf`: nothing struck / the signed-paper
  path, which must read as before.
"""

import inspect
from collections import Counter
from pathlib import Path

import pytest

from openstates.fulltext import CONVERSION_FUNCTIONS
from openstates.fulltext.al import without_struck_text
from openstates.fulltext.utils import pdfdata_to_text

TESTDATA = Path(__file__).parent / "testdata"
META = {"jurisdiction_id": "ocd-jurisdiction/country:us/state:ia/government"}
READ = CONVERSION_FUNCTIONS["ia"]["application/pdf"]
OLD = inspect.unwrap(READ)  # Iowa's own extractor, without the strike reader


def _read(name: str) -> bytes:
    return (TESTDATA / name).read_bytes()


def _lines(text: str) -> list:
    return [" ".join(line.split()) for line in text.split("\n")]


def _only_removes(old: str, new: str) -> bool:
    rest = iter("".join(old.split()))
    return all(ch in rest for ch in "".join(new.split()))


def test_the_struck_amount_is_gone_and_the_new_amount_stays():
    data = _read("ia_sf2467_introduced_p2.pdf")
    old, new = _lines(OLD(data, META)), _lines(READ(data, META))
    assert "attorney general shall be reimbursed up to four hundred fifty" in old  # the defect
    assert "attorney general shall be reimbursed up to" in new
    assert "nine hundred thousand dollars annually from the fund for" in new
    assert not any("four hundred fifty" in line for line in new)
    assert "from $450,000 to $900,000." in new  # the explanation, not struck, stays


def test_struck_words_go_in_an_enrolled_paper_too():
    data = _read("ia_hf992_enrolled_with_governors_action.pdf")
    assert "section. A fee not to exceed fifty cents one dollar shall" in _lines(OLD(data, META))
    new = _lines(READ(data, META))
    assert "section. A fee not to exceed" in new
    assert not any("fifty cents" in line for line in new)
    assert "one dollar shall" in new


def test_only_characters_are_removed_from_the_stored_text():
    for name in ("ia_sf2467_introduced_p2.pdf", "ia_hf992_enrolled_with_governors_action.pdf"):
        data = _read(name)
        old, new = OLD(data, META), READ(data, META)
        assert len("".join(new.split())) < len("".join(old.split()))
        assert _only_removes(old, new)


def test_a_reordered_print_is_not_a_gained_character():
    # The five "Enrolled with Governor's Action" papers the compare script flags: with the struck lines gone
    # pdftotext places the margin line numbers in another order, so the strict subsequence test fails, but the
    # characters are the same set (no character is added) and the stored text gains nothing.
    data = _read("ia_hf992_enrolled_with_governors_action.pdf")
    old, new = pdfdata_to_text(data), pdfdata_to_text(without_struck_text(data))
    assert not _only_removes(old, new)  # the artifact: order changes
    assert not (Counter("".join(new.split())) - Counter("".join(old.split())))  # nothing gained


def test_a_paper_with_nothing_struck_is_read_exactly_as_before():
    data = _read("ia_sf162_enrolled_with_governors_action.pdf")
    assert without_struck_text(data) is data
    assert READ(data, META) == OLD(data, META)


def test_iowas_own_extractor_is_still_underneath():
    assert OLD.__name__ == "extract_ia_pdf"


def test_a_file_pymupdf_cannot_open_is_an_extraction_error():
    # As for Alabama: no quiet fallback that would bring the struck words back.
    with pytest.raises(Exception):
        READ(b"%PDF-1.7\n" + b"\x00" * 64, META)
