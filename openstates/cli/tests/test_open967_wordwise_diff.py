"""OPEN-967: the stored comparison can ignore line wrapping and show each change at word level.

`recompute-diff-order --wordwise` (a dry run, OPEN-282's method) compares word by word. The texts below are written by
hand in the shape of the pairs in the ticket (Hawaii SB 1520, HB 549, HB 754 and the Idaho S 1359 control); they are
not the legislature's text. The real pairs go through the dry run on the replica.
"""

import difflib
from types import SimpleNamespace

from click.testing import CliRunner

from openstates.cli.text_extract import (
    _compare_texts,
    _word_diff,
    recompute_diff_order,
    recomputed_diffs_for_documents,
)

# SB 1520 shape: the House draft keeps the right but the paragraph is wrapped at a different width.
SB1520_OLD = (
    "SECTION 2. A supporting person shall have the right to be\n"
    "present at any interview of the minor, to speak on the\n"
    "minor's behalf, and to receive notice of every hearing\n"
    "concerning the minor.\n"
)
SB1520_NEW = (
    "SECTION 2. A supporting person shall have the right to be present at any\n"
    "interview of the minor, to speak on the minor's behalf, and to receive\n"
    "notice of every hearing concerning the minor.\n"
)

# HB 549 shape: a re-wrap plus a few words changed.
HB549_OLD = (
    "The department shall report to the legislature no later than twenty\n"
    "days before the convening of each regular session on the\n"
    "status of the program.\n"
)
HB549_NEW = (
    "The department shall report to the legislature no later than thirty days before the\n"
    "convening of each regular session on the status of the program.\n"
)

# Idaho S 1359 shape: a whole sentence is removed and the paragraph is re-flowed.
ID1359_OLD = (
    "Operators shall post the limits at every kiosk. Operators shall not use alternative\n"
    "methods, including affiliated kiosks, or over-the-counter transactions, to evade or\n"
    "exceed the limits. The commission shall enforce this section.\n"
)
ID1359_NEW = (
    "Operators shall post the limits at every kiosk. The commission shall\n"
    "enforce this section.\n"
)


def line_diff(old, new):
    return "\n".join(difflib.unified_diff(old.splitlines(), new.splitlines(), lineterm=""))


def compare(old, new, wordwise=True):
    return _compare_texts(
        old,
        new,
        jurisdiction_name="Hawaii",
        is_bill=True,
        prior_media_type="application/pdf",
        cur_media_type="application/pdf",
        wordwise=wordwise,
    )


HEADER = ["--- words", "+++ words"]  # OPEN-971: the marker, read exactly by the website


def hunks(diff):
    """The comparison without its two marker lines (checked here, so every test below also pins them)."""
    lines = diff.splitlines()
    assert lines[:2] == HEADER
    return lines[2:]


def changed_lines(diff):
    return [ln for ln in hunks(diff) if ln[:1] in "+-"]


def test_a_re_wrapped_paragraph_is_no_change():
    # the line diff calls every line changed; the word diff says nothing changed
    assert line_diff(SB1520_OLD, SB1520_NEW) != ""
    assert compare(SB1520_OLD, SB1520_NEW) == ""


def test_the_right_the_next_draft_keeps_is_not_reported_removed():
    diff = compare(SB1520_OLD, SB1520_NEW)
    assert "supporting person" not in diff
    # while the line diff does print it as a removed line
    assert "-SECTION 2. A supporting person" in line_diff(SB1520_OLD, SB1520_NEW)


def test_a_few_changed_words_show_as_those_words_only():
    diff = compare(HB549_OLD, HB549_NEW)
    assert changed_lines(diff) == ["-twenty", "+thirty"]
    assert hunks(diff)[0].startswith("@@ -")


def test_a_removed_sentence_is_shown_as_removed():
    removed = [ln for ln in changed_lines(compare(ID1359_OLD, ID1359_NEW)) if ln.startswith("-")]
    assert len(removed) == 1
    assert removed[0].startswith("-Operators shall not use alternative methods, including affiliated kiosks")
    assert removed[0].endswith("to evade or exceed the limits.")
    assert [ln for ln in changed_lines(compare(ID1359_OLD, ID1359_NEW)) if ln.startswith("+")] == []


def test_an_added_word_is_a_plus_line_only():
    assert changed_lines(compare("one two three", "one two extra three")) == ["+extra"]


def test_a_changed_number_is_not_hidden_by_repeated_words():
    # 600 words that are mostly the same few words: with SequenceMatcher's default junk heuristic the common words
    # are ignored and the match falls apart, so the one real change would come with a pile of noise
    body = " ".join(["the department shall pay the amount"] * 100)
    old = f"{body} 5 {body}"
    new = f"{body} 6 {body}"
    assert changed_lines(compare(old, new)) == ["-5", "+6"]


