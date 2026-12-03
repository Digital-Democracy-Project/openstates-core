"""OPEN-1203: Missouri's bill text marks the words a bill ADDS to current law (printed in bold) with ** **.

The fixtures are pages of the legislature's real PDFs (2026 session), cut with PyMuPDF (`Document.select`):

* `mo_hb1790_perfected_p7.pdf`: HB 1790 (House, Perfected) page 7, s. 137.073: subdivision (3) is new (10 bold lines),
  (4) and (5) are relabelled with the old label in bold [brackets]; the page also carries the House's hidden
  accessibility text ("Added Text, ... added end,", "[Deleted Label: ...").
* `mo_hjr171_introduced.pdf`: HJR 171 (House joint resolution, Introduced), both pages: "[, except that]" deleted, "(2)(a)
  A school district ..." added; page 1 also holds the title block and the explanation line, which print in bold.
* `mo_hb3248_introduced_p12.pdf`: HB 3248 (House, Introduced) page 12, s. 144.030: the only bold run is the new
  subdivision (47), over 28 lines.
* `mo_sb1142_truly_agreed_p5_7.pdf`: SB 1142 (Senate, Truly Agreed) pages 5 and 7 (Courier, bold CourierNewPS-BoldMT):
  a new sentence at the end of subdivision (4) of s. 347.186 (page 5) and a new subdivision (3) (page 7); the page header
  "SCS SB 1142" prints in bold above the body.
* `mo_hb3314_committee_substitute_p21.pdf`: HB 3314's House committee substitute, page 21: a deleted phrase whose closing
  bold "]" is printed apart from its words ("thirteen nor ] less than [nine] five nor more than thirteen").
* `mo_sb1518_introduced_p1.pdf`: SB 1518 introduced (one page): the Senate prints its explanation line in bold at body
  size (12pt) at the foot of the page.
* the existing OPEN-908 fixtures: SCR 21 and SB 1017's committee substitute print no margin numbers, so the title block,
  the page header and the explanation line are in their text, and none of it may be marked.
"""

import ast
import re
from pathlib import Path

import openstates.fulltext.missouri as missouri
from openstates.cli.text_extract import apply_prediff_cleaning
from openstates.ddp_states import mo, state_rule_for_name
from openstates.fulltext import CONVERSION_FUNCTIONS
from openstates.fulltext.missouri import _align, _pdf_words, bold_marked, strip_bold_markers

TESTDATA = Path(__file__).parent / "testdata"
META = {"jurisdiction_id": "ocd-jurisdiction/country:us/state:mo/government"}
TODAY = mo.extract_mo_pdf  # the reader as it was before OPEN-1203
READ = CONVERSION_FUNCTIONS["mo"]["application/pdf"]
FIXTURES = [
    "mo_hb1790_perfected_p7.pdf",
    "mo_hjr171_introduced.pdf",
    "mo_hb3248_introduced_p12.pdf",
    "mo_sb1142_truly_agreed_p5_7.pdf",
    "mo_scr21_introduced.pdf",
    "mo_sb1017_scs_committee_version.pdf",
    "mo_sb1017_introduced.pdf",
    "mo_hb1880_introduced.pdf",
    "mo_hb3314_committee_substitute_p21.pdf",
    "mo_sb1518_introduced_p1.pdf",
    "mo_hb1651_introduced.pdf",
    "mo_sb1752_introduced_p2.pdf",
]


def _read(name: str) -> bytes:
    return (TESTDATA / name).read_bytes()


def _marked_spans(text: str) -> list:
    return re.findall(r"\*\*(.+?)\*\*", text, flags=re.S)


def test_the_reader_is_wired_and_stripping_the_markers_gives_back_todays_text_exactly():
    for name in FIXTURES:
        data = _read(name)
        today = TODAY(data, META)
        marked = READ(data, META)
        assert strip_bold_markers(marked) == today, name
        assert marked == bold_marked(today, data), name
    assert "**" in READ(_read("mo_hb3248_introduced_p12.pdf"), META)


