"""OPEN-1742 follow-up: Virginia page footers ("SB295S1 12 of 15") and broken stamps ("HOUSE SUBSTIT UTE") that the new PDF
reader keeps are dropped by the pre-diff cleaner and removed from the stored text.

Every line below is a real line (padding as printed) from the 11,943 Virginia PDFs in the local archive re-read with the
new reader (2026-12-18); only the bill text around them is made generic. Real counts: 9,473 footer lines (21 tag shapes; 8
of them start with a page break and are kept in the stored text), 5,818 "HOUSE/SENATE SUBSTIT UTE"; 9,215 "DRAFT OFFERED
FOR CONSIDERATION m/dd/yyyy" stay in the stored text (Ramon 2026-12-18).
"""
import pytest

from openstates.ddp_states import va
from openstates.ddp_states._stored_text import clean_stored_text, guarded_clean, noise_shapes

PDF = "application/pdf"
HTML = "text/html"

FOOTERS = [
    "HB617                                                  2 of 2",
    "SB740                                                  2 of 2",
    "HB1244H1                                                2 of 2",
    "SB225S1                                                    2 of 4",
    "HB650HC2                                                     2 of 6",
    "SB225H1                                                      2 of 5",
    "HB1084E                                                       2 of 2",
    "HB122EH1                                                    2 of 6",
    "SB225ES1                                                    2 of 4",
    "SB122SC1                                                    2 of 4",
    "SB583E2                                                  2 of 2",
    "SJ60                                                    2 of 2",
    "HR191                                                 2 of 2",
    "SR80                                                2 of 2",
    "HJ28E                                                      2 of 2",
    "HR6E                                                     2 of 12",
]
STAMPS = [
    "HOUSE SUBSTIT UTE",
    "SENATE SUBSTIT UTE",
]
# Ramon, 2026-12-18 (/ask-me): the dated stamp stays in the STORED text and is dropped only from the comparisons
DRAFT_STAMPS = [
    "DRAFT                      OFFERED FOR CONSIDERATION                                  1/29/2026",
    "DRAFT    OFFERED FOR CONSIDERATION   2/08/2026",
    "OFFERED FOR CONSIDERATION 1/29/2026",  # the unbroken form: never removed from the stored text
]
# real body lines (or the lines that look most like the above) that must stay
KEPT = [
    "the licensee for distribution as provided in subsection U of § 59.1-392 and subsection 9 of 11",
    "1. After line 23, substitute",
    "a substitute may SUBSTIT UTE the clause",  # a sentence with the split word in it
    "OFFERED BY MEMBERS OF",
    "See HB617 2 of 2 for the schedule",
    "HB617 page 2 of 2",
    "HB617 2 of",
    "HB617 of 2",
    "XB617 2 of 2",  # not a House/Senate bill, joint or resolution tag
    "HB 617 2 of 2",  # the footer has no space inside the tag
    "HB617X 2 of 2",
    "SB225S1 2 of 4 and more",
    "DRAFT OFFERED FOR CONSIDERATION",  # no date: not seen in any real document
    "DRAFT OFFERED FOR CONSIDERATION 2/08/2026 by the member",
    "HB617H 2 of 2",  # a version letter with no number: not seen in any real footer
    "HOUSE SUBSTIT UTE bill",
    "the HOUSE SUBSTIT UTE",
]
# whole-word stage stamps: the stored text keeps them (real printed words); the comparison cleaner already dropped them
# stored text only (the pre-diff cleaner collapses a line's inner spaces, so these look different there; "HB617 2 of 1234"
# is dropped there as loosely as the older "N of M" pattern drops any page count)
STORED_ONLY_KEPT = [
    "SENATE SUBSTIT UTE   SB543S2",  # real line (1 of 5,818): stamp plus the bill tag, not built, must not be half-cleaned
    "HB617 2 of 1234",  # four-digit total: the real largest is 78
]
STAGE_STAMPS = ["HOUSE SUBSTITUTE", "SENATE SUBSTITUTE", "AMENDMENT IN THE NATURE OF A SUBSTITUTE"]


