"""OPEN-666: a connect that gets no answer is given up on after a short time, a slow read is not.

Oklahoma's archive failed twice on 2026-12-17 (4,813 s and 4,802 s): five documents in a row each took ~14.5
minutes of connect timeouts (no limit was set, each try waited for the operating system) until OPEN-323's
five-in-a-row stop fired. These tests pin the one setting that shortens it. The stop itself is unchanged
(test_open323_consecutive_connect_failures.py).
"""

import socket
import threading
import time
from unittest import mock

import pytest
import requests

from openstates.cli import text_extract


@pytest.fixture
def no_retries():
    """One try per fetch (retry_attempts is a property of scrapelib's Scraper, so set it and put it back)."""
    before = text_extract.scraper.retry_attempts
    text_extract.scraper.retry_attempts = 0
    yield
    text_extract.scraper.retry_attempts = before


def test_the_archive_fetch_has_a_short_connect_limit_and_no_read_limit():
    connect, read = text_extract.scraper.timeout

    assert connect == text_extract._CONNECT_TIMEOUT_S
    assert 5 <= connect <= 30, "short enough to matter, long enough for a slow but live server"
    assert read is None, "a short read limit would cut big PDFs that are still downloading"


def test_the_limit_reaches_every_request_the_plain_fetch_makes(no_retries):
    """scrapelib hands its own `timeout` attribute to requests on each try; check the value that arrives."""
    seen = []

    def fake_send(self, request, **kwargs):
        seen.append(kwargs.get("timeout"))
        raise requests.exceptions.ConnectTimeout("no answer")

    with mock.patch.object(requests.Session, "send", fake_send):
        with pytest.raises(requests.exceptions.ConnectTimeout):
            text_extract._fetch_bytes("https://www.example-legislature.test/cf_pdf/2027-28 INT/SB/SB42 INT.PDF")

    assert seen == [(text_extract._CONNECT_TIMEOUT_S, None)]


def test_waf_profiled_and_browser_client_scrapers_are_not_given_the_limit():
    """MI/FL (profile scrapers) and the browser-client host set their own, retry-free scrapers."""
    from openstates.utils.resilience_profiles import profile_for_netloc

    profile = profile_for_netloc("legislature.mi.gov")
    assert profile is not None
    profile_scraper = text_extract._scraper_for_profile(profile)

    assert profile_scraper is not text_extract.scraper
    assert profile_scraper.timeout is None

    from openstates.utils.resilience_profiles import browser_profile_for_netloc

    browser_profile = browser_profile_for_netloc("leginfo.legislature.ca.gov")
    assert browser_profile is not None
    with mock.patch.object(requests.Session, "send", side_effect=requests.exceptions.ConnectTimeout("x")) as send:
        with pytest.raises(requests.exceptions.ConnectTimeout):
            text_extract._browser_client_fetch(browser_profile, "https://leginfo.legislature.ca.gov/x")
    assert send.call_args.kwargs.get("timeout") is None


def test_a_connect_with_no_answer_is_given_the_limit_at_the_socket(no_retries):
    """Through requests and urllib3 to the real socket call: a host that never answers the connect gets the
    socket the 15 s limit (before: none, so the operating system's ~2 minutes), and the error that comes
    back is the ConnectTimeout OPEN-323 counts. The connect itself is replaced by a stand-in that gives up
    when its socket's own limit is reached, so the test takes no time."""
    limits = []

    def black_hole(self, address):
        limits.append(self.gettimeout())
        raise socket.timeout("timed out")

    with mock.patch.object(socket.socket, "connect", black_hole):
        with pytest.raises(requests.exceptions.ConnectTimeout):
            text_extract._fetch_bytes("http://203.0.113.7/cf_pdf/2027-28 INT/SB/SB42 INT.PDF")

    assert limits == [text_extract._CONNECT_TIMEOUT_S]


def test_a_slow_but_connected_response_is_not_cut():
    """The server accepts at once, then takes longer than the connect limit to answer: must still succeed."""
    server = socket.socket()
    server.bind(("127.0.0.1", 0))
    server.listen(1)
    port = server.getsockname()[1]
    body = b"%PDF-1.4 slow but whole"

    def serve():
        conn, _ = server.accept()
        conn.recv(4096)
        time.sleep(2)  # longer than the 1 s connect limit used below
        conn.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: %d\r\nConnection: close\r\n\r\n" % len(body) + body)
        conn.close()

    t = threading.Thread(target=serve, daemon=True)
    t.start()
    try:
        resp = requests.Session().get(f"http://127.0.0.1:{port}/x", timeout=(1, text_extract.scraper.timeout[1]))
        assert resp.content == body
    finally:
        t.join(5)
        server.close()
