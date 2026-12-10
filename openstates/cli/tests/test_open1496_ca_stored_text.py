"""OPEN-1496: California's bill text is read from the copy the scraper stored (taken from the bulk data dump), never fetched.

No test here can reach a network: every HTTP client is replaced by one that fails the test when used, and the memory
store is a fake S3 client that answers from a dict. The XML in FIXTURE is a SYNTHETIC document in the shape of the
legislature's `bill_xml` (a `caml` namespace with XHTML paragraphs); no real file from the dump was read to write it.
"""

from unittest import mock

import pytest
from click.testing import CliRunner

from openstates import fulltext
from openstates.cli import text_extract
from openstates.cli.tests.test_text_extract import _make_bill
from lxml import etree

from openstates.data.models import BillVersionDocument
from openstates.ddp_states import ca, state_values
from openstates.fulltext.ca import handle_california_bill_xml

CA_JID = "ocd-jurisdiction/country:us/state:ca/government"
PDF = "https://leginfo.legislature.ca.gov/faces/billPdf.xhtml?bill_id=202520260AB1&version=202520260AB1_INT"
STATUS = "http://leginfo.legislature.ca.gov/faces/billNavClient.xhtml?bill_id=202520260AB1"
DUMP = "https://downloads.leginfo.legislature.ca.gov/pubinfo_load.zip?bill_version_id={}"

FIXTURE = b"""<?xml version="1.0" encoding="UTF-8"?>
<caml:Bill xmlns:caml="http://lc.ca.gov/legalservices/schemas/caml.v1" xmlns:xhtml="http://www.w3.org/1999/xhtml">
  <caml:Title>An act to add Section 1 to the Code.</caml:Title>
  <caml:Digest><caml:DigestText><xhtml:p>Existing law provides for <xhtml:i>things</xhtml:i> of a kind.</xhtml:p>
  <xhtml:p>This bill would add more.</xhtml:p></caml:DigestText></caml:Digest>
  <caml:Content>
    <caml:BillSection><caml:Num>SECTION 1.</caml:Num>
      <caml:Content><xhtml:p>Section 1 is added to the Code, to read:</xhtml:p>
      <xhtml:p>(a) A <xhtml:b>person</xhtml:b> shall comply.</xhtml:p></caml:Content>
    </caml:BillSection>
  </caml:Content>
</caml:Bill>
"""


@pytest.fixture(autouse=True)
def _no_network():
    """Every client that could reach a site fails the test instead (the plain one, the per-profile one, `requests`)."""
    boom = AssertionError("an HTTP client was used: no network in tests")
    plain = mock.Mock()
    plain.request.side_effect = boom
    plain.urlretrieve.side_effect = boom
    with mock.patch("openstates.cli.text_extract.scraper", plain), mock.patch(
        "openstates.cli.text_extract.VerifyingScraper", side_effect=boom
    ), mock.patch("requests.sessions.Session.request", side_effect=boom):
        yield


# ── the reader table ─────────────────────────────────────────────────────────────────────────────────────────────────


def test_xml_is_read_and_the_leginfo_pages_are_not_downloaded():
    table = fulltext.CONVERSION_FUNCTIONS["ca"]
    assert table["text/xml"] is handle_california_bill_xml
    assert table["application/pdf"] is fulltext.DoNotDownload  # billPdf.xhtml: 403 to the archive
    assert table["text/html"] is fulltext.DoNotDownload  # billNavClient.xhtml: 403 to the archive
    assert set(table) == {"text/xml", "application/pdf", "text/html"}


def test_the_choice_comes_from_californias_state_file():
    assert state_values("readers")["ca"] is ca.readers


# ── XML to text ──────────────────────────────────────────────────────────────────────────────────────────────────────


def test_one_line_per_block_and_inline_markup_stays_in_its_line():
    assert handle_california_bill_xml(FIXTURE, {}).split("\n") == [
        "An act to add Section 1 to the Code.",
        "Existing law provides for things of a kind.",
        "This bill would add more.",
        "SECTION 1.",
        "Section 1 is added to the Code, to read:",
        "(a) A person shall comply.",
    ]


def test_the_text_is_read_as_utf_8_whatever_the_declaration_says():
    """The scraper stores the string as UTF-8; a file declaring another encoding must not turn \u00e9 into mojibake."""
    xml = '<?xml version="1.0" encoding="ISO-8859-1"?><b><p>Caf\u00e9 act</p></b>'.encode("utf-8")
    assert handle_california_bill_xml(xml, {}) == "Caf\u00e9 act"


def test_a_document_that_is_not_xml_raises_instead_of_storing_nothing():
    with pytest.raises((ValueError, etree.XMLSyntaxError)):
        handle_california_bill_xml(b"", {})


def test_a_doctype_with_an_external_entity_is_not_resolved():
    hostile = (
        b'<?xml version="1.0"?><!DOCTYPE b [<!ENTITY x SYSTEM "file:///etc/hosts">]><b><p>a &x; b</p></b>'
    )
    assert "localhost" not in handle_california_bill_xml(hostile, {})


