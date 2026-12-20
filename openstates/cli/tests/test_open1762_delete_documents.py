"""OPEN-1762: `os-text-extract delete-documents <state> --ids ... --expect N [--commit]`.

Deletes exactly the listed `ddp_bill_version_document` rows of one state, after checking the count, that every id
exists and resolves (through the version links) to that state alone, and that nothing refers to the rows. It never
touches a bill, a version, a link or an archive object.
"""

import hashlib
import json
from unittest import mock

import pytest
from click.testing import CliRunner

from openstates.cli.text_extract import delete_documents
from openstates.cli.tests.test_text_extract import _make_bill
from openstates.data.models import Bill, BillVersion, BillVersionDocument, BillVersionLink

AR = "ocd-jurisdiction/country:us/state:ar/government"
TX = "ocd-jurisdiction/country:us/state:tx/government"


def _paper(bill, name, text="HB 1006 text", linked=True, **extra):
    url = f"https://x.test/assembly/2027/2027R/Bills/{name}.pdf"
    if linked:
        version = bill.versions.create(note="Introduced", date="")
        version.links.create(url=url, media_type="application/pdf")
    return BillVersionDocument.objects.create(
        bill=bill,
        version_note="Introduced",
        version_date="",
        source_url=url,
        media_type="application/pdf",
        raw_text=text,
        sha256_hash="a" * 64,
        archive_location=f"s3://bucket/{name}.pdf",
        **extra,
    )


@pytest.fixture
def world(db):
    ar = _make_bill(jid=AR, jurisdiction_name="Arkansas")
    other = _make_bill(jid=TX, jurisdiction_name="Texas")
    docs = [_paper(ar, f"HB100{i}", text=f"text {i}") for i in range(3)]
    keep = _paper(ar, "HB2000", text="keep me")
    tx_doc = _paper(other, "TX1")
    return ar, other, docs, keep, tx_doc


def _run(state, ids, expect, *args):
    with mock.patch("openstates.cli.text_extract.init_django"), mock.patch(
        "openstates.cli.text_extract.abbr_to_jid",
        return_value={"ar": AR, "tx": TX}[state],
    ):
        return CliRunner().invoke(
            delete_documents,
            [state, "--ids", ",".join(str(i) for i in ids), "--expect", str(expect), *args],
        )


def _all_ids():
    return set(BillVersionDocument.objects.values_list("id", flat=True))


def _snapshot():
    return (
        _all_ids(),
        set(Bill.objects.values_list("id", flat=True)),
        BillVersion.objects.count(),
        BillVersionLink.objects.count(),
    )


@pytest.mark.django_db
def test_dry_run_is_the_default_and_writes_nothing(world):
    ar, other, docs, keep, tx_doc = world
    before = _snapshot()
    result = _run("ar", [d.id for d in docs], 3)
    assert result.exit_code == 0, result.output
    assert "[DRY RUN]" in result.output and "dry run, nothing written" in result.output
    assert "deleted" not in result.output.replace("dry run, nothing written; 3 documents would be deleted", "")
    for d in docs:
        md5 = hashlib.md5(d.raw_text.encode()).hexdigest()
        assert f"id={d.id} source_url={d.source_url}" in result.output
        assert f"raw_text_md5={md5}" in result.output
        assert f"archive_location={d.archive_location}" in result.output
    assert "raw_text_chars=6" in result.output
    assert _snapshot() == before


@pytest.mark.django_db
def test_commit_deletes_exactly_the_listed_rows_and_prints_deleted_n(world):
    ar, other, docs, keep, tx_doc = world
    bills, versions, links = _snapshot()[1:]
    result = _run("ar", [d.id for d in docs], 3, "--commit")
    assert result.exit_code == 0, result.output
    assert "deleted 3" in result.output
    assert _all_ids() == {keep.id, tx_doc.id}
    assert _snapshot()[1:] == (bills, versions, links)
    # the saved copy printed before the delete is machine readable
    start = result.output.index("{")
    saved = json.loads(result.output[start : result.output.rindex("}") + 1])
    assert [r["id"] for r in saved["rows"]] == sorted(d.id for d in docs)
    assert saved["rows"][0]["raw_text_md5"] == hashlib.md5(b"text 0").hexdigest()


