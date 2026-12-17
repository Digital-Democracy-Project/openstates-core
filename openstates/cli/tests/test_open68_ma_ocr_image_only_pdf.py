"""OPEN-68: Massachusetts opts in to the OPEN-1642 OCR reader, so its image-only PDFs (95 HD/SD dockets and 2 numbered
House bills in the 194th, 0 characters from pdftotext) are read with Tesseract, flagged as OCR.

The OCR step is a stand-in here (Tesseract is not required); the scan is Colorado's real copier scan, which is image-only
whatever the state. OCR itself is tested in fulltext/tests/test_ocr.py and test_open1642_ocr_image_only_pdf.py.
"""

from pathlib import Path
from unittest import mock


from openstates.cli.text_extract import _extract_text
from openstates.ddp_states import state_rule
from openstates.ddp_states._stored_text import clean_stored_text
from openstates.fulltext import get_extract_func

DATA = Path(__file__).parents[2] / "fulltext" / "tests" / "testdata"
SCAN = (DATA / "co_signed_act_scan_sb26_012.pdf").read_bytes()
MA_TEXT_PDF = (DATA / "ma_hd6593_unnumbered_report.pdf").read_bytes()
MA = "ocd-jurisdiction/country:us/state:ma/government"
FAKE_OCR = "HOUSE DOCKET, NO. 1234 FILED ON: 1/15/2025\nSECTION 1. A docket paper read by the stand-in OCR.\n"
VERSION = "tesseract 5.3.0 eng 300dpi psm6"


def _read(data):
    metadata = {"url": "https://malegislature.gov/Bills/194/HD1234.pdf", "media_type": "application/pdf",
                "title": "t", "jurisdiction_id": MA}
    return _extract_text(get_extract_func(metadata), data, metadata)


def _ocr(text=FAKE_OCR):
    return mock.patch("openstates.fulltext.ocr.ocr_pdf", return_value=text), mock.patch(
        "openstates.fulltext.ocr.ocr_version", return_value=VERSION
    )


def test_massachusetts_sets_the_flag():
    assert state_rule("ma", "OCR_IMAGE_ONLY_PDF") is True


def test_a_massachusetts_scan_is_read_by_ocr_and_marked():
    a, b = _ocr()
    with a as ocr_pdf, b:
        text, version = _read(SCAN)
    ocr_pdf.assert_called_once()
    assert text == FAKE_OCR
    assert version == VERSION


def test_a_massachusetts_pdf_with_a_text_layer_is_not_ocred_and_reads_as_before():
    a, b = _ocr()
    with a as ocr_pdf, b:
        text, version = _read(MA_TEXT_PDF)
    ocr_pdf.assert_not_called()
    assert version is None
    assert text.strip()
    own = get_extract_func({"media_type": "application/pdf", "jurisdiction_id": MA})(MA_TEXT_PDF, {})
    assert text.split() == own.split()  # the reader's own text, as before (the cleaner drops only footer lines)


def test_a_blank_ocr_answer_leaves_the_failed_extraction_as_it_was():
    a, b = _ocr(" \n\x0c\n")
    with a, b:
        text, version = _read(SCAN)
    assert version is None
    assert not text.strip()


def test_the_stored_text_cleaner_on_ocr_text_drops_only_page_footer_lines():
    ocr = "SECTION 1. Be it enacted.\nPage 3 of 25\nof 25\nSECTION 2. The act of 25 members.\nof 25 words in a sentence\n"
    a, b = _ocr(ocr)
    with a, b:
        text, version = _read(SCAN)
    assert version == VERSION
    assert text == "SECTION 1. Be it enacted.\nSECTION 2. The act of 25 members.\nof 25 words in a sentence\n"


def test_the_stored_text_cleaner_cannot_lose_a_word_of_ocr_text():
    """A footer-looking line is only ever removed whole and with no word but 'page'/'of' lost; text with none is the same string."""
    plain = "HOUSE DOCKET NO. 5\nSECTION 1. Words here.\n"
    assert clean_stored_text(plain, "ma", "application/pdf") is plain
    noisy = plain + "Page 1 of 2\n"
    cleaned = clean_stored_text(noisy, "ma", "application/pdf")
    assert cleaned == plain
    # a document that is nothing but debris is kept whole (never stored empty)
    assert clean_stored_text("Page 1 of 2\nof 2", "ma", "application/pdf") == "Page 1 of 2\nof 2"
