"""OPEN-1045: Oregon's new law (bold in the PDF) is wrapped in ** in the stored text.

Fixtures are real pages of 2026R1 PDFs, each cut from the published file with PyMuPDF:

* HB 4074, Introduced, pages 1-2: SUMMARY, A BILL FOR AN ACT, Be It Enacted, SECTION 1 and 2 headings,
  the 7pt NOTE / LC lines, and reprinted law with a few bold new words ("and may adopt").
* HB 4098, Introduced, page 2: "(d) ... (m)" paragraphs, each a bold letter and some bold words, a bold
  phrase that runs over a line break ("of a super- / vised financial institution.") and a deleted
  bracket right before it.
* HB 4047, Enrolled, page 1: an Enrolled paper (cover prints "Enrolled"), all new sections in bold (marked
  like every version; MARK_ENROLLED can switch that off).
* HB 4010, Introduced, page 1: bracketed deletions beside bold new words.
"""

import re
from pathlib import Path

import pytest

import openstates.fulltext.oregon as oregon
from openstates.cli.text_extract import apply_prediff_cleaning
from openstates.ddp_states import state_rule_for_name
from openstates.fulltext import CONVERSION_FUNCTIONS
from openstates.fulltext.common import extract_sometimes_numbered_pdf
from openstates.fulltext.oregon import (
    _align,
    _pdf_words,
    bold_marked,
    strip_bold_markers,
    without_bracketed_text,
)

TESTDATA = Path(__file__).parent / "testdata"
META = {"jurisdiction_id": "ocd-jurisdiction/country:us/state:or/government"}
TODAY = without_bracketed_text(extract_sometimes_numbered_pdf)  # the reader as it was before OPEN-1045
READ = CONVERSION_FUNCTIONS["or"]["application/pdf"]


def _read(name: str) -> bytes:
    return (TESTDATA / name).read_bytes()


def _marked_spans(text: str) -> list:
    return re.findall(r"\*\*(.+?)\*\*", text, flags=re.S)


@pytest.mark.parametrize(
    "name",
    [
        "or_hb4074_introduced_p1_2.pdf",
        "or_hb4098_introduced_p2.pdf",
        "or_hb4047_enrolled_p1.pdf",
        "or_hb4010_introduced_p1.pdf",
        "or_hb4139_introduced_p2.pdf",
        "or_sb1563_sjud_amendment_2_p1.pdf",
    ],
)
def test_the_markers_only_add_to_todays_text(name):
    data = _read(name)
    assert strip_bold_markers(READ(data, META)) == TODAY(data, META)


def test_new_law_is_wrapped_and_reprinted_law_is_not():
    marked = READ(_read("or_hb4074_introduced_p1_2.pdf"), META)
    spans = _marked_spans(marked)
    assert "and may adopt" in spans
    assert any(s.startswith("or nurse staffing plan for a unit") for s in spans)
    assert "**SECTION" not in marked
    # reprinted existing law (Roman) stays plain
    assert "(A) Consist of an equal number of hospital nurse managers" in marked
    assert not any("Consist of an equal number" in s for s in spans)


def test_headings_are_never_marked():
    marked = READ(_read("or_hb4074_introduced_p1_2.pdf"), META)
    flat = " ".join(marked.split())
    for heading in ("SECTION 1.", "SECTION 2.", "SUMMARY", "A BILL FOR AN ACT", "Be It Enacted by the People"):
        assert heading in flat or heading == "SUMMARY"
    for span in _marked_spans(marked):
        assert not re.search(r"\bSECTION \d|\bSUMMARY\b|A BILL FOR AN ACT|Be It Enacted|\bNOTE:|\bLC \d", span)
    assert "**SECTION" not in marked and "SECTION 1.**" not in marked


def test_a_bold_phrase_runs_over_a_line_break_inside_a_paragraph_and_stops_at_the_next_paragraph():
    marked = READ(_read("or_hb4098_introduced_p2.pdf"), META)
    # (f): "of a super-" ends a line, "vised financial institution." starts a flush-left continuation line
    assert "**of a super-\nvised financial institution.**" in marked
    # (g) starts a new, indented paragraph: its bold letter is a new run, not joined to (f)'s
    assert "**(g)** A person **that**" in marked
    # no marker pair spans a paragraph's first (indented) line after a flush-left line
    for span in _marked_spans(marked):
        lines = span.split("\n")
        for later in lines[1:]:
            assert not re.match(r"\([a-zA-Z]\) ", later)