@pytest.mark.django_db
def test_commit_writes_the_record_to_the_named_file_and_never_overwrites(world, tmp_path):
    ar, other, docs, keep, tx_doc = world
    path = tmp_path / "record.json"
    assert _run("ar", [docs[0].id], 1, "--commit", "--record", str(path)).exit_code == 0
    assert json.loads(path.read_text())["rows"][0]["id"] == docs[0].id
    again = _run("ar", [docs[1].id], 1, "--commit", "--record", str(path))
    assert again.exit_code != 0 and "already exists" in again.output
    assert docs[1].id in _all_ids()


@pytest.mark.django_db
def test_wrong_expect_aborts_and_writes_nothing(world):
    ar, other, docs, keep, tx_doc = world
    before = _snapshot()
    result = _run("ar", [d.id for d in docs], 2, "--commit")
    assert result.exit_code != 0 and "not the expected 2" in result.output
    assert _snapshot() == before


@pytest.mark.django_db
def test_a_missing_id_aborts_and_writes_nothing(world):
    ar, other, docs, keep, tx_doc = world
    before = _snapshot()
    result = _run("ar", [docs[0].id, 999999], 2, "--commit")
    assert result.exit_code != 0 and "ids not found: [999999]" in result.output
    assert _snapshot() == before


@pytest.mark.django_db
def test_an_id_of_another_state_aborts_and_writes_nothing(world):
    ar, other, docs, keep, tx_doc = world
    before = _snapshot()
    result = _run("ar", [docs[0].id, tx_doc.id], 2, "--commit")
    assert result.exit_code != 0 and f"another jurisdiction: [{tx_doc.id}]" in result.output
    assert _snapshot() == before


@pytest.mark.django_db
def test_an_address_shared_with_another_state_aborts(world):
    """One address linked from an Arkansas version and a Texas version resolves to two states: not this state's alone."""
    ar, other, docs, keep, tx_doc = world
    version = other.versions.create(note="Introduced", date="")
    version.links.create(url=docs[0].source_url, media_type="application/pdf")
    result = _run("ar", [docs[0].id], 1, "--commit")
    assert result.exit_code != 0 and "another jurisdiction" in result.output
    assert docs[0].id in _all_ids()


@pytest.mark.django_db
def test_an_id_that_resolves_to_no_jurisdiction_aborts(world):
    ar, other, docs, keep, tx_doc = world
    orphan = _paper(ar, "ORPHAN", linked=False)
    before = _snapshot()
    result = _run("ar", [docs[0].id, orphan.id], 2, "--commit")
    assert result.exit_code != 0 and f"no jurisdiction): [{orphan.id}]" in result.output
    assert _snapshot() == before


@pytest.mark.django_db
def test_a_document_another_comparison_is_based_on_aborts(world):
    ar, other, docs, keep, tx_doc = world
    BillVersionDocument.objects.filter(id=keep.id).update(diff_baseline_id=docs[1].id)
    before = _snapshot()
    result = _run("ar", [d.id for d in docs], 3, "--commit")
    assert result.exit_code != 0
    assert f"diff_baseline_id row {keep.id} -> {docs[1].id}" in result.output
    assert _snapshot() == before
    # the dry run reports it too and stays a dry run
    dry = _run("ar", [d.id for d in docs], 3)
    assert dry.exit_code != 0 and "REFERENCED" in dry.output
    assert _snapshot() == before


@pytest.mark.django_db
def test_a_baseline_pointing_at_an_unlisted_document_is_no_reference(world):
    ar, other, docs, keep, tx_doc = world
    BillVersionDocument.objects.filter(id=docs[0].id).update(diff_baseline_id=keep.id)
    result = _run("ar", [d.id for d in docs], 3, "--commit")
    assert result.exit_code == 0, result.output
    assert _all_ids() == {keep.id, tx_doc.id}


@pytest.mark.django_db
def test_more_than_fifty_ids_and_bad_lists_are_refused(world):
    ar, other, docs, keep, tx_doc = world
    before = _snapshot()
    many = list(range(1, 52))
    assert "the most one call takes is 50" in _run("ar", many, 51, "--commit").output
    assert "comma-separated integers" in _run("ar", ["x"], 1, "--commit").output
    assert "twice" in _run("ar", [docs[0].id, docs[0].id], 2, "--commit").output
    assert _run("ar", [docs[0].id], 1, "--commit").exit_code == 0
    assert _snapshot()[0] == before[0] - {docs[0].id}


