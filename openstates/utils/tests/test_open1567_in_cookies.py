"""OPEN-1567: Indiana cookie provider (all-cookies, published-only) and the _fetch_bytes gate.
Fakes only: no browser is started and no request is sent to any site."""
import json
import sys
import time
from unittest import mock

import pytest
import scrapelib

from openstates.utils import in_cookies
from openstates.utils.cookie_provider import (
    CookieProvider,
    PublishedCookiesUnavailable,
    WafBlockDetected,
)

IGA = "https://iga.in.gov/pdf-documents/124/2026/house/bills/HB1001/HB1001.01.INTR.pdf"


def _write(path, cookies, ua="Minting-UA/1.0"):
    data = {n: {"value": v, "expires": e} for n, (v, e) in cookies.items()}
    if ua is not None:
        data["_meta"] = {"user_agent": ua}
    path.write_text(json.dumps(data))


def _provider(path, **kw):
    kw.setdefault("cookie_names", ())
    kw.setdefault("published_only", True)
    return CookieProvider(name="t", warm_up_url="https://x/", cache_path=str(path), **kw)


def test_all_mode_replays_every_unexpired_cookie_and_the_minting_ua(tmp_path):
    f = tmp_path / "c.json"
    future, past = time.time() + 1000, time.time() - 10
    _write(f, {"a": ("1", future), "b": ("2", future), "gone": ("3", past)})
    p = _provider(f)
    assert p.get_cookies() == {"a": "1", "b": "2"}
    assert p.get_user_agent() == "Minting-UA/1.0"
    assert p.has_published_cache()


def test_all_mode_stale_when_nothing_unexpired_or_no_ua_or_no_file(tmp_path):
    f = tmp_path / "c.json"
    assert not _provider(f).has_published_cache()  # no file
    _write(f, {"a": ("1", time.time() - 5)})
    assert not _provider(f).has_published_cache()  # all expired
    _write(f, {"a": ("1", time.time() + 100)}, ua=None)
    assert not _provider(f).has_published_cache()  # no UA
    f.write_text("not json")
    assert not _provider(f).has_published_cache()


def test_published_only_never_warms_up_and_never_deletes(tmp_path):
    f = tmp_path / "c.json"
    warm = mock.Mock(side_effect=AssertionError("browser must not start"))
    p = _provider(f, warm_up_func=warm)
    with pytest.raises(PublishedCookiesUnavailable):
        p.get_cookies()
    with pytest.raises(PublishedCookiesUnavailable):
        p.fetch_with_retry(lambda c, u: None)
    warm.assert_not_called()
    assert not f.exists()


def test_published_only_block_is_not_retried_and_file_is_kept(tmp_path):
    f = tmp_path / "c.json"
    _write(f, {"a": ("1", time.time() + 100)})
    warm = mock.Mock(side_effect=AssertionError("no re-warm"))
    p = _provider(f, warm_up_func=warm)
    calls = []

    def do_request(cookies, ua):
        calls.append((cookies, ua))
        raise WafBlockDetected("blocked")

    with pytest.raises(WafBlockDetected):
        p.fetch_with_retry(do_request)
    assert calls == [({"a": "1"}, "Minting-UA/1.0")]
    assert f.exists()
    warm.assert_not_called()


def test_default_mode_is_unchanged_named_cookies_rewarm_and_delete(tmp_path):
    """MI/FL/KS shape: named cookies only, stale when one is missing, a block invalidates and re-warms once."""
    f = tmp_path / "c.json"
    future = time.time() + 1000
    _write(f, {"need": ("1", future), "extra": ("2", future)})
    p = CookieProvider(
        name="t",
        warm_up_url="https://x/",
        cookie_names=("need",),
        cache_path=str(f),
        warm_up_func=lambda url: (
            [{"name": "need", "value": "new", "expires": future}, {"name": "other", "value": "z", "expires": future}],
            "UA2",
        ),
    )
    assert p.published_only is False
    assert p.get_cookies() == {"need": "1"}  # only the named one, not "extra"
    seen = []

    def do_request(c, ua):
        seen.append((dict(c), ua))
        if len(seen) == 1:
            raise WafBlockDetected("b")
        return "ok"

    assert p.fetch_with_retry(do_request) == "ok"
    assert seen == [({"need": "1"}, "Minting-UA/1.0"), ({"need": "new"}, "UA2")]
    saved = json.loads(f.read_text())
    assert set(saved) == {"need", "_meta"}  # the unnamed cookie is still dropped when names are given
    # a named jar with a missing required cookie is stale
    _write(f, {"extra": ("2", future)})
    assert CookieProvider("t", "u", ("need",), str(f)).has_published_cache() is False