def test_a_deleted_bracket_beside_new_words_still_goes_and_new_words_are_wrapped():
    data = _read("or_hb4010_introduced_p1.pdf")
    marked = READ(data, META)
    assert "Payments **must** be based upon estimates" in marked
    assert "**receiving an** invoice" in marked
    assert "[shall]" not in marked and "[receipt" not in marked


def test_an_enrolled_paper_is_marked_like_any_other_and_the_switch_turns_that_off(monkeypatch):
    data = _read("or_hb4047_enrolled_p1.pdf")
    marked = READ(data, META)
    assert "**SECTION" not in marked and "**" in marked
    assert strip_bold_markers(marked) == TODAY(data, META)
    assert "SECTION 1. **Section 2 of this 2026 Act is added to and made a part of ORS 441.015 to\n441.119.**" in marked
    assert "Be It Enacted by the People of the State of Oregon:" in marked and "**Be It" not in marked
    monkeypatch.setattr(oregon, "MARK_ENROLLED", False)
    assert READ(data, META) == TODAY(data, META)  # the switch is the only thing that holds the markers back


def test_a_text_that_already_holds_a_literal_marker_is_left_alone():
    data = _read("or_hb4074_introduced_p1_2.pdf")
    text = TODAY(data, META) + "\n2 ** 3"
    assert bold_marked(text, data) == text


def test_align_does_not_pair_a_repeated_section_with_the_wrong_copy():
    section = "the direct care registered nurse staffing plan for the unit".split()
    pdf = ["A"] + section + ["B", "[removed]", "words"] + section + ["C"]
    text = ["A"] + section + ["B"] + section + ["C"]
    pairs = _align(pdf, text)
    mapped = dict(pairs)
    second_pdf = 1 + len(section) + 3  # the second copy's first word in `pdf` (after B, [removed], words)
    assert mapped[second_pdf] == 1 + len(section) + 1  # pairs with the second copy in `text`
    assert 12 not in mapped and 13 not in mapped  # the removed words pair with nothing


def test_clean_text_strips_both_sides_and_the_comparison_ignores_the_markers():
    clean = state_rule_for_name("Oregon", "clean_text")
    assert clean is not None
    a, b = clean("one **two** three", "**one** two three", is_bill=True, prior_media_type=None, cur_media_type="x")
    assert (a, b) == ("one two three", "one two three")
    for name in ("or_hb4074_introduced_p1_2.pdf", "or_hb4098_introduced_p2.pdf"):
        data = _read(name)
        marked, plain = READ(data, META), TODAY(data, META)
        assert "**" in marked
        got = apply_prediff_cleaning(
            marked, plain, jurisdiction_name="Oregon", is_bill=True,
            prior_media_type="application/pdf", cur_media_type="application/pdf",
        )
        assert got == (plain, plain)


def test_a_new_paragraph_starts_a_new_run_even_when_the_last_line_was_bold_to_its_end():
    # HB 4139 Introduced, page 3: subsection (20) ends in bold, subsection (21) starts in bold on the next line
    marked = READ(_read("or_hb4139_introduced_p3.pdf"), META)
    assert "regulations.**\n**(21)** \u201cLicensee\u201d means" in marked


def test_only_9pt_bold_body_words_count_and_deleted_italic_words_are_not_in_the_pdf_word_list():
    words = _pdf_words(_read("or_hb4074_introduced_p1_2.pdf"))
    new_law = {w[0] for w in words if w[1]}
    # the 7pt "NOTE: ... boldfaced ..." lines and the 8pt bold "as introduced." are not new law
    assert "boldfaced" not in new_law and "introduced." not in new_law and "LC" not in new_law
    assert "adopt" in new_law
    deleted = [w[0] for w in _pdf_words(_read("or_hb4010_introduced_p1.pdf"))]
    assert "[shall]" not in deleted and "must" in deleted  # the italic [shall] is a word the text has lost


def test_clean_text_calls_exactly_one_underscored_cleaner_like_the_drift_check_reads_it():
    # ddp-open-states check-jurisdiction-drift.py (ddp_states_cleaner_table) reads clean_text from the AST: exactly one
    # underscored function called, and the manifest value is its name without the underscore.
    import ast

    path = Path(oregon.__file__).parent.parent / "ddp_states" / "or.py"
    tree = ast.parse(path.read_text())
    fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "clean_text")
    called = {
        inner.func.id
        for inner in ast.walk(fn)
        if isinstance(inner, ast.Call) and isinstance(inner.func, ast.Name) and inner.func.id.startswith("_")
    }
    assert called == {"_clean_or_text"}
