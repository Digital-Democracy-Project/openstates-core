"""OPEN-977: South Carolina's bill text (HTML), read without its struck-out words or page chrome,
and the Word (.docx) copy not read.

The fixtures are real, whole pages from scstatehouse.gov (fetched 2026-11-29):

* S 100 (2023-2024), the current ("Filed") page: a page the site made with the older `sc_strike`
  class, and the page's chrome (status block, table of actions, version dates, "last updated").
* H 3500 (2023-2024), the 04/04/2023 "Amended" version: the newer `scstrike` / `scinsert` classes.
* H.CR 3003 (2025-2026), the current page: a bill under `<div class="document">`, nothing struck.
* H 5000 (2025-2026), the March 4, 2026 committee report: the cover sheet and the body in two
  separate divs, `WordSection1` and `WordSection2`, nothing struck.

OPEN-1497 adds three more real pages (fetched 2026-12-10) for the act-page layout the site switches to
once a bill is enacted (no divs at all, everything a `<p>` under `<body>`):

* H 4709 (2025-2026), signed: Ratified June 29, Approved June 30, 2026.
* S 136 (2025-2026), vetoed and the veto overridden by both houses.
* H 3969 (2025-2026), the page as archived 2025-05-08, between ratification and the governor's action
  (a "TEMPORARY VERSION" note instead of the marker line, and signature lines under the act); the
  bill was later vetoed and the veto overridden. Taken from the archive, not fetched.
* S 346 (2025-2026), not enacted: the same session's current page still in the divs layout.
"""

import re
from pathlib import Path

import pytest

from openstates.fulltext import CONVERSION_FUNCTIONS, DOCX_MIMETYPE, DoNotDownload
from openstates.fulltext.common import extract_from_p_tags_html
from openstates.fulltext.sc import handle_south_carolina_html

TESTDATA = Path(__file__).parent / "testdata"
META = {"jurisdiction_id": "ocd-jurisdiction/country:us/state:sc/government"}
FIXTURES = (
    "sc_s100_current_2023.html",
    "sc_h3500_amended_2023.html",
    "sc_hcr3003_current_2025.html",
    "sc_h5000_committee_report_2026.html",
)
CHROME = (
    "STATUS INFORMATION",
    "HISTORY OF LEGISLATIVE ACTIONS",
    "VERSIONS OF THIS BILL",
    "This web page was last updated",
    "Download This Bill",
)


def _read(name: str) -> bytes:
    return (TESTDATA / name).read_bytes()


def _page(body: str) -> bytes:
    return f'<html><body><p>chrome</p><div class="document">{body}</div></body></html>'.encode()


def _flat(text: str) -> str:
    return " ".join(text.split())


def test_html_has_the_new_reader_and_the_word_copy_is_not_downloaded():
    assert CONVERSION_FUNCTIONS["sc"]["text/html"] is handle_south_carolina_html
    assert CONVERSION_FUNCTIONS["sc"][DOCX_MIMETYPE] is DoNotDownload
    # no other media type was added: gate C (every media type present has an entry) needs these two
    assert set(CONVERSION_FUNCTIONS["sc"]) == {"text/html", DOCX_MIMETYPE}


def test_struck_words_are_gone_and_the_inserted_words_stay():
    text = _flat(handle_south_carolina_html(_read("sc_h3500_amended_2023.html"), META))
    assert "register of deeds may not record any deed" in text
    assert "subsection (A)(1); provided, however," in text
    assert "(B) A clerk of court" in text
    # the old reader printed the struck words beside the inserted ones
    old = _flat(extract_from_p_tags_html(_read("sc_h3500_amended_2023.html"), META))
    assert "register of deeds shall may not record" in old
    assert "violation hereof of this section" in old
    assert "violation of this section" in text


def test_the_older_strike_class_is_removed_too():
    data = _read("sc_s100_current_2023.html")
    assert "claim does not exceed one hundred dollars" in _flat(
        extract_from_p_tags_html(data, META)
    )
    text = _flat(handle_south_carolina_html(data, META))
    assert "one hundred dollars" not in text
    assert "claim does not exceed" in text


