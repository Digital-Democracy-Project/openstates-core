"""OPEN-1534: the archive retires a saved document its new row supersedes, and `recompute-diff-order` keeps a document
under a note or date that is no longer a version of the bill out of the lineage, for every state.

Vermont, Mac replica 2026-12-10: OPEN-1493 stripped the hidden "Opens in a new window" from every version note, the
archive saved each of the 4,094 addresses a second time under the clean note, and the old row stayed (same media
type, date, sha256 and text in all 4,094 pairs). Mississippi's 4,014 leftover rows have a different text hash from
the current copy, so they are the last copy of their text and stay.
"""
import hashlib
from unittest import mock

from django.utils import timezone

import pytest  # type: ignore

from openstates.cli.text_extract import (
    archive_bill_versions,
    recompute_bill_diff_order,
)
from openstates.cli.tests.test_text_extract import _make_bill
from openstates.data.models import BillVersionDocument

VT = "ocd-jurisdiction/country:us/state:vt/government"
URL = "https://legislature.example.test/bills/H0001/As-Introduced.pdf"
OLD_NOTE = "As Introduced Opens in a new window"
NEW_NOTE = "As Introduced"
TEXT = "Sec. 1. A bill about roads.\nSec. 2. It takes effect on passage.\n"
CHANGED_TEXT = TEXT + "Sec. 3. A new section.\n"


def _sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _vt_bill():
    return _make_bill(jid=VT, jurisdiction_name="Vermont")


def _stored(bill, note, text, url=URL, date="2026-01-10", **extra):
    return BillVersionDocument.objects.create(
        bill=bill,
        version_note=note,
        version_date=date,
        source_url=url,
        media_type="application/pdf",
        raw_text=text,
        is_error=False,
        sha256_hash=_sha(text),
        archive_location="s3://archive/test",  # an archived row is not retried by the archive
        archived_at=timezone.now(),
        **extra,
    )


def _archive(bill, texts):
    """Run the archive over the bill's versions, each link answering `texts[url]`."""
    with mock.patch(
        "openstates.cli.text_extract._fetch_bytes",
        side_effect=lambda url: texts[url].encode("utf-8"),
    ), mock.patch(
        "openstates.cli.text_extract.get_extract_func",
        side_effect=lambda metadata: (lambda data, meta: data.decode("utf-8")),
    ), mock.patch(
        "openstates.cli.text_extract._upload_and_verify", return_value="s3://archive/test"
    ), mock.patch(
        "openstates.cli.text_extract._block_page_reason", return_value=None
    ), mock.patch(
        "os.makedirs"
    ), mock.patch(
        "builtins.open", mock.mock_open()
    ):
        archive_bill_versions(bill)


def _notes(bill):
    return sorted(
        BillVersionDocument.objects.filter(bill=bill).values_list("version_note", flat=True)
    )


