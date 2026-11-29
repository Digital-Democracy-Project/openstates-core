"""OPEN-971: the word-level comparison can be the stored comparison, per state, off for every state.

A state is switched on by `WORDWISE_DIFF = True` in openstates/ddp_states/<st>.py. The archiver and
`recompute-diff-order` read that one switch, so they store the same view. A stored word comparison starts with the
two marker lines `--- words` / `+++ words` (the website reads them exactly). The texts are written by hand in the
shape of the Hawaii pairs of OPEN-967; the hand-made pairs, not the legislature's text.

The tests that need Postgres (marked django_db) are the same kind as test_open539's: they run in the repo's CI
database environment, not in the plain Python 3.9 venv.
"""

import csv
import difflib
import importlib
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import pytest
from click.testing import CliRunner

from openstates import ddp_states
from openstates.cli import text_extract
from openstates.cli.text_extract import (
    _compare_texts,
    _use_word_view,
    _word_diff,
    apply_prediff_cleaning,
    recompute_diff_order,
    recomputed_diffs_for_documents,
)
from openstates.metadata import STATES_BY_ABBR

OLD = (
    "The department shall report to the legislature no later than twenty\n"
    "days before the convening of each regular session on the\n"
    "status of the program.\n"
)
NEW = (
    "The department shall report to the legislature no later than thirty days before the\n"
    "convening of each regular session on the status of the program.\n"
)
PDF = "application/pdf"


def independent_line_diff(old, new, name):
    """The line comparison as the archiver stored it before OPEN-967, written out here: cleaning, then unified_diff."""
    old, new = apply_prediff_cleaning(
        old, new, jurisdiction_name=name, is_bill=True, prior_media_type=PDF, cur_media_type=PDF
    )
    return "\n".join(difflib.unified_diff(old.splitlines(), new.splitlines(), lineterm=""))


def compare(name, old=OLD, new=NEW, **kw):
    return _compare_texts(
        old, new, jurisdiction_name=name, is_bill=True, prior_media_type=PDF, cur_media_type=PDF, **kw
    )


@pytest.fixture
def hawaii_on(monkeypatch):
    monkeypatch.setattr(text_extract, "_WORDWISE_JURISDICTIONS", frozenset({"Hawaii"}))


# ---- the marker -------------------------------------------------------------------------------------------------


def test_a_word_comparison_starts_with_exactly_the_two_marker_lines():
    lines = _word_diff(OLD, NEW).split("\n")
    assert lines[0] == "--- words"
    assert lines[1] == "+++ words"
    assert lines[2].startswith("@@ -")
    assert "-twenty" in lines and "+thirty" in lines


def test_an_empty_word_comparison_has_no_marker():
    assert _word_diff("a b\nc", "a   b c\n") == ""


def test_the_line_diff_keeps_its_own_headers():
    line = independent_line_diff(OLD, NEW, "Test").split("\n")
    assert line[:2] == ["--- ", "+++ "]
    assert compare("Test") == independent_line_diff(OLD, NEW, "Test")


# ---- the switch: off for every state, byte-identical when off ------------------------------------------------------


def test_every_state_is_off_unless_its_own_file_says_on():
    on = set()
    for state in STATES_BY_ABBR.values():
        try:
            module = importlib.import_module(f"openstates.ddp_states.{state.abbr.lower()}")
        except ModuleNotFoundError:
            continue
        if getattr(module, "WORDWISE_DIFF", False):
            on.add(state.name)
    assert text_extract._WORDWISE_JURISDICTIONS == frozenset(on)
    for state in STATES_BY_ABBR.values():
        assert _use_word_view(None, state.name) == (state.name in on)


def test_off_states_store_exactly_the_line_comparison():
    # every state, with its own cleaner: the stored comparison is the independent cleaning + unified_diff
    for state in STATES_BY_ABBR.values():
        if state.name in text_extract._WORDWISE_JURISDICTIONS:
            continue
        assert compare(state.name) == independent_line_diff(OLD, NEW, state.name), state.name