@pytest.mark.parametrize("name", FIXTURES)
def test_the_pages_chrome_is_not_read(name):
    data = _read(name)
    old = extract_from_p_tags_html(data, META)
    new = handle_south_carolina_html(data, META)
    assert any(c in old for c in CHROME)  # the old reader did read it
    assert not any(c in new for c in CHROME)


@pytest.mark.parametrize("name", FIXTURES)
def test_the_bill_text_is_kept(name):
    new = _flat(handle_south_carolina_html(_read(name), META))
    assert "General Assembly" in new or "Be it " in new
    assert re.search(r"(A|a) (bill|concurrent RESOLUTION|CONCURRENT RESOLUTION)", new, re.I)
    assert len(new) > 500


def test_a_bill_split_over_two_word_sections_is_read_whole():
    new = _flat(handle_south_carolina_html(_read("sc_h5000_committee_report_2026.html"), META))
    assert "Committee Report" in new  # WordSection1: the cover sheet
    assert "A concurrent RESOLUTION" in new  # WordSection2: the body


def test_a_page_with_nothing_struck_reads_as_the_old_reader_minus_chrome():
    data = _read("sc_hcr3003_current_2025.html")
    old = _flat(extract_from_p_tags_html(data, META))
    new = _flat(handle_south_carolina_html(data, META))
    assert new in old
    assert "Whereas, Officer Matthew Logan Hare was born on February 3, 2001; and" in new


def test_a_direct_word_strike_is_removed():
    data = _page("<p>Finance <s>and</s> Judiciary</p>")
    assert handle_south_carolina_html(data, META) == "Finance  Judiciary"


def test_the_text_around_a_struck_run_is_kept_in_place():
    data = _page('<p>one <span class="scstrike">two </span><span class="scinsert">three </span>four.</p>')
    assert handle_south_carolina_html(data, META) == "one three four."


def test_a_strike_inside_a_strike_is_removed_once():
    data = _page('<p>a <span class="scstrike">b <s>c</s> d</span> e</p>')
    assert handle_south_carolina_html(data, META) == "a  e"


def test_inserted_text_is_not_removed():
    data = _page('<p>old <span class="sc_strike">x</span><span class="sc_insert">new</span></p>')
    assert handle_south_carolina_html(data, META) == "old new"


def test_the_status_block_div_of_the_current_page_is_not_read():
    data = (
        b'<html><body><div class="statusCoverSheet WordSection1"><p>STATUS INFORMATION</p></div>'
        b'<div class="WordSection1"><p>the bill</p></div></body></html>'
    )
    assert handle_south_carolina_html(data, META) == "the bill"


def test_a_page_without_a_bill_div_is_an_error():
    with pytest.raises(AssertionError):
        handle_south_carolina_html(b"<html><body><p>no bill</p></body></html>", META)


# --- OPEN-1497: the act page of an enacted bill -------------------------------------------------

ACT_PAGE_CHROME = CHROME + (
    "Text matches printed bills",
    "__________",
    "Sponsors:",
    "Summary:",
)


def _act_page(*paragraphs: str, tail: str = "") -> bytes:
    """A page in the enacted layout: the chrome as bare `<p>`s, the marker line, the act, the rule."""
    body = "".join(f"<p>{p}</p>" for p in paragraphs)
    return (
        "<html><body><center>South Carolina General Assembly</center>"
        "<p>Download This Bill in Microsoft Word format</p><p>STATUS INFORMATION</p>"
        "<p>HISTORY OF LEGISLATIVE ACTIONS</p><table><tr><td>chrome row</td></tr></table>"
        "<p>VERSIONS OF THIS BILL</p><hr>"
        "<center>(Text matches printed bills.  Document has been reformatted to meet World Wide Web "
        f"specifications.)</center>{body}<p></p><center>__________</center>{tail}"
        "<p>This web page was last updated on July 27, 2026 at 3:06 PM</p></body></html>"
    ).encode()


