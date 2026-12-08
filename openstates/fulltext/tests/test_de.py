"""OPEN-1408: a Delaware bill uploaded as a file (`GetPdfDocument?fileAttachmentId=N`) has no HTML twin, and upstream's
reader returns "" for every PDF, so 22 bills of session 153 had no text. `ddp_states/de.py` reads such a PDF with the
numbered-lines reader and leaves every other Delaware document as upstream reads it.

The fixtures are the real published PDFs (fetched 2026-12-08):

* `de_sjr22_attachment.pdf`: SJR 22's uploaded paper (`fileAttachmentId=656676`), a joint resolution, 82 KB.
* `de_hb46_attachment.pdf`: HB 46's uploaded paper (`fileAttachmentId=647636`), a bill, 135 KB.
"""

from pathlib import Path

from openstates.fulltext import CONVERSION_FUNCTIONS, DoNotDownload
from openstates.fulltext.de import handle_delaware

TESTDATA = Path(__file__).parent / "testdata"
JID = "ocd-jurisdiction/country:us/state:de/government"
BASE = "https://legis.delaware.gov/json/BillDetail"
READ = CONVERSION_FUNCTIONS["de"]["application/pdf"]


def _meta(url: str, title: str = "An Act", media_type: str = "application/pdf") -> dict:
    return {"url": url, "media_type": media_type, "title": title, "jurisdiction_id": JID}


def test_an_uploaded_attachment_pdf_is_read_in_full():
    data = (TESTDATA / "de_sjr22_attachment.pdf").read_bytes()
    meta = _meta(f"{BASE}/GetPdfDocument?fileAttachmentId=656676", "Joint resolution")
    assert handle_delaware(data, meta) == ""  # what was stored before
    text = READ(data, meta)
    assert text.startswith("WHEREAS, the State Constitution, Article 8, Section 6(b)")
    assert len(text) > 1000


def test_an_uploaded_bill_is_read_without_its_margin_numbers():
    data = (TESTDATA / "de_hb46_attachment.pdf").read_bytes()
    meta = _meta(f"{BASE}/GetPdfDocument?fileAttachmentId=647636")
    text = READ(data, meta)
    assert text.startswith("Section 1. Amend Subchapter VIII, Chapter 17, Title 24 of the Delaware Code")
    assert len(text) > 10000


def test_a_generated_pdf_with_an_html_twin_is_still_not_read():
    data = (TESTDATA / "de_hb46_attachment.pdf").read_bytes()
    meta = _meta(f"{BASE}/GeneratePdfDocument?legislationId=143694&legislationTypeId=1&docTypeId=2&legislationName=SB355")
    assert READ(data, meta) == ""


def test_an_amendment_paper_pdf_is_still_not_read():
    data = (TESTDATA / "de_hb46_attachment.pdf").read_bytes()
    meta = _meta(f"{BASE}/GeneratePdfDocument?legislationId=142618&legislationTypeId=5&docTypeId=2")
    assert READ(data, meta) == ""


def test_the_html_and_word_readers_are_upstreams():
    assert CONVERSION_FUNCTIONS["de"]["text/html"] is handle_delaware
    assert CONVERSION_FUNCTIONS["de"]["application/msword"] is DoNotDownload


def test_only_the_attachment_link_shape_counts():
    data = (TESTDATA / "de_hb46_attachment.pdf").read_bytes()
    for url in (
        f"{BASE}/GetPdfDocument?fileAttachmentId=647636abc",
        f"{BASE}/GetPdfDocument?fileAttachmentId=",
        "https://example.org/other/GetPdfDocument?fileAttachmentId=647636",
    ):
        assert READ(data, _meta(url)) == "", url
    assert READ(data, _meta(f"{BASE}/GetPdfDocument?fileAttachmentId=647636&x=1")) != ""
