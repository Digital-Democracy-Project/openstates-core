"""OPEN-1128: Texas lists an HTML and a PDF copy of every version; only the HTML is read.

Probe gate C failed because application/pdf had no CONVERSION_FUNCTIONS['tx'] entry.
"""
from openstates import ddp_states, fulltext
from openstates.ddp_states import tx


def test_tx_pdf_copy_is_not_downloaded():
    assert (
        fulltext.CONVERSION_FUNCTIONS["tx"]["application/pdf"] is fulltext.DoNotDownload
    )


def test_tx_html_is_still_read():
    reader = fulltext.CONVERSION_FUNCTIONS["tx"]["text/html"]
    assert reader is not fulltext.DoNotDownload
    assert callable(reader)
    assert set(fulltext.CONVERSION_FUNCTIONS["tx"]) == {"text/html", "application/pdf"}


def test_the_choice_comes_from_texas_state_file_not_upstreams_table():
    # OPEN-554: a DDP reader choice lives in ddp_states/<st>.py readers(), which replaces upstream's entry at import
    assert "tx" in ddp_states.state_values("readers")
    assert ddp_states.state_values("readers")["tx"] is tx.readers
    assert set(tx.readers()) == {"text/html", "application/pdf"}
    assert tx.readers()["application/pdf"] is fulltext.DoNotDownload
