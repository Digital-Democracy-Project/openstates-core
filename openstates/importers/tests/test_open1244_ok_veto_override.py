"""OPEN-1244: Oklahoma's `classify_bill_action` (openstates/ddp_states/ok.py) gives the second chamber's passed veto
override `became-law`, applied on import (OPEN-550) and by `os-text-extract relabel ok`.

The actions are real, in stored order, from the Mac replica (2026-12-03, sessions 2025), cut to the lines from "Sent to
Governor" on: HB 1819 (the Senate's first override vote failed, a second passed), SB 443 (Senate bill), HB 1576 (the
House's override is stored before the Senate's), and HB 1521 (the House overrode, the Senate never voted: not law). The
first three were read on oklegislature.gov (BillInfo), 2026-12-03, and end "Filed with Secretary of State".
"""

import pytest

from openstates.cli.tests.test_open546_relabel import _bill, _labels
from openstates.data.models import Bill
from openstates.ddp_states import state_rule
from openstates.ddp_states.ok import classify_bill_action
from openstates.importers import BillImporter
from openstates.importers.tests.test_open550_ne_classify_action import (
    _jurisdiction,
    _relabel_dry_run,
    _scraped,
    _stored,
)

OK = "ocd-jurisdiction/country:us/state:ok/government"
OVERRIDE = "veto-override-passage"

# (date, chamber, labels as scraped, text)
OK_HB1819 = [
    ("2025-05-01", "lower", ["executive-receipt"], "Sent to Governor"),
    ("2025-05-07", "lower", ["executive-veto"], "Vetoed 05/07/2025"),
    ("2025-05-29", "lower", [OVERRIDE], "Veto overridden:  Ayes: 74  Nays: 14"),
    ("2025-05-29", "lower", [], "To Senate"),
    ("2025-05-29", "upper", [], "Veto override failed:  Ayes: 30  Nays: 15"),
    ("2025-05-29", "upper", [OVERRIDE], "Veto overridden:  Ayes: 33  Nays: 11"),
    ("2025-05-29", "upper", [], "Measure returned to House"),
    ("2025-05-29", "lower", [], "Filed with Secretary of State"),
]
OK_HB1819_RELABELLED = [["executive-receipt"], ["executive-veto"], [OVERRIDE], [], [], [OVERRIDE, "became-law"], [], []]

OK_SB443 = [
    ("2025-05-15", "upper", ["executive-receipt"], "Sent to Governor"),
    ("2025-05-21", "upper", ["executive-veto"], "Vetoed 05/21/2025"),
    ("2025-05-29", "upper", [OVERRIDE], "Veto overridden:  Ayes: 46  Nays: 1"),
    ("2025-05-29", "lower", [], "Veto override message received"),
    ("2025-05-29", "lower", [OVERRIDE], "Veto overridden:  Ayes: 76  Nays: 5"),
    ("2025-05-29", "upper", [], "Filed with Secretary of State"),
]
OK_SB443_RELABELLED = [["executive-receipt"], ["executive-veto"], [OVERRIDE], [], [OVERRIDE, "became-law"], []]

# the House's override line is dated after the Senate's and stored before it
OK_HB1576 = [
    ("2025-05-22", "lower", ["executive-receipt"], "Sent to Governor"),
    ("2025-05-28", "lower", ["executive-veto"], "Vetoed 05/28/2025"),
    ("2025-05-30", "lower", [OVERRIDE], "Veto overridden:  Ayes: 76  Nays: 12"),
    ("2025-05-29", "upper", [OVERRIDE], "Veto overridden:  Ayes: 36  Nays: 9"),
    ("2025-05-29", "lower", [], "Filed with Secretary of State"),
]
OK_HB1576_RELABELLED = [["executive-receipt"], ["executive-veto"], [OVERRIDE], [OVERRIDE, "became-law"], []]

OK_HB1521 = [
    ("2025-05-22", "lower", ["executive-receipt"], "Sent to Governor"),
    ("2025-05-28", "lower", ["executive-veto"], "Vetoed 05/28/2025"),
    ("2025-05-29", "lower", [OVERRIDE], "Veto overridden:  Ayes: 78  Nays: 0"),
    ("2025-05-29", "lower", [], "To Senate"),
]


def _rule(identifier, description, labels, chamber, date="2025-05-29"):
    return classify_bill_action(
        identifier=identifier, description=description, classification=labels, chamber=chamber, date=date
    )


