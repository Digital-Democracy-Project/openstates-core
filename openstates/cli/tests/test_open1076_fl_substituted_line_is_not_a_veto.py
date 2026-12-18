"""OPEN-1076: Florida's `classify_action` (openstates/ddp_states/fl.py) keeps `executive-veto` off a Senate bill's
"Substituted HB nnn (Vetoed by Governor)" line, the House companion's veto copied onto the Senate bill's own line.

Every action is real, from the Mac replica (2026-12-18, all stored Florida actions): the labelled actions of the 20
Senate bills that carry the label only through such a line, all 42 real "Vetoed by Governor" lines, 10 plain
"Substituted ..." lines, and one bill that is really vetoed. Unlabelled actions are left out of the fixture: they map
to no stage, so the stage answer is the same with or without them.
"""

import json
import pathlib
from unittest import mock

import pytest
from click.testing import CliRunner

from openstates.cli.tests.test_open546_relabel import _bill
from openstates.cli.text_extract import _stage_fill_plan, relabel
from openstates.data.models import Bill
from openstates.importers import BillImporter
from openstates.importers.tests.test_open550_ne_classify_action import _jurisdiction, _scraped, _stored
from openstates.ddp_states import apply_action_rules, fl, state_rule
from openstates.utils.bill_stage import StageAction, bill_stage

DATA = json.loads((pathlib.Path(__file__).parent / "fixtures" / "open1076_fl" / "real_actions.json").read_text())
SUBSTITUTED_VETO_BILLS = DATA["substituted_veto_bills"]
REAL_VETO_LINES = DATA["real_veto_lines"]
PLAIN_SUBSTITUTED_LINES = DATA["plain_substituted_lines"]
OWN_VETO_BILL = DATA["own_veto_bill"]


def _relabel(action):
    return fl.classify_action(
        description=action["desc"], classification=action["cls"], chamber=action["chamber"], date=action["date"]
    )


def _stage(bill, relabel):
    actions = [
        StageAction(a["desc"], a["date"], tuple(_relabel(a) if relabel else a["cls"]), a["chamber"])
        for a in bill["actions"]
    ]
    s = bill_stage(actions, bill["origin"])
    return s.stage, s.number, s.group, s.stopped_in


def test_the_rule_is_registered_for_florida():
    assert state_rule("fl", "classify_action") is fl.classify_action


def test_there_are_twenty_senate_bills():
    assert len(SUBSTITUTED_VETO_BILLS) == 20
    assert {b["bill"][:3] for b in SUBSTITUTED_VETO_BILLS} == {"SB "}


@pytest.mark.parametrize("bill", SUBSTITUTED_VETO_BILLS, ids=lambda b: f"{b['session']} {b['bill']}")
def test_a_substituted_line_loses_the_veto_label(bill):
    lines = [a for a in bill["actions"] if a["desc"].startswith("Substituted")]
    assert len(lines) == 1 and "(Vetoed by Governor)" in lines[0]["desc"]
    assert lines[0]["cls"] == ["executive-veto"]
    assert _relabel(lines[0]) == []


@pytest.mark.parametrize("bill", SUBSTITUTED_VETO_BILLS, ids=lambda b: f"{b['session']} {b['bill']}")
def test_the_bill_is_no_longer_vetoed(bill):
    # it went through committees and was laid on the table after the House bill was substituted: never sent to the governor
    assert _stage(bill, relabel=False) == ("Vetoed", None, "failed", "executive")
    assert _stage(bill, relabel=True) == ("In committee", 2, "committee", None)


@pytest.mark.parametrize("line", REAL_VETO_LINES, ids=lambda a: a["desc"][:40] + a["date"])
def test_a_real_veto_line_keeps_its_label(line):
    assert len(REAL_VETO_LINES) == 42
    assert line["desc"].startswith("Vetoed by Governor")
    assert _relabel(line) == ["executive-veto"]


def test_a_really_vetoed_bill_stays_vetoed():
    assert _stage(OWN_VETO_BILL, relabel=True) == _stage(OWN_VETO_BILL, relabel=False)
    assert _stage(OWN_VETO_BILL, relabel=True)[0] == "Vetoed"