def test_the_act_page_of_a_signed_bill_is_read():
    # before OPEN-1497 this page raised (no div) and the archive stored raw_text="" with is_error
    new = handle_south_carolina_html(_read("sc_h4709_enacted_act_page_2026.html"), META)
    flat = _flat(new)
    assert len(new) > 6000
    assert flat.startswith(
        "(A256, R273, H4709) AN ACT TO AMEND THE SOUTH CAROLINA CODE"
    )
    assert (
        "Be it enacted by the General Assembly of the State of South Carolina:" in flat
    )
    assert "(F) As used in this section" in flat
    assert flat.endswith(
        "Ratified the 29th day of June, 2026. Approved the 30th day of June, 2026."
    )
    assert not any(c in new for c in ACT_PAGE_CHROME)


def test_the_act_page_of_a_veto_overridden_bill_is_read():
    flat = _flat(
        handle_south_carolina_html(
            _read("sc_s136_veto_overridden_act_page_2026.html"), META
        )
    )
    assert flat.startswith("(A260, R86, S136) AN ACT TO AMEND")
    assert "Section 17-1-65. (A) A person may apply for an expungement" in flat
    assert flat.endswith(
        "Veto overridden by Senate -- 5/28/25. Veto overridden by House -- 1/14/26."
    )
    assert not any(c in flat for c in ACT_PAGE_CHROME)


def test_the_page_of_a_ratified_bill_awaiting_the_governor_is_read_up_to_its_signature_lines():
    new = handle_south_carolina_html(
        _read("sc_h3969_ratified_unsigned_temporary_2025.html"), META
    )
    flat = _flat(new)
    assert flat.startswith(
        "(R70, H3969) AN ACT TO PROVIDE FOR THE OPERATION OF PERSONAL DELIVERY"
    )
    assert flat.endswith("Ratified the 8th day of May, 2025.")
    for line in (
        "TEMPORARY VERSION",
        "President of the Senate",
        "Speaker of the House",
        "Approved the ___",
    ):
        assert line not in new
    assert not any(c in new for c in ACT_PAGE_CHROME)


def test_an_unsigned_bills_page_still_reads_from_its_divs():
    data = _read("sc_s346_unsigned_current_2025.html")
    new = handle_south_carolina_html(data, META)
    assert "A bill" in _flat(new)
    assert not any(c in new for c in CHROME)
    # a page with the divs is never read from its body paragraphs: its output is the divs' text only
    assert "This web page was last updated" not in new


def test_the_divs_win_when_a_page_has_both_the_divs_and_the_act_marker():
    data = (
        b"<html><body><center>(Text matches printed bills.)</center><p>act paragraph</p>"
        b'<div class="document"><p>div text</p></div></body></html>'
    )
    assert handle_south_carolina_html(data, META) == "div text"


def test_the_act_ends_at_the_rule_and_nothing_after_it_is_read():
    data = _act_page(
        "Be it enacted.",
        "Approved the 1st day of May, 2026.",
        tail="<p>after the rule</p>",
    )
    assert (
        _flat(handle_south_carolina_html(data, META))
        == "Be it enacted. Approved the 1st day of May, 2026."
    )


def test_the_act_ends_at_the_footer_when_there_is_no_rule():
    data = (
        b"<html><body><center>(Text matches printed bills.)</center><p>the act</p>"
        b"<p>This web page was last updated on July 27, 2026</p><p>after</p></body></html>"
    )
    assert handle_south_carolina_html(data, META) == "the act"


def test_struck_words_are_removed_from_an_act_page_too():
    data = _act_page(
        'one <span class="scstrike">two </span><span class="scinsert">three </span>four',
        "<s>gone</s>kept",
    )
    assert _flat(handle_south_carolina_html(data, META)) == "one three four kept"