@pytest.mark.parametrize(
    "identifier,description,chamber,expected",
    [
        # the chamber the bill did not come from completes the override
        ("HB 1576", "Veto overridden:  Ayes: 36  Nays: 9", "upper", [OVERRIDE, "became-law"]),
        ("SB 443", "Veto overridden:  Ayes: 76  Nays: 5", "lower", [OVERRIDE, "became-law"]),
        ("HJR 1002", "Veto overridden:  Ayes: 76  Nays: 5", "upper", [OVERRIDE, "became-law"]),
        # the bill's own chamber votes first: not yet law
        ("HB 1576", "Veto overridden:  Ayes: 76  Nays: 12", "lower", [OVERRIDE]),
        ("SB 443", "Veto overridden:  Ayes: 46  Nays: 1", "upper", [OVERRIDE]),
        # a lost vote, the message between the chambers and the filing are not the override
        ("SB 443", "Veto override failed:  Ayes: 27  Nays: 18", "lower", [OVERRIDE]),
        ("SB 443", "Veto override message received", "lower", [OVERRIDE]),
        ("SB 443", "Filed with Secretary of State", "lower", [OVERRIDE]),
        # no identifier or chamber to read: nothing added
        (None, "Veto overridden:  Ayes: 76  Nays: 5", "lower", [OVERRIDE]),
        ("SB 443", "Veto overridden:  Ayes: 76  Nays: 5", "executive", [OVERRIDE]),
    ],
)
def test_only_the_second_chambers_passed_override_gets_became_law(identifier, description, chamber, expected):
    assert _rule(identifier, description, [OVERRIDE], chamber) == expected


def test_other_labels_are_kept_and_the_input_is_left_alone():
    labels = ["filing", OVERRIDE]
    out = _rule("SB 443", "Veto overridden:  Ayes: 76  Nays: 5", labels, "lower")
    assert out == ["filing", OVERRIDE, "became-law"]
    assert labels == ["filing", OVERRIDE]


@pytest.mark.parametrize("identifier,actions", [("HB 1819", OK_HB1819), ("SB 443", OK_SB443), ("HB 1576", OK_HB1576)])
def test_the_rule_is_stable_on_its_own_output(identifier, actions):
    for date, chamber, labels, description in actions:
        once = _rule(identifier, description, labels, chamber, date)
        assert _rule(identifier, description, once, chamber, date) == once


def test_state_rule_finds_oklahomas_rule():
    assert state_rule("ok", "classify_bill_action") is classify_bill_action
    assert state_rule("ok", "classify_action") is None


@pytest.mark.django_db
@pytest.mark.parametrize(
    "identifier,chamber,actions,expected",
    [
        ("HB 1819", "lower", OK_HB1819, OK_HB1819_RELABELLED),
        ("SB 443", "upper", OK_SB443, OK_SB443_RELABELLED),
        ("HB 1576", "lower", OK_HB1576, OK_HB1576_RELABELLED),
        # one override only: stays as scraped
        ("HB 1521", "lower", OK_HB1521, [list(labels) for _, _, labels, _ in OK_HB1521]),
    ],
)
def test_the_importer_applies_oklahomas_rule(identifier, chamber, actions, expected):
    _jurisdiction(OK, "Oklahoma", session="2025", chambers=("lower", "upper"))

    BillImporter(OK).import_data([_scraped(actions, identifier=identifier, session="2025", chamber=chamber)])

    assert _stored(identifier) == expected


@pytest.mark.django_db
def test_a_rescrape_of_a_relabelled_bill_changes_nothing():
    _jurisdiction(OK, "Oklahoma", session="2025", chambers=("lower", "upper"))
    scraped = lambda: _scraped(OK_SB443, identifier="SB 443", session="2025", chamber="upper")  # noqa: E731
    BillImporter(OK).import_item(scraped())

    _, what = BillImporter(OK).import_item(scraped())

    assert what == "noop"
    assert _stored("SB 443") == OK_SB443_RELABELLED


@pytest.mark.django_db
def test_relabel_ok_finds_only_the_second_override_and_leaves_the_rest():
    sb443 = _bill(OK, "Oklahoma", "SB 443", OK_SB443)
    hb1521 = _bill(OK, "Oklahoma", "HB 1521", OK_HB1521)
    before = _labels(sb443), _labels(hb1521)

    result = _relabel_dry_run("ok")

    assert result.exit_code == 0, result.output
    assert "[DRY RUN] actions changed=1 unchanged=9" in result.output
    assert "action: veto-override-passage -> veto-override-passage, became-law: 1" in result.output
    assert (_labels(sb443), _labels(hb1521)) == before
    assert Bill.objects.count() == 2