def test_the_state_file_attribute_is_what_switches_a_state_on(monkeypatch):
    from openstates.ddp_states import hi

    monkeypatch.setattr(hi, "WORDWISE_DIFF", True, raising=False)
    assert ddp_states.state_values_by_name("WORDWISE_DIFF") == {"Hawaii": True}


def test_a_state_that_is_on_stores_the_word_comparison_and_no_other_does(hawaii_on):
    assert compare("Hawaii") == _word_diff(OLD, NEW)
    assert compare("Hawaii").startswith("--- words\n+++ words\n")
    assert compare("Idaho") == independent_line_diff(OLD, NEW, "Idaho")
    # an explicit choice still wins: the dry run for a state that is off, and a forced line diff for one that is on
    assert compare("Idaho", wordwise=True) == _word_diff(OLD, NEW)
    assert compare("Hawaii", wordwise=False) == independent_line_diff(OLD, NEW, "Hawaii")


def _doc(i, note, text, diff, date):
    return SimpleNamespace(
        id=i, version_note=note, version_date=date, media_type=PDF, source_url=f"https://example.test/{i}.pdf",
        raw_text=text, is_error=False, diff_from_previous_version=diff, diff_baseline_id=None,
    )


def _recompute(**kw):
    docs = [_doc(1, "Introduced", OLD, None, "2026-01-01"), _doc(2, "House Draft 1", NEW, None, "2026-02-01")]
    return recomputed_diffs_for_documents(
        docs, jurisdiction_name=kw.pop("name", "Hawaii"), is_bill=True, bill_identifier="HB 549", **kw
    )


def test_recompute_follows_the_switch_and_records_time_and_size(hawaii_on):
    result = _recompute()
    [(doc, new)] = result["changed"]
    assert new == _word_diff(OLD, NEW)
    [(stat_doc, seconds, size)] = result["word_stats"]
    assert stat_doc is doc and seconds >= 0 and size == len(new.encode())


def test_recompute_of_an_off_state_is_the_line_comparison_with_no_stats():
    result = _recompute()
    assert [new for _, new in result["changed"]] == [independent_line_diff(OLD, NEW, "Hawaii")]
    assert result["word_stats"] == []


# ---- the command's guards (all refuse before the database is opened) -----------------------------------------------


def _refused(args, message, switched_on=("Hawaii",)):
    with mock.patch.object(text_extract, "_WORDWISE_JURISDICTIONS", frozenset(switched_on)), mock.patch(
        "openstates.cli.text_extract.init_django"
    ) as init:
        result = CliRunner().invoke(recompute_diff_order, args)
    assert result.exit_code != 0
    assert message in result.output
    init.assert_not_called()


def test_a_word_commit_needs_a_list(tmp_path):
    _refused(["hi", "--commit", "--expect", "1"], "needs --list FILE")


def test_a_word_commit_needs_an_expected_count(tmp_path):
    _refused(["hi", "--commit", "--list", str(tmp_path / "a.csv")], "needs --expect N")


def test_a_wordwise_commit_is_refused_for_a_state_that_is_off(tmp_path):
    _refused(["id", "--wordwise", "--commit", "--list", str(tmp_path / "a.csv"), "--expect", "1"], "WORDWISE_DIFF is off")


def test_a_wordwise_commit_is_refused_for_all_states(tmp_path):
    _refused(["all", "--wordwise", "--commit", "--list", str(tmp_path / "a.csv"), "--expect", "1"], "one state at a time")


def test_a_plain_all_commit_is_refused_once_any_state_is_on(tmp_path):
    # no --wordwise: the switch of one state must not turn `all --commit` into a mixed-state word commit
    _refused(["all", "--commit", "--list", str(tmp_path / "a.csv"), "--expect", "1"], "one state at a time")


def test_undo_takes_no_other_option(tmp_path):
    _refused(["hi", "--undo", str(tmp_path / "a.csv"), "--expect", "1"], "--undo puts back")


def test_expect_without_the_word_view_is_still_refused():
    _refused(["id", "--expect", "1"], "--expect goes with --baseline-only or the word view")


# ---- the database paths (need Postgres) ------------------------------------------------------------------------------

HI_JID = "ocd-jurisdiction/country:us/state:hi/government"


