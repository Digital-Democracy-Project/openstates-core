"""OPEN-1784 rung 2: tests of the replay harness `scripts/open1784_vote_replay.py`.

Two parts. (1) the comparator on hand-made dumps, no database: it must PASS a complete-emit run whose two importers agree
and FAIL a run in which the new importer deletes one row more, keeps a row of a chamber the run emitted, differs in
a person vote, a counter or a warning. (2) the same comparator on real rows in the test database: a snapshot is seeded
(scaled-down shapes of the scenarios), the OLD rule (a copy of the pre-OPEN-1784 `postimport`, `OldRuleImporter`), the
real NEW importer and a MUTANT (new rule, one re-emitted row deleted too) each run on the same emitted JSON from the same
snapshot (a savepoint rolled back between runs), and the comparator's verdicts are checked. The real old-vs-new check on
two core checkouts is the script's own `run` mode (the throwaway postgis on the test VM).
"""
import copy
import importlib.util
import os

import pytest
from django.db import transaction

from openstates.data.models import VoteEvent
from openstates.importers import VoteEventImporter

_path = os.path.join(
    os.path.dirname(__file__), "..", "..", "..", "scripts", "open1784_vote_replay.py"
)
_spec = importlib.util.spec_from_file_location("open1784_vote_replay", _path)
replay = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(replay)

W = replay.WARN


# ---------------------------------------------------------------------------------------------------------------------
# (1) the comparator on hand-made dumps
# ---------------------------------------------------------------------------------------------------------------------
def rec(
    bill,
    chamber,
    key,
    updated="2020-01-01T00:00:00+00:00",
    votes=(("yes", "A", None, ""),),
):
    return {
        "bill_id": bill,
        "chamber": chamber,
        "identifier": "",
        "dedupe_key": key,
        "motion_text": "m " + key,
        "start_date": "2026-01-01",
        "result": "pass",
        "classification": ["passage"],
        "order": 0,
        "session": "s",
        "updated_at": updated,
        "counts": [["yes", 1]],
        "votes": [list(v) for v in votes],
        "sources": [["https://example.invalid/" + key, ""]],
    }


def snapshot():
    # bill b1: House h1, h2 and Senate s1 stored; bill b2: House h3 only
    return {
        "events": {
            "e-h1": rec("b1", "lower", "h1"),
            "e-h2": rec("b1", "lower", "h2"),
            "e-s1": rec("b1", "upper", "s1"),
            "e-h3": rec("b2", "lower", "h3"),
        }
    }


def run_of(snap, drop=(), touch=(), warnings=(), report=None, update_ids=()):
    dump = copy.deepcopy(snap)
    for i in drop:
        del dump["events"][i]
    for i in touch:
        dump["events"][i]["updated_at"] = "2026-12-21T00:00:00+00:00"
    base = {
        "insert": 0,
        "update": len(update_ids),
        "noop": 0,
        "update_ids": sorted(update_ids),
        "noop_ids": [],
        "insert_ids": 0,
    }
    return {"dump": dump, "report": report or base, "warnings": list(warnings)}


EMIT_BOTH = {"b1": {"lower": 2, "upper": 1}, "b2": {"lower": 1}}


def test_complete_emit_with_equal_runs_passes():
    snap = snapshot()
    old = run_of(snap, touch=["e-h1"], update_ids=["e-h1"])
    new = run_of(snap, touch=["e-h1"], update_ids=["e-h1"])
    v = replay.compare(snap, EMIT_BOTH, old, new, "same")
    assert v["ok"], v["fails"]
    assert v["facts"]["kept_by_new"] == 0


def test_mutant_that_deletes_one_more_row_fails_a_complete_emit():
    snap = snapshot()
    old = run_of(snap)
    new = run_of(snap, drop=["e-h3"])
    v = replay.compare(snap, EMIT_BOTH, old, new, "same")
    assert not v["ok"]
    assert any("NEW deleted 1 row(s) OLD kept" in f for f in v["fails"])


def test_a_chamber_not_emitted_is_kept_and_warned():
    snap = snapshot()
    emitted = {"b1": {"lower": 2}}  # the Senate of b1 not emitted
    old = run_of(snap, drop=["e-s1"])
    line = "%s bill=b1 chambers=upper:1/0" % W
    new = run_of(snap, warnings=[line])
    v = replay.compare(snap, emitted, old, new, "survivors")
    assert v["ok"], v["fails"]
    assert v["facts"]["kept_by_new"] == 1
    # the same difference in a scenario that must be identical is a failure
    assert not replay.compare(snap, emitted, old, new, "same")["ok"]


def test_kept_row_of_an_emitted_chamber_fails():
    snap = snapshot()
    old = run_of(snap, drop=["e-h2"])
    new = run_of(snap, warnings=["%s bill=b1 chambers=lower:2/1" % W])
    emitted = {"b1": {"lower": 1, "upper": 1}}
    v = replay.compare(snap, emitted, old, new, "survivors")
    assert any("although the run emitted its chamber" in f for f in v["fails"])