def test_an_act_page_with_no_paragraphs_after_the_marker_is_an_error():
    with pytest.raises(AssertionError):
        handle_south_carolina_html(_act_page(), META)


def test_a_page_with_body_paragraphs_but_no_marker_is_an_error():
    # the fallback is for the act page only: any other layout must still fail loudly
    with pytest.raises(AssertionError):
        handle_south_carolina_html(
            b"<html><body><p>STATUS INFORMATION</p><p>some paragraph</p></body></html>",
            META,
        )


# --- OPEN-1477: entities the page's HTML parser leaves as literal text ---------------------------


def test_upper_case_and_html5_only_entities_are_decoded():
    # the wording is from stored 2025-2026 bills (a bill title and a sentencing table); the page has
    # `&QUOT;` where a browser shows a quotation mark, and libxml2 does not know the upper-case name
    data = _page(
        "<p>TO DEFINE &QUOT;VETERINARIAN-CLIENT-PATIENT RELATIONSHIP&QUOT;; TO AMEND SECTION 40-69-20</p>"
        "<p>Imprisonment for &GreaterEqual; 2 years but &leq; 10 years</p>"
    )
    new = handle_south_carolina_html(data, META)
    assert 'TO DEFINE "VETERINARIAN-CLIENT-PATIENT RELATIONSHIP"; TO AMEND' in new
    assert "for ≥ 2 years but ≤ 10 years" in new
    assert "&QUOT;" not in new and "&leq;" not in new


def test_escaped_entities_stay_as_typed_and_the_parsers_own_entities_are_unchanged():
    # `&amp;QUOT;` is the text `&QUOT;` (a browser shows it as typed): it must not become a quotation mark, nor must
    # `&amp;leq;`; `&quot;`, `&amp;`, `&amp;quot;` and `&lang;` (HTML 5 gives it another character) read as the parser always read them; an unknown name stays
    data = _page(
        "<p>a &quot;b&quot; &amp; c &amp;quot;d&amp;amp; e &unknownname; f"
        " &amp;QUOT;g&amp;QUOT; &amp;leq; &QUOT;h&QUOT; &lang;x&rang;</p>"
    )
    assert handle_south_carolina_html(data, META) == (
        'a "b" & c &quot;d&amp; e &unknownname; f &QUOT;g&QUOT; &leq; "h" \u2329x\u232a'
    )


# OPEN-1742: the newer page carries Word's `<meta>` and `<style>` (CSS text) inside `<div class="document">`.
# The fixture is a trimmed excerpt of the real H 3584 (2027-2028) current page (archived 2026-12-18): its style block
# (cut short) and the start of the bill.
STYLE_DEBRIS = ("Font Definitions", "@font-face", "panose-1", "Wingdings", "Cambria Math", "margin-bottom")


def test_the_style_block_inside_the_bill_div_is_not_read():
    data = _read("sc_h3584_prefiled_style_block_2026.html")
    # the block is in the page, so a plain text read of the div (what the reader did before) has it
    assert all(d in data.decode() for d in STYLE_DEBRIS)
    new = _flat(handle_south_carolina_html(data, META))
    assert not any(d in new for d in STYLE_DEBRIS)
    assert "<!--" not in new and "-->" not in new
    assert new.startswith("A joint Resolution TO PROVIDE THAT A STATEWIDE ADVISORY REFERENDUM")
    assert new.endswith("General Assembly of the State of South Carolina:")


def test_style_and_script_are_dropped_wherever_they_sit_in_the_div_and_the_rest_is_kept():
    data = _page(
        "<style>p {color:red}</style>"
        '<div class="WordSection1"><p>Finance <s>and</s> <style>b {x:1}</style>Judiciary'
        "<script>var gone = 1;</script> of <span>the</span> House</p>"
        "\n<p>Second line</p></div>"
    )
    text = handle_south_carolina_html(data, META)
    assert _flat(text) == "Finance Judiciary of the House Second line"
    assert "color" not in text and "gone" not in text and "x:1" not in text
