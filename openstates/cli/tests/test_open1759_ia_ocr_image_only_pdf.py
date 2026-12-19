"""OPEN-1759: Iowa opts in to the OPEN-1642 OCR reader, so its 34 image-only Governor's-letter scans (8 "Reprinted Marked
Up", 26 "Signed Enrolled Bill", 0 characters from pdftotext) are read with Tesseract and flagged as OCR.

The OCR step is a stand-in here (Tesseract is not required); the image-only PDF is Colorado's real copier scan, which is
a scan whatever the state. Iowa's text PDFs are the real ones the Iowa tests already use: they must never reach OCR and
must read exactly as the Iowa reader alone reads them. OCR itself is tested in fulltext/tests/test_ocr.py.
"""

import subprocess
from pathlib import Path
from unittest import mock

import pytest

from openstates.cli.text_extract import _extract_text
from openstates.ddp_states import state_rule
from openstates.fulltext import get_extract_func

DATA = Path(__file__).parents[2] / "fulltext" / "tests" / "testdata"
SCAN = (DATA / "co_signed_act_scan_sb26_012.pdf").read_bytes()
IA = "ocd-jurisdiction/country:us/state:ia/government"
FAKE_OCR = "STATE OF IOWA\nGOVERNOR\nI hereby transmit: Senate File 608, an Act regulating the marketing of grain.\n"
VERSION = "tesseract 5.3.0 eng 300dpi psm6"
TEXT_PDFS = [
    "ia_hf2329_signed_enrolled.pdf",  # the governor's letter with a text layer: read in full today
    "ia_hf2329_introduced.pdf",
    "ia_sf162_enrolled_with_governors_action.pdf",  # the tiny one
    "ia_sjr9_enrolled.pdf",
]


def _meta():
    return {"url": "https://www.legis.iowa.gov/docs/publications/LGE/91/Attachments/SF608_GovLetter.pdf",
            "media_type": "application/pdf", "title": "t", "jurisdiction_id": IA}


def _read(data):
    metadata = _meta()
    return _extract_text(get_extract_func(metadata), data, metadata)


def _ocr(text=FAKE_OCR):
    return mock.patch("openstates.fulltext.ocr.ocr_pdf", return_value=text), mock.patch(
        "openstates.fulltext.ocr.ocr_version", return_value=VERSION
    )


def test_iowa_sets_the_flag():
    assert state_rule("ia", "OCR_IMAGE_ONLY_PDF") is True


def test_an_iowa_scan_is_read_by_ocr_and_marked():
    a, b = _ocr()
    with a as ocr_pdf, b:
        text, version = _read(SCAN)
    ocr_pdf.assert_called_once()
    assert text.strip() == FAKE_OCR.strip()
    assert version == VERSION


@pytest.mark.parametrize("name", TEXT_PDFS)
def test_an_iowa_pdf_with_a_text_layer_is_not_ocred_and_reads_as_before(name):
    data = (DATA / name).read_bytes()
    a, b = _ocr()
    with a as ocr_pdf, b:
        text, version = _read(data)
    ocr_pdf.assert_not_called()
    assert version is None
    assert text.strip()
    metadata = _meta()
    own = get_extract_func(metadata)(data, metadata)
    assert text.split() == own.split()


def test_a_blank_ocr_answer_leaves_the_failed_extraction_as_it_was():
    a, b = _ocr(" \n\x0c\n")
    with a, b:
        text, version = _read(SCAN)
    assert version is None
    assert not text.strip()


def test_a_page_that_times_out_fails_the_extraction_and_stores_no_partial_text():
    with mock.patch("openstates.fulltext.ocr.ocr_pdf", side_effect=subprocess.TimeoutExpired("tesseract", 120)):
        with pytest.raises(subprocess.TimeoutExpired):
            _read(SCAN)


def test_a_state_without_the_flag_still_reads_the_scan_empty():
    """The flag is per state: the same scan for a state that does not set it never reaches OCR."""
    a, b = _ocr()
    with a as ocr_pdf, b:
        metadata = {**_meta(), "jurisdiction_id": "ocd-jurisdiction/country:us/state:wy/government"}
        text, version = _extract_text(get_extract_func(metadata), SCAN, metadata)
    ocr_pdf.assert_not_called()
    assert version is None and not text.strip()
