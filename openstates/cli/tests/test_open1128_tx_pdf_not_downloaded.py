"""OPEN-1128: Texas lists an HTML and a PDF copy of every version; only the HTML is read.

Probe gate C failed because application/pdf had no CONVERSION_FUNCTIONS['tx'] entry.
"""
from openstates import fulltext


def test_tx_pdf_copy_is_not_downloaded():
    assert (
        fulltext.CONVERSION_FUNCTIONS["tx"]["application/pdf"] is fulltext.DoNotDownload
    )


def test_tx_html_is_still_read():
    reader = fulltext.CONVERSION_FUNCTIONS["tx"]["text/html"]
    assert reader is not fulltext.DoNotDownload
    assert callable(reader)
    assert set(fulltext.CONVERSION_FUNCTIONS["tx"]) == {"text/html", "application/pdf"}
