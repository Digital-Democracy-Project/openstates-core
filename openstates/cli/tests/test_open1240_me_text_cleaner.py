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


# ── Pattern 3: the Introduced bill's SUMMARY (OPEN-1242), and the three patterns together ────────────────────────────


def test_the_summary_of_an_introduced_bill_is_not_removed_text():
    # LD 1773 (Public Law, chapter 714), a bill of 6 lines with a 3-line SUMMARY; the words of the law are the same
    assert "SUMMARY" in _paper("me_ld1773_introduced.txt")
    assert _compare(_paper("me_ld1773_introduced.txt"), _paper("me_ld1773_chapter.txt")) == ""


def test_the_whole_ld2088_pair_is_equal_once_cover_footers_spacing_and_summary_are_out():
    # an emergency law with a gap where struck words were taken out: 4,297 and 4,796 characters, no changed line
    assert _compare(_paper("me_ld2088_introduced.txt"), _paper("me_ld2088_chapter.txt")) == ""


def test_the_summary_goes_and_the_law_before_it_is_untouched():
    introduced = _paper("me_ld1773_introduced.txt")
    cleaned = _clean_me_text(introduced).split("\n")
    assert cleaned[0] == "Be it enacted by the People of the State of Maine as follows:"
    assert cleaned[-1] == "electronics and commodities."
    before_summary = introduced.split("\nSUMMARY\n")[0]
    assert cleaned == [" ".join(line.split()) for line in before_summary.split("\n")]


def test_a_real_change_shows_beside_a_summary_that_does_not():
    # LD 289: the chapter law renamed a different bridge than the bill did (Bridge 2027, Austin Stream, against Bridge
    # 3236, Kennebec River); the SUMMARY's own "Bridge 3236" line is not listed
    diff = _compare(_paper("me_ld289_introduced.txt"), _paper("me_ld289_chapter.txt"))
    removed = [line for line in diff.split("\n") if line.startswith("-") and not line.startswith("---")]
    added = [line for line in diff.split("\n") if line.startswith("+") and not line.startswith("+++")]
    assert len(removed) == 4 and len(added) == 4
    assert not any("SUMMARY" in line or "This resolve directs" in line for line in removed)
    assert "-Transportation shall designate Bridge 3236 on Bridge Street in the Town of Bingham," in removed
    assert "+Transportation shall designate Bridge 2027, which carries Route 201 over Austin Stream" in added


def test_the_real_ld600_pair_shows_only_its_one_changed_word():
    diff = _compare(_paper("me_ld600_introduced.txt"), _paper("me_ld600_chapter.txt"))
    changed = [line for line in diff.split("\n") if line[:1] in "+-" and not line.startswith(("---", "+++"))]
    assert changed == [
        "-Any candidate other than the declared winner who",
        "+Any candidate other than the apparent winner who",
    ]


def test_program_summary_in_a_budget_act_is_not_a_cut_point():
    text = "Initiative: BASELINE BUDGET\nPROGRAM SUMMARY\nGENERAL FUND 2025-26\n"
    assert _clean_me_text(text) == "Initiative: BASELINE BUDGET\nPROGRAM SUMMARY\nGENERAL FUND 2025-26"
    assert _clean_me_text("The word SUMMARY in a sentence\nstays\n") == "The word SUMMARY in a sentence\nstays"


def test_only_the_last_summary_line_cuts():
    # no stored paper has two, but a law line that is only "SUMMARY" must not take the whole law with it
    assert _clean_me_text("law\nSUMMARY\nmore law\nSUMMARY\nthe statement\n") == "law\nSUMMARY\nmore law"


# ── Fail open: when a paper is not the shape measured, nothing is cut (pm-review) ────────────────────────────────────


def test_a_chapter_paper_with_a_summary_line_keeps_every_line():
    # a chapter law never prints the SUMMARY; if one ever carried that line, the law after it must not vanish
    chapter = _paper("me_ld289_chapter.txt").replace("\f", "")
    cleaned = _clean_me_text(chapter + "SUMMARY\nlaw printed after the line\n").split("\n")
    assert cleaned[-2:] == ["SUMMARY", "law printed after the line"]


def test_a_cover_without_a_blank_line_after_its_title_is_left_whole():
    chapter = _paper("me_ld289_chapter.txt")
    # the paper ends at the end of the title paragraph: nothing says where the law starts
    truncated = chapter[: chapter.index("\n\n     Sec. 1.")]
    assert truncated.endswith("Barry A. DeLong Bridge")
    assert "STATE OF MAINE" in _clean_me_text(truncated)
    assert _clean_me_text(truncated).split("\n")[-1] == "Resolve, to Rename a Bridge in Bingham the Barry A. DeLong Bridge"


def test_a_cover_with_no_title_after_the_ld_line_is_left_whole():
    text = "STATE OF MAINE\nH.P. 189 - L.D. 289\n\n\n"
    assert _clean_me_text(text) == "STATE OF MAINE\nH.P. 189 - L.D. 289"
