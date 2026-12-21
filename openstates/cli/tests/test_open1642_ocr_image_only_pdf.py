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


# ── OPEN-1783: `reextract --ocr-page-timeout`, `--ids`, and a printed reason for every document left as an error ─────


def _scan_row(bill, tmp_path, name, jid_rel="bills/raw/co/2026A/upper/SB12--x"):
    from openstates.cli.text_extract import S3_BILL_ARCHIVE_BUCKET

    rel_path = f"{jid_rel}/{name}.pdf"
    (tmp_path / rel_path).parent.mkdir(parents=True, exist_ok=True)
    (tmp_path / rel_path).write_bytes(SCAN)
    return BillVersionDocument.objects.create(
        bill=bill,
        version_note=name,
        version_date="2026-06-01",
        source_url=f"https://x.test/co/{name}.pdf",
        media_type="application/pdf",
        raw_text="",
        is_error=True,
        archive_location=f"s3://{S3_BILL_ARCHIVE_BUCKET}/{rel_path}",
    )


def _run_reextract(args, ocr_pdf_side_effect=None, ocr_return=FAKE_OCR):
    from click.testing import CliRunner

    from openstates.cli.text_extract import reextract

    kwargs = {"side_effect": ocr_pdf_side_effect} if ocr_pdf_side_effect else {"return_value": ocr_return}
    with mock.patch("openstates.cli.text_extract.init_django"), mock.patch(
        "openstates.cli.text_extract.abbr_to_jid", return_value=CO
    ), mock.patch("openstates.fulltext.ocr.ocr_pdf", **kwargs), mock.patch(
        "openstates.fulltext.ocr.ocr_version", return_value="tesseract 5.3.0 eng 300dpi psm6"
    ):
        return CliRunner().invoke(reextract, args)


def test_the_page_timeout_override_is_for_its_block_only():
    from openstates.fulltext import ocr

    assert ocr.page_timeout_seconds() == ocr.TESSERACT_TIMEOUT_SECONDS == 120
    with ocr.page_timeout_override(600):
        assert ocr.page_timeout_seconds() == 600
        with ocr.page_timeout_override(None):  # None changes nothing
            assert ocr.page_timeout_seconds() == 600
    assert ocr.page_timeout_seconds() == 120
    with pytest.raises(ValueError):
        with ocr.page_timeout_override(30):
            raise ValueError("boom")
    assert ocr.page_timeout_seconds() == 120  # restored after an exception too


def test_ocr_pdf_hands_the_page_limit_to_tesseract_and_names_the_page_on_a_timeout():
    import subprocess

    from openstates.fulltext import ocr

    limits = []

    def fake_run(args, **kwargs):
        if args[0] == "pdftoppm":
            out = args[-1]
            for n in (1, 2, 3):
                open(f"{out}-{n:02d}.png", "wb").close()
            return subprocess.CompletedProcess(args, 0, b"", b"")
        limits.append(kwargs["timeout"])
        if len(limits) == 2:
            raise subprocess.TimeoutExpired(args, kwargs["timeout"])
        return subprocess.CompletedProcess(args, 0, b"words", b"")

    with mock.patch.object(ocr, "_run", side_effect=fake_run), mock.patch.object(ocr, "pdf_page_count", return_value=3):
        with ocr.page_timeout_override(600), pytest.raises(subprocess.TimeoutExpired) as raised:
            ocr.ocr_pdf(b"%PDF")
        assert limits == [600, 600]
        assert str(raised.value) == "tesseract timed out after 600 seconds on page 2 of 3"
        limits.clear()
        with pytest.raises(subprocess.TimeoutExpired) as raised:
            ocr.ocr_pdf(b"%PDF")  # outside the block: the usual 120
    assert limits == [120, 120]
    assert str(raised.value) == "tesseract timed out after 120 seconds on page 2 of 3"


@pytest.mark.django_db
def test_reextract_passes_the_page_timeout_to_ocr_for_that_run_only(tmp_path, monkeypatch):
    from openstates.fulltext import ocr

    bill = _make_bill(jid=CO, jurisdiction_name="Colorado")
    monkeypatch.setattr("openstates.settings.ARCHIVE_ROOT_DIR", str(tmp_path))
    _scan_row(bill, tmp_path, "Signed_Act")
    seen = []

    def fake_ocr(data):
        seen.append(ocr.page_timeout_seconds())
        return FAKE_OCR

    done = _run_reextract(["co", "--ocr-page-timeout", "600"], ocr_pdf_side_effect=fake_ocr)
    assert done.exit_code == 0, done.output
    assert seen == [600]
    assert ocr.page_timeout_seconds() == 120  # restored after the run
    done = _run_reextract(["co"], ocr_pdf_side_effect=fake_ocr)  # no option: today's default
    assert seen == [600, 120]


@pytest.mark.parametrize("bad", ["0", "-5", "1801", "abc"])
def test_reextract_refuses_a_page_timeout_outside_the_bounds(bad):
    done = _run_reextract(["co", "--ocr-page-timeout", bad])
    assert done.exit_code != 0
    assert "--ocr-page-timeout" in done.output


