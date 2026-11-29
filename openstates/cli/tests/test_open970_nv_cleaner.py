"""OPEN-970: Nevada's pre-diff cleaner drops the Enrolled title page, the Legislative Counsel's Digest, the
EXPLANATION and enacting lines, the page footers and indentation.

The fixtures in fixtures/open970_nv are whole real stored texts from the Mac replica (Nevada, 36th Special Session
2025), each "As Introduced" text with the "As Enrolled" text it was compared against: SB 7 (the bill whose changelog
invented two removals), AR 2 (a resolution) and SJR 1 (a joint resolution with a digest).
"""

import collections
import difflib
import pathlib

import pytest

from openstates.cli.text_extract import _compare_texts, apply_prediff_cleaning
from openstates.ddp_states import nv, state_rule

FIXTURES = pathlib.Path(__file__).parent / "fixtures" / "open970_nv"


def _read(name):
    return (FIXTURES / name).read_text()


def _changed_lines(diff):
    return [line for line in diff.split("\n") if line[:1] in ("+", "-") and line[:3] not in ("+++", "---")]


def _plain(prior, raw):
    return "\n".join(difflib.unified_diff(prior.splitlines(), raw.splitlines(), lineterm=""))


def _compare(prior, raw):
    return _compare_texts(
        prior,
        raw,
        jurisdiction_name="Nevada",
        is_bill=True,
        prior_media_type="application/pdf",
        cur_media_type="application/pdf",
    )


def _net_words(diff):
    minus = collections.Counter(w for line in _changed_lines(diff) if line[0] == "-" for w in line[1:].split())
    plus = collections.Counter(w for line in _changed_lines(diff) if line[0] == "+" for w in line[1:].split())
    return minus - plus, plus - minus


def test_sb7_enrolled_no_longer_shows_the_title_page_digest_explanation_and_footers():
    prior, raw = _read("sb7_introduced.txt"), _read("sb7_enrolled.txt")
    plain = _plain(prior, raw)
    # Without the cleaner the printed front matter and footers are added lines, and the whole bill is re-indented.
    for marker in (
        "+Legislative Counsel’s Digest:",
        "EXPLANATION",
        "DO ENACT AS FOLLOWS",
        "36th Special Session (2025)",
    ):
        assert any(marker in line for line in _changed_lines(plain)), marker
    assert len(_changed_lines(plain)) == 141
    cleaned = _compare(prior, raw)
    changed = _changed_lines(cleaned)
    for marker in (
        "Senate Bill No. 7",
        "CHAPTER",
        "Digest",
        "EXPLANATION",
        "DO ENACT",
        "Special Session",
        "–2–",
        "~~~",
    ):
        assert not any(marker in line for line in changed), marker
    # What is left is subsection 11 of NRS 617.455, which the page break re-wrapped; no word is removed or added
    # beyond the hyphen the wrap split ("third-" / "party" against "third-party").
    assert 0 < len(changed) < 40
    removed, added = _net_words(cleaned)
    assert set(removed) <= {"third-", "party"} and set(added) <= {"third-party"}


def test_a_resolution_with_only_a_title_page_compares_as_unchanged():
    prior, raw = _read("ar2_introduced.txt"), _read("ar2_enrolled.txt")
    assert len(_changed_lines(_plain(prior, raw))) == 19
    assert _compare(prior, raw) == ""


def test_a_joint_resolution_digest_is_dropped_from_both_sides():
    prior, raw = _read("sjr1_introduced.txt"), _read("sjr1_enrolled.txt")
    assert "Legislative Counsel’s Digest:" in raw and "Legislative Counsel’s Digest:" not in prior
    assert "The Nevada Constitution requires all elections" in prior  # the digest is in the introduced text too
    assert _compare(prior, raw) == ""


def test_a_real_edit_is_all_that_is_left():
    prior, raw = _read("sb7_introduced.txt"), _read("sb7_enrolled.txt")
    edited = raw.replace("claims filed on or before the effective date of", "claims filed after the effective date of")
    assert edited != raw
    removed, added = _net_words(_compare(prior, edited))
    assert {"on", "or", "before"} <= set(removed) and "after" in added


@pytest.mark.parametrize(
    "line",
    [
        "   -                                           36th Special Session (2025)",
        "-  36th Special Session (2025)",
        "– 83rd Session (2025) –",
        "                                   –2–",
        "-12-",
        "                             20   ~~~~~   25",
    ],
)
def test_the_page_footer_shapes_are_dropped(line):
    assert nv._clean_nv_text(f"Sec. 5. A.\n{line}\nSec. 6. B.") == "Sec. 5. A.\nSec. 6. B."