def _doc(*middle):
    # a document long enough for the comparison cleaner's degenerate guard, with the lines under test in the middle
    body = ["Chapter text line %d of the generic bill, long enough to count as real text." % i for i in range(12)]
    return "\n".join(body[:6] + list(middle) + body[6:]) + "\n"


def _compare_clean(text, media=PDF):
    prior, cur = va.clean_text(text, text, is_bill=True, prior_media_type=media, cur_media_type=media)
    return cur


@pytest.mark.parametrize("line", DRAFT_STAMPS)
def test_comparison_cleaner_still_drops_the_dated_draft_stamp(line):
    assert _compare_clean(_doc(line)) == _compare_clean(_doc())


@pytest.mark.parametrize("line", DRAFT_STAMPS)
def test_stored_text_keeps_the_dated_draft_stamp(line):
    for text in ("before\n%s\nafter\n" % line, "before\n  %s  \nafter\n" % line):
        assert clean_stored_text(text, "va", PDF) == text


def test_no_stored_shape_targets_the_dated_draft_stamp():
    # mutant guard: re-adding a draft-stamp shape makes this (and the keeps test above) fail
    assert not [s for s in noise_shapes("va", PDF) if "draft" in s.name or "offered" in s.name]


@pytest.mark.parametrize("line", FOOTERS + STAMPS)
def test_comparison_cleaner_drops_the_real_footer_or_stamp(line):
    assert _compare_clean(_doc(line)) == _compare_clean(_doc())
    assert line.split()[0] not in _compare_clean(_doc(line)).split("\n")


@pytest.mark.parametrize("line", KEPT)
def test_comparison_cleaner_keeps_a_look_alike(line):
    assert line in _compare_clean(_doc(line)).split("\n")


def test_comparison_cleaner_keeps_the_stamp_with_a_bill_tag_not_half_cleaned():
    assert "SENATE SUBSTIT UTE SB543S2" in _compare_clean(_doc(STORED_ONLY_KEPT[0])).split("\n")


@pytest.mark.parametrize("line", FOOTERS + STAMPS)
def test_stored_text_drops_the_real_footer_or_stamp(line):
    assert clean_stored_text("before\n%s\nafter\n" % line, "va", PDF) == "before\nafter\n"
    assert clean_stored_text("before\n  %s  \nafter\n" % line, "va", PDF) == "before\nafter\n"


@pytest.mark.parametrize("line", STAGE_STAMPS)
def test_whole_word_stage_stamps_are_unchanged_by_this_follow_up(line):
    assert _compare_clean(_doc(line)) == _compare_clean(_doc())  # dropped by the comparison cleaner before this PR
    text = "before\n%s\nafter\n" % line
    assert clean_stored_text(text, "va", PDF) == text  # kept in the stored text


@pytest.mark.parametrize("line", KEPT + STAGE_STAMPS + STORED_ONLY_KEPT)
def test_stored_text_keeps_a_look_alike(line):
    text = "before\n%s\nafter\n" % line
    assert clean_stored_text(text, "va", PDF) == text


def test_a_footer_glued_to_a_page_break_is_kept():
    text = "a\n\fHB617                  2 of 2\nb\r\nSB225S1   2 of 4\r\nc\n"
    assert clean_stored_text(text, "va", PDF) == text


def test_only_pdf_text_is_cleaned_and_other_states_are_untouched():
    text = "a\nHB617    2 of 2\nHOUSE SUBSTIT UTE\nb\n"
    assert clean_stored_text(text, "va", HTML) == text
    assert clean_stored_text(text, "vt", PDF) == text


def test_the_guard_declares_every_word_a_new_shape_removes():
    shapes = {s.name: s for s in noise_shapes("va", PDF)}
    for name, line in (
        ("page_footer_bill_tag", FOOTERS[8]),
        ("broken_substitute_stamp", STAMPS[1]),
    ):
        cleaned, removed, reason = guarded_clean("a\n%s\nb" % line, [shapes[name]])
        assert (cleaned, reason, dict(removed)) == ("a\nb", None, {name: 1})


