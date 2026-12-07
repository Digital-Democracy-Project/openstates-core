"""OPEN-1378: Florida's pre-diff cleaner collapses spacing, and drops blank lines, the bare "A bill to be entitled" line
and a bare bill number line, so a comparison shows only changed words. The lines below are real stored Florida text
lines (Mac replica): HB 1235 2024 Committee Substitute 1 (re-spaced section lines), HB 1161 2024 Enrolled (no title
line), HB 5001E 2026E (a bare bill number heading)."""

import difflib

import pytest

from openstates.cli.text_extract import _compare_texts, apply_prediff_cleaning
from openstates.ddp_states import fl, state_rule


def _compare(prior, raw, media="application/pdf"):
    return _compare_texts(
        prior, raw, jurisdiction_name="Florida", is_bill=True, prior_media_type=media, cur_media_type=media
    )


def _changed(diff):
    return [line for line in diff.split("\n") if line[:1] in ("+", "-") and line[:3] not in ("+++", "---")]


def test_the_cleaner_is_registered_for_florida_only():
    assert state_rule("fl", "clean_text") is fl.clean_text
    assert apply_prediff_cleaning(
        " a ", "b  b", jurisdiction_name="Ohio", is_bill=True, prior_media_type=None, cur_media_type="text/html"
    ) == (" a ", "b  b")


@pytest.mark.parametrize("media", ["application/pdf", "text/html"])
def test_a_respaced_line_is_not_a_change(media):
    prior = (
        "Section 1. Section 775.21, Florida Statutes, is amended to\nread:\n775.21 The Florida Sexual Predators Act.—"
    )
    raw = (
        "Section 1.       Section 775.21, Florida Statutes, is amended to\nread:\n"
        "775.21  The Florida Sexual Predators Act.—\t"
    )
    assert _changed("\n".join(difflib.unified_diff(prior.splitlines(), raw.splitlines(), lineterm=""))) != []
    assert _compare(prior, raw, media) == ""


def test_a_changed_word_next_to_respacing_still_shows():
    prior = "Section 1. Section 775.21, Florida Statutes, is amended to\nread:"
    raw = "Section 1.     Section 775.22, Florida Statutes, is amended to\nread:"
    assert _changed(_compare(prior, raw)) == [
        "-Section 1. Section 775.21, Florida Statutes, is amended to",
        "+Section 1. Section 775.22, Florida Statutes, is amended to",
    ]


def test_the_title_line_an_enrolled_print_drops_is_not_a_change():
    prior = "A bill to be entitled                      \nAn act relating to homestead exemption; creating s.\n196.092, F.S.;"
    raw = "An act relating to homestead exemption; creating s.\n196.092, F.S.;"
    assert _compare(prior, raw) == ""


def test_only_the_whole_title_line_goes():
    prior = "A bill to be entitled\nAn act"
    raw = "A bill to be entitled to a refund; providing\nAn act"
    assert _changed(_compare(prior, raw)) == ["+A bill to be entitled to a refund; providing"]


def test_a_bare_bill_number_line_is_not_a_change_but_a_line_with_more_is():
    prior = "HB 5001E\nFIXED CAPITAL OUTLAY\nHB 5001E\nSection 1."
    raw = "FIXED CAPITAL OUTLAY\nSection 1."
    assert _compare(prior, raw) == ""
    prior = "FIXED CAPITAL OUTLAY\nHB 5001E is amended"
    raw = "FIXED CAPITAL OUTLAY\nHB 5002E is amended"
    assert len(_changed(_compare(prior, raw))) == 2


def test_blank_lines_are_not_a_change():
    assert _compare("a\n\n\nb", "a\nb") == ""


def test_every_word_other_than_the_two_bare_lines_is_kept_in_order():
    text = "A bill to be entitled\nHB 5001E\n  Section 1.  An   act\n\nrelating  to x;\nHB 5001E"
    assert fl._clean_fl_text(text) == "Section 1. An act\nrelating to x;"
