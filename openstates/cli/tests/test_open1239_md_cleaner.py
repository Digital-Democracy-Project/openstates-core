"""OPEN-1239: Maryland's cleaner must not report as changed what a Maryland printing repeats or moves: spacing, blank
lines, the running "HOUSE BILL n" line, page numbers, the chapter law's cover and the Annotated Code citation lines.
The three texts in data/ are real stored Maryland text, whole (HB 300, 2026 session: "Introduced (First Reader)",
"Engrossed (Third Reader)" and "Chapter 374"; Mac replica, 2026-12-03). OPEN-1224 measured the stored comparisons of
all 2,379 Maryland versions: 45.0% of the changed lines were spacing alone, 23.1% blank lines, 6.1% the moving bill
number, 4.9% the Code citation lines."""

import ast
import difflib
import inspect
import os

from openstates.cli.text_extract import _compare_texts, apply_prediff_cleaning
from openstates.ddp_states import md
from openstates.ddp_states.md import _clean_md_text

DATA = os.path.join(os.path.dirname(__file__), "data")


def _read(name):
    with open(os.path.join(DATA, name), newline="") as f:
        return f.read()


INTRODUCED = _read("md_hb300_introduced.txt")
ENGROSSED = _read("md_hb300_engrossed.txt")
CHAPTER = _read("md_hb300_chapter374.txt")


def _compare(prior, raw, state="Maryland"):
    return _compare_texts(
        prior,
        raw,
        jurisdiction_name=state,
        is_bill=True,
        prior_media_type="application/pdf",
        cur_media_type="application/pdf",
    )


def _changed(diff):
    return [x for x in diff.split("\n") if x.startswith(("+", "-")) and not x.startswith(("+++", "---"))]


# ── the real HB 300 texts ────────────────────────────────────────────────────────────────────────────────────────────


def test_the_stored_comparison_of_the_first_two_printings_was_only_spacing_and_a_moved_header():
    # what was stored: the line diff of the raw text, 6 changed lines ("HOUSE BILL 300" moved, runs of spaces)
    raw = _changed("\n".join(difflib.unified_diff(INTRODUCED.splitlines(), ENGROSSED.splitlines(), lineterm="")))
    assert len(raw) == 6
    assert any(x.strip("+-").strip() == "HOUSE BILL 300" for x in raw)


def test_introduced_against_engrossed_has_no_changed_line():
    assert _compare(INTRODUCED, ENGROSSED) == ""


def test_engrossed_against_chapter_law_shows_only_the_words_that_differ():
    # 113 changed lines were stored (the chapter is indented, has blank lines, a cover, page numbers and running
    # heads); the two left are the paper's real difference
    changed = _changed(_compare(ENGROSSED, CHAPTER))
    assert len(changed) == 2
    assert changed[0].startswith("-OR (2) INTERNATIONAL TRADE IN THE DEPARTMENT")
    assert changed[1].startswith("+OR (2) A STATE CONTRACT ENTERED INTO BY THE OFFICE OF INTERNATIONAL TRADE")


def test_the_chapter_laws_cover_page_numbers_and_approval_are_not_in_the_comparison_text():
    cleaned = _clean_md_text(CHAPTER)
    for gone in ("Governor", "LAWS OF MARYLAND", "–1–", "–3–", "(House Bill 300)", "Approved by", "Chapter 374"):
        assert gone not in cleaned
    assert cleaned.startswith("AN ACT concerning")
    assert "(a) In this section, “State contract” means any agreement entered into by the State." in cleaned


def test_the_citation_lines_are_dropped_but_the_sections_amended_stay():
    cleaned = _clean_md_text(INTRODUCED)
    assert "Annotated Code" not in cleaned and "Replacement Volume" not in cleaned
    assert "Article – State Finance and Procurement Section 2–901" in cleaned


def test_only_the_comparison_text_changes_never_the_input():
    before = CHAPTER
    prior, raw = apply_prediff_cleaning(
        ENGROSSED, CHAPTER, jurisdiction_name="Maryland", is_bill=True,
        prior_media_type="application/pdf", cur_media_type="application/pdf",
    )
    assert CHAPTER == before and "Governor" in CHAPTER and "Governor" not in raw
    assert "\n\n" not in prior and "\n\n" not in raw


def test_identical_printings_still_compare_empty():
    assert _compare(CHAPTER, CHAPTER) == ""


# ── each rule ────────────────────────────────────────────────────────────────────────────────────────────────────────


