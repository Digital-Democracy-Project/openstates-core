"""OPEN-1674: Indiana's pre-diff cleaner (`ddp_states/in.py clean_text`): the Digest and the page footers and page numbers
are left out of a comparison, never out of the stored text.

Ramon decided on 2026-12-13 ("Keep it stored, leave it out of the comparison"): the Digest, the summary every Indiana
print opens with, stays in the stored text and is cut only from the local copy compared. The lines below are quoted from
the real prints of the 124th General Assembly (2026): HB 1348 print 02 (committee report) and 07 (Enrolled), SB 76
print 03, HB 1161 print 03. A "..." line marks lines left out of a quotation to keep it short.
"""

import importlib
import pathlib
import types

import pytest

from openstates.cli.text_extract import (
    _compare_texts,
    apply_prediff_cleaning,
    recomputed_diffs_for_documents,
)
from openstates.fulltext import CONVERSION_FUNCTIONS

IN = importlib.import_module("openstates.ddp_states.in")
TESTDATA = pathlib.Path(__file__).parents[2] / "fulltext" / "tests" / "testdata"
META = {"jurisdiction_id": "ocd-jurisdiction/country:in/government"}
READ = CONVERSION_FUNCTIONS["in"]["application/pdf"]

# SB 76 print 03: a two-page Digest ("Digest Continued"), then the bill's own first page.
SB76 = """\
                                                   *SB0076.2*

                                                                Digest Correction
                                                               December 11, 2025



                SENATE BILL No. 76
                     _____
    DIGEST OF SB 76 (Updated January 5, 2026 12:59 pm - DI 92)


Citations Affected: IC 4-6; IC 5-2; IC 11-12; IC 12-8; IC 22-5;
IC 22-8; IC 32-30.
Synopsis: Immigration matters. Provides that if a certain law
...
individual is subject to an immigration detainer request; (2) record in the individual's case file that the
                        (Continued next page)
Effective: Upon passage; July 1, 2026.



       Brown L, Garten, Johnson T,
                Alexander
   December 8, 2025, read first time and referred to Committee on Judiciary.
   December 10, 2025, amended, reported favorably — Do Pass.




SB 76—LS 6446/DI 151
\fDigest Continued
that the individual is being held pursuant to an immigration detainer
request. Requires a judge who receives notice that an individual is
...
prosecuting official is entitled to investigative costs and costs in an
indecent nuisance action.




SB 76—LS 6446/DI 151
\f                                                                               Digest Correction
                                                                              December 11, 2025

                Second Regular Session of the 124th General Assembly (2026)

                       SENATE BILL No. 76
"""

# HB 1348 print 02, page 1 (read by the reader, so the Digest is in it) then the printing code of page 2.
HB1348_P1 = (
    "                                                   *HB1348.1*\n"
    "\n"
    "                                                                   January 22, 2026\n"
    "\n"
    "               HOUSE BILL No. 1348\n"
    "                     _____\n"
    "  DIGEST OF HB 1348 (Updated January 21, 2026 3:34 pm - DI 150)\n"
    "\n"
    "Citations Affected: IC 8-1; IC 13-11; IC 13-18.\n"
    "Synopsis: Regulation of grease control equipment. Establishes a\n"
    "Effective: July 1, 2026.\n"
    "   January 22, 2026, amended, reported — Do Pass.\n"
    "\n"
    "HB 1348—LS 7011/DI 150\n"
    "\f                                                                                 January 22, 2026\n"
    "\n"
    "                Second Regular Session of the 124th General Assembly (2026)\n"
)


def _clean(text: str) -> str:
    return IN._clean_in_text(text)


def test_the_digest_is_cut_through_its_footer_and_nothing_else_goes():
    out = _clean(HB1348_P1)
    assert (
        "DIGEST OF" not in out
        and "Synopsis" not in out
        and "read first time" not in out
        and "Do Pass" not in out
    )
    assert "LS 7011" not in out  # the footer that ends the block goes with it
    # what stands before the Digest and after its page stays
    assert out == (
        "HOUSE BILL No. 1348\n_____\nSecond Regular Session of the 124th General Assembly (2026)"
    )


def test_a_continued_digest_page_goes_too():
    out = _clean(SB76)
    assert (
        "DIGEST OF" not in out
        and "Synopsis" not in out
        and "(Continued next page)" not in out
    )
    assert "Digest Continued" not in out and "indecent nuisance action." not in out
    assert "LS 6446" not in out
    assert "Second Regular Session of the 124th General Assembly (2026)" in out
    assert "SENATE BILL No. 76" in out