def test_write_cache_keeps_every_cookie_in_all_mode(tmp_path):
    f = tmp_path / "sub" / "c.json"
    p = _provider(f)
    exp = time.time() + 500
    p.write_cache([{"name": "a", "value": "1", "expires": exp}, {"name": "s", "value": "2", "expires": -1}], "UA")
    assert p.get_cookies() == {"a": "1", "s": "2"}
    assert p.get_user_agent() == "UA"


def test_mint_recipe_opens_home_then_pdf_with_pauses_and_returns_cookies_and_ua():
    events = []
    page = mock.Mock()
    page.goto.side_effect = lambda url, **kw: events.append(("goto", url, kw))
    page.evaluate.return_value = "Real-UA"
    context = mock.Mock()
    context.new_page.return_value = page
    context.cookies.return_value = [{"name": "k", "value": "v"}]
    browser = mock.Mock()
    browser.new_context.return_value = context
    pw = mock.MagicMock()
    pw.chromium.launch.side_effect = lambda **kw: (events.append(("launch", kw)), browser)[1]
    sync_pw = mock.MagicMock()
    sync_pw.return_value.__enter__.return_value = pw
    fake_mod = mock.Mock(sync_playwright=sync_pw)
    with mock.patch.dict(sys.modules, {"playwright": mock.Mock(sync_api=fake_mod), "playwright.sync_api": fake_mod}):
        cookies, ua = in_cookies.mint_in_cookies(pause_seconds=7, sleep=lambda s: events.append(("sleep", s)))
    assert (cookies, ua) == ([{"name": "k", "value": "v"}], "Real-UA")
    assert [e[0] for e in events] == ["launch", "goto", "sleep", "goto", "sleep"]
    assert events[0][1] == {"headless": False}  # no other launch flags
    assert events[1][1] == in_cookies.IN_HOME_URL and events[3][1] == in_cookies.IN_SAMPLE_PDF_URL
    assert events[2] == ("sleep", 7)
    # scoped to the two Indiana addresses: third-party cookies from the page are not returned
    context.cookies.assert_called_once_with([in_cookies.IN_HOME_URL, in_cookies.IN_SAMPLE_PDF_URL])
    browser.close.assert_called_once()


