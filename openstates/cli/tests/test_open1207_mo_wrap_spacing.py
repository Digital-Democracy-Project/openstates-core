"""OPEN-1207: Missouri's cleaner must not report a changed line when two printings of a bill carry the same words and
differ only in spacing, where a line wraps, or a wrap right after a hyphen. The texts below are real stored Missouri
text (HB 1840, 2026: "Senate Substitute (Senate Floor Substitute)" and "Truly Agreed and Finally Passed"; Mac replica,
2026-12-03), cut to the lines the tests need. SYNC-222: the stored comparison of that pair was 28,876 characters, so
ddp-sync wrote a changelog for no change."""

from openstates.cli.text_extract import _compare_texts, apply_prediff_cleaning
from openstates.ddp_states.mo import _clean_mo_text

# The two printings' opening lines: the Senate Substitute has runs of spaces after "Section A." and "161.412." and wraps
# at one width; the final printing has single spaces and wraps at another.
SENATE_SUBSTITUTE_OPENING = (
    "Section A.      Section 161.412, RSMo, is repealed and four\n"
    "new sections enacted in lieu thereof, to be known as sections\n"
    "161.412, 209.247, 301.287, and 650.535, to read as follows:\n"
    "161.412.    1. Subject to appropriations, the Missouri\n"
    "commission for the deaf and hard of hearing shall provide\n"
    "grants to:"
)
TRULY_AGREED_OPENING = (
    "Section A. Section 161.412, RSMo, is repealed and four new sections enacted in lieu\n"
    "thereof, to be known as sections 161.412, 209.247, 301.287, and 650.535, to read as follows:\n"
    "161.412. 1. Subject to appropriations, the Missouri commission for the deaf and hard\n"
    "of hearing shall provide grants to:"
)

# The two hyphenations of the pair: a word broken after a hyphen at the end of a line, joined in the other printing.
SENATE_SUBSTITUTE_HYPHEN = (
    "necessary to understand developmental disabilities, to de-\n"
    "escalate interactions with persons in crisis, to facilitate\n"
    "appropriate interventions, and"
)
TRULY_AGREED_HYPHEN = (
    "necessary to understand developmental disabilities,\n"
    "to de-escalate interactions with persons in crisis, to facilitate appropriate interventions,\n"
    "and"
)


def _clean(prior, raw):
    return apply_prediff_cleaning(
        prior,
        raw,
        jurisdiction_name="Missouri",
        is_bill=True,
        prior_media_type="application/pdf",
        cur_media_type="application/pdf",
    )


def _compare(prior, raw):
    return _compare_texts(
        prior,
        raw,
        jurisdiction_name="Missouri",
        is_bill=True,
        prior_media_type="application/pdf",
        cur_media_type="application/pdf",
    )


def test_the_real_opening_lines_of_the_two_printings_have_no_changed_line():
    assert _compare(SENATE_SUBSTITUTE_OPENING, TRULY_AGREED_OPENING) == ""


def test_the_real_hyphenated_wrap_of_the_two_printings_has_no_changed_line():
    assert _compare(SENATE_SUBSTITUTE_HYPHEN, TRULY_AGREED_HYPHEN) == ""


def test_without_the_cleaner_those_same_texts_do_show_changed_lines():
    # what was stored for HB 1840 (SYNC-222): the line diff of the raw text
    import difflib

    raw = list(difflib.unified_diff(SENATE_SUBSTITUTE_OPENING.splitlines(), TRULY_AGREED_OPENING.splitlines()))
    assert any(line.startswith(("-", "+")) and not line.startswith(("---", "+++")) for line in raw)


def test_identical_printings_still_compare_empty():
    # HB 3010 and SB 1142: pairs with the same text were skipped before and still are
    assert _compare(TRULY_AGREED_OPENING, TRULY_AGREED_OPENING) == ""


def test_a_real_word_change_next_to_a_hyphen_still_shows():
    changed = TRULY_AGREED_HYPHEN.replace("de-escalate", "de-emphasize")
    diff = _compare(SENATE_SUBSTITUTE_HYPHEN, changed)
    assert "-" in diff and "de-emphasize" in diff


def test_a_changed_number_in_a_section_reference_still_shows():
    changed = TRULY_AGREED_OPENING.replace("161.412, 209.247", "161.412, 209.248")
    assert _compare(SENATE_SUBSTITUTE_OPENING, changed) != ""


def test_each_sentence_is_one_line_and_a_spaced_dash_is_left_alone():
    assert _clean_mo_text("one - two.  Three;\nfour: five") == "one - two.\nThree;\nfour:\nfive"


def test_the_space_after_a_hyphen_or_slash_is_dropped_wherever_it_sits():
    # a spacing normalisation of the comparison text (Nebraska's rule, shared in _text.py), not a wrap detector
    assert _clean_mo_text("a de- escalate and and/ or b") == "a de-escalate and and/or b"


def test_only_the_comparison_text_changes_never_the_input():
    prior, raw = _clean(SENATE_SUBSTITUTE_OPENING, TRULY_AGREED_OPENING)
    assert prior == raw
    assert "      " in SENATE_SUBSTITUTE_OPENING  # the stored text keeps its runs of spaces


def test_another_state_is_not_cleaned_by_the_missouri_rule():
    prior, raw = apply_prediff_cleaning(
        "a  b\nc",
        "a b c",
        jurisdiction_name="Oklahoma",
        is_bill=True,
        prior_media_type="application/pdf",
        cur_media_type="application/pdf",
    )
    assert (prior, raw) == ("a  b\nc", "a b c")


def test_the_whole_real_hb1840_pair_has_no_changed_line():
    # SYNC-222: the complete stored text of the two printings (HB 1840, 2026, 14 KB each), not an excerpt
    import os

    folder = os.path.join(os.path.dirname(__file__), "data")
    with open(os.path.join(folder, "mo_hb1840_senate_substitute.txt")) as f:
        prior = f.read()
    with open(os.path.join(folder, "mo_hb1840_truly_agreed.txt")) as f:
        raw = f.read()
    assert prior != raw and prior.split() != raw.split()  # they do differ: spacing, wraps and two hyphenations
    assert _compare(prior, raw) == ""
