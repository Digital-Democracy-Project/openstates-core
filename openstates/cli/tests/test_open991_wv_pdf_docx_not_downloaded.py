"""OPEN-991: West Virginia lists an HTML, a PDF and a Word copy of every version; only the HTML is read.

Probe gate C failed because application/pdf and the Word type had no CONVERSION_FUNCTIONS['wv'] entry.
"""
from openstates import ddp_states, fulltext
from openstates.ddp_states import wv

DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def test_wv_pdf_and_word_copies_are_not_downloaded():
    table = fulltext.CONVERSION_FUNCTIONS["wv"]
    assert table["application/pdf"] is fulltext.DoNotDownload
    assert table[DOCX] is fulltext.DoNotDownload


def test_wv_html_is_still_read_by_the_same_reader_as_before():
    table = fulltext.CONVERSION_FUNCTIONS["wv"]
    assert table["text/html"] is not fulltext.DoNotDownload
    assert callable(table["text/html"])
    assert set(table) == {"text/html", "application/pdf", DOCX}


def test_every_media_type_the_wv_scraper_emits_has_an_entry():
    # the three types scrapers/wv/bills.py gives a version link (the probe's gate C looks for exactly this)
    for media_type in ("text/html", "application/pdf", DOCX):
        assert media_type in fulltext.CONVERSION_FUNCTIONS["wv"]


def test_the_choice_comes_from_west_virginias_state_file_not_upstreams_table():
    # OPEN-554: a DDP reader choice lives in ddp_states/<st>.py readers(), which replaces upstream's entry at import
    assert ddp_states.state_values("readers")["wv"] is wv.readers
    assert set(wv.readers()) == {"text/html", "application/pdf", DOCX}


def test_another_state_is_not_changed():
    assert DOCX not in fulltext.CONVERSION_FUNCTIONS["tx"]


def test_the_html_reader_still_keeps_only_the_text_container():
    reader = fulltext.CONVERSION_FUNCTIONS["wv"]["text/html"]
    html = b'<html><body><div class="menu">chrome</div><div class="textcontainer"><p>Be it enacted</p></div></body></html>'
    text = reader(
        html,
        {
            "jurisdiction_id": "ocd-jurisdiction/country:us/state:wv/government",
            "media_type": "text/html",
        },
    )
    assert "Be it enacted" in text and "chrome" not in text
