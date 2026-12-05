"""OPEN-1311: Mississippi's comparison does not show a block of lines that only re-wraps the same words.

Ramon, 2026-12-05 (/ask-me via the PM): the comparison should stop showing re-wrapped lines. The PDF text is hard-wrapped,
so a word added early in a paragraph moves the line breaks after it. Measured on the Mac replica over all 1,801 stored PDF
comparisons: 43 changed blocks in 38 comparisons carry exactly the same words in the same order and differ only in where
the lines break (353 of 134,941 changed lines). The fixtures in fixtures/open1311_ms are whole real PDF texts from the
replica (Mississippi 2026 regular session, each with the document it is compared against):
  HB 1492, "Committee Substitute" -> "Approved by the Governor": the definition of "Solar power facility" is five lines
  that break differently ("a device" / "or structure" against "a" / "device or structure"), same words; and a real edit at
  the end of the bill ("... and shall stand repealed on June 30, 2026").
"""

import collections
import difflib
import pathlib

import pytest

from openstates.cli.text_extract import _compare_texts, apply_prediff_cleaning
from openstates.ddp_states import ms

FIXTURES = pathlib.Path(__file__).parent / "fixtures" / "open1311_ms"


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


def _signed_words(lines):
    """Words of the removed lines minus words of the added lines (written independently of the cleaner)."""
    count = collections.Counter()
    for line in lines:
        for word in line[1:].split():
            count[word] += 1 if line[0] == "+" else -1
    return {w: n for w, n in count.items() if n}


PRIOR = _read("hb1492_pdf_committee_substitute.txt")
RAW = _read("hb1492_pdf_approved.txt")


def test_a_paragraph_that_only_broke_its_lines_differently_is_not_a_changed_block():
    # Without the rule the five-line definition is removed and added again, words unchanged.
    plain = _changed(_plain(ms._clean_ms_text(PRIOR), ms._clean_ms_text(RAW)))
    assert "-(e) (i) \"Solar power facility\" means, collectively, a device" in plain
    assert "+(e) (i) \"Solar power facility\" means, collectively, a" in plain
    assert len(plain) == 12  # five lines out, five lines in, and the two lines of the real edit
    # With it only the real edit is left.
    assert _changed(_compare(PRIOR, RAW)) == [
        "-and after July 1, 2026.",
        "+and after July 1, 2026, and shall stand repealed on June 30, 2026.",
    ]


def test_no_word_change_is_hidden_the_word_difference_is_the_texts_own():
    # The check run over all 1,801 real pairs for the measurement, on the committed pair, with the spacing rule applied to
    # both sides as the comparison does: the words the comparison removes and adds are the words the texts differ by.
    prior, raw = ms.clean_text(PRIOR, RAW, is_bill=True, prior_media_type="application/pdf", cur_media_type="application/pdf")
    whole = _signed_words(["-" + line for line in prior.split("\n")] + ["+" + line for line in raw.split("\n")])
    assert _signed_words(_changed(_compare(PRIOR, RAW))) == whole


@pytest.mark.parametrize(
    "prior,raw",
    [
        # the line break moves
        ("it shall take effect and be in force from and\nafter July 1, 2026.", "it shall take effect and be in force from\nand after July 1, 2026."),
        # two lines become three
        ("one two three four\nfive six seven eight", "one two three\nfour five six\nseven eight"),
        # three lines become one
        ("one two\nthree four\nfive six", "one two three four five six"),
        # the break moves in a block with unchanged lines around it
        ("before\none two\nthree four\nafter", "before\none\ntwo three four\nafter"),
    ],
)
def test_the_same_words_in_the_same_order_are_a_rewrap(prior, raw):
    prior = prior.replace("\\\n", "\n")
    raw = raw.replace("\\\n", "\n")
    assert ms._match_rewrapped_blocks(prior, raw) == prior


@pytest.mark.parametrize(
    "prior,raw",
    [
        ("one two three\nfour five", "one two three\nfour six"),  # another word
        ("one two three\nfour five", "one two\nthree four five six"),  # a word added while the breaks moved
        ("one two three four", "one two four three"),  # the same words in another order
        ("one two three\nfour five", "one two\nthree four"),  # a word dropped
        ("the superintend-\nent of schools", "the superintendent\nof schools"),  # a hyphenated word broken at the line end
        ("one two\nthree", "one two\nthree"),  # nothing changed: nothing to do
        ("one", "two"),
    ],
)
def test_anything_that_is_not_only_a_rewrap_is_left_exactly_as_it_was(prior, raw):
    prior = prior.replace("\\\n", "\n")
    raw = raw.replace("\\\n", "\n")
    assert ms._match_rewrapped_blocks(prior, raw) == raw


def test_a_rewrap_next_to_a_real_edit_in_the_same_text_keeps_the_real_edit_and_hides_only_the_rewrap():
    prior = "A one two\nthree four\nB keep this line\nC five six seven\nD end"
    raw = "A one\ntwo three four\nB keep this line\nC five six eight\nD end"
    assert ms._match_rewrapped_blocks(prior, raw) == "A one two\nthree four\nB keep this line\nC five six eight\nD end"


def test_a_blank_line_moved_inside_a_block_was_never_shown_and_still_is_not():
    # The cleaner drops blank lines before this rule runs (OPEN-949: a blank line added, removed or moved is not a word), so
    # a paragraph separator can neither be hidden nor revealed by it: only the words and where they break are compared.
    prior_text = "one two\nthree four\n\nfive six"
    raw_text = "one\ntwo three four five\n\n\nsix"
    assert _changed(_compare(prior_text, raw_text)) == []
    # the same blank-line-only change, with the words in another order: still a change
    assert _changed(_compare(prior_text, "one\ntwo three five four\n\n\nsix")) != []


def test_the_prior_side_and_the_stored_text_are_not_touched():
    prior_text, raw_text = "one two\nthree four", "one\ntwo three four"
    prior, raw = ms.clean_text(prior_text, raw_text, is_bill=True, prior_media_type="application/pdf", cur_media_type="application/pdf")
    assert prior == "one two\nthree four"
    assert raw == prior
    assert raw_text == "one\ntwo three four"


def test_the_rule_applies_to_mississippi_only():
    prior_text, raw_text = "one two\nthree four", "one\ntwo three four"
    ms_prior, ms_raw = apply_prediff_cleaning(
        prior_text, raw_text, jurisdiction_name="Mississippi", is_bill=True,
        prior_media_type="application/pdf", cur_media_type="application/pdf",
    )
    assert ms_prior == ms_raw
    assert apply_prediff_cleaning(
        prior_text, raw_text, jurisdiction_name="Alaska", is_bill=True,
        prior_media_type="application/pdf", cur_media_type="application/pdf",
    ) == (prior_text, raw_text)