def test_house_new_subdivision_is_marked_and_the_law_around_it_is_not():
    # HB 1790 page 7: (3) is new; the hidden "Added Text, ..." tags are not what the words are read from
    text = READ(_read("mo_hb1790_perfected_p7.pdf"), META)
    assert "(3) **The provisions of subdivision (2) of this subsection notwithstanding, if, prior**\n" in text
    assert "\n**made permanent.**\n" in text
    assert "Added Text" not in text and "added end" not in text and "Deleted Label" not in text
    # existing law printed in the same section stays plain
    assert "\nrevenue which would have been derived by applying the voter-approved increased tax rate\n" in text
    assert "** and **" not in text
    # a paragraph break ends a run: (3) ends in bold and (4) starts in bold on the next line
    assert "**made permanent.**\n**(4)** The governing body" in text


def test_a_relabelled_subdivision_keeps_its_bracketed_old_label_plain_and_marks_the_new_one():
    text = READ(_read("mo_hb1790_perfected_p7.pdf"), META)
    assert "subdivision [(4)] **(5)** of this subsection." in text
    assert "\n[(4)] **(5)** In a year of general reassessment," in text
    assert "**[" not in text and "]**" not in text  # a bold bracket is the deletion legend, never new law


def test_added_words_inside_a_sentence_of_existing_law_and_a_deleted_phrase():
    text = READ(_read("mo_hjr171_introduced.pdf"), META)
    assert "Section 26(b). **1. (1)** Any county, city" in text
    assert "state or county\npurposes[, except that]." in text or "purposes[, except that]." in text
    assert "\n**(2) (a)** A school district by a vote of the qualified electors" in text
    assert "\n**2.** For elections referred to in this section" in text
    assert "**(b) Property owned by a municipality under general law authorizing a**\n" in text
    # the title block and the explanation line are bold too, and are not new law
    for plain in ("HOUSE", "RESOLUTION", "EXPLANATION", "bold-face", "103RD"):
        assert not any(plain in span for span in _marked_spans(text)), plain


def test_only_the_new_subdivision_is_marked_on_the_hb3248_page():
    text = READ(_read("mo_hb3248_introduced_p12.pdf"), META)
    spans = _marked_spans(text)
    assert "\n(46) All purchases by a company of solar photovoltaic" in text  # existing law, plain
    assert "\n**(47) All sales of baby bottles, baby wipes, and breast pump supplies. For the**\n" in text
    assert "**(a) \"Breast pump\"" in text
    assert spans[0].startswith("(47) All sales of baby bottles")
    # every marked line is inside subdivision (47): nothing before it on the page is marked
    assert text.index("**") > text.index("(46) All purchases")


def test_senate_courier_bold_is_read_and_the_page_header_is_not():
    text = READ(_read("mo_sb1142_truly_agreed_p5_7.pdf"), META)
    assert "by contract. **Not later than January 31, 2027, each series\n" in text
    assert "is profiled, maintained, and searchable.**\n" in text
    assert "liability company is in good standing.   **A series of a\n" in text
    assert "section 347.044.**\n" in text
    # existing text on the same pages stays plain, and the bold page header "SCS SB 1142" is not in a marker
    assert text.startswith("(4) A series with limited liability shall be treated\n")
    assert "SCS SB" not in "".join(_marked_spans(text))
    # a bold word at the page header's height is not read at all
    assert not any(w[1] for w in _pdf_words(_read("mo_sb1142_truly_agreed_p5_7.pdf")) if w[0] in ("SCS", "SB", "1142"))


def test_a_bold_bracket_is_never_new_law_even_when_it_stands_alone():
    text = READ(_read("mo_hb3314_committee_substitute_p21.pdf"), META)
    # a multi-word deletion that runs over a line break: its words (upright) are plain, only "five nor more than" is new
    assert "which shall not be [more than\nthirteen nor ] less than [nine] **five nor more than** thirteen, and such" in text
    assert "**]" not in text and "[**" not in text


def test_the_senates_bold_explanation_line_at_the_foot_of_the_page_is_not_new_law():
    words = _pdf_words(_read("mo_sb1518_introduced_p1.pdf"))
    assert any(w[0] == "EXPLANATION-Matter" for w in words)  # it is on the page, in bold, at 12pt
    assert not any(w[1] for w in words if w[0] in ("EXPLANATION-Matter", "enclosed", "bold-faced", "omitted"))


