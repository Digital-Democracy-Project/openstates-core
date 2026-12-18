"""OPEN-1747: `refresh-extraction` in slices, for every state: stable id order, `--after-id` / `-n`, a progress line,
a per-document time limit that skips and lists, scans skipped, and the old summary line kept."""
import re
import subprocess
import time
from unittest import mock

import pytest  # type: ignore
from click.testing import CliRunner

from openstates.cli import text_extract as text_extract_module
from openstates.cli.text_extract import _DocTimeout, _time_limit, refresh_extraction
from openstates.data.models import Bill, BillVersionDocument, Division, Jurisdiction, Organization


def _jurisdiction(abbr):
    Division.objects.get_or_create(id="ocd-division/country:us", defaults={"name": "USA"})
    jid = f"ocd-jurisdiction/country:us/state:{abbr}/government"
    j, _ = Jurisdiction.objects.get_or_create(
        id=jid, defaults={"division_id": "ocd-division/country:us", "name": abbr.upper()}
    )
    org, _ = Organization.objects.get_or_create(jurisdiction=j, name="House", classification="lower")
    session = j.legislative_sessions.create(identifier="2026", name="2026")
    return jid, session, org


def _bill(session, org, n, docs=("old\n",), errors=()):
    """A bill with the given stored texts (one document each); `errors` = indexes stored as error rows (scans)."""
    bill = Bill.objects.create(
        id=f"ocd-bill/00000000-0000-0000-0000-{n:012d}",
        identifier=f"HB {n}",
        title=f"Bill {n}",
        legislative_session=session,
        from_organization=org,
    )
    out = []
    for i, text in enumerate(docs):
        out.append(
            BillVersionDocument.objects.create(
                bill=bill,
                version_note=["Introduced", "Engrossed", "Enrolled"][i],
                version_date="",
                source_url=f"https://example.test/{n}-{i}.txt",
                media_type="text/plain",
                raw_text="" if i in errors else text,
                is_error=i in errors,
            )
        )
    return bill, out


def _run(jid, args, fake):
    with mock.patch("openstates.cli.text_extract.init_django"), mock.patch(
        "openstates.cli.text_extract.abbr_to_jid", return_value=jid
    ), mock.patch("openstates.cli.text_extract._reextract_document", side_effect=fake):
        return CliRunner().invoke(refresh_extraction, args)


def _new_text(doc):
    return {"attempted": True, "new_raw_text": "new\n", "new_is_error": False, "reason": None}


@pytest.mark.django_db
@pytest.mark.parametrize("abbr", ["ak", "ma"])  # state-agnostic: the same flags and the same walk for any state
class TestSlices:
    def _five(self, abbr):
        jid, session, org = _jurisdiction(abbr)
        # created out of id order on purpose: the walk is by id, not by creation
        bills = {n: _bill(session, org, n) for n in (3, 1, 5, 2, 4)}
        return jid, bills

    def test_walk_is_in_id_order(self, abbr):
        jid, bills = self._five(abbr)
        seen = []
        result = _run(jid, [abbr, "--dry-run"], lambda d: seen.append(d.bill.identifier) or _new_text(d))
        assert result.exit_code == 0, result.output
        assert seen == [f"HB {n}" for n in (1, 2, 3, 4, 5)]

    def test_n_and_after_id_cut_the_same_slices_a_full_run_walks(self, abbr):
        jid, bills = self._five(abbr)
        seen = []
        fake = lambda d: seen.append(d.bill.identifier) or _new_text(d)  # noqa: E731
        r1 = _run(jid, [abbr, "--dry-run", "-n", "2"], fake)
        assert seen == ["HB 1", "HB 2"]
        nxt = re.search(r"next slice: --after-id (\S+)", r1.output).group(1)
        assert nxt == bills[2][0].id
        r2 = _run(jid, [abbr, "--dry-run", "-n", "2", "--after-id", nxt], fake)
        nxt = re.search(r"next slice: --after-id (\S+)", r2.output).group(1)
        r3 = _run(jid, [abbr, "--dry-run", "-n", "2", "--after-id", nxt], fake)
        assert seen == [f"HB {n}" for n in (1, 2, 3, 4, 5)]  # every bill once, none twice
        assert "bills_seen=1 " in r3.output

    def test_progress_line_every_n_bills_names_the_slowest_document(self, abbr):
        jid, bills = self._five(abbr)
        slow_doc = bills[2][1][0]

        def fake(doc):
            if doc.pk == slow_doc.pk:
                time.sleep(0.15)
            return _new_text(doc)

        result = _run(jid, [abbr, "--dry-run", "--progress-every", "2"], fake)
        lines = [ln for ln in result.output.splitlines() if " progress " in ln]
        assert len(lines) == 2  # after bill 2 and bill 4 of 5
        assert "bills=2/5" in lines[0] and "bills=4/5" in lines[1]
        assert f"slowest_doc={slow_doc.pk}:" in lines[0]  # HB 2 is in the first window
        assert f"last_bill={bills[2][0].id}" in lines[0]

    def test_no_flags_keeps_the_old_summary_fields_in_place(self, abbr):
        jid, bills = self._five(abbr)
        result = _run(jid, [abbr, "--dry-run"], _new_text)
        assert re.search(
            rf"^{abbr}: \[DRY RUN\] bills_with_stale_docs=5 stale_docs=5 diffs_would_change=\d+ "
            r"docs_skipped=0 docs_refused=0 bills_seen=5 ",
            result.output,
            re.M,
        )
        assert "timeout_docs=0 timeout_bills=0" in result.output