def test_a_whole_document_of_real_shapes_loses_only_those_lines_and_a_second_clean_changes_nothing():
    lines = ["the sentence continues here"] + FOOTERS[:3] + ["HOUSE SUBSTIT UTE", "§ 2.2-2378. Generic.", DRAFT_STAMPS[0], "end"]
    text = "\n".join(lines) + "\n"
    once = clean_stored_text(text, "va", PDF)
    assert once == "the sentence continues here\n§ 2.2-2378. Generic.\n%s\nend\n" % DRAFT_STAMPS[0]
    assert clean_stored_text(once, "va", PDF) == once


# Ramon, 2026-12-18 (/ask-me): the dated approval and agreement stamp lines stay OUT of the comparison text, as before this
# change. Real lines (padding as printed) from the Mac copy's stored Virginia PDF text; "Approved" alone is the HTML copy's.
APPROVAL_LINES = [
    "                                          Approved April 13, 2026",
    "                                            Approved April 6, 2026",
    "                           Agreed to by the House of Delegates, March 14, 2026",
    "                                 Agreed to by the Senate, March 13, 2026",
    "                          Agreed to by the House of Delegates, February 11, 2026",
    "Approved",
]


@pytest.mark.parametrize("line", APPROVAL_LINES)
def test_dated_approval_and_agreement_lines_are_still_left_out_of_the_comparison(line):
    assert _compare_clean(_doc(line)) == _compare_clean(_doc())
    assert _compare_clean(_doc(line, FOOTERS[3], STAMPS[0])) == _compare_clean(_doc())


@pytest.mark.parametrize("line", APPROVAL_LINES[:5])
def test_approval_lines_are_not_touched_by_the_stored_text_cleaner(line):
    text = "before\n%s\nafter\n" % line
    assert clean_stored_text(text, "va", PDF) == text


# OPEN-1742 follow-up: the margin line-number column that the PDF reader leaves as its own row ("14 15 ... 26"; 324 rows in 10
# real PDFs of HB 1319, HB 1320, SB 759, SB 760, padding 9-13 spaces). Comparison only: the stored text keeps the row.
def _tidy(*lines):
    return va._tidy_virginia_lines("\n".join(lines)).split("\n")


def test_margin_row_of_wide_padded_numbers_is_dropped():
    row = "          ".join(str(n) for n in range(12, 27))
    assert _tidy("Real sentence one.", row, "Real sentence two.") == ["Real sentence one.", "Real sentence two."]


def test_margin_row_starting_anywhere_is_dropped():
    for start in (1, 14, 98):
        row = " ".join(str(n) for n in range(start, start + 3))
        assert _tidy("Text.", row) == ["Text."]


def test_margin_row_comparison_cleaner_drops_it_end_to_end():
    row = "12         13         14         15         16"
    assert _compare_clean(_doc(row)) == _compare_clean(_doc())
    assert _compare_clean(_doc("5 6")) != _compare_clean(_doc())


def test_two_number_row_is_kept():
    assert _tidy("Text.", "5 6") == ["Text.", "5 6"]


def test_non_consecutive_numbers_are_kept():
    assert _tidy("10 20 30", "1 2 4", "3 2 1", "5 5 5") == ["10 20 30", "1 2 4", "3 2 1", "5 5 5"]


def test_four_digit_numbers_are_kept():
    assert _tidy("2026 2027 2028", "998 999 1000") == ["2026 2027 2028", "998 999 1000"]


def test_row_with_text_or_punctuation_is_kept():
    kept = ["1 2 3 and", "1 2 3.", "$1 2 3", "1, 2, 3", "1 2 3 a"]
    assert _tidy(*kept) == kept


def test_stored_text_keeps_the_margin_row():
    text = "Real sentence one.\n" + "12          13          14          15" + "\nReal sentence two."
    assert clean_stored_text(text, "va", PDF) == text
