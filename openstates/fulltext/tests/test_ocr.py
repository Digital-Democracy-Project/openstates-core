"""OPEN-1642: reading a scanned PDF with Tesseract (`fulltext/ocr.py`).

The two PDFs in testdata are real Colorado "Signed Act" scans (Xerox copier, no text layer at all), saved from the
archive: SB 26-012 (3 pages) and SB 26-128 (4 pages). The expected words are those of the same law's text-layer
"Final Act" version. The OCR tests need the `tesseract` and `pdftoppm` programs and are skipped where they are absent
(the Mac has neither; the core test image and CI install them).
"""

import shutil
from pathlib import Path
from unittest import mock

import pytest

from openstates.fulltext import get_extract_func
from openstates.fulltext import ocr

DATA = Path(__file__).parent / "testdata"
SCAN_012 = (DATA / "co_signed_act_scan_sb26_012.pdf").read_bytes()
SCAN_128 = (DATA / "co_signed_act_scan_sb26_128.pdf").read_bytes()
TEXT_PDF = (DATA / "ia_hf2329_introduced.pdf").read_bytes()  # a PDF with a text layer
CO = "ocd-jurisdiction/country:us/state:co/government"

needs_tesseract = pytest.mark.skipif(
    not (shutil.which("tesseract") and shutil.which("pdftoppm")),
    reason="tesseract and poppler's pdftoppm are not installed",
)


def _colorado_reader_text(data):
    metadata = {"url": "x", "media_type": "application/pdf", "title": "t", "jurisdiction_id": CO}
    return get_extract_func(metadata)(data, metadata)


def test_the_colorado_reader_finds_no_text_in_the_scans():
    """What the archive stored before: nothing (the reason for this ticket)."""
    assert len(_colorado_reader_text(SCAN_012).strip()) < 50
    assert len(_colorado_reader_text(SCAN_128).strip()) < 50


def test_a_scan_is_image_only_and_a_text_pdf_is_not():
    assert ocr.is_image_only(_colorado_reader_text(SCAN_012), SCAN_012) is True
    assert ocr.is_image_only(_colorado_reader_text(SCAN_128), SCAN_128) is True
    assert ocr.is_image_only(_colorado_reader_text(TEXT_PDF), TEXT_PDF) is False


def test_a_few_stray_characters_do_not_make_a_scan_text():
    """Colorado's 70-page scan has 70 characters of text layer in all (a stamp); 1 per page is still a picture."""
    assert ocr.is_image_only("x" * 70, SCAN_012) is True  # 3 pages: 70 characters is 23 per page, under 25
    assert ocr.is_image_only("x" * 80, SCAN_012) is False  # 26 per page: that is text


def test_a_file_that_is_not_a_pdf_is_not_image_only():
    assert ocr.is_image_only("", b"<html></html>") is False


@needs_tesseract
def test_ocr_reads_the_words_of_a_real_scan_in_order():
    text = ocr.ocr_pdf(SCAN_012)
    assert "SENATE BILL 26-012" in text
    assert 'UNDER THE "COLORADO CRIME VICTIM' in text
    assert "Be it enacted by the General Assembly of the State of Colorado" in text
    assert "Losses compensable under this part 1 resulting from death of or" in text
    # pages stay in order: the bill's number (page 1) comes before its Section 1 text
    assert text.index("SENATE BILL 26-012") < text.index("SECTION 1.")


@needs_tesseract
def test_ocr_reads_all_pages_of_a_second_scan():
    text = ocr.ocr_pdf(SCAN_128)
    assert "BILL 26-128" in text
    assert text.count("\n") > 40  # four pages of lines, not the first page only


def test_ocr_version_names_the_engine_and_its_settings():
    ocr._version_cache = None
    fake = mock.Mock(stdout="tesseract 5.3.0\n leptonica-1.82.0\n", stderr="")
    with mock.patch.object(ocr, "_run", return_value=fake):
        assert ocr.ocr_version() == "tesseract 5.3.0 eng 300dpi psm6"
    ocr._version_cache = None


def test_a_pdf_longer_than_the_page_cap_is_left_unread():
    with mock.patch.object(ocr, "pdf_page_count", return_value=ocr.MAX_PAGES + 1), mock.patch.object(
        ocr, "_run"
    ) as run:
        assert ocr.ocr_pdf(SCAN_012) == ""
    run.assert_not_called()


def test_a_missing_program_fails_loudly_and_is_not_stored_as_empty_text():
    with mock.patch("subprocess.run", side_effect=OSError("no such file")):
        with pytest.raises(EnvironmentError, match="missing executable"):
            ocr.pdf_page_count(SCAN_012)


def _fake_run(pdftoppm_exit=0, tesseract_exits=(0, 0)):
    """A stand-in for `ocr._run` that writes two page files and answers per program."""
    answers = iter(tesseract_exits)

    def run(args, **kwargs):
        if args[0] == "pdfinfo":
            return mock.Mock(stdout="Pages:          2\n", stderr="", returncode=0)
        if args[0] == "pdftoppm":
            base = args[-1]
            for n in (1, 2):
                Path(f"{base}-{n}.png").write_bytes(b"x")
            return mock.Mock(stdout=b"", stderr=b"boom", returncode=pdftoppm_exit)
        code = next(answers)
        return mock.Mock(stdout=b"page text\n", stderr=b"bad page", returncode=code)

    return run


def test_pages_sort_as_numbers_not_as_text():
    names = [f"/w/page-{n}.png" for n in (10, 2, 1, 11, 3)]
    assert [ocr._page_number(p) for p in sorted(names, key=ocr._page_number)] == [1, 2, 3, 10, 11]
    assert ocr._page_number("/w/page-07.png") == 7


def test_a_pdftoppm_failure_raises_instead_of_reading_as_no_text():
    with mock.patch.object(ocr, "_run", side_effect=_fake_run(pdftoppm_exit=1)):
        with pytest.raises(RuntimeError, match="pdftoppm failed"):
            ocr.ocr_pdf(SCAN_012)


def test_one_failed_page_fails_the_whole_document_with_no_partial_text():
    with mock.patch.object(ocr, "_run", side_effect=_fake_run(tesseract_exits=(0, 1))):
        with pytest.raises(RuntimeError, match="tesseract failed on page-2.png"):
            ocr.ocr_pdf(SCAN_012)


def test_a_timeout_propagates():
    import subprocess

    def run(args, **kwargs):
        if args[0] == "tesseract":
            raise subprocess.TimeoutExpired(args, 120)
        return _fake_run()(args, **kwargs)

    with mock.patch.object(ocr, "_run", side_effect=run):
        with pytest.raises(subprocess.TimeoutExpired):
            ocr.ocr_pdf(SCAN_012)


def test_all_pages_ok_joins_them_in_order():
    with mock.patch.object(ocr, "_run", side_effect=_fake_run()):
        assert ocr.ocr_pdf(SCAN_012) == "page text\n\npage text\n"