@pytest.mark.django_db
class TestTheArchiveRetiresTheDocumentItSupersedes:
    def _renamed_bill(self):
        """The version is now named NEW_NOTE; the document saved under OLD_NOTE is the leftover."""
        bill = _vt_bill()
        bill.versions.create(note=NEW_NOTE, date="2026-01-10").links.create(
            url=URL, media_type="application/pdf"
        )
        return bill

    def test_renamed_note_leaves_one_row_not_two(self):
        bill = self._renamed_bill()
        _stored(bill, OLD_NOTE, TEXT)
        _archive(bill, {URL: TEXT})
        assert _notes(bill) == [NEW_NOTE]

    def test_a_comparison_taken_against_the_removed_row_is_cleared(self):
        bill = self._renamed_bill()
        stale = _stored(bill, OLD_NOTE, TEXT)
        other = _stored(
            bill,
            "As Passed",
            CHANGED_TEXT,
            url="https://legislature.example.test/bills/H0001/Passed.pdf",
            diff_baseline_id=stale.id,
        )
        bill.versions.create(note="As Passed", date="2026-01-10").links.create(
            url=other.source_url, media_type="application/pdf"
        )
        _archive(bill, {URL: TEXT, other.source_url: CHANGED_TEXT})
        other.refresh_from_db()
        assert other.diff_baseline_id is None
        assert not BillVersionDocument.objects.filter(pk=stale.id).exists()

    def test_a_different_text_hash_keeps_the_old_row_the_last_copy_of_its_text(self):
        """Mississippi's shape: the stale row's text is not the current copy's, so nothing is removed."""
        bill = self._renamed_bill()
        _stored(bill, OLD_NOTE, CHANGED_TEXT)  # the page's text has changed since
        _archive(bill, {URL: TEXT})
        assert _notes(bill) == sorted([OLD_NOTE, NEW_NOTE])

    def test_the_same_text_at_another_address_keeps_the_old_row(self):
        bill = self._renamed_bill()
        _stored(bill, OLD_NOTE, TEXT, url="https://legislature.example.test/elsewhere.pdf")
        _archive(bill, {URL: TEXT})
        assert _notes(bill) == sorted([OLD_NOTE, NEW_NOTE])

    def test_a_row_under_a_current_version_is_never_removed(self):
        """Two current versions share one file: neither row is stale."""
        bill = self._renamed_bill()
        bill.versions.create(note="Reprint", date="2026-01-10").links.create(
            url=URL, media_type="application/pdf"
        )
        _archive(bill, {URL: TEXT})
        assert _notes(bill) == [NEW_NOTE, "Reprint"]

    def test_nothing_stale_changes_nothing_and_a_second_run_is_a_no_op(self):
        bill = self._renamed_bill()
        _archive(bill, {URL: TEXT})
        before = list(BillVersionDocument.objects.filter(bill=bill).values_list("id", flat=True))
        _archive(bill, {URL: TEXT})
        assert _notes(bill) == [NEW_NOTE]
        assert list(
            BillVersionDocument.objects.filter(bill=bill).values_list("id", flat=True)
        ) == before

    def test_the_removal_is_in_the_same_transaction_as_the_new_row(self):
        """If the delete fails, the new row is not kept either (nothing half-done)."""
        bill = self._renamed_bill()
        _stored(bill, OLD_NOTE, TEXT)
        with mock.patch(
            "openstates.cli.text_extract._remove_superseded_documents",
            side_effect=RuntimeError("boom"),
        ), pytest.raises(RuntimeError):
            _archive(bill, {URL: TEXT})
        assert _notes(bill) == [OLD_NOTE]


@pytest.mark.django_db
def test_recompute_leaves_a_stale_key_document_out_of_the_lineage_for_every_state():
    """Vermont is not a date-ordered state. Its leftover row sits where Introduced belongs; before OPEN-1534 the
    recompute took the passed text's comparison against it instead of the real Introduced row."""
    bill = _vt_bill()
    bill.identifier = "H 1"
    bill.save()
    bill.versions.create(note="As Introduced", date="2026-01-10")
    bill.versions.create(note="As Passed by the House", date="2026-02-10")
    real = _stored(bill, "As Introduced", TEXT, url="https://x.test/a.pdf")
    _stored(
        bill,
        "As Introduced Opens in a new window",
        "Sec. 1. A DIFFERENT old text.\n",
        url="https://x.test/old.pdf",
        date="2026-01-10",
    )
    passed = _stored(
        bill, "As Passed by the House", CHANGED_TEXT, url="https://x.test/b.pdf", date="2026-02-10"
    )
    result = recompute_bill_diff_order(bill)
    diffs = {d.id: diff for d, diff in result["changed"]}
    assert "+Sec. 3. A new section." in diffs[passed.id]
    assert "DIFFERENT" not in diffs[passed.id]
    baselines = {d.id: b.id if b else None for d, b in result["baselines"]}
    assert baselines[passed.id] == real.id
