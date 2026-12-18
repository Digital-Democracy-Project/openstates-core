"""OPEN-1070: the District of Columbia's `classify_action` (openstates/ddp_states/dc.py) keeps `failure` off a line that
reports a failed emergency declaration ("Not Considered; Emergency Declaration Failed"): the bill was not taken up as an
emergency measure and stays "Retained by the Council"; the bill did not fail.

Every action is real, from the Mac replica (2026-12-18, all 14,066 stored D.C. actions): the 4 bills that carry `failure`
(each only through such a line), the 71 other distinct lines that say "emergency", "declaration", "not considered" or
"failed", one bill with only "Retained by the Council", and one enacted bill (B 26-0002).
"""

import json
import pathlib
from unittest import mock

import pytest
from click.testing import CliRunner

from openstates.cli.tests.test_open546_relabel import _bill
from openstates.cli.text_extract import _stage_fill_plan, relabel
from openstates.data.models import Bill
from openstates.ddp_states import apply_action_rules, dc, state_rule
from openstates.importers import BillImporter
from openstates.importers.tests.test_open550_ne_classify_action import _jurisdiction, _scraped, _stored
from openstates.utils.bill_stage import StageAction, bill_stage

DATA = json.loads((pathlib.Path(__file__).parent / "fixtures" / "open1070_dc" / "real_actions.json").read_text())
BILLS = DATA["failed_declaration_bills"]
RELATED = DATA["related_lines"]
RETAINED_ONLY = DATA["retained_only_bill"]
ENACTED = DATA["enacted_bill"]
FAILED_LINES = [(b["bill"], a) for b in BILLS for a in b["actions"] if "failure" in a["cls"]]


def _relabel(action, labels=None):
    return dc.classify_action(
        description=action["desc"],
        classification=action["cls"] if labels is None else labels,
        chamber=action["chamber"],
        date=action["date"],
    )


def _stage(bill, relabel_it):
    actions = [
        StageAction(a["desc"], a["date"], tuple(_relabel(a) if relabel_it else a["cls"]), a["chamber"])
        for a in bill["actions"]
    ]
    s = bill_stage(actions, bill["origin"])
    return s.stage, s.number, s.group, s.stopped_in


def test_the_rule_is_registered_for_the_district():
    assert state_rule("dc", "classify_action") is dc.classify_action


def test_there_are_four_bills_and_four_lines():
    assert [b["bill"] for b in BILLS] == ["B 26-0355", "B 26-0520", "B 26-0539", "B 26-0540"]
    assert len(FAILED_LINES) == 4
    assert all("Declaration Failed" in a["desc"] for _, a in FAILED_LINES)


@pytest.mark.parametrize("bill,line", FAILED_LINES, ids=[b for b, _ in FAILED_LINES])
def test_a_failed_declaration_line_loses_the_failure_label(bill, line):
    assert line["cls"] == ["failure"]
    assert _relabel(line) == []


@pytest.mark.parametrize("bill", BILLS, ids=lambda b: b["bill"])
def test_the_bill_is_no_longer_failed(bill):
    # introduced, retained by the Council, agendized and not considered: still pending, nothing failed
    assert any(a["desc"] == "Retained by the Council" for a in bill["actions"])
    assert _stage(bill, relabel_it=False) == ("Failed", None, "failed", "legislature")
    assert _stage(bill, relabel_it=True) == ("Introduced", 1, "introduced", None)


@pytest.mark.parametrize("line", RELATED, ids=lambda a: a["desc"][:50] + a["date"])
def test_every_other_related_line_is_untouched(line):
    assert "failure" not in line["cls"]
    assert _relabel(line) == line["cls"]


def test_other_labels_on_the_line_stay():
    assert dc.classify_action(
        description="Not Considered; Emergency Declaration Failed",
        classification=["amendment-introduction", "failure"],
        chamber="legislature",
        date="2026-01-01",
    ) == ["amendment-introduction"]


def test_the_match_ignores_case():
    # the Council's lines are also written in capitals ("NOT CONSIDERED"); no real failed-declaration line is, so synthetic
    assert (
        dc.classify_action(
            description="NOT CONSIDERED; EMERGENCY DECLARATION FAILED",
            classification=["failure"],
            chamber=None,
            date=None,
        )
        == []
    )


def test_a_real_failure_on_another_line_keeps_its_label():
    # the rule is the line's shape, not the word "failure": a line that does not report a failed declaration keeps it
    # (no real line is like these three: they pin the shape, since the data has no counter-example)
    for description in ("Motion to Pass Failed", "Emergency Declaration Resolution Approved", "Emergency Act Failed"):
        assert "failure" in dc.classify_action(
            description=description, classification=["failure"], chamber="legislature", date="2026-01-01"
        )


