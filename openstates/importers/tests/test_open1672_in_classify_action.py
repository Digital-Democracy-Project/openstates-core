"""OPEN-1672: Indiana's `classify_action` (openstates/ddp_states/in.py), applied on import (OPEN-550) and by
`os-text-extract relabel in`.

The actions are real, in stored order, from the Mac replica (2026-12-13), session 2026, with the labels the scraper's
categorizer gave them and the organization they are stored under: Indiana HB 1032, SB 76, HB 1119 and HB 1122, each cut
to the lines that matter plus their neighbours. `ddp_states/in.py` cannot be imported by name (`in` is a keyword), so
the rule is read the way core reads it, through `state_rule`.
"""

import pytest

from openstates.cli.tests.test_open546_relabel import _bill, _labels
from openstates.ddp_states import state_rule
from openstates.importers import BillImporter
from openstates.importers.tests.test_open550_ne_classify_action import (
    _jurisdiction,
    _relabel_dry_run,
    _scraped,
    _stored,
)

IN = "ocd-jurisdiction/country:us/state:in/government"
classify_action = state_rule("in", "classify_action")

# (date, chamber, labels as scraped, text)
IN_HB1032 = [
    ("2025-12-04", "lower", ["amendment-failure", "failure"], "Amendment #13 (Gore) failed; Roll Call 16: yeas 28, nays 66"),
    ("2025-12-04", "lower", [], "Amendment #9 (Smith V) ruled out of order"),
    ("2025-12-04", "lower", ["reading-2"], "Second reading: ordered engrossed"),
    ("2025-12-05", "lower", ["passage", "reading-3"], "Third reading: passed; Roll Call 28: yeas 57, nays 41"),
    ("2025-12-05", "lower", ["failure"], "Motion to postpone indefinitely, failed Roll Call 27: yeas 28, nays 65"),
    ("2025-12-05", "lower", ["referral"], "Referred to the Senate"),
    ("2025-12-10", "upper", ["amendment-failure", "failure"], "Amendment #1 (Qaddoura) failed; voice vote"),
    ("2025-12-10", "upper", ["reading-2"], "Second reading: ordered engrossed"),
    ("2025-12-11", "upper", ["reading-3"], "Third reading: defeated; Roll Call 8: yeas 19, nays 31"),
]
IN_HB1032_RELABELLED = [
    ["amendment-failure"],
    [],
    ["reading-2"],
    ["passage", "reading-3"],
    [],
    ["referral"],
    ["amendment-failure"],
    ["reading-2"],
    ["reading-3", "failure"],
]

IN_SB76 = [
    ("2026-02-03", "lower", ["committee-passage"], "Committee report: amend do pass, adopted"),
    (
        "2026-02-10",
        "lower",
        ["failure"],
        "Recommitted to Committee on Veterans Affairs and Public Safety pursuant to House Rule 126.4; Failed, Roll Call 214: yeas 29, nays 67",
    ),
    ("2026-02-10", "lower", ["amendment-failure", "failure"], "Amendment #22 (DeLaney) failed; Roll Call 224: yeas 33, nays 63"),
    (
        "2026-02-10",
        "lower",
        ["failure"],
        "Recommitted to Committee on Veterans Affairs and Public Safety pursuant to House Rule 126.4; Failed;",
    ),
    (
        "2026-02-10",
        "lower",
        ["failure"],
        "Recommitted to Committee on Veterans Affairs and Public Safety pursuant to House Rule 126.4 failed;",
    ),
    ("2026-02-10", "lower", ["amendment-passage"], "Amendment #1 (Meltzer) prevailed; voice vote"),
    ("2026-02-12", "lower", ["passage", "reading-3"], "Third reading: passed; Roll Call 240: yeas 61, nays 28"),
]
IN_SB76_RELABELLED = [
    ["committee-passage"],
    [],
    ["amendment-failure"],
    [],
    [],
    ["amendment-passage"],
    ["passage", "reading-3"],
]

