"""OPEN-1263: Mississippi's comparison does not show a line that only changed its capital letters.

Ramon, 2026-12-05 (/ask-me via the PM): the comparison should stop showing capital-letters-only differences. Found by the
OPEN-1221 Mississippi LegBot sample (HB 1597's changelog listed "updated to lowercase" beside the real changes). Measured on
the Mac replica over all 1,801 stored PDF comparisons: 150 lines in 34 comparisons differ from a line of the other version
only by case. The fixtures in fixtures/open1263_ms (and open1262_ms) are whole real PDF texts from the replica (Mississippi
2026 regular session, each with the document it is compared against):
  HB 4080, "As Introduced" -> "Committee Substitute": the committee substitute re-types "SECTION 1." as "Section 1." (the
  case-only line), and really rewrites the title and adds a section (the real edits);
  SB 2408 (fixtures/open1262_ms), "As Passed the upper" -> "Approved by the Governor": "Levee Project" -> "levee project"
  across a line break (two case-only lines) and a real added clause.
"""

import collections
import difflib
import pathlib

import pytest

from openstates.cli.text_extract import _compare_texts, apply_prediff_cleaning
from openstates.ddp_states import ms

TESTS = pathlib.Path(__file__).parent / "fixtures"
HB4080 = TESTS / "open1263_ms"
SB2408 = TESTS / "open1262_ms"


def _read(folder, name):
    return (folder / name).read_text()


def _changed(diff):
    return [line for line in diff.split("\n") if line[:1] in ("+", "-") and line[:3] not in ("+++", "---")]


def _compare(prior, raw):
    return _compare_texts(
        prior, raw, jurisdiction_name="Mississippi", is_bill=True,
        prior_media_type="application/pdf", cur_media_type="application/pdf",
    )


def _plain(prior, raw):
    return "\n".join(difflib.unified_diff(prior.splitlines(), raw.splitlines(), lineterm=""))


def _squash(text):
    """The text with only the spacing rule applied (what the comparison showed before this rule)."""
    return ms._clean_ms_text(text)


def _signed_words(prior_text, raw_text):
    """Words of the prior text minus words of the new one, case folded (written independently of the cleaner)."""
    count = collections.Counter(w.casefold() for w in prior_text.split())
    count.subtract(collections.Counter(w.casefold() for w in raw_text.split()))
    return {w: n for w, n in count.items() if n}


def test_a_line_that_only_changed_case_is_not_a_changed_line():
    prior, raw = _read(HB4080, "hb4080_pdf_introduced.txt"), _read(HB4080, "hb4080_pdf_committee_substitute.txt")
    # Without the rule the re-typed "SECTION 1." line is part of the comparison (the padding is already collapsed).
    plain = _changed(_plain(_squash(prior), _squash(raw)))
    assert "-SECTION 1. (1) The Board of Supervisors of Jackson County," in plain
    assert "+Section 1. (1) The Board of Supervisors of Jackson County," in plain
    cleaned = _changed(_compare(prior, raw))
    assert "-SECTION 1. (1) The Board of Supervisors of Jackson County," not in cleaned
    assert "+Section 1. (1) The Board of Supervisors of Jackson County," not in cleaned
    # the real edits stay: the new title, the new section 1 text and the added "* * *" word
    assert "+SECTION 1. Chapter 941, Local and Private Laws of 2022, is" in cleaned
    assert "+AN ACT TO AMEND CHAPTER 941, LOCAL AND PRIVATE LAWS OF 2022," in cleaned
    assert "+1, * * * 2030." in cleaned


def test_the_case_change_across_a_line_break_goes_and_the_real_clause_stays():
    prior, raw = _read(SB2408, "sb2408_pdf_passed_upper.txt"), _read(SB2408, "sb2408_pdf_approved.txt")
    assert _changed(_compare(prior, raw)) == [
        "-years. A political subdivision may provide funding to defray the",
        "-cost to maintain the levee project.",
        "+years and shall further have the power to cede all rights of way",
        "+and levees and the maintenance, management and control thereof to",
        "+the federal government. A political subdivision may provide",
        "+funding to defray the cost to maintain the levee project.",
    ]


