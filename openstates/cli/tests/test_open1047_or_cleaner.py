"""OPEN-1047: Oregon's Enrolled printing is compared without its indentation, cover page, page footers and signature
block, and with its wrapped lines joined.

The fixtures in fixtures/open1047_or are real stored Oregon texts (Mac replica, 2026-11-29, session 2026R1): five
Enrolled documents and the previous version each was compared with (Introduced, A- or B-Engrossed).
"""

import difflib
import importlib
import pathlib
import re

import pytest

from openstates import ddp_states
from openstates.cli.text_extract import apply_prediff_cleaning

oregon = importlib.import_module("openstates.ddp_states.or")  # `or` is a keyword: no "from ... import or"

FIXTURES = pathlib.Path(__file__).parent / "fixtures" / "open1047_or"
KWARGS = dict(is_bill=True, prior_media_type="application/pdf", cur_media_type="application/pdf")
NAMES = ["hcr_changed", "res_hyphens", "bill_same", "bill_b_eng_same", "res_a_eng_changed"]


def _read(name):
    with open(FIXTURES / name, newline="") as f:
        return f.read()


def _pair(name):
    return _read(f"{name}_prior.txt"), _read(f"{name}_enrolled.txt")


def _diff(prior, raw):
    return "\n".join(difflib.unified_diff(prior.splitlines(), raw.splitlines(), lineterm=""))


def _squash(text):
    return re.sub(r"[\s\-]+", "", text)


def _changed_words(diff):
    return sum(len(x[1:].split()) for x in diff.split("\n") if x[:1] in "+-" and not x.startswith(("+++", "---")))


@pytest.mark.parametrize("name", NAMES)
def test_cover_page_footers_and_signature_block_go_and_the_body_stays_a_continuous_slice(name):
    _, raw = _pair(name)
    got = oregon._clean_or_side(raw)
    for boilerplate in ("OREGON LEGISLATIVE ASSEMBLY", "CHAPTER", "Sponsored by", "Page ", "Passed by", "Adopted by",
                        "Approved:", "Filed in Office", "Chief Clerk", "\x0c", "\n\n"):
        assert boilerplate not in got
    # the body is a continuous run of the original: only a head and a tail (and the page footer lines) are missing,
    # checked without the cleaner's own patterns (white space and wrap hyphens do not count)
    footer = re.compile(r"\s*Enrolled .* Page \d+\s*")
    original = _squash("\n".join(x for x in raw.replace("\x0c", "\n").split("\n") if not footer.fullmatch(x)))
    start = original.find(_squash(got))
    assert start >= 0
    assert len(original) - start - len(_squash(got)) > 0  # a tail was dropped
    assert original[:start].startswith("83rdOREGONLEGISLATIVEASSEMBLY")
    tail = original[start + len(_squash(got)) :]
    assert tail.startswith(("PassedbyHouse", "PassedbySenate", "AdoptedbyHouse", "AdoptedbySenate"))
    assert oregon._clean_or_side(got) == got  # idempotent


@pytest.mark.parametrize("name", ["bill_same", "bill_b_eng_same"])
def test_an_enrolled_bill_that_is_its_previous_version_compares_equal(name):
    prior, raw = _pair(name)
    assert _changed_words(_diff(prior, raw)) > 200  # as stored: the whole text shows as changed
    got_prior, got_raw = apply_prediff_cleaning(prior, raw, jurisdiction_name="Oregon", **KWARGS)
    assert _diff(got_prior, got_raw) == ""


def test_a_real_change_still_shows_and_only_it():
    prior, raw = _pair("res_a_eng_changed")
    stored = _diff(prior, raw)
    got = _diff(*apply_prediff_cleaning(prior, raw, jurisdiction_name="Oregon", **KWARGS))
    assert _changed_words(got) < _changed_words(stored) / 20
    # the printed title of the Introduced/Engrossed printing ("CONCURRENT RESOLUTION") is not a change
    assert "CONCURRENT RESOLUTION" not in got
    assert got == _diff(*apply_prediff_cleaning(prior, raw, jurisdiction_name="Oregon", **KWARGS))


def test_a_resolution_without_an_act_line_loses_its_cover_and_keeps_whereas():
    got = oregon._clean_or_side(_pair("hcr_changed")[1])
    assert got.startswith("Be It Resolved")
    got = oregon._clean_or_side(_pair("res_a_eng_changed")[1])
    assert got.startswith("Whereas")


@pytest.mark.parametrize("name", ["bill_same", "res_a_eng_changed"])
def test_two_numbered_printings_are_left_as_stored(name):
    prior, _ = _pair(name)
    later = prior.replace("the", "THE", 1)
    assert oregon.clean_text(prior, later, **KWARGS) == (prior, later)  # no cover page on either side


COVER = (
    "                  83rd OREGON LEGISLATIVE ASSEMBLY--2026 Regular Session\n\n\n"
    "                                  Enrolled\n               House Bill 1\nSponsored by Representative X\n\n\n"
    "                      CHAPTER .........\n\n\n                         AN ACT\n\n\n"
    "Relating to things;\n"
)


