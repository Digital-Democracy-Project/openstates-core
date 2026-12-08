"""OPEN-1423: load the bill-text documents a probe saved into the DEV database, with no S3 and no network.

`verify-jurisdiction <st> --fargate --save-documents N` saves HTML/PDF/DOCX bill documents into the sample under
`_probe/<st>/docs/doc_<bill>__v<n>__<kind>.<ext>`; `verify-jurisdiction <st> --from-dir DIR --import` loads the bills
into `openstates_dev`. Nothing loaded the documents. `os-text-extract archive` cannot be used for it: it fetches live and
uploads to the production bucket by default.

This reuses `archive_bill_versions` itself (same extractors, same per-state cleaners, same `is_bill_version`, same
`diff_from_previous_version` and `diff_baseline_id`) with three things replaced for the duration of the call: the fetch
answers from the saved files (looked up by the link's address), the upload does nothing, and the archive copy goes to a
throwaway folder. A link with no saved file is counted and left alone; nothing is ever fetched.
"""

import contextlib
import json
import os
import re
import tempfile
import typing
from pathlib import Path
from unittest import mock
from urllib.parse import urlparse

import click

DEV_DATABASE = "openstates_dev"
DOCS_DIRNAME = "docs"

# Mirrors verify-jurisdiction's DOCUMENT_KINDS (the names the probe gave the files).
DOCUMENT_KINDS = {
    "text/html": ("html", "html"),
    "application/pdf": ("pdf", "pdf"),
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": (
        "docx",
        "docx",
    ),
}


class UnsavedDocument(Exception):
    """The probe saved no file for this link; the loader never goes to the network for it."""


def database_name(url: typing.Optional[str]) -> typing.Optional[str]:
    if not url:
        return None
    return urlparse(url).path.lstrip("/") or None


def require_dev_database(url: typing.Optional[str]) -> None:
    """Refuse (before Django is even started) unless DATABASE_URL names exactly openstates_dev."""
    name = database_name(url)
    if name != DEV_DATABASE:
        raise click.ClickException(
            f"refusing to run: DATABASE_URL must name the database {DEV_DATABASE!r}, "
            f"found {name!r}. This loader is dev-only."
        )


def saved_documents(from_dir: typing.Union[str, Path], state: str) -> dict[str, Path]:
    """{link address: saved file} for every document in `<from_dir>/_probe/<state>/docs`.

    The probe names a file after the bill's identifier, the version's position and the media kind, so the address comes
    from the probe's own bill JSON: the first link of that kind in that version (the probe saved no second one)."""
    probe = Path(from_dir) / "_probe" / state
    docs = probe / DOCS_DIRNAME
    if not docs.is_dir():
        raise click.ClickException(f"{docs} does not exist: un-tar sample.tar.gz inside {from_dir} first")
    found: dict[str, Path] = {}
    claimed: set[Path] = set()
    for bill_file in sorted(probe.glob("bill_*.json")):
        try:
            bill = json.loads(bill_file.read_text())
        except (OSError, ValueError):
            continue
        slug = re.sub(r"[^A-Za-z0-9]+", "-", str(bill.get("identifier") or bill_file.name)).strip("-")
        for number, version in enumerate(bill.get("versions") or [], start=1):
            done: set[str] = set()
            for link in version.get("links") or []:
                kind = DOCUMENT_KINDS.get(link.get("media_type"))
                url = link.get("url")
                if not kind or not url or kind[0] in done:
                    continue
                done.add(kind[0])
                base = f"doc_{slug or 'bill'}__v{number}__{kind[0]}"
                path = docs / f"{base}.{kind[1]}"
                while path.exists() and path in claimed:  # the probe's own collision suffix
                    path = docs / f"{path.stem}_x.{kind[1]}"
                if path.exists():
                    claimed.add(path)
                    found.setdefault(url, path)
    return found


@contextlib.contextmanager
def local_only(files: dict[str, Path]) -> typing.Iterator[dict[str, int]]:
    """For the duration: `_fetch_bytes` answers from `files`, uploads and the S3 client are refused, the archive
    copy lands in a throwaway folder. Yields a counter of addresses asked for that had no saved file."""
    from openstates.cli import text_extract as te

    missing = {"unsaved": 0}

    def fetch(url: str) -> bytes:
        path = files.get(url)
        if path is None:
            missing["unsaved"] += 1
            raise UnsavedDocument(url)
        return path.read_bytes()

    def no_s3(*args: typing.Any, **kwargs: typing.Any) -> typing.Any:
        raise RuntimeError("OPEN-1423: the dev loader never talks to S3")

    with tempfile.TemporaryDirectory(prefix="open1423-") as scratch:
        with mock.patch.object(te, "_fetch_bytes", fetch), mock.patch.object(
            te, "_upload_and_verify", lambda *a, **k: None
        ), mock.patch.object(te, "_get_s3_client", no_s3), mock.patch.object(
            te, "_upload_and_verify_direct", no_s3
        ), mock.patch.object(
            te, "_upload_and_verify_via_wrapper", no_s3
        ), mock.patch.object(
            te, "_note_fetch_failure", lambda *a, **k: None
        ), mock.patch.object(
            te,
            "_archive_path",
            lambda bill, note, date, url, ext: os.path.join(
                scratch, f"{bill.id}-{abs(hash(url))}.{ext}"
            ),
        ), mock.patch.object(
            te, "_s3_object_key", lambda path: "local-only"
        ):
            yield missing


def load_local_documents(
    state: str,
    from_dir: typing.Union[str, Path],
    session: typing.Optional[str] = None,
    expected_database: str = DEV_DATABASE,
) -> dict[str, int]:
    """Archive, from saved files only, the bills of `state` that have a saved document. Returns the summed counters
    plus `bills` and `unsaved`. Refuses unless the connected database is `expected_database`."""
    from django.db import connection
    from openstates.cli import text_extract as te
    from openstates.data.models import Bill
    from openstates.utils import abbr_to_jid

    actual = connection.settings_dict["NAME"]
    if actual != expected_database:
        raise click.ClickException(f"refusing to run: connected to {actual!r}, not {expected_database!r}")

    files = saved_documents(from_dir, state)
    bills = Bill.objects.filter(
        legislative_session__jurisdiction_id=abbr_to_jid(state),
        versions__links__url__in=list(files),
    ).distinct()
    if session:
        bills = bills.filter(legislative_session__identifier=session)
    bills = bills.prefetch_related("versions__links")

    totals: dict[str, int] = {}
    count = 0
    with local_only(files) as missing:
        for bill in bills:
            count += 1
            for key, value in te.archive_bill_versions(bill).items():
                totals[key] = totals.get(key, 0) + value
    totals["bills"] = count
    totals["saved_files"] = len(files)
    totals["unsaved"] = missing["unsaved"]
    return totals
