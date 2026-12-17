"""BROKER-539: the `relabel` dry run's "RECENT ENTRIES THAT WOULD PUBLISH" line (alert risk).

A relabel changes action classifications, so it can change a bill's stage entry keys; the broker's alerts engine
publishes an alert for every entry whose key is new and whose action is not older than BILL_EVENT_MAX_ACTION_AGE_DAYS
(default 14). The stand-in rule here: "Reported ..." gains committee-passage, "Referred ..." loses referral-committee.
"""

import datetime
import os
import re
import stat

import pytest

from openstates.cli.tests.test_open546_relabel import _bill, _ok
from openstates.data.models import Bill

MI = "ocd-jurisdiction/country:us/state:mi/government"


def rule(*, description, classification, chamber, date):
    if description.startswith("Reported"):
        return list(dict.fromkeys([*classification, "committee-passage"]))
    if description.startswith("Passed"):
        return list(dict.fromkeys([*classification, "passage"]))
    if description.startswith("Referred"):
        return [c for c in classification if c != "referral-committee"]
    return classification


RULES = {"mi": {"classify_action": rule}}

INTRO = ("2020-01-01", "lower", ["introduction"], "Introduced")


def ago(days):
    return (datetime.date.today() - datetime.timedelta(days=days)).isoformat()


def stage_change(identifier, date):
    """Reported (unlabelled) on `date`: the relabel makes it an In committee entry."""
    return _bill(MI, "Michigan", identifier, [INTRO, (date, "lower", [], "Reported out")])


def line(out):
    return next(x for x in out.splitlines() if "RECENT ENTRIES THAT WOULD PUBLISH" in x)


def numbers(out):
    return {k: int(v) for k, v in re.findall(r"(\w+)=(\d+)", line(out).split("):")[-1])}


def run(*args):
    return _ok("--dry-run", *args, rules=RULES)


@pytest.fixture
def six(db):
    return dict(
        a=stage_change("HB 1", ago(3)),  # (a) stage changes, 3 days ago: counted
        b=stage_change("HB 2", ago(20)),  # (b) the same change, 20 days ago: not counted
        c=stage_change("HB 3", ago(14)),  # (c) exactly 14 days: counted
        d=stage_change("HB 4", ago(15)),  # (c) 15 days: not counted
        e=_bill(  # (e) a relabel that changes nothing
            MI, "Michigan", "HB 5", [INTRO, (ago(1), "lower", ["committee-passage"], "Reported out")]
        ),
        f=_bill(  # (f) same stage and date, another action now makes the entry
            MI,
            "Michigan",
            "HB 6",
            [INTRO, (ago(2), "lower", ["referral-committee"], "Referred to committee"), (ago(2), "lower", [], "Reported out")],
        ),
        g=stage_change("HB 7", "no date"),  # (d) an unreadable date counts
    )


def test_counts_recent_new_entries_per_bill_and_splits_stage_from_same_stage(six):
    out = run()
    # a, c, f, g: four bills, four entries; f is the same stage and date as an old entry
    assert numbers(out) == dict(bills=4, entries=4, stage_changed=3, same_stage_other_action=1)
    assert "UPPER BOUND" in line(out) and "default 14, may be overridden" in line(out)
    sample = out.split("sample bills: ")[1].splitlines()[0]
    assert sorted(sample.split(", ")) == ["HB 1 (2026)", "HB 3 (2026)", "HB 6 (2026)", "HB 7 (2026)"]


@pytest.mark.parametrize("days,counted", [(3, 1), (14, 1), (15, 0), (20, 0)])
def test_the_window_edge(db, days, counted):
    stage_change("HB 1", ago(days))
    assert numbers(run())["entries"] == counted


def test_an_unreadable_date_counts(db):
    stage_change("HB 1", "garbage")
    assert numbers(run())["entries"] == 1


def test_a_relabel_that_changes_no_stage_counts_nothing(db):
    _bill(MI, "Michigan", "HB 5", [INTRO, (ago(1), "lower", ["committee-passage"], "Reported out")])
    _bill(MI, "Michigan", "HB 6", [])  # a bill with no actions
    assert numbers(run()) == dict(bills=0, entries=0, stage_changed=0, same_stage_other_action=0)


def test_alert_window_days_changes_the_result(six):
    assert numbers(run("--alert-window-days", "30"))["bills"] == 6  # b and d now fall inside
    assert numbers(run("--alert-window-days", "2"))["bills"] == 2  # f (2 days) and g (unreadable)
    assert "within 30 days" in line(run("--alert-window-days", "30"))
    assert "an unreadable date counts" in line(run())