def test_the_digest_ends_at_the_page_break_with_or_without_its_footer():
    # OPEN-1742: the block ends at the page break; the stored text may or may not still hold the page's footer
    with_footer = [
        "  DIGEST OF HB 1161 (Updated February 12, 2026 11:23 am - DI 87)",
        "Synopsis: Local government matters. Provides that individuals who",
        "",
        "HB 1161—LS 6751/DI 116",
        "\fSession of the 124th General Assembly",
    ]
    assert IN._in_digest_bounds(with_footer) == (0, 3)
    without_footer = [line for line in with_footer if "LS 6751" not in line]
    assert IN._in_digest_bounds(without_footer) == (0, 2)


def test_the_page_break_must_be_within_80_lines_of_the_start():
    # a built text: a Digest start and then 100 lines with no page break
    text = "DIGEST OF HB 1 (Updated January 1, 2026)\n" + "\n".join(
        "a line of text %d" % i for i in range(100)
    )
    assert IN._in_digest_bounds(text.split("\n")) is None
    assert _clean(text) == "\n".join(["DIGEST OF HB 1 (Updated January 1, 2026)"] + ["a line of text %d" % i for i in range(100)])
    # a page break at the 80th line after the start is found, at the 81st it is not
    near = ["DIGEST OF HB 1"] + ["x"] * 79 + ["\fnext page"]
    far = ["DIGEST OF HB 1"] + ["x"] * 80 + ["\fnext page"]
    assert IN._in_digest_bounds(near) == (0, 79)
    assert IN._in_digest_bounds(far) is None


def test_a_footer_line_in_the_middle_of_the_page_does_not_end_the_digest():
    # the end is the page break, not a footer-looking line
    lines = [
        "DIGEST OF HB 1",
        "HB 1—LS 1/DI 1",
        "more summary after it on the same page",
        "\fnext page",
    ]
    assert IN._in_digest_bounds(lines) == (0, 2)


def test_a_continued_page_without_its_own_page_break_cuts_nothing():
    lines = ["DIGEST OF HB 1", "\fDigest Continued"] + ["x"] * 100
    assert IN._in_digest_bounds(lines) is None


def test_a_print_with_no_digest_line_keeps_every_line_but_the_page_furniture_and_empty_lines():
    enrolled = (
        '   Sec. 9. As used in this chapter, "regulated entity" means a:\n'
        "      (3) mobile retail food establishment (as defined in\n"
        "      IC 16-18-2-239.3).\n"
        "\n"
        "HEA 1348 — Concur\n"
        "\f                                 3\n"
        "   Sec. 10. A bare sentence.\n"
    )
    assert _clean(enrolled) == (
        'Sec. 9. As used in this chapter, "regulated entity" means a:\n'
        "(3) mobile retail food establishment (as defined in\n"
        "IC 16-18-2-239.3).\n"
        "Sec. 10. A bare sentence."
    )


@pytest.mark.parametrize(
    "footer",
    [
        "HB 1001—LS 7120/DI 87",  # a bill, its first print's number and the Digest's
        "EH 1048—LS 6378/DI 116",
        "ES 249—LS 6826/DI 150",
        "2026                                         IN 1002—LS 7032/DI 91",  # an Introduced print
        "2026                                         IN 93—LS 6244/DI 13",
        "HR 1514/DI 140                                                                2026",  # year at the end
        "HR 1525/DI 140",
        "RR 4512/DI hf",
        "SJ 9—SJ 9606/DI 92",
        "SC 5—RC 1509/DI SM",
        "2026                                         RR 3515",  # a resolution's introduced footer, no /DI
        "HEA 1424 — Concur",  # the Enrolled act's footer
        "SEA 71 — CC 1",
        "SEA 56",
        "HEA 1018",
    ],
)
def test_a_page_footer_line_is_dropped(footer):
    assert _clean("before\n%s\nafter" % footer) == "before\nafter"


@pytest.mark.parametrize(
    "line",
    [
        "HOUSE BILL No. 1348",
        "                     _____",
        "Second Regular Session of the 124th General Assembly (2026)",
        "Reprinted a bill",
        "Digest Correction of the record",
        "The date was January 28, 2026",
        "*HB1348.2* is its barcode",
        "40 CFR 146.91 to the department within the time frames described",
        "2026",
        "HEA 1348 was signed on January 2",
        "IC 8-1-46.1 IS ADDED TO THE INDIANA CODE",
        "SB 76 is amended by this act.",
    ],
)
def test_a_header_or_a_line_of_text_is_kept(line):
    # in the middle of a page (here after five lines of text)
    filler = "\n".join("line %d of the bill" % n for n in range(5))
    assert _clean("%s\n%s\nafter" % (filler, line)) == "%s\n%s\nafter" % (
        filler,
        " ".join(line.split()),
    )


