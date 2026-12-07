"""OPEN-1376: Virginia's pre-diff cleaner also drops the signature, approval, stage, session and page lines of Enrolled and
Chaptered papers, blank lines, and a line's padding.

Measured on the Mac replica (every one of the 13,808 stored non-empty comparisons, 2026-12-07): 5,002 (36%) were 95% or more
noise, 2,930 of them Enrolled and 2,023 Chaptered. The fixtures in fixtures/open1376_va are whole real texts from there:
  SB 74 (2026), HTML, Enrolled -> Chaptered: the only difference is "Approved" becoming "Approved April 8, 2026";
  HR 2002 (2026 special session I), PDF, Introduced -> Enrolled: the Enrolled PDF adds the session, "ENROLLED",
  "ENROLLE D", "HR2002ER" and a run of blank lines and indents; its words did not change.
"""

import difflib
import pathlib

from openstates.cli.text_extract import _compare_texts
from openstates.ddp_states import va

FIXTURES = pathlib.Path(__file__).parent / "fixtures" / "open1376_va"


def _read(name):
    return (FIXTURES / name).read_text()


def _compare(prior, raw, media_type):
    return _compare_texts(
        prior, raw, jurisdiction_name="Virginia", is_bill=True,
        prior_media_type=media_type, cur_media_type=media_type,
    )


def _changed(diff):
    return [line for line in diff.split("\n") if line[:1] in ("+", "-") and line[:3] not in ("+++", "---")]


def _tidy(text):
    return va._tidy_virginia_lines(text).split("\n")


def test_a_chaptered_paper_that_only_gains_its_approval_date_compares_as_unchanged():
    prior, raw = _read("sb74_html_enrolled.txt"), _read("sb74_html_chaptered.txt")
    # Before this rule (OPEN-9's line patterns only) the approval line and the headers the Chaptered text drops were the
    # whole comparison.
    before = va._strip_virginia_boilerplate
    assert ["-Approved", "+Approved April 8, 2026"] == [
        line
        for line in _changed("\n".join(difflib.unified_diff(before(prior).splitlines(), before(raw).splitlines(), lineterm="")))
        if "Approved" in line
    ]
    assert _compare(prior, raw, "text/html") == ""


def test_an_enrolled_pdf_with_the_same_words_compares_as_unchanged():
    prior, raw = _read("hr2002_pdf_introduced.txt"), _read("hr2002_pdf_enrolled.txt")
    assert _compare(prior, raw, "application/pdf") == ""


def test_a_real_edit_still_shows_beside_the_noise():
    prior, raw = _read("hr2002_pdf_introduced.txt"), _read("hr2002_pdf_enrolled.txt")
    raw = raw.replace("hereby be commended", "hereby be congratulated and commended")
    assert raw != _read("hr2002_pdf_enrolled.txt")
    shown = _changed(_compare(prior, raw, "application/pdf"))
    assert len(shown) == 2
    assert any("congratulated and commended" in line for line in shown if line.startswith("+"))
    assert not any("ENROLLE" in line or "SPECIAL SESSION" in line for line in shown)


def test_each_whole_line_shape_is_dropped():
    text = "\n".join(
        [
            "Approved",
            "   Approved April 8, 2026",
            "Agreed to by the House of Delegates, March 12, 2026",
            "Agreed to by the Senate, February 5, 2026",
            "ENROLLE D",
            "ENROLLED",
            "ENGROSSED",
            "REENROLLED",
            "HR2002ER",
            "SJ58ER",
            "HB2056H1",
            "2026 SPECIAL SESSION I",
            "2026 RECONVENED SESSION",
            "RECONVENED SESSION",
            "3 of 12",
            "Page 3 of 12",
            "House Amendments in [ ] - February 5, 2026",
            "Senate Amendments in [ ] — January 28, 2026",
            "Referred to Committee for Courts of Justice",
            "",
            "   ",
            "Real content.",
        ]
    )
    assert _tidy(text) == ["Real content."]


def test_body_text_that_only_looks_like_a_noise_line_stays():
    kept = [
        "Approved by the Governor on April 8, 2026, the act takes effect",
        "Approved April 8, 2026 by the Governor",
        "Agreed to by the House of Delegates, with amendments",
        "HB 123 of the 2026 Session is amended",
        "See Chapter 780 of the Acts of Assembly of 2024",
        "3 of the 12 members shall be appointed",
        "ENROLLED bills are printed",
        "CHAPTER 3.",
        "June 30, 2026",
    ]
    assert _tidy("\n".join(kept)) == kept


def test_padding_goes_and_the_words_stay():
    assert _tidy("    24.2-428.2 of the Code   of Virginia,\t\tfor\n\x0c") == ["24.2-428.2 of the Code of Virginia, for"]
    # a re-indented line is the same line on both sides
    body = "A line of the bill that is long enough to be real text, " * 8
    prior, raw = va.clean_text(
        "   " + body + "\nother", body + "\n\n\nother", is_bill=True,
        prior_media_type="application/pdf", cur_media_type="application/pdf",
    )
    assert prior == raw


def test_a_short_degenerate_text_is_still_left_alone():
    # OPEN-9's guard: under 300 characters either side, nothing is cleaned.
    short, other = "Approved\n   x", "y\nz"
    assert va.clean_text(
        short, other, is_bill=True, prior_media_type="application/pdf", cur_media_type="application/pdf"
    ) == (short, other)
