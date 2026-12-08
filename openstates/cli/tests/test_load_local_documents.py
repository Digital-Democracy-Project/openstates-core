"""OPEN-1423: the dev-only loader puts a probe's saved bill documents into the database from the files alone.

Synthetic fixture (no real state data): one bill, three versions, a saved file for two of them.
"""

import difflib
import hashlib
import json
from pathlib import Path
from unittest import mock

import click
import pytest
from click.testing import CliRunner
from django.db import connection

from openstates.cli import text_extract as te
from openstates.cli.load_local_documents import (
    load_local_documents,
    local_only,
    require_dev_database,
    saved_documents,
)
from openstates.cli.tests.test_text_extract import _make_bill
from openstates.data.models import BillVersionDocument

URL1 = "https://x.test/v1.pdf"
URL2 = "https://x.test/v2.pdf"
URL3 = "https://x.test/v3.pdf"  # a version whose document the probe did not save
TEXT1 = "SECTION 1\nA court may consider the tax consequences.\nSECTION 2\nEffective July 1."
TEXT2 = "SECTION 1\nA court shall consider the tax consequences.\nSECTION 2\nEffective July 1."


def _probe(tmp_path: Path) -> Path:
    probe = tmp_path / "_probe" / "ak"
    (probe / "docs").mkdir(parents=True)
    versions = [
        {"note": "Introduced", "date": "2026-01-01", "links": [{"url": URL1, "media_type": "application/pdf"}]},
        {"note": "Enrolled", "date": "2026-03-01", "links": [{"url": URL2, "media_type": "application/pdf"}]},
        {"note": "Chaptered", "date": "2026-04-01", "links": [{"url": URL3, "media_type": "application/pdf"}]},
    ]
    (probe / "bill_a.json").write_text(json.dumps({"identifier": "HB 1", "versions": versions}))
    (probe / "docs" / "doc_HB-1__v1__pdf.pdf").write_bytes(TEXT1.encode())
    (probe / "docs" / "doc_HB-1__v2__pdf.pdf").write_bytes(TEXT2.encode())
    return tmp_path


def _bill():
    bill = _make_bill()
    for note, date, url in (("Introduced", "2026-01-01", URL1), ("Enrolled", "2026-03-01", URL2), ("Chaptered", "2026-04-01", URL3)):
        bill.versions.create(note=note, date=date).links.create(url=url, media_type="application/pdf")
    return bill


def _run(tmp_path):
    with mock.patch.object(te, "get_extract_func", lambda meta: (lambda data, m: data.decode())), mock.patch.object(
        te, "_block_page_reason", return_value=None
    ):
        return load_local_documents("ak", _probe(tmp_path) if not (tmp_path / "_probe").exists() else tmp_path, expected_database=connection.settings_dict["NAME"])


def test_saved_documents_maps_probe_file_names_to_link_addresses(tmp_path):
    found = saved_documents(_probe(tmp_path), "ak")
    assert {u: p.name for u, p in found.items()} == {URL1: "doc_HB-1__v1__pdf.pdf", URL2: "doc_HB-1__v2__pdf.pdf"}


@pytest.mark.django_db
def test_writes_rows_with_text_hash_flag_and_comparison(tmp_path):
    bill = _bill()
    totals = _run(tmp_path)
    docs = {d.version_note: d for d in BillVersionDocument.objects.filter(bill=bill)}
    assert set(docs) == {"Introduced", "Enrolled"}
    assert docs["Introduced"].raw_text == TEXT1
    assert docs["Introduced"].sha256_hash == hashlib.sha256(TEXT1.encode()).hexdigest()
    assert docs["Introduced"].diff_from_previous_version is None
    expected = "\n".join(difflib.unified_diff(TEXT1.splitlines(), TEXT2.splitlines(), lineterm=""))
    assert docs["Enrolled"].diff_from_previous_version == expected
    assert docs["Enrolled"].diff_baseline_id == docs["Introduced"].id
    assert docs["Enrolled"].is_bill_version is True
    assert docs["Enrolled"].archive_location is None  # nothing was uploaded
    assert totals["archived"] == 2 and totals["bills"] == 1


@pytest.mark.django_db
def test_a_link_with_no_saved_file_is_counted_never_fetched(tmp_path):
    bill = _bill()
    with mock.patch("requests.sessions.Session.request", side_effect=AssertionError("network")), mock.patch(
        "scrapelib.Scraper.request", side_effect=AssertionError("network")
    ):
        totals = _run(tmp_path)
    assert totals["unsaved"] == 1 and totals["fetch_errors"] == 1
    assert not BillVersionDocument.objects.filter(bill=bill, version_note="Chaptered").exists()


@pytest.mark.django_db
def test_second_run_changes_nothing(tmp_path):
    bill = _bill()
    _run(tmp_path)
    first = sorted(BillVersionDocument.objects.filter(bill=bill).values_list("version_note", "raw_text", "diff_from_previous_version"))
    _run(tmp_path)
    again = sorted(BillVersionDocument.objects.filter(bill=bill).values_list("version_note", "raw_text", "diff_from_previous_version"))
    assert first == again and len(again) == 2


def test_s3_is_refused_inside_the_loader(tmp_path):
    with local_only({}):
        with pytest.raises(RuntimeError, match="never talks to S3"):
            te._get_s3_client()
        with pytest.raises(RuntimeError):
            te._upload_and_verify_direct("p", "k", "m")
        assert te._upload_and_verify("p", "k", "m") is None


def test_refuses_any_database_but_openstates_dev(tmp_path):
    for url in (None, "", "postgresql://u:p@h:5433/openstates_rds_repl_20260911", "postgresql://u:p@h/openstates", "postgresql://u:p@h/openstates_dev2"):
        with pytest.raises(click.ClickException, match="dev-only"):
            require_dev_database(url)
    require_dev_database("postgresql://u:p@localhost:5433/openstates_dev")


@pytest.mark.django_db
def test_refuses_when_the_connected_database_is_not_dev(tmp_path):
    _bill()
    with pytest.raises(click.ClickException, match="refusing"):
        load_local_documents("ak", _probe(tmp_path))  # default expected database is openstates_dev
    assert BillVersionDocument.objects.count() == 0


def test_command_refuses_before_django_starts(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@h:5433/openstates_rds_repl_20260911")
    with mock.patch.object(te, "init_django", side_effect=AssertionError("started")):
        result = CliRunner().invoke(te.main, ["load-local-documents", "ak", str(tmp_path)])
    assert result.exit_code != 0 and "dev-only" in result.output


def test_only_the_first_link_of_a_kind_in_a_version_is_matched(tmp_path):
    probe = tmp_path / "_probe" / "ak"
    (probe / "docs").mkdir(parents=True)
    links = [{"url": URL1, "media_type": "application/pdf"}, {"url": URL2, "media_type": "application/pdf"}]
    (probe / "bill_a.json").write_text(json.dumps({"identifier": "HB 1", "versions": [{"note": "Introduced", "links": links}]}))
    (probe / "docs" / "doc_HB-1__v1__pdf.pdf").write_bytes(b"x")
    assert list(saved_documents(tmp_path, "ak")) == [URL1]
