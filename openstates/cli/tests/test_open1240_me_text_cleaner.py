"""OPEN-1240 / OPEN-1241 / OPEN-1242: Maine's `clean_text` takes spacing, blank lines, the chapter law's cover block and
page footers, and the Introduced bill's SUMMARY out of both texts before they are compared, so a comparison lists only
changed words. The texts below are real stored Maine text (132nd Legislature, Mac replica, 2026-12-03: LD 2074, LD 2088,
LD 600, LD 1773), cut to the lines each test needs or whole where the paper is short."""

import ast
import inspect
import pathlib

from openstates.cli.text_extract import _compare_texts, apply_prediff_cleaning
from openstates.ddp_states import me
from openstates.ddp_states.me import _clean_me_text

# LD 2074: the Introduced text pads the gap where struck words were taken out (the reader removes struck-out law and
# leaves the gap), the chapter law's line has a different gap; same words.
LD2074_INTRODUCED = "chapter is required to submit evidence to the board that        the person is qualified to\n"
LD2074_CHAPTER = "chapter is required to submit evidence to the board that the person is qualified to\n"

# LD 2088: the chapter law indents the first line of a paragraph and has blank lines between the pages' text; the
# Introduced bill does not. Same words.
LD2088_INTRODUCED_BODY = (
    "Sec. 1. 32 MRSA §2594-E, sub-§5, ¶E, as amended by PL 2019, c. 627, Pt. B,\n"
    "§12, is further amended to read:\n"
    "E. Requirements for collaborative agreements                                under section\n"
    "2594‑F, including uniform standards and forms;\n"
    "Sec. 2. 32 MRSA §2594-F, sub-§1, ¶F, as enacted by PL 2019, c. 627, Pt. B, §13\n"
    "and amended by PL 2025, c. 316, §3, is repealed.\n"
)
LD2088_CHAPTER_BODY = (
    "    Sec. 1. 32 MRSA §2594-E, sub-§5, ¶E, as amended by PL 2019, c. 627, Pt. B,\n"
    "§12, is further amended to read:\n"
    "    E. Requirements for collaborative agreements                                under section\n"
    "    2594‑F, including uniform standards and forms;\n"
    "\n\n\n"
    "    Sec. 2. 32 MRSA §2594-F, sub-§1, ¶F, as enacted by PL 2019, c. 627, Pt. B, §13\n"
    "and amended by PL 2025, c. 316, §3, is repealed.\n"
)

# LD 600: the one real change of the pair, with the chapter law's extra indentation.
LD600_INTRODUCED = (
    "amended to read:\n"
    "Any candidate other than the declared winner who\n"
    "desires a recount must file with the Secretary of State a written request for a recount within\n"
)
LD600_CHAPTER = (
    "amended to read:\n"
    "    Any candidate other than the apparent winner who\n"
    "desires a recount must file with the Secretary of State a written request for a recount within\n"
)


DATA = pathlib.Path(__file__).parent / "data"


def _paper(name):
    return (DATA / name).read_text(encoding="utf-8")


def _compare(prior, raw, state="Maine"):
    return _compare_texts(
        prior,
        raw,
        jurisdiction_name=state,
        is_bill=True,
        prior_media_type="application/pdf",
        cur_media_type="application/pdf",
    )


# ── Pattern 1: spacing inside lines and blank lines (OPEN-1240) ──────────────────────────────────────────────────────


def test_a_different_gap_between_the_same_words_is_not_a_changed_line():
    assert _compare(LD2074_INTRODUCED, LD2074_CHAPTER) == ""


def test_the_chapter_laws_indentation_and_blank_lines_are_not_changed_lines():
    assert _compare(LD2088_INTRODUCED_BODY, LD2088_CHAPTER_BODY) == ""


def test_without_the_cleaner_those_same_real_texts_do_show_changed_lines():
    assert _compare(LD2074_INTRODUCED, LD2074_CHAPTER, state="Alaska") != ""
    assert _compare(LD2088_INTRODUCED_BODY, LD2088_CHAPTER_BODY, state="Alaska") != ""


def test_a_real_word_change_still_shows_as_one_removed_and_one_added_line():
    diff = _compare(LD600_INTRODUCED, LD600_CHAPTER)
    changed = [line for line in diff.split("\n") if line[:1] in "+-" and not line.startswith(("---", "+++"))]
    assert changed == [
        "-Any candidate other than the declared winner who",
        "+Any candidate other than the apparent winner who",
    ]


def test_no_word_is_changed_and_no_line_is_joined():
    for text in (LD2074_INTRODUCED, LD2088_CHAPTER_BODY, LD600_CHAPTER):
        cleaned = _clean_me_text(text)
        assert cleaned.split() == text.split()
        assert len(cleaned.split("\n")) == len([line for line in text.split("\n") if line.strip()])