def test_the_cover_is_cut_only_when_the_text_opens_with_it():
    assert oregon._clean_or_side(COVER + "Be It Enacted by the People of the State of Oregon:\n") == (
        "Relating to things;\nBe It Enacted by the People of the State of Oregon:"
    )
    body = "Sponsored by Representative X\nCHAPTER 5 of the law\nAN ACT\nsays this."
    assert oregon._clean_or_side(body) == "Sponsored by Representative X CHAPTER 5 of the law AN ACT says this."
    # a text that opens with the assembly line but has no "Enrolled" paragraph is not a cover page
    odd = "83rd OREGON LEGISLATIVE ASSEMBLY--2026 Regular Session\n\nThe body.\n"
    assert oregon._clean_or_side(odd).startswith("83rd OREGON")


def test_a_cover_paragraph_that_holds_body_text_is_not_a_cover():
    sponsors = "Sponsored by Representative X\n"
    assert oregon._or_cover_end(COVER.split("\n")) > 0
    # the body starts inside the "Enrolled" paragraph (a blank line lost in extraction): nothing is cut
    merged = COVER.replace(sponsors + "\n\n", sponsors + "Relating to things;\n")
    assert merged != COVER
    assert oregon._or_cover_end(merged.split("\n")) == 0
    assert oregon.clean_text(merged, merged, **KWARGS) == (merged, merged)
    # no measure name on the second line, or a section opening inside the paragraph
    assert oregon._or_cover_end(COVER.replace("House Bill 1", "Some text").split("\n")) == 0
    assert oregon._or_cover_end(COVER.replace(sponsors, "SECTION 1. Text\n").split("\n")) == 0


def test_the_signature_block_is_cut_only_when_everything_after_it_is_signature():
    sign = (
        "Passed by House March 3, 2026   Received by Governor:\n\n"
        "   ........M.,........., 2026\n  Jo Doe, Speaker of House   ........\n"
        "Enrolled House Bill 1 (HB 1-A)        Page 3\n\x0c"
    )
    assert oregon._clean_or_side("The last sentence.\n" + sign) == "The last sentence."
    # one line of anything else after the first signature line keeps the whole tail
    kept = oregon._clean_or_side("The last sentence.\n" + sign.replace("........\n", "........\nA body line.\n"))
    assert "Passed by House March 3, 2026" in kept and "A body line." in kept
    # a body line that merely starts like a signature line, with text after it, is kept
    assert "Passed by House" in oregon._clean_or_side("Passed by House rule the bill goes on.\nMore.")


def test_a_label_starts_a_new_line_only_after_a_finished_item():
    text = "(1) First item;\n(2) Second item that\nwraps; and\n(a) Nested;\nunder subsection\n(3) of this section.\n"
    assert oregon._clean_or_side(text).split("\n") == [
        "(1) First item;",
        "(2) Second item that wraps;",
        "and",
        "(a) Nested;",
        "under subsection (3) of this section.",
    ]
    for line in ("SECTION 4. Text", "NOTE: Text", "Whereas x;", "Be It Enacted by the People:"):
        assert oregon._clean_or_side("A wrapped\n" + line).split("\n")[0] == "A wrapped"


def test_a_wrap_hyphen_goes_only_on_evidence_that_it_is_the_printers():
    clean = oregon._clean_or_side
    # no evidence (the word is printed whole nowhere): the hyphen stays, a semantic hyphen is not erased
    assert clean("a sense of well-\nbeing") == "a sense of well-being"
    assert clean("an individ-\nuals right") == "an individ-uals right"
    assert clean("a cost-\nof-service plan") == "a cost-of-service plan"
    assert clean("a cost-of-\nservice plan") == "a cost-of-service plan"
    # the word printed whole in the other text: the break goes
    assert clean("on ex-\npenditures", {"expenditures"}) == "on expenditures"
    # printed with the hyphen too: it is part of the word
    assert clean("a non-\nprofit group", {"nonprofit", "non-profit"}) == "a non-profit group"
    # the two texts split the word at different places: a syllable break, so the hyphen goes on both sides
    known = oregon._or_known_words("the indi-\nviduals", "the individ-\nuals")
    assert "individuals" in known
    assert oregon._or_known_words("a well-\nbeing", "a well-\nbeing") == {"a", "well-", "being"}
    got_prior, got_raw = oregon.clean_text("the individ-\nuals", COVER + "the indi-\nviduals\n", **KWARGS)
    assert got_prior.split("\n")[-1] == got_raw.split("\n")[-1] == "the individuals"
    assert oregon._or_words("a (non-profit) group,") == {"a", "non-profit", "group"}


def test_a_compound_with_several_hyphens_wrapped_at_different_ones_keeps_all_of_them():
    # "state-of-the-art" split at its first and at its second hyphen joins to two DIFFERENT strings ("state-ofthe-art",
    # "state-of-theart"), so the two-places rule never fires on it: every real hyphen stays
    prior = "a state-of-\nthe-art plan"
    raw = COVER + "a state-of-the-\nart plan\n"
    known = oregon._or_known_words(prior, raw)
    assert "state-ofthe-art" not in known and "state-of-theart" not in known
    got_prior, got_raw = oregon.clean_text(prior, raw, **KWARGS)
    assert got_prior.split("\n")[-1] == got_raw.split("\n")[-1] == "a state-of-the-art plan"


