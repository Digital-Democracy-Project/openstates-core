"""OPEN-982: Washington's `classify_action` (openstates/ddp_states/wa.py), applied on import (OPEN-550) and by
`os-text-extract relabel wa`. The rule is the broker's `_read_washington` (BROKER-474), moved unchanged.

The actions are real, in stored order, from the Mac replica (2026-11-29, session 2025-2026) with the labels the
scraper's categorizer gave them: HB 1003 whole (a bill each chamber passed, then signed, then the Governor signed), and
the closing lines of HB 1009 (the House concurs in the Senate's amendments, so its vote is "Passed final passage").
Neither carries a member name.
"""

from unittest import mock

import pytest
from click.testing import CliRunner

from openstates.cli.tests.test_open546_relabel import _bill, _labels
from openstates.cli.text_extract import relabel
from openstates.data.models import Bill, BillAction
from openstates.ddp_states import state_rule
from openstates.ddp_states.wa import classify_action
from openstates.importers import BillImporter
from openstates.importers.tests.test_open550_ne_classify_action import _jurisdiction, _scraped, _stored

WA = "ocd-jurisdiction/country:us/state:wa/government"
AK = "ocd-jurisdiction/country:us/state:ak/government"
SESSION = "2025-2026"

R3 = ["reading-3"]

# (date, chamber, labels as scraped, text)
WA_HB1003 = [
    ("2024-12-02", "lower", ["filing"], "Prefiled for introduction."),
    ("2025-01-13", "lower", ["reading-1", "referral-committee"], "First reading, referred to Housing."),
    ("2025-01-13", "lower", [], "Public hearing in the House Committee on Housing at 1:30 PM."),
    ("2025-01-16", "lower", [], "Executive action taken in the House Committee on Housing at 8:00 AM."),
    ("2025-01-16", "lower", ["committee-passage-favorable"], "HOUS - Majority; do pass."),
    ("2025-01-16", "lower", ["committee-passage-unfavorable"], "Minority; do not pass."),
    ("2025-01-20", "lower", ["referral-committee"], "Referred to Rules 2 Review."),
    ("2025-02-05", "lower", ["reading-2"], "Rules Committee relieved of further consideration.  Placed on second reading."),
    ("2025-02-06", "lower", R3, "Rules suspended.  Placed on Third Reading."),
    ("2025-02-06", "lower", R3, "Third reading, passed; yeas, 91; nays, 5; absent, 0; excused, 2."),
    ("2025-02-07", "upper", ["reading-1", "referral-committee"], "First reading, referred to Housing."),
    ("2025-03-19", "upper", ["committee-passage-favorable"], "HSG - Majority; do pass."),
    ("2025-03-26", "upper", ["reading-2"], "Placed on second reading by Rules Committee."),
    ("2025-04-03", "upper", R3, "Rules suspended.  Placed on Third Reading."),
    ("2025-04-03", "upper", R3, "Third reading, passed; yeas, 48; nays, 0; absent, 0; excused, 1."),
    ("2025-04-04", "lower", ["passage"], "Speaker signed."),
    ("2025-04-07", "upper", ["passage"], "President signed."),
    ("2025-04-08", "executive", ["executive-receipt"], "Delivered to Governor."),
    ("2025-04-11", "executive", ["executive-signature"], "Governor signed."),
    ("2025-04-11", "executive", ["became-law"], "Chapter 44, 2025 Laws."),
    ("2025-04-11", "executive", ["became-law"], "Effective date 7/27/2025."),
]
# the same, as Washington's rule reads them: each chamber's floor vote is a passage, the two signatures are not
WA_HB1003_RELABELLED = [list(labels) for _, _, labels, _ in WA_HB1003]
WA_HB1003_RELABELLED[9] = ["reading-3", "passage"]
WA_HB1003_RELABELLED[14] = ["reading-3", "passage"]
WA_HB1003_RELABELLED[15] = []
WA_HB1003_RELABELLED[16] = []

# the closing lines of HB 1009: the Senate's floor vote, the House's concurrence and its final passage, the signatures
WA_HB1009_END = [
    ("2025-03-26", "upper", R3, "Third reading, passed; yeas, 49; nays, 0; absent, 0; excused, 0."),
    ("2025-04-19", "lower", [], "House concurred in Senate amendments."),
    ("2025-04-19", "lower", ["passage"], "Passed final passage; yeas, 95; nays, 0; absent, 0; excused, 3."),
    ("2025-04-22", "lower", ["passage"], "Speaker signed."),
    ("2025-04-23", "upper", ["passage"], "President signed."),
    ("2025-04-24", "executive", ["executive-receipt"], "Delivered to Governor."),
]
WA_HB1009_END_RELABELLED = [list(labels) for _, _, labels, _ in WA_HB1009_END]
WA_HB1009_END_RELABELLED[0] = ["reading-3", "passage"]
WA_HB1009_END_RELABELLED[3] = []
WA_HB1009_END_RELABELLED[4] = []


def _rule(description, labels, chamber="upper", date="2025-04-03"):
    return classify_action(description=description, classification=labels, chamber=chamber, date=date)