@pytest.mark.django_db
def test_reextract_prints_id_address_and_reason_for_every_document_left_as_an_error(tmp_path, monkeypatch):
    import subprocess

    from openstates.fulltext.ocr import OcrPageTimeout

    bill = _make_bill(jid=CO, jurisdiction_name="Colorado")
    monkeypatch.setattr("openstates.settings.ARCHIVE_ROOT_DIR", str(tmp_path))
    slow = _scan_row(bill, tmp_path, "Slow")
    broken = _scan_row(bill, tmp_path, "Broken")
    fine = _scan_row(bill, tmp_path, "Fine")
    blank = _scan_row(bill, tmp_path, "Blank")
    gone = BillVersionDocument.objects.create(
        bill=bill, version_note="Gone", version_date="", source_url="https://x.test/co/gone.pdf",
        media_type="application/pdf", raw_text="", is_error=True, archive_location="",
    )

    # rows are read in id order: slow, broken, fine, blank
    outcomes = iter([
        OcrPageTimeout(["tesseract"], 120, 5, 58),
        ValueError("bad\npicture\r\n here"),
        FAKE_OCR,
        " \n",
    ])

    def ocr_in_order(data):
        o = next(outcomes)
        if isinstance(o, Exception):
            raise o
        return o

    done = _run_reextract(["co"], ocr_pdf_side_effect=ocr_in_order)
    assert done.exit_code == 0, done.output
    lines = done.output.splitlines()
    # the summary line is exactly as before
    assert lines[0] == "co: [DRY RUN] 5 errored docs checked | now_fixed=1 still_error=3 skipped=1"
    assert (
        f"  still_error id={slow.id} https://x.test/co/Slow.pdf : "
        "OcrPageTimeout: extraction raised: tesseract timed out after 120 seconds on page 5 of 58"
    ) in lines
    assert f"  still_error id={broken.id} https://x.test/co/Broken.pdf : ValueError: extraction raised: bad picture here" in lines
    assert f"  still_error id={blank.id} https://x.test/co/Blank.pdf : extraction returned no text" in lines
    assert f"  skipped id={gone.id} https://x.test/co/gone.pdf : no archive_location on row" in lines
    assert not any(f"id={fine.id}" in ln for ln in lines)  # a document that now reads has no line
    assert "  skipped (1x): no archive_location on row" in lines  # the grouped line is still there
    assert issubclass(OcrPageTimeout, subprocess.TimeoutExpired)


@pytest.mark.django_db
def test_reextract_ids_restricts_to_the_named_error_rows_and_writes_nothing_in_a_dry_run(tmp_path, monkeypatch):
    bill = _make_bill(jid=CO, jurisdiction_name="Colorado")
    monkeypatch.setattr("openstates.settings.ARCHIVE_ROOT_DIR", str(tmp_path))
    a = _scan_row(bill, tmp_path, "A")
    b = _scan_row(bill, tmp_path, "B")
    c = _scan_row(bill, tmp_path, "C")
    done = _run_reextract(["co", "--ids", f"{c.id},{a.id}"])
    assert done.exit_code == 0, done.output
    assert done.output.splitlines()[0] == "co: [DRY RUN] 2 errored docs checked | now_fixed=2 still_error=0 skipped=0"
    for doc in (a, b, c):
        doc.refresh_from_db()
        assert doc.is_error is True and doc.raw_text == ""  # a dry run writes nothing
    done = _run_reextract(["co", "--ids", f"{c.id},{a.id}", "--commit"])
    assert done.exit_code == 0, done.output
    for doc, expect_error in ((a, False), (b, True), (c, False)):
        doc.refresh_from_db()
        assert doc.is_error is expect_error  # B was not named: untouched


@pytest.mark.django_db
def test_reextract_ids_aborts_on_a_row_that_is_not_an_error_row_of_the_state(tmp_path, monkeypatch):
    bill = _make_bill(jid=CO, jurisdiction_name="Colorado")
    monkeypatch.setattr("openstates.settings.ARCHIVE_ROOT_DIR", str(tmp_path))
    err = _scan_row(bill, tmp_path, "Err")
    good = _scan_row(bill, tmp_path, "Good")
    good.is_error = False
    good.raw_text = "real text"
    good.save()
    for ids in (f"{err.id},{good.id}", f"{err.id},999999999"):
        done = _run_reextract(["co", "--commit", "--ids", ids])
        assert done.exit_code != 0
        assert "are not error rows of co" in done.output
        err.refresh_from_db()
        assert err.is_error is True  # nothing was read or written, not even the valid id
    for bad_ids, message in (
        ("1,x", "comma-separated integers"),
        (f"{err.id},{err.id}", "twice"),
        (",".join(str(i) for i in range(1, 22)), "the most one call takes is 20"),
    ):
        done = _run_reextract(["co", "--ids", bad_ids])
        assert done.exit_code != 0 and message in done.output