def _hawaii_bill():
    from openstates.cli.tests.test_text_extract import _make_bill

    bill = _make_bill(jid=HI_JID, jurisdiction_name="Hawaii")
    for note, date, url in (
        ("Introduced", "2026-01-01", "https://x.test/1.pdf"),
        ("House Draft 1", "2026-02-01", "https://x.test/2.pdf"),
    ):
        version = bill.versions.create(note=note, date=date)
        version.links.create(url=url, media_type=PDF)
    return bill


def _archive_hawaii(bill):
    from openstates.cli.tests.test_open224_procedural_documents import _archive

    return _archive(bill, {"https://x.test/1.pdf": OLD, "https://x.test/2.pdf": NEW})


def _stored(bill):
    from openstates.data.models import BillVersionDocument

    return {d.version_note: d for d in BillVersionDocument.objects.filter(bill=bill)}


def _run(*args):
    with mock.patch("openstates.cli.text_extract.init_django"), mock.patch(
        "openstates.cli.text_extract.abbr_to_jid", return_value=HI_JID
    ):
        return CliRunner().invoke(recompute_diff_order, ["hi", *args])


@pytest.mark.django_db
def test_archiver_stores_the_line_diff_when_off():
    bill = _hawaii_bill()
    _archive_hawaii(bill)
    assert _stored(bill)["House Draft 1"].diff_from_previous_version == independent_line_diff(OLD, NEW, "Hawaii")


@pytest.mark.django_db
def test_archiver_stores_the_word_view_when_on(hawaii_on):
    bill = _hawaii_bill()
    _archive_hawaii(bill)
    stored = _stored(bill)["House Draft 1"].diff_from_previous_version
    assert stored == _word_diff(OLD, NEW)
    assert stored.startswith("--- words\n+++ words\n")


@pytest.mark.django_db
def test_commit_replaces_the_line_diff_and_undo_puts_it_back(tmp_path):
    bill = _hawaii_bill()
    _archive_hawaii(bill)  # off: the line diff is stored
    line = independent_line_diff(OLD, NEW, "Hawaii")
    before = {n: (d.diff_from_previous_version, d.diff_baseline_id) for n, d in _stored(bill).items()}
    listing = tmp_path / "words.csv"
    with mock.patch.object(text_extract, "_WORDWISE_JURISDICTIONS", frozenset({"Hawaii"})):
        dry = _run("--dry-run")
        assert dry.exit_code == 0, dry.output
        assert "word comparisons=1" in dry.output and "corrected=1" in dry.output
        assert _stored(bill)["House Draft 1"].diff_from_previous_version == line  # a dry run writes nothing
        wrong = _run("--commit", "--list", str(listing), "--expect", "5")
        assert wrong.exit_code != 0 and "not the expected 5" in wrong.output
        assert _stored(bill)["House Draft 1"].diff_from_previous_version == line  # rolled back
        assert not listing.exists() and not Path(f"{listing}.partial").exists()
        done = _run("--commit", "--list", str(listing), "--expect", "1")
        assert done.exit_code == 0, done.output
    assert _stored(bill)["House Draft 1"].diff_from_previous_version == _word_diff(OLD, NEW)
    with open(listing, newline="") as f:
        [row] = list(csv.DictReader(f))
    assert row["old_comparison"] == line and row["old_comparison_is_null"] == ""
    assert int(row["word_bytes"]) == len(_word_diff(OLD, NEW).encode()) and float(row["word_seconds"]) >= 0
    undo = _run("--undo", str(listing), "--commit")
    assert undo.exit_code == 0, undo.output
    assert {n: (d.diff_from_previous_version, d.diff_baseline_id) for n, d in _stored(bill).items()} == before


@pytest.mark.django_db
def test_off_state_recompute_output_and_list_are_unchanged(tmp_path):
    bill = _hawaii_bill()
    _archive_hawaii(bill)
    listing = tmp_path / "plain.csv"
    result = _run("--dry-run", "--list", str(listing))
    assert result.exit_code == 0, result.output
    assert "word comparisons" not in result.output
    assert listing.read_text().splitlines()[0] == ",".join(text_extract._COMPARISON_LIST_HEADER)
