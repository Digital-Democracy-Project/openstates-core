"""OPEN-975: Kansas's `text/html` reader (openstates/ddp_states/ks.py).

The fixtures are whole pages from kslegislature.gov's own viewer (2026-11-29, 2025-26 biennium):

* SB 1 As Introduced: numbered lines (`leg-doc-wrap`), a header block, nothing struck.
* SB 1 As Amended by Senate Committee: the same with struck words (`<s>`) beside added ones (`<em><b>`).
* SB 2 Enrolled: the plain-paragraph layout (`odt-generic-wrap`), with a struck sentence.
* SCR 1602 Enrolled: numbered lines where the header block holds the resolution's title.
* HB 2050's House committee report: plain paragraphs, a few lines.
"""

import re
from pathlib import Path

import pytest

from openstates.fulltext import CONVERSION_FUNCTIONS, DoNotDownload, get_extract_func
from openstates.fulltext.common import extract_sometimes_numbered_pdf

TESTDATA = Path(__file__).parent / "testdata"
META = {"jurisdiction_id": "ocd-jurisdiction/country:us/state:ks/government", "media_type": "text/html"}
# What the page holds besides the bill: navigation, scripts, the PDF link, the search box, the footer.
CHROME = ("Download PDF", "Find in document", "Live Floor Activity", "Legislative Hotline", "Ad Astra", "function(")


def _read(name: str) -> bytes:
    return (TESTDATA / name).read_bytes()


def _page(body: str) -> bytes:
    return (
        "<html><head><meta charset=\"utf-8\"></head><body><nav>Live Floor Activity</nav><main><div class=\"document-html-body\">"
        f"{body}</div></main><footer>Ad Astra</footer></body></html>"
    ).encode()


def _extract(data: bytes) -> str:
    return get_extract_func(META)(data, META)


def _line(number: int, content: str) -> str:
    return (
        f'<div class="leg-line"><span class="leg-linenum">{number}</span>'
        f'<span class="leg-linecontent">{content}</span></div>'
    )


def test_reader_is_registered_for_html_and_the_pdf_reader_is_untouched():
    assert CONVERSION_FUNCTIONS["ks"]["text/html"] is not DoNotDownload
    assert get_extract_func(META).__name__ == "extract_ks_html"
    assert CONVERSION_FUNCTIONS["ks"]["application/pdf"] is extract_sometimes_numbered_pdf


def test_numbered_bill_has_no_margin_numbers_and_no_page_chrome():
    text = _extract(_read("ks_sb1_introduced.html"))
    lines = text.split("\n")
    # the header block, then the printed lines (the blank line 4 is dropped)
    assert lines[:8] == [
        "Session of 2025",
        "SENATE BILL No. 1",
        "By Senator Titus",
        "1-3",
        "AN ACT exempting the state of Kansas from daylight saving time;",
        "providing for moving to permanent daylight saving time upon an act of",
        "Congress requiring such move.",
        "Be it enacted by the Legislature of the State of Kansas:",
    ]
    assert lines[8] == "Section 1. (a) Commencing after 2 o'clock antemeridian on the first"
    assert lines[-2:] == [
        "Sec. 5. This act shall take effect and be in force from and after its",
        "publication in the statute book.",
    ]
    # 54 printed lines, one of them blank, plus the 4 header lines
    assert len(lines) == 54 - 1 + 4
    for word in CHROME:
        assert word not in text
    # the numbers 1..18 on the page's margin never reach the text: each line starts with its own words
    assert not any(re.match(r"\d+\s", line) for line in lines)
    assert "move. 4 5 Be it" not in text


def test_a_line_that_really_starts_with_a_number_keeps_it():
    text = _extract(_page(_line(1, "provisions of the act") + _line(2, "15 U.S.C. § 260a(a) applies") + _line(3, "to all.")))
    assert text == "provisions of the act\n15 U.S.C. § 260a(a) applies\nto all."


def test_struck_words_are_gone_and_the_added_words_stay():
    text = _extract(_read("ks_sb1_amended_senate_committee.html"))
    assert "Sunday of November following the effective date of this act, the" in text.split("\n")
    assert "Sec. 3. (a) The secretary of state shall monitor the enactment of any" in text.split("\n")
    assert "of November of 2025" not in text
    assert "Sec. 2. 3." not in text  # the struck "2." beside the added "3."
    assert "As Amended by Senate Committee" in text.split("\n")[0]


def test_struck_words_inside_other_markup_and_spacing_around_them():
    text = _extract(_page(_line(1, "a felony<s> which <em>x</em></s><em> that</em> prescribes ") + _line(2, "a sentence.")))
    assert text == "a felony that prescribes\na sentence."


def test_plain_paragraph_layout_is_read_in_full():
    text = _extract(_read("ks_sb2_enrolled.html"))
    lines = text.split("\n")
    assert lines[0] == "senate bill No. 2"
    assert lines[1].startswith("An Act concerning elections; relating to question submitted elections")
    assert lines[-1] == "_________________________ Governor."
    assert len(text) > 3500
    # the struck sentence of the introduced bill is not in the enrolled text
    assert "shall also be published on the website of the county election office of any county where" not in text
    for word in CHROME:
        assert word not in text


def test_header_block_that_holds_the_document_is_kept():
    # an enrolled resolution: the title is in the header block, the body in the printed lines
    text = _extract(_read("ks_scr1602_enrolled.html"))
    lines = text.split("\n")
    assert lines[0] == "SENATE CONCURRENT RESOLUTION No. 1602"
    assert lines[1].startswith("A Concurrent Resolution encouraging the Governor to")
    assert any("Be it further resolved: That the Secretary of State shall send" in line for line in lines)
    assert lines[-1].endswith("Chief Clerk of the House.")


def test_header_only_document_is_not_cut_short():
    # a conference report's text is all in header lines (real ones are 15,000 characters of them)
    header = "".join(f'<div class="leg-doc-header-line">paragraph {i} of the report</div>' for i in range(30))
    text = _extract(_page(f'<div class="leg-doc-wrap"><div class="leg-doc-header">{header}</div>{_line(1, "last line")}</div>'))
    assert text.split("\n")[0] == "paragraph 0 of the report"
    assert text.split("\n")[29] == "paragraph 29 of the report"
    assert text.split("\n")[-1] == "last line"


def test_short_committee_report():
    text = _extract(_read("ks_hb2050_house_committee_report.html"))
    assert text.split("\n") == [
        "REPORTS OF STANDING COMMITTEES",
        "MR. SPEAKER:",
        'The Committee on Insurance recommends HB 2050 be amended on page 3, in line 39, by striking "and" and inserting '
        '"until such time that either the company or the agent terminates such appointment. Companies"; '
        "and the bill be passed as amended.",
        "_____________________________Chairperson",
    ]


def test_a_page_in_another_layout_fails_loudly():
    with pytest.raises(AssertionError):
        _extract(b"<html><body><main><div>no viewer body here</div></main></body></html>")
    with pytest.raises(AssertionError):
        _extract(_page("<span>neither lines nor paragraphs</span>"))
