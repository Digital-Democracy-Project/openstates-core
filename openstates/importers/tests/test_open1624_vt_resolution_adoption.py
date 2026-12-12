"""OPEN-1624: Vermont's `classify_action` (openstates/ddp_states/vt.py) gives a resolution's adoption the `passage` label.

The actions are real, in stored order, with the organization they are stored under and no label (Mac replica
openstates_rds_repl_20260911, read 2026-12-12, session 2025-2026): HR 12 (House simple resolution, adopted on a roll
call), HR 1, SCR 13 (Senate concurrent resolution adopted by the Senate, then in concurrence by the House) and SCR 12,
whose stored order puts the House's concurrence before the Senate's adoption.
"""

import pytest

from openstates.ddp_states import apply_action_rules, state_rule
from openstates.ddp_states.vt import classify_action

# (chamber the action is stored under, labels as stored, text)
HR12 = [
    ("lower", [], "Read and placed on Calendar for Action pursuant to Rule 52"),
    ("lower", [], "Action Calendar: On Action Calendar pursuant to Rule 52"),
    ("lower", [], "Rep. Donahue of Northfield demanded yeas and nays"),
    ("lower", [], "Adopted"),
    ("lower", [], "Which was agreed to on a Roll Call Passed -- Needed 66 of 131 to Pass -- Yeas = 106, Nays = 25"),
]
HR1 = [("lower", [], "Read and adopted")]
SCR13 = [
    ("lower", [], "On Consent Calendar"),
    ("upper", [], "Adopted per Joint Rule 16b"),
    ("lower", [], "Adopted in concurrence pursuant to Joint Rule 16b"),
    ("upper", [], "House message: House adopted in concurrence"),
    ("upper", [], "As adopted by Senate and House"),
]
SCR12 = [
    ("lower", [], "Adopted in concurrence pursuant to Joint Rule 16b"),
    ("upper", [], "House message: House adopted in concurrence"),
    ("upper", [], "Adopted per Joint Rule 16b"),
]
ADOPTIONS = {
    "Read and adopted",
    "Adopted",
    "Adopted by Senate",
    "Adopted per Joint Rule 16b",
    "Adopted in concurrence pursuant to Joint Rule 16b",
}


def _labels(chamber, labels, text):
    return classify_action(description=text, classification=labels, chamber=chamber, date="2026-05-15")


@pytest.mark.parametrize("text", sorted(ADOPTIONS) + ["  read AND adopted ", "adopted\n"])
def test_a_resolutions_adoption_is_passage(text):
    assert _labels("lower", [], text) == ["passage"]
    # a second run changes nothing (the re-label pass refuses otherwise), and other labels stay
    assert _labels("lower", ["passage"], text) == ["passage"]
    assert _labels("lower", ["amendment-introduction"], text) == ["amendment-introduction", "passage"]


def test_real_resolutions_only_the_adoption_lines_change():
    for resolution in (HR12, HR1, SCR13, SCR12):
        for chamber, labels, text in resolution:
            expected = labels + ["passage"] if text in ADOPTIONS else labels
            assert _labels(chamber, labels, text) == expected, text


@pytest.mark.parametrize(
    "text",
    [
        "House message: House adopted in concurrence",
        "As adopted by Senate and House",
        "As adopted by Senate",
        "Adopted in concurrence",
        "Adopted in concurrence per Joint Rule 16b",
        "Adopted pursuant to Joint Rule 16b",
        "Adopted in concurrence with proposal of amendment, as offered by Rep. Arsenault of Williston",
        "Read 3rd time & adopted",
        "Read and adopted in concurrence",
        "Resolutions for Adoption",
        "Committee of Conference report adopted",
        "Which was agreed to on a Roll Call Passed -- Needed 66 of 131 to Pass -- Yeas = 106, Nays = 25",
        "Recommendation of amendment by Committee on Judiciary agreed to",
    ],
)
def test_neighbours_keep_their_labels(text):
    assert _labels("upper", [], text) == []


def test_the_adoption_lines_give_the_stage_rule_one_passage_per_chamber():
    # the stage rule reads `passage` against the origin chamber: HR 12 (origin lower) has one passage by the House,
    # SCR 13 (origin upper) one by the Senate and one by the House
    def passages(resolution):
        return [c for c, labels, text in resolution if "passage" in _labels(c, labels, text)]

    assert passages(HR12) == ["lower"]
    assert passages(SCR13) == ["upper", "lower"]


def test_registered_for_vermont_and_applied_through_the_shared_helper():
    assert state_rule("vt", "classify_action") is classify_action
    assert apply_action_rules(
        classify_action,
        None,
        identifier="HR 12",
        description="Adopted",
        classification=[],
        chamber="lower",
        date="2026-01-29",
    ) == ["passage"]