@pytest.mark.parametrize(
    "line",
    [
        "Sec. 2. The 36th Special Session (2025) of the Legislature",
        "36th Special Session (2025) applies",
        "-2- of this section",
        "The sum of -2-",
        "20 ~~~~~ 25 more",
        "Session (2025)",
        "5 ~~ 6",
        "2-3",
    ],
)
def test_close_shapes_are_kept(line):
    assert nv._clean_nv_text(f"Sec. 5. A.\n{line}\nSec. 6. B.") == f"Sec. 5. A.\n{line}\nSec. 6. B."


def test_indentation_and_blank_lines_go_and_every_word_stays():
    text = "Section 1. A\n\n      (a) one   two\n\t(b) three\n \n"
    assert nv._clean_nv_text(text) == "Section 1. A\n(a) one two\n(b) three"


def test_a_bill_with_no_digest_is_not_cut():
    text = "Section 1. There is hereby appropriated\nSec. 2. More."
    assert nv._clean_nv_text(text) == text
    text = "Sec. 1.5. There is hereby appropriated\nSec. 2. More."
    assert nv._clean_nv_text(text) == text
    text = "WHEREAS, the legislature finds that x;\nRESOLVED, That y."
    assert nv._clean_nv_text(text) == text
    text = "RESOLVED BY THE SENATE OF THE STATE OF NEVADA, That z."
    assert nv._clean_nv_text(text) == text


def test_an_unmarked_digest_goes_up_to_the_first_section_one():
    text = (
        "Existing law provides for x.\nSection 1 of this bill adds y.\nSection 1.5 of this bill adds z.\n"
        "Section 1. NRS 1 is amended.\nSec. 2. Section 1 of this act applies."
    )
    assert nv._clean_nv_text(text) == "Section 1. NRS 1 is amended.\nSec. 2. Section 1 of this act applies."
    # a digest that opens with a "Section N of this bill" line is a digest, not a body
    assert nv._clean_nv_text("Section 2 of this bill adds y.\nSection 1. NRS 1.") == "Section 1. NRS 1."
    # pre-section text that is not a digest (it never says "this bill") is body and stays
    text = "SHORT TITLE\nA heading the site prints before the first section.\nSection 1. NRS 1 is amended."
    assert nv._clean_nv_text(text) == text
    assert nv._clean_nv_text("Existing law x. This Bill adds y.\nSection 1. NRS 1.") == "Section 1. NRS 1."
    assert nv._clean_nv_text("This joint resolution amends x.\nRESOLVED BY THE SENATE, That y.") == (
        "RESOLVED BY THE SENATE, That y."
    )
    # no body-start line at all: nothing is guessed
    text = "Existing law provides for x.\nSection 2 of this bill adds y."
    assert nv._clean_nv_text(text) == text


def test_a_title_page_without_an_enacting_clause_or_resolved_line_is_kept():
    text = "   Senate Bill No. 9–Senator X\n   CHAPTER..........\nAN ACT relating to x.\nSection 1. A."
    assert (
        nv._clean_nv_text(text)
        == "Senate Bill No. 9–Senator X\nCHAPTER..........\nAN ACT relating to x.\nSection 1. A."
    )


def test_an_enrolled_bill_is_cut_at_the_enacting_clause():
    text = (
        "      Senate Bill No. 9–Senator X\n\n   CHAPTER..........\nAN ACT relating to x.\n"
        "Legislative Counsel’s Digest:\n     Existing law RESOLVED nothing.\n\n EXPLANATION – Matter in bolded italics\n\n"
        "   THE PEOPLE OF THE STATE OF NEVADA, REPRESENTED IN\n      SENATE AND ASSEMBLY, DO ENACT AS FOLLOWS:\n\n"
        "    Section 1. NRS 1 is amended.\n    Sec. 2. B.\n"
    )
    assert nv._clean_nv_text(text) == "Section 1. NRS 1 is amended.\nSec. 2. B."


def test_the_whereas_clauses_of_an_enrolled_resolution_stay():
    text = (
        "   Assembly Concurrent Resolution No. 9–Committee\n   FILE NUMBER..........\nASSEMBLY CONCURRENT RESOLUTION—x.\n\n"
        "    WHEREAS, the legislature finds x; and\n    RESOLVED BY THE ASSEMBLY, That y."
    )
    assert nv._clean_nv_text(text) == "WHEREAS, the legislature finds x; and\nRESOLVED BY THE ASSEMBLY, That y."


def test_the_cleaner_runs_through_the_state_file_for_nevada_only():
    text = "Existing law x. This bill y.\nSection 1. Body.\n   –2–\n"
    prior, raw = apply_prediff_cleaning(
        text,
        text,
        jurisdiction_name="Nevada",
        is_bill=True,
        prior_media_type="application/pdf",
        cur_media_type="application/pdf",
    )
    assert prior == raw == "Section 1. Body."
    other = apply_prediff_cleaning(
        text,
        text,
        jurisdiction_name="Alaska",
        is_bill=True,
        prior_media_type="application/pdf",
        cur_media_type="application/pdf",
    )
    assert other == (text, text)
    assert state_rule("nv", "clean_text") is nv.clean_text
