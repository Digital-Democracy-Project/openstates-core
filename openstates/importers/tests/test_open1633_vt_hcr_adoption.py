"""OPEN-1633: Vermont's `classify_action` (openstates/ddp_states/vt.py) gives a House concurrent resolution's closing
adoption line ("Adopted pursuant to Joint Rule 16b") the `concurrence` label, which the stage rule reads as Passed both
chambers.

The actions are real, in stored order, with the organization they are stored under and the labels as stored (Mac replica
openstates_rds_repl_20260911, read 2026-12-12, session 2025-2026): HCR 253 (298 HCRs store the Senate's line first) and
HCR 34 (HCR 34-40 store the closing line first).
"""

import pytest

from openstates.ddp_states import apply_action_rules, state_rule
from openstates.ddp_states.vt import classify_action

CLOSING = "Adopted pursuant to Joint Rule 16b"
SENATE = "Adopted in concurrence per Joint Rule 16b"
HOUSE_MESSAGE = "Senate Message: Adopted in concurrence"
HCR253 = [
    ("lower", [], "On Consent Calendar"),
    ("lower", [], "On Consent Calendar"),
    ("upper", [], SENATE),
    ("lower", ["passage"], HOUSE_MESSAGE),
    ("lower", [], CLOSING),
    ("lower", [], "Ceremonial Reading"),
]
HCR34 = [
    ("lower", [], "On Consent Calendar"),
    ("lower", [], "On Consent Calendar"),
    ("lower", [], CLOSING),
    ("upper", [], SENATE),
    ("lower", ["passage"], HOUSE_MESSAGE),
]


def _labels(chamber, labels, text):
    return classify_action(description=text, classification=labels, chamber=chamber, date="2026-04-17")


@pytest.mark.parametrize("text", [CLOSING, "  adopted PURSUANT to joint rule 16B ", CLOSING + "\n"])
def test_the_closing_adoption_line_is_concurrence(text):
    assert _labels("lower", [], text) == ["concurrence"]
    # a second run changes nothing (the re-label pass refuses otherwise), and other labels stay
    assert _labels("lower", ["concurrence"], text) == ["concurrence"]
    assert _labels("lower", ["amendment-introduction"], text) == ["amendment-introduction", "concurrence"]


def test_real_hcrs_only_the_closing_line_changes():
    for hcr in (HCR253, HCR34):
        for chamber, labels, text in hcr:
            expected = labels + ["concurrence"] if text == CLOSING else labels
            assert _labels(chamber, labels, text) == expected, text


def test_the_senate_line_stays_untagged_so_passed_one_comes_first():
    # tagged `passage` it would be the first passage (the Senate's, before the House message) and read Passed both
    # with no Passed one chamber before it: 305 HCRs
    assert _labels("upper", [], SENATE) == []
    assert _labels("upper", [], SENATE.upper()) == []


def test_the_closing_line_is_not_a_passage_and_the_resolution_rule_is_unchanged():
    # `passage` by the House (the origin chamber) would be Passed one chamber, not Passed both
    assert "passage" not in _labels("lower", [], CLOSING)
    assert _labels("lower", [], "Adopted") == ["passage"]
    assert _labels("upper", [], "Adopted per Joint Rule 16b") == ["passage"]
    assert _labels("lower", [], "Adopted in concurrence pursuant to Joint Rule 16b") == ["passage"]


@pytest.mark.parametrize(
    "text",
    [
        "Adopted pursuant to Joint Rule 16b, as amended",
        "Adopted pursuant to Joint Rule 16",
        "Adopted pursuant to Rule 52",
        "Read and adopted pursuant to Joint Rule 16b",
    ],
)
def test_other_wordings_do_not_take_concurrence(text):
    assert "concurrence" not in _labels("lower", [], text)


def test_registered_for_vermont_and_applied_through_the_shared_helper():
    assert state_rule("vt", "classify_action") is classify_action
    assert apply_action_rules(
        classify_action,
        None,
        identifier="HCR 253",
        description=CLOSING,
        classification=[],
        chamber="lower",
        date="2026-04-17",
    ) == ["concurrence"]