def test_context_is_eight_words_each_side():
    old = " ".join(f"w{i}" for i in range(100))
    new = old.replace("w50", "X50")
    diff = hunks(compare(old, new))
    assert diff[0] == "@@ -43,17 +43,17 @@"
    assert diff[1] == " w42 w43 w44 w45 w46 w47 w48 w49"
    assert diff[2:4] == ["-w50", "+X50"]
    assert diff[4] == " w51 w52 w53 w54 w55 w56 w57 w58"


def test_far_apart_changes_are_two_hunks():
    old = " ".join(f"w{i}" for i in range(200))
    new = old.replace("w20", "A").replace("w180", "B")
    assert sum(1 for ln in hunks(compare(old, new)) if ln.startswith("@@")) == 2


def test_header_of_a_side_with_no_words_matches_unified_diff():
    # same convention as difflib.unified_diff: a side with no lines starts at 0
    assert hunks(compare("", "one two")) == ["@@ -0,0 +1,2 @@", "+one two"]
    assert hunks(compare("one two", "")) == ["@@ -1,2 +0,0 @@", "-one two"]
    assert line_diff("", "one two\n").splitlines()[2] == "@@ -0,0 +1 @@"


def test_an_insert_at_the_very_top_and_very_end():
    assert hunks(compare("b c", "a b c")) == ["@@ -1,2 +1,3 @@", "+a", " b c"]
    assert hunks(compare("a b", "a b c")) == ["@@ -1,2 +1,3 @@", " a b", "+c"]


def test_word_diff_of_identical_words_is_empty_string():
    assert _word_diff("a b\nc", "a   b c\n") == ""


def test_the_line_diff_is_still_the_default():
    assert compare(HB549_OLD, HB549_NEW, wordwise=False) == line_diff(HB549_OLD, HB549_NEW)
    assert _compare_texts(
        HB549_OLD,
        HB549_NEW,
        jurisdiction_name="Hawaii",
        is_bill=True,
        prior_media_type=None,
        cur_media_type="application/pdf",
    ) == line_diff(HB549_OLD, HB549_NEW)


def _doc(i, note, text, diff, date="2026-01-01"):
    return SimpleNamespace(
        id=i,
        version_note=note,
        version_date=date,
        media_type="application/pdf",
        source_url=f"https://example.test/{i}.pdf",
        raw_text=text,
        is_error=False,
        diff_from_previous_version=diff,
        diff_baseline_id=None,
    )


def _recompute(docs, **kw):
    return recomputed_diffs_for_documents(
        docs, jurisdiction_name="Hawaii", is_bill=True, bill_identifier="HB 549", **kw
    )


def test_recompute_takes_the_word_diff_only_when_asked():
    stored = line_diff(HB549_OLD, HB549_NEW)
    docs = [
        _doc(1, "Introduced", HB549_OLD, None, "2026-01-01"),
        _doc(2, "House Draft 1", HB549_NEW, stored, "2026-02-01"),
    ]
    # as stored, the line diff is reproduced
    assert _recompute(docs)["changed"] == []
    # asked for word by word, the stored line diff is replaced by the short one
    changed = _recompute(docs, wordwise=True)["changed"]
    assert [(d.id, changed_lines(new)) for d, new in changed] == [(2, ["-twenty", "+thirty"])]


def test_recompute_wordwise_makes_a_re_wrap_only_pair_empty():
    stored = line_diff(SB1520_OLD, SB1520_NEW)
    docs = [_doc(1, "Introduced", SB1520_OLD, None, "2026-01-01"), _doc(2, "House Draft 1", SB1520_NEW, stored, "2026-02-01")]
    assert [(d.id, new) for d, new in _recompute(docs, wordwise=True)["changed"]] == [(2, "")]


def test_the_command_refuses_wordwise_with_the_options_that_leave_comparisons_alone():
    for other in ("--flags-only", "--baseline-only"):
        result = CliRunner().invoke(recompute_diff_order, ["hi", "--wordwise", other])
        assert result.exit_code != 0
        assert "--wordwise changes the comparisons" in result.output


def test_the_command_will_not_commit_a_word_diff_for_a_state_that_is_off():
    # OPEN-971: refused before it opens the database, so nothing can be written
    result = CliRunner().invoke(recompute_diff_order, ["hi", "--wordwise", "--commit"])
    assert result.exit_code != 0
    assert "WORDWISE_DIFF is off" in result.output
