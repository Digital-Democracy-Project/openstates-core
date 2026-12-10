"""OPEN-993: Ohio's `text/html` reader (openstates/ddp_states/oh.py).

The fixtures are real pages from the legislature's own API (search-prod.lis.state.oh.us, 2026-11-29, 136th General
Assembly), saved unchanged unless said:

* HCR 1 As Enrolled: a resolution, italic signature lines, no change markers.
* HJR 1 As Introduced: new matter underlined, nothing struck.
* SJR 1 As Introduced: a constitutional amendment, struck and underlined words side by side.
* HB 10 As Reported by the House Agriculture Committee: a struck word at the start of a section.
* excerpts (the page's own head, a few of its paragraphs and the table, nothing rewritten): SB 2's schedule pasted from
  a spreadsheet (framed with column numbers and row letters) and HB 96's ballot wording (a real two-column table).
"""

from pathlib import Path

import pytest

from openstates.fulltext import CONVERSION_FUNCTIONS, DoNotDownload, get_extract_func

TESTDATA = Path(__file__).parent / "testdata"
META = {"jurisdiction_id": "ocd-jurisdiction/country:us/state:oh/government", "media_type": "text/html"}


def _read(name: str) -> bytes:
    return (TESTDATA / name).read_bytes()


def _page(body: str) -> bytes:
    return f'<!DOCTYPE html><html><head><meta http-equiv="content-type" content="text/html; charset=utf-8"/><title>x</title><style>p {{ margin: 0 }}</style></head><body lang="en-US">{body}</body></html>'.encode()


def _extract(data: bytes) -> str:
    return get_extract_func(META)(data, META)


def _table(rows: list) -> str:
    return (
        "<table>"
        + "".join("<tr>" + "".join(f"<td><p>{c}</p></td>" for c in row) + "</tr>" for row in rows)
        + "</table>"
    )


def test_html_is_read_and_the_pdf_is_not_downloaded():
    assert CONVERSION_FUNCTIONS["oh"]["text/html"] is not DoNotDownload
    assert get_extract_func(META).__name__ == "extract_oh_html"
    # OPEN-999: the PDF loses most of a current bill, so the web page is the only text source
    assert CONVERSION_FUNCTIONS["oh"]["application/pdf"] is DoNotDownload
    assert get_extract_func({**META, "media_type": "application/pdf"}) is DoNotDownload
    # gate C (every media type present has an entry) needs these two and nothing more
    assert set(CONVERSION_FUNCTIONS["oh"]) == {"application/pdf", "text/html"}
    # the saved real page is still read in full
    assert "Relative to a committee to wait upon the Governor" in _extract(_read("oh_hcr1_enrolled.html"))


def test_resolution_is_read_whole_one_line_per_paragraph():
    lines = _extract(_read("oh_hcr1_enrolled.html")).split("\n")
    assert lines[:5] == [
        "(136th General Assembly)",
        "(House Concurrent Resolution Number 1)",
        "A concurrent resolution",
        "Relative to a committee to wait upon the Governor to let him know the 136th General Assembly is in session.",
        "Be it resolved by the House of Representatives of the State of Ohio (the Senate concurring):",
    ]
    assert lines[-1] == "Adopted _____________________, 20____"
    assert len(lines) == 9
    assert "{" not in "".join(lines) and "margin" not in "".join(lines)  # the page's stylesheet is not text


def test_underlined_new_words_stay():
    lines = _extract(_read("oh_hjr1_introduced.html")).split("\n")
    # the whole new section is underlined on the page; it is the resolution's text
    assert lines[9] == "ARTICLE I"
    assert (
        lines[10]
        == "Section. 23. (A) The right to hunt, fish, and harvest wildlife is a valued part of Ohio's heritage and shall be forever preserved for the public good."
    )
    assert lines[-1].startswith("If adopted by a majority of the electors voting on this proposal")
    assert len(lines) == 18


def test_struck_words_are_dropped_and_the_new_words_read_in_place():
    lines = _extract(_read("oh_sjr1_introduced.html")).split("\n")
    # (D) Senate districts shall be numbered [from] consecutively beginning with the number one [through thirty-three] and ...
    assert (
        "(D) Senate districts shall be numbered consecutively beginning with the number one and as provided in Section 5 of this article."
        in lines
    )
    line = next(ln for ln in lines if ln.startswith("(2) Seventeen senators"))
    assert "1969" not in line and "1971" not in line
    assert (
        "commence on the first day of January, 2031, and shall be four years. Thirty-four senators' terms shall commence"
        in line
    )
    # "...for each of the [ninety-nine] house of representatives [districts] and [the thirty-three] senate districts."
    assert "each of the house of representatives and senate districts. The commission shall draft" in "\n".join(lines)


def test_a_section_heading_whose_first_word_is_struck():
    text = _extract(_read("oh_hb10_reported_house.html"))
    assert (
        "Sec. 3715.60. In addition to the specifications established in section 3715.602 of the Revised Code, food is misbranded"
        in text
    )
    assert "Sec. 3715.60. Food" not in text
    # the version label and the bill header are kept, as the PDF reader keeps them
    assert text.startswith(
        "As Reported by the House Agriculture Committee\n136th General Assembly\nRegular Session H. B. No. 10\n2025-2026\n"
    )
    assert len(text.split("\n")) == 189