def test_a_scenario_that_keeps_nothing_does_not_pass_as_survivors():
    snap = snapshot()
    v = replay.compare(snap, EMIT_BOTH, run_of(snap), run_of(snap), "survivors")
    assert any("did not exercise" in f for f in v["fails"])


def test_warnings_must_equal_old_plus_the_oracle():
    snap = snapshot()
    emitted = {
        "b1": {"lower": 1, "upper": 1}
    }  # lower emitted 1 of 2 stored: the oracle wants a warning
    old = run_of(snap, drop=["e-h2"])
    new = run_of(snap, drop=["e-h2"])
    assert any(
        "warnings differ" in f
        for f in replay.compare(snap, emitted, old, new, "same")["fails"]
    )
    new = run_of(snap, drop=["e-h2"], warnings=["%s bill=b1 chambers=lower:2/1" % W])
    assert replay.compare(snap, emitted, old, new, "same")["ok"]
    new = run_of(
        snap,
        drop=["e-h2"],
        warnings=[
            "%s bill=b1 chambers=lower:2/1" % W,
            "%s bill=b2 chambers=lower:1/0" % W,
        ],
    )
    assert not replay.compare(snap, emitted, old, new, "same")["ok"]


def test_old_that_prints_the_new_warning_is_not_the_old_importer():
    snap = snapshot()
    old = run_of(snap, warnings=["%s bill=b1 chambers=lower:2/1" % W])
    v = replay.compare(
        snap, {"b1": {"lower": 1, "upper": 1}}, old, run_of(snap), "same"
    )
    assert any("not the old importer" in f for f in v["fails"])


def test_counters_and_person_votes_and_updated_at_are_compared():
    snap = snapshot()
    old = run_of(snap, touch=["e-h1"], update_ids=["e-h1"])
    # counters differ
    assert any(
        "report counters differ" in f
        for f in replay.compare(
            snap, EMIT_BOTH, old, run_of(snap, touch=["e-h1"]), "same"
        )["fails"]
    )
    # a person vote differs
    new = run_of(snap, touch=["e-h1"], update_ids=["e-h1"])
    new["dump"]["events"]["e-h1"]["votes"] = [["no", "A", None, ""]]
    assert any(
        "row e-h1 differs" in f and "votes" in f
        for f in replay.compare(snap, EMIT_BOTH, old, new, "same")["fails"]
    )
    # updated_at: one importer touched the row, the other did not
    new = run_of(snap, update_ids=["e-h1"])
    assert any(
        "updated_at" in f
        for f in replay.compare(snap, EMIT_BOTH, old, new, "same")["fails"]
    )


def test_a_partial_run_that_keeps_only_some_rows_of_the_absent_chamber_fails():
    # bill b1: House h1, h2 emitted nothing... here both Senate rows are stored, the run emitted only the House
    snap = {
        "events": {
            "e-h1": rec("b1", "lower", "h1"),
            "e-s1": rec("b1", "upper", "s1"),
            "e-s2": rec("b1", "upper", "s2"),
        }
    }
    emitted = {"b1": {"lower": 1}}
    old = run_of(snap, drop=["e-s1", "e-s2"])
    right = run_of(snap, warnings=["%s bill=b1 chambers=upper:2/0" % W])
    assert replay.compare(snap, emitted, old, right, "survivors")["ok"]
    wrong = run_of(snap, drop=["e-s2"], warnings=["%s bill=b1 chambers=upper:2/0" % W])
    v = replay.compare(snap, emitted, old, wrong, "survivors")
    assert any("kept the wrong rows" in f for f in v["fails"])


def test_new_rows_with_the_same_natural_key_compare_in_any_dump_order():
    snap = snapshot()
    a, b = rec("b1", "lower", "dup", updated="t1"), rec(
        "b1", "lower", "dup", updated="t2"
    )
    a["votes"], b["votes"] = [["yes", "A", None, ""]], [["no", "B", None, ""]]
    old, new = run_of(snap), run_of(snap)
    old["dump"]["events"].update({"ocd-vote/1": a, "ocd-vote/2": b})
    new["dump"]["events"].update(
        {"ocd-vote/9": copy.deepcopy(b), "ocd-vote/8": copy.deepcopy(a)}
    )
    assert replay.compare(snap, EMIT_BOTH, old, new, "same")["ok"]