def test_the_running_bill_number_line_is_dropped_wherever_it_sits_but_not_a_sentence_that_names_a_bill():
    assert _clean_md_text("a\nHOUSE BILL 502\nb") == _clean_md_text("a\nb")
    assert _clean_md_text("a\n   SENATE BILL 76  \nb") == _clean_md_text("a b")
    assert "HOUSE BILL 502" in _clean_md_text("as provided in HOUSE BILL 502 of this year\nb")


def test_a_moved_running_header_is_not_a_changed_line_and_a_real_word_beside_it_is():
    assert _compare("one\ntwo\nHOUSE BILL 9\nthree", "one\nHOUSE BILL 9\ntwo\nthree") == ""
    assert _changed(_compare("one two\nHOUSE BILL 9\nthree", "one two\nthree\nHOUSE BILL 9\nfour")) != []


def test_page_numbers_and_form_feeds_are_dropped():
    assert _clean_md_text("a\n   –12–\n\x0c Ch. 374   2026 LAWS OF MARYLAND\nb\n– 3 –\nc") == "a b c"
    # a dash-number inside a line is text
    assert _clean_md_text("a –12– b") == "a –12–b"  # kept (the wrapped-dash rule only closes the space after it)


def test_cover_lines_go_only_from_a_text_that_starts_with_the_governor_line():
    cover = "      WES MOORE, Governor      Ch. 374\n\nChapter 374\n\n    (House Bill 300)\n\nAN ACT concerning\nx"
    assert _clean_md_text(cover) == "AN ACT concerning x"
    assert _clean_md_text("Chapter 374\n(House Bill 300)\nAN ACT concerning") == "Chapter 374 (House Bill 300) AN ACT concerning"
    deep = cover + "\n1\n2\n3\n4\nChapter 5\nend"
    assert _clean_md_text(deep).endswith("Chapter 5 end")


def test_another_governors_cover_is_read_too():
    assert _clean_md_text("Martin O'Malley, Governor Ch. 12\nChapter 12\n(Senate Bill 9)\nAN ACT") == "AN ACT"


def test_the_approval_line_is_dropped():
    assert _clean_md_text("text.\nApproved by the Governor, May 12, 2026.\n") == "text."


def test_the_code_citation_lines_go_and_the_amended_sections_stay_and_a_changed_section_shows():
    block = (
        "BY repealing and reenacting, with amendments,\nArticle – Real Property\nSection 11–109\n"
        "Annotated Code of Maryland\n(2023 Replacement Volume and 2025 Supplement)\nSECTION 1."
    )
    assert _clean_md_text(block) == "BY repealing and reenacting, with amendments, Article – Real Property Section 11–109 SECTION 1."
    other = block.replace("11–109", "11–110")
    assert _compare(block, other) != ""
    assert _clean_md_text("(2019 Replacement Volume)") == ""
    assert _clean_md_text("(2024 Replacement Volume and 2025 Special Session Supplement)") == ""


def test_spacing_blank_lines_and_line_width_are_not_changes():
    assert _compare("(a)    In this section,\n\n\n   “State contract” means x.", "(a) In this section, “State contract”\nmeans x.") == ""


def test_each_sentence_is_one_line_and_a_spaced_dash_is_left_alone():
    assert _clean_md_text("Article – Real Property 11–109.  (a) One; (b) two") == "Article – Real Property 11–109.\n(a) One;\n(b) two"


def test_a_dash_wrapped_at_the_line_end_joins_the_word_and_a_hyphen_too():
    assert _compare("a three–\nfifths vote and de-\nescalate", "a three–fifths vote and de-escalate") == ""
    # a title that ends a line with a spaced dash is not joined
    assert _clean_md_text("Services –\nPayment") == "Services – Payment"


def test_a_real_word_change_next_to_a_dash_or_number_still_shows():
    assert _compare("a three–fifths vote", "a two–thirds vote") != ""
    assert _compare("under § 3–303 of", "under § 3–304 of") != ""
    assert _compare("(1) a provision", "(2) a provision") != ""


def test_brackets_and_capitals_are_text_not_markers():
    assert _clean_md_text("[armed forces] UNIFORMED SERVICES") == "[armed forces] UNIFORMED SERVICES"


# ── wiring ───────────────────────────────────────────────────────────────────────────────────────────────────────────


def test_another_state_is_not_cleaned_by_the_maryland_rule():
    assert _compare("a\nHOUSE BILL 9\n b", "a b", state="Oklahoma") != ""


def test_clean_text_calls_exactly_one_underscored_cleaner():
    # ddp-open-states' check-jurisdiction-drift.py reads the cleaner's name from clean_text's AST
    calls = {
        node.func.id
        for node in ast.walk(ast.parse(inspect.getsource(md.clean_text).strip()))
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id.startswith("_")
    }
    assert calls == {"_clean_md_text"}
