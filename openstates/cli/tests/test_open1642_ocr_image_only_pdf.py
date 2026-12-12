"""OPEN-1642: a scanned (image-only) PDF is read with OCR in the text step, for a state that opts in, flagged as OCR,
and an OCR text takes and gives no comparison.

Real shape: Colorado's 273 "Signed Act" PDFs are copier scans (2,484 pages); every one has a text-layer "Final Act"
version of the same bill. The scan below is a real one (SB 26-012). OCR itself is tested in
fulltext/tests/test_ocr.py; here the OCR step is a stand-in (an OCR text that no reader could mistake for the
scan's own text), except in the one test that runs Tesseract end to end.
"""

import shutil
from pathlib import Path
from unittest import mock

import pytest

from openstates.cli.text_extract import (
    _extract_text,
    _feeds_baseline,
    _reextract_document,
    archive_bill_versions,
    recomputed_diffs_for_documents,
)
from openstates.cli.tests.test_recompute_same_media import FakeDoc
from openstates.cli.tests.test_text_extract import _make_bill
from openstates.data.models import BillVersionDocument
from openstates.fulltext import get_extract_func

DATA = Path(__file__).parents[2] / "fulltext" / "tests" / "testdata"
SCAN = (DATA / "co_signed_act_scan_sb26_012.pdf").read_bytes()
TEXT_PDF = (DATA / "ia_hf2329_introduced.pdf").read_bytes()
CO = "ocd-jurisdiction/country:us/state:co/government"
AZ = "ocd-jurisdiction/country:us/state:az/government"
FAKE_OCR = "SENATE BILL 26-012 read by the stand-in OCR.\nSECTION 1. A law.\n"

needs_tesseract = pytest.mark.skipif(
    not (shutil.which("tesseract") and shutil.which("pdftoppm")),
    reason="tesseract and poppler's pdftoppm are not installed",
)


def _metadata(jid):
    return {"url": "https://x.test/a.pdf", "media_type": "application/pdf", "title": "t", "jurisdiction_id": jid}


def _read(jid, data):
    metadata = _metadata(jid)
    return _extract_text(get_extract_func(metadata), data, metadata)


def test_a_colorado_scan_is_read_by_ocr_and_marked():
    with mock.patch("openstates.fulltext.ocr.ocr_pdf", return_value=FAKE_OCR) as ocr_pdf, mock.patch(
        "openstates.fulltext.ocr.ocr_version", return_value="tesseract 5.3.0 eng 300dpi psm6"
    ):
        text, version = _read(CO, SCAN)
    ocr_pdf.assert_called_once()
    assert text == FAKE_OCR
    assert version == "tesseract 5.3.0 eng 300dpi psm6"


def test_a_colorado_pdf_with_a_text_layer_is_never_ocred():
    with mock.patch("openstates.fulltext.ocr.ocr_pdf") as ocr_pdf:
        text, version = _read(CO, TEXT_PDF)
    ocr_pdf.assert_not_called()
    assert version is None
    assert text.strip()


def test_a_state_that_has_not_opted_in_is_never_ocred():
    """Arizona's reader returns nothing for a PDF by design; OCR must not run on it."""
    with mock.patch("openstates.fulltext.ocr.ocr_pdf", return_value=FAKE_OCR) as ocr_pdf:
        text, version = _read(AZ, SCAN)
    ocr_pdf.assert_not_called()
    assert version is None
    assert not text.strip()


def test_a_blank_ocr_answer_leaves_the_failed_extraction_as_it_was():
    with mock.patch("openstates.fulltext.ocr.ocr_pdf", return_value=" \n\x0c\n"):
        text, version = _read(CO, SCAN)
    assert version is None
    assert not text.strip()


def test_only_a_pdf_is_ocred():
    with mock.patch("openstates.fulltext.ocr.ocr_pdf") as ocr_pdf:
        text, version = _extract_text(lambda d, m: "", b"<html></html>", _metadata(CO))
    ocr_pdf.assert_not_called()
    assert (text, version) == ("", None)


@needs_tesseract
def test_end_to_end_with_real_tesseract():
    text, version = _read(CO, SCAN)
    assert "Be it enacted by the General Assembly of the State of Colorado" in text
    assert version.startswith("tesseract ") and version.endswith("eng 300dpi psm6")


# ── an OCR text takes and gives no comparison ────────────────────────────────────────────────────────────────────────