# ── the stored-text address ──────────────────────────────────────────────────────────────────────────────────────────


def test_the_version_id_is_read_from_the_dump_address_only():
    assert ca.stored_text_version_id(DUMP.format("202520260AB1_INT")) == "202520260AB1_INT"
    assert ca.stored_text_version_id(PDF) is None
    assert ca.stored_text_version_id(STATUS) is None
    # an id that could climb out of the folder, an empty one, two of them, another host
    assert ca.stored_text_version_id(DUMP.format("..%2Fx")) is None
    assert ca.stored_text_version_id(DUMP.format("")) is None
    assert ca.stored_text_version_id(DUMP.format("a") + "&bill_version_id=b") is None
    assert ca.stored_text_version_id("https://example.test/pubinfo_load.zip?bill_version_id=a") is None
    # only the exact address the scraper writes: https, the dump's file path
    assert ca.stored_text_version_id("http://downloads.leginfo.legislature.ca.gov/pubinfo_load.zip?bill_version_id=a") is None
    assert ca.stored_text_version_id("https://downloads.leginfo.legislature.ca.gov/other.zip?bill_version_id=a") is None


def test_the_object_key_layout_is_the_one_the_scraper_writes():
    # scrapers/ca/bill_text_store.py in openstates-scrapers pins the same string
    assert ca.stored_text_key("prod", "202520260AB1_INT") == "prod/ca/_bill_text/202520260AB1_INT.xml"


# ── the archive, end to end ──────────────────────────────────────────────────────────────────────────────────────────


class FakeStore:
    def __init__(self, objects):
        self.objects = objects
        self.gets = []

    def get_object(self, Bucket, Key):
        self.gets.append((Bucket, Key))
        body = mock.Mock()
        body.read.return_value = self.objects[Key]  # a missing key is a KeyError, as a missing object is an error
        return {"Body": body}


def _run(bill, store, env=None, uploads=None):
    env = {"MEMORY_BUCKET": "mem", "MEMORY_PREFIX": "prod"} if env is None else env
    with mock.patch.dict("os.environ", env, clear=False), mock.patch(
        "openstates.cli.text_extract._get_s3_client", return_value=store
    ), mock.patch("openstates.cli.text_extract.init_django"), mock.patch(
        "openstates.cli.text_extract.abbr_to_jid", return_value=bill.legislative_session.jurisdiction_id
    ), mock.patch(
        "openstates.cli.text_extract._upload_and_verify",
        side_effect=lambda path, key, md5: uploads.append(path) if uploads is not None else None,
    ), mock.patch("os.makedirs"), mock.patch("builtins.open", mock.mock_open()):
        return CliRunner().invoke(text_extract.archive, ["ca"])


def _bill_with_three_links(version_id="202520260AB1_INT"):
    bill = _make_bill(jid=CA_JID, jurisdiction_name="California")
    version = bill.versions.create(note="12/05/25 - Introduced", date="2025-12-05")
    version.links.create(url=PDF, media_type="application/pdf")
    version.links.create(url=STATUS, media_type="text/html")
    version.links.create(url=DUMP.format(version_id), media_type="text/xml")
    return bill


@pytest.mark.django_db
def test_the_archive_stores_the_xml_text_with_zero_requests_to_any_site():
    bill = _bill_with_three_links()
    store = FakeStore({"prod/ca/_bill_text/202520260AB1_INT.xml": FIXTURE})

    uploads = []
    result = _run(bill, store, uploads=uploads)

    assert result.exit_code == 0, result.output
    assert len(uploads) == 1 and uploads[0].endswith(".xml")  # saved as XML, not as an unnamed ".bin"
    assert store.gets == [("mem", "prod/ca/_bill_text/202520260AB1_INT.xml")]  # the one read; the other two links skipped
    docs = list(BillVersionDocument.objects.filter(bill=bill))
    assert len(docs) == 1
    assert docs[0].media_type == "text/xml"
    assert docs[0].source_url == DUMP.format("202520260AB1_INT")
    assert docs[0].raw_text.split("\n")[-1] == "(a) A person shall comply."


@pytest.mark.django_db
def test_a_version_whose_text_is_not_in_the_store_is_one_fetch_error_and_the_run_goes_on():
    bill = _bill_with_three_links()
    result = _run(bill, FakeStore({}))

    assert result.exit_code == 0, result.output
    assert "failed to fetch" in result.output
    assert not BillVersionDocument.objects.filter(bill=bill).exists()


@pytest.mark.django_db
def test_without_the_store_settings_nothing_is_read_and_nothing_is_fetched():
    bill = _bill_with_three_links()
    store = FakeStore({"prod/ca/_bill_text/202520260AB1_INT.xml": FIXTURE})
    with mock.patch.dict("os.environ", {}, clear=False):
        import os

        os.environ.pop("MEMORY_BUCKET", None)
        os.environ.pop("MEMORY_PREFIX", None)
        result = _run(bill, store, env={})

    assert "MEMORY_BUCKET and MEMORY_PREFIX are needed" in result.output
    assert store.gets == []
    assert not BillVersionDocument.objects.filter(bill=bill).exists()
