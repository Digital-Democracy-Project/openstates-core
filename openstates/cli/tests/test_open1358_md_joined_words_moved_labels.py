"""OPEN-1358: Maryland's cleaner must not report as changed a block of lines that only differs in spacing (two words
run together in one printing) or in where a paragraph label sits.

The fixtures are the real raw text of HB 1532 (2026), cut from the stored Enrolled and Chapter 353 documents (Mac
replica, 2026-12-07) around the seven places the stored comparison listed: 7-207(b)(3), 7-232 (two places and the
"AND C." list), 7-207's "A." to "J." list, 7-322 and 7-224 / 7-225. Whole, the stored Enrolled to Chapter comparison had
18 changed lines (9.0k characters), every one of them this.
"""

from pathlib import Path

from openstates.cli.text_extract import _compare_texts
from openstates.ddp_states.md import _clean_md_text, match_md_spacing_and_moved_labels

FIXTURES = Path(__file__).parent / "fixtures"
ENROLLED = (FIXTURES / "md_hb1532_enrolled_excerpts.txt").read_text()
CHAPTER = (FIXTURES / "md_hb1532_chapter353_excerpts.txt").read_text()


def _compare(prior, raw):
    return _compare_texts(
        prior,
        raw,
        jurisdiction_name="Maryland",
        is_bill=True,
        prior_media_type="application/pdf",
        cur_media_type="application/pdf",
    )


def _changed(diff):
    return [line for line in diff.split("\n") if line[:1] in "+-" and line[:3] not in ("+++", "---")]


def _lines(*texts):
    return "\n".join(texts)


def test_the_real_hb1532_excerpts_carry_the_artifacts_and_compare_empty():
    # the evidence in the ticket is in the text (joined words in one printing, a label in another place) ...
    joined = " ".join((ENROLLED + CHAPTER).split())
    for word in ("DISTRICTENERGY", "DUPLICATIVEINTERCONNECTION", "SITEBACKUP", "C.THE STATUS", "I.A REVIEW"):
        assert word in joined
    # ... the cleaner without the pairing step left them as changed lines ...
    prior, raw = _clean_md_text(ENROLLED), _clean_md_text(CHAPTER)
    assert len(_changed(_compare_unpaired(prior, raw))) == 18
    # ... and the comparison is now empty
    assert _compare(ENROLLED, CHAPTER) == ""


def _compare_unpaired(prior, raw):
    import difflib

    return "\n".join(difflib.unified_diff(prior.splitlines(), raw.splitlines(), lineterm=""))


def test_a_real_change_next_to_the_artifacts_still_shows_and_only_it():
    changed = CHAPTER.replace("ON OR BEFORE JULY 1, 2028", "ON OR BEFORE JULY 1, 2029", 1)
    assert changed != CHAPTER
    diff = _compare(ENROLLED, changed)
    lines = _changed(diff)
    assert len(lines) == 2
    assert "2028" in lines[0] and lines[0][0] == "-"
    assert "2029" in lines[1] and lines[1][0] == "+"


def test_a_dropped_word_in_a_joined_word_line_still_shows():
    changed = CHAPTER.replace("UNDERGROUND", "", 1)
    assert changed != CHAPTER
    lines = _changed(_compare(ENROLLED, changed))
    assert len(lines) == 2 and "UNDERGROUND" in lines[0] and "UNDERGROUND" not in lines[1]


def test_joined_words_are_the_same_text():
    prior, raw = "(B) “DISTRICT ENERGY SYSTEM” MEANS AN ASSET.", "(B) “DISTRICTENERGY SYSTEM” MEANS AN ASSET."
    assert _compare(prior, raw) == ""


def test_a_label_moved_inside_the_line_is_the_same_text():
    prior = "(ii) For construction related to an existing [overhead] transmission line THAT IS DESIGNED, the Commission may waive it."
    raw = "For construction related to an existing [overhead] transmission (ii) line THAT IS DESIGNED, the Commission may waive it."
    assert _compare(prior, raw) == ""


def test_a_label_moved_to_the_next_line_is_the_same_text():
    prior = "H.\nTHE IMPACT OF THE PROJECT;\nI.\nA REVIEW OF ANY RELEVANT INFORMATION;"
    raw = "H.\nTHE IMPACT OF THE PROJECT;\nI.A REVIEW OF ANY RELEVANT INFORMATION;"
    assert _compare(prior, raw) == ""


def test_a_renumbered_label_is_still_a_change():
    # the same words, "(ii)" became "(iii)": the labels are not the same set, so it is not a moved label
    prior = "(ii) For construction related to an existing transmission line, the Commission may waive it."
    raw = "(iii) For construction related to an existing transmission line, the Commission may waive it."
    assert _changed(_compare(prior, raw)) == [
        "-(ii) For construction related to an existing transmission line, the Commission may waive it.",
        "+(iii) For construction related to an existing transmission line, the Commission may waive it.",
    ]


def test_two_labels_that_swap_places_are_still_a_change():
    # pm-review: the same labels in another order name other provisions
    prior = "(a) THE BOARD SHALL APPLY IT.\n(b) THE BOARD SHALL NOT APPLY IT."
    raw = "(b) THE BOARD SHALL APPLY IT.\n(a) THE BOARD SHALL NOT APPLY IT."
    assert len(_changed(_compare(prior, raw))) == 4


def test_a_label_that_is_on_one_side_only_is_still_a_change():
    prior = "(ii) For construction related to an existing transmission line, the Commission may waive it."
    raw = "For construction related to an existing transmission line, the Commission may waive it."
    assert len(_changed(_compare(prior, raw))) == 2


def test_a_moved_word_is_still_a_change():
    # same letters, different order of the words: not spacing, not a label
    prior = "THE COMMISSION MAY WAIVE THE REQUIREMENT FOR GOOD CAUSE."
    raw = "THE REQUIREMENT MAY WAIVE THE COMMISSION FOR GOOD CAUSE."
    assert len(_changed(_compare(prior, raw))) == 2


def test_only_the_lines_that_pair_change_and_the_order_is_kept():
    prior = _lines("(1) ONE ARTICLE.", "(2) ON SITE BACKUP POWER.", "(3) A REAL WORD HERE.")
    raw = _lines("(1) ONE ARTICLE.", "(2) ONSITE BACKUP POWER.", "(3) A DIFFERENT WORD HERE.")
    assert match_md_spacing_and_moved_labels(prior, raw).split("\n") == [
        "(1) ONE ARTICLE.",
        "(2) ONSITE BACKUP POWER.",
        "(3) A REAL WORD HERE.",
    ]


def test_an_identical_pair_and_an_empty_block_are_left_alone():
    assert match_md_spacing_and_moved_labels("A.\nB.", "A.\nB.") == "A.\nB."
    assert match_md_spacing_and_moved_labels("A WORD.", "") == "A WORD."
    assert match_md_spacing_and_moved_labels("", "A WORD.") == ""