def test_an_ocr_document_is_not_a_baseline():
    doc = FakeDoc("Signed Act", "application/pdf", "Real words of a law.\n")
    assert _feeds_baseline(doc, "Colorado") is True
    doc.ocr_applied = True
    assert _feeds_baseline(doc, "Colorado") is False


def test_recompute_gives_an_ocr_document_no_diff_and_skips_it_as_baseline():
    first = FakeDoc("Introduced", "application/pdf", "Section 1. A court may consider the award.\n")
    scanned = FakeDoc("Engrossed", "application/pdf", "Sectlon 1. A court may conslder the aw ard.\n", diff="old diff")
    scanned.ocr_applied = True
    third = FakeDoc("Reengrossed", "application/pdf", "Section 1. A court shall consider the award.\n")
    result = recomputed_diffs_for_documents(
        [first, scanned, third], jurisdiction_name="Colorado", is_bill=True, bill_identifier="HB 1"
    )
    changed = {doc.version_note: diff for doc, diff in result["changed"]}
    assert changed["Engrossed"] is None  # the stored comparison of the OCR text is cleared
    # the third version compares with the first (the last real text), not with the scan's noise
    assert "-Section 1. A court may consider the award." in changed["Reengrossed"]
    assert "Sectlon" not in changed["Reengrossed"]


# ── the archiver and `reextract` store the flag ──────────────────────────────────────────────────────────────────────


FINAL_URL = "https://x.test/co/final.pdf"
SIGNED_URL = "https://x.test/co/signed.pdf"


def _colorado_bill_with_final_and_signed_act():
    bill = _make_bill(jid=CO, jurisdiction_name="Colorado")
    bill.classification = ["bill"]
    bill.save()
    for note, url in (("Final Act", FINAL_URL), ("Signed Act", SIGNED_URL)):
        bill.versions.create(note=note, date="").links.create(url=url, media_type="application/pdf")
    return bill


@pytest.mark.django_db
def test_the_archiver_stores_the_scan_as_ocr_text_with_no_comparison(tmp_path):
    bill = _colorado_bill_with_final_and_signed_act()
    pdfs = {FINAL_URL: TEXT_PDF, SIGNED_URL: SCAN}
    with mock.patch("openstates.cli.text_extract._fetch_bytes", side_effect=lambda url: pdfs[url]), mock.patch(
        "openstates.cli.text_extract._upload_and_verify", return_value=None
    ), mock.patch("openstates.cli.text_extract._block_page_reason", return_value=None), mock.patch(
        "openstates.cli.text_extract._archive_path", side_effect=lambda b, n, d, u, e: str(tmp_path / f"{abs(hash(u))}.{e}")
    ), mock.patch("openstates.fulltext.ocr.ocr_pdf", return_value=FAKE_OCR), mock.patch(
        "openstates.fulltext.ocr.ocr_version", return_value="tesseract 5.3.0 eng 300dpi psm6"
    ):
        archive_bill_versions(bill)
    docs = {d.version_note: d for d in BillVersionDocument.objects.filter(bill=bill)}

    signed = docs["Signed Act"]
    assert signed.raw_text == FAKE_OCR
    assert signed.is_error is False
    assert signed.ocr_applied is True
    assert signed.ocr_version == "tesseract 5.3.0 eng 300dpi psm6"
    assert signed.diff_from_previous_version is None  # scanning noise would show as changes
    assert signed.diff_baseline_id is None

    final = docs["Final Act"]
    assert final.ocr_applied is False
    assert final.ocr_version is None
    assert final.is_error is False