@pytest.mark.parametrize("line", PLAIN_SUBSTITUTED_LINES, ids=lambda a: a["desc"][:40] + a["date"])
def test_a_plain_substituted_line_is_untouched(line):
    assert line["desc"].startswith("Substituted") and "Vetoed" not in line["desc"]
    assert _relabel(line) == line["cls"]


def test_other_labels_on_a_substituted_line_stay():
    assert fl.classify_action(
        description="Substituted HB 1 (Vetoed by Governor)",
        classification=["reading-2", "executive-veto"],
        chamber="upper",
        date="2026-03-10",
    ) == ["reading-2"]


def test_the_answer_is_stable_on_its_own_answer():
    for line in [
        *REAL_VETO_LINES,
        *PLAIN_SUBSTITUTED_LINES,
        *(a for b in SUBSTITUTED_VETO_BILLS for a in b["actions"]),
    ]:
        once = _relabel(line)
        again = fl.classify_action(
            description=line["desc"], classification=once, chamber=line["chamber"], date=line["date"]
        )
        assert again == once


def test_the_importer_and_relabel_call_it_the_same_way():
    line = SUBSTITUTED_VETO_BILLS[0]["actions"][-2]
    assert line["cls"] == ["executive-veto"]
    assert (
        apply_action_rules(
            state_rule("fl", "classify_action"),
            state_rule("fl", "classify_bill_action"),
            identifier="SB 140",
            description=line["desc"],
            classification=line["cls"],
            chamber=line["chamber"],
            date=line["date"],
        )
        == []
    )


# ── stored rows, the importer, relabel and the stage fill (a database) ──────────────────────────────────────────────

FL = "ocd-jurisdiction/country:us/state:fl/government"


def _fl():
    _jurisdiction(FL, "Florida", session="2023", chambers=("lower", "upper", "legislature", "executive"))


def _tuples(bill):
    return [(a["date"], a["chamber"], a["cls"], a["desc"]) for a in bill["actions"]]


def _fill_plan_stage():
    computed, _ = _stage_fill_plan(Bill.objects.all(), 1000)
    return {identifier: values for _, identifier, _, values in computed}


@pytest.mark.django_db
def test_the_importer_stores_the_substituted_line_without_the_veto_label():
    _fl()
    bill = SUBSTITUTED_VETO_BILLS[0]  # 2023 SB 140

    _, what = BillImporter(FL).import_item(_scraped(_tuples(bill), "SB 140", session="2023", chamber="upper"))

    assert what == "insert"
    assert all("executive-veto" not in labels for labels in _stored("SB 140"))
    assert Bill.objects.get().stage == "In committee"
    _, what = BillImporter(FL).import_item(_scraped(_tuples(bill), "SB 140", session="2023", chamber="upper"))
    assert what == "noop"


@pytest.mark.django_db
def test_the_stage_fill_reads_stored_labels_so_a_relabel_comes_first(tmp_path):
    bills = [b for b in SUBSTITUTED_VETO_BILLS if b["session"] == "2023"]
    for b in bills:
        _bill(FL, "Florida", b["bill"], _tuples(b))
    _bill(FL, "Florida", OWN_VETO_BILL["bill"], _tuples(OWN_VETO_BILL))

    # the stored rows still carry the label: the fill, which reads them as stored, would store Vetoed
    assert {v[0] for k, v in _fill_plan_stage().items() if k != OWN_VETO_BILL["bill"]} == {"Vetoed"}

    with mock.patch("openstates.cli.text_extract.init_django"):
        dry = CliRunner().invoke(relabel, ["fl", "--dry-run"])
        assert dry.exit_code == 0, dry.output
        assert f"actions changed={len(bills)}" in dry.output
        assert "action: executive-veto -> (none): %d" % len(bills) in dry.output
        done = CliRunner().invoke(
            relabel, ["fl", "--commit", "--expect", str(len(bills)), "--list", str(tmp_path / "list.csv")]
        )
        assert done.exit_code == 0, done.output

    # `relabel --commit` recomputes the stored stage of every bill it changes (update_bill_fields), so those bills are
    # already right when the fill runs
    assert {b.stage for b in Bill.objects.exclude(identifier=OWN_VETO_BILL["bill"])} == {"In committee"}
    stages = _fill_plan_stage()
    assert {v[0] for k, v in stages.items() if k != OWN_VETO_BILL["bill"]} == {"In committee"}
    assert stages[OWN_VETO_BILL["bill"]][0] == "Vetoed"
