"""OPEN-1771: gc.nh.gov drops the connection after a short burst of fetches, so its archive fetches are paced.

Everything here runs the archiver's real loop (`archive_bill_versions` -> `_fetch_bytes` -> the real scrapelib client)
with only the socket (`requests.Session.send`), the clock (`scrapelib.time`) and storage replaced: no request is ever
sent to a legislature site, and no test waits.
"""
from unittest import mock

import pytest
import requests

from openstates.cli import text_extract
from openstates.cli.text_extract import archive_bill_versions
from openstates.cli.tests.test_text_extract import _make_bill
from openstates.exceptions import ScrapeError
from openstates.utils.resilience_profiles import (
    CHROME_USER_AGENT,
    browser_profile_for_netloc,
    profile_for_netloc,
)

NH = "https://gc.nh.gov/bill_status/billText.aspx?sy=2026&id={i}&txtFormat=html"
OTHER = "https://www.example-legislature.test/doc{i}.pdf"
CA = "https://leginfo.legislature.ca.gov/faces/billPdf.xhtml?bill_id=2025{i}"
IN = "https://iga.in.gov/pdf-documents/124/2026/house/bills/HB{i}.pdf"
LIMIT = text_extract._MAX_CONSECUTIVE_CONNECT_FAILURES


class FakeClock:
    def __init__(self):
        self.now = 1_000_000.0

    def time(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


@pytest.fixture(autouse=True)
def _fresh_state():
    text_extract._consecutive_connect_failures = 0
    with mock.patch.object(text_extract, "_profile_scrapers", {}), mock.patch.object(
        text_extract, "_profile_consecutive_blocks", {}
    ):
        yield
    text_extract._consecutive_connect_failures = 0


def _response(request, status=200, body=b"SECTION 1\nSome text."):
    r = requests.Response()
    r.status_code = status
    r._content = body
    r.url = request.url
    r.request = request
    r.headers["Content-Type"] = "application/pdf"
    return r


def _bill(urls):
    bill = _make_bill()
    version = bill.versions.create(note="Introduced", date="")
    for u in urls:
        version.links.create(url=u, media_type="application/pdf")
    return bill


def _run(urls, outcome=None):
    """Archive one bill holding `urls`; returns (result or ScrapeError, [(url, user agent, clock) per request sent])."""
    clock = FakeClock()
    sent = []

    def fake_send(self, request, **kwargs):
        sent.append((request.url, request.headers.get("User-Agent"), clock.now))
        if outcome is not None:
            raise outcome
        return _response(request)

    bill = _bill(urls)
    with mock.patch("scrapelib.time", clock), mock.patch.object(
        requests.Session, "send", fake_send
    ), mock.patch(
        "openstates.cli.text_extract.get_extract_func",
        return_value=(lambda data, meta: data.decode("utf-8")),
    ), mock.patch(
        "openstates.cli.text_extract._upload_and_verify", return_value=None
    ), mock.patch(
        "openstates.cli.text_extract._block_page_reason", return_value=None
    ), mock.patch(
        "os.makedirs"
    ), mock.patch(
        "builtins.open", mock.mock_open()
    ):
        try:
            result = archive_bill_versions(bill)
        except ScrapeError as e:
            result = e
    return result, sent


def _gaps(sent):
    times = [t for _, _, t in sent]
    return [round(b - a, 6) for a, b in zip(times, times[1:])]


def test_the_nh_entry_sets_a_pace_and_no_client_name():
    p = browser_profile_for_netloc("gc.nh.gov")
    assert p is not None and p.name == "nh-gc"
    assert p.requests_per_minute == 10
    assert p.user_agent is None
    assert p.circuit_breaker_max_consecutive_blocks == 3
    # 888 + 243 fetches fit the archive's 4 hour timeout with room to spare (about 113 minutes)
    assert (888 + 243) / p.requests_per_minute < 4 * 60
    # an exact match only, and not a cookie (WAF) profile
    for near_miss in (
        "www.gc.nh.gov",
        "gc.nh.gov.evil.example",
        "notgc.nh.gov",
        "nh.gov",
        "",
    ):
        assert browser_profile_for_netloc(near_miss) is None, near_miss
    assert profile_for_netloc("gc.nh.gov") is None


@pytest.mark.django_db
class TestNhFetchesOnTheArchiversRealLoop:
    def test_nh_fetches_are_spaced_at_the_pace_by_the_clock(self):
        result, sent = _run([NH.format(i=i) for i in range(6)])
        assert result["fetched"] == 6
        assert len(sent) == 6
        assert _gaps(sent) == [6.0] * 5  # 60 s / 10 a minute

    def test_nh_sends_the_plain_client_name_not_chrome(self):
        _, sent = _run([NH.format(i=i) for i in range(3)])
        assert {ua for _, ua, _ in sent} == {"Mozilla"}
        assert CHROME_USER_AGENT not in {ua for _, ua, _ in sent}

    def test_nh_keeps_the_plain_clients_retries_and_connect_limit(self):
        with mock.patch("scrapelib.time", FakeClock()), mock.patch.object(
            requests.Session, "send", lambda self, request, **kw: _response(request)
        ):
            text_extract._fetch_bytes(NH.format(i=1))
        s = text_extract._profile_scrapers["nh-gc"]
        assert s is not text_extract.scraper
        assert s.retry_attempts == text_extract.scraper.retry_attempts == 5
        assert s.retry_wait_seconds == text_extract.scraper.retry_wait_seconds
        assert s.timeout == (text_extract._CONNECT_TIMEOUT_S, None)
        assert s.requests_per_minute == 10

    def test_a_host_without_a_profile_is_not_paced(self):
        result, sent = _run([OTHER.format(i=i) for i in range(6)])
        assert result["fetched"] == 6
        assert (
            _gaps(sent) == [1.0] * 5
        )  # the plain client's own default, 60 a minute, as before
        assert {ua for _, ua, _ in sent} == {"Mozilla"}

    def test_california_and_indiana_are_unchanged(self):
        _, ca = _run([CA.format(i=i) for i in range(3)])
        assert _gaps(ca) == [6.0] * 2  # 10 a minute
        assert {ua for _, ua, _ in ca} == {CHROME_USER_AGENT}
        _, ind = _run([IN.format(i=i) for i in range(3)])
        assert _gaps(ind) == [3.0] * 2  # 20 a minute
        assert {ua for _, ua, _ in ind} == {CHROME_USER_AGENT}

    def test_the_nh_pace_does_not_leak_to_the_other_hosts_in_the_same_run(self):
        urls = [
            NH.format(i=1),
            OTHER.format(i=1),
            OTHER.format(i=2),
            NH.format(i=2),
            OTHER.format(i=3),
        ]
        _, sent = _run(urls)
        assert len(sent) == 5
        assert text_extract._profile_scrapers["nh-gc"].requests_per_minute == 10
        assert list(text_extract._profile_scrapers) == [
            "nh-gc"
        ]  # no other host got a paced client
        assert text_extract.scraper.requests_per_minute == 60

    def test_the_guard_still_aborts_nh_at_five_connection_failures_in_a_row(self):
        urls = [NH.format(i=i) for i in range(LIMIT + 3)]
        result, sent = _run(urls, outcome=requests.exceptions.ConnectionError("closed"))
        assert isinstance(result, ScrapeError)
        assert f"{LIMIT} consecutive connection failures" in str(result)
        # the plain client's retries are kept: 6 tries a document, and the sixth document is never asked for
        assert {u for u, _, _ in sent} == set(urls[:LIMIT])
        assert len(sent) == LIMIT * 6
        # and the retries of one document are never a burst: scrapelib waits 5, 10, 20, 40, 80 s between its tries
        first = [t for u, _, t in sent if u == urls[0]]
        assert [round(y - x, 6) for x, y in zip(first, first[1:])] == [
            5.0,
            10.0,
            20.0,
            40.0,
            80.0,
        ]

    def test_a_403_breaker_still_counts_for_nh_as_for_california(self):
        import scrapelib

        err = scrapelib.HTTPError(mock.Mock(status_code=403, content=b"", text=""))
        fake = mock.Mock()
        fake.request.side_effect = err
        with mock.patch(
            "openstates.cli.text_extract.VerifyingScraper", return_value=fake
        ):
            for _ in range(2):
                with pytest.raises(scrapelib.HTTPError):
                    text_extract._fetch_bytes(NH.format(i=1))
            with pytest.raises(ScrapeError, match="3 consecutive WAF blocks"):
                text_extract._fetch_bytes(NH.format(i=1))