def test_bold_title_block_page_header_and_explanation_line_are_never_marked():
    # SCR 21 and SB 1017's committee substitute print no margin numbers: their title block, header and the
    # explanation line are all in the text (and in bold in the PDF)
    for name in ("mo_scr21_introduced.pdf", "mo_sb1017_scs_committee_version.pdf"):
        data = _read(name)
        text = READ(data, META)
        assert "**" not in text, name
        assert text == TODAY(data, META), name
    scr = TODAY(_read("mo_scr21_introduced.pdf"), META)
    assert "SENATE CONCURRENT RESOLUTION" in scr or "CONCURRENT" in scr
    bold = {w[0] for w in _pdf_words(_read("mo_scr21_introduced.pdf")) if w[1]}
    assert "CONCURRENT" not in bold and "RESOLUTION" not in bold


def test_first_line_the_house_prints_without_its_number_is_marked_with_its_run():
    # HB 1880: the opening line of the new section carries no margin number (OPEN-908's second fix)
    text = READ(_read("mo_hb1880_introduced.pdf"), META)
    assert "**167.209. No school district or charter school that receives state aid under chapter" in text


def test_a_text_that_already_holds_a_literal_double_asterisk_is_left_as_it_is():
    data = _read("mo_hb3248_introduced_p12.pdf")
    today = TODAY(data, META)
    odd = today.replace("(46) All purchases", "(46) ** All purchases", 1)
    assert odd != today
    assert bold_marked(odd, data) == odd


def test_a_marker_goes_only_around_words_that_line_up_with_the_pdf():
    data = _read("mo_hb3248_introduced_p12.pdf")
    today = TODAY(data, META)
    shortened = today.replace("baby bottles, ", "", 1)  # a word run the text does not hold
    marked = bold_marked(shortened, data)
    assert strip_bold_markers(marked) == shortened
    assert "**(47) All sales of baby wipes" in marked


def test_align_pairs_equal_words_and_picks_the_right_copy_of_a_repeated_section():
    section = "the tax rate ceiling shall be decreased by the amount of the levy".split()
    pdf = ["margin"] + section + ["x", "y", "z"] + section + ["tail"]
    text = section + ["x", "y", "z"] + section + ["tail"]
    pairs = _align(pdf, text)
    assert [(i, j) for i, j in pairs][:3] == [(1, 0), (2, 1), (3, 2)]
    assert len(pairs) == len(text)
    assert all(pdf[i] == text[j] for i, j in pairs)


def test_clean_text_strips_both_sides_so_versions_compare_on_their_words():
    data = _read("mo_hb3248_introduced_p12.pdf")
    plain = TODAY(data, META)
    marked = READ(data, META)
    assert marked != plain
    rule = state_rule_for_name("Missouri", "clean_text")
    assert rule is mo.clean_text
    # OPEN-1207's wrap rules also reshape the text, so the check is on what the markers must not change: the marked
    # side and the unmarked side come out identical, with no marker left (the same words compare as the same text).
    left, right = rule(marked, plain, is_bill=True, prior_media_type=None, cur_media_type="application/pdf")
    assert left == right and "**" not in left and "**" in marked
    got = apply_prediff_cleaning(
        marked, plain, jurisdiction_name="Missouri", is_bill=True,
        prior_media_type="application/pdf", cur_media_type="application/pdf",
    )
    assert got == (left, right)


def test_clean_text_calls_exactly_one_underscored_cleaner_like_the_drift_check_reads_it():
    # ddp-open-states check-jurisdiction-drift.py (ddp_states_cleaner_table) reads clean_text from the AST: exactly one
    # underscored function called, and the manifest value is its name without the underscore.
    path = Path(missouri.__file__).parent.parent / "ddp_states" / "mo.py"
    tree = ast.parse(path.read_text())
    fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "clean_text")
    called = {
        inner.func.id
        for inner in ast.walk(fn)
        if isinstance(inner, ast.Call) and isinstance(inner.func, ast.Name) and inner.func.id.startswith("_")
    }
    assert called == {"_clean_mo_text"}