@pytest.mark.django_db
def test_expect_is_required(world):
    ar, other, docs, keep, tx_doc = world
    with mock.patch("openstates.cli.text_extract.init_django"):
        result = CliRunner().invoke(delete_documents, ["ar", "--ids", str(docs[0].id)])
    assert result.exit_code != 0 and "--expect" in result.output
    assert docs[0].id in _all_ids()


@pytest.mark.django_db
def test_no_query_reads_the_document_tables_bill_column(world):
    """Production's document table has no `bill` column: every read names its fields and the delete never loads rows."""
    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    ar, other, docs, keep, tx_doc = world
    table = BillVersionDocument._meta.db_table
    with CaptureQueriesContext(connection) as queries:
        assert _run("ar", [d.id for d in docs], 3).exit_code == 0
        assert _run("ar", [d.id for d in docs], 3, "--commit").exit_code == 0
    sql = [q["sql"] for q in queries if table in q["sql"]]
    assert sql and not [s for s in sql if f'"{table}"."bill_id"' in s]


# ---- orphan mode: `--orphans --host H` (Michigan's 68 leftover empty error rows) ----------------------------------
HOST = "leg.ar.test"


def _orphan(bill, n, host=HOST, **extra):
    fields = dict(
        bill=bill,
        version_note="Introduced",
        version_date="",
        source_url=f"https://{host}/committee/{n}",
        media_type="text/html",
        raw_text="",
        is_error=True,
        sha256_hash="",
        archive_location="",
    )
    fields.update(extra)
    return BillVersionDocument.objects.create(**fields)


@pytest.fixture
def oworld(world):
    ar, other, docs, keep, tx_doc = world
    orphans = [_orphan(ar, i) for i in range(3)]
    # a live page on the same host, linked by an Arkansas version
    live = _paper(ar, "LIVE")
    BillVersionDocument.objects.filter(id=live.id).update(source_url=f"https://{HOST}/live")
    BillVersionLink.objects.filter(url="https://x.test/assembly/2027/2027R/Bills/LIVE.pdf").update(
        url=f"https://{HOST}/live"
    )
    return ar, other, orphans, keep, tx_doc


def _orun(ids, expect, *args, host=HOST, state="ar"):
    return _run(state, ids, expect, "--orphans", "--host", host, *args)


@pytest.mark.django_db
def test_orphan_dry_run_writes_nothing_and_names_the_host(oworld):
    ar, other, orphans, keep, tx_doc = oworld
    before = _snapshot()
    result = _orun([o.id for o in orphans], 3)
    assert result.exit_code == 0, result.output
    assert "ORPHAN MODE" in result.output and f"host {HOST} named by the operator" in result.output
    assert "this state links 1 addresses on it, other states: none" in result.output
    assert "dry run, nothing written; 3 documents would be deleted" in result.output
    assert _snapshot() == before


@pytest.mark.django_db
def test_orphan_commit_deletes_exactly_the_listed_orphans(oworld, tmp_path):
    ar, other, orphans, keep, tx_doc = oworld
    bills, versions, links = _snapshot()[1:]
    path = tmp_path / "rec.json"
    result = _orun([o.id for o in orphans[:2]], 2, "--commit", "--record", str(path))
    assert result.exit_code == 0, result.output
    assert "deleted 2" in result.output
    assert orphans[2].id in _all_ids() and keep.id in _all_ids() and tx_doc.id in _all_ids()
    assert not {orphans[0].id, orphans[1].id} & _all_ids()
    assert _snapshot()[1:] == (bills, versions, links)
    saved = json.loads(path.read_text())
    assert saved["orphans_host"] == HOST and [r["id"] for r in saved["rows"]] == [orphans[0].id, orphans[1].id]


def _aborts(ids, expect, needle, *args, **kw):
    before = _snapshot()
    result = _orun(ids, expect, "--commit", *args, **kw)
    assert result.exit_code != 0 and needle in result.output and "nothing written" in result.output, result.output
    assert _snapshot() == before
    # the dry run refuses the same way
    assert _orun(ids, expect, **kw).exit_code != 0
    assert _snapshot() == before


@pytest.mark.django_db
def test_orphan_aborts_on_a_non_error_row(oworld):
    ar, other, orphans, keep, tx_doc = oworld
    BillVersionDocument.objects.filter(id=orphans[1].id).update(is_error=False)
    _aborts([o.id for o in orphans], 3, f"not error rows: [{orphans[1].id}]")


