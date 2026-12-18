"""OPEN-1076 (second Florida rule): `classify_action` in openstates/ddp_states/fl.py gives "Allowed to become Law without
Governor's Signature" the `became-law` label, so a bill the governor let lapse into law reads Signed into law, not Sent to
governor (HB 1219, HB 6503 and HB 677 of 2025).

Every action is real, from the Mac replica (2026-12-18, all stored Florida actions): the labelled actions and the
"Allowed ..." and "Chapter No." lines of the 3 bills (the only 3 stored lines of that shape, all stored with no label),
10 of the "Approved by Governor" lines (1,141 stored, all `executive-signature`) and 10 "Chapter No." lines.
"""

import json
import pathlib
from unittest import mock

import pytest
from click.testing import CliRunner

from openstates.cli.tests.test_open546_relabel import _bill
from openstates.cli.text_extract import relabel
from openstates.data.models import Bill
from openstates.ddp_states import fl
from openstates.importers import BillImporter
from openstates.importers.tests.test_open550_ne_classify_action import _jurisdiction, _scraped, _stored
from openstates.utils.bill_stage import StageAction, bill_stage

DATA = json.loads(
    (pathlib.Path(__file__).parent / "fixtures" / "open1076_fl" / "allowed_to_become_law.json").read_text()
)
BILLS = DATA["allowed_bills"]
APPROVED = DATA["approved_lines"]
CHAPTER = DATA["chapter_lines"]
FL = "ocd-jurisdiction/country:us/state:fl/government"


def _relabel(a, labels=None):
    return fl.classify_action(
        description=a["desc"],
        classification=a["cls"] if labels is None else labels,
        chamber=a["chamber"],
        date=a["date"],
    )


def _stage(bill, relabel_on):
    actions = [
        StageAction(a["desc"], a["date"], tuple(_relabel(a) if relabel_on else a["cls"]), a["chamber"])
        for a in bill["actions"]
    ]
    s = bill_stage(actions, bill["origin"])
    return s.stage, s.number, s.group, s.stopped_in


def _allowed(bill):
    return [a for a in bill["actions"] if a["desc"].startswith("Allowed to become Law")]


def test_there_are_three_bills_each_with_one_unlabelled_line():
    assert [b["bill"] for b in BILLS] == ["HB 1219", "HB 6503", "HB 677"]
    for b in BILLS:
        assert len(_allowed(b)) == 1 and _allowed(b)[0]["cls"] == []


@pytest.mark.parametrize("bill", BILLS, ids=lambda b: b["bill"])
def test_the_line_gains_became_law_and_the_bill_is_signed_into_law(bill):
    assert _relabel(_allowed(bill)[0]) == ["became-law"]
    assert _stage(bill, relabel_on=False) == ("Sent to governor", 5, "passed_both", None)
    assert _stage(bill, relabel_on=True) == ("Signed into law", 6, "law", None)


@pytest.mark.parametrize("line", APPROVED, ids=lambda a: a["date"] + a["desc"][:20])
def test_an_approved_by_governor_line_is_untouched(line):
    assert line["cls"] == ["executive-signature"]
    assert _relabel(line) == ["executive-signature"]


@pytest.mark.parametrize("line", CHAPTER, ids=lambda a: a["desc"][:25])
def test_a_chapter_line_is_untouched(line):
    assert _relabel(line) == line["cls"]


def test_the_chapter_line_after_it_stays_unlabelled_and_other_labels_stay():
    bill = BILLS[0]
    assert [_relabel(a) for a in bill["actions"] if a["desc"].startswith("Chapter")] == [[]]
    assert fl.classify_action(
        description="Allowed to become Law without Governor's Signature",
        classification=["executive-receipt"],
        chamber="legislature",
        date="2025-07-03",
    ) == ["executive-receipt", "became-law"]


def test_the_answer_is_stable_on_its_own_answer():
    for line in [a for b in BILLS for a in b["actions"]] + APPROVED + CHAPTER:
        once = _relabel(line)
        assert _relabel(line, once) == once


def test_the_substituted_rule_of_the_first_pr_still_holds():
    assert (
        fl.classify_action(
            description="Substituted HB 827 (Vetoed by Governor)",
            classification=["executive-veto"],
            chamber="upper",
            date="2025-04-29",
        )
        == []
    )
    assert fl.classify_action(
        description="Vetoed by Governor", classification=["executive-veto"], chamber="executive", date="2025-05-01"
    ) == ["executive-veto"]


@pytest.mark.django_db
def test_the_importer_stores_became_law_and_the_stage_and_a_rescrape_is_a_noop():
    _jurisdiction(FL, "Florida", session="2025", chambers=("lower", "upper", "legislature", "executive"))
    bill = BILLS[0]
    actions = [(a["date"], a["chamber"], a["cls"], a["desc"]) for a in bill["actions"]]

    BillImporter(FL).import_item(_scraped(actions, "HB 1219", session="2025", chamber="lower"))

    assert ["became-law"] in _stored("HB 1219")
    assert Bill.objects.get().stage == "Signed into law"
    _, what = BillImporter(FL).import_item(_scraped(actions, "HB 1219", session="2025", chamber="lower"))
    assert what == "noop"


@pytest.mark.django_db
def test_relabel_dry_run_then_commit_expecting_three_stores_the_stage(tmp_path):
    for b in BILLS:
        _bill(FL, "Florida", b["bill"], [(a["date"], a["chamber"], a["cls"], a["desc"]) for a in b["actions"]])
    with mock.patch("openstates.cli.text_extract.init_django"):
        dry = CliRunner().invoke(relabel, ["fl", "--dry-run"])
        assert dry.exit_code == 0, dry.output
        assert "actions changed=3" in dry.output
        assert "action: (none) -> became-law: 3" in dry.output
        done = CliRunner().invoke(relabel, ["fl", "--commit", "--expect", "3", "--list", str(tmp_path / "list.csv")])
        assert done.exit_code == 0, done.output
        again = CliRunner().invoke(relabel, ["fl", "--dry-run"])
        assert "actions changed=0" in again.output
    assert {(b.stage, b.stage_number, b.stage_group, b.stopped_in) for b in Bill.objects.all()} == {
        ("Signed into law", 6, "law", None)
    }