def test_a_hyphen_only_change_that_lands_on_a_line_end_is_hidden_when_nothing_else_shows_the_hyphenated_form():
    # The one accepted false negative (OPEN-1047): the earlier printing wraps "well-" / "being" and the later one prints
    # "wellbeing" whole, and neither text prints "well-being" anywhere else. That is the same evidence as a printer's
    # syllable break, so the two compare equal. If either text prints "well-being" whole, the hyphen is a real one.
    prior = "a sense of well-\nbeing"
    raw = COVER + "a sense of wellbeing\n"
    got_prior, got_raw = oregon.clean_text(prior, raw, **KWARGS)
    assert got_prior.split("\n")[-1] == got_raw.split("\n")[-1] == "a sense of wellbeing"
    prior = "well-being is one aim. a sense of well-\nbeing"
    raw = COVER + "a sense of wellbeing\n"
    got_prior, got_raw = oregon.clean_text(prior, raw, **KWARGS)
    assert got_prior.split("\n")[-1] == "a sense of well-being"  # the hyphen stays: the text prints it whole elsewhere
    assert got_raw.split("\n")[-1] == "a sense of wellbeing"


def test_clean_text_reads_the_hyphen_from_the_other_side_of_the_comparison():
    prior = "A BILL FOR AN ACT\nThe limitation on expenditures is set."
    raw = COVER + "The limitation on ex-\npenditures is set.\n"
    got_prior, got_raw = oregon.clean_text(prior, raw, **KWARGS)
    assert got_prior.split("\n")[-1] == got_raw.split("\n")[-1] == "The limitation on expenditures is set."


def test_only_oregon_is_cleaned_and_no_other_state_reaches_the_file():
    prior, raw = _pair("bill_same")
    outputs = {}
    for state in ("Alabama", "Nebraska", "Washington", "Michigan", "Massachusetts", "Alaska", "California"):
        outputs[state] = apply_prediff_cleaning(prior, raw, jurisdiction_name=state, **KWARGS)
    original = oregon.clean_text
    try:
        oregon.clean_text = lambda *a, **k: (_ for _ in ()).throw(AssertionError("Oregon's cleaner ran"))
        for state, expected in outputs.items():
            assert apply_prediff_cleaning(prior, raw, jurisdiction_name=state, **KWARGS) == expected
        with pytest.raises(AssertionError):
            apply_prediff_cleaning(prior, raw, jurisdiction_name="Oregon", **KWARGS)
    finally:
        oregon.clean_text = original
    # and every other state's cleaner is its own function
    assert ddp_states.state_rule("OR", "clean_text") is oregon.clean_text
    others = {k: v for k, v in ddp_states.state_values("clean_text").items() if k != "or"}
    assert all(v is not oregon.clean_text for v in others.values())


def test_clean_text_calls_exactly_one_underscored_function():
    """The drift check in ddp-open-states (check-jurisdiction-drift.py, `ddp_states_cleaner_table`) reads a state's
    `clean_text` from the AST: exactly one underscored function may be called in it, and the manifest's
    `quality.diff_cleaner` is that name without the underscore."""
    import ast

    tree = ast.parse(pathlib.Path(oregon.__file__).read_text())
    fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "clean_text")
    called = {
        inner.func.id
        for inner in ast.walk(fn)
        if isinstance(inner, ast.Call) and isinstance(inner.func, ast.Name) and inner.func.id.startswith("_")
    }
    assert called == {"_clean_or_text"}


def test_spaces_inside_a_line_are_one_space():
    # a printed table pads its columns with runs of spaces that differ between two printings
    assert oregon._clean_or_side("$      8,085,000 (b)    Klamath College") == "$ 8,085,000 (b) Klamath College"


def test_new_law_markers_come_out_first_and_the_enrolled_layout_is_cleaned_all_the_same():
    """OPEN-1045 marks new law in ** (Enrolled papers too); the markers are stripped before the layout is cleaned, so
    a marked text cleans to exactly what the unmarked one does."""
    prior, raw = _pair("res_a_eng_changed")
    plain = oregon.clean_text(prior, raw, **KWARGS)
    marked_raw = raw.replace("Whereas", "**Whereas**").replace("State of Oregon", "**State of Oregon**")
    marked_prior = prior.replace("Whereas", "**Whereas**")
    assert "**" in marked_raw and "**" in marked_prior
    assert oregon.clean_text(marked_prior, marked_raw, **KWARGS) == plain
    # a marker right in front of the cover page's first line, or inside the signature block, changes nothing
    assert oregon.clean_text(prior, "**" + raw.lstrip() + "**", **KWARGS)[1].startswith("Whereas")
    # two numbered printings, one marked: only the markers go
    assert oregon.clean_text("a **b** c", "a b c", **KWARGS) == ("a b c", "a b c")
