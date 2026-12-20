"""OPEN-1778: `check-live` reports archived documents whose live file no longer matches the stored hash.

End-to-end against the real command and a real test database. Only the network (`_fetch_bytes`) and the file reader
are stubbed. The command must be READ ONLY: every test that runs it also checks that no row changed.
"""
import hashlib
from unittest import mock

import pytest
import requests
from click.testing import CliRunner

from openstates.cli.text_extract import check_live
from openstates.cli.tests.test_text_extract import _make_bill
from openstates.data.models import BillVersionDocument

AR = "ocd-jurisdiction/country:us/state:ar/government"
TX = "ocd-jurisdiction/country:us/state:tx/government"
BASE = "https://x.test/Bills/"

# What the site printed when we archived, and the re-issued file: one word added in the sponsor line (Arkansas, 12-04).
OLD = b"%PDF-1.4\nBy: Senator McGruder\nAn act to amend the law."
NEW = b"%PDF-1.4\nBy: Senator J. McGruder\nAn act to amend the law."


def _doc(bill, name, data=OLD, text=None, url=None, **extra):
    fields = dict(archive_location=f"s3://bucket/{name}.pdf")
    fields.update(extra)
    return BillVersionDocument.objects.create(
        bill=bill,
        version_note="Introduced",
        version_date="",
        source_url=url or f"{BASE}{name}.pdf",
        media_type="application/pdf",
        raw_text=(data if text is None else text.encode()).decode(),
        sha256_hash=hashlib.sha256(data).hexdigest(),
        **fields,
    )


def _snapshot():
    return sorted(
        BillVersionDocument.objects.values_list(
            "id", "source_url", "raw_text", "sha256_hash", "archive_location", "diff_from_previous_version"
        )
    )


def _run(live, *args, state="ar", fetch=None):
    """Run the command. `live` maps address -> bytes (or an Exception to raise)."""
    calls = []

    def fake_fetch(url):
        calls.append(url)
        got = live[url]
        if isinstance(got, Exception):
            raise got
        return got

    jid = {"ar": AR, "tx": TX}[state]
    with mock.patch("openstates.cli.text_extract.init_django"), mock.patch(
        "openstates.cli.text_extract.abbr_to_jid", return_value=jid
    ), mock.patch("openstates.cli.text_extract._fetch_bytes", side_effect=fetch or fake_fetch), mock.patch(
        "openstates.cli.text_extract.get_extract_func", return_value=lambda data, meta: data.decode("utf-8")
    ), mock.patch("openstates.cli.text_extract.time.sleep") as sleep, mock.patch(
        "openstates.cli.text_extract._upload_and_verify"
    ) as up1, mock.patch("openstates.cli.text_extract._upload_and_verify_direct") as up2:
        result = CliRunner().invoke(check_live, [state, *args])
    result.calls = calls
    result.sleep = sleep
    result.uploads = up1.call_count + up2.call_count
    return result


@pytest.fixture
def ar(db):
    return _make_bill(jid=AR, jurisdiction_name="Arkansas")


def test_same_bytes_is_unchanged_and_nothing_is_written(ar):
    _doc(ar, "HB1")
    before = _snapshot()
    r = _run({f"{BASE}HB1.pdf": OLD})
    assert r.exit_code == 0, r.output
    assert "1 documents checked | unchanged=1 changed=0" in r.output
    assert "changed: document" not in r.output
    assert _snapshot() == before
    assert r.uploads == 0


def test_a_one_word_reissue_is_reported_with_its_text_difference_and_changes_nothing(ar):
    doc = _doc(ar, "HB1006")
    before = _snapshot()
    r = _run({f"{BASE}HB1006.pdf": NEW})
    assert "unchanged=0 changed=1 (text_same=0 text_differs=1" in r.output
    line = next(ln for ln in r.output.splitlines() if "changed: document" in ln)
    assert f"document {doc.id} bill HB 1 {BASE}HB1006.pdf" in line
    assert f"stored={hashlib.sha256(OLD).hexdigest()[:12]} live={hashlib.sha256(NEW).hexdigest()[:12]}" in line
    assert "text differs: 0 stored words gone, 1 live words new" in line
    assert _snapshot() == before  # the old hash and the old text are still the stored ones
    assert r.uploads == 0


def test_different_bytes_with_the_same_text_is_reported_as_text_same(ar):
    """Idaho's H 503, H 685 and S 1276: the file's bytes moved, the words did not."""
    _doc(ar, "H0503")
    r = _run({f"{BASE}H0503.pdf": OLD + b"\n"})  # a trailing newline: other bytes, same words
    assert "changed=1 (text_same=1 text_differs=0" in r.output
    assert "(text same)" in r.output


