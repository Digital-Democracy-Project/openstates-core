"""OPEN-1245: Oklahoma's pre-diff cleaner, so a re-spaced, re-wrapped or blank line is not a change.

The lines are real, from the Mac replica (2026-12-03, session 2025): HB 1782's "SECTION 1.     NEW LAW" line in its
House Committee Substitute (5 spaces) and its Floor (House) version (13 spaces), a paragraph wrapped one word
earlier in one print than the next, and SB 1778's sponsor line, where the Floor (House) text really adds a member.
"""

import difflib

import pytest

from openstates.cli.text_extract import _compare_texts, apply_prediff_cleaning
from openstates.ddp_states import state_rule_for_name
from openstates.ddp_states.ok import _clean_ok_text, clean_text

SECTION_OLD = (
    "BE IT ENACTED BY THE PEOPLE OF THE STATE OF OKLAHOMA:\n"
    "SECTION 1.     NEW LAW     A new section of law to be codified\n"
    "in the Oklahoma Statutes as Section 200 of Title 75A, unless there\n"
    "is created a duplication in numbering, reads as follows:"
)
SECTION_NEW = SECTION_OLD.replace("SECTION 1.     NEW LAW     A", "SECTION 1.             NEW LAW       A")

WRAP_OLD = (
    'Revolving Fund". The fund shall be a continuing fund, not subject to\n'
    "fiscal year limitations, and shall consist of:\n"
    "1. Monies appropriated by the Legislature."
)
WRAP_NEW = (
    'Revolving Fund". The fund shall be a continuing fund, not subject\n'
    "to fiscal year limitations, and shall consist of:\n"
    "\n"
    "1. Monies appropriated by the Legislature."
)

SPONSOR_OLD = (
    "Pugh of the Senate and Hilbert, Staires, and Hasenbeck of the House\n"
    "COMMITTEE SUBSTITUTE\n"
    "An Act relating to the Strong Readers Act;"
)
SPONSOR_NEW = SPONSOR_OLD.replace("Hasenbeck of the House", "Hasenbeck, and Caldwell (Chad) of the House").replace(
    "Staires, and", "Staires,"
)


def compare(prior, raw):
    return _compare_texts(
        prior,
        raw,
        jurisdiction_name="Oklahoma",
        is_bill=True,
        prior_media_type="application/pdf",
        cur_media_type="application/pdf",
    )


def changed(diff):
    return [line for line in diff.split("\n") if line[:1] in "+-" and line[:3] not in ("---", "+++")]


@pytest.mark.parametrize("old, new", [(SECTION_OLD, SECTION_NEW), (WRAP_OLD, WRAP_NEW)])
def test_a_re_spaced_or_re_wrapped_line_is_no_change(old, new):
    assert old != new
    assert compare(old, new) == ""


def test_the_uncleaned_comparison_did_list_those_lines():
    for old, new in ((SECTION_OLD, SECTION_NEW), (WRAP_OLD, WRAP_NEW)):
        raw = list(difflib.unified_diff(old.splitlines(), new.splitlines(), lineterm=""))
        assert changed("\n".join(raw))


def test_a_real_word_change_is_still_a_change():
    diff = changed(compare(SPONSOR_OLD, SPONSOR_NEW))
    assert len(diff) == 2
    assert diff[0].startswith("-Pugh of the Senate and Hilbert, Staires, and Hasenbeck of the House")
    assert diff[1].startswith("+Pugh of the Senate and Hilbert, Staires, Hasenbeck, and Caldwell (Chad) of the House")


def test_a_real_change_beside_a_re_spaced_line_is_the_only_change():
    diff = changed(compare(SECTION_OLD + "\nThe fund is continuing.", SECTION_NEW + "\nThe fund is not continuing."))
    assert diff == ["-The fund is continuing.", "+The fund is not continuing."]


def test_only_white_space_is_changed():
    text = "  (1)    A  person [may  not]\t do this.  \n\n   \nnext   line; and non-\nParticipating"
    cleaned = _clean_ok_text(text)
    assert cleaned == "(1) A person [may not] do this.\nnext line;\nand non-Participating"
    assert "".join(cleaned.split()) == "".join(text.split())


def test_one_sentence_per_line_and_no_empty_line():
    assert _clean_ok_text("One. Two;\n\nthree: four") == "One.\nTwo;\nthree:\nfour"
    assert _clean_ok_text("") == ""
    assert _clean_ok_text(" \n\n ") == ""


def test_the_cleaner_runs_through_the_state_file():
    assert state_rule_for_name("Oklahoma", "clean_text") is clean_text
    prior, raw = apply_prediff_cleaning(
        "a   b.  c",
        "a b.\n\nc  ",
        jurisdiction_name="Oklahoma",
        is_bill=True,
        prior_media_type="application/pdf",
        cur_media_type="application/pdf",
    )
    assert (prior, raw) == ("a b.\nc", "a b.\nc")
    same = apply_prediff_cleaning(
        "a   b",
        "a b",
        jurisdiction_name="Alaska",
        is_bill=True,
        prior_media_type="application/pdf",
        cur_media_type="application/pdf",
    )
    assert same == ("a   b", "a b")