def test_the_commit_run_is_unchanged_and_prints_no_such_line(six, tmp_path):
    before = {b.pk: b.updated_at for b in Bill.objects.all()}
    out = _ok("--commit", "--list", str(tmp_path / "c.csv"), rules=RULES)
    assert "RECENT ENTRIES" not in out
    assert "[COMMITTED] actions changed=7" in out
    assert before.keys() == {b.pk for b in Bill.objects.all()}


def test_an_entry_the_bill_already_has_is_not_new(db):
    # the recent Introduced entry exists under the old and the new labels (same key): not counted; the one entry that
    # is new (In committee) is 30 days old, outside the window
    _bill(MI, "Michigan", "HB 1", [("%s" % ago(1), "lower", ["introduction"], "Introduced"), (ago(30), "lower", [], "Reported out")])
    assert numbers(run())["entries"] == 0


def _listing(tmp_path, *extra):
    return _run_raw("--dry-run", "--list-bills", str(tmp_path), *extra)


def _run_raw(*args):
    from openstates.cli.tests.test_open546_relabel import _run

    return _run(*args, rules=RULES)


def test_list_bills_writes_exactly_the_counted_bills_once_each_mode_600_and_prints_no_ids(six, tmp_path):
    result = _listing(tmp_path)
    assert result.exit_code == 0, result.output
    name = f"relabel-publish-risk-mi-{datetime.date.today():%Y%m%d}.txt"
    path = tmp_path / name
    ids = path.read_text().splitlines()
    counted = {b.pk for b in (six["a"], six["c"], six["f"], six["g"])}  # f has 2 changed actions, one new entry
    assert set(ids) == counted and len(ids) == 4 and all(i.startswith("ocd-bill/") for i in ids)
    assert stat.S_IMODE(os.stat(path).st_mode) == 0o600
    assert f"bill ids written: 4 -> {name}" in result.output
    assert not any(i in result.output for i in ids) and str(tmp_path) not in result.output
    assert numbers(result.output)["bills"] == 4  # the printed counts are as before


def test_a_bill_with_several_new_entries_is_listed_once(db, tmp_path):
    bill = _bill(
        MI, "Michigan", "HB 9", [INTRO, (ago(2), "lower", [], "Reported out"), (ago(1), "lower", [], "Passed House")]
    )
    assert numbers(run()) == dict(bills=1, entries=2, stage_changed=2, same_stage_other_action=0)
    result = _listing(tmp_path)
    [name] = os.listdir(tmp_path)
    assert (tmp_path / name).read_text().splitlines() == [bill.pk] and "bill ids written: 1" in result.output


def test_list_bills_with_nothing_counted_writes_an_empty_file(db, tmp_path):
    _bill(MI, "Michigan", "HB 5", [INTRO, (ago(1), "lower", ["committee-passage"], "Reported out")])
    result = _listing(tmp_path)
    assert result.exit_code == 0, result.output
    [name] = os.listdir(tmp_path)
    assert (tmp_path / name).read_text() == "" and f"bill ids written: 0 -> {name}" in result.output


def test_list_bills_is_refused_with_commit_and_writes_nothing(six, tmp_path):
    result = _run_raw("--commit", "--list", str(tmp_path / "c.csv"), "--list-bills", str(tmp_path))
    assert result.exit_code != 0 and "dry run only" in result.output
    assert os.listdir(tmp_path) == [] and Bill.objects.get(pk=six["a"].pk).stage is None


def test_list_bills_never_overwrites_a_file(six, tmp_path):
    assert _listing(tmp_path).exit_code == 0
    [name] = os.listdir(tmp_path)
    (tmp_path / name).write_text("keep\n")
    result = _listing(tmp_path)
    assert result.exit_code != 0 and "already exists" in result.output
    assert (tmp_path / name).read_text() == "keep\n"


def test_a_failed_write_leaves_no_file_and_a_retry_can_run(six, tmp_path):
    from unittest import mock

    class Broken:
        def __iter__(self):
            raise OSError("disk full")

    real = __import__("openstates.cli.text_extract", fromlist=["x"])._publish_risk_preview

    def broken(*args):
        return dict(real(*args), ids=Broken())

    with mock.patch("openstates.cli.text_extract._publish_risk_preview", broken):
        assert _listing(tmp_path).exit_code != 0
    assert os.listdir(tmp_path) == []
    assert _listing(tmp_path).exit_code == 0 and len(os.listdir(tmp_path)) == 1