def test_spreadsheet_frame_of_a_table_is_left_out_and_the_data_stays():
    lines = _extract(_read("oh_sb2_schedule_excerpt.html")).split("\n")
    i = lines.index("By end of year Renewable energy resources Solar energy resources")
    assert lines[i + 1 : i + 4] == ["2009 0.25% 0.004%", "2010 0.50% 0.010%", "2011 1% 0.030%"]
    assert lines[i + 18] == "2026 8.5% 0%"
    assert lines[i + 19].startswith("(3) The qualifying renewable energy resources")
    assert not any(ln in ("1", "2", "3", "A", "B", "C") or ln.startswith(("A ", "B By")) for ln in lines)


def test_a_real_two_column_table_keeps_every_cell():
    lines = _extract(_read("oh_hb96_ballot_excerpt.html")).split("\n")
    assert "FOR THE INCOME TAX AND BOND ISSUE" in lines
    assert any(ln.startswith("AGAINST THE INCOME TAX AND BOND ISSUE") for ln in lines)


def test_frame_is_taken_only_when_row_and_column_are_both_the_frame():
    # a first row 1, 2 without the letters down the side is a real table: nothing is dropped
    row_only = _table([["", "1", "2"], ["x", "10", "20"], ["y", "30", "40"]])
    assert _extract(_page(row_only)).split("\n") == ["1 2", "x 10 20", "y 30 40"]
    col_only = _table([["Name", "Rate"], ["A", "5%"], ["B", "6%"]])
    assert _extract(_page(col_only)).split("\n") == ["Name Rate", "A 5%", "B 6%"]
    framed = _table([["", "1", "2"], ["A", "10", "20"], ["B", "30", "40"]])
    assert _extract(_page(framed)).split("\n") == ["10 20", "30 40"]


def test_a_line_that_really_starts_with_a_number_keeps_it():
    text = _extract(_page("<p>15 U.S.C. 260a applies.</p><p>(1) Struck <strike>words </strike>go.</p>"))
    assert text == "15 U.S.C. 260a applies.\n(1) Struck go."


def test_struck_words_in_a_table_cell_are_dropped_too():
    page = _page(_table([["", "1", "2"], ["A", "<strike>$25,000</strike> $26,050", "$346.16"]]))
    assert _extract(page) == "$26,050 $346.16"


def test_empty_paragraphs_and_non_breaking_spaces_are_cleaned():
    text = _extract(
        _page("<p>One\xa0two</p><p>\xa0</p><p><br/></p><p><strike>all struck</strike></p><p>Three\n   four</p>")
    )
    assert text == "One two\nThree four"


# OPEN-1298: three page shapes that came out empty. The snippets are written by hand from the structure of the saved pages
# (the 13 "As Enrolled" pages of simple resolutions, 8 resolution pages with "136<sup>th</sup>", HB 96 As Reported by the
# House Finance Committee), not copied from them.
def test_a_superscript_is_formatting_and_its_letters_stay():
    text = _extract(
        _page('<p align="center"><font size="2">(136<sup><font>th</font></sup> General Assembly)</font></p><p>Text</p>')
    )
    assert text == "(136th General Assembly)\nText"


def test_the_empty_page_header_container_is_skipped():
    header = '<div title="header"><p lang="zxx"><br/>\n\n\t</p></div>'
    text = _extract(_page(header + "<p>(136th General Assembly)</p><p>A resolution</p>"))
    assert text == "(136th General Assembly)\nA resolution"


def test_a_page_header_with_words_in_it_raises():
    with pytest.raises(AssertionError, match="page header"):
        _extract(_page('<div title="header"><p>Running title</p></div><p>Text</p>'))


def test_a_div_that_is_not_the_empty_page_header_is_still_not_read():
    with pytest.raises(AssertionError):
        _extract(_page('<p>Text</p><div title="footer"><p>x</p></div>'))
    with pytest.raises(AssertionError):  # a div inside the header holds more than the header
        _extract(_page('<div title="header"><div><p></p></div></div><p>Text</p>'))


def test_html_comments_are_left_out_wherever_they_sit():
    text = _extract(
        _page(
            "<!-- drafter note at the top --><p>Kept <!-- note inside a paragraph -->words "
            "<!-- another -->here</p><!-- between paragraphs --><p>Second</p>"
        )
    )
    assert text == "Kept words here\nSecond"


def test_text_after_a_comment_between_paragraphs_still_raises():
    with pytest.raises(AssertionError):
        _extract(_page("<p>Text</p><!-- note -->stray text<p>More</p>"))


@pytest.mark.parametrize(
    "page",
    [
        b"<html><head></head></html>",  # no body
        _page("<p>text</p><div>a div where the bill should be</div>"),  # an element that is not a paragraph or a table
        _page("<p>text</p>stray text between paragraphs"),
        _page("stray text<p>text</p>"),
        _page("<p><strike>everything struck</strike></p>"),  # nothing left
        _page("<table></table>"),
        _page("<p>kept <s>struck another way</s> words</p>"),  # a change marker this was not measured on
        _page("<p>kept <del>struck another way</del> words</p>"),
        _page("<p>text <ins>new</ins></p>"),
        _page("<table><caption>Schedule</caption><tr><td>a</td></tr></table>"),
        _page("<table><thead><tr><td>a</td></tr></thead></table>"),
        _page("<table><tr><th>a</th></tr></table>"),
        _page('<p>a <a href="https://example.com">link</a></p>'),
        _page(""),
    ],
)
def test_a_layout_this_does_not_read_raises(page):
    with pytest.raises(AssertionError):
        _extract(page)
