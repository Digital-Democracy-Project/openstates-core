"""OPEN-1309: Maryland's cleaner must not report as changed two lines that differ only in the spacing next to a
paragraph label, a quotation mark, a bracket or a comma. The pairs are real stored comparison lines (Mac replica,
2026-12-05; OPEN-1308's reading of 1,820 comparisons found 5,730 of 57,422 changed lines of this kind, 850 comparisons).
"""

import re

import pytest

from openstates.cli.text_extract import _compare_texts
from openstates.ddp_states.md import _clean_md_text

SAME = [
    ("(1)Subject to the limitations", "(1) Subject to the limitations"),
    ("(D) (1)THE SECRETARY SHALL", "(D) (1) THE SECRETARY SHALL"),
    ("(III)“Education effort” means", "(III) “Education effort” means"),
    ("(N)“SUSTAINABLE ENERGY” MEANS", "(N) “SUSTAINABLE ENERGY” MEANS"),
    ("(B)“APPLICABLE PERCENTAGE” MEANS", "(B) “APPLICABLE PERCENTAGE” MEANS"),
    ("(3)(I) AFTER EXCEPT AS PROVIDED", "(3) (I) AFTER EXCEPT AS PROVIDED"),
    ("(H ) (1) IF A TENANT ELECTS", "(H) (1) IF A TENANT ELECTS"),
    ("( F) Before signing a contract", "(F) Before signing a contract"),
    ("(2)[Any] WITH THE EXCEPTION", "(2) [Any] WITH THE EXCEPTION"),
    ("(4) (2)$50,000 TO THE", "(4) (2) $50,000 TO THE"),
    ("(II)1. THE", "(II) 1. THE"),
    ("under any state or country , OR DISCIPLINED", "under any state or country, OR DISCIPLINED"),
    ("rovides hospital benefits ] AN ENTITY", "rovides hospital benefits] AN ENTITY"),
    ("highways ; and", "highways; and"),
    ("designated by a candidate[,] or", "designated by a candidate [,] or"),
    ("Our Future Grant [Pilot]Program.", "Our Future Grant [Pilot] Program."),
    ("(N) “OFFENSE”MEANS A FELONY", "(N) “OFFENSE” MEANS A FELONY"),
    ("Bridge (Dorchester County) ........ 5", "Bridge (Dorchester County)........ 5"),
    ("4.ESTABLISH THE PROCEDURE", "4.\nESTABLISH THE PROCEDURE"),
]


@pytest.mark.parametrize("a, b", SAME)
def test_spacing_only_pairs_clean_to_the_same_text(a, b):
    assert _clean_md_text(a) == _clean_md_text(b)


def _compare(prior, raw):
    return _compare_texts(
        prior,
        raw,
        jurisdiction_name="Maryland",
        is_bill=True,
        prior_media_type="application/pdf",
        cur_media_type="application/pdf",
    )


def test_a_spacing_only_pair_gives_an_empty_comparison_and_a_real_change_still_shows():
    prior, raw = "(1)Subject to the limitations.\n(2)THE SECRETARY SHALL", "(1) Subject to the limitations.\n(2) THE SECRETARY SHALL"
    assert _compare(prior, raw) == ""
    diff = _compare("(2)THE SECRETARY SHALL ACT.", "(2) THE COMMISSIONER SHALL ACT.")
    assert "-(2) THE SECRETARY SHALL ACT." in diff and "+(2) THE COMMISSIONER SHALL ACT." in diff


def test_text_that_is_not_a_label_is_left_alone():
    # a word run into a label-shaped word, a citation, a plural: the rules need a label standing on its own
    assert _clean_md_text("person(s)and the") == "person(s)and the"
    assert _clean_md_text("§ 5–101(a)(1) OF THIS ARTICLE") == "§ 5–101(a)(1) OF THIS ARTICLE"
    assert _clean_md_text("Article 27(b) applies") == "Article 27(b) applies"
    assert _clean_md_text("(Dorchester County) is") == "(Dorchester County) is"
    # two words the PDF ran together are not guessed apart
    assert _clean_md_text("GENERALLYASSISTING IN") == "GENERALLYASSISTING IN"


def test_the_rules_only_change_whitespace():
    text = "\n".join(a for a, _ in SAME) + "\nperson(s)and (a)(1)THE [x]y “A”b (1)\n(2) .\n1.5% 3.A"
    cleaned = _clean_md_text(text)
    assert re.sub(r"\s+", "", cleaned) == re.sub(r"\s+", "", text)