def test_the_page_break_form_feed_is_spacing():
    assert _clean_me_text("end of the page\n\x0cstart of the next\n") == "end of the page\nstart of the next"


def test_the_cleaner_runs_through_the_state_file_for_both_texts():
    prior, raw = apply_prediff_cleaning(
        LD2074_INTRODUCED,
        LD2074_CHAPTER,
        jurisdiction_name="Maine",
        is_bill=True,
        prior_media_type="application/pdf",
        cur_media_type="application/pdf",
    )
    assert prior == raw == LD2074_CHAPTER.strip()


def test_the_input_texts_are_not_changed():
    before = LD2088_CHAPTER_BODY
    _clean_me_text(LD2088_CHAPTER_BODY)
    assert LD2088_CHAPTER_BODY == before


def test_clean_text_calls_exactly_one_underscored_cleaner():
    # ddp-open-states' check-jurisdiction-drift.py reads the cleaner's name from clean_text's AST
    calls = [
        node.func.id
        for node in ast.walk(ast.parse(inspect.getsource(me.clean_text).lstrip()))
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id.startswith("_")
    ]
    assert calls == ["_clean_me_text", "_clean_me_text"]  # one function, one call for each side


# ── Pattern 2: the chapter law's cover block and page footers (OPEN-1241) ────────────────────────────────────────────


def test_the_cover_block_and_footers_of_an_emergency_law_go_but_its_preamble_stays():
    # LD 2088 (Public Law, chapter 604): a cover block of 17 lines, then the title, then the emergency preamble, which
    # the Introduced bill prints too; two "Page n - 132LR1403(n)" footers, the second after a form feed.
    chapter = _paper("me_ld2088_chapter.txt")
    assert "APPROVED" in chapter and "STATE OF MAINE" in chapter and "Page 1 - " in chapter
    cleaned = _clean_me_text(chapter).split("\n")
    assert cleaned[0].startswith("Emergency preamble. Whereas, acts and resolves of the Legislature")
    for gone in ("APPROVED", "CHAPTER", "STATE OF MAINE", "OUR LORD", "TWO THOUSAND", "L.D. 2088", "An Act to", "Page "):
        assert not any(gone in line for line in cleaned), gone


def test_a_resolve_law_without_the_governors_signature_loses_its_cover_and_keeps_its_first_section():
    # LD 289 (Resolves, chapter 27): "LAW WITHOUT GOVERNOR'S SIGNATURE" cover, the title "Resolve, to ..."
    cleaned = _clean_me_text(_paper("me_ld289_chapter.txt")).split("\n")
    assert cleaned[0] == "Sec. 1. Bridge in Bingham named. Resolved: That the Department of"
    assert cleaned[-1] == "DeLong Bridge."
    assert len(cleaned) == 4


def test_a_page_footer_in_the_middle_of_the_text_goes_and_the_words_around_it_stay():
    chapter = _clean_me_text(_paper("me_ld600_chapter.txt"))
    assert "Page " not in chapter and "132LR1204" not in chapter
    lines = chapter.split("\n")
    i = lines.index("one candidate remains, that candidate is declared the winner and sworn into office.")
    assert lines[i + 1].startswith("If the meeting is adjourned sine die before a tie vote is resolved")


def test_a_bare_number_line_in_the_text_is_kept():
    # budget program numbers are real text (LD 609, 1121): only the footer shape is dropped
    text = "Capital Construction and Improvement Reserve Fund\n0883\nInitiative: BASELINE BUDGET\n"
    assert _clean_me_text(text) == "Capital Construction and Improvement Reserve Fund\n0883\nInitiative: BASELINE BUDGET"


def test_a_paper_without_the_cover_shape_is_not_cut():
    # two chapter papers (LD 41, LD 2075) start in a budget table and have no "L.D." line
    text = "MATURED TAX LIENS\n$95.64\n$194.81\n(estimated)      $295.50\n"
    assert _clean_me_text(text) == "MATURED TAX LIENS\n$95.64\n$194.81\n(estimated) $295.50"


def test_an_ld_line_after_the_first_lines_is_law_not_a_cover():
    body = "".join(f"line {n} of the bill\n" for n in range(60))
    text = body + "H.P. 1403 - L.D. 2088\n\nAn Act to read as a quotation\nand the text after it\n"
    assert _clean_me_text(text).endswith("H.P. 1403 - L.D. 2088\nAn Act to read as a quotation\nand the text after it")


def test_the_whole_ld2088_chapter_is_equal_to_its_introduced_bill_except_the_summary():
    # the SUMMARY is pattern 3 (OPEN-1242); until then it is the only changed text left of this pair
    diff = _compare(_paper("me_ld2088_introduced.txt"), _paper("me_ld2088_chapter.txt"))
    changed = [line for line in diff.split("\n") if line[:1] in "+-" and not line.startswith(("---", "+++"))]
    assert changed and all(line.startswith("-") for line in changed)
    assert changed[0] == "-SUMMARY"
