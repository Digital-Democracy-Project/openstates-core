"""OPEN-1581: Kansas's "Consent Calendar Passed" is the Senate's floor passage (openstates/ddp_states/ks.py).

The line is stored with no label, so a Senate-origin bill passed on the consent calendar had no Senate `passage` and read
"Passed both chambers" without "Passed one chamber" (12 bills). Every text, label, chamber and date below is real, from
the Mac replica (openstates_rds_repl_20260911, 2026-12-11, session 2025-2026): SB 8 whole, plus the neighbouring lines.
"""

import pytest

from openstates.ddp_states.ks import classify_action

# (date, chamber, labels as stored, text), oldest first: SB 8, Senate origin
SB8 = [
    ("2025-01-15", "upper", ["introduction"], "Introduced"),
    ("2025-01-16", "upper", ["referral-committee"], "Referred to Senate Committee on Transportation"),
    (
        "2025-01-28",
        "upper",
        ["committee-passage-favorable"],
        "Committee Report recommending bill be passed and placed on Consent Calendar by Senate Committee on "
        "Transportation",
    ),
    ("2025-02-06", "upper", [], "Consent Calendar Passed"),
    ("2025-02-07", "lower", ["introduction"], "Received and Introduced"),
    ("2025-03-10", "lower", ["passage"], "Final Action - Passed; Yea 119, Nay 0, Absent 6"),
    ("2025-03-24", "upper", ["executive-signature"], "Approved by Governor on Friday, March 21, 2025"),
]
WITHDRAWN = ("2025-03-01", "upper", [], "Withdrawn from Consent Calendar and placed on General Orders")


def _rule(description, labels, chamber="upper", date="2025-02-06"):
    return classify_action(description=description, classification=labels, chamber=chamber, date=date)


def test_the_senates_consent_calendar_passage_gets_passage():
    assert _rule("Consent Calendar Passed", []) == ["passage"]


def test_a_whole_bill_gets_exactly_one_new_label():
    out = [(d, c, _rule(t, l, c, d), t) for d, c, l, t in SB8]
    changed = [(a, b) for a, b in zip(SB8, out) if a[2] != b[2]]
    assert len(changed) == 1 and changed[0][1][2] == ["passage"] and changed[0][1][3] == "Consent Calendar Passed"


@pytest.mark.parametrize(
    "date,chamber,labels,description",
    [
        WITHDRAWN,
        ("2025-01-28", "upper", ["committee-passage-favorable"], SB8[2][3]),
        ("2025-03-10", "lower", ["passage"], "Final Action - Passed; Yea 119, Nay 0, Absent 6"),
        ("2025-02-06", "lower", [], "Consent Calendar Passed"),  # never stored in the House; not guessed at
        ("2025-02-06", "upper", [], "Consent Calendar Passed over"),
    ],
)
def test_every_other_line_is_left_alone(date, chamber, labels, description):
    assert _rule(description, labels, chamber, date) == labels


def test_other_labels_stay_and_passage_is_not_doubled():
    assert _rule("Consent Calendar Passed", ["reading-3"]) == ["reading-3", "passage"]
    assert _rule("Consent Calendar Passed", ["passage"]) == ["passage"]


def test_the_input_is_left_alone():
    labels = []
    assert _rule("Consent Calendar Passed", labels) == ["passage"] and labels == []


@pytest.mark.parametrize("date,chamber,labels,description", SB8 + [WITHDRAWN])
def test_the_rule_is_stable_on_its_own_output(date, chamber, labels, description):
    once = _rule(description, labels, chamber, date)
    assert _rule(description, once, chamber, date) == once
