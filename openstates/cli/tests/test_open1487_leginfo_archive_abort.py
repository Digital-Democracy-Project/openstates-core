"""OPEN-1487: three HTTP 403s in a row from leginfo.legislature.ca.gov stop the whole archive run.

Runs the real archive() and archive_bill_versions() and the real _fetch_bytes(); only the HTTP client
(VerifyingScraper) and storage are faked, so nothing is ever sent to a legislature site.
"""

from unittest import mock

import pytest
import scrapelib
from click.testing import CliRunner

from openstates.cli import text_extract
from openstates.cli.tests.test_text_extract import _make_bill

LEGINFO = "https://leginfo.legislature.ca.gov/faces/billPdf.xhtml?bill_id=2025{}"


@pytest.fixture(autouse=True)
def _no_network():
    """The plain client fails the test instead of sending a request, so even a broken (or mutated)
    leginfo rule can never reach a legislature site."""
    plain = mock.Mock()
    plain.request.side_effect = AssertionError("plain client used, no network in tests")
    with mock.patch("openstates.cli.text_extract.scraper", plain):
        yield


def _forbidden():
    return scrapelib.HTTPError(mock.Mock(status_code=403, content=b"", text=""))


def _run_archive(bill, effects):
    fake_client = mock.Mock()
    fake_client.request.side_effect = effects
    with mock.patch(
        "openstates.cli.text_extract._profile_scrapers", {}
    ), mock.patch(
        "openstates.cli.text_extract._profile_consecutive_blocks", {}
    ), mock.patch(
        "openstates.cli.text_extract.VerifyingScraper", return_value=fake_client
    ), mock.patch(
        "openstates.cli.text_extract.init_django"
    ), mock.patch(
        "openstates.cli.text_extract.abbr_to_jid",
        return_value=bill.legislative_session.jurisdiction_id,
    ), mock.patch(
        "openstates.cli.text_extract.get_extract_func",
        return_value=(lambda data, meta: data.decode("utf-8")),
    ), mock.patch(
        "openstates.cli.text_extract._upload_and_verify", return_value=None
    ), mock.patch(
        "openstates.cli.text_extract._block_page_reason", return_value=None
    ), mock.patch("os.makedirs"), mock.patch("builtins.open", mock.mock_open()):
        result = CliRunner().invoke(text_extract.archive, ["ca"])
    return result, fake_client


def _bill_with_links(n):
    bill = _make_bill(jid="ocd-jurisdiction/country:us/state:ca/government")
    version = bill.versions.create(note="Introduced", date="")
    for i in range(n):
        version.links.create(url=LEGINFO.format(i), media_type="application/pdf")
    return bill


@pytest.mark.django_db
def test_three_consecutive_403s_exit_the_archive_with_code_1_and_no_further_fetch():
    result, client = _run_archive(_bill_with_links(6), _forbidden())

    assert result.exit_code == 1
    assert "aborted" in result.output and "3 consecutive WAF blocks" in result.output
    assert client.request.call_count == 3


@pytest.mark.django_db
def test_a_success_between_403s_lets_the_run_finish_with_exit_0():
    ok = mock.Mock(content=b"SECTION 1\nSome text.")
    result, client = _run_archive(
        _bill_with_links(5), [_forbidden(), _forbidden(), ok, _forbidden(), _forbidden()]
    )

    assert result.exit_code == 0
    assert client.request.call_count == 5