@pytest.mark.django_db
class TestDocTimeout:
    def test_a_slow_document_is_skipped_and_listed_the_run_goes_on_and_the_bill_is_not_saved(self):
        jid, session, org = _jurisdiction("ma")
        slow_bill, (slow_a, slow_b) = _bill(session, org, 1, docs=("old\n", "old\n"))
        ok_bill, (ok,) = _bill(session, org, 2)

        def fake(doc):
            if doc.pk == slow_b.pk:
                time.sleep(5)  # interrupted by the limit
            return _new_text(doc)

        started = time.monotonic()
        result = _run(jid, ["ma", "--commit", "--doc-timeout", "0.3"], fake)
        assert time.monotonic() - started < 3
        assert result.exit_code == 0, result.output
        assert f"timed out, document ids: {slow_b.pk}" in result.output
        assert f"timed out, bill ids: {slow_bill.id}" in result.output
        assert "timeout_docs=1 timeout_bills=1" in result.output
        assert "bills_with_stale_docs=1 stale_docs=1 " in result.output  # only the other bill counts
        slow_a.refresh_from_db()
        ok.refresh_from_db()
        assert slow_a.raw_text == "old\n"  # the first document of the skipped bill was not half refreshed
        assert ok.raw_text == "new\n"

    def test_a_slow_comparison_rolls_the_bill_back_and_lists_it(self):
        jid, session, org = _jurisdiction("ma")
        bill, (a, b) = _bill(session, org, 1, docs=("old\n", "old\n"))

        def slow_recompute(b_):
            time.sleep(5)

        with mock.patch("openstates.cli.text_extract.recompute_bill_diff_order", side_effect=slow_recompute):
            result = _run(jid, ["ma", "--commit", "--doc-timeout", "0.3"], _new_text)
        assert result.exit_code == 0, result.output
        assert f"timed out, bill ids: {bill.id}" in result.output
        a.refresh_from_db()
        b.refresh_from_db()
        assert (a.raw_text, b.raw_text) == ("old\n", "old\n")  # the text saves rolled back with it
        assert "bills_with_stale_docs=0 stale_docs=0 " in result.output

    def test_dry_run_comparison_timeout_is_listed(self):
        jid, session, org = _jurisdiction("ma")
        bill, _ = _bill(session, org, 1, docs=("old\n", "old\n"))

        def slow(*a, **k):
            time.sleep(5)

        with mock.patch("openstates.cli.text_extract.recomputed_diffs_for_documents", side_effect=slow):
            result = _run(jid, ["ma", "--dry-run", "--doc-timeout", "0.3"], _new_text)
        assert f"timed out, bill ids: {bill.id}" in result.output
        assert "bills_with_stale_docs=0 stale_docs=0 " in result.output  # not counted, as in the commit path

    def test_zero_means_no_limit_as_before(self):
        jid, session, org = _jurisdiction("ma")
        _bill(session, org, 1)

        def fake(doc):
            time.sleep(0.4)
            return _new_text(doc)

        result = _run(jid, ["ma", "--dry-run"], fake)
        assert "timeout_docs=0 timeout_bills=0" in result.output and "stale_docs=1 " in result.output

    def test_time_limit_context_raises_and_restores_the_alarm(self):
        import signal

        with pytest.raises(_DocTimeout):
            with _time_limit(0.2):
                time.sleep(3)
        assert signal.getitimer(signal.ITIMER_REAL)[0] == 0
        with _time_limit(0):  # no limit: nothing armed
            assert signal.getitimer(signal.ITIMER_REAL)[0] == 0

    def test_an_interrupted_pdftotext_read_does_not_leave_the_process_running(self):
        from openstates.fulltext.utils import pdfdata_to_text

        real_popen = subprocess.Popen
        procs = []

        def fake_popen(cmd, **kw):
            p = real_popen(["sleep", "30"], **kw)
            procs.append(p)
            return p

        started = time.monotonic()
        with mock.patch("openstates.fulltext.utils.subprocess.Popen", side_effect=fake_popen):
            with pytest.raises(_DocTimeout):
                with _time_limit(0.3):
                    pdfdata_to_text(b"%PDF")
        # killed and reaped at once: left alone, the 30-second `sleep` would hold this call for 30 seconds
        assert time.monotonic() - started < 5
        assert procs and procs[0].poll() is not None