@pytest.mark.parametrize(
    "folder,a,b",
    [
        (HB4080, "hb4080_pdf_introduced.txt", "hb4080_pdf_committee_substitute.txt"),
        (SB2408, "sb2408_pdf_passed_upper.txt", "sb2408_pdf_approved.txt"),
    ],
)
def test_no_word_change_is_hidden_only_its_case(folder, a, b):
    # The independent check run over all 1,801 real pairs for the measurement, on the committed pairs: the case-folded
    # word difference of the comparison is the same as the one of the whole texts, so nothing but case was dropped.
    prior_text, raw_text = _read(folder, a), _read(folder, b)
    prior, raw = ms.clean_text(prior_text, raw_text, is_bill=True, prior_media_type="application/pdf", cur_media_type="application/pdf")
    changed = _changed(_compare(prior_text, raw_text))
    removed = collections.Counter(w.casefold() for line in changed if line[0] == "-" for w in line[1:].split())
    added = collections.Counter(w.casefold() for line in changed if line[0] == "+" for w in line[1:].split())
    removed.subtract(added)
    assert {w: n for w, n in removed.items() if n} == _signed_words(prior, raw)


@pytest.mark.parametrize(
    "prior,raw,expected",
    [
        ("SECTION 1. As used", "Section 1. As used", "SECTION 1. As used"),  # the prior's case is kept
        ("a fine of Twenty Thousand Dollars", "a fine of twenty thousand dollars", "a fine of Twenty Thousand Dollars"),
        ("Department", "department", "Department"),
        ("one\nSECTION 2.\nthree", "one\nSection 2.\nthree", "one\nSECTION 2.\nthree"),
    ],
)
def test_a_line_one_apart_from_a_prior_line_by_case_becomes_that_line(prior, raw, expected):
    assert ms._match_case_only_lines(prior, raw) == expected


@pytest.mark.parametrize(
    "prior,raw",
    [
        ("The board shall meet monthly.", "The board shall meet weekly."),  # another word
        ("The board shall meet monthly.", "THE BOARD SHALL MEET WEEKLY."),  # another word AND another case: still a change
        ("The board", "The  board"),  # spacing is the other rule (OPEN-1262), not this one
        ("SECTION 1.", "SECTION 1."),  # an exact line stays as it is
        ("one\ntwo", "three"),  # no counterpart at all
    ],
)
def test_everything_else_is_left_exactly_as_it_was(prior, raw):
    assert ms._match_case_only_lines(prior, raw) == raw


@pytest.mark.parametrize(
    "prior,raw",
    [
        ("Stra\u00dfe", "STRASSE"),  # casefold would equate these; they are different spellings, not capital letters
        ("STRASSE", "Stra\u00dfe"),
        ("\ufb01ne", "FINE"),  # a ligature against its letters
        ("FINE", "\ufb01ne"),
        ("caf\u00e9", "CAFE"),  # an accent is a different character
    ],
)
def test_only_capital_letters_count_not_other_spellings(prior, raw):
    assert ms._match_case_only_lines(prior, raw) == raw


def test_a_letter_whose_lower_case_has_another_length_stays_visible():
    # U+0130 (capital I with a dot) lower-cases to TWO characters ("i" and a combining dot), so a line holding it is not
    # one apart from the "i" + dot line by capital letters alone as far as this rule can tell: it stays a change.
    assert ms._match_case_only_lines("i\u0307stanbul", "\u0130stanbul") == "\u0130stanbul"


def test_a_non_ascii_letter_that_only_changed_case_still_matches():
    assert ms._match_case_only_lines("Caf\u00e9 \u00c9cole", "CAF\u00c9 \u00e9COLE") == "Caf\u00e9 \u00c9cole"


def test_an_exact_line_is_never_replaced_by_a_case_twin():
    prior = "Section 5.\nSECTION 5."
    assert ms._match_case_only_lines(prior, "SECTION 5.\nSection 5.") == "SECTION 5.\nSection 5."


def test_the_prior_side_and_the_stored_text_are_not_touched():
    prior_text, raw_text = "SECTION 1.   As used\nTwo", "Section 1.   As used\nTwo"
    prior, raw = ms.clean_text(prior_text, raw_text, is_bill=True, prior_media_type="application/pdf", cur_media_type="application/pdf")
    assert prior == "SECTION 1. As used\nTwo"  # cleaned as before (spacing), case as printed
    assert raw == prior  # the new side now matches it: no change to show
    assert raw_text == "Section 1.   As used\nTwo"  # the caller's text is a string it keeps


def test_the_rule_applies_to_mississippi_only():
    prior_text, raw_text = "SECTION 1. As used", "Section 1. As used"
    ms_prior, ms_raw = apply_prediff_cleaning(
        prior_text, raw_text, jurisdiction_name="Mississippi", is_bill=True,
        prior_media_type="application/pdf", cur_media_type="application/pdf",
    )
    assert ms_prior == ms_raw == "SECTION 1. As used"
    assert apply_prediff_cleaning(
        prior_text, raw_text, jurisdiction_name="Alaska", is_bill=True,
        prior_media_type="application/pdf", cur_media_type="application/pdf",
    ) == (prior_text, raw_text)
