"""OPEN-1262: Mississippi's pre-diff cleaner collapses a run of spaces inside a line, so a line that only changed its
padding is no longer a changed line.

Found by the OPEN-1221 Mississippi LegBot sample (dev, 2026-12-03). Measured on the Mac replica (the 619 non-empty
stored comparisons LegBot is handed): 25.9% of all changed lines were spacing-only, 18 comparisons were nothing else,
200 were mostly spacing. The fixtures in fixtures/open1262_ms are whole real PDF texts from the Mac replica (Mississippi
2026 regular session, each with the document it is compared against):
  HR 12, "As Introduced" -> "As Passed the lower": its only change is one line padded "five children:    Tretessa"
  against "five children:   Tretessa";
  SB 2408, "As Passed the upper" -> "Approved by the Governor": three list lines padded "(2)    The" against "(2)   The"
  (spacing only), one line whose only other change is the case of "Levee Project" (OPEN-1263, not touched here), and a
  real added clause.
"""

import difflib
import pathlib

import pytest

from openstates.cli.text_extract import _compare_texts
from openstates.ddp_states import ms

FIXTURES = pathlib.Path(__file__).parent / "fixtures" / "open1262_ms"


def _read(name):
    return (FIXTURES / name).read_text()


def _changed(diff):
    return [line for line in diff.split("\n") if line[:1] in ("+", "-") and line[:3] not in ("+++", "---")]


def _compare(prior, raw):
    return _compare_texts(
        prior, raw, jurisdiction_name="Mississippi", is_bill=True,
        prior_media_type="application/pdf", cur_media_type="application/pdf",
    )


def _plain(prior, raw):
    return "\n".join(difflib.unified_diff(prior.splitlines(), raw.splitlines(), lineterm=""))


def test_a_version_whose_only_change_is_padding_compares_as_unchanged():
    prior, raw = _read("hr12_pdf_introduced.txt"), _read("hr12_pdf_passed_lower.txt")
    # Without the rule the padded line is the whole comparison, and LegBot is asked to describe it.
    assert _changed(_plain(prior, raw)) == [
        "-mother of five children:    Tretessa, Catina, Charles, Bryant and",
        "+mother of five children:   Tretessa, Catina, Charles, Bryant and",
    ]
    assert _compare(prior, raw) == ""


def test_padding_changes_go_and_the_real_edits_stay():
    prior, raw = _read("sb2408_pdf_passed_upper.txt"), _read("sb2408_pdf_approved.txt")
    plain = _changed(_plain(prior, raw))
    for padded in ("-(2)    The commission", "+(2)   The commission", "-(3)    The commission", "+(4)   The authority"):
        assert any(line.startswith(padded) for line in plain), padded
    # What is left is exactly the two places where words changed: the case of "Levee Project" (OPEN-1263) and the added
    # clause; the three list lines that only changed their padding are out of it.
    assert _changed(_compare(prior, raw)) == [
        "-(5) The commission shall be authorized to maintain the Levee",
        "-Project and to contract with one or more political subdivisions",
        "+(5) The commission shall be authorized to maintain the levee",
        "+project and to contract with one or more political subdivisions",
        "-years. A political subdivision may provide funding to defray the",
        "-cost to maintain the levee project.",
        "+years and shall further have the power to cede all rights of way",
        "+and levees and the maintenance, management and control thereof to",
        "+the federal government. A political subdivision may provide",
        "+funding to defray the cost to maintain the levee project.",
    ]


@pytest.mark.parametrize(
    "line,expected",
    [
        ("SECTION 1.      As used", "SECTION 1. As used"),
        ("(b)     \"Postsecondary attainment\"", "(b) \"Postsecondary attainment\""),
        ("........................ $         165,187.00.", "........................ $ 165,187.00."),
        ("a  b   c    d", "a b c d"),
    ],
)
def test_a_run_of_spaces_between_characters_is_one_space(line, expected):
    assert ms._clean_ms_text(line) == expected


@pytest.mark.parametrize(
    "line",
    [
        "SECTION 1. As used",  # single spaces: nothing to do
        "     SECTION 1.",  # leading spaces stay as printed
        "Museum is designated.   ",  # trailing spaces stay as printed
        "a\tb",  # a tab is not a space
        "a \t b",
        "word",
    ],
)
def test_everything_else_about_a_line_stays_as_printed(line):
    assert ms._clean_ms_text(line) == line


def test_a_padded_line_that_also_changed_a_word_is_still_a_change():
    prior = "SECTION 1.      The board shall meet monthly.\nSECTION 2.   Done."
    raw = "SECTION 1.     The board shall meet weekly.\nSECTION 2.     Done."
    assert _changed(_compare(prior, raw)) == [
        "-SECTION 1. The board shall meet monthly.",
        "+SECTION 1. The board shall meet weekly.",
    ]


def test_the_rule_applies_to_mississippi_only():
    from openstates.cli.text_extract import apply_prediff_cleaning

    text = "SECTION 1.      As used"
    ms_prior, ms_raw = apply_prediff_cleaning(
        text, text, jurisdiction_name="Mississippi", is_bill=True,
        prior_media_type="application/pdf", cur_media_type="application/pdf",
    )
    assert ms_prior == ms_raw == "SECTION 1. As used"
    assert apply_prediff_cleaning(
        text, text, jurisdiction_name="Alaska", is_bill=True,
        prior_media_type="application/pdf", cur_media_type="application/pdf",
    ) == (text, text)
