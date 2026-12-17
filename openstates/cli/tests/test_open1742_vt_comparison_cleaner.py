"""OPEN-1742: Vermont's pre-diff cleaner (`ddp_states/vt.py clean_text`): the "Page N of M" footer lines the PDF reader
leaves in the stored text are left out of a comparison on BOTH sides, so a comparison reads the same whether the older
version's stored text has been cleaned yet or not (the order of the stored-text cleaner reaching the archiver and the
`refresh-extraction` run stops mattering).

The lines are shaped like the real S.9 (2025-2026) prints on the Mac replica, with the sentences made generic.
"""

import pytest

from openstates.cli.text_extract import _compare_texts, apply_prediff_cleaning
from openstates.ddp_states._stored_text import clean_stored_text

PDF = "application/pdf"
OLD = (
    "Page 1 of 4\nS.9\nAn act relating to a thing\nSec. 1. 12 V.S.A. § 1 is amended to read:\n"
    "(a) The court shall designate a person.\nPage 2 of 4\n(b) The person shall inform the applicant.\n"
    "Page 3 of 4\n(c) The order is delivered.\n"
)
NEW = (
    "Page 1 of 4\nS.9\nAn act relating to a thing\nSec. 1. 12 V.S.A. § 1 is amended to read:\n"
    "(a) The court shall designate an authorized person.\nPage 2 of 4\n(b) The person shall inform the applicant.\n"
    "(c) The order is delivered.\n"
)


def compare(old, new, state="Vermont", prior_media=PDF, cur_media=PDF):
    return _compare_texts(
        old, new, jurisdiction_name=state, is_bill=True, prior_media_type=prior_media, cur_media_type=cur_media
    )


def clean(text):
    return clean_stored_text(text, "vt", PDF)


def debris_lines(diff):
    return [x for x in diff.split("\n") if x[:3] not in ("---", "+++") and x[1:].startswith("Page ")]


def test_the_footer_lines_are_not_in_a_comparison():
    out = compare(OLD, NEW)
    assert debris_lines(out) == []
    assert "-(a) The court shall designate a person." in out
    assert "+(a) The court shall designate an authorized person." in out


def test_a_comparison_is_the_same_whichever_side_is_already_clean():
    # the order v218 and the refresh run in: noisy old with clean new, both noisy, both clean
    noisy_both = compare(OLD, NEW)
    assert compare(OLD, clean(NEW)) == noisy_both
    assert compare(clean(OLD), clean(NEW)) == noisy_both
    assert compare(clean(OLD), NEW) == noisy_both


def test_without_the_cleaner_the_mixed_pair_shows_every_footer_as_a_change():
    # the same pair through a state with no cleaner: the three removed footer lines are in the comparison
    mixed = compare(OLD, clean(NEW), state="Rhode Island")
    assert len(debris_lines(mixed)) == 3


def test_the_inputs_are_not_changed():
    before = (OLD, NEW)
    apply_prediff_cleaning(
        OLD, NEW, jurisdiction_name="Vermont", is_bill=True, prior_media_type=PDF, cur_media_type=PDF
    )
    assert (OLD, NEW) == before


@pytest.mark.parametrize("footer", ["Page 1 of 4", "Page 12 of 181", "  Page 3 of 25  ", "\tPage 3 of 25"])
def test_a_footer_line_is_dropped_from_both_sides(footer):
    prior, raw = apply_prediff_cleaning(
        "a\n%s\nb" % footer,
        "a\n%s\nc" % footer,
        jurisdiction_name="Vermont",
        is_bill=True,
        prior_media_type=PDF,
        cur_media_type=PDF,
    )
    assert (prior, raw) == ("a\nb", "a\nc")


@pytest.mark.parametrize(
    "line",
    [
        "see Page 3 of 25 of the act",  # a sentence that carries one
        "Page 3 of 25 and more words",
        "Page 3 of 12345",  # five digits: not the footer shape
        "page 3 of 25",  # the printed footer is capitalised
        "Page 3 of",
        "of 25",  # Virginia's and Massachusetts's tail is not Vermont's shape
        "Page 3 of 25\x0c",  # a page break stays
    ],
)
def test_a_line_that_only_looks_like_a_footer_is_kept(line):
    text = "a\n%s\nb" % line
    assert apply_prediff_cleaning(
        text, text, jurisdiction_name="Vermont", is_bill=True, prior_media_type=PDF, cur_media_type=PDF
    ) == (text, text)


def test_other_media_types_and_other_states_are_left_as_they_are():
    text = "a\nPage 3 of 25\nb"
    for media in ("text/html", "application/xml"):
        assert apply_prediff_cleaning(
            text, text, jurisdiction_name="Vermont", is_bill=True, prior_media_type=media, cur_media_type=media
        ) == (text, text)
    assert apply_prediff_cleaning(
        text, text, jurisdiction_name="Rhode Island", is_bill=True, prior_media_type=PDF, cur_media_type=PDF
    ) == (text, text)


def test_a_bill_with_no_footers_compares_exactly_as_before():
    a = "S.9\nAn act relating to a thing\nSec. 1. amended\n"
    b = "S.9\nAn act relating to a thing\nSec. 1. amended again\n"
    assert compare(a, b) == compare(a, b, state="Rhode Island")