def test_new_rows_compare_by_their_keys_not_their_random_ids():
    snap = snapshot()
    old, new = run_of(snap), run_of(snap)
    old["dump"]["events"]["ocd-vote/aaa"] = rec(
        "b1", "lower", "fresh", updated="2026-12-21T01:00:00+00:00"
    )
    new["dump"]["events"]["ocd-vote/bbb"] = rec(
        "b1", "lower", "fresh", updated="2026-12-21T02:00:00+00:00"
    )
    v = replay.compare(snap, EMIT_BOTH, old, new, "same")
    assert v["ok"], v["fails"]
    assert v["facts"]["inserted_rows"] == 1
    new["dump"]["events"]["ocd-vote/bbb"]["dedupe_key"] = "other"
    assert not replay.compare(snap, EMIT_BOTH, old, new, "same")["ok"]


# ---------------------------------------------------------------------------------------------------------------------
# (2) real rows: seed a scaled-down scenario, run OLD rule / NEW importer / MUTANT on the same emitted JSON
# ---------------------------------------------------------------------------------------------------------------------
class OldRuleImporter(VoteEventImporter):
    """The rule before OPEN-1784 (core d928eaab): every stored vote event of a seen bill that the run did not
    re-emit is deleted, whatever its chamber. A copy of that `postimport`, for an in-process A/B."""

    def postimport(self):
        ids = {
            id_
            for by in self.stored_vote_events.values()
            for rows in by.values()
            for id_, _ in rows
        }
        ids -= set(self.json_to_db_id.values())
        VoteEvent.objects.filter(id__in=ids).delete()


class MutantImporter(VoteEventImporter):
    """The new rule that also deletes one re-emitted row: the comparator must catch it in a complete-emit run."""

    def postimport(self):
        super().postimport()
        VoteEvent.objects.filter(
            id__in=sorted(self.json_to_db_id.values())[:1]
        ).delete()


def shrunk(name, bills=14):
    spec = replay.build(name, 0.03, 0.01)
    spec["n_bills"] = bills
    spec["stored"] = [e for e in spec["stored"] if e["bill"] < bills]
    spec["emit"] = [e for e in spec["emit"] if e["bill"] < bills]
    return spec


def ab(spec, *classes):
    replay.seed(spec)
    snap = replay.dump_db()
    runs = []
    for cls in classes:
        point = transaction.savepoint()
        report, warnings = replay.run_import(cls, spec["state"], replay.emit_json(spec))
        runs.append({"report": report, "warnings": warnings, "dump": replay.dump_db()})
        transaction.savepoint_rollback(point)
    return snap, replay.emitted_counts(spec), runs


@pytest.mark.django_db
@pytest.mark.parametrize(
    "name",
    [
        "mn-complete",
        "ut-complete",
        "md-complete",
        "pv-replace",
        "tn-complete",
        "ut-skip-one-vote",
        "mn-rekey-unkeyed-to-keyed",
    ],
)
def test_old_rule_and_new_importer_leave_identical_rows_on_a_complete_emit(name):
    spec = shrunk(name)
    snap, emitted, (old, new) = ab(spec, OldRuleImporter, VoteEventImporter)
    v = replay.compare(snap, emitted, old, new, spec["expect"])
    assert v["ok"], v["fails"]
    assert v["facts"]["kept_by_new"] == 0
    assert v["facts"]["old_deleted"] == v["facts"]["new_deleted"]
    assert old["report"] == new["report"]


@pytest.mark.django_db
def test_person_votes_of_a_re_emitted_event_are_replaced_the_same_way():
    spec = shrunk("pv-replace")
    snap, emitted, (old, new) = ab(spec, OldRuleImporter, VoteEventImporter)
    v = replay.compare(snap, emitted, old, new, "same")
    assert v["ok"], v["fails"]
    assert v["facts"]["person_votes_changed"] == len(
        spec["stored"]
    )  # the scenario really changed them


@pytest.mark.django_db
@pytest.mark.parametrize(
    "name",
    [
        "mn-call1",
        "md-bills-only",
        "md-votes-only",
        "ut-skip-chamber",
        "tn-chamber-absent",
    ],
)
def test_partial_emit_differs_only_by_kept_rows_and_the_warning(name):
    spec = shrunk(name, 120 if name == "ut-skip-chamber" else 14)
    snap, emitted, (old, new) = ab(spec, OldRuleImporter, VoteEventImporter)
    v = replay.compare(snap, emitted, old, new, "survivors")
    assert v["ok"], v["fails"]
    assert v["facts"]["kept_by_new"] > 0
    assert v["facts"]["new_deleted"] < v["facts"]["old_deleted"]
    assert any(W in w for w in new["warnings"]) and not any(
        W in w for w in old["warnings"]
    )


@pytest.mark.django_db
def test_a_mutant_that_deletes_one_more_row_fails_the_comparator_on_a_complete_emit():
    spec = shrunk("mn-complete")
    snap, emitted, (old, mutant) = ab(spec, OldRuleImporter, MutantImporter)
    v = replay.compare(snap, emitted, old, mutant, "same")
    assert not v["ok"]
    assert any("NEW deleted" in f for f in v["fails"])
