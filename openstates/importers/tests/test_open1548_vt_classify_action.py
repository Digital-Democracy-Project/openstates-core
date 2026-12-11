"""OPEN-1548: Vermont's `classify_action` (openstates/ddp_states/vt.py) gives a chamber's third-reading passage the
`passage` label.

The actions are real, in stored order, with the labels the scraper stored them with and the organization they are stored
under, from the Mac replica (2026-12-10, session 2025-2026): H 907 (House passes, Senate passes in concurrence with a
proposal of amendment, both chambers concur) and H 550 (House passes, Senate passes in concurrence).
"""

import pytest

from openstates.ddp_states import apply_action_rules, state_rule
from openstates.ddp_states.vt import classify_action

# (chamber, labels as stored, text)
H907 = [
    ("lower", ["reading-3"], "Read third time and passed"),
    ("upper", ["introduction"], "Read 1st time & referred to Committee on Government Operations"),
    (
        "upper",
        ["amendment-introduction", "reading-3"],
        "Read 3rd time & passed in concurrence with proposal of amendment",
    ),
    ("upper", ["passage"], "Rules suspended & messaged to House forthwith, on motion of Senator Baruth"),
    ("lower", ["amendment-introduction"], "Senate Message: Passed in concurrence with proposal of amendment"),
]
H550 = [
    ("lower", ["reading-3"], "Read third time and passed"),
    ("upper", ["reading-3"], "Read 3rd time & passed in concurrence"),
    ("lower", ["passage"], "Senate Message: Passed in concurrence"),
]


def _labels(chamber, labels, text):
    return classify_action(description=text, classification=labels, chamber=chamber, date="2026-05-15")


@pytest.mark.parametrize(
    "chamber,text",
    [
        ("lower", "Read third time and passed"),
        ("upper", "Read 3rd time & passed"),
        ("upper", "  read 3rd time & passed "),
    ],
)
def test_third_reading_passed_is_passage(chamber, text):
    assert _labels(chamber, ["reading-3"], text) == ["reading-3", "passage"]
    # a second run changes nothing (the re-label pass refuses otherwise)
    assert _labels(chamber, ["reading-3", "passage"], text) == ["reading-3", "passage"]


def test_real_bills_only_the_plain_third_reading_changes():
    for bill in (H907, H550):
        for chamber, labels, text in bill:
            expected = labels + ["passage"] if text in ("Read third time and passed",) else labels
            assert _labels(chamber, labels, text) == expected, text


@pytest.mark.parametrize(
    "text",
    [
        "Read 3rd time & passed in concurrence with proposal of amendment",
        "Read third time and passed in concurrence with proposal of amendment",
        "Read 3rd time & passed in concurrence",
        "Senate Message: Passed in concurrence with proposal of amendment",
        "Read 3rd time & adopted",
        "Third Reading ordered",
        "Read third time",
        "Read third time & passed",
        "Read 3rd time and passed",
    ],
)
def test_neighbours_keep_their_labels(text):
    assert _labels("upper", ["reading-3"], text) == ["reading-3"]


def test_registered_for_vermont_and_applied_through_the_shared_helper():
    assert state_rule("vt", "classify_action") is classify_action
    assert state_rule("wy", "classify_action") is not classify_action
    assert apply_action_rules(
        classify_action,
        None,
        identifier="H 907",
        description="Read third time and passed",
        classification=["reading-3"],
        chamber="lower",
        date="2026-02-25",
    ) == ["reading-3", "passage"]
