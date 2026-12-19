"""OPEN-1600: D.C. used `textract_extractor(extension="pdf", method="tesseract")`, the only OCR reader in core. The scrapers
image has poppler but no tesseract, so all 4,128 archived D.C. documents came back with empty text and the error flag
("The filename extension .pdf is not yet supported by textract"). D.C.'s PDFs are real text-layer PDFs (19 of 20
measured were pure text, 1 mixed, and over the whole 4,128 archive only B26-0661's Signed Act is a pure scan), so D.C. now
reads them with `extract_sometimes_numbered_pdf` (poppler's pdftotext, the reader Colorado and Kansas use).

Fixtures are small real files from the D.C. Council's LIMS downloads (the bytes the archive holds):

* `dc_cer26_0021_introduction.pdf`, `dc_b26_0220_engrossment.pdf`: line-numbered papers (margin numbers 1..N).
* `dc_pr26_0081_enrollment.pdf`, `dc_b26_0333_signed_act.pdf`: unnumbered Enrolled Original papers.
* `dc_b26_0720_mixed_p1_p250.pdf`: pages 1 and 250 of B26-0720's 451-page Introduction (a text letter, then a scanned
  attachment page that holds 7 characters of text).
* `dc_b26_0661_signed_act_scan_p5.pdf`: page 5 of B26-0661's Signed Act, a scanned image with no text layer at all.

The two whole files are too big for the repo (B26-0720 44 MB, B26-0661 Signed Act 8.9 MB): their tests read the archive's disk
copy and skip when it is not there.
"""

import re
from pathlib import Path

import pytest

from openstates.cli.text_extract import _has_text
from openstates.ddp_states import dc
from openstates.fulltext import CONVERSION_FUNCTIONS
from openstates.fulltext.common import extract_sometimes_numbered_pdf

TESTDATA = Path(__file__).parent / "testdata"
READ = CONVERSION_FUNCTIONS["dc"]["application/pdf"]
META = {"jurisdiction_id": "ocd-jurisdiction/country:us/district:dc/government"}
ARCHIVE = Path("/Volumes/DDP-HOT/bills/raw/dc/26/legislature")


def _read(name: str) -> str:
    return READ((TESTDATA / name).read_bytes(), META)


def test_dc_uses_the_plain_pdf_reader_not_ocr():
    # the plain pdftotext reader (OPEN-1761: D.C.'s own `read_dc_pdf`, which is upstream's
    # `extract_sometimes_numbered_pdf` with a numbered-print reader that keeps the tables); not the textract/tesseract closure
    assert READ is dc.read_dc_pdf
    assert READ is not extract_sometimes_numbered_pdf
    assert set(CONVERSION_FUNCTIONS["dc"]) == {"application/pdf"}


def test_introduction_real_words_and_no_margin_numbers():
    text = _read("dc_cer26_0021_introduction.pdf")
    assert _has_text(text)
    assert "A CEREMONIAL RESOLUTION" in text
    assert "IN THE COUNCIL OF THE DISTRICT OF COLUMBIA" in text
    assert "Friends of Mitchell Park" in text
    assert "Lord Baltimore" in text
    assert not re.search(r"^\s*\d{1,2}\s*$", text, flags=re.MULTILINE)


def test_engrossment_real_words_and_no_margin_numbers():
    text = _read("dc_b26_0220_engrossment.pdf")
    assert "Elmore-Friendship Court Designation Act of 2025" in text
    assert "Street and Alley Closing and" in text
    assert not re.search(r"^\s*\d{1,2}\s+\S", text, flags=re.MULTILINE)


def test_enrollment_unnumbered_paper_is_kept_whole():
    text = _read("dc_pr26_0081_enrollment.pdf")
    assert "ENROLLED ORIGINAL" in text
    assert "A RESOLUTION" in text
    assert "Zoning Commission Robert Miller Confirmation Resolution of" in text
    assert "Mr. Robert Miller" in text


def test_signed_act_real_words():
    text = _read("dc_b26_0333_signed_act.pdf")
    assert "AN ACT" in text
    assert "D.C. ACT 26-145" in text
    assert "District of Columbia Housing Authority" in text
    assert len(text) > 15000


def test_mixed_pdf_keeps_the_text_page_and_loses_only_the_scanned_page():
    text = _read("dc_b26_0720_mixed_p1_p250.pdf")
    assert _has_text(text)
    assert "Dear Chairman Mendelson" in text
    assert (
        "Fletcher-Johnson Surplus Declaration and Disposition Approval Act of 2026"
        in text
    )
    # the scanned attachment page adds almost nothing (a recorded gap, not an error)
    scanned_only = READ(_one_page(TESTDATA / "dc_b26_0720_mixed_p1_p250.pdf", 2), META)
    assert len(scanned_only.strip()) < 100


def test_pure_scan_is_an_empty_error_row_not_a_crash():
    # B26-0661's Signed Act has no text layer. The reader returns nothing and the archive step marks the row
    # is_error (via _has_text), the same recorded state it had before: a known gap, no exception.
    text = _read("dc_b26_0661_signed_act_scan_p5.pdf")
    assert not _has_text(text)


@pytest.mark.skipif(not ARCHIVE.exists(), reason="D.C. archive disk copy not mounted")
def test_whole_b26_0661_signed_act_scan_stays_a_recorded_gap():
    (path,) = list(ARCHIVE.glob("B26-0661--*/Signed_Act-*.pdf"))
    assert not _has_text(READ(path.read_bytes(), META))


@pytest.mark.skipif(not ARCHIVE.exists(), reason="D.C. archive disk copy not mounted")
def test_whole_b26_0720_mixed_bill_reads_hundreds_of_thousands_of_characters():
    (path,) = list(ARCHIVE.glob("B26-0720--*/Introduction-*.pdf"))
    text = READ(path.read_bytes(), META)
    assert len(text) > 500_000
    assert "Fletcher-Johnson" in text


def _one_page(pdf: Path, page: int) -> bytes:
    import subprocess
    import tempfile

    with tempfile.TemporaryDirectory() as d:
        out = Path(d) / "p%d.pdf"
        subprocess.run(
            ["pdfseparate", "-f", str(page), "-l", str(page), str(pdf), str(out)],
            check=True,
        )
        return (Path(d) / f"p{page}.pdf").read_bytes()
