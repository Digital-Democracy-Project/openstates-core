"""OPEN-1582: Kansas's whole-bill veto-override lines are labelled (openstates/ddp_states/ks.py).

The 70 override lines of 2025-2026 were stored with no label, so a bill whose veto was overridden (SB 269) read Vetoed.
Every text, label, chamber and date below is real, from the Mac replica (openstates_rds_repl_20260911, 2026-12-11,
session 2025-2026): the tail of SB 269 (overridden in both chambers), HB 2626 (the House's override failed) and SB 79
(only the Senate overrode), plus the neighbouring lines and two line-item lines.
"""

import pytest

from openstates.ddp_states import apply_action_rules
from openstates.ddp_states.ks import classify_action, classify_bill_action

# (identifier, date, chamber, labels as stored, text)
SB269_TAIL = [
    ("SB 269", "2025-04-10", "upper", [], "Enrolled and presented to Governor on Monday, March 31, 2025"),
    (
        "SB 269",
        "2025-04-10",
        "upper",
        ["executive-veto"],
        "Vetoed by Governor; Returned to Senate on Wednesday, April 9, 2025",
    ),
    ("SB 269", "2025-04-10", "upper", [], "Motion to override veto prevailed; Yea 30, Nay 10"),
    ("SB 269", "2025-04-10", "lower", [], "Motion to override veto prevailed; Yea 87, Nay 37, Absent 1"),
]
HB2626_TAIL = [
    (
        "HB 2626",
        "2026-04-09",
        "lower",
        ["executive-veto"],
        "Vetoed by Governor; Returned to House on Wednesday, April 8, 2026",
    ),
    ("HB 2626", "2026-04-09", "lower", [], "Motion to override veto failed; Veto sustained; Yea 81, Nay 42, Absent 2"),
]
SB79_OVERRIDE = ("SB 79", "2025-04-10", "upper", [], "Motion to override veto prevailed; Yea 29, Nay 11")
LINE_ITEM = [
    (
        "HB 2007",
        "2025-04-01",
        "lower",
        ["executive-veto-line-item"],
        "Motion to override line item veto prevailed; Line item veto 37(a) overridden; Yea 87, Nay 36, Absent 2",
    ),
    (
        "HB 2007",
        "2025-04-01",
        "lower",
        ["executive-veto-line-item"],
        "Motion to override line item veto failed; Line item veto 15(b), 15(c)",
    ),
]


def _rules(ident, date, chamber, labels, text):
    return apply_action_rules(
        classify_action,
        classify_bill_action,
        identifier=ident,
        description=text,
        classification=labels,
        chamber=chamber,
        date=date,
    )


def test_a_prevailed_override_is_veto_override_passage_in_the_first_chamber():
    # the bill came from the Senate: its own chamber's override is the first, which does not make it law
    assert _rules(*SB269_TAIL[2]) == ["veto-override-passage"]


def test_the_second_chambers_prevailed_override_is_also_became_law():
    assert _rules(*SB269_TAIL[3]) == ["veto-override-passage", "became-law"]


def test_a_house_bill_reads_the_chambers_the_other_way_round():
    house_first = ("HB 2002", "2025-04-10", "lower", [], "Motion to override veto prevailed; Yea 87, Nay 37")
    senate_second = ("HB 2002", "2025-04-10", "upper", [], "Motion to override veto prevailed; Yea 30, Nay 10")
    assert _rules(*house_first) == ["veto-override-passage"]
    assert _rules(*senate_second) == ["veto-override-passage", "became-law"]


def test_a_failed_override_is_veto_override_failure_and_never_law():
    assert _rules(*HB2626_TAIL[1]) == ["veto-override-failure"]


def test_a_failed_override_in_the_second_chamber_is_not_law_either():
    senate_second = (
        "HB 2002",
        "2025-04-10",
        "upper",
        [],
        "Motion to override veto failed; Veto sustained; Yea 20, Nay 20",
    )
    assert _rules(*senate_second) == ["veto-override-failure"]


def test_one_chamber_overriding_alone_does_not_make_law():
    assert _rules(*SB79_OVERRIDE) == ["veto-override-passage"]


@pytest.mark.parametrize("line", LINE_ITEM)
def test_line_item_overrides_are_left_alone(line):
    assert _rules(*line) == line[3]


@pytest.mark.parametrize(
    "ident,date,chamber,labels,text",
    [
        SB269_TAIL[0],
        SB269_TAIL[1],
        HB2626_TAIL[0],
        (
            "SB 24",
            "2025-04-11",
            "lower",
            [],
            "The Legislature having adjourned sine die on April 11, 2025, there was no opportunity to reconsider and the veto is sustained.",
        ),
        ("SB 79", "2025-04-11", "lower", [], "No motion to reconsider vetoed bill; Veto sustained"),
        ("HB 2007", "2025-04-01", "lower", [], "Approved by Governor except line item veto of 35a, 40d"),
    ],
)
def test_every_other_line_is_left_alone(ident, date, chamber, labels, text):
    assert _rules(ident, date, chamber, labels, text) == labels


def test_a_whole_bill_gets_exactly_the_override_labels():
    out = [_rules(*a) for a in SB269_TAIL]
    assert [o for a, o in zip(SB269_TAIL, out) if o != a[3]] == [
        ["veto-override-passage"],
        ["veto-override-passage", "became-law"],
    ]


def test_other_labels_stay_and_nothing_is_doubled():
    assert _rules("SB 269", "2025-04-10", "lower", ["reading-3"], SB269_TAIL[3][4]) == [
        "reading-3",
        "veto-override-passage",
        "became-law",
    ]
    assert _rules(*SB269_TAIL[3][:3], ["veto-override-passage", "became-law"], SB269_TAIL[3][4]) == [
        "veto-override-passage",
        "became-law",
    ]


def test_the_input_is_left_alone():
    labels = []
    _rules("SB 269", "2025-04-10", "lower", labels, SB269_TAIL[3][4])
    assert labels == []


def test_a_bill_without_a_known_origin_gets_no_became_law():
    assert _rules("", "2025-04-10", "lower", [], SB269_TAIL[3][4]) == ["veto-override-passage"]


@pytest.mark.parametrize("line", SB269_TAIL + HB2626_TAIL + [SB79_OVERRIDE] + LINE_ITEM)
def test_the_rules_are_stable_on_their_own_output(line):
    once = _rules(*line)
    assert _rules(line[0], line[1], line[2], once, line[4]) == once