@pytest.mark.parametrize(
    "header",
    [
        "Introduced Version",
        "Introduced",
        "Reprinted",
        "ENGROSSED",
        "Digest Correction",
        "*HB1348.2*",
        "*EH1161.1*",
        "*SB0076.2*",
        "*HR9*",
        "January 28, 2026",
        "                                                               December 11, 2025",
    ],
)
def test_a_print_identity_line_at_the_top_of_a_page_is_dropped(header):
    assert (
        _clean("text\n\f%s\nSecond Regular Session" % header)
        == "text\nSecond Regular Session"
    )
    assert _clean("%s\nHOUSE BILL No. 1348" % header) == "HOUSE BILL No. 1348"


@pytest.mark.parametrize(
    "month",
    [
        "January",
        "February",
        "March",
        "April",
        "May",
        "June",
        "July",
        "August",
        "September",
        "October",
        "November",
        "December",
    ],
)
def test_the_date_of_the_print_is_dropped_for_every_month(month):
    assert _clean("text\n\f%s 9, 2026\nafter" % month) == "text\nafter"
    assert (
        _clean("text\n\fMar 9, 2026\nafter") == "text\nMar 9, 2026\nafter"
    )  # not a month name


def test_a_print_identity_line_after_the_fourth_line_of_a_page_stays():
    page = "\f*HB1348.2*\nReprinted\nJanuary 28, 2026\nHOUSE BILL No. 1348\nJanuary 28, 2026\nafter"
    assert _clean(page) == "HOUSE BILL No. 1348\nJanuary 28, 2026\nafter"


# HB 1342 print 02 (committee report): the bill's last numbered lines, then the committee's report (no margin numbers),
# which opens a page: the page number, an empty line, the heading.
HB1342_REPORT = (
    "        (1) Before August 1, 2012, the governor shall appoint four (4)\n"
    "\n"
    "     HB 1342—LS 7077/DI 144\n"
    "\f                                  28\n"
    "\n"
    "                        COMMITTEE REPORT\n"
    "   Mr. Speaker: Your Committee on Elections and Apportionment, to\n"
    "which was referred House Bill 1342, has had the same under\n"
    "consideration and begs leave to report the same back to the House with\n"
    "the recommendation that said bill be amended as follows:\n"
    "   Page 1, delete lines 1 through 17, begin a new paragraph and insert:\n"
    '   "SECTION 1. IC 1-1-15.5-4, AS ADDED BY P.L.161-2025,\n'
    "\n"
    "     HB 1342—LS 7077/DI 144\n"
)


def test_the_committee_report_at_the_end_of_a_print_is_left_out():
    assert _clean(HB1342_REPORT) == (
        "(1) Before August 1, 2012, the governor shall appoint four (4)"
    )
    # a second report on the same page opens after a rule (SB 7 print 03: a note, a rule, then the heading)
    assert _clean("text\n\f  3\n\nCOMMITTEE REPORT\nreport one") == "text"
    assert _clean(
        "text\n   reassigned to the Committee.\n   _____\n   COMMITTEE REPORT\nreport"
    ) == ("text\nreassigned to the Committee.")


def test_a_heading_with_irregular_spaces_is_still_the_heading():
    assert _clean("text\n\f  3\n\n   COMMITTEE   REPORT\nreport") == "text"
    assert _clean("text\n\f  3\n\nCOMMITTEE\tREPORT\nreport") == "text"


def test_the_words_committee_report_in_the_middle_of_the_bill_are_kept():
    for line in (
        "the COMMITTEE REPORT shall be filed",
        "COMMITTEE REPORT of the House",
        "A committee report.",
    ):
        assert _clean("before\n%s\nafter" % line) == "before\n%s\nafter" % line
    # the heading alone on a line, but in the middle of the bill's text (the line before is text, not a page number)
    assert (
        _clean("before\nCOMMITTEE REPORT\nafter") == "before\nCOMMITTEE REPORT\nafter"
    )


def test_a_page_number_goes_only_after_a_footer_or_at_the_top_of_a_page():
    after_footer = "text\nHB 1348—LS 7011/DI 150\n                   2\nnext"
    assert _clean(after_footer) == "text\nnext"
    after_blank_lines = "text\nHB 1348—LS 7011/DI 150\n\n   3\nnext"
    assert _clean(after_blank_lines) == "text\nnext"
    top_of_page = "text\n\f                  4\nnext"
    assert _clean(top_of_page) == "text\nnext"
    # a bare number inside a page is the margin number of an empty line, or a figure: kept
    assert _clean("text\n  9\nnext") == "text\n9\nnext"
    assert (
        _clean("text\n17 General Assembly\n  20\nnext")
        == "text\n17 General Assembly\n20\nnext"
    )