@pytest.mark.django_db
class TestScansSkipped:
    def test_error_rows_are_not_read_again_counted_and_still_take_part_as_stored(self):
        jid, session, org = _jurisdiction("ma")
        bill, (scan, text) = _bill(session, org, 1, docs=("", "old\n"), errors=(0,))
        read = []
        result = _run(
            jid, ["ma", "--dry-run", "--skip-error-docs"], lambda d: read.append(d.pk) or _new_text(d)
        )
        assert read == [text.pk]
        assert "docs_error_skipped=1" in result.output and "stale_docs=1 " in result.output

    def test_without_the_flag_error_rows_are_read_as_before(self):
        jid, session, org = _jurisdiction("ma")
        bill, (scan, text) = _bill(session, org, 1, docs=("", "old\n"), errors=(0,))
        read = []
        _run(jid, ["ma", "--dry-run"], lambda d: read.append(d.pk) or _new_text(d))
        assert read == [scan.pk, text.pk]


@pytest.mark.django_db
def test_massachusetts_shaped_bill_two_documents_one_very_long_completes_with_a_real_comparison():
    """The MA shape (H 5555, H 4240): two documents of about 12,000 lines on one bill, plus a scan row on another.
    The real comparison runs (no mock), a generous limit does not fire, and the progress and final lines come out."""
    jid, session, org = _jurisdiction("ma")
    long_old = "".join(f"line {i} old\n" for i in range(12000))
    long_new = "".join(f"line {i} new\n" if i % 500 == 0 else f"line {i} old\n" for i in range(12000))
    bill, docs = _bill(session, org, 1, docs=(long_old, long_old))
    _bill(session, org, 2, docs=("",), errors=(0,))

    def fake(doc):
        return {"attempted": True, "new_raw_text": long_new, "new_is_error": False, "reason": None}

    result = _run(jid, ["ma", "--dry-run", "--skip-error-docs", "--doc-timeout", "60", "--progress-every", "1"], fake)
    assert result.exit_code == 0, result.output
    assert "bills=2/2" in result.output
    assert "bills_with_stale_docs=1 stale_docs=2 " in result.output
    assert "docs_error_skipped=1" in result.output and "timeout_bills=0" in result.output


@pytest.mark.django_db(transaction=True)
def test_a_timeout_during_a_real_postgres_query_rolls_the_bill_back_and_the_next_bill_still_saves():
    """pm-review round 1: the time limit must hold when the slow step is a genuinely blocking PostgreSQL query
    (`pg_sleep`), not only slow Python: _DocTimeout (not a database error) comes out, the transaction rolls back,
    and the same connection saves the next bill."""
    from django.db import connection

    jid, session, org = _jurisdiction("ma")
    slow_bill, (slow_doc,) = _bill(session, org, 1)
    ok_bill, (ok_doc,) = _bill(session, org, 2)
    real = text_extract_module.recompute_bill_diff_order

    def blocking(bill):
        if bill.pk == slow_bill.pk:
            with connection.cursor() as cur:
                cur.execute("select pg_sleep(4)")
        return real(bill)

    started = time.monotonic()
    with mock.patch("openstates.cli.text_extract.recompute_bill_diff_order", side_effect=blocking):
        result = _run(jid, ["ma", "--commit", "--doc-timeout", "0.5"], _new_text)
    assert result.exit_code == 0, result.output
    assert f"timed out, bill ids: {slow_bill.id}" in result.output
    slow_doc.refresh_from_db()
    ok_doc.refresh_from_db()
    assert slow_doc.raw_text == "old\n"  # rolled back
    assert ok_doc.raw_text == "new\n"  # the next bill saved on the same connection
    print("elapsed", time.monotonic() - started)


def test_negative_option_values_are_refused_by_the_command_line():
    for args in (["ma", "--doc-timeout", "-1"], ["ma", "--progress-every", "-5"]):
        result = CliRunner().invoke(refresh_extraction, args)
        assert result.exit_code == 2 and "Invalid value" in result.output