class TestFetchBytesIndianaGate:
    @pytest.fixture(autouse=True)
    def _fresh(self, tmp_path):
        self.cache = tmp_path / "in_waf_cookies.json"
        plain = mock.Mock()
        plain.request.side_effect = AssertionError("plain client used")
        with mock.patch("openstates.cli.text_extract._profile_scrapers", {}), mock.patch(
            "openstates.cli.text_extract._profile_consecutive_blocks", {}
        ), mock.patch("openstates.cli.text_extract.scraper", plain), mock.patch.object(
            in_cookies.IN_COOKIE_PROVIDER, "cache_path", str(self.cache)
        ):
            yield

    def _sessions(self):
        made = []

        def make():
            s = mock.Mock()
            s.request.return_value = mock.Mock(content=b"%PDF")
            made.append(s)
            return s

        return mock.patch("openstates.cli.text_extract.VerifyingScraper", side_effect=make), made

    def test_no_file_uses_in_iga_browser_client_exactly_as_before(self):
        from openstates.cli.text_extract import _fetch_bytes

        patch_cls, made = self._sessions()
        with patch_cls:
            assert _fetch_bytes(IGA) == b"%PDF"
        (s,) = made
        assert "Chrome/" in s.user_agent and s.requests_per_minute == 20 and s.retry_attempts == 0
        s.request.assert_called_once_with("GET", IGA, allow_redirects=True)
        assert not self.cache.exists()

    def test_stale_or_expired_file_also_falls_through_and_is_left_alone(self):
        from openstates.cli.text_extract import _fetch_bytes

        _write(self.cache, {"a": ("1", time.time() - 5)})
        patch_cls, made = self._sessions()
        with patch_cls:
            _fetch_bytes(IGA)
        assert made[0].requests_per_minute == 20
        assert self.cache.exists()

    def test_file_present_sends_cookies_and_minting_ua_at_4_a_minute(self):
        from openstates.cli.text_extract import _fetch_bytes

        _write(self.cache, {"sid": ("abc", time.time() + 900), "x": ("y", time.time() + 900)})
        patch_cls, made = self._sessions()
        with patch_cls:
            assert _fetch_bytes(IGA) == b"%PDF"
        (s,) = made
        assert s.requests_per_minute == 4 and s.retry_attempts == 0
        _, kwargs = s.request.call_args
        assert kwargs["cookies"] == {"sid": "abc", "x": "y"}
        assert kwargs["headers"] == {"User-Agent": "Minting-UA/1.0"}

    def test_blocks_trip_the_breaker_after_three_and_the_file_is_kept(self):
        from openstates.cli.text_extract import _fetch_bytes
        from openstates.exceptions import ScrapeError

        _write(self.cache, {"sid": ("abc", time.time() + 900)})
        patch_cls, made = self._sessions()
        with patch_cls:
            _fetch_bytes(IGA)  # build the session
            made[0].request.side_effect = scrapelib.HTTPError(
                mock.Mock(status_code=403, content=b"Request Rejected", text="")
            )
            for _ in range(2):
                with pytest.raises(WafBlockDetected):
                    _fetch_bytes(IGA)
            with pytest.raises(ScrapeError, match="3 consecutive WAF blocks"):
                _fetch_bytes(IGA)
        assert self.cache.exists()
        # one request per document: a published-only block is never retried
        assert made[0].request.call_count == 4

    def test_other_hosts_unchanged_even_with_the_file_present(self):
        from openstates.cli.text_extract import _fetch_bytes

        _write(self.cache, {"sid": ("abc", time.time() + 900)})
        with mock.patch("openstates.cli.text_extract.scraper") as plain, mock.patch(
            "openstates.cli.text_extract.VerifyingScraper"
        ) as made:
            plain.request.return_value = mock.Mock(content=b"x")
            _fetch_bytes("https://example.com/a.pdf")
            _fetch_bytes("https://iga.in.gov.evil.example/a.pdf")
        assert plain.request.call_count == 2
        made.assert_not_called()

    def test_cookie_values_never_reach_the_logs_on_success_or_block(self, caplog):
        import logging

        from openstates.cli.text_extract import _fetch_bytes

        secret = "SECRET-COOKIE-VALUE-xyz"
        _write(self.cache, {"sid": (secret, time.time() + 900)}, ua="Minting-UA/1.0")
        patch_cls, made = self._sessions()
        with caplog.at_level(logging.DEBUG, logger="openstates"), patch_cls:
            _fetch_bytes(IGA)
            made[0].request.side_effect = scrapelib.HTTPError(
                mock.Mock(status_code=403, content=b"Request Rejected", text="")
            )
            with pytest.raises(WafBlockDetected) as err:
                _fetch_bytes(IGA)
        assert secret not in caplog.text
        assert secret not in str(err.value)

    def test_file_vanishing_mid_run_fails_closed_without_any_request(self):
        from openstates.cli.text_extract import _fetch_bytes

        _write(self.cache, {"sid": ("abc", time.time() + 900)})
        patch_cls, made = self._sessions()
        with patch_cls:
            _fetch_bytes(IGA)
            self.cache.unlink()
            # the gate now sees no file and falls back to in-iga (a different session, 20/min); the
            # published-only profile itself, asked directly, raises and sends nothing
            calls = []
            with pytest.raises(PublishedCookiesUnavailable):
                in_cookies.IN_COOKIE_PROVIDER.fetch_with_retry(lambda c, ua: calls.append(c))
            assert calls == []