def test_the_cleaner_is_found_for_indiana_and_only_for_indiana():
    args = dict(
        is_bill=True,
        prior_media_type="application/pdf",
        cur_media_type="application/pdf",
    )
    assert apply_prediff_cleaning(SB76, SB76, jurisdiction_name="Indiana", **args)[
        0
    ] == _clean(SB76)
    assert apply_prediff_cleaning(SB76, SB76, jurisdiction_name="Iowa", **args) == (
        SB76,
        SB76,
    )


def _read_page(name: str) -> str:
    return READ((TESTDATA / name).read_bytes(), META)


def test_the_same_lines_printed_numbered_and_unnumbered_are_not_a_change():
    # HB 1348's committee report page 4 (margin numbers, Sec. 3 to 6) and its Enrolled page 2 (none, Sec. 4 to 9) print
    # Sec. 4 to Sec. 6 in the same words. Read two ways (upstream's per-file reader) they were all "changed".
    committee, enrolled = _read_page("in_hb1348_committee_report_p4.pdf"), _read_page(
        "in_hb1348_enrolled_p2.pdf"
    )
    diff = _compare_texts(
        committee,
        enrolled,
        jurisdiction_name="Indiana",
        is_bill=True,
        prior_media_type="application/pdf",
        cur_media_type="application/pdf",
    )
    removed = [
        line[1:]
        for line in diff.split("\n")
        if line.startswith("-") and not line.startswith("---")
    ]
    added = [
        line[1:]
        for line in diff.split("\n")
        if line.startswith("+") and not line.startswith("+++")
    ]
    assert (
        'Sec. 4. As used in this chapter, "grease hauler" means a person'
        not in removed + added
    )
    assert "(4) food solids;" not in removed + added
    assert (
        'Sec. 6. As used in this chapter, "grease trap" means a watertight'
        not in removed + added
    )
    # what does differ is still shown: Sec. 3 is only on the committee page, and Sec. 9's list is worded differently
    assert 'Sec. 3. As used in this chapter, "grease control equipment"' in removed
    assert "(1) commercial facility that discharges wastewater containing" in added
    # page footers and page numbers are not changes
    assert not any("LS 7011" in line or "Concur" in line for line in removed + added)
    assert "2" not in removed + added


def _doc(i, note, text, url):
    return types.SimpleNamespace(
        id=i,
        version_note=note,
        version_date="",
        media_type="application/pdf",
        source_url=url,
        is_error=False,
        raw_text=text,
        diff_from_previous_version=None,
        diff_baseline_id=None,
    )


def test_the_comparison_leaves_the_digest_out_and_the_stored_text_keeps_it():
    # The path the archiver and `recompute-diff-order` share (`recomputed_diffs_for_documents`): HB 1348's committee
    # report page 1 read as a stored text, and the same page with one history line added to its Digest.
    stored_prior = _read_page("in_hb1348_committee_report_p1.pdf")
    stored_cur = stored_prior.replace(
        "January 22, 2026, amended, reported — Do Pass.",
        "January 22, 2026, amended, reported — Do Pass.\n   January 27, 2026, read second time, ordered engrossed.",
    )
    assert stored_cur != stored_prior

    def chain():
        return [
            _doc(1, "House Bill (H)", stored_prior, "HB1348.02.COMH.pdf"),
            _doc(2, "Engrossed House Bill (S)", stored_cur, "HB1348.03.ENGH.pdf"),
        ]

    docs = chain()
    result = recomputed_diffs_for_documents(
        docs, jurisdiction_name="Indiana", is_bill=True, bill_identifier="HB 1348"
    )
    assert result["changed"] == [
        (docs[1], "")
    ]  # the only difference is in the Digest: no comparison lines
    assert (
        docs[1].raw_text == stored_cur and "ordered engrossed" in docs[1].raw_text
    )  # the stored text keeps it
    assert docs[0].raw_text == stored_prior and "DIGEST OF HB 1348" in docs[0].raw_text
    # the same pair for a state without a cleaner shows the history line as a change
    other = _compare_texts(
        stored_prior,
        stored_cur,
        jurisdiction_name="Iowa",
        is_bill=True,
        prior_media_type="application/pdf",
        cur_media_type="application/pdf",
    )
    assert "+   January 27, 2026, read second time, ordered engrossed." in other