def test_final_reading_still_gets_passage():
    line = next(a for a in ENACTED["actions"] if a["desc"] in ("Final Reading", "Final Reading, CC"))
    assert "passage" in _relabel(line)
    assert _relabel(line, labels=["reading-3"]) == ["reading-3", "passage"]  # the scraper's own label alone
    assert _stage(ENACTED, relabel_it=True) == _stage(ENACTED, relabel_it=False)


def test_a_bill_with_only_retained_is_unchanged():
    assert _stage(RETAINED_ONLY, relabel_it=True) == _stage(RETAINED_ONLY, relabel_it=False)


def test_the_answer_is_stable_on_its_own_answer():
    for line in [*RELATED, *(a for b in BILLS for a in b["actions"]), *ENACTED["actions"]]:
        once = _relabel(line)
        assert _relabel(line, labels=once) == once


def test_the_importer_and_relabel_call_it_the_same_way():
    line = FAILED_LINES[0][1]
    assert (
        apply_action_rules(
            state_rule("dc", "classify_action"),
            state_rule("dc", "classify_bill_action"),
            identifier="B 26-0355",
            description=line["desc"],
            classification=line["cls"],
            chamber=line["chamber"],
            date=line["date"],
        )
        == []
    )


# ── stored rows, the importer, relabel and the stage fill (a database) ──────────────────────────────────────────────

DC = "ocd-jurisdiction/country:us/district:dc/government"


def _dc():
    _jurisdiction(DC, "District of Columbia", session="26")


def _tuples(bill):
    return [(a["date"], a["chamber"], a["cls"], a["desc"]) for a in bill["actions"]]


def _fill_plan_stage():
    computed, _ = _stage_fill_plan(Bill.objects.all(), 1000)
    return {identifier: values for _, identifier, _, values in computed}


@pytest.mark.django_db
def test_the_importer_stores_the_line_without_the_failure_label():
    _dc()
    bill = BILLS[0]

    _, what = BillImporter(DC).import_item(_scraped(_tuples(bill), "B 26-0355", session="26"))

    assert what == "insert"
    assert all("failure" not in labels for labels in _stored("B 26-0355"))
    assert Bill.objects.get().stage == "Introduced"
    _, what = BillImporter(DC).import_item(_scraped(_tuples(bill), "B 26-0355", session="26"))
    assert what == "noop"


@pytest.mark.django_db
def test_the_stage_fill_reads_stored_labels_so_a_relabel_comes_first(tmp_path):
    for b in BILLS:
        _bill(DC, "District of Columbia", b["bill"], _tuples(b))
    _bill(DC, "District of Columbia", ENACTED["bill"], _tuples(ENACTED))
    _bill(DC, "District of Columbia", RETAINED_ONLY["bill"], _tuples(RETAINED_ONLY))
    others = {ENACTED["bill"], RETAINED_ONLY["bill"]}

    # the stored rows still carry the label: the fill, which reads them as stored, would store Failed
    before = _fill_plan_stage()
    assert {v[0] for k, v in before.items() if k not in others} == {"Failed"}

    with mock.patch("openstates.cli.text_extract.init_django"):
        dry = CliRunner().invoke(relabel, ["dc", "--dry-run"])
        assert dry.exit_code == 0, dry.output
        assert "actions changed=4" in dry.output
        assert "action: failure -> (none): 4" in dry.output
        assert "stage=4 " in dry.output and "stage_group=4 " in dry.output
        assert Bill.objects.filter(stage="Failed").count() == 0  # a dry run saves nothing
        done = CliRunner().invoke(relabel, ["dc", "--commit", "--expect", "4", "--list", str(tmp_path / "list.csv")])
        assert done.exit_code == 0, done.output
        again = CliRunner().invoke(relabel, ["dc", "--dry-run"])
        assert "actions changed=0" in again.output  # a re-run is a no-op

    # `relabel --commit` recomputes the stored stage of every bill it changes, so those bills are right before the fill
    assert {b.stage for b in Bill.objects.exclude(identifier__in=others)} == {"Introduced"}
    stages = _fill_plan_stage()
    assert {v[0] for k, v in stages.items() if k not in others} == {"Introduced"}


@pytest.mark.django_db
def test_a_wrong_expect_saves_nothing(tmp_path):
    for b in BILLS:
        _bill(DC, "District of Columbia", b["bill"], _tuples(b))
    with mock.patch("openstates.cli.text_extract.init_django"):
        res = CliRunner().invoke(relabel, ["dc", "--commit", "--expect", "3", "--list", str(tmp_path / "l.csv")])
    assert res.exit_code != 0
    assert all(
        "failure" in a.classification for b in Bill.objects.all() for a in b.actions.all() if "Failed" in a.description
    )