def test_a_missing_page_and_a_timeout_are_counted_and_do_not_stop_the_run(ar):
    _doc(ar, "GONE")
    _doc(ar, "SLOW")
    _doc(ar, "OK")
    live = {
        f"{BASE}GONE.pdf": requests.exceptions.HTTPError("404 Not Found"),
        f"{BASE}SLOW.pdf": requests.exceptions.Timeout("read timed out"),
        f"{BASE}OK.pdf": OLD,
    }
    r = _run(live)
    assert r.exit_code == 0, r.output
    assert "3 addresses, 1 documents checked | unchanged=1 changed=0" in r.output
    assert "fetch_errors=2" in r.output
    assert f"not fetched: {BASE}GONE.pdf" in r.output
    assert f"not fetched: {BASE}SLOW.pdf" in r.output


def test_a_block_page_is_counted_as_blocked_not_as_a_changed_paper(ar):
    _doc(ar, "HB1")
    r = _run({f"{BASE}HB1.pdf": b"<html>Access Denied</html>"})
    assert "changed=0" in r.output and "blocked=1" in r.output
    assert "unchanged=0" in r.output


def test_five_connection_failures_in_a_row_end_the_run(ar):
    for i in range(6):
        _doc(ar, f"D{i}")
    live = {f"{BASE}D{i}.pdf": requests.exceptions.ConnectionError("refused") for i in range(6)}
    r = _run(live)
    assert r.exit_code == 1
    assert "aborted" in r.output
    assert len(r.calls) == 5


def test_one_fetch_per_address_and_every_row_of_it_is_checked(ar):
    _doc(ar, "SAME")
    other = ar.versions.create(note="Engrossed", date="")
    BillVersionDocument.objects.create(
        bill=ar,
        version_note="Engrossed",
        version_date="",
        source_url=f"{BASE}SAME.pdf",
        media_type="application/pdf",
        raw_text=OLD.decode(),
        sha256_hash=hashlib.sha256(OLD).hexdigest(),
        archive_location="s3://bucket/SAME2.pdf",
    )
    assert other  # a second version of the same file
    r = _run({f"{BASE}SAME.pdf": OLD})
    assert r.calls == [f"{BASE}SAME.pdf"]
    assert "1 addresses, 2 documents checked | unchanged=2" in r.output


def test_only_the_named_state_and_only_rows_with_a_hash_are_fetched(ar, db):
    tx = _make_bill(jid=TX, jurisdiction_name="Texas")
    _doc(ar, "A1")
    _doc(tx, "T1")
    nohash = _doc(ar, "NOHASH")
    nohash.sha256_hash = None
    nohash.save()
    r = _run({f"{BASE}A1.pdf": OLD})
    assert r.calls == [f"{BASE}A1.pdf"]


def test_n_limits_the_addresses_and_delay_is_kept_between_fetches(ar):
    for i in range(3):
        _doc(ar, f"N{i}")
    live = {f"{BASE}N{i}.pdf": OLD for i in range(3)}
    r = _run(live, "-n", "2", "--delay", "2")
    assert len(r.calls) == 2
    assert [c.args for c in r.sleep.call_args_list] == [(2.0,)]  # between the two fetches, not before the first


def test_a_california_stored_text_address_is_not_a_live_address(ar):
    from openstates.ddp_states.ca import DUMP_HOST, DUMP_PATH

    url = f"https://{DUMP_HOST}{DUMP_PATH}?bill_version_id=20250AB1_99"
    _doc(ar, "CA", url=url)
    r = _run({})
    assert r.calls == []
    assert "no_live_address=1" in r.output


def test_the_command_writes_through_no_model_method(ar):
    """Mutation guard for 'read only': a save, update or delete anywhere would fail here."""
    _doc(ar, "HB1")
    with mock.patch.object(BillVersionDocument, "save", side_effect=AssertionError("save")), mock.patch.object(
        BillVersionDocument, "delete", side_effect=AssertionError("delete")
    ):
        r = _run({f"{BASE}HB1.pdf": NEW})
    assert r.exit_code == 0, r.output
    assert "changed=1" in r.output


def test_only_rows_the_archive_never_fetches_again_are_checked(ar):
    """The archive skips a row that is an error or has an archive copy; a hash with neither is its own retry."""
    _doc(ar, "ARCHIVED")
    _doc(ar, "ERRORROW", archive_location=None, is_error=True)
    _doc(ar, "RETRY", archive_location=None)
    _doc(ar, "EMPTYLOC", archive_location="")
    r = _run({f"{BASE}ARCHIVED.pdf": OLD, f"{BASE}ERRORROW.pdf": OLD})
    assert sorted(r.calls) == [f"{BASE}ARCHIVED.pdf", f"{BASE}ERRORROW.pdf"]


def test_n_and_delay_reject_values_that_would_mean_something_else(ar):
    _doc(ar, "A")
    assert _run({}, "-n", "0").exit_code == 2  # not "everything"
    assert _run({}, "--delay", "-1").exit_code == 2