IN_HB1119 = [
    ("2026-01-27", "lower", ["amendment-passage"], "Amendment #2 (Zimmerman) prevailed; Division of the House: yeas 58, nays 32"),
    ("2026-01-27", "lower", ["amendment-failure", "failure"], "Amendment #9 (Morris) failed; voice vote"),
    ("2026-01-28", "lower", ["failure", "reading-3"], "Third reading: failed for lack of constitutional majority; Roll Call 142: yeas 48, nays 47"),
]
IN_HB1122 = [
    ("2026-02-02", "lower", ["passage", "reading-3"], "Third reading: passed; Roll Call 170: yeas 63, nays 15"),
    ("2026-02-24", "upper", ["reading-3"], "Third reading: defeated; Roll Call 235: yeas 17, nays 31"),
]


def _rule(description, labels, chamber="lower", date="2026-02-10"):
    return classify_action(description=description, classification=labels, chamber=chamber, date=date)


@pytest.mark.parametrize(
    "description,labels,expected",
    [
        # a lost amendment is not the bill failing: roll call, voice vote and division forms (real lines)
        ("Amendment #13 (Gore) failed; Roll Call 16: yeas 28, nays 66", ["amendment-failure", "failure"], ["amendment-failure"]),
        ("Amendment #1 (Qaddoura) failed; voice vote", ["amendment-failure", "failure"], ["amendment-failure"]),
        ("Amendment #25 (Harris) failed; Division of the House: yeas 41, nays 55", ["amendment-failure", "failure"], ["amendment-failure"]),
        ("Amendment #11 (Hunley) failed; Division of the Senate: yeas 13, nays 28", ["amendment-failure", "failure"], ["amendment-failure"]),
        # a lost motion to recommit, in the three forms SB 76 has, and a lost motion to postpone indefinitely
        (
            "Recommitted to Committee on Veterans Affairs and Public Safety pursuant to House Rule 126.4; Failed, Roll Call 214: yeas 29, nays 67",
            ["failure"],
            [],
        ),
        ("Recommitted to Committee on Veterans Affairs and Public Safety pursuant to House Rule 126.4; Failed;", ["failure"], []),
        ("Recommitted to Committee on Veterans Affairs and Public Safety pursuant to House Rule 126.4 failed;", ["failure"], []),
        ("Motion to postpone indefinitely, failed Roll Call 27: yeas 28, nays 65", ["failure"], []),
        # the bill's own defeat stays failure, or gets it
        (
            "Third reading: failed for lack of constitutional majority; Roll Call 142: yeas 48, nays 47",
            ["failure", "reading-3"],
            ["failure", "reading-3"],
        ),
        ("Third reading: defeated; Roll Call 8: yeas 19, nays 31", ["reading-3"], ["reading-3", "failure"]),
        ("Third reading: defeated; Roll Call 235: yeas 17, nays 31", ["reading-3"], ["reading-3", "failure"]),
        # lines that are not the bill failing keep every label they had (including the 37 recommitted lines with none)
        ("Recommitted to Committee on Ways and Means pursuant to House Rule 126.3", [], []),
        ("Amendment #1 (Meltzer) prevailed; voice vote", ["amendment-passage"], ["amendment-passage"]),
        ("Amendment #9 (Smith V) ruled out of order", [], []),
        ("Third reading: passed; Roll Call 28: yeas 57, nays 41", ["passage", "reading-3"], ["passage", "reading-3"]),
        ("Concurrence defeated; Roll Call 12: yeas 20, nays 28", [], []),
        ("Committee report: do pass, adopted", ["committee-passage"], ["committee-passage"]),
        # the scraper's own third-reading failure is untouched, and the line is not tagged twice
        ("Third reading: failed; Roll Call 9: yeas 20, nays 30", ["reading-3", "failure"], ["reading-3", "failure"]),
        ("Third reading: defeated; Roll Call 8: yeas 19, nays 31", ["reading-3", "failure"], ["reading-3", "failure"]),
    ],
)
def test_indianas_failure_label(description, labels, expected):
    assert _rule(description, labels) == expected