@pytest.mark.parametrize(
    "description,labels,expected",
    [
        # the chamber's floor vote gains `passage`, after the labels it has
        ("Third reading, passed; yeas, 91; nays, 5; absent, 0; excused, 2.", ["reading-3"], ["reading-3", "passage"]),
        ("Third reading, passed; yeas, 48; nays, 0; absent, 0; excused, 1.", ["reading-3"], ["reading-3", "passage"]),
        # the wording the broker allowed for, and a lower-case or bare one
        ("Third reading, final passage, passed; yeas, 48; nays, 0.", ["reading-3"], ["reading-3", "passage"]),
        ("third reading, passed", ["reading-3"], ["reading-3", "passage"]),
        # a floor vote that already has `passage` keeps it once
        ("Third reading, passed; yeas, 48; nays, 0.", ["reading-3", "passage"], ["reading-3", "passage"]),
        # the two signatures lose it
        ("Speaker signed.", ["passage"], []),
        ("President signed.", ["passage"], []),
        ("President signed", ["passage"], []),
        # labels other than `passage` are never touched, nor is their order
        ("Speaker signed.", ["reading-3", "passage", "filing"], ["reading-3", "filing"]),
        # the last chamber's vote, a resolution's adoption and every other line are as given
        ("Passed final passage; yeas, 95; nays, 0; absent, 0; excused, 3.", ["passage"], ["passage"]),
        ("Third reading, adopted.", ["reading-3", "passage"], ["reading-3", "passage"]),
        ("Adopted.", ["passage"], ["passage"]),
        ("Rules suspended.  Placed on Third Reading.", ["reading-3"], ["reading-3"]),
        ("Speaker signed.", [], []),
        # constructed: a failed third reading is not a passage and gets none
        ("Third reading, failed; yeas, 40; nays, 58.", ["reading-3"], ["reading-3"]),
    ],
)
def test_a_floor_vote_is_a_passage_and_a_signature_is_not(description, labels, expected):
    assert _rule(description, labels) == expected


def test_the_rule_returns_a_new_list_and_leaves_its_input_alone():
    labels = ["reading-3"]
    out = _rule("Third reading, passed; yeas, 48; nays, 0.", labels)
    assert out == ["reading-3", "passage"] and out is not labels
    assert labels == ["reading-3"]
    signed = ["passage"]
    _rule("Speaker signed.", signed)
    assert signed == ["passage"]


@pytest.mark.parametrize("date,chamber,labels,description", WA_HB1003 + WA_HB1009_END)
def test_the_rule_is_stable_on_its_own_output(date, chamber, labels, description):
    once = _rule(description, labels, chamber, date)
    assert _rule(description, once, chamber, date) == once


def test_the_rule_gives_the_stored_bills_their_relabelled_sequences():
    assert [_rule(d, labels, c, dt) for dt, c, labels, d in WA_HB1003] == WA_HB1003_RELABELLED
    assert [_rule(d, labels, c, dt) for dt, c, labels, d in WA_HB1009_END] == WA_HB1009_END_RELABELLED


def test_state_rule_finds_washington():
    assert state_rule("wa", "classify_action") is classify_action
    assert state_rule("wa", "classify_bill") is None


@pytest.mark.django_db
def test_the_importer_applies_washingtons_rule_to_every_action():
    _jurisdiction(WA, "Washington", session=SESSION, chambers=("upper", "lower", "executive"))

    BillImporter(WA).import_data([_scraped(WA_HB1003, "HB 1003", SESSION, "lower")])

    assert _stored("HB 1003") == WA_HB1003_RELABELLED
    # nothing else about the actions changes: text, dates and order stay as scraped
    stored = BillAction.objects.order_by("order")
    assert [a.description for a in stored] == [d for *_, d in WA_HB1003]
    assert [str(a.date) for a in stored] == [dt for dt, *_ in WA_HB1003]
    # the bill's passage date is now the Senate's floor vote, not the day the President signed
    assert Bill.objects.get().latest_passage_date == "2025-04-03"


@pytest.mark.django_db
def test_a_rescrape_of_a_relabelled_bill_changes_nothing():
    _jurisdiction(WA, "Washington", session=SESSION, chambers=("upper", "lower", "executive"))
    BillImporter(WA).import_item(_scraped(WA_HB1003, "HB 1003", SESSION, "lower"))

    _, what = BillImporter(WA).import_item(_scraped(WA_HB1003, "HB 1003", SESSION, "lower"))

    assert what == "noop"
    assert _stored("HB 1003") == WA_HB1003_RELABELLED


@pytest.mark.django_db
def test_a_state_without_a_module_imports_its_labels_unchanged():
    assert state_rule("ak", "classify_action") is None
    _jurisdiction(AK, "Alaska", session=SESSION, chambers=("upper", "lower", "executive"))

    BillImporter(AK).import_data([_scraped(WA_HB1003, "HB 1003", SESSION, "lower")])

    assert _stored("HB 1003") == [list(labels) for _, _, labels, _ in WA_HB1003]


def _relabel_dry_run(state):
    with mock.patch("openstates.cli.text_extract.init_django"):
        return CliRunner().invoke(relabel, [state, "--dry-run"])


@pytest.mark.django_db
def test_relabel_wa_finds_the_stored_lines_the_rule_changes_and_writes_nothing():
    bill = _bill(WA, "Washington", "HB 1003", WA_HB1003)
    before = _labels(bill)

    result = _relabel_dry_run("wa")

    assert result.exit_code == 0, result.output
    assert "[DRY RUN] actions changed=4 unchanged=17" in result.output
    assert "action: passage -> (none): 2" in result.output
    assert _labels(bill) == before


@pytest.mark.django_db
def test_relabel_finds_nothing_left_to_change_after_an_import():
    # the importer and the relabel pass read an action the same way, so they agree
    _jurisdiction(WA, "Washington", session=SESSION, chambers=("upper", "lower", "executive"))
    BillImporter(WA).import_data([_scraped(WA_HB1003, "HB 1003", SESSION, "lower")])

    result = _relabel_dry_run("wa")

    assert result.exit_code == 0, result.output
    assert "actions changed=0 unchanged=21" in result.output