@pytest.mark.django_db
def test_reextract_commit_turns_an_empty_scan_row_into_a_flagged_ocr_row(tmp_path, monkeypatch):
    from click.testing import CliRunner

    from openstates.cli.text_extract import S3_BILL_ARCHIVE_BUCKET, reextract

    bill = _make_bill(jid=CO, jurisdiction_name="Colorado")
    monkeypatch.setattr("openstates.settings.ARCHIVE_ROOT_DIR", str(tmp_path))
    rel_path = "bills/raw/co/2026A/upper/SB12--x/Signed_Act.pdf"
    (tmp_path / rel_path).parent.mkdir(parents=True)
    (tmp_path / rel_path).write_bytes(SCAN)
    doc = BillVersionDocument.objects.create(
        bill=bill,
        version_note="Signed Act",
        version_date="2026-06-01",
        source_url="https://x.test/co/signed.pdf",
        media_type="application/pdf",
        raw_text="x" * 3,  # the 3 stray characters the real row holds
        is_error=True,
        archive_location=f"s3://{S3_BILL_ARCHIVE_BUCKET}/{rel_path}",
    )
    with mock.patch("openstates.cli.text_extract.init_django"), mock.patch(
        "openstates.cli.text_extract.abbr_to_jid", return_value=CO
    ), mock.patch("openstates.fulltext.ocr.ocr_pdf", return_value=FAKE_OCR), mock.patch(
        "openstates.fulltext.ocr.ocr_version", return_value="tesseract 5.3.0 eng 300dpi psm6"
    ):
        dry = CliRunner().invoke(reextract, ["co"])
        assert dry.exit_code == 0, dry.output
        doc.refresh_from_db()
        assert doc.is_error is True and doc.ocr_applied is False  # a dry run writes nothing
        done = CliRunner().invoke(reextract, ["co", "--commit"])
    assert done.exit_code == 0, done.output
    doc.refresh_from_db()
    assert (doc.raw_text, doc.is_error, doc.ocr_applied) == (FAKE_OCR, False, True)
    assert doc.ocr_version == "tesseract 5.3.0 eng 300dpi psm6"


@pytest.mark.django_db
def test_reextract_of_a_state_without_the_flag_leaves_ocr_unset(tmp_path, monkeypatch):
    bill = _make_bill(jid="ocd-jurisdiction/country:us/state:mi/government", jurisdiction_name="Michigan")
    monkeypatch.setattr("openstates.settings.ARCHIVE_ROOT_DIR", str(tmp_path))
    from openstates.cli.text_extract import S3_BILL_ARCHIVE_BUCKET

    rel_path = "bills/raw/mi/2026/lower/HB1--x/a.html"
    (tmp_path / rel_path).parent.mkdir(parents=True)
    (tmp_path / rel_path).write_bytes(b'<html><body><div class="WordSection1">Text.</div></body></html>')
    doc = BillVersionDocument.objects.create(
        bill=bill, version_note="Introduced", version_date="", source_url="https://x.test/a.html",
        media_type="text/html", raw_text="", is_error=True,
        archive_location=f"s3://{S3_BILL_ARCHIVE_BUCKET}/{rel_path}",
    )
    result = _reextract_document(doc)
    assert result["new_is_error"] is False
    assert result["new_ocr_version"] is None


def test_an_ocr_failure_is_a_failed_extraction_not_the_readers_few_characters():
    """After a failed OCR the caller must not see the reader's stray characters as the document's text: the
    exception reaches `_reextract_document`, which reports a failed extraction (refresh-extraction then refuses to
    overwrite a stored OCR text with it)."""
    with mock.patch("openstates.fulltext.ocr.ocr_pdf", side_effect=RuntimeError("tesseract failed")):
        with pytest.raises(RuntimeError):
            _read(CO, SCAN)


@pytest.mark.django_db
def test_refresh_never_replaces_stored_ocr_text_after_an_ocr_failure(tmp_path, monkeypatch):
    from click.testing import CliRunner

    from openstates.cli.text_extract import S3_BILL_ARCHIVE_BUCKET, refresh_extraction

    bill = _make_bill(jid=CO, jurisdiction_name="Colorado")
    monkeypatch.setattr("openstates.settings.ARCHIVE_ROOT_DIR", str(tmp_path))
    rel_path = "bills/raw/co/2026A/upper/SB12--x/Signed_Act.pdf"
    (tmp_path / rel_path).parent.mkdir(parents=True)
    (tmp_path / rel_path).write_bytes(SCAN)
    doc = BillVersionDocument.objects.create(
        bill=bill, version_note="Signed Act", version_date="2026-06-01", source_url="https://x.test/co/s.pdf",
        media_type="application/pdf", raw_text=FAKE_OCR, is_error=False, ocr_applied=True,
        ocr_version="tesseract 5.3.0 eng 300dpi psm6",
        archive_location=f"s3://{S3_BILL_ARCHIVE_BUCKET}/{rel_path}",
    )
    with mock.patch("openstates.cli.text_extract.init_django"), mock.patch(
        "openstates.cli.text_extract.abbr_to_jid", return_value=CO
    ), mock.patch("openstates.fulltext.ocr.ocr_pdf", side_effect=RuntimeError("tesseract failed")):
        result = CliRunner().invoke(refresh_extraction, ["co", "--commit"])
    assert result.exit_code == 0, result.output
    doc.refresh_from_db()
    assert (doc.raw_text, doc.is_error, doc.ocr_applied) == (FAKE_OCR, False, True)
