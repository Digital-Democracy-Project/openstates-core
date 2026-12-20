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
