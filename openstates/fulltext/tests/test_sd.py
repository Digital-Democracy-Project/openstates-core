"""OPEN-988: South Dakota's bill text (PDF), read without its struck-out words or page furniture.

The fixtures are real PDFs from mylrc.sdlegislature.gov (fetched 2026-11-29), whole documents:

* SB 4 (2026) introduced: struck and underlined words throughout one section ("within two weeks twenty-one days").
* SB 7 (2026) amendment 7A "for the introduced bill": a struck run at the head of a section, and a whole section
  ("Section 2 ... be REPEALED") whose text is struck.
* SB 5 (2026) enrolled: no margin numbers, no strikes; a header and footer on every page, the "SB5 ENROLLED" footer
  and the enrollment certificate at the end.
* HCR 6001 (2026) enrolled: a resolution; its header ends with the resolution number, not a page count.
* HB 1003 (2023) introduced and enrolled: the 98th session's header, and a bill that repeals two sections whole.
"""

import re
from pathlib import Path

from openstates.fulltext import CONVERSION_FUNCTIONS, DoNotDownload
from openstates.fulltext.common import extract_sometimes_numbered_pdf
from openstates.fulltext.sd import _FURNITURE, _without_furniture, handle_south_dakota_pdf

TESTDATA = Path(__file__).parent / "testdata"
META = {"jurisdiction_id": "ocd-jurisdiction/country:us/state:sd/government"}


def _read(name: str) -> str:
    return handle_south_dakota_pdf((TESTDATA / f"{name}.pdf").read_bytes(), META)


def _plain(name: str) -> str:
    return extract_sometimes_numbered_pdf((TESTDATA / f"{name}.pdf").read_bytes(), META)


def _flat(text: str) -> str:
    return " ".join(text.split())


def test_the_pdf_has_the_new_reader_and_the_viewer_page_is_not_downloaded():
    assert CONVERSION_FUNCTIONS["sd"]["application/pdf"] is handle_south_dakota_pdf
    # the legislature's viewer page is a script-driven shell with no bill text; upstream's "fullContent" reader would
    # raise on every first version
    assert CONVERSION_FUNCTIONS["sd"]["text/html"] is DoNotDownload
    # gate C (every media type present has an entry) needs these two and nothing more
    assert set(CONVERSION_FUNCTIONS["sd"]) == {"application/pdf", "text/html"}


def test_struck_words_are_gone_and_the_inserted_words_stay():
    old = _flat(_plain("sd_sb4_introduced"))
    new = _flat(_read("sd_sb4_introduced"))
    # the fixture really does carry the struck words (else this test proves nothing)
    assert "within two weeks twenty-one days" in old
    assert "shall forfeit forfeits all rights" in old
    assert "two weeks" not in new
    assert "twenty-one days after the termination of the tenancy" in new
    assert "shall forfeit" not in new
    assert "forfeits all rights to withhold any portion" in new
    assert "shall subject" not in new and "subjects the lessor" in new


def test_a_struck_run_and_a_wholly_struck_section():
    old = _flat(_plain("sd_sb7_amendment_7a_introduced_bill"))
    new = _flat(_read("sd_sb7_amendment_7a_introduced_bill"))
    assert "For the privilege of severing precious metals in this state, there There" in old
    assert "four dollars per ounce" in old and "daily London Final" in old
    assert "For the privilege" not in new
    assert "four dollars per ounce" not in new
    assert "daily London Final" not in new  # the whole of the repealed section's text
    assert "There is imposed on each person severing gold" in new
    assert "a severance tax of one percent of the market value of gold" in new
    assert "Section 2. That § 10-39-68 be REPEALED." in new  # the heading stays


def test_a_repealed_bill_of_an_older_session():
    new = _flat(_read("sd_hb1003_2023_introduced"))
    assert "A prison or jail population cost estimate shall be electronically attached" in _flat(
        _plain("sd_hb1003_2023_introduced")
    )
    assert "electronically attached" not in new
    assert "Section 1. That § 2-9-33 be REPEALED:" in new
    assert "Section 3. Whereas, this Act is necessary" in new


def test_page_furniture_is_gone_and_the_whole_text_stays():
    plain = _plain("sd_sb5_enrolled")
    new = _read("sd_sb5_enrolled")
    # the old reader kept them: the first page's header, the running footer of the three pages after it, the
    # "SB5 ENROLLED" footer of pages 2 to 4 and the title line
    assert plain.count("101st Legislative Session") == 1
    assert len(re.findall(r"^\s*26\.38\.11\s+\d\s+5\s*$", plain, re.M)) == 3
    assert plain.count("SB5 ENROLLED") == 3
    assert sum(1 for line in plain.split("\n") if _FURNITURE.fullmatch(line)) == 8
    assert "Legislative Session" not in new
    assert "26.38.11" not in new
    assert "SB5 ENROLLED" not in new
    assert not re.search(r"^26\.38\.11", new, re.M)
    assert "South Dakota Legislature" not in new
    # nothing but furniture is lost: an enrolled bill has no strike, so the text is the old text less those lines
    assert new == "\n".join(line for line in plain.split("\n") if not _FURNITURE.fullmatch(line))
    flat = _flat(new)
    assert "The explanation may not exceed two hundred words in length." in flat  # the top of page 2
    assert "Council." in flat and "Chapter No." in flat  # the end of the text, the certificate included
    assert len(new.split("\n")) > 100


def test_the_furniture_of_a_resolution_and_of_the_98th_session():
    assert "HCR6001" in _plain("sd_hcr6001_enrolled")
    resolution = _read("sd_hcr6001_enrolled")
    assert "Legislative Session" not in resolution and "HCR6001" not in resolution
    assert "WHEREAS, the state of South Dakota recognizes the critical role" in _flat(resolution)
    old_session = _read("sd_hb1003_2023_enrolled")
    assert "98th Legislative Session" in _plain("sd_hb1003_2023_enrolled")
    assert "Legislative Session" not in old_session
    assert "Section 3. Whereas, this Act is necessary" in _flat(old_session)


def test_margin_numbers_of_a_printed_bill_are_dropped():
    new = _read("sd_sb4_introduced")
    assert not re.search(r"^\s*\d+\s+\S", new, re.M)
    assert "South Dakota Legislature" not in new  # the title line "2026 South Dakota Legislature"
    assert _flat(new).startswith("An Act to revise procedures for returning and withholding security deposits")


def test_only_whole_furniture_lines_go():
    text = "\n".join(
        [
            "26.38.11                              101st Legislative Session                                 5",
            "7A                                      101st Legislative Session                                7",
            "26.214.21                                  3                          HCR6001",
            "26.38.11                                       2                                                5",
            "SB5 ENROLLED",
            "2026 South Dakota Legislature",
            "Underscores indicate new language.",
            "indicate deleted language.",
            "the 101st Legislative Session of the legislature adopted rules",  # body text that names the session
            "Section 5 6",  # body text of three words
            "section 3 amends 12 of the code",
            "SB5 ENROLLED version of the act",
        ]
    )
    assert _without_furniture(text).split("\n") == text.split("\n")[8:]