def test_the_rule_returns_a_new_list_and_leaves_its_input_alone():
    labels = ["amendment-failure", "failure"]
    out = _rule("Amendment #1 (Qaddoura) failed; voice vote", labels)
    assert out == ["amendment-failure"] and labels == ["amendment-failure", "failure"]
    same = ["reading-3"]
    assert _rule("Third reading: passed; Roll Call 1: yeas 1, nays 0", same) is not same


@pytest.mark.parametrize("actions", [IN_HB1032, IN_SB76, IN_HB1119, IN_HB1122])
def test_the_rule_is_stable_on_its_own_output(actions):
    for date, chamber, labels, description in actions:
        once = _rule(description, labels, chamber, date)
        assert _rule(description, once, chamber, date) == once


def test_the_rule_reads_the_text_not_the_organization():
    for chamber in ("upper", "lower", "legislature", None):
        assert _rule("Amendment #1 (Qaddoura) failed; voice vote", ["amendment-failure", "failure"], chamber) == [
            "amendment-failure"
        ]
        assert _rule("Third reading: defeated; Roll Call 8: yeas 19, nays 31", ["reading-3"], chamber) == [
            "reading-3",
            "failure",
        ]


def test_state_rule_finds_indianas_actions():
    assert state_rule("in", "classify_action") is classify_action
    assert state_rule("in", "classify_bill") is None


def _in():
    _jurisdiction(IN, "Indiana", session="2026", chambers=("lower", "upper", "legislature", "executive"))


@pytest.mark.django_db
def test_the_importer_applies_indianas_rule_and_a_rescrape_changes_nothing():
    _in()

    BillImporter(IN).import_item(_scraped(IN_HB1032, "HB 1032", session="2026", chamber="lower"))
    assert _stored("HB 1032") == IN_HB1032_RELABELLED

    _, what = BillImporter(IN).import_item(_scraped(IN_HB1032, "HB 1032", session="2026", chamber="lower"))
    assert what == "noop"
    assert _stored("HB 1032") == IN_HB1032_RELABELLED


@pytest.mark.django_db
def test_the_importer_relabels_sb76s_recommit_lines():
    _in()

    BillImporter(IN).import_item(_scraped(IN_SB76, "SB 76", session="2026", chamber="upper"))

    assert _stored("SB 76") == IN_SB76_RELABELLED


@pytest.mark.django_db
def test_relabel_in_finds_the_stored_lines_the_rule_changes():
    bills = [
        _bill(IN, "Indiana", "HB 1032", IN_HB1032),
        _bill(IN, "Indiana", "SB 76", IN_SB76),
        _bill(IN, "Indiana", "HB 1119", IN_HB1119),
        _bill(IN, "Indiana", "HB 1122", IN_HB1122),
    ]
    before = [_labels(b) for b in bills]

    result = _relabel_dry_run("in")

    assert result.exit_code == 0, result.output
    # 4 lost amendments lose `failure` (HB 1032 x2, SB 76, HB 1119) and 4 lost motions lose it (SB 76's 3 recommits,
    # HB 1032's postpone); the 2 defeated third readings (HB 1032, HB 1122 Senate) gain it; HB 1119's own
    # third-reading failure is unchanged
    assert "[DRY RUN] actions changed=10 unchanged=11" in result.output
    assert "action: amendment-failure, failure -> amendment-failure: 4" in result.output
    assert "action: failure -> (none): 4" in result.output
    assert "action: reading-3 -> reading-3, failure: 2" in result.output
    assert [_labels(b) for b in bills] == before


@pytest.mark.django_db
def test_relabel_finds_nothing_left_to_change_after_an_import():
    _in()
    BillImporter(IN).import_data(
        [
            _scraped(IN_HB1032, "HB 1032", session="2026", chamber="lower"),
            _scraped(IN_SB76, "SB 76", session="2026", chamber="upper"),
        ]
    )

    result = _relabel_dry_run("in")

    assert result.exit_code == 0, result.output
    assert "actions changed=0 unchanged=16" in result.output