@pytest.mark.django_db
def test_orphan_aborts_on_a_row_with_text(oworld):
    ar, other, orphans, keep, tx_doc = oworld
    BillVersionDocument.objects.filter(id=orphans[1].id).update(raw_text="x")
    _aborts([o.id for o in orphans], 3, f"hold text (an orphan is empty): [{orphans[1].id}]")


@pytest.mark.django_db
def test_orphan_aborts_on_a_wrong_host_including_lookalikes(oworld):
    ar, other, orphans, keep, tx_doc = oworld
    other_host = _orphan(ar, 9, host="other.test")
    _aborts([orphans[0].id, other_host.id], 2, f"host is not {HOST}: [{other_host.id}]")
    for bad in (f"sub.{HOST}", f"{HOST}.evil.test"):
        look = _orphan(ar, 10, host=bad)
        _aborts([look.id], 1, f"host is not {HOST}: [{look.id}]")
    # the host option itself must be a bare lower-case host name
    assert "not a bare lower-case host name" in _orun([orphans[0].id], 1, host="https://leg.ar.test/").output
    assert "not a bare lower-case host name" in _orun([orphans[0].id], 1, host="LEG.ar.test").output


@pytest.mark.django_db
def test_orphan_aborts_on_a_row_some_version_still_links_in_any_state(oworld):
    ar, other, orphans, keep, tx_doc = oworld
    ar.versions.create(note="Introduced", date="").links.create(url=orphans[0].source_url, media_type="text/html")
    _aborts([o.id for o in orphans], 3, f"still holds (not orphans): [{orphans[0].id}]")
    other.versions.create(note="Introduced", date="").links.create(url=orphans[1].source_url, media_type="text/html")
    _aborts([orphans[1].id], 1, f"still holds (not orphans): [{orphans[1].id}]")


@pytest.mark.django_db
def test_orphan_aborts_when_another_state_links_the_host(oworld):
    ar, other, orphans, keep, tx_doc = oworld
    other.versions.create(note="Introduced", date="").links.create(url=f"https://{HOST}/tx", media_type="text/html")
    _aborts([o.id for o in orphans], 3, f"another jurisdiction also links addresses on {HOST}: ['{TX}']")


@pytest.mark.django_db
def test_orphan_aborts_on_wrong_n_missing_id_and_references(oworld):
    ar, other, orphans, keep, tx_doc = oworld
    ids = [o.id for o in orphans]
    _aborts(ids, 2, "not the expected 2")
    _aborts(ids[:1] + [999999], 2, "ids not found: [999999]")
    BillVersionDocument.objects.filter(id=keep.id).update(diff_baseline_id=orphans[2].id)
    _aborts(ids, 3, f"diff_baseline_id row {keep.id} -> {orphans[2].id}")


@pytest.mark.django_db
def test_orphan_cap_is_100_and_the_default_cap_stays_50(oworld):
    ar, other, orphans, keep, tx_doc = oworld
    more = [_orphan(ar, 100 + i) for i in range(97)]  # 100 orphans in all
    ids = [o.id for o in orphans + more]
    assert len(ids) == 100
    before = _snapshot()
    assert "the most one call takes is 100" in _orun(ids + [ids[-1] + 1], 101, "--commit").output
    assert _snapshot() == before
    assert _orun(ids, 100, "--commit").exit_code == 0
    assert _snapshot()[0] == before[0] - set(ids)
    assert "the most one call takes is 50" in _run("ar", list(range(1, 52)), 51, "--commit").output


@pytest.mark.django_db
def test_orphans_and_host_go_together(oworld):
    ar, other, orphans, keep, tx_doc = oworld
    before = _snapshot()
    assert "go together" in _run("ar", [orphans[0].id], 1, "--orphans").output
    assert "go together" in _run("ar", [orphans[0].id], 1, "--host", HOST).output
    assert _snapshot() == before


@pytest.mark.django_db
def test_without_orphans_an_orphan_row_still_aborts_as_before(oworld):
    ar, other, orphans, keep, tx_doc = oworld
    before = _snapshot()
    result = _run("ar", [o.id for o in orphans], 3, "--commit")
    assert result.exit_code != 0 and "no version link (no jurisdiction)" in result.output
    assert _snapshot() == before


@pytest.mark.django_db
def test_orphan_other_state_on_a_lookalike_host_is_not_this_host(oworld):
    ar, other, orphans, keep, tx_doc = oworld
    other.versions.create(note="Introduced", date="").links.create(url=f"https://{HOST}.evil.test/x", media_type="x")
    assert _orun([o.id for o in orphans], 3).exit_code == 0
